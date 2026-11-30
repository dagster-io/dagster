import asyncio
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

from dagster_shared.record import replace
from dagster_shared.serdes import whitelist_for_serdes
from typing_extensions import Self

import dagster._check as check
from dagster._annotations import public
from dagster._core.asset_graph_view.entity_subset import EntitySubset
from dagster._core.definitions.asset_key import EntityKey, T_EntityKey
from dagster._core.definitions.declarative_automation.automation_condition import (
    AutomationCondition,
    AutomationResult,
    BuiltinAutomationCondition,
    T_AutomationCondition,
)
from dagster._core.definitions.declarative_automation.automation_context import AutomationContext
from dagster._core.definitions.declarative_automation.operators.utils import (
    has_allow_ignore,
    has_resolve_through_virtual,
)
from dagster._core.definitions.metadata import MetadataMapping
from dagster._core.definitions.metadata.metadata_value import FloatMetadataValue, IntMetadataValue
from dagster._record import copy, record

if TYPE_CHECKING:
    from dagster._core.definitions.asset_selection import AssetSelection


def _get_untimed_reset_subset(
    result: AutomationResult[T_EntityKey],
    empty: EntitySubset[T_EntityKey],
) -> EntitySubset[T_EntityKey]:
    """Returns entities where a reset branch fired without timing metadata.

    For OR-type resets (e.g. ``newly_updated() | custom_reset``), an entity matched by an
    untimed child must conservatively let reset win even if another child also matched it
    with a timestamp.
    """
    if result.true_subset.is_empty:
        return empty
    if (
        result.condition.operator_type == "or"
        and result.child_results
        and all(child.key == result.key for child in result.child_results)
    ):
        untimed = empty
        for child in result.child_results:
            untimed = untimed.compute_union(_get_untimed_reset_subset(child, empty))
        return untimed
    if result.timing_metadata is None:
        return result.true_subset
    return result.true_subset.compute_difference(result.timing_metadata.get_covered_subset(empty))


@record
class SinceConditionData:
    """Convenience class for manipulating metadata relevant to historical SinceCondition evaluations.
    Tracks the previous evaluation id and timestamp of the last evaluation where the trigger condition
    and reset conditions were true.
    """

    trigger_evaluation_id: int | None
    trigger_timestamp: float | None
    reset_evaluation_id: int | None
    reset_timestamp: float | None

    @staticmethod
    def from_metadata(metadata: MetadataMapping | None) -> "SinceConditionData":
        def _get_int(key: str) -> int | None:
            metadata_val = metadata.get(key, None) if metadata else None
            return metadata_val.value if isinstance(metadata_val, IntMetadataValue) else None

        def _get_float(key: str) -> float | None:
            metadata_val = metadata.get(key, None) if metadata else None
            return metadata_val.value if isinstance(metadata_val, FloatMetadataValue) else None

        return SinceConditionData(
            trigger_evaluation_id=_get_int("trigger_evaluation_id"),
            trigger_timestamp=_get_float("trigger_timestamp"),
            reset_evaluation_id=_get_int("reset_evaluation_id"),
            reset_timestamp=_get_float("reset_timestamp"),
        )

    def to_metadata(self) -> Mapping[str, IntMetadataValue | FloatMetadataValue]:
        return dict(
            trigger_evaluation_id=IntMetadataValue(self.trigger_evaluation_id),
            trigger_timestamp=FloatMetadataValue(self.trigger_timestamp),
            reset_evaluation_id=IntMetadataValue(self.reset_evaluation_id),
            reset_timestamp=FloatMetadataValue(self.reset_timestamp),
        )

    def update(
        self,
        evaluation_id: int,
        timestamp: float,
        trigger_result: AutomationResult,
        reset_result: AutomationResult,
    ) -> "SinceConditionData":
        updated = self
        if not trigger_result.true_subset.is_empty:
            updated = replace(
                updated, trigger_evaluation_id=evaluation_id, trigger_timestamp=timestamp
            )
        if not reset_result.true_subset.is_empty:
            updated = replace(updated, reset_evaluation_id=evaluation_id, reset_timestamp=timestamp)
        return updated


