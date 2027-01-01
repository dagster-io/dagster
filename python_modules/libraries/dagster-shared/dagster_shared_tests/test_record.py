import gc
import os
import pickle
import weakref
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from functools import cached_property
from typing import TYPE_CHECKING, Annotated, Any, Generic, NamedTuple, Optional, TypeVar

import pytest
from dagster_shared.check.builder import INJECTED_DEFAULT_VALS_LOCAL_VAR
from dagster_shared.check.functions import CheckError
from dagster_shared.record import (
    IHaveNew,
    ImportFrom,
    LegacyNamedTupleMixin,
    build_args_and_assignment_strs,
    check,
    copy,
    record,
    record_custom,
    replace,
)
from dagster_shared.serdes.serdes import deserialize_value, serialize_value, whitelist_for_serdes
from dagster_shared.utils.cached_method import cached_method
from dagster_shared.utils.hash import hash_collection
from pydantic import BaseModel, Field, TypeAdapter

if TYPE_CHECKING:
    from dagster_shared.utils.test import TestType


def test_kwargs_only() -> None:
    @record
    class MyClass:
        foo: str

    with pytest.raises(TypeError, match="takes 1 positional argument but 2 were given"):
        MyClass("fdslk")  # type: ignore # good job type checker


def test_runtime_typecheck() -> None:
    @record
    class MyClass:
        foo: str
        bar: int

    with pytest.raises(check.CheckError):
        MyClass(foo="fdsjk", bar="fdslk")  # type: ignore # good job type checker


def test_override_constructor_in_subclass() -> None:
    @record_custom
    class MyClass(IHaveNew):
        foo: str
        bar: int

        def __new__(cls, foo: str, bar: int):
            return super().__new__(
                cls,
                foo=foo,
                bar=bar,
            )

    assert MyClass(foo="fdsjk", bar=4)


def test_override_constructor_in_subclass_different_arg_names() -> None:
    @record_custom
    class MyClass(IHaveNew):
        foo: str
        bar: int

        def __new__(cls, fooarg: str, bararg: int):
            return super().__new__(
                cls,
                foo=fooarg,
                bar=bararg,
            )

    assert MyClass(fooarg="fdsjk", bararg=4)


def test_override_constructor_in_subclass_wrong_type() -> None:
    @record_custom
    class MyClass(IHaveNew):
        foo: str
        bar: int

        def __new__(cls, foo: str, bar: str):
            return super().__new__(
                cls,
                foo=foo,
                bar=bar,
            )

    with pytest.raises(check.CheckError):
        MyClass(foo="fdsjk", bar="fdslk")


def test_model_copy() -> None:
    @record
    class MyClass2:
        foo: str
        bar: int

    obj = MyClass2(foo="abc", bar=5)

    assert copy(obj, foo="xyz") == MyClass2(foo="xyz", bar=5)
    assert copy(obj, bar=6) == MyClass2(foo="abc", bar=6)
    assert copy(obj, foo="xyz", bar=6) == MyClass2(foo="xyz", bar=6)


def test_non_record_param():
    class SomeClass: ...

    class OtherClass: ...

    @record
    class MyModel2:
        some_class: SomeClass

    assert MyModel2(some_class=SomeClass())

    with pytest.raises(check.CheckError):
        MyModel2(some_class=OtherClass())  # wrong class  # ty: ignore[invalid-argument-type]

    with pytest.raises(check.CheckError):
        MyModel2(some_class=SomeClass)  # forgot ()  # ty: ignore[invalid-argument-type]


def test_cached_method() -> None:
    @record()
    class CoolModel2:
        name: str

        @cached_method
        def calculate(self, n: int):
            return {self.name: n}

        @cached_method
        def reticulate(self, n: int):
            return {self.name: n}

        @property
        @cached_method
        def prop(self):
            return {"four": 4}

    m = CoolModel2(name="bob")
    assert m.calculate(4) is m.calculate(4)
    assert m.calculate(4) is not m.reticulate(4)
    assert m.prop is m.prop

    clean_m = CoolModel2(name="bob")
    # cache doesn't effect equality
    assert clean_m == m
    assert m == clean_m

    # cache doesn't effect hash
    s = {m, clean_m}
    assert len(s) == 1

    # cache erased on copy
    m_copy = copy(m)
    assert m_copy.calculate(4) is not m.calculate(4)


