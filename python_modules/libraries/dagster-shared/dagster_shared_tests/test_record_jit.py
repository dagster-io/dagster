import gc
import weakref
from dataclasses import dataclass

from dagster_shared.record import record


def test_jit_check_collision():
    @record
    class Spec:
        name: list[str]

    @dataclass
    class LeakingClass:
        name: str

    checks = [LeakingClass("dont"), LeakingClass("leak"), LeakingClass("pls")]

    specs = [
        Spec(
            name=[check.name],
        )
        for check in checks
    ]
    assert len(specs) == len(checks)


def test_check_arg():
    @record
    class Test:
        check: list[str]

    arg = ["a", "b"]
    assert Test(check=arg).check == arg


def test_jit_checked_new_does_not_pin_caller_locals():
    # Regression test: the lazily compiled __checked_new__ used the merged
    # defining/calling frame namespace as its __globals__, keeping unrelated
    # locals from the first construction alive for the life of the process.
    @record
    class Rec:
        x: int

    class Big:
        pass

    def first_construction():
        workspace = Big()
        ref = weakref.ref(workspace)
        assert Rec(x=1).x == 1
        return ref

    ref = first_construction()
    gc.collect()

    assert ref() is None
    assert "workspace" not in Rec.__new__.__globals__
