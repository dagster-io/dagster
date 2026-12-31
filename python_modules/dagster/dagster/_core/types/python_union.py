import typing
from collections.abc import Sequence

from dagster._core.definitions.events import TypeCheck
from dagster._core.definitions.result import ObserveResult
from dagster._core.errors import DagsterInvalidDefinitionError
from dagster._core.types.dagster_type import (
    DagsterType,
    is_dynamic_output_annotation,
    is_generic_materialize_result_annotation,
    is_generic_output_annotation,
    resolve_dagster_type,
)

if typing.TYPE_CHECKING:
    from dagster._core.execution.context.system import TypeCheckContext


class _TypedPythonUnion(DagsterType):
    def __init__(self, dagster_types: list[DagsterType]) -> None:
        self.dagster_types = dagster_types
        typing_types = tuple(t.typing_type for t in dagster_types)
        super().__init__(
            key="TypedPythonUnion" + ".".join(t.key for t in dagster_types),
            name=None,
            type_check_fn=self.type_check_method,
            typing_type=typing.Union[typing_types],  # noqa: UP007
        )

    def type_check_method(
        self, context: "TypeCheckContext", value: object
    ) -> TypeCheck:
        if any(
            dagster_type.type_check(context, value).success
            for dagster_type in self.dagster_types
        ):
            return TypeCheck(success=True)

        return TypeCheck(
            success=False,
            description=(
                f"Value of type {type(value)} does not match any member of {self.display_name}"
            ),
        )

    @property
    def display_name(self) -> str:
        return "Union[{}]".format(
            ",".join([inner_type.display_name for inner_type in self.dagster_types])
        )

    @property
    def inner_types(self) -> Sequence[DagsterType]:
        inner_types = self.dagster_types.copy()
        for t in self.dagster_types:
            inner_types.extend(t.inner_types)
        return inner_types

    @property
    def type_param_keys(self) -> Sequence[str]:
        return [dt.key for dt in self.dagster_types]


def create_typed_union(*dagster_type_args: object) -> DagsterType:
    if any(is_generic_output_annotation(arg) for arg in dagster_type_args):
        raise DagsterInvalidDefinitionError(
            "Output can not be a member of a Union. Use Output[Union[...]] instead."
        )
    if any(
        is_generic_materialize_result_annotation(arg) or arg == ObserveResult
        for arg in dagster_type_args
    ):
        raise DagsterInvalidDefinitionError(
            "MaterializeResult and ObserveResult can not be members of a Union."
        )
    if any(is_dynamic_output_annotation(arg) for arg in dagster_type_args):
        raise DagsterInvalidDefinitionError("DynamicOutput can not be used in a Union.")

    return _TypedPythonUnion(list(map(resolve_dagster_type, dagster_type_args)))