def test_forward_ref() -> None:
    @record
    class Parent:
        partner: Optional["Parent"]
        child: Optional["Child"]

    class Child: ...

    assert Parent(partner=None, child=None)


def test_forward_ref_with_new() -> None:
    @record_custom
    class Parent:
        partner: Optional["Parent"]
        child: Optional["Child"]

        def __new__(cls, partner=None, child=None):
            return super().__new__(
                cls,
                partner=partner,  # ty: ignore[unknown-argument]
                child=child,  # ty: ignore[unknown-argument]
            )

    class Child: ...

    assert Parent()


def test_first_call_does_not_retain_unrelated_locals() -> None:
    if TYPE_CHECKING:
        LocalValue = object

    @record
    class Row:
        value: "LocalValue"

    def first_call():
        class LocalValue:
            pass

        # This name occurs in the generated code as an attribute, not a global.
        __nt_new__ = LocalValue()
        row = Row(value=LocalValue())
        return type(row.value), weakref.ref(__nt_new__)

    value_type, ref = first_call()
    gc.collect()
    assert ref() is None
    assert isinstance(Row(value=value_type()).value, value_type)
    with pytest.raises(CheckError):
        Row(value=object())


def test_replace_parent_after_first_constructing_subclass(monkeypatch) -> None:
    monkeypatch.delenv("DAGSTER_RECORD_DEFENSIVE_CHECKS", raising=False)
    if TYPE_CHECKING:
        CallsiteType = object

    @record
    class Parent:
        value: "CallsiteType"

    class Child(Parent):
        pass

    def first_call() -> Child:
        class CallsiteType:
            pass

        return Child(value=CallsiteType())

    child = first_call()
    parent = Parent(value=child.value)
    assert replace(parent).value is parent.value
    assert replace(child).value is child.value


def _empty_callsite_scope(cls, arg):
    cls(local=arg)


def test_frame_capture() -> None:
    class LocalAtDefineTime: ...

    val = LocalAtDefineTime()

    @record
    class Direct:
        local: Optional["LocalAtDefineTime"]

    _empty_callsite_scope(Direct, val)

    @record()  # invoking decorator has different frame depth from direct
    class InDirect:
        local: Optional["LocalAtDefineTime"]

    _empty_callsite_scope(InDirect, val)

    @record_custom
    class DirectNew:
        local: Optional["LocalAtDefineTime"]

        def __new__(cls, **kwargs):
            super().__new__(cls, **kwargs)

    _empty_callsite_scope(DirectNew, val)

    @record_custom()
    class InDirectNew:
        local: Optional["LocalAtDefineTime"]

        def __new__(cls, **kwargs):
            super().__new__(cls, **kwargs)

    _empty_callsite_scope(InDirectNew, val)


def test_didnt_override_new():
    with pytest.raises(check.CheckError):

        @record_custom()
        class Failed:
            local: str | None

    with pytest.raises(check.CheckError):

        @record_custom
        class FailedAgain:
            local: str | None


def test_empty():
    @record
    class Empty: ...

    assert Empty()


def test_optional_arg() -> None:
    @record
    class Opt:
        maybe: str | None = None
        always: str | None

    assert Opt(always="set")
    assert Opt(always="set", maybe="x").maybe == "x"

    @record(checked=False)
    class Other:
        maybe: str | None = None
        always: str | None

    assert Other(always="set")
    assert Other(always="set", maybe="x").maybe == "x"


def test_dont_share_containers() -> None:
    @record
    class Empties:
        items: list[str] = []
        map: dict[str, str] = {}

    e_1 = Empties()
    e_2 = Empties()
    assert e_1.items is not e_2.items
    assert e_1.map is not e_2.map


