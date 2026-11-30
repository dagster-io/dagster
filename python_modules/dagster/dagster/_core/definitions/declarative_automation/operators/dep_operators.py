from abc import abstractmethod
from collections.abc import Sequence
from typing import TYPE_CHECKING, AbstractSet, Any, Generic  # noqa: UP035

from dagster_shared.serdes import whitelist_for_serdes
from typing_extensions import Self

import dagster._check as check
from dagster._annotations import public
from dagster._core.asset_graph_view.asset_graph_view import U_EntityKey
from dagster._core.asset_graph_view.timing_metadata import TimingMetadata
from dagster._core.definitions.asset_key import AssetKey, EntityKey, T_EntityKey
from dagster._core.definitions.assets.graph.base_asset_graph import BaseAssetGraph, BaseAssetNode
from dagster._core.definitions.declarative_automation.automation_condition import (
    AutomationCondition,
    AutomationResult,
    BuiltinAutomationCondition,
    T_AutomationCondition,
)
from dagster._core.definitions.declarative_automation.automation_context import AutomationContext
from dagster._core.definitions.declarative_automation.serialized_objects import OperatorType
from dagster._record import copy, record
from dagster._utils.security import non_secure_md5_hash_str

if TYPE_CHECKING:
    from dagster._core.asset_graph_view.entity_subset import EntitySubset
    from dagster._core.definitions.asset_selection import AssetSelection


@whitelist_for_serdes
@record
class EntityMatchesCondition(
    BuiltinAutomationCondition[T_EntityKey], Generic[T_EntityKey, U_EntityKey]
):
    key: U_EntityKey
    operand: AutomationCondition[U_EntityKey]

    @property
    def name(self) -> str:
        return self.key.to_user_string()  # ty: ignore[invalid-argument-type]

    @property
    def children(self) -> Sequence[AutomationCondition]:
        return [self.operand]

    async def evaluate(  # ty: ignore[invalid-method-override]
        self, context: AutomationContext[T_EntityKey]
    ) -> AutomationResult[T_EntityKey]:
        # if the key we're mapping to is a child of the key we're mapping from and is not
        # self-dependent, use the downstream mapping function, otherwise use upstream
        if (
            self.key in context.asset_graph.get(context.key).child_entity_keys  # ty: ignore[no-matching-overload]
            and self.key != context.key
        ):
            to_direction, from_direction = "down", "up"
        else:
            to_direction, from_direction = "up", "down"

        to_candidate_subset = context.candidate_subset.compute_mapped_subset(
            self.key, direction=to_direction
        )
        to_context = context.for_child_condition(
            child_condition=self.operand,
            child_indices=[0],
            candidate_subset=to_candidate_subset,
        )

        to_result = await to_context.evaluate_async()

        true_subset = to_result.true_subset.compute_mapped_subset(
            context.key, direction=from_direction
        )

        # Propagate timing metadata by mapping each timestamp's subset
        child_timing = to_result.timing_metadata
        mapped_timing = None
        if child_timing:
            mapped_timestamps = {}
            for ts, sub in child_timing.timestamps.items():
                mapped = sub.compute_mapped_subset(context.key, direction=from_direction)
                if not mapped.is_empty:
                    mapped_timestamps[ts] = mapped
            if mapped_timestamps:
                child_untimed = child_timing.get_untimed_subset(
                    to_result.true_subset, empty=to_context.get_empty_subset()
                )
                mapped_untimed = (
                    child_untimed.compute_mapped_subset(context.key, direction=from_direction)
                    if not child_untimed.is_empty
                    else None
                )
                if mapped_untimed is not None and mapped_untimed.is_empty:
                    mapped_untimed = None
                mapped_timing = TimingMetadata(
                    timestamps=mapped_timestamps,
                    untimed_subset=mapped_untimed,
                )

        return AutomationResult(
            context=context,
            true_subset=true_subset,
            child_results=[to_result],
            timing_metadata=mapped_timing,
        )

    @public
    def replace(
        self, old: AutomationCondition | str, new: T_AutomationCondition
    ) -> Self | T_AutomationCondition:
        """Replaces all instances of ``old`` across any sub-conditions with ``new``.

        If ``old`` is a string, then conditions with a label or name matching
        that string will be replaced.

        Args:
            old (Union[AutomationCondition, str]): The condition to replace.
            new (AutomationCondition): The condition to replace with.
        """
        return (
            new
            if old in [self, self.name, self.get_label()]
            else copy(self, operand=self.operand.replace(old, new))
        )


