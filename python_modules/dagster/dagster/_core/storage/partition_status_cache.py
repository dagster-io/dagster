from collections.abc import Iterable, Sequence
from enum import Enum
from typing import TYPE_CHECKING, NamedTuple, Optional

from dagster_shared.serdes import deserialize_value
from dagster_shared.serdes.errors import DeserializationError

from dagster import (
    AssetKey,
    DagsterInstance,
    DagsterRunStatus,
    _check as check,
)
from dagster._core.asset_graph_view.asset_graph_view import AssetGraphView
from dagster._core.asset_graph_view.entity_subset import EntitySubset, _ValidatedEntitySubsetValue
from dagster._core.definitions.partitions.context import partition_loading_context
from dagster._core.definitions.partitions.definition import (
    DynamicPartitionsDefinition,
    MultiPartitionsDefinition,
    PartitionsDefinition,
    StaticPartitionsDefinition,
    TimeWindowPartitionsDefinition,
)
from dagster._core.definitions.partitions.subset import PartitionsSubset
from dagster._core.definitions.partitions.utils import MultiPartitionKey
from dagster._core.instance import DynamicPartitionsStore
from dagster._core.loader import LoadableBy, LoadingContext
from dagster._core.storage.dagster_run import FINISHED_STATUSES, RunsFilter
from dagster._core.storage.tags import (
    MULTIDIMENSIONAL_PARTITION_PREFIX,
    get_dimension_from_partition_tag,
)
from dagster._serdes import whitelist_for_serdes

if TYPE_CHECKING:
    from dagster._core.storage.event_log.base import AssetRecord


CACHEABLE_PARTITION_TYPES = (
    TimeWindowPartitionsDefinition,
    MultiPartitionsDefinition,
    StaticPartitionsDefinition,
    DynamicPartitionsDefinition,
)
RUN_FETCH_BATCH_SIZE = 100


class AssetPartitionStatus(Enum):
    """The status of asset partition."""

    MATERIALIZED = "MATERIALIZED"
    IN_PROGRESS = "IN_PROGRESS"
    FAILED = "FAILED"


def is_cacheable_partition_type(partitions_def: PartitionsDefinition) -> bool:
    check.inst_param(partitions_def, "partitions_def", PartitionsDefinition)
    if not isinstance(partitions_def, CACHEABLE_PARTITION_TYPES):
        return False
    if isinstance(partitions_def, MultiPartitionsDefinition):
        return all(
            is_cacheable_partition_type(dimension_def.partitions_def)
            for dimension_def in partitions_def.partitions_defs
        )
    return (
        partitions_def.name is not None
        if isinstance(partitions_def, DynamicPartitionsDefinition)
        else True
    )


