"""Event methods implementation - consolidated from EventDomain."""

import logging
import logging.config
import sys
import warnings
from collections.abc import Mapping, Sequence, Set
from typing import TYPE_CHECKING, Optional, Union

import dagster._check as check
from dagster._annotations import deprecated
from dagster._time import get_current_timestamp
from dagster._utils.warnings import beta_warning

if TYPE_CHECKING:
    from dagster._core.definitions.events import AssetKey
    from dagster._core.event_api import AssetEventType, EventHandlerFn
    from dagster._core.events import (
        DagsterEvent,
        DagsterEventBatchMetadata,
        DagsterEventType,
        EngineEventData,
        JobFailureData,
    )
    from dagster._core.events.log import EventLogEntry
    from dagster._core.instance.instance import DagsterInstance
    from dagster._core.instance.types import _EventListenerLogHandler
    from dagster._core.storage.dagster_run import DagsterRun, DagsterRunStatus
    from dagster._core.storage.event_log.base import (
        AssetEventSummaryRecord,
        EventLogConnection,
        EventLogRecord,
        EventRecordsFilter,
    )


class EventMethods:
    """Mixin class containing event-related functionality for DagsterInstance.

    This class provides methods for event storage, querying, and streaming.
    All methods are implemented as instance methods that DagsterInstance inherits.
    """

    @property
    def _instance(self) -> "DagsterInstance":
        """Cast self to DagsterInstance for type-safe access to instance methods and properties."""
        from dagster._core.instance.instance import DagsterInstance

        return check.inst(self, DagsterInstance)

    # Private member access wrappers with consolidated type: ignore
    @property
    def _event_storage_impl(self):
        """Access to event storage."""
        return self._instance._event_storage  # noqa: SLF001

    @property
    def _event_buffer_impl(self):
        """Access to event buffer."""
        return self._instance._event_buffer  # noqa: SLF001

    @property
    def _run_storage_impl(self):
        """Access to run storage."""
        return self._instance._run_storage  # noqa: SLF001

    @property
    def _subscribers_impl(self):
        """Access to subscribers."""
        return self._instance._subscribers  # noqa: SLF001

    @property
    def _settings_impl(self):
        """Access to settings."""
        return self._instance._settings  # noqa: SLF001

    def logs_after(
        self,
        run_id: str,
        cursor: int | None = None,
        of_type: Optional["DagsterEventType"] = None,
        limit: int | None = None,
    ) -> Sequence["EventLogEntry"]:
        """Get logs after cursor."""
        return self._event_storage_impl.get_logs_for_run(
            run_id,
            cursor=cursor,
            of_type=of_type,
            limit=limit,
        )

    def all_logs(
        self,
        run_id: str,
        of_type: Union["DagsterEventType", set["DagsterEventType"]] | None = None,
    ) -> Sequence["EventLogEntry"]:
        """Get all logs for run."""
        return self._event_storage_impl.get_logs_for_run(run_id, of_type=of_type)

    def get_records_for_run(
        self,
        run_id: str,
        cursor: str | None = None,
        of_type: Union["DagsterEventType", set["DagsterEventType"]] | None = None,
        limit: int | None = None,
        ascending: bool = True,
    ) -> "EventLogConnection":
        """Get event records for run."""
        return self._event_storage_impl.get_records_for_run(
            run_id, cursor, of_type, limit, ascending
        )

    def get_asset_partitions_for_run(
        self,
        run_id: str,
        of_type: Union["DagsterEventType", set["DagsterEventType"]] | None = None,
    ) -> Mapping["AssetKey", Set[str | None]]:
        """Get the distinct asset partitions targeted by a run's asset events."""
        return self._event_storage_impl.get_asset_partitions_for_run(run_id, of_type)

    def get_asset_keys_for_run(
        self,
        run_id: str,
        of_type: Union["DagsterEventType", set["DagsterEventType"]] | None = None,
    ) -> Set["AssetKey"]:
        """Get the distinct asset keys targeted by a run's asset events."""
        return self._event_storage_impl.get_asset_keys_for_run(run_id, of_type)

    def get_asset_event_summary_records(
        self,
        event_type: "AssetEventType",
        asset_key: Optional["AssetKey"] = None,
        run_id: str | None = None,
        storage_ids: Sequence[int] | None = None,
        after_storage_id: int | None = None,
        before_storage_id: int | None = None,
        limit: int | None = None,
        ascending: bool = False,
    ) -> Sequence["AssetEventSummaryRecord"]:
        """Get asset events projected onto their indexed columns, without their payloads."""
        return self._event_storage_impl.get_asset_event_summary_records(
            event_type=event_type,
            asset_key=asset_key,
            run_id=run_id,
            storage_ids=storage_ids,
            after_storage_id=after_storage_id,
            before_storage_id=before_storage_id,
            limit=limit,
            ascending=ascending,
        )

    def watch_event_logs(self, run_id: str, cursor: str | None, cb: "EventHandlerFn") -> None:
        """Watch event logs."""
        return self._event_storage_impl.watch(run_id, cursor, cb)

    def end_watch_event_logs(self, run_id: str, cb: "EventHandlerFn") -> None:
        """End watch event logs."""
        return self._event_storage_impl.end_watch(run_id, cb)

    @deprecated(breaking_version="2.0")
    def get_event_records(
        self,
        event_records_filter: "EventRecordsFilter",
        limit: int | None = None,
        ascending: bool = False,
    ) -> Sequence["EventLogRecord"]:
        """Return a list of event records stored in the event log storage.

        Args:
            event_records_filter (Optional[EventRecordsFilter]): the filter by which to filter event
                records.
            limit (Optional[int]): Number of results to get. Defaults to infinite.
            ascending (Optional[bool]): Sort the result in ascending order if True, descending
                otherwise. Defaults to descending.

        Returns:
            List[EventLogRecord]: List of event log records stored in the event log storage.
        """
        from dagster._core.events import PIPELINE_EVENTS, DagsterEventType

        if (
            event_records_filter.event_type == DagsterEventType.ASSET_MATERIALIZATION_PLANNED
            and event_records_filter.asset_partitions
        ):
            warnings.warn(
                "Asset materialization planned events with partitions subsets will not be "
                "returned when the event records filter contains the asset_partitions argument"
            )
        elif event_records_filter.event_type == DagsterEventType.ASSET_MATERIALIZATION:
            warnings.warn(
                "Use fetch_materializations instead of get_event_records to fetch materialization events."
            )
        elif event_records_filter.event_type == DagsterEventType.ASSET_OBSERVATION:
            warnings.warn(
                "Use fetch_observations instead of get_event_records to fetch observation events."
            )
        elif event_records_filter.event_type in PIPELINE_EVENTS:
            warnings.warn(
                "Use fetch_run_status_changes instead of get_event_records to fetch run status change events."
            )

        return self._event_storage_impl.get_event_records(event_records_filter, limit, ascending)

    def should_store_event(self, event: "EventLogEntry") -> bool:
        """Check if event should be stored."""
        if (
            event.dagster_event is not None
            and event.dagster_event.is_asset_failed_to_materialize
            and not self._event_storage_impl.can_store_asset_failure_events
        ):
            return False
        return True

    def store_event(self, event: "EventLogEntry") -> None:
        """Store event."""
        if not self.should_store_event(event):
            return
        self._event_storage_impl.store_event(event)

    def _is_batch_writing_enabled(self) -> bool:
        """Check if batch writing is enabled."""
        return self._get_event_batch_size() > 0

    def _get_event_batch_size(self) -> int:
        """Get event batch size."""
        import os

        return int(os.getenv("DAGSTER_EVENT_BATCH_SIZE", "0"))

    def handle_new_event(
        self,
        event: "EventLogEntry",
        *,
        batch_metadata: Optional["DagsterEventBatchMetadata"] = None,
    ) -> None:
        """Handle a new event by storing it and notifying subscribers.

        Events may optionally be sent with `batch_metadata`. If batch writing is enabled, then
        events sent with `batch_metadata` will not trigger an immediate write. Instead, they will be
        kept in a batch-specific buffer (identified by `batch_metadata.id`) until either the buffer
        reaches the event batch size or the end of the batch is reached (signaled by
        `batch_metadata.is_end`). When this point is reached, all events in the buffer will be sent
        to the storage layer in a single batch. If an error occurrs during batch writing, then we
        fall back to iterative individual event writes.

        Args:
            event (EventLogEntry): The event to handle.
            batch_metadata (Optional[DagsterEventBatchMetadata]): Metadata for batch writing.
        """
        if not self.should_store_event(event):
            return

        if batch_metadata is None or not self._is_batch_writing_enabled():
            events = [event]
        else:
            batch_id, is_batch_end = batch_metadata.id, batch_metadata.is_end
            self._event_buffer_impl[batch_id].append(event)
            if (
                is_batch_end
                or len(self._event_buffer_impl[batch_id]) == self._get_event_batch_size()
            ):
                events = self._event_buffer_impl[batch_id]
                del self._event_buffer_impl[batch_id]
            else:
                return

        self._store_events_and_notify(events)

    def report_dagster_event_batch(
        self,
        dagster_events: Sequence["DagsterEvent"],
        run_id: str,
        log_level: str | int = logging.INFO,
    ) -> None:
        """Stores DagsterEvents for a run in a single storage batch write.

        The events must all be batch-writable (see BATCH_WRITABLE_EVENTS). Unlike sending events
        with `batch_metadata`, this does not depend on DAGSTER_EVENT_BATCH_SIZE, so callers that
        already hold a complete batch save a storage round trip per event.
        """
        from dagster._core.events.log import EventLogEntry

        timestamp = get_current_timestamp()
        events = [
            event
            for event in (
                EventLogEntry(
                    user_message="",
                    level=log_level,
                    job_name=dagster_event.job_name,
                    run_id=run_id,
                    error_info=None,
                    timestamp=timestamp,
                    step_key=dagster_event.step_key,
                    dagster_event=dagster_event,
                )
                for dagster_event in dagster_events
            )
            if self.should_store_event(event)
        ]
        if events:
            self._store_events_and_notify(events)

    def _store_events_and_notify(self, events: Sequence["EventLogEntry"]) -> None:
        from dagster._core.events import RunFailureReason
        from dagster._core.storage.tags import RUN_FAILURE_REASON_TAG, WILL_RETRY_TAG
        from dagster._time import datetime_from_timestamp

        if len(events) == 1:
            self._event_storage_impl.store_event(events[0])
        else:
            try:
                self._event_storage_impl.store_event_batch(events)

            # Fall back to storing events one by one if writing a batch fails. We catch a generic
            # Exception because that is the parent class of the actually received error,
            # dagster_cloud_cli.core.errors.GraphQLStorageError, which we cannot import here due to
            # it living in a cloud package.
            except Exception as e:
                sys.stderr.write(f"Exception while storing event batch: {e}\n")
                sys.stderr.write(
                    "Falling back to storing multiple single-event storage requests...\n"
                )
                for event in events:
                    self._event_storage_impl.store_event(event)

        for event in events:
            run_id = event.run_id
            if (
                not self._event_storage_impl.handles_run_events_in_store_event
                and event.is_dagster_event
                and event.get_dagster_event().is_job_event
            ):
                self._run_storage_impl.handle_run_event(
                    run_id, event.get_dagster_event(), datetime_from_timestamp(event.timestamp)
                )
                if (
                    event.get_dagster_event().is_run_failure
                    and self._instance.run_retries_enabled
                    and (run := self._instance.get_run_by_id(run_id)) is not None
                ):
                    # Note that this tag is only applied to runs that fail. Successful runs will not
                    # have a WILL_RETRY_TAG tag.
                    run_failure_reason = (
                        RunFailureReason(run.tags.get(RUN_FAILURE_REASON_TAG))
                        if run.tags.get(RUN_FAILURE_REASON_TAG)
                        else None
                    )
                    self._instance.add_run_tags(
                        run_id,
                        {
                            WILL_RETRY_TAG: str(
                                self._should_retry_run(run, run_failure_reason)
                            ).lower()
                        },
                    )
            for sub in self._subscribers_impl[run_id]:
                sub(event)

    def _should_retry_run(self, run, run_failure_reason):
        """Helper method to check if run should be retried."""
        from typing import cast

        from dagster._daemon.auto_run_reexecution.auto_run_reexecution import (
            auto_reexecution_should_retry_run,
        )

        # Cast is safe since this mixin is only used by DagsterInstance
        return auto_reexecution_should_retry_run(
            cast("DagsterInstance", self), run, run_failure_reason
        )

    def add_event_listener(self, run_id: str, cb) -> None:
        """Add event listener."""
        self._subscribers_impl[run_id].append(cb)

    def report_engine_event(
        self,
        message: str,
        dagster_run: Optional["DagsterRun"] = None,
        engine_event_data: Optional["EngineEventData"] = None,
        cls: type[object] | None = None,
        step_key: str | None = None,
        job_name: str | None = None,
        run_id: str | None = None,
    ) -> "DagsterEvent":
        """Report a EngineEvent that occurred outside of a job execution context."""
        from dagster._core.events import DagsterEvent, DagsterEventType, EngineEventData
        from dagster._core.storage.dagster_run import DagsterRun

        check.opt_class_param(cls, "cls")
        check.str_param(message, "message")
        check.opt_inst_param(dagster_run, "dagster_run", DagsterRun)
        check.opt_str_param(run_id, "run_id")
        check.opt_str_param(job_name, "job_name")

        check.invariant(
            dagster_run or (job_name and run_id),
            "Must include either dagster_run or job_name and run_id",
        )

        run_id = run_id if run_id else dagster_run.run_id  # type: ignore
        job_name = job_name if job_name else dagster_run.job_name  # type: ignore

        engine_event_data = check.opt_inst_param(
            engine_event_data,
            "engine_event_data",
            EngineEventData,
            EngineEventData({}),
        )

        if cls:
            message = f"[{cls.__name__}] {message}"

        log_level = logging.INFO
        if engine_event_data.error:
            log_level = logging.ERROR

        dagster_event = DagsterEvent(
            event_type_value=DagsterEventType.ENGINE_EVENT.value,
            job_name=job_name,
            message=message,
            event_specific_data=engine_event_data,
            step_key=step_key,
        )
        self.report_dagster_event(dagster_event, run_id=run_id, log_level=log_level)
        return dagster_event

    def report_dagster_event(
        self,
        dagster_event: "DagsterEvent",
        run_id: str,
        log_level: str | int = logging.INFO,
        batch_metadata: Optional["DagsterEventBatchMetadata"] = None,
        timestamp: float | None = None,
    ) -> None:
        """Takes a DagsterEvent and stores it in persistent storage for the corresponding DagsterRun."""
        from dagster._core.events.log import EventLogEntry

        event_record = EventLogEntry(
            user_message="",
            level=log_level,
            job_name=dagster_event.job_name,
            run_id=run_id,
            error_info=None,
            timestamp=timestamp or get_current_timestamp(),
            step_key=dagster_event.step_key,
            dagster_event=dagster_event,
        )
        self.handle_new_event(event_record, batch_metadata=batch_metadata)

    def report_dagster_event_if_status(
        self,
        dagster_event: "DagsterEvent",
        run_id: str,
        *,
        expected_status: "DagsterRunStatus",
        expected_tags: Mapping[str, str],
    ) -> bool:
        """Store a run status event only if the run is still in ``expected_status`` and has
        ``expected_tags``; returns whether it was stored.

        The storage checks the run and applies the event atomically, so if several processes call
        this for the same run at once, at most one succeeds.
        """
        from dagster._core.events.log import EventLogEntry

        event_record = EventLogEntry(
            user_message="",
            level=logging.INFO,
            job_name=dagster_event.job_name,
            run_id=run_id,
            error_info=None,
            timestamp=get_current_timestamp(),
            step_key=dagster_event.step_key,
            dagster_event=dagster_event,
        )
        if self._event_storage_impl.handles_run_events_in_store_event:
            stored = self._event_storage_impl.store_run_events_if_status(
                run_id, [event_record], expected_status=expected_status, expected_tags=expected_tags
            )
        else:
            stored = self._run_storage_impl.handle_run_event_if_status(
                run_id,
                dagster_event,
                expected_status=expected_status,
                expected_tags=expected_tags,
            )
            if stored:
                # The run's status is already updated, so other callers' checks now fail; return
                # True even if storing the event fails, so this caller goes on with the run.
                try:
                    self._event_storage_impl.store_event(event_record)
                except Exception:
                    logging.getLogger("dagster").warning(
                        f"Updated the status of run {run_id} for a"
                        f" {dagster_event.event_type_value} event, but storing the event failed",
                        exc_info=True,
                    )

        if stored:
            for sub in self._subscribers_impl[run_id]:
                sub(event_record)
        return stored

    def report_run_canceling(self, run: "DagsterRun", message: str | None = None) -> None:
        """Report run canceling event."""
        from dagster._core.events import DagsterEvent, DagsterEventType
        from dagster._core.storage.dagster_run import DagsterRun

        check.inst_param(run, "run", DagsterRun)
        message = check.opt_str_param(
            message,
            "message",
            "Sending run termination request.",
        )
        canceling_event = DagsterEvent(
            event_type_value=DagsterEventType.PIPELINE_CANCELING.value,
            job_name=run.job_name,
            message=message,
        )
        self.report_dagster_event(canceling_event, run_id=run.run_id)

    def report_run_canceled(
        self,
        dagster_run: "DagsterRun",
        message: str | None = None,
    ) -> "DagsterEvent":
        """Report run canceled event."""
        from dagster._core.events import DagsterEvent, DagsterEventType
        from dagster._core.storage.dagster_run import DagsterRun

        check.inst_param(dagster_run, "dagster_run", DagsterRun)

        message = check.opt_str_param(
            message,
            "mesage",
            "This run has been marked as canceled from outside the execution context.",
        )

        dagster_event = DagsterEvent(
            event_type_value=DagsterEventType.PIPELINE_CANCELED.value,
            job_name=dagster_run.job_name,
            message=message,
        )
        self.report_dagster_event(dagster_event, run_id=dagster_run.run_id, log_level=logging.ERROR)
        return dagster_event

    def report_run_failed(
        self,
        dagster_run: "DagsterRun",
        message: str | None = None,
        job_failure_data: Optional["JobFailureData"] = None,
    ) -> "DagsterEvent":
        """Report run failed event."""
        from dagster._core.events import DagsterEvent, DagsterEventType
        from dagster._core.storage.dagster_run import DagsterRun

        check.inst_param(dagster_run, "dagster_run", DagsterRun)

        message = check.opt_str_param(
            message,
            "message",
            "This run has been marked as failed from outside the execution context.",
        )

        dagster_event = DagsterEvent(
            event_type_value=DagsterEventType.PIPELINE_FAILURE.value,
            job_name=dagster_run.job_name,
            message=message,
            event_specific_data=job_failure_data,
        )
        self.report_dagster_event(dagster_event, run_id=dagster_run.run_id, log_level=logging.ERROR)
        return dagster_event

    def get_yaml_python_handlers(self) -> Sequence[logging.Handler]:
        """Get YAML-defined Python logging handlers."""
        if self._settings_impl:
            logging_config = self._instance.get_python_log_dagster_handler_config()

            if logging_config:
                beta_warning("Handling yaml-defined logging configuration")

            # Handlers can only be retrieved from dictConfig configuration if they are attached
            # to a logger. We add a dummy logger to the configuration that allows us to access user
            # defined handlers.
            handler_names = logging_config.get("handlers", {}).keys()

            dagster_dummy_logger_name = "dagster_dummy_logger"

            processed_dict_conf = {
                "version": 1,
                "disable_existing_loggers": False,
                "loggers": {dagster_dummy_logger_name: {"handlers": handler_names}},
            }
            processed_dict_conf.update(logging_config)

            logging.config.dictConfig(processed_dict_conf)

            dummy_logger = logging.getLogger(dagster_dummy_logger_name)
            return dummy_logger.handlers
        return []

    def get_event_log_handler(self) -> "_EventListenerLogHandler":
        """Get event log handler."""
        from typing import cast

        from dagster._core.instance.types import _EventListenerLogHandler

        # Cast is safe since this mixin is only used by DagsterInstance
        event_log_handler = _EventListenerLogHandler(cast("DagsterInstance", self))
        event_log_handler.setLevel(10)
        return event_log_handler

    def get_handlers(self) -> Sequence[logging.Handler]:
        """Get all logging handlers."""
        handlers: list[logging.Handler] = [self.get_event_log_handler()]
        handlers.extend(self.get_yaml_python_handlers())
        return handlers
