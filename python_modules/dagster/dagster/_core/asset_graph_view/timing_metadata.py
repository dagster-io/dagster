from collections.abc import Mapping, Sequence
from typing import Generic

from dagster._core.asset_graph_view.entity_subset import EntitySubset
from dagster._core.definitions.asset_key import T_EntityKey
from dagster._record import record


@record
class TimingMetadata(Generic[T_EntityKey]):
    """Encapsulates per-timestamp entity subsets from an AutomationResult.

    Stores a mapping from event timestamp to the EntitySubset that occurred at that
    timestamp. Used by SinceCondition to make timestamp-precise decisions when both
    trigger and reset conditions fire on the same evaluation tick.
    """

    timestamps: Mapping[float, EntitySubset[T_EntityKey]]

    @classmethod
    def merge(
        cls,
        timings: Sequence["TimingMetadata[T_EntityKey] | None"],
    ) -> "TimingMetadata[T_EntityKey] | None":
        """Merge multiple TimingMetadata objects by unioning subsets per timestamp."""
        merged: dict[float, EntitySubset[T_EntityKey]] = {}
        for timing in timings:
            if not timing:
                continue
            for ts, sub in timing.timestamps.items():
                if sub.is_empty:
                    continue
                merged[ts] = merged[ts].compute_union(sub) if ts in merged else sub
        return cls(timestamps=merged) if merged else None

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
        return TimingMetadata(timestamps=restricted) if restricted else None

    def get_covered_subset(self, empty: EntitySubset[T_EntityKey]) -> EntitySubset[T_EntityKey]:
        """Returns the union of all entity subsets that have at least one timestamp."""
        covered = empty
        for sub in self.timestamps.values():
            covered = covered.compute_union(sub)
        return covered

    def subset_with_later_timestamps_than(
        self,
        other: "TimingMetadata[T_EntityKey]",
        empty: EntitySubset[T_EntityKey],
    ) -> EntitySubset[T_EntityKey]:
        """Returns the subset where self has a later timestamp than other."""
        other_covered = other.get_covered_subset(empty)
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
