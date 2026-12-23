import os
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence, Set
from typing import TYPE_CHECKING, AbstractSet, Annotated, NamedTuple, Optional  # noqa: UP035

from dagster_shared.record import ImportFrom, record

import dagster._check as check
from dagster._annotations import public
from dagster._core.assets import AssetDetails
from dagster._core.definitions.asset_checks.asset_check_spec import AssetCheckKey
from dagster._core.definitions.data_version import DATA_VERSION_TAG
from dagster._core.definitions.events import AssetKey
from dagster._core.definitions.freshness import FreshnessStateRecord
from dagster._core.definitions.partitions.definition import PartitionsDefinition
from dagster._core.event_api import (
    AssetEventType,
    AssetRecordsFilter,
    EventHandlerFn,
    EventLogCursor,
    EventLogRecord,
    EventRecordsFilter,
    EventRecordsResult,
    PartitionKeyFilter,
    RunStatusChangeRecordsFilter,
)
from dagster._core.events import DagsterEventType
from dagster._core.execution.stats import (
    RUN_STATS_EVENT_TYPES,
    STEP_STATS_EVENT_TYPES,
    RunStepKeyStatsSnapshot,
    build_run_stats_from_events,
    build_run_step_stats_from_events,
)
from dagster._core.instance import MayHaveInstanceWeakref, T_DagsterInstance
from dagster._core.instance.config import PoolConfig
from dagster._core.loader import LoadableBy, LoadingContext
from dagster._core.storage.asset_check_execution_record import (
    AssetCheckExecutionRecord,
    AssetCheckExecutionRecordStatus,
    AssetCheckPartitionInfo,
)
from dagster._core.storage.dagster_run import DagsterRunStatsSnapshot, DagsterRunStatus
from dagster._core.storage.partition_status_cache import get_and_update_asset_status_cache_value
from dagster._core.storage.sql import AlembicVersion
from dagster._core.storage.tags import MULTIDIMENSIONAL_PARTITION_PREFIX
from dagster._core.types.pagination import PaginatedResults
from dagster._utils import PrintFn
from dagster._utils.concurrency import ConcurrencyClaimStatus, ConcurrencyKeyInfo
from dagster._utils.storage import get_materialization_chunk_size
from dagster._utils.tags import get_boolean_tag_value
from dagster._utils.warnings import deprecation_warning

if TYPE_CHECKING:
    from dagster._core.events.log import EventLogEntry
    from dagster._core.storage.asset_check_state import AssetCheckState
    from dagster._core.storage.partition_status_cache import AssetStatusCacheValue


class EventLogConnection(NamedTuple):
    records: Sequence[EventLogRecord]
    cursor: str
    has_more: bool


@record
class AssetEntry:
    asset_key: AssetKey
    last_materialization_record: EventLogRecord | None = None
    last_run_id: str | None = None
    asset_details: AssetDetails | None = None
    cached_status: (
        Annotated[
            "AssetStatusCacheValue", ImportFrom("dagster._core.storage.partition_status_cache")
        ]
        | None
    ) = None
    # Below are optional fields which can be used for more performant
    # queries if the underlying storage supports it
    last_observation_record: EventLogRecord | None = None
    last_planned_materialization_storage_id: int | None = None
    last_planned_materialization_run_id: str | None = None
    last_failed_to_materialize_record: EventLogRecord | None = None
    is_writing_failures: bool = False
    last_skipped_materialize_record: EventLogRecord | None = None

    @property
    def last_materialization(self) -> Optional["EventLogEntry"]:
        if self.last_materialization_record is None:
            return None
        return self.last_materialization_record.event_log_entry

    @property
    def last_observation(self) -> Optional["EventLogEntry"]:
        if self.last_observation_record is None:
            return None
        return self.last_observation_record.event_log_entry

    @property
    def last_observation_storage_id(self) -> int | None:
        if self.last_observation_record is None:
            return None
        return self.last_observation_record.storage_id

    @property
    def last_materialization_storage_id(self) -> int | None:
        if self.last_materialization_record is None:
            return None
        return self.last_materialization_record.storage_id

    @property
    def last_failed_to_materialize_entry(self) -> Optional["EventLogEntry"]:
        if self.last_failed_to_materialize_record is None:
            return None
        return self.last_failed_to_materialize_record.event_log_entry

    @property
    def last_failed_to_materialize_storage_id(self) -> int | None:
        if self.last_failed_to_materialize_record is None:
            return None
        return self.last_failed_to_materialize_record.storage_id

    @property
    def last_event_storage_id(self) -> int | None:
        """Get the storage id of the latest event for this asset."""
        event_ids = [
            self.last_materialization_storage_id,
            self.last_observation_storage_id,
            self.last_failed_to_materialize_storage_id,
            self.last_planned_materialization_storage_id,
        ]
        event_ids = [event_id for event_id in event_ids if event_id is not None]
        return max(event_ids) if event_ids else None