@record
class DepsAutomationCondition(BuiltinAutomationCondition[T_EntityKey]):
    operand: AutomationCondition

    # Should be AssetSelection, but this causes circular reference issues
    allow_selection: Any | None = None
    ignore_selection: Any | None = None

    resolves_virtual_deps: bool = False

    @property
    @abstractmethod
    def base_name(self) -> str: ...

    @property
    def name(self) -> str:
        name = self.base_name
        props = []
        if self.allow_selection is not None:
            props.append(f"allow_selection={self.allow_selection}")
        if self.ignore_selection is not None:
            props.append(f"ignore_selection={self.ignore_selection}")
        if self.resolves_virtual_deps:
            props.append("resolves_virtual_deps=True")

        if props:
            name += f"({','.join(props)})"
        return name

    @property
    def children(self) -> Sequence[AutomationCondition]:
        return [self.operand]

    @property
    def requires_cursor(self) -> bool:
        return False

    def get_node_unique_id(
        self,
        *,
        parent_unique_id: str | None,
        index: int | None,
        target_key: EntityKey | None,
    ) -> str:
        """Ignore allow_selection / ignore_selection for the cursor hash."""
        parts = [str(parent_unique_id), str(index), self.base_name]
        return non_secure_md5_hash_str("".join(parts).encode())

    @public
    def allow(self, selection: "AssetSelection") -> "DepsAutomationCondition":
        """Returns a copy of this condition that will only consider dependencies within the provided
        AssetSelection.
        """
        from dagster._core.definitions.asset_selection import AssetSelection

        check.inst_param(selection, "selection", AssetSelection)
        allow_selection = (
            selection if self.allow_selection is None else selection | self.allow_selection
        )
        return copy(self, allow_selection=allow_selection)

    @public
    def ignore(self, selection: "AssetSelection") -> "DepsAutomationCondition":
        """Returns a copy of this condition that will ignore dependencies within the provided
        AssetSelection.
        """
        from dagster._core.definitions.asset_selection import AssetSelection

        check.inst_param(selection, "selection", AssetSelection)
        ignore_selection = (
            selection if self.ignore_selection is None else selection | self.ignore_selection
        )
        return copy(self, ignore_selection=ignore_selection)

    def resolve_through_virtual(self, value: bool = True) -> "DepsAutomationCondition":
        return copy(self, resolves_virtual_deps=value)

    def _get_dep_keys(
        self, key: T_EntityKey, asset_graph: BaseAssetGraph[BaseAssetNode]
    ) -> AbstractSet[AssetKey]:
        dep_keys = (
            set(asset_graph.get_non_virtual_ancestor_keys(key))  # ty: ignore[invalid-argument-type]
            if self.resolves_virtual_deps
            else {k for k in asset_graph.get(key).parent_entity_keys if isinstance(k, AssetKey)}
        )
        if self.allow_selection is not None:
            dep_keys &= self.allow_selection.resolve(asset_graph, allow_missing=True)
        if self.ignore_selection is not None:
            dep_keys -= self.ignore_selection.resolve(asset_graph, allow_missing=True)
        return dep_keys

    def _merge_timing_metadata(
        self,
        results: Sequence[AutomationResult[T_EntityKey]],
        true_subset: "EntitySubset[T_EntityKey]",
        empty: "EntitySubset[T_EntityKey]",
    ) -> TimingMetadata[T_EntityKey] | None:
        """Merge timing metadata across multiple dep results and restrict to true_subset."""
        if true_subset.is_empty:
            return None
        merged = TimingMetadata.merge([result.timing_metadata for result in results])
        restricted = merged.restrict_to_subset(true_subset) if merged else None
        if restricted is None:
            return None
        untimed = empty
        for result in results:
            untimed = untimed.compute_union(
                TimingMetadata.get_untimed_subset_for_result(
                    result.timing_metadata, result.true_subset, empty=empty
                )
            )
        return restricted.with_untimed_subset(untimed.compute_intersection(true_subset))

    @public
    def replace(
        self, old: AutomationCondition | str, new: T_AutomationCondition
    ) -> Self | T_AutomationCondition:
        """Replaces all instances of ``old`` across any sub-conditions with ``new``.

        If ``old`` is a string, then conditions with a label or name matching
        that string will be replaced.

        Args:
            old (Union[AutomationCondition, str]): The condition to replace.
            new (AutomationCondition): The condition to replace with.
        """
        return (
            new
            if old in [self, self.name, self.get_label()]
            else copy(self, operand=self.operand.replace(old, new))
        )