@whitelist_for_serdes
class AssetStatusCacheValue(
    NamedTuple(
        "_AssetPartitionsStatusCacheValue",
        [
            ("latest_storage_id", int),
            ("partitions_def_id", str | None),
            ("serialized_materialized_partition_subset", str | None),
            ("serialized_failed_partition_subset", str | None),
            ("serialized_in_progress_partition_subset", str | None),
            ("earliest_in_progress_materialization_event_id", int | None),
        ],
    ),
    LoadableBy[tuple[AssetKey, PartitionsDefinition]],
):
    """Set of asset fields that reflect partition materialization status. This is used to display
    global partition status in the asset view.

    Properties:
        latest_storage_id (int): The latest evaluated storage id for the asset.
        partitions_def_id (Optional(str)): The serializable unique identifier for the partitions
            definition. When this value differs from the new partitions definition, this cache
            value needs to be recalculated. None if the asset is unpartitioned.
        serialized_materialized_partition_subset (Optional(str)): The serialized representation of the
            materialized partition subsets, up to the latest storage id. None if the asset is
            unpartitioned.
        serialized_failed_partition_subset (Optional(str)): The serialized representation of the failed
            partition subsets, up to the latest storage id. None if the asset is unpartitioned.
        serialized_in_progress_partition_subset (Optional(str)): The serialized representation of the
            in progress partition subsets, up to the latest storage id. None if the asset is unpartitioned.
        earliest_in_progress_materialization_event_id (Optional(int)): The event id of the earliest
            materialization planned event for a run that is still in progress. This is used to check
            on the status of runs that are still in progress.
    """

    def __new__(
        cls,
        latest_storage_id: int,
        partitions_def_id: str | None = None,
        serialized_materialized_partition_subset: str | None = None,
        serialized_failed_partition_subset: str | None = None,
        serialized_in_progress_partition_subset: str | None = None,
        earliest_in_progress_materialization_event_id: int | None = None,
    ):
        check.int_param(latest_storage_id, "latest_storage_id")
        check.opt_str_param(partitions_def_id, "partitions_def_id")
        check.opt_str_param(
            serialized_materialized_partition_subset, "serialized_materialized_partition_subset"
        )
        check.opt_str_param(
            serialized_failed_partition_subset, "serialized_failed_partition_subset"
        )
        check.opt_str_param(
            serialized_in_progress_partition_subset, "serialized_in_progress_partition_subset"
        )
        return super().__new__(
            cls,
            latest_storage_id,
            partitions_def_id,
            serialized_materialized_partition_subset,
            serialized_failed_partition_subset,
            serialized_in_progress_partition_subset,
            earliest_in_progress_materialization_event_id,
        )

    @staticmethod
    def from_db_string(db_string: str) -> Optional["AssetStatusCacheValue"]:
        if not db_string:
            return None

        try:
            cached_data = deserialize_value(db_string, AssetStatusCacheValue)
        except DeserializationError:
            return None

        return cached_data

    @classmethod
    def _blocking_batch_load(
        cls, keys: Iterable[tuple[AssetKey, PartitionsDefinition]], context: LoadingContext
    ) -> Iterable[Optional["AssetStatusCacheValue"]]:
        return context.instance.event_log_storage.get_asset_status_cache_values(keys, context)

    def deserialize_materialized_partition_subsets(
        self, partitions_def: PartitionsDefinition
    ) -> PartitionsSubset:
        if not self.serialized_materialized_partition_subset:
            return partitions_def.empty_subset()

        return partitions_def.deserialize_subset(self.serialized_materialized_partition_subset)

    def deserialize_failed_partition_subsets(
        self, partitions_def: PartitionsDefinition
    ) -> PartitionsSubset:
        if not self.serialized_failed_partition_subset:
            return partitions_def.empty_subset()

        return partitions_def.deserialize_subset(self.serialized_failed_partition_subset)

    def deserialize_in_progress_partition_subsets(
        self, partitions_def: PartitionsDefinition
    ) -> PartitionsSubset:
        if not self.serialized_in_progress_partition_subset:
            return partitions_def.empty_subset()

        return partitions_def.deserialize_subset(self.serialized_in_progress_partition_subset)

    def get_materialized_subset(
        self,
        asset_graph_view: AssetGraphView,
        asset_key: AssetKey,
        partitions_def: PartitionsDefinition,
    ) -> EntitySubset[AssetKey]:
        value = self.deserialize_materialized_partition_subsets(partitions_def)
        return EntitySubset(
            asset_graph_view, key=asset_key, value=_ValidatedEntitySubsetValue(value)
        )

    def get_failed_subset(
        self,
        asset_graph_view: AssetGraphView,
        asset_key: AssetKey,
        partitions_def: PartitionsDefinition,
    ) -> EntitySubset[AssetKey]:
        value = self.deserialize_failed_partition_subsets(partitions_def)
        return EntitySubset(
            asset_graph_view, key=asset_key, value=_ValidatedEntitySubsetValue(value)
        )

    def get_in_progress_subset(
        self,
        asset_graph_view: AssetGraphView,
        asset_key: AssetKey,
        partitions_def: PartitionsDefinition,
    ) -> EntitySubset[AssetKey]:
        value = self.deserialize_in_progress_partition_subsets(partitions_def)
        return EntitySubset(
            asset_graph_view, key=asset_key, value=_ValidatedEntitySubsetValue(value)
        )


def get_materialized_multipartitions(
    instance: DagsterInstance, asset_key: AssetKey, partitions_def: MultiPartitionsDefinition
) -> Sequence[str]:
    dimension_names = partitions_def.partition_dimension_names
    materialized_keys: list[MultiPartitionKey] = []
    for event_tags in instance.get_event_tags_for_asset(asset_key):
        event_partition_keys_by_dimension = {
            get_dimension_from_partition_tag(key): value
            for key, value in event_tags.items()
            if key.startswith(MULTIDIMENSIONAL_PARTITION_PREFIX)
        }

        if all(
            dimension_name in event_partition_keys_by_dimension.keys()
            for dimension_name in dimension_names
        ):
            materialized_keys.append(
                MultiPartitionKey(
                    {
                        dimension_names[0]: event_partition_keys_by_dimension[dimension_names[0]],
                        dimension_names[1]: event_partition_keys_by_dimension[dimension_names[1]],
                    }
                )
            )
    return materialized_keys