@public
@record
class AssetRecord(
    LoadableBy[AssetKey],
):
    """Internal representation of an asset record, as stored in a :py:class:`~dagster._core.storage.event_log.EventLogStorage`.

    Users should not invoke this class directly.
    """

    storage_id: int
    asset_entry: AssetEntry

    @classmethod
    def _blocking_batch_load(
        cls, keys: Iterable[AssetKey], context: LoadingContext
    ) -> Iterable[Optional["AssetRecord"]]:
        records_by_key = {
            record.asset_entry.asset_key: record
            for record in context.instance.get_asset_records(list(keys))
        }
        return [records_by_key.get(key) for key in keys]


@record
class AssetCheckSummaryRecord(
    LoadableBy[AssetCheckKey],
):
    asset_check_key: AssetCheckKey
    last_check_execution_record: AssetCheckExecutionRecord | None
    last_run_id: str | None
    last_completed_check_execution_record: AssetCheckExecutionRecord | None

    @classmethod
    def _blocking_batch_load(
        cls, keys: Iterable[AssetCheckKey], context: LoadingContext
    ) -> Iterable[Optional["AssetCheckSummaryRecord"]]:
        records_by_key = context.instance.event_log_storage.get_asset_check_summary_records(
            list(keys)
        )
        return [records_by_key[key] for key in keys]

    @property
    def last_completed_run_id(self) -> str | None:
        return (
            self.last_completed_check_execution_record.run_id
            if self.last_completed_check_execution_record
            else None
        )


@record
class AssetEventSummaryRecord:
    """An asset event projected onto its indexed columns, without the serialized payload."""

    storage_id: int
    run_id: str | None
    asset_key: AssetKey
    partition: str | None
    timestamp: float


@record
class PlannedMaterializationInfo(LoadableBy[AssetKey]):
    """Internal representation of an planned materialization event, containing storage_id / run_id.

    Users should not invoke this class directly.
    """

    storage_id: int
    run_id: str

    @classmethod
    def _blocking_batch_load(
        cls, keys: Iterable[AssetKey], context: LoadingContext
    ) -> Iterable[Optional["PlannedMaterializationInfo"]]:
        keys = list(keys)
        records_by_key = (
            context.instance.event_log_storage.get_latest_planned_materialization_info_for_keys(
                keys
            )
        )
        return [records_by_key.get(key) for key in keys]


@record
class PoolLimit:
    name: str
    limit: int
    from_default: bool


