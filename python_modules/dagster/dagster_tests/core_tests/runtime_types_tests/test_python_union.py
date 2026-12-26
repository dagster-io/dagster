import typing

import dagster as dg
import pytest
from dagster._core.types.dagster_type import resolve_dagster_type


@pytest.mark.parametrize("annotation", [int | str, typing.Union[int, str]])  # noqa: UP007
def test_union_op_input_and_output(annotation: typing.Any) -> None:
    @dg.op
    def emit() -> annotation:
        return "a"

    @dg.op
    def receive(x: annotation):
        assert x == "a"

    @dg.job
    def union_job():
        receive(emit())

    assert union_job.execute_in_process().success
    assert emit.output_defs[0].dagster_type.display_name == "Union[Int,String]"
    assert emit.output_defs[0].dagster_type.typing_type == int | str


def test_union_type_check_failure() -> None:
    @dg.asset
    def my_asset() -> int | str:
        return 1.5  # ty: ignore[invalid-explicit-return]

    with pytest.raises(
        dg.DagsterTypeCheckDidNotPass, match=r"does not match any member of Union\[Int,String\]"
    ):
        dg.materialize([my_asset])


@pytest.mark.parametrize("annotation", [int | str | None, None | int | str])
def test_union_with_none(annotation: typing.Any) -> None:
    dagster_type = resolve_dagster_type(annotation)

    assert dagster_type.display_name == "Union[Int,String]?"
    assert dg.check_dagster_type(dagster_type, None).success
    assert dg.check_dagster_type(dagster_type, "a").success
    assert not dg.check_dagster_type(dagster_type, 1.5).success


def test_union_of_containers() -> None:
    dagster_type = resolve_dagster_type(list[int] | dict[str, int | str])

    assert dg.check_dagster_type(dagster_type, [1]).success
    assert dg.check_dagster_type(dagster_type, {"a": "b"}).success
    assert not dg.check_dagster_type(dagster_type, ["a"]).success
    assert not dg.check_dagster_type(dagster_type, {"a": 1.5}).success


def test_union_uses_registered_dagster_type() -> None:
    class EvenInt(int):
        pass

    dg.make_python_type_usable_as_dagster_type(
        EvenInt,
        dg.DagsterType(
            name="EvenInt",
            type_check_fn=lambda _, value: isinstance(value, EvenInt) and value % 2 == 0,
        ),
    )
    dagster_type = resolve_dagster_type(EvenInt | str)

    assert dg.check_dagster_type(dagster_type, EvenInt(2)).success
    assert not dg.check_dagster_type(dagster_type, EvenInt(3)).success


def test_union_inner_types() -> None:
    dagster_type = resolve_dagster_type(list[int] | str)

    assert dagster_type.type_param_keys == ["List.Int", "String"]
    assert [inner_type.key for inner_type in dagster_type.inner_types] == [
        "List.Int",
        "String",
        "Int",
    ]


def test_output_of_union() -> None:
    @dg.asset
    def my_asset() -> dg.Output[int | str]:
        return dg.Output("a")

    assert dg.materialize([my_asset]).success


def test_union_of_outputs_not_allowed() -> None:
    with pytest.raises(dg.DagsterInvalidDefinitionError, match="Problem using type") as exc_info:

        @dg.asset
        def my_asset() -> dg.Output[int] | dg.Output[str]:
            return dg.Output(1)

    assert "Output can not be a member of a Union" in str(exc_info.value.__cause__)


@pytest.mark.parametrize(
    "annotation",
    [
        dg.MaterializeResult | str,
        dg.MaterializeResult | str | None,
        dg.MaterializeResult | dg.ObserveResult,
        dg.ObserveResult | int,
    ],
)
def test_union_of_asset_results_not_allowed(annotation: typing.Any) -> None:
    with pytest.raises(dg.DagsterInvalidDefinitionError, match="Problem using type") as exc_info:

        @dg.asset
        def my_asset() -> annotation: ...

    assert "can not be members of a Union" in str(exc_info.value.__cause__)


@pytest.mark.parametrize(
    "annotation",
    [
        list[dg.DynamicOutput] | str,
        list[dg.DynamicOutput[int]] | list[str] | None,
    ],
)
def test_union_with_dynamic_outputs_not_allowed(annotation: typing.Any) -> None:
    with pytest.raises(dg.DagsterInvalidDefinitionError, match="Problem using type") as exc_info:

        @dg.op
        def my_op() -> annotation: ...

    assert "DynamicOutput can not be used in a Union" in str(exc_info.value.__cause__)
