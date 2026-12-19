from collections.abc import Mapping, Sequence
from typing import Generic

from dagster._core.asset_graph_view.entity_subset import EntitySubset
from dagster._core.definitions.asset_key import T_EntityKey
from dagster._record import record


@record
class TimingMetadata(Generic[T_EntityKey]):
    """Encapsulates per-timestamp entity subsets from an AutomationResult.

    Stores a mapping from event timestamp to the EntitySubset that occurred at that
    timestamp, plus an optional subset of entities that also matched an untimed
    branch. Used by SinceCondition to make timestamp-precise decisions when both
    trigger and reset conditions fire on the same evaluation tick.
    """

    timestamps: Mapping[float, EntitySubset[T_EntityKey]]
    untimed_subset: EntitySubset | None = None

    @classmethod
    def merge(
        cls,
        timings: Sequence["TimingMetadata[T_EntityKey] | None"],
    ) -> "TimingMetadata[T_EntityKey] | None":
        """Merge multiple TimingMetadata objects by unioning subsets per timestamp."""
        merged: dict[float, EntitySubset[T_EntityKey]] = {}
        merged_untimed: EntitySubset[T_EntityKey] | None = None
        for timing in timings:
            if not timing:
                continue
            for ts, sub in timing.timestamps.items():
                if sub.is_empty:
                    continue
                merged[ts] = merged[ts].compute_union(sub) if ts in merged else sub
            if timing.untimed_subset is not None and not timing.untimed_subset.is_empty:
                merged_untimed = (
                    merged_untimed.compute_union(timing.untimed_subset)
                    if merged_untimed is not None
                    else timing.untimed_subset
                )
        return cls(timestamps=merged, untimed_subset=merged_untimed) if merged else None

    def with_untimed_subset(
        self, untimed_subset: EntitySubset[T_EntityKey] | None
    ) -> "TimingMetadata[T_EntityKey]":
        """Returns a copy with ``untimed_subset`` set (normalized to None when empty)."""
        normalized = (
            untimed_subset if untimed_subset is not None and not untimed_subset.is_empty else None
        )
        return TimingMetadata(timestamps=self.timestamps, untimed_subset=normalized)

    def restrict_to_subset(
        self, subset: EntitySubset[T_EntityKey]
    ) -> "TimingMetadata[T_EntityKey] | None":
        """Returns a copy restricted to entities in ``subset``, or None if none remain."""
        if subset.is_empty:
            return None
        restricted: dict[float, EntitySubset[T_EntityKey]] = {}
        for ts, sub in self.timestamps.items():
            intersected = sub.compute_intersection(subset)
            if not intersected.is_empty:
                restricted[ts] = intersected
        if not restricted:
            return None
        restricted_untimed = (
            self.untimed_subset.compute_intersection(subset)
            if self.untimed_subset is not None
            else None
        )
        if restricted_untimed is not None and restricted_untimed.is_empty:
            restricted_untimed = None
        return TimingMetadata(timestamps=restricted, untimed_subset=restricted_untimed)

    def get_covered_subset(self, empty: EntitySubset[T_EntityKey]) -> EntitySubset[T_EntityKey]:
        """Returns the union of all entity subsets that have at least one timestamp."""
        covered = empty
        for sub in self.timestamps.values():
            covered = covered.compute_union(sub)
        return covered

    def get_untimed_subset(
        self,
        true_subset: EntitySubset[T_EntityKey],
        empty: EntitySubset[T_EntityKey],
    ) -> EntitySubset[T_EntityKey]:
        """Returns entities in ``true_subset`` that lack a timestamp or also matched an untimed branch."""
        if true_subset.is_empty:
            return empty
        uncovered = true_subset.compute_difference(self.get_covered_subset(empty))
        if self.untimed_subset is None:
            return uncovered
        return uncovered.compute_union(self.untimed_subset.compute_intersection(true_subset))

    @classmethod
    def get_untimed_subset_for_result(
        cls,
        timing: "TimingMetadata[T_EntityKey] | None",
        true_subset: EntitySubset[T_EntityKey],
        empty: EntitySubset[T_EntityKey],
    ) -> EntitySubset[T_EntityKey]:
        """Returns entities in ``true_subset`` with no timing metadata or an untimed branch match."""
        if true_subset.is_empty:
            return empty
        if timing is None:
            return true_subset
        return timing.get_untimed_subset(true_subset, empty=empty)

    @classmethod
    def merge_for_subsets(
        cls,
        timing_and_subsets: Sequence[
            tuple["TimingMetadata[T_EntityKey] | None", EntitySubset[T_EntityKey]]
        ],
        true_subset: EntitySubset[T_EntityKey],
        empty: EntitySubset[T_EntityKey],
    ) -> "TimingMetadata[T_EntityKey] | None":
        """Merge timing metadata across child results, restrict to ``true_subset``, and track
        entities matched by any untimed child or untimed branch within ``true_subset``.
        """
        if true_subset.is_empty:
            return None
        merged = cls.merge([timing for timing, _ in timing_and_subsets])
        restricted = merged.restrict_to_subset(true_subset) if merged else None
        if restricted is None:
            return None
        untimed = empty
        for timing, child_true_subset in timing_and_subsets:
            untimed = untimed.compute_union(
                cls.get_untimed_subset_for_result(timing, child_true_subset, empty=empty)
            )
        return restricted.with_untimed_subset(untimed.compute_intersection(true_subset))

    def subset_with_later_timestamps_than(
        self,
        other: "TimingMetadata[T_EntityKey]",
        empty: EntitySubset[T_EntityKey],
    ) -> EntitySubset[T_EntityKey]:
        """Returns the subset where self has a later timestamp than other."""
        other_covered = other.get_covered_subset(empty)
        if other.untimed_subset is not None:
            other_covered = other_covered.compute_difference(other.untimed_subset)
        if other_covered.is_empty:
            return empty

        result = empty
        for self_ts, self_subset in self.timestamps.items():
            to_add = self_subset.compute_intersection(other_covered)
            for other_ts, other_subset in other.timestamps.items():
                if other_ts >= self_ts:
                    to_add = to_add.compute_difference(other_subset)
            result = result.compute_union(to_add)
        return result
