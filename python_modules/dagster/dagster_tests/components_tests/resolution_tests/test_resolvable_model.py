from collections.abc import Sequence
from enum import Enum
from typing import Annotated, Any

import dagster as dg
import pytest
from dagster import ResolutionContext
from dagster.components.resolved.errors import ResolutionException
from pydantic import BaseModel


def resolve_val1(context: ResolutionContext, val1) -> int:
    return context.resolve_value(val1, as_type=int) + 20


class InnerObject(BaseModel, dg.Resolvable):
    val1_renamed: Annotated[
        int,
        dg.Resolver(
            resolve_val1,
            model_field_type=str,
            model_field_name="val1",
            inject_before_resolve=False,
        ),
    ]
    val2: str | None


class TargetObject(BaseModel, dg.Resolvable):
    int_val: int
    str_val: str
    inners: Sequence[InnerObject] | None


def test_valid_resolution_simple() -> None:
    context = dg.ResolutionContext(scope={"some_int": 1, "some_str": "a"})
    inner_schema = InnerObject.model()(
        val1="{{ some_int }}",
        val2="{{ some_str }}_b",
    )
    inner = InnerObject.resolve_from_model(context, inner_schema)
    assert inner == InnerObject(val1_renamed=21, val2="a_b")


def test_valid_resolution_nested() -> None:
    context = dg.ResolutionContext(scope={"some_int": 1, "some_str": "a"})
    params = TargetObject.model()(
        int_val="{{ some_int }}",
        str_val="{{ some_str }}_x",
        inners=[
            InnerObject.model()(
                val1="{{ some_int }}",
                val2="{{ some_str }}_y",
            )
        ],
    )

    target = TargetObject.resolve_from_model(context, params)

    assert target == TargetObject(
        int_val=1,
        str_val="a_x",
        inners=[InnerObject(val1_renamed=21, val2="a_y")],
    )


def test_resolution_compiles_each_template_once() -> None:
    """Repeated strings reuse one compiled template, and renders keep their own scope."""
    from dagster.components.resolved.context import _native_template

    _native_template.cache_clear()
    assert dg.ResolutionContext(scope={"x": 1}).resolve_value("{{ x }}") == 1
    assert dg.ResolutionContext(scope={"x": 2}).resolve_value("{{ x }}") == 2
    assert _native_template.cache_info().misses == 1

    # Syntax errors are not cached: every resolution reports them.
    for _ in range(2):
        with pytest.raises(ResolutionException, match="TemplateSyntaxError"):
            dg.ResolutionContext(scope={}).resolve_value("{{ x ")


# Jinja renders ``str(member)``, "_Kind.ONE", rather than the member's value.
class _Kind(str, Enum):
    ONE = "1"


# Jinja reads strings as Python literals, keeps their spacing, and rewrites their line breaks.
_RESOLVED_VALUES: list[Any] = [
    "text",
    "996494204",
    "-1",
    "1_000",
    "1e3",
    "nan",
    "True",
    "None",
    "[1, 'a']",
    "(1,)",
    "'quoted'",
    " 1",
    "a b ",
    "a}b",
    "tab\there",
    "ünïcode ✓",
    "s3://bucket/key.jsonl",
    "a\n",
    "a\r\nb",
    "a\rb",
    "1\n",
    "{{ 1 + 1 }}",
    "x{{ 'y' }}",
    "{# comment #}2",
    _Kind.ONE,
    "",
    3,
    None,
]


def _resolve(value: Any) -> tuple[type, Any]:
    resolved = dg.ResolutionContext.default().resolve_value({"key": [value]})["key"][0]
    return type(resolved), resolved


def _render_with_jinja(value: Any) -> tuple[type, Any]:
    from jinja2.nativetypes import NativeTemplate

    if not isinstance(value, str) or value == "":
        return type(value), value
    rendered = NativeTemplate(value).render()
    return type(rendered), rendered


@pytest.mark.parametrize("value", _RESOLVED_VALUES)
def test_resolution_matches_jinja(value: Any) -> None:
    """Strings resolved without Jinja give the same value and type as rendering them."""
    assert _resolve(value) == _render_with_jinja(value)


def test_plain_strings_skip_jinja() -> None:
    from dagster.components.resolved.context import _native_template

    _native_template.cache_clear()
    for value in ["text", "a}b", " 1", "True"]:
        _resolve(value)
    assert _native_template.cache_info().misses == 0

    for value in ["{{ 1 }}", "a\n", "a\rb", _Kind.ONE]:
        _resolve(value)
    assert _native_template.cache_info().misses == 4


def test_template_errors_are_unchanged() -> None:
    with pytest.raises(ResolutionException, match="missing"):
        _resolve("{{ missing }}")