def test_sentinel():
    _unset = object()

    @record
    class Sample:
        val: Any | None = _unset

    assert Sample().val is _unset
    assert Sample(val=None).val is None

    @record(checked=False)
    class OtherSample:
        val: Any | None = _unset

    assert OtherSample().val is _unset
    assert OtherSample(val=None).val is None


@pytest.mark.parametrize(
    "fields, defaults, expected",
    [
        (
            ["name"],
            {},
            (
                ", *, name",
                "",
            ),
        ),
        # defaults dont need to be in certain order since we force kwargs
        # None handled directly by arg default
        (
            ["name", "age", "f"],
            {"age": None},
            (
                ", *, name, age = None, f",
                "",
            ),
        ),
        # empty container defaults get fresh copies via assignments
        (
            ["things"],
            {"things": []},
            (
                ", *, things = None",
                "things = things if things is not None else []",
            ),
        ),
        (
            ["map"],
            {"map": {}},
            (
                ", *, map = None",
                "map = map if map is not None else {}",
            ),
        ),
        # base case - default values resolved by reference to injected local
        (
            ["val"],
            {"val": object()},
            (
                f", *, val = {INJECTED_DEFAULT_VALS_LOCAL_VAR}['val']",
                "",
            ),
        ),
    ],
)
def test_build_args_and_assign(fields, defaults, expected):
    # tests / documents shared utility fn
    # don't hesitate to delete this upon refactor
    assert (
        build_args_and_assignment_strs(
            fields,
            defaults,
            kw_only=True,
        )
        == expected
    )


@record
class Person:
    name: str
    age: int


@record_custom
class Agent(IHaveNew):
    name: str
    secrets: list[str]

    def __new__(cls, name: str, **kwargs):
        return super().__new__(
            cls,
            name=name,
            secrets=kwargs.get("secrets", []),
        )


def test_pickle():
    p = Person(name="Lyra", age=2)
    assert p == pickle.loads(pickle.dumps(p))

    a = Agent(name="smith", secrets=["many"])
    assert a == pickle.loads(pickle.dumps(a))

    a2 = Agent(name="mr. clean")
    assert a2 == pickle.loads(pickle.dumps(a2))


def test_base_class_conflicts() -> None:
    class ConflictPropBase(ABC):
        @property
        def prop(self): ...

    with pytest.raises(check.CheckError, match="Conflicting non-abstract @property"):

        @record
        class X(ConflictPropBase):
            prop: Any

    class AbsPropBase(ABC):
        @property
        @abstractmethod
        def abstract_prop(self): ...

        @property
        @abstractmethod
        def abstract_prop_with_default(self) -> int: ...

    class DidntImpl(AbsPropBase): ...

    with pytest.raises(
        TypeError,
        match="Can't instantiate abstract class DidntImpl",
    ):
        DidntImpl()  # ty: ignore[not-callable, abstract-class-instantiation]

    @record
    class A(AbsPropBase):
        abstract_prop: Any
        abstract_prop_with_default: int = 0

    assert A(abstract_prop=4).abstract_prop == 4
    assert A(abstract_prop=4).abstract_prop_with_default == 0

    class ConflictFnBase:
        def some_method(self): ...

    with pytest.raises(check.CheckError, match="Conflicting function"):

        @record
        class _(ConflictFnBase):
            some_method: Any

    with pytest.raises(check.CheckError, match="will have to override __new__"):

        def _some_func():
            return 4

        @record
        class _:
            thing: Any = _some_func


def test_lazy_import():
    @record
    class BadModel:
        foos: list["TestType"]

    with pytest.raises(check.CheckError, match="Unable to resolve"):
        BadModel(foos=[])

    @record
    class AnnotatedModel:
        foos: list[Annotated["TestType", ImportFrom("dagster_shared.utils.test")]]

    assert AnnotatedModel(foos=[])

    with pytest.raises(
        check.CheckError, match=r"Expected <class 'dagster_shared.utils.test.TestType'>"
    ):
        AnnotatedModel(foos=[1, 2, 3])  # ty: ignore[invalid-argument-type]

    def _out_of_scope():
        from dagster_shared.utils.test import TestType

        return AnnotatedModel(foos=[TestType()])

    assert _out_of_scope()