def get_validated_partition_keys(
    partitions_def: PartitionsDefinition,
    partition_keys: set[str],
):
    if not isinstance(
        partitions_def,
        (
            DynamicPartitionsDefinition,
            StaticPartitionsDefinition,
            MultiPartitionsDefinition,
            TimeWindowPartitionsDefinition,
        ),
    ):
        check.failed(f"Unexpected partitions definition type {partitions_def}")
    return partitions_def.filter_valid_partition_keys(partition_keys)


def _prune_subset_to_valid_partition_keys(
    partitions_def: PartitionsDefinition, subset: PartitionsSubset
) -> PartitionsSubset:
    """Drop keys that no longer exist in the partitions definition from a cached subset.

    Used when a dynamic partitions definition gains or loses partitions: the cached
    materialized/failed subsets stay valid for the partitions that still exist, so
    only the removed keys need to be pruned instead of rebuilding from the event log.
    """
    partition_keys = set(subset.get_partition_keys())
    valid_keys = set(get_validated_partition_keys(partitions_def, partition_keys))
    if valid_keys == partition_keys:
        return subset
    if not valid_keys:
        return partitions_def.empty_subset()
    return partitions_def.empty_subset().with_partition_keys(valid_keys)


def get_last_planned_storage_id(
    instance: DagsterInstance, asset_key: AssetKey, asset_record: Optional["AssetRecord"]
) -> int:
    if instance.event_log_storage.asset_records_have_last_planned_and_failed_materializations:
        return (
            (asset_record.asset_entry.last_planned_materialization_storage_id or 0)
            if asset_record
            else 0
        )

    info = instance.get_latest_planned_materialization_info(asset_key)
    if not info:
        return 0

    return info.storage_id


def _build_status_cache(
    instance: DagsterInstance,
    asset_key: AssetKey,
    partitions_def: PartitionsDefinition | None,
    stored_cache_value: AssetStatusCacheValue | None,
    asset_record: Optional["AssetRecord"],
) -> AssetStatusCacheValue | None:
    """This method refreshes the asset status cache for a given asset key. It recalculates
    the materialized partition subset for the asset key and updates the cache value.
    """
    last_materialization_storage_id = (
        asset_record.asset_entry.last_materialization_storage_id if asset_record else None
    )

    last_planned_materialization_storage_id = get_last_planned_storage_id(
        instance, asset_key, asset_record
    )

    latest_storage_id = max(
        last_materialization_storage_id or 0,
        last_planned_materialization_storage_id or 0,
    )
    if not latest_storage_id:
        return None

    if not partitions_def or not is_cacheable_partition_type(partitions_def):
        return AssetStatusCacheValue(latest_storage_id=latest_storage_id)

    # The stored cache was built against a different set of dynamic partition keys
    # (see get_and_update_asset_status_cache_value); its subsets need pruning to the
    # keys that still exist before they are reused.
    dynamic_partitions_changed = (
        stored_cache_value is not None
        and isinstance(partitions_def, DynamicPartitionsDefinition)
        and stored_cache_value.partitions_def_id
        != partitions_def.get_serializable_unique_identifier()
    )

    failed_subset = (
        partitions_def.deserialize_subset(stored_cache_value.serialized_failed_partition_subset)
        if stored_cache_value and stored_cache_value.serialized_failed_partition_subset
        else None
    )
    if failed_subset and dynamic_partitions_changed:
        failed_subset = _prune_subset_to_valid_partition_keys(partitions_def, failed_subset)

    cached_in_progress_cursor = (
        (
            stored_cache_value.earliest_in_progress_materialization_event_id - 1
            if stored_cache_value.earliest_in_progress_materialization_event_id
            else stored_cache_value.latest_storage_id
        )
        if stored_cache_value
        else None
    )

    if stored_cache_value:
        # fetch the incremental new materialized partitions, and update the cached materialized
        # subset
        new_partitions = set()
        if (
            last_materialization_storage_id
            and last_materialization_storage_id > stored_cache_value.latest_storage_id
        ):
            new_partitions = get_validated_partition_keys(
                partitions_def,
                instance.get_materialized_partitions(
                    asset_key, after_cursor=stored_cache_value.latest_storage_id
                ),
            )

        materialized_subset: PartitionsSubset = (
            partitions_def.deserialize_subset(
                stored_cache_value.serialized_materialized_partition_subset
            )
            if stored_cache_value.serialized_materialized_partition_subset
            else partitions_def.empty_subset()
        )

        if dynamic_partitions_changed:
            materialized_subset = _prune_subset_to_valid_partition_keys(
                partitions_def, materialized_subset
            )

        if new_partitions:
            materialized_subset = materialized_subset.with_partition_keys(new_partitions)

        if failed_subset and new_partitions:
            failed_subset = failed_subset - partitions_def.empty_subset().with_partition_keys(
                new_partitions
            )

    else:
        materialized_subset = partitions_def.empty_subset().with_partition_keys(
            get_validated_partition_keys(
                partitions_def,
                instance.get_materialized_partitions(asset_key),
            )
        )

    (
        failed_subset,
        in_progress_subset,
        earliest_in_progress_materialization_event_id,
    ) = build_failed_and_in_progress_partition_subset(
        instance,
        asset_key,
        partitions_def,
        last_planned_materialization_storage_id=last_planned_materialization_storage_id,
        failed_subset=failed_subset,
        after_storage_id=cached_in_progress_cursor,
    )

    return AssetStatusCacheValue(
        latest_storage_id=latest_storage_id,
        partitions_def_id=partitions_def.get_serializable_unique_identifier(),
        serialized_materialized_partition_subset=materialized_subset.serialize(),
        serialized_failed_partition_subset=failed_subset.serialize(),
        serialized_in_progress_partition_subset=in_progress_subset.serialize(),
        earliest_in_progress_materialization_event_id=earliest_in_progress_materialization_event_id,
    )


