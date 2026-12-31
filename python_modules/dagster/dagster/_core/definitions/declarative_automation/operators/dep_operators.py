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

    async def evaluate(  # ty: ignore[incompatible-method-override]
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
            mapped_timing = TimingMetadata(
                timestamps={
                    ts: sub.compute_mapped_subset(context.key, direction=from_direction)
                    for ts, sub in child_timing.timestamps.items()
                }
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
class BaseDepsAutomationCondition(BuiltinAutomationCondition[T_EntityKey]):
    """Base class for conditions which are evaluated against the dependencies of a target,
    supporting `.allow()` / `.ignore()` scoping of which dependencies are considered.
    """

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
    def allow(self, selection: "AssetSelection") -> Self:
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
    def ignore(self, selection: "AssetSelection") -> Self:
        """Returns a copy of this condition that will ignore dependencies within the provided
        AssetSelection.
        """
        from dagster._core.definitions.asset_selection import AssetSelection

        check.inst_param(selection, "selection", AssetSelection)
        ignore_selection = (
            selection if self.ignore_selection is None else selection | self.ignore_selection
        )
        return copy(self, ignore_selection=ignore_selection)

    def resolve_through_virtual(self, value: bool = True) -> Self:
        return copy(self, resolves_virtual_deps=value)

    def _apply_dep_selections(
        self, dep_keys: AbstractSet[AssetKey], asset_graph: BaseAssetGraph[BaseAssetNode]
    ) -> AbstractSet[AssetKey]:
        if self.allow_selection is not None:
            dep_keys &= self.allow_selection.resolve(asset_graph, allow_missing=True)
        if self.ignore_selection is not None:
            dep_keys -= self.ignore_selection.resolve(asset_graph, allow_missing=True)
        return dep_keys

    def _get_dep_keys(
        self, key: T_EntityKey, asset_graph: BaseAssetGraph[BaseAssetNode]
    ) -> AbstractSet[AssetKey]:
        dep_keys = (
            set(asset_graph.get_non_virtual_ancestor_keys(key))  # ty: ignore[invalid-argument-type]
            if self.resolves_virtual_deps
            else {k for k in asset_graph.get(key).parent_entity_keys if isinstance(k, AssetKey)}
        )
        return self._apply_dep_selections(dep_keys, asset_graph)


@record
class DepsAutomationCondition(BaseDepsAutomationCondition[T_EntityKey]):
    """Base class for dependency conditions which evaluate an inner operand condition against
    each dependency of the target.
    """

    operand: AutomationCondition

    @property
    def children(self) -> Sequence[AutomationCondition]:
        return [self.operand]

    def _merge_timing_metadata(
        self,
        results: Sequence[AutomationResult[T_EntityKey]],
    ) -> TimingMetadata[T_EntityKey] | None:
        """Merge timing metadata across multiple dep results by unioning subsets per timestamp."""
        merged: dict[float, EntitySubset[T_EntityKey]] = {}
        for result in results:
            if not result.timing_metadata:
                continue
            for ts, sub in result.timing_metadata.timestamps.items():
                merged[ts] = merged[ts].compute_union(sub) if ts in merged else sub
        return TimingMetadata(timestamps=merged) if merged else None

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

    async def evaluate(  # ty: ignore[incompatible-method-override]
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
            timing_metadata=self._merge_timing_metadata(dep_results),  # ty: ignore[invalid-argument-type]
        )


@whitelist_for_serdes
class AllDepsCondition(DepsAutomationCondition[T_EntityKey]):
    @property
    def base_name(self) -> str:
        return "ALL_DEPS_MATCH"

    @property
    def operator_type(self) -> OperatorType:
        return "and"

    async def evaluate(  # ty: ignore[incompatible-method-override]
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

        return AutomationResult(context, true_subset=true_subset, child_results=dep_results)  # ty: ignore[invalid-argument-type]


@whitelist_for_serdes
class AnyDepsRequiredButNonexistentCondition(BaseDepsAutomationCondition[T_EntityKey]):
    """Condition which is true for any candidate partition which requires at least one parent
    partition key which does not exist in that parent's PartitionsDefinition.

    Unlike other dependency conditions, this condition has no inner operand: an inner condition
    would need to be evaluated against parent partitions which, by definition, cannot be
    represented in a subset of the parent's PartitionsDefinition.

    Only direct parents are considered; `resolves_virtual_deps` has no effect on this condition.
    For asset check targets, the direct parents are the checked asset and any additional deps.
    """

    @property
    def base_name(self) -> str:
        return "ANY_DEPS_REQUIRED_BUT_NONEXISTENT"

    @property
    def description(self) -> str:
        return "required parent partitions do not exist"

    async def evaluate(  # ty: ignore[invalid-method-override]
        self, context: AutomationContext[T_EntityKey]
    ) -> AutomationResult[T_EntityKey]:
        true_subset = context.get_empty_subset()

        if not context.candidate_subset.is_empty:
            # always walk the direct parents of the target (for check keys, the checked asset
            # and any additional deps): partition mappings are only defined along direct
            # dependency edges, so resolves_virtual_deps is a no-op for this condition
            dep_keys = self._apply_dep_selections(
                {
                    k
                    for k in context.asset_graph.get(context.key).parent_entity_keys
                    if isinstance(k, AssetKey)
                },
                context.asset_graph,
            )
            for dep_key in sorted(dep_keys):
                if (
                    not context.asset_graph.has(dep_key)
                    or context.asset_graph.get(dep_key).partitions_def is None
                ):
                    continue
                true_subset = true_subset.compute_union(
                    context.asset_graph_view.compute_child_subset_with_required_but_nonexistent_parents(
                        dep_key,
                        context.candidate_subset,  # ty: ignore[invalid-argument-type]
                    )
                )
            true_subset = context.candidate_subset.compute_intersection(true_subset)

        return AutomationResult(context, true_subset=true_subset)