class Complex:
    def __init__(self, s: str):
        self.s = s


@record_custom(field_to_new_mapping={"foo_str": "foo"})
class Remapped(IHaveNew):
    foo_str: str

    def __new__(cls, foo: str | Complex):
        if isinstance(foo, Complex):
            foo = foo.s

        return super().__new__(
            cls,
            foo_str=foo,
        )

    @cached_property
    def foo(self) -> Complex:
        return Complex(self.foo_str)


def test_new_remaps_fields() -> None:
    r = Remapped(foo="test")
    assert r.foo.s == "test"
    r2 = copy(r)
    assert r2.foo.s == "test"

    assert pickle.loads(pickle.dumps(r)) == r


def test_docs():
    @record
    class Documented:
        """So much to know about this class."""

    assert Documented.__doc__


def test_make_hashable():
    @record
    class Nope:
        stuff: Sequence[Any]

    n = Nope(stuff=[1, 2, 3])
    with pytest.raises(TypeError, match="unhashable"):
        hash(n)

    @record
    class Yep:
        stuff: Sequence[Any]

        def __hash__(self):
            return hash_collection(self)  # ty: ignore[invalid-argument-type]

    y = Yep(stuff=[1, 2, 3])
    assert hash(y)
    assert hash(y) == hash(Yep(stuff=[1, 2, 3]))


def test_generic() -> None:
    T = TypeVar("T")

    @record
    class Things(Generic[T]):
        things: Sequence[T]

        @property
        def first_thing(self) -> T:
            return self.things[0]

    class StringThings(Things[str]): ...

    class IntThings(Things[int]): ...

    assert StringThings(things=["a", "b"]).first_thing == "a"
    assert IntThings(things=[1, 2]).first_thing == 1


def test_generic_nested() -> None:
    T = TypeVar("T")

    @whitelist_for_serdes
    @record
    class Things(Generic[T]):
        things: Sequence[T]

        @property
        def first_thing(self) -> T:
            return self.things[0]

    @whitelist_for_serdes
    @record
    class HolderOfThings(Generic[T]):
        things: Things[T]

    @record
    class HolderOfMaybeStrings:
        strings: Things[str | None]

    @record
    class MaybeHolderOfThings(Generic[T]):
        things: Things[T] | None

    HolderOfInts = HolderOfThings[int]

    assert HolderOfThings(things=Things(things=[1, 2])).things.first_thing == 1
    assert HolderOfMaybeStrings(strings=Things(things=["a", "b", None])).strings.first_thing == "a"
    assert HolderOfInts(things=Things(things=[1, 2])).things.first_thing == 1
    assert MaybeHolderOfThings(things=None).things is None

    holder_of_things = HolderOfThings(things=Things(things=[1, 2]))
    assert deserialize_value(serialize_value(holder_of_things)) == holder_of_things


def test_subclass_propagate_basic() -> None:
    @record
    class Super:
        some_var: int
        some_var_default: int = 1

    @record
    class Sub(Super):
        other_var: int
        other_var_default: int = 2

    default = Sub(some_var=1, other_var=2)
    assert default.some_var_default == 1
    assert default.other_var_default == 2

    non_default = Sub(some_var=1, other_var=2, some_var_default=3, other_var_default=4)
    assert non_default.some_var_default == 3
    assert non_default.other_var_default == 4

    with pytest.raises(TypeError, match="some_var"):
        assert Sub(other_var=2)  # type: ignore

    with pytest.raises(TypeError, match="other_var"):
        assert Sub(some_var=2)  # type: ignore


def test_subclass_propagate_change_defaults() -> None:
    @record
    class Super:
        a: int
        b: int = 1

    @record
    class Sub(Super):
        # add a default where none existed
        a: int = 0
        # change the default
        b: int = 0

        c: int
        d: int = 2

    sub = Sub(c=10)
    assert sub.a == 0
    assert sub.b == 0
    assert sub.c == 10
    assert sub.d == 2

    @record
    class SubSub(Sub):
        c: int = -1

    subsub = SubSub()
    assert subsub.c == -1
    assert subsub.b == 0

    assert repr(subsub) == "SubSub(a=0, b=0, c=-1, d=2)"