def build_failed_and_in_progress_partition_subset(
    instance: DagsterInstance,
    asset_key: AssetKey,
    partitions_def: PartitionsDefinition,
    last_planned_materialization_storage_id: int,
    failed_subset: PartitionsSubset[str] | None = None,
    after_storage_id: int | None = None,
) -> tuple[PartitionsSubset, PartitionsSubset, int | None]:
    in_progress_partitions: set[str] = set()

    incomplete_materializations = {}

    failed_subset = failed_subset or partitions_def.empty_subset()

    # Fetch incomplete materializations if there have been any planned materializations since the
    # cursor
    if last_planned_materialization_storage_id and (
        not after_storage_id or last_planned_materialization_storage_id > after_storage_id
    ):
        incomplete_materializations = instance.event_log_storage.get_latest_asset_partition_materialization_attempts_without_materializations(
            asset_key, after_storage_id=after_storage_id
        )

    failed_partitions: set[str] = set()

    cursor = None
    if incomplete_materializations:
        to_fetch = list(set([run_id for run_id, _event_id in incomplete_materializations.values()]))
        finished_runs = {}
        unfinished_runs = {}

        while to_fetch:
            chunk = to_fetch[:RUN_FETCH_BATCH_SIZE]
            to_fetch = to_fetch[RUN_FETCH_BATCH_SIZE:]
            for r in instance.get_runs(filters=RunsFilter(run_ids=chunk)):
                if r.status in FINISHED_STATUSES:
                    finished_runs[r.run_id] = r.status
                else:
                    unfinished_runs[r.run_id] = r.status

        for partition, (run_id, event_id) in incomplete_materializations.items():
            if run_id in finished_runs:
                status = finished_runs.get(run_id)
                if status == DagsterRunStatus.FAILURE:
                    failed_partitions.add(partition)
            elif run_id in unfinished_runs:
                in_progress_partitions.add(partition)
                # If the run is not finished, keep track of the event id so we can check on it next time
                if cursor is None or event_id < cursor:
                    cursor = event_id
            else:
                # Runs that are neither finished nor unfinished must have been deleted, so are
                # considered neither in-progress nor failed
                pass

    if failed_partitions:
        failed_subset = failed_subset.with_partition_keys(
            get_validated_partition_keys(partitions_def, failed_partitions)
        )

    return (
        failed_subset,
        (
            partitions_def.empty_subset().with_partition_keys(
                get_validated_partition_keys(partitions_def, in_progress_partitions)
            )
            if in_progress_partitions
            else partitions_def.empty_subset()
        ),
        cursor,
    )