@public
class EventLogStorage(ABC, MayHaveInstanceWeakref[T_DagsterInstance]):
    """Abstract base class for storing structured event logs from pipeline runs.

    Note that event log storages using SQL databases as backing stores should implement
    :py:class:`~dagster._core.storage.event_log.SqlEventLogStorage`.

    Users should not directly instantiate concrete subclasses of this class; they are instantiated
    by internal machinery when ``dagster-webserver`` and ``dagster-graphql`` load, based on the values in the
    ``dagster.yaml`` file in ``$DAGSTER_HOME``. Configuration of concrete subclasses of this class
    should be done by setting values in that file.
    """

    def get_logs_for_run(
        self,
        run_id: str,
        cursor: str | int | None = None,
        of_type: DagsterEventType | set[DagsterEventType] | None = None,
        limit: int | None = None,
        ascending: bool = True,
    ) -> Sequence["EventLogEntry"]:
        """Get all of the logs corresponding to a run.

        Args:
            run_id (str): The id of the run for which to fetch logs.
            cursor (Optional[Union[str, int]]): Cursor value to track paginated queries.  Legacy
                support for integer offset cursors.
            of_type (Optional[DagsterEventType]): the dagster event type to filter the logs.
            limit (Optional[int]): Max number of records to return.
        """
        if isinstance(cursor, int):
            deprecation_warning(
                "Integer cursor values in `get_logs_for_run`",
                "1.8.0",
                "You can instead construct a storage_id-based string cursor e.g. `cursor = EventLogCursor.from_storage_id(storage_id).to_string()`",
            )
            cursor = EventLogCursor.from_offset(cursor + 1).to_string()
        records = self.get_records_for_run(
            run_id, cursor, of_type, limit, ascending=ascending
        ).records
        return [record.event_log_entry for record in records]

    @abstractmethod
    def get_records_for_run(
        self,
        run_id: str,
        cursor: str | None = None,
        of_type: DagsterEventType | set[DagsterEventType] | None = None,
        limit: int | None = None,
        ascending: bool = True,
    ) -> EventLogConnection:
        """Get all of the event log records corresponding to a run.

        Args:
            run_id (str): The id of the run for which to fetch logs.
            cursor (Optional[str]): Cursor value to track paginated queries.
            of_type (Optional[DagsterEventType]): the dagster event type to filter the logs.
            limit (Optional[int]): Max number of records to return.
        """

    def get_asset_partitions_for_run(
        self,
        run_id: str,
        of_type: DagsterEventType | set[DagsterEventType] | None = None,
    ) -> Mapping[AssetKey, Set[str | None]]:
        """Get the distinct asset partitions targeted by a run's asset events.

        Maps each asset key to the partitions it was recorded with, using None for events on
        unpartitioned assets. Prefer this over scanning `get_records_for_run` when only the
        keys and partitions are needed: storages can answer it without deserializing event
        records, so the cost is bounded by the number of distinct asset partitions rather
        than by the number of events.

        Args:
            run_id (str): The id of the run for which to fetch asset partitions.
            of_type (Optional[DagsterEventType]): the dagster event type to filter the events.
        """
        partitions_by_asset_key: dict[AssetKey, set[str | None]] = defaultdict(set)
        for event_record in self._page_records_for_run(run_id, of_type):
            if event_record.asset_key:
                partitions_by_asset_key[event_record.asset_key].add(event_record.partition_key)
        return partitions_by_asset_key

    def get_asset_keys_for_run(
        self,
        run_id: str,
        of_type: DagsterEventType | set[DagsterEventType] | None = None,
    ) -> Set[AssetKey]:
        """Get the distinct asset keys targeted by a run's asset events."""
        return self.get_asset_partitions_for_run(run_id, of_type).keys()

    def get_asset_event_summary_records(
        self,
        event_type: AssetEventType,
        asset_key: AssetKey | None = None,
        run_id: str | None = None,
        storage_ids: Sequence[int] | None = None,
        after_storage_id: int | None = None,
        before_storage_id: int | None = None,
        limit: int | None = None,
        ascending: bool = False,
    ) -> Sequence[AssetEventSummaryRecord]:
        """Get asset events projected onto their indexed columns, without their payloads.

        Like `get_asset_partitions_for_run`, but keeps each event as its own row and carries
        the storage id, run id and timestamp along with the key and partition. Prefer this
        over the record APIs when the payload is not needed: storages can answer it without
        deserializing anything.

        Args:
            event_type (AssetEventType): the asset event type to fetch.
            asset_key (Optional[AssetKey]): only return events for this asset.
            run_id (Optional[str]): only return events emitted by this run.
            storage_ids (Optional[Sequence[int]]): only return events with these storage ids.
            after_storage_id (Optional[int]): only return events with a greater storage id.
            before_storage_id (Optional[int]): only return events with a lesser storage id.
            limit (Optional[int]): Max number of rows to return.
            ascending (bool): whether to order by ascending storage id.
        """
        if run_id is not None:
            records = self._page_records_for_run(run_id, event_type)
        else:
            records = self._page_event_records(
                EventRecordsFilter(
                    event_type=event_type,
                    asset_key=asset_key,
                    storage_ids=storage_ids,
                    after_cursor=after_storage_id,
                    before_cursor=before_storage_id,
                ),
                limit=limit,
                ascending=ascending,
            )

        storage_id_set = set(storage_ids) if storage_ids is not None else None
        summary_records = [
            AssetEventSummaryRecord(
                storage_id=record.storage_id,
                run_id=record.run_id,
                asset_key=check.not_none(record.asset_key),
                partition=record.partition_key,
                timestamp=record.timestamp,
            )
            for record in records
            if record.asset_key
            and (asset_key is None or record.asset_key == asset_key)
            and (storage_id_set is None or record.storage_id in storage_id_set)
            and (after_storage_id is None or record.storage_id > after_storage_id)
            and (before_storage_id is None or record.storage_id < before_storage_id)
        ]
        summary_records.sort(key=lambda summary: summary.storage_id, reverse=not ascending)
        return summary_records[:limit] if limit else summary_records

    def _page_event_records(
        self,
        event_records_filter: EventRecordsFilter,
        limit: int | None,
        ascending: bool,
    ) -> Iterator[EventLogRecord]:
        """Yield records a page at a time, advancing the cursor between pages.

        One unbounded `get_event_records` call is not enough: a storage that caps the page
        size server-side (Dagster+ caps at `MAX_QUERY_LIMIT`) would silently return a prefix.
        """
        page_size = get_materialization_chunk_size()
        yielded = 0
        while limit is None or yielded < limit:
            page_limit = page_size if limit is None else min(page_size, limit - yielded)
            records = self.get_event_records(
                event_records_filter, limit=page_limit, ascending=ascending
            )
            yield from records
            yielded += len(records)
            if len(records) < page_limit:
                return
            last_storage_id = records[-1].storage_id
            if ascending:
                event_records_filter = event_records_filter._replace(after_cursor=last_storage_id)
            else:
                event_records_filter = event_records_filter._replace(before_cursor=last_storage_id)

    def _page_records_for_run(
        self,
        run_id: str,
        of_type: DagsterEventType | set[DagsterEventType] | None = None,
    ) -> Iterator[EventLogRecord]:
        """Yield a run's records a page at a time, so callers that fold them never hold them all."""
        cursor = None
        while True:
            connection = self.get_records_for_run(run_id, cursor=cursor, of_type=of_type)
            yield from connection.records
            # storages that cap the page size signal the rest with has_more; a cursor that
            # does not advance would otherwise loop forever
            if not connection.has_more or connection.cursor == cursor:
                return
            cursor = connection.cursor

    def get_stats_for_run(self, run_id: str) -> DagsterRunStatsSnapshot:
        """Get a summary of events that have ocurred in a run."""
        return build_run_stats_from_events(
            run_id, self.get_logs_for_run(run_id, of_type=RUN_STATS_EVENT_TYPES)
        )

    def get_step_stats_for_run(
        self, run_id: str, step_keys: Sequence[str] | None = None
    ) -> Sequence[RunStepKeyStatsSnapshot]:
        """Get per-step stats for a pipeline run."""
        logs = self.get_logs_for_run(run_id, of_type=STEP_STATS_EVENT_TYPES)
        if step_keys:
            logs = [
                event
                for event in logs
                if event.is_dagster_event and event.get_dagster_event().step_key in step_keys
            ]

        return build_run_step_stats_from_events(run_id, logs)

    def get_step_lifecycle_stats_for_run(
        self, run_id: str, step_keys: Sequence[str] | None = None
    ) -> Sequence[RunStepKeyStatsSnapshot]:
        """Per-step stats for callers that only need step status, timing and attempt counts.

        Implementations may omit the materialization and expectation events, which are unbounded
        per run.
        """
        return self.get_step_stats_for_run(run_id, step_keys)

    @abstractmethod
    def store_event(self, event: "EventLogEntry") -> None:
        """Store an event corresponding to a pipeline run.

        Args:
            event (EventLogEntry): The event to store.
        """

    def store_event_batch(self, events: Sequence["EventLogEntry"]) -> None:
        for event in events:
            self.store_event(event)

    def store_run_events_if_status(
        self,
        run_id: str,
        events: Sequence["EventLogEntry"],
        *,
        expected_status: DagsterRunStatus,
        expected_tags: Mapping[str, str],
    ) -> bool:
        """Store ``events`` only if the run is still in ``expected_status`` and has
        ``expected_tags``; returns whether they were stored.

        For storages that set ``handles_run_events_in_store_event``. Several processes can change
        the same run at once, for example a resumed worker and the host's start timeout, so the
        check and storing ``events`` must be atomic for at most one of them to succeed.
        """
        raise NotImplementedError()

    @abstractmethod
    def delete_events(self, run_id: str) -> None:
        """Remove events for a given run id."""

    @abstractmethod
    def upgrade(self) -> None:
        """This method should perform any schema migrations necessary to bring an
        out-of-date instance of the storage up to date.
        """

    @abstractmethod
    def reindex_events(self, print_fn: PrintFn | None = None, force: bool = False) -> None:
        """Call this method to run any data migrations across the event_log tables."""

    @abstractmethod
    def reindex_assets(self, print_fn: PrintFn | None = None, force: bool = False) -> None:
        """Call this method to run any data migrations across the asset tables."""

    @abstractmethod
    def wipe(self) -> None:
        """Clear the log storage."""

    @abstractmethod
    def watch(self, run_id: str, cursor: str | None, callback: EventHandlerFn) -> None:
        """Call this method to start watching."""

    @abstractmethod
    def end_watch(self, run_id: str, handler: EventHandlerFn) -> None:
        """Call this method to stop watching."""

    @property
    @abstractmethod
    def is_persistent(self) -> bool:
        """bool: Whether the storage is persistent."""

    def dispose(self) -> None:
        """Explicit lifecycle management."""

    def optimize_for_webserver(
        self, statement_timeout: int, pool_recycle: int, max_overflow: int
    ) -> None:
        """Allows for optimizing database connection / use in the context of a long lived webserver process."""

    @abstractmethod
    def get_event_records(
        self,
        event_records_filter: EventRecordsFilter,
        limit: int | None = None,
        ascending: bool = False,
    ) -> Sequence[EventLogRecord]:
        pass

    def get_logs_for_all_runs_by_log_id(
        self,
        after_cursor: int = -1,
        dagster_event_type: DagsterEventType | set[DagsterEventType] | None = None,
        limit: int | None = None,
    ) -> Mapping[int, "EventLogEntry"]:
        """Get event records across all runs. Only supported for non sharded sql storage."""
        raise NotImplementedError()

    def get_maximum_record_id(self) -> int | None:
        """Get the current greatest record id in the event log. Only supported for non sharded sql storage."""
        raise NotImplementedError()

    @abstractmethod
    def can_read_asset_status_cache(self) -> bool:
        """Whether the storage can access cached status information for each asset."""
        pass

    @abstractmethod
    def can_write_asset_status_cache(self) -> bool:
        """Whether the storage is able to write to that cache."""

    @abstractmethod
    def wipe_asset_cached_status(self, asset_key: AssetKey) -> None:
        pass

    @abstractmethod
    def get_asset_records(
        self, asset_keys: Sequence[AssetKey] | None = None
    ) -> Sequence[AssetRecord]:
        pass

    def get_latest_materialization_storage_ids(
        self, asset_keys: Sequence[AssetKey]
    ) -> Mapping[AssetKey, int | None]:
        """Storage id of each asset's latest materialization.

        Unknown asset keys are absent from the mapping; a key that exists but has never
        materialized maps to None. Storages that can read the id without loading the
        materialization event should override this.
        """
        return {
            record.asset_entry.asset_key: record.asset_entry.last_materialization_storage_id
            for record in self.get_asset_records(list(asset_keys))
        }

    @abstractmethod
    def get_freshness_state_records(
        self, keys: Sequence[AssetKey]
    ) -> Mapping[AssetKey, FreshnessStateRecord]:
        pass

    @abstractmethod
    def get_asset_check_summary_records(
        self, asset_check_keys: Sequence[AssetCheckKey]
    ) -> Mapping[AssetCheckKey, AssetCheckSummaryRecord]:
        pass

    @property
    def asset_records_have_last_planned_and_failed_materializations(self) -> bool:
        return False

    @property
    def can_store_asset_failure_events(self) -> bool:
        return False

    @abstractmethod
    def has_asset_key(self, asset_key: AssetKey) -> bool:
        pass

    @abstractmethod
    def all_asset_keys(self) -> Sequence[AssetKey]:
        pass

    @abstractmethod
    def update_asset_cached_status_data(
        self, asset_key: AssetKey, cache_values: "AssetStatusCacheValue"
    ) -> None:
        pass

    def get_asset_keys(
        self,
        prefix: Sequence[str] | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> Sequence[AssetKey]:
        # base implementation of get_asset_keys, using the existing `all_asset_keys` and doing the
        # filtering in-memory
        asset_keys = sorted(self.all_asset_keys(), key=lambda k: k.to_string())
        if prefix:
            asset_keys = [
                asset_key for asset_key in asset_keys if asset_key.path[: len(prefix)] == prefix
            ]
        if cursor:
            cursor_asset = AssetKey.from_db_string(cursor)

            if not cursor_asset:
                raise Exception(f"Invalid cursor string {cursor}")

            cursor_asset_str = cursor_asset.to_string()

            idx = len(asset_keys)
            for i in range(len(asset_keys)):
                if asset_keys[i].to_string() > cursor_asset_str:
                    idx = i
                    break

            asset_keys = asset_keys[idx:]

        if limit:
            asset_keys = asset_keys[:limit]
        return asset_keys

    @abstractmethod
    def get_latest_materialization_events(
        self, asset_keys: Iterable[AssetKey]
    ) -> Mapping[AssetKey, Optional["EventLogEntry"]]:
        pass

    @abstractmethod
    def get_event_tags_for_asset(
        self,
        asset_key: AssetKey,
        filter_tags: Mapping[str, str] | None = None,
        filter_event_id: int | None = None,
    ) -> Sequence[Mapping[str, str]]:
        pass

    def get_asset_tags_to_index(self, tag_keys: set[str]) -> set[str]:
        # make sure we update the list of tested tags in test_asset_tags_to_insert to match
        return {
            key
            for key in tag_keys
            if key == DATA_VERSION_TAG or key.startswith(MULTIDIMENSIONAL_PARTITION_PREFIX)
        }

    @abstractmethod
    def wipe_asset(self, asset_key: AssetKey) -> None:
        """Remove asset index history from event log for given asset_key."""

    @abstractmethod
    def wipe_asset_partitions(self, asset_key: AssetKey, partition_keys: Sequence[str]) -> None:
        """Remove asset index history from event log for given asset partitions."""

    @abstractmethod
    def get_materialized_partitions(
        self,
        asset_key: AssetKey,
        before_cursor: int | None = None,
        after_cursor: int | None = None,
    ) -> set[str]:
        pass

    @abstractmethod
    def get_latest_storage_id_by_partition(
        self,
        asset_key: AssetKey,
        event_type: DagsterEventType,
        partitions: set[str] | None = None,
        after_cursor: int | None = None,
    ) -> Mapping[str, int]:
        """Returns the latest storage id per partition for the asset. If ``after_cursor`` is set,
        partitions whose latest event id is not greater than it are omitted.
        """
        pass

    @abstractmethod
    def get_latest_tags_by_partition(
        self,
        asset_key: AssetKey,
        event_type: DagsterEventType,
        tag_keys: Sequence[str],
        asset_partitions: Sequence[str] | None = None,
        before_cursor: int | None = None,
        after_cursor: int | None = None,
    ) -> Mapping[str, Mapping[str, str]]:
        pass

    @abstractmethod
    def get_latest_asset_partition_materialization_attempts_without_materializations(
        self, asset_key: AssetKey, after_storage_id: int | None = None
    ) -> Mapping[str, tuple[str, int]]:
        pass

    @abstractmethod
    def get_dynamic_partitions(self, partitions_def_name: str) -> Sequence[str]:
        """Get the list of partition keys for a dynamic partitions definition."""
        raise NotImplementedError()

    @abstractmethod
    def get_paginated_dynamic_partitions(
        self, partitions_def_name: str, limit: int, ascending: bool, cursor: str | None = None
    ) -> PaginatedResults[str]:
        raise NotImplementedError()

    @abstractmethod
    def has_dynamic_partition(self, partitions_def_name: str, partition_key: str) -> bool:
        """Check if a dynamic partition exists."""
        raise NotImplementedError()

    @property
    def has_bounded_dynamic_partition_membership_query(self) -> bool:
        """Whether ``get_existing_dynamic_partitions`` is answered by a query bounded by its input.

        False means the default implementation below loads the whole definition, so callers that
        can cache should load it once rather than calling per batch.
        """
        return False

    def get_existing_dynamic_partitions(
        self, partitions_def_name: str, partition_keys: Sequence[str]
    ) -> AbstractSet[str]:
        """Return the subset of ``partition_keys`` that exist in the partitions definition.

        Storages that can answer this with a bounded query should override, and set
        ``has_bounded_dynamic_partition_membership_query``; the default loads the full key set.
        """
        return set(self.get_dynamic_partitions(partitions_def_name)) & set(partition_keys)

    @abstractmethod
    def add_dynamic_partitions(
        self, partitions_def_name: str, partition_keys: Sequence[str]
    ) -> None:
        """Add a partition for the specified dynamic partitions definition."""
        raise NotImplementedError()

    @abstractmethod
    def delete_dynamic_partition(self, partitions_def_name: str, partition_key: str) -> None:
        """Delete a partition for the specified dynamic partitions definition."""
        raise NotImplementedError()

    def alembic_version(self) -> AlembicVersion | None:
        return None

    @property
    def is_run_sharded(self) -> bool:
        """Indicates that the EventLogStoarge is sharded."""
        return False

    @property
    def supports_global_concurrency_limits(self) -> bool:
        """Indicates that the EventLogStorage supports global concurrency limits."""
        return False

    @property
    def supports_partition_subset_in_asset_materialization_planned_events(self) -> bool:
        # Setting this environment variable will cause a single planned event to be emitted for
        # each asset for a run with a single run backfill, instead of one per partition
        # (but will also cause partitions to not be marked as failed if the run fails
        return get_boolean_tag_value(os.getenv("DAGSTER_EMIT_PARTITION_SUBSET_IN_PLANNED_EVENTS"))

    @property
    def asset_records_have_last_observation(self) -> bool:
        return False

    @abstractmethod
    def initialize_concurrency_limit_to_default(self, concurrency_key: str) -> bool:
        """Initialize a concurrency limit to the instance default value.  Is a no-op for concurrency
        keys that are already configured with a limit.
        """
        raise NotImplementedError()

    @abstractmethod
    def set_concurrency_slots(self, concurrency_key: str, num: int) -> None:
        """Allocate concurrency slots for the given concurrency key."""
        raise NotImplementedError()

    @abstractmethod
    def delete_concurrency_limit(self, concurrency_key: str) -> None:
        """Delete concurrency limits and slots for the given concurrency key."""
        raise NotImplementedError()

    @abstractmethod
    def get_concurrency_keys(self) -> set[str]:
        """Get the set of concurrency limited keys."""
        raise NotImplementedError()

    @abstractmethod
    def get_concurrency_info(self, concurrency_key: str) -> ConcurrencyKeyInfo:
        """Get concurrency info for key."""
        raise NotImplementedError()

    def get_concurrency_infos(
        self, concurrency_keys: Sequence[str]
    ) -> Mapping[str, ConcurrencyKeyInfo]:
        """Get concurrency info for many keys. Storages override this to batch the reads."""
        return {key: self.get_concurrency_info(key) for key in dict.fromkeys(concurrency_keys)}

    @abstractmethod
    def get_pool_limits(self) -> Sequence[PoolLimit]:
        """Get the set of concurrency limited keys and limits."""
        raise NotImplementedError()

    @abstractmethod
    def claim_concurrency_slot(
        self,
        concurrency_key: str,
        run_id: str,
        step_key: str,
        priority: int | None = None,
    ) -> ConcurrencyClaimStatus:
        """Claim concurrency slots for step."""
        raise NotImplementedError()

    @abstractmethod
    def check_concurrency_claim(
        self, concurrency_key: str, run_id: str, step_key: str
    ) -> ConcurrencyClaimStatus:
        """Claim concurrency slots for step."""
        raise NotImplementedError()

    @abstractmethod
    def get_concurrency_run_ids(self) -> set[str]:
        """Get a list of run_ids that are occupying or waiting for a concurrency key slot."""
        raise NotImplementedError()

    @abstractmethod
    def free_concurrency_slots_for_run(self, run_id: str) -> None:
        """Frees concurrency slots for a given run."""
        raise NotImplementedError()

    @abstractmethod
    def free_concurrency_slot_for_step(self, run_id: str, step_key: str) -> None:
        """Frees concurrency slots for a given run/step."""
        raise NotImplementedError()

    @property
    def supports_asset_checks(self):
        return True

    @abstractmethod
    def get_asset_check_execution_history(
        self,
        check_key: AssetCheckKey,
        limit: int,
        cursor: int | None = None,
        status: Set[AssetCheckExecutionRecordStatus] | None = None,
        partition_filter: PartitionKeyFilter | None = None,
    ) -> Sequence[AssetCheckExecutionRecord]:
        """Get executions for one asset check, sorted by recency."""
        pass

    @abstractmethod
    def get_latest_asset_check_execution_by_key(
        self,
        check_keys: Sequence[AssetCheckKey],
        partition_filter: PartitionKeyFilter | None = None,
    ) -> Mapping[AssetCheckKey, AssetCheckExecutionRecord]:
        """Get the latest executions for a list of asset checks."""
        pass

    @abstractmethod
    def get_asset_check_partition_info(
        self,
        keys: Sequence[AssetCheckKey],
        after_storage_id: int | None = None,
        partition_keys: Sequence[str] | None = None,
    ) -> Sequence[AssetCheckPartitionInfo]:
        """Get asset check partition records with execution status and planned run info."""
        pass

    def get_checkpointed_asset_check_state(
        self, keys: Sequence[AssetCheckKey]
    ) -> Mapping[AssetCheckKey, "AssetCheckState"]:
        """Get the current stored asset check state for a list of asset checks and their
        associated partitions definitions. This method is not guaranteed to return a
        state object that is up to date with the latest events.
        """
        from dagster._core.storage.asset_check_state import AssetCheckState

        return {key: AssetCheckState.empty() for key in keys}

    def get_asset_check_state(
        self, keys: Sequence[tuple[AssetCheckKey, PartitionsDefinition | None]]
    ) -> Mapping[AssetCheckKey, "AssetCheckState"]:
        from dagster._core.storage.asset_check_state import bulk_update_asset_check_state

        return bulk_update_asset_check_state(
            self._instance,
            keys,
            initial_states=self.get_checkpointed_asset_check_state([key for key, _ in keys]),
        )

    @abstractmethod
    def fetch_materializations(
        self,
        records_filter: AssetKey | AssetRecordsFilter,
        limit: int,
        cursor: str | None = None,
        ascending: bool = False,
    ) -> EventRecordsResult:
        raise NotImplementedError()

    @abstractmethod
    def fetch_failed_materializations(
        self,
        records_filter: AssetKey | AssetRecordsFilter,
        limit: int,
        cursor: str | None = None,
        ascending: bool = False,
    ) -> EventRecordsResult:
        raise NotImplementedError()

    @abstractmethod
    def fetch_observations(
        self,
        records_filter: AssetKey | AssetRecordsFilter,
        limit: int,
        cursor: str | None = None,
        ascending: bool = False,
    ) -> EventRecordsResult:
        raise NotImplementedError()

    @property
    def supports_run_status_change_job_name_filter(self) -> bool:
        return False

    @abstractmethod
    def fetch_run_status_changes(
        self,
        records_filter: DagsterEventType | RunStatusChangeRecordsFilter,
        limit: int,
        cursor: str | None = None,
        ascending: bool = False,
    ) -> EventRecordsResult:
        raise NotImplementedError()

    @abstractmethod
    def get_latest_planned_materialization_info(
        self,
        asset_key: AssetKey,
        partition: str | None = None,
    ) -> PlannedMaterializationInfo | None:
        raise NotImplementedError()

    def get_latest_planned_materialization_info_for_keys(
        self, asset_keys: Sequence[AssetKey]
    ) -> Mapping[AssetKey, PlannedMaterializationInfo | None]:
        """Return the latest planned event for each key, without filtering by partition.

        Storages can override this to batch reads. The default preserves the singular
        method's behavior for existing storage implementations.
        """
        return {
            key: self.get_latest_planned_materialization_info(key)
            for key in dict.fromkeys(asset_keys)
        }

    @abstractmethod
    def get_updated_data_version_partitions(
        self, asset_key: AssetKey, partitions: Iterable[str], since_storage_id: int
    ) -> set[str]:
        raise NotImplementedError()

    @property
    def handles_run_events_in_store_event(self) -> bool:
        return False

    def default_run_scoped_event_tailer_offset(self) -> int:
        return 0

    def get_asset_status_cache_values(
        self,
        partitions_defs_by_key: Iterable[tuple[AssetKey, PartitionsDefinition | None]],
        context: LoadingContext,
    ) -> Sequence[Optional["AssetStatusCacheValue"]]:
        """Get the cached status information for each asset."""
        from dagster._core.workspace.context import BaseWorkspaceRequestContext

        values = []

        if isinstance(context, BaseWorkspaceRequestContext):
            dynamic_partitions_loader = context.dynamic_partitions_loader
        else:
            dynamic_partitions_loader = None

        for asset_key, partitions_def in partitions_defs_by_key:
            values.append(
                get_and_update_asset_status_cache_value(
                    self._instance,
                    asset_key,
                    partitions_def,
                    dynamic_partitions_loader=dynamic_partitions_loader,
                    loading_context=context,
                )
            )
        return values

    def get_pool_config(self) -> PoolConfig:
        # Base implementation of fetching pool config.  To be overriden for remote storage
        # implementations where the local instance might not match the remote instance.
        return self._instance.get_concurrency_config().pool_config

    def _get_latest_unpartitioned_materialization_storage_ids(
        self, keys: Sequence[AssetKey]
    ) -> Mapping[AssetKey, int]:
        # Returns a mapping of asset key to the latest recorded materialization storage id for the asset,
        # ignoring partitioned assets. Used purely for the `get_asset_check_partition_info` method across
        # different storage implementations.
        asset_records = self.get_asset_records(keys)
        latest_unpartitioned_materialization_storage_ids: dict[AssetKey, int] = {}
        for asset_record in asset_records:
            storage_id = asset_record.asset_entry.last_materialization_storage_id
            if (
                asset_record.asset_entry.last_materialization_record is not None
                and asset_record.asset_entry.last_materialization_record.event_log_entry.get_dagster_event().partition
                is None
                and storage_id is not None
            ):
                latest_unpartitioned_materialization_storage_ids[
                    asset_record.asset_entry.asset_key
                ] = storage_id

        return latest_unpartitioned_materialization_storage_ids