def test_generic_with_propagate() -> None:
    T = TypeVar("T")

    class Base(Generic[T]): ...

    @record
    class RecordBase(Base[T]):
        label: str | None = None

    @record
    class SubAdditionalArg(RecordBase):
        some_val: str

    obj = SubAdditionalArg(some_val="hi")
    assert SubAdditionalArg(some_val="hi").some_val == "hi"
    assert copy(obj, label="...").label == "..."
    assert copy(obj, some_val="new").some_val == "new"

    @record
    class SubAdditionalArgRecursive(RecordBase):
        vals: Sequence[RecordBase]

    obj = SubAdditionalArgRecursive(vals=[SubAdditionalArg(some_val="hi")])
    assert len(obj.vals) == 1
    assert copy(obj, label="...").label == "..."

    @record
    class SubAdditionalArgSpecific(RecordBase[int]):
        vals: Sequence[RecordBase[str]]

    obj = SubAdditionalArgSpecific(vals=[SubAdditionalArg(some_val="hi")])
    assert len(obj.vals) == 1
    assert copy(obj, label="...").label == "..."

    @record
    class SubAdditionalArgVariableBase(RecordBase[T]):
        vals: Sequence[RecordBase[T]]
        val: Base[T]

    obj = SubAdditionalArgVariableBase(
        vals=[SubAdditionalArg(some_val="hi")], val=SubAdditionalArg(some_val="bye")
    )
    assert len(obj.vals) == 1
    assert copy(obj, label="...").label == "..."

    @record
    class SubSubVariableBaseSpecific(SubAdditionalArgVariableBase[str]): ...

    obj = SubSubVariableBaseSpecific(
        vals=[SubAdditionalArg(some_val="hi")], val=SubAdditionalArg(some_val="bye")
    )
    assert len(obj.vals) == 1
    assert copy(obj, label="...").label == "..."

    @record
    class SubSubVariableBaseAny(SubAdditionalArgVariableBase): ...

    obj = SubSubVariableBaseAny(
        vals=[SubAdditionalArg(some_val="hi")], val=SubAdditionalArg(some_val="bye")
    )
    assert len(obj.vals) == 1
    assert copy(obj, label="...").label == "..."


def test_generic_with_propagate_type_checking() -> None:
    T = TypeVar("T")

    class Base(Generic[T]): ...

    @record
    class RecordBase(Base[T]):
        inner: T

    @record
    class SpecificRecord(RecordBase):
        val1: RecordBase
        val2: RecordBase[str]
        val3: Base
        val4: Base[int]

    valid_record = SpecificRecord(
        inner=...,
        val1=RecordBase(inner=1.23),
        val2=RecordBase(inner="hi"),
        val3=RecordBase(inner=1.23),
        val4=RecordBase(inner=1),
    )

    with pytest.raises(CheckError, match='"val1" is not a RecordBase'):
        copy(valid_record, val1=Base())

    with pytest.raises(CheckError, match='"val2" is not a RecordBase'):
        copy(valid_record, val2=Base())

    with pytest.raises(CheckError, match='"val3" is not a Base'):
        copy(valid_record, val3=3)

    with pytest.raises(CheckError, match='"val4" is not a Base'):
        copy(valid_record, val4=4)


def test_custom_subclass() -> None:
    @record_custom
    class Thing(IHaveNew):
        val: str

        def __new__(cls, val_short: str):
            return super().__new__(cls, val=val_short * 2)

    assert Thing(val_short="abc").val == "abcabc"

    with pytest.raises(
        CheckError,
        match=r"@record can not inherit from @record_custom",
    ):

        @record
        class SubThing(Thing):
            other_val: int