def get_and_update_asset_status_cache_value(
    instance: DagsterInstance,
    asset_key: AssetKey,
    partitions_def: PartitionsDefinition | None,
    dynamic_partitions_loader: DynamicPartitionsStore | None = None,
    loading_context: LoadingContext | None = None,
) -> AssetStatusCacheValue | None:
    from dagster._core.storage.event_log.base import AssetRecord

    with partition_loading_context(None, dynamic_partitions_loader or instance):
        if loading_context:
            asset_record = AssetRecord.blocking_get(loading_context, asset_key)
        else:
            asset_record = next(iter(instance.get_asset_records(asset_keys=[asset_key])), None)

        if asset_record is None:
            stored_cache_value = None
        else:
            stored_cache_value = asset_record.asset_entry.cached_status

        # A dynamic partitions definition's identifier is derived from its current
        # partition keys, so adding a partition changes the id even though the
        # cached subsets remain valid for the partitions that already existed.
        # Reuse the cache in that case (pruning any removed keys in
        # _build_status_cache) instead of rebuilding it from the full event log.
        use_cached_value = stored_cache_value and partitions_def and (
            stored_cache_value.partitions_def_id
            == partitions_def.get_serializable_unique_identifier()
            or isinstance(partitions_def, DynamicPartitionsDefinition)
        )
        updated_cache_value = _build_status_cache(
            instance=instance,
            asset_key=asset_key,
            partitions_def=partitions_def,
            stored_cache_value=stored_cache_value if use_cached_value else None,
            asset_record=asset_record,
        )
        if (
            updated_cache_value is not None
            and instance.event_log_storage.can_write_asset_status_cache()
            and updated_cache_value != stored_cache_value
        ):
            instance.update_asset_cached_status_data(asset_key, updated_cache_value)

        return updated_cache_value


async def get_partition_subsets(
    instance: DagsterInstance,
    loading_context: LoadingContext,
    asset_key: AssetKey,
    dynamic_partitions_loader: DynamicPartitionsStore,
    partitions_def: PartitionsDefinition | None = None,
) -> tuple[PartitionsSubset | None, PartitionsSubset | None, PartitionsSubset | None]:
    """Returns a tuple of PartitionSubset objects: the first is the materialized partitions,
    the second is the failed partitions, and the third are in progress.
    """
    from dagster._core.storage.event_log.base import AssetRecord

    if not partitions_def:
        return None, None, None

    with partition_loading_context(None, dynamic_partitions_loader or instance):
        if instance.can_read_asset_status_cache() and is_cacheable_partition_type(partitions_def):
            # When the "cached_status_data" column exists in storage, update the column to contain
            # the latest partition status values
            updated_cache_value = await AssetStatusCacheValue.gen(
                loading_context, (asset_key, partitions_def)
            )

            materialized_subset = (
                updated_cache_value.deserialize_materialized_partition_subsets(partitions_def)
                if updated_cache_value
                else partitions_def.empty_subset()
            )
            failed_subset = (
                updated_cache_value.deserialize_failed_partition_subsets(partitions_def)
                if updated_cache_value
                else partitions_def.empty_subset()
            )
            in_progress_subset = (
                updated_cache_value.deserialize_in_progress_partition_subsets(partitions_def)
                if updated_cache_value
                else partitions_def.empty_subset()
            )

            return materialized_subset, failed_subset, in_progress_subset

        else:
            # If the partition status can't be cached, fetch partition status from storage
            if isinstance(partitions_def, MultiPartitionsDefinition):
                materialized_keys = get_materialized_multipartitions(
                    instance, asset_key, partitions_def
                )
            else:
                materialized_keys = instance.get_materialized_partitions(asset_key)

            validated_keys = get_validated_partition_keys(partitions_def, set(materialized_keys))

            materialized_subset = (
                partitions_def.empty_subset().with_partition_keys(validated_keys)
                if validated_keys
                else partitions_def.empty_subset()
            )

            asset_record = AssetRecord.blocking_get(loading_context, asset_key)

            failed_subset, in_progress_subset, _ = build_failed_and_in_progress_partition_subset(
                instance,
                asset_key,
                partitions_def,
                last_planned_materialization_storage_id=get_last_planned_storage_id(
                    instance, asset_key, asset_record
                ),
            )

            return materialized_subset, failed_subset, in_progress_subset