@whitelist_for_serdes
class AnyDepsCondition(DepsAutomationCondition[T_EntityKey]):
    @property
    def base_name(self) -> str:
        return "ANY_DEPS_MATCH"

    @property
    def operator_type(self) -> OperatorType:
        return "or"

    async def evaluate(  # ty: ignore[invalid-method-override]
        self, context: AutomationContext[T_EntityKey]
    ) -> AutomationResult[T_EntityKey]:
        dep_results = []
        true_subset = context.get_empty_subset()

        for i, dep_key in enumerate(sorted(self._get_dep_keys(context.key, context.asset_graph))):
            dep_result = await context.for_child_condition(  # ty: ignore[invalid-argument-type]
                child_condition=EntityMatchesCondition(key=dep_key, operand=self.operand),
                child_indices=[  # Prefer a non-indexed ID in case asset keys move around, but fall back to the indexed one for back-compat
                    None,
                    i,
                ],
                candidate_subset=context.candidate_subset,  # ty: ignore[invalid-argument-type]
            ).evaluate_async()
            dep_results.append(dep_result)
            true_subset = true_subset.compute_union(dep_result.true_subset)  # ty: ignore[invalid-argument-type]

        true_subset = context.candidate_subset.compute_intersection(true_subset)

        return AutomationResult(
            context,
            true_subset=true_subset,  # ty: ignore[invalid-argument-type]
            child_results=dep_results,
            timing_metadata=self._merge_timing_metadata(
                dep_results, true_subset, empty=context.get_empty_subset()
            ),  # ty: ignore[invalid-argument-type]
        )


@whitelist_for_serdes
class AllDepsCondition(DepsAutomationCondition[T_EntityKey]):
    @property
    def base_name(self) -> str:
        return "ALL_DEPS_MATCH"

    @property
    def operator_type(self) -> OperatorType:
        return "and"

    async def evaluate(  # ty: ignore[invalid-method-override]
        self, context: AutomationContext[T_EntityKey]
    ) -> AutomationResult[T_EntityKey]:
        dep_results = []
        true_subset = context.candidate_subset

        for i, dep_key in enumerate(sorted(self._get_dep_keys(context.key, context.asset_graph))):
            dep_result = await context.for_child_condition(  # ty: ignore[invalid-argument-type]
                child_condition=EntityMatchesCondition(key=dep_key, operand=self.operand),
                child_indices=[  # Prefer a non-indexed ID in case asset keys move around, but fall back to the indexed one for back-compat
                    None,
                    i,
                ],
                candidate_subset=context.candidate_subset,  # ty: ignore[invalid-argument-type]
            ).evaluate_async()
            dep_results.append(dep_result)
            true_subset = true_subset.compute_intersection(dep_result.true_subset)  # ty: ignore[invalid-argument-type]

        return AutomationResult(
            context,
            true_subset=true_subset,
            child_results=dep_results,
            timing_metadata=self._merge_timing_metadata(
                dep_results, true_subset, empty=context.get_empty_subset()
            ),
        )