def test_replace() -> None:
    class NTExample(NamedTuple("_NT", [("name", str)])):
        def __new__(cls, name: str):
            check.invariant(name != "bad")
            return super().__new__(
                cls,
                name=name,
            )

    obj = NTExample("good")
    assert obj._asdict() == {"name": "good"}
    # namedtuple._replace bypasses NTExample.__new__
    obj._replace(name="bad")
    assert obj._replace(name="good") == obj
    assert obj._replace(name="foo").__class__ is obj.__class__

    @record_custom
    class Legacy(IHaveNew, LegacyNamedTupleMixin):
        name: str

        def __new__(cls, name: str):
            check.invariant(name != "bad")
            return super().__new__(
                cls,
                name=name,
            )

    obj = Legacy("good")
    assert obj._asdict() == {"name": "good"}
    # legacy _replace avoids __new__
    assert obj._replace(name="bad")
    assert obj._replace(name="good") == obj
    assert obj._replace(name="foo").__class__ is obj.__class__

    with pytest.raises(CheckError):
        obj._replace(name=4)

    @record
    class Parent:
        one: int

    @record
    class Child(Parent):
        two: int

        def boop(self):
            return "boop"

    obj = Child(one=1, two=2)
    replaced = replace(obj, two=2)
    assert replaced == obj
    replaced.boop()
    assert replaced.__class__ is obj.__class__

    with pytest.raises(CheckError):
        replace(obj, two="two")

    p = Parent(one=1)
    with pytest.raises(CheckError):
        replace(p, one="one")

    @record(checked=False)
    class Unchecked:
        name: str

    u = Unchecked(name=2)  # ty: ignore[invalid-argument-type]
    replace(u, name="unchecked")

    @record(checked=False)
    class UncheckedDefaults:
        name: str = "unchecked"
        age: int

    ud = UncheckedDefaults(age=2)
    replace(ud, name="steve")


def test_defensive_checks_running():
    # make sure we have enabled defensive checks in test, ideally as broadly as possible
    assert os.getenv("DAGSTER_RECORD_DEFENSIVE_CHECKS") == "true"


def test_allow_posargs():
    @record(kw_only=False)
    class Foo:
        a: int

    assert Foo(2)

    @record(kw_only=False)
    class Bar:
        a: int
        b: int
        c: int = 4

    assert Bar(1, 2)

    with pytest.raises(CheckError):

        @record(kw_only=False)
        class Baz:
            a: int = 4
            b: int  # type: ignore # good job type checker


def test_posargs_inherit():
    @record(kw_only=False)
    class Parent:
        name: str

    @record(kw_only=False)
    class Child(Parent):
        parent: Parent

    p = Parent("Alex")
    assert p
    c = Child("Lyra", p)
    assert c

    # test kw_only not being aligned
    with pytest.raises(CheckError):

        @record
        class Bad(Parent):
            other: str

    with pytest.raises(CheckError):

        @record
        class A:
            a: int

        @record(kw_only=False)
        class B(A):
            b: int


def test_pydantic() -> None:
    @record
    class Simple:
        a: str
        b: str

    class SimpleHolder(BaseModel):
        simple: Simple

    holder = SimpleHolder(simple=Simple(a="a", b="b"))
    assert TypeAdapter(SimpleHolder).validate_python(holder)

    @record_custom
    class Custom(IHaveNew):
        ab: str
        c: str

        def __new__(cls, a: str, b: str, c: int):
            return super().__new__(cls, ab=a + b, c=str(c))

    class CustomHolder(BaseModel):
        custom: Custom
        custom_list: Sequence[Custom]
        custom_mapping: Mapping[str, Custom]
        custom_list_mapping: Mapping[str, Sequence[Custom]]
        optional_custom_list_mapping: Mapping[str, Sequence[Custom]] | None

    c = Custom("a", "b", 1)
    holder = CustomHolder(
        custom=c,
        custom_list=[c],
        custom_mapping={"c": c},
        custom_list_mapping={"c": [c]},
        optional_custom_list_mapping={"c": [c]},
    )
    assert TypeAdapter(CustomHolder).validate_python(holder)


def test_runtime_typecheck_pydantic_field() -> None:
    with pytest.raises(
        CheckError, match=r"pydantic.Field is not supported as a default value for @record fields.*"
    ):

        @record
        class MyClass:
            foo: str = Field(default="foo")
            bar: int | None = Field(default=None)