@whitelist_for_serdes
@record
class SinceCondition(BuiltinAutomationCondition[T_EntityKey]):
    trigger_condition: AutomationCondition[T_EntityKey]
    reset_condition: AutomationCondition[T_EntityKey]

    @property
    def name(self) -> str:
        return "SINCE"

    @property
    def children(self) -> Sequence[AutomationCondition[T_EntityKey]]:
        return [self.trigger_condition, self.reset_condition]

    def get_node_unique_id(
        self,
        *,
        parent_unique_id: str | None,
        index: int | None,
        target_key: EntityKey | None,
    ) -> str:
        # since conditions should have stable cursoring logic regardless of where they
        # exist in the broader condition tree, as they're always evaluated over the entire
        # subset
        return self._get_stable_unique_id(target_key)

    async def evaluate(  # ty: ignore[invalid-method-override]
        self, context: AutomationContext[T_EntityKey]
    ) -> AutomationResult[T_EntityKey]:
        # must evaluate child condition over the entire subset to avoid missing state transitions
        child_candidate_subset = context.asset_graph_view.get_full_subset(key=context.key)

        # compute result for trigger and reset conditions
        trigger_result, reset_result = await asyncio.gather(
            *[
                context.for_child_condition(
                    self.trigger_condition,
                    child_indices=[0],
                    candidate_subset=child_candidate_subset,
                ).evaluate_async(),
                context.for_child_condition(
                    self.reset_condition,
                    child_indices=[1],
                    candidate_subset=child_candidate_subset,
                ).evaluate_async(),
            ]
        )

        # take the previous subset that this was true for
        true_subset = context.previous_true_subset or context.get_empty_subset()

        trigger_timing = trigger_result.timing_metadata
        reset_timing = reset_result.timing_metadata

        # Step 1: Add all newly-true trigger partitions
        true_subset = true_subset.compute_union(trigger_result.true_subset)

        # Step 2: Remove all newly-true reset partitions
        true_subset = true_subset.compute_difference(reset_result.true_subset)

        # Step 3: Use TimingMetadata to re-add partitions where trigger fired after reset
        both = trigger_result.true_subset.compute_intersection(reset_result.true_subset)
        if not both.is_empty and trigger_timing and reset_timing:
            empty = context.get_empty_subset()
            untimed_reset = _get_untimed_reset_subset(reset_result, empty=empty)
            comparable = both.compute_difference(untimed_reset)
            if not comparable.is_empty:
                trigger_wins = trigger_timing.subset_with_later_timestamps_than(
                    reset_timing, empty=empty
                ).compute_intersection(comparable)
                true_subset = true_subset.compute_union(trigger_wins)

        # if anything changed since the previous evaluation, update the metadata
        condition_data = SinceConditionData.from_metadata(context.previous_metadata).update(
            context.evaluation_id,
            context.evaluation_time.timestamp(),
            trigger_result=trigger_result,
            reset_result=reset_result,
        )

        result_timing = (
            trigger_timing.restrict_to_subset(true_subset)
            if trigger_timing and not true_subset.is_empty
            else None
        )

        return AutomationResult(
            context=context,
            true_subset=true_subset,
            child_results=[trigger_result, reset_result],
            timing_metadata=result_timing,
            metadata=condition_data.to_metadata(),
        )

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
            else copy(
                self,
                trigger_condition=self.trigger_condition.replace(old, new),
                reset_condition=self.reset_condition.replace(old, new),
            )
        )

    @public
    def allow(self, selection: "AssetSelection") -> "SinceCondition":
        """Applies the ``.allow()`` method across all sub-conditions.

        This impacts any dep-related sub-conditions.

        Args:
            selection (AssetSelection): The selection to allow.
        """
        from dagster._core.definitions.asset_selection import AssetSelection

        check.inst_param(selection, "selection", AssetSelection)
        return copy(
            self,
            trigger_condition=self.trigger_condition.allow(selection)
            if has_allow_ignore(self.trigger_condition)
            else self.trigger_condition,
            reset_condition=self.reset_condition.allow(selection)
            if has_allow_ignore(self.reset_condition)
            else self.reset_condition,
        )

    @public
    def ignore(self, selection: "AssetSelection") -> "SinceCondition":
        """Applies the ``.ignore()`` method across all sub-conditions.

        This impacts any dep-related sub-conditions.

        Args:
            selection (AssetSelection): The selection to ignore.
        """
        from dagster._core.definitions.asset_selection import AssetSelection

        check.inst_param(selection, "selection", AssetSelection)
        return copy(
            self,
            trigger_condition=self.trigger_condition.ignore(selection)
            if has_allow_ignore(self.trigger_condition)
            else self.trigger_condition,
            reset_condition=self.reset_condition.ignore(selection)
            if has_allow_ignore(self.reset_condition)
            else self.reset_condition,
        )

    def resolve_through_virtual(self, value: bool = True) -> "SinceCondition":
        """Applies the ``.resolve_through_virtual()`` method across all sub-conditions.

        This impacts any dep-related sub-conditions.
        """
        return copy(
            self,
            trigger_condition=self.trigger_condition.resolve_through_virtual(value)
            if has_resolve_through_virtual(self.trigger_condition)
            else self.trigger_condition,
            reset_condition=self.reset_condition.resolve_through_virtual(value)
            if has_resolve_through_virtual(self.reset_condition)
            else self.reset_condition,
        )
