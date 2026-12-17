"""Workhorse functions for individual API requests."""

import functools
import json
import logging
import os
import sys
import threading
import time
from collections.abc import Generator, Iterator, Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import ExitStack, contextmanager, nullcontext
from typing import TYPE_CHECKING, AbstractSet, Any, Union  # noqa: UP035

from dagster_shared.record import record
from dagster_shared.serdes import whitelist_for_serdes

import dagster._check as check
from dagster._core.definitions import ScheduleEvaluationContext
from dagster._core.definitions.asset_checks.asset_check_spec import AssetCheckKey
from dagster._core.definitions.events import AssetKey
from dagster._core.definitions.external_run_connection import (
    ExternalRunConnection,
    external_run_connection_from,
)
from dagster._core.definitions.job_definition import JobDefinition
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle
from dagster._core.definitions.partitions.definition import (
    DynamicPartitionsDefinition,
    MultiPartitionsDefinition,
    PartitionsDefinition,
)
from dagster._core.definitions.partitions.partitioned_config import PartitionedConfig
from dagster._core.definitions.reconstruct import ReconstructableJob, ReconstructableRepository
from dagster._core.definitions.repository_definition import RepositoryDefinition
from dagster._core.definitions.sensor_definition import SensorEvaluationContext
from dagster._core.errors import (
    DagsterExecutionInterruptedError,
    DagsterInvariantViolationError,
    DagsterRunNotFoundError,
    PartitionExecutionError,
    ScheduleExecutionError,
    SensorExecutionError,
    user_code_error_boundary,
)
from dagster._core.events import DagsterEvent, DagsterEventType, EngineEventData
from dagster._core.execution.api import create_execution_plan, execute_run_iterator
from dagster._core.execution.build_resources import build_resources
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.instance import DagsterInstance
from dagster._core.instance.ref import InstanceRef
from dagster._core.remote_origin import CodeLocationOrigin
from dagster._core.remote_representation.external_data import (
    JobDataSnap,
    PartitionConfigSnap,
    PartitionExecutionErrorSnap,
    PartitionExecutionParamSnap,
    PartitionNamesSnap,
    PartitionSetExecutionParamSnap,
    PartitionTagsSnap,
    RemoteJobSubsetResult,
    ScheduleExecutionErrorSnap,
    SensorExecutionErrorSnap,
    job_name_for_partition_set_snap_name,
)
from dagster._core.snap.execution_plan_snapshot import snapshot_from_execution_plan
from dagster._core.snowflake_partner import set_snowflake_partner_env_var
from dagster._core.storage.dagster_run import DagsterRun, DagsterRunStatus
from dagster._core.storage.tags import RESUME_ATTEMPT_NUMBER_TAG
from dagster._grpc.types import (
    CANCEL_START_WAIT_SECONDS,
    MAX_CONCURRENT_CANCELS,
    MAX_CONCURRENT_POLLS,
    MAX_POLL_ITEMS,
    ExecuteExternalJobArgs,
    ExecutionPlanSnapshotArgs,
    ExternalRunPollResult,
    ExternalRunToPoll,
    PollError,
    PollErrorKind,
    PollExternalRunsResult,
)
from dagster._serdes import deserialize_value
from dagster._time import datetime_from_timestamp
from dagster._utils import start_termination_thread
from dagster._utils.error import SerializableErrorInfo, serializable_error_info_from_exc_info
from dagster._utils.interrupts import capture_interrupts

if TYPE_CHECKING:
    from dagster._core.definitions.external_run_status import ExternalRunStatus
    from dagster._core.definitions.schedule_definition import ScheduleExecutionData
    from dagster._core.definitions.sensor_definition import SensorExecutionData


@whitelist_for_serdes
@record
class IPCErrorMessage:
    """This represents a user error encountered during the IPC call. This indicates a business
    logic error, rather than a protocol. Consider this a "task failed successfully"
    use case.
    """

    serializable_error_info: SerializableErrorInfo
    message: str | None


class RunInSubprocessComplete:
    """Sentinel passed over multiprocessing Queue when subprocess is complete."""


class StartRunInSubprocessSuccessful:
    """Sentinel passed over multiprocessing Queue when launch is successful in subprocess."""


def _report_run_failed_if_not_finished(
    instance: DagsterInstance, run_id: str
) -> Generator[DagsterEvent, None, None]:
    check.inst_param(instance, "instance", DagsterInstance)
    dagster_run = instance.get_run_by_id(run_id)
    if dagster_run and (not dagster_run.is_finished):
        yield instance.report_run_failed(dagster_run)


def _resume_if_current_attempt(
    instance: DagsterInstance, dagster_run: DagsterRun, resume_attempt_number: int
) -> DagsterEvent | None:
    """Store RUN_RESUMED, which sets the run to STARTED, only if the run is still STARTING on
    ``resume_attempt_number``; returns the event if it was stored, else None.

    The storage checks the run and stores the event atomically, so at most one worker runs.
    """
    run_resumed = DagsterEvent(
        event_type_value=DagsterEventType.RUN_RESUMED.value,
        job_name=dagster_run.job_name,
        message=f'Resumed execution of run for "{dagster_run.job_name}".',
    )
    stored = instance.report_dagster_event_if_status(
        run_resumed,
        dagster_run.run_id,
        expected_status=DagsterRunStatus.STARTING,
        expected_tags={RESUME_ATTEMPT_NUMBER_TAG: str(resume_attempt_number)},
    )
    return run_resumed if stored else None


def core_execute_run(
    recon_job: ReconstructableJob,
    dagster_run: DagsterRun,
    instance: DagsterInstance,
    *,
    inject_env_vars: bool,
    resume_mode: ResumeMode | None = None,
    resume_attempt_number: int | None = None,
) -> Generator[DagsterEvent, None, None]:
    check.inst_param(recon_job, "recon_job", ReconstructableJob)
    check.inst_param(dagster_run, "dagster_run", DagsterRun)
    check.inst_param(instance, "instance", DagsterInstance)

    if resume_mode == ResumeMode.SUSPENSION and resume_attempt_number is not None:
        try:
            run_resumed = _resume_if_current_attempt(instance, dagster_run, resume_attempt_number)
        except Exception:
            # Exit 0 without executing: a non-zero exit can make the launcher's health check fail
            # the run. If the host did not store the event, the start timeout sets the run back to
            # SUSPENDED; if it did, the run is STARTED with no worker and a health check fails it.
            # Executing is unsafe either way, since this worker cannot tell whose write won.
            message = (
                f"Exiting without executing: storing the RUN_RESUMED event for resume attempt"
                f" {resume_attempt_number} failed."
            )
            error = serializable_error_info_from_exc_info(sys.exc_info())
            # If the host can't be reached, storing this engine event raises too. Log the message to
            # this process's log instead, so the worker still exits with code 0.
            try:
                event = instance.report_engine_event(
                    message, dagster_run, EngineEventData.engine_error(error)
                )
            except Exception:
                logging.getLogger("dagster").warning(message, exc_info=True)
            else:
                yield event
            return
        if run_resumed is None:
            current = instance.get_run_by_id(dagster_run.run_id)
            state_message = (
                f"its status is {current.status.value} and its resume attempt number is"
                f" {current.tags.get(RESUME_ATTEMPT_NUMBER_TAG)}"
                if current
                else "it no longer exists"
            )
            yield instance.report_engine_event(
                f"Exiting without executing: this worker is for resume attempt"
                f" {resume_attempt_number}, but the run is not STARTING on that attempt; {state_message}.",
                dagster_run,
            )
            return
        yield run_resumed

    set_snowflake_partner_env_var()

    if inject_env_vars:
        try:
            location_name = (
                dagster_run.remote_job_origin.location_name
                if dagster_run.remote_job_origin
                else None
            )

            instance.inject_env_vars(location_name)
        except Exception:
            yield instance.report_engine_event(
                "Error while loading environment variables.",
                dagster_run,
                EngineEventData.engine_error(serializable_error_info_from_exc_info(sys.exc_info())),
            )
            yield from _report_run_failed_if_not_finished(instance, dagster_run.run_id)
            raise

    # try to load the pipeline definition early
    try:
        # add in cached metadata to load repository more efficiently
        if dagster_run.has_repository_load_data:
            execution_plan_snapshot = instance.get_execution_plan_snapshot(
                check.not_none(dagster_run.execution_plan_snapshot_id)
            )
            recon_job = recon_job.with_repository_load_data(
                execution_plan_snapshot.repository_load_data,
            )
        recon_job.get_definition()
    except Exception:
        yield instance.report_engine_event(
            "Could not load job definition.",
            dagster_run,
            EngineEventData.engine_error(serializable_error_info_from_exc_info(sys.exc_info())),
        )
        yield from _report_run_failed_if_not_finished(instance, dagster_run.run_id)
        raise

    # Reload the run to verify that its status didn't change while the pipeline was loaded
    dagster_run = check.not_none(
        instance.get_run_by_id(dagster_run.run_id),
        f"Job run with id '{dagster_run.run_id}' was deleted after the run worker started.",
    )

    try:
        yield from execute_run_iterator(
            recon_job,
            dagster_run,
            instance,
            resume_mode=resume_mode,
        )
    except (KeyboardInterrupt, DagsterExecutionInterruptedError):
        yield from _report_run_failed_if_not_finished(instance, dagster_run.run_id)
        yield instance.report_engine_event(
            message="Run execution terminated by interrupt",
            dagster_run=dagster_run,
        )
        raise
    except Exception:
        yield instance.report_engine_event(
            "An exception was thrown during execution that is likely a framework error, "
            "rather than an error in user code.",
            dagster_run,
            EngineEventData.engine_error(serializable_error_info_from_exc_info(sys.exc_info())),
        )
        yield from _report_run_failed_if_not_finished(instance, dagster_run.run_id)
        raise


@contextmanager
def _instance_from_ref_for_dynamic_partitions(
    instance_ref: InstanceRef | None, partitions_def: PartitionsDefinition
) -> Iterator[DagsterInstance | None]:
    # Certain gRPC servers do not have access to the instance, so we only attempt to instantiate
    # the instance when necessary for dynamic partitions: https://github.com/dagster-io/dagster/issues/12440

    with (
        DagsterInstance.from_ref(instance_ref)
        if (instance_ref and (_partitions_def_contains_dynamic_partitions_def(partitions_def)))
        else nullcontext()
    ) as instance:
        yield instance


def _run_in_subprocess(
    serialized_execute_run_args: str,
    recon_pipeline: ReconstructableJob,
    termination_event: Any,
    subprocess_status_handler,
    run_event_handler,
) -> None:
    done_event = threading.Event()
    # Joined before this process exits: once woken, the thread briefly holds the termination
    # event's lock, which the code server shares, and an exit then leaves it held for good.
    termination_thread = start_termination_thread(termination_event, done_event)

    exit_stack = ExitStack()
    try:
        execute_run_args = deserialize_value(serialized_execute_run_args, ExecuteExternalJobArgs)

        instance_ref = check.not_none(execute_run_args.instance_ref)
        instance = exit_stack.enter_context(DagsterInstance.from_ref(instance_ref))
        dagster_run = instance.get_run_by_id(execute_run_args.run_id)

        if not dagster_run:
            raise DagsterRunNotFoundError(
                f"gRPC server could not load run {execute_run_args.run_id} in order to execute it. Make sure that"
                " the gRPC server has access to your run storage.",
                invalid_run_id=execute_run_args.run_id,
            )

        pid = os.getpid()

    except:
        serializable_error_info = serializable_error_info_from_exc_info(sys.exc_info())
        event = IPCErrorMessage(
            serializable_error_info=serializable_error_info,
            message=f"Error during RPC setup for executing run: {serializable_error_info.message}",
        )
        subprocess_status_handler(event)
        subprocess_status_handler(RunInSubprocessComplete())
        exit_stack.close()
        # set events to stop the termination thread on exit
        done_event.set()
        termination_event.set()
        termination_thread.join(timeout=5)
        return

    subprocess_status_handler(StartRunInSubprocessSuccessful())

    run_event_handler(
        instance.report_engine_event(
            f"Started process for {'resuming ' if execute_run_args.resume_mode else ''}run"
            f" (pid: {pid}).",
            dagster_run,
            EngineEventData.in_process(pid),
        )
    )

    # This is so nasty but seemingly unavoidable
    # https://amir.rachum.com/blog/2017/03/03/generator-cleanup/
    closed = False
    try:
        for event in core_execute_run(
            recon_pipeline,
            dagster_run,
            instance,
            inject_env_vars=False,
            resume_mode=execute_run_args.resume_mode,
            resume_attempt_number=execute_run_args.resume_attempt_number,
        ):
            run_event_handler(event)
    except GeneratorExit:
        closed = True
        raise
    except:
        # Relies on core_execute_run logging all exceptions to the event log before raising
        pass
    finally:
        if not closed:
            run_event_handler(
                instance.report_engine_event(
                    f"Process for run exited (pid: {pid}).",
                    dagster_run,
                )
            )
        subprocess_status_handler(RunInSubprocessComplete())
        exit_stack.close()
        # set events to stop the termination thread on exit
        done_event.set()
        termination_event.set()
        termination_thread.join(timeout=5)


def start_run_in_subprocess(
    serialized_execute_run_args, recon_pipeline, event_queue, termination_event
):
    with capture_interrupts():
        _run_in_subprocess(
            serialized_execute_run_args,
            recon_pipeline,
            termination_event,
            subprocess_status_handler=event_queue.put,
            run_event_handler=lambda x: None,
        )


def get_external_pipeline_subset_result(
    repo_def: RepositoryDefinition,
    recon_repo: ReconstructableRepository,
    job_name: str,
    op_selection: Sequence[str] | None,
    asset_selection: AbstractSet[AssetKey] | None,
    asset_check_selection: AbstractSet[AssetCheckKey] | None,
    include_parent_snapshot: bool,
):
    try:
        definition = repo_def.get_maybe_subset_job_def(
            job_name,
            op_selection=op_selection,
            asset_selection=asset_selection,
            asset_check_selection=asset_check_selection,
        )
        job_data_snap = JobDataSnap.from_job_def(
            definition, include_parent_snapshot=include_parent_snapshot
        )
        return RemoteJobSubsetResult(
            success=True,
            job_data_snap=job_data_snap,
            repository_python_origin=recon_repo.get_python_origin(),
        )
    except Exception:
        return RemoteJobSubsetResult(
            success=False, error=serializable_error_info_from_exc_info(sys.exc_info())
        )


def get_external_schedule_execution(
    repo_def: RepositoryDefinition,
    instance_ref: InstanceRef | None,
    schedule_name: str,
    scheduled_execution_timestamp: float | None,
    scheduled_execution_timezone: str | None,
    log_key: Sequence[str] | None,
) -> Union["ScheduleExecutionData", ScheduleExecutionErrorSnap]:
    from dagster._core.execution.resources_init import get_transitive_required_resource_keys

    try:
        schedule_def = repo_def.get_schedule_def(schedule_name)
        scheduled_execution_time = (
            datetime_from_timestamp(
                scheduled_execution_timestamp,
                tz=scheduled_execution_timezone or "UTC",
            )
            if scheduled_execution_timestamp
            else None
        )

        required_resource_keys = get_transitive_required_resource_keys(
            schedule_def.required_resource_keys, repo_def.get_top_level_resources()
        )
        resources_to_build = {
            k: v
            for k, v in repo_def.get_top_level_resources().items()
            if k in required_resource_keys
        }
        with ScheduleEvaluationContext(
            instance_ref,
            scheduled_execution_time,
            log_key,
            repo_def.name,
            schedule_name,
            resources=resources_to_build,
            repository_def=repo_def,
        ) as schedule_context:
            with user_code_error_boundary(
                ScheduleExecutionError,
                lambda: (
                    f"Error occurred during the execution function for schedule {schedule_def.name}"
                ),
            ):
                return schedule_def.evaluate_tick(schedule_context)
    except Exception:
        return ScheduleExecutionErrorSnap(
            error=serializable_error_info_from_exc_info(sys.exc_info())
        )


def get_external_sensor_execution(
    repo_def: RepositoryDefinition,
    code_location_origin: CodeLocationOrigin,
    instance_ref: InstanceRef | None,
    sensor_name: str,
    last_tick_completion_timestamp: float | None,
    last_run_key: str | None,
    cursor: str | None,
    log_key: Sequence[str] | None,
    last_sensor_start_timestamp: float | None,
) -> Union["SensorExecutionData", SensorExecutionErrorSnap]:
    from dagster._core.execution.resources_init import get_transitive_required_resource_keys

    try:
        sensor_def = repo_def.get_sensor_def(sensor_name)

        required_resource_keys = get_transitive_required_resource_keys(
            sensor_def.required_resource_keys, repo_def.get_top_level_resources()
        )
        resources_to_build = {
            k: v
            for k, v in repo_def.get_top_level_resources().items()
            if k in required_resource_keys
        }

        with SensorEvaluationContext(
            instance_ref,
            last_tick_completion_time=last_tick_completion_timestamp,
            last_run_key=last_run_key,
            cursor=cursor,
            log_key=log_key,
            repository_name=repo_def.name,
            repository_def=repo_def,
            sensor_name=sensor_name,
            resources=resources_to_build,
            last_sensor_start_time=last_sensor_start_timestamp,
            code_location_origin=code_location_origin,
        ) as sensor_context:
            with user_code_error_boundary(
                SensorExecutionError,
                lambda: (
                    f"Error occurred during the execution of evaluation_fn for sensor {sensor_def.name}"
                ),
            ):
                return sensor_def.evaluate_tick(sensor_context)
    except Exception:
        return SensorExecutionErrorSnap(error=serializable_error_info_from_exc_info(sys.exc_info()))


def _partitions_def_contains_dynamic_partitions_def(partitions_def: PartitionsDefinition) -> bool:
    if isinstance(partitions_def, DynamicPartitionsDefinition):
        return True
    if isinstance(partitions_def, MultiPartitionsDefinition):
        return any(
            _partitions_def_contains_dynamic_partitions_def(dimension.partitions_def)
            for dimension in partitions_def.partitions_defs
        )
    return False


def _get_job_partitions_and_config_for_partition_set_name(
    repo_def: RepositoryDefinition,
    partition_set_name: str,
) -> tuple[JobDefinition, PartitionsDefinition, PartitionedConfig]:
    job_name = job_name_for_partition_set_snap_name(partition_set_name)
    job_def = repo_def.get_job(job_name)
    assert job_def.partitions_def and job_def.partitioned_config, (
        f"Job {job_def.name} corresponding to external partition set {partition_set_name} does not"
        " have a partitions_def"
    )
    return job_def, job_def.partitions_def, job_def.partitioned_config


def get_partition_config(
    repo_def: RepositoryDefinition,
    job_name: str,
    partition_key: str,
    instance_ref: InstanceRef | None = None,
) -> PartitionConfigSnap | PartitionExecutionErrorSnap:
    try:
        job_def = repo_def.get_job(job_name)

        with user_code_error_boundary(
            PartitionExecutionError,
            lambda: (
                "Error occurred during the evaluation of the `run_config_for_partition`"
                f" function for job {job_name}"
            ),
        ):
            run_config = job_def.get_run_config_for_partition_key(partition_key)
            return PartitionConfigSnap(name=partition_key, run_config=run_config)
    except Exception:
        return PartitionExecutionErrorSnap(
            error=serializable_error_info_from_exc_info(sys.exc_info())
        )


def get_partition_names(
    repo_def: RepositoryDefinition, job_name: str
) -> PartitionNamesSnap | PartitionExecutionErrorSnap:
    try:
        job_def = repo_def.get_job(job_name)

        with user_code_error_boundary(
            PartitionExecutionError,
            lambda: (
                "Error occurred during the execution of the partition generation function for"
                f" partitioned config on job '{job_def.name}'"
            ),
        ):
            return PartitionNamesSnap(
                partition_names=job_def.get_partition_keys(selected_asset_keys=None)
            )
    except Exception:
        return PartitionExecutionErrorSnap(
            error=serializable_error_info_from_exc_info(sys.exc_info())
        )


def get_partition_tags(
    repo_def: RepositoryDefinition,
    job_name: str,
    partition_name: str,
    instance_ref: InstanceRef | None = None,
) -> PartitionTagsSnap | PartitionExecutionErrorSnap:
    try:
        job_def = repo_def.get_job(job_name)

        with user_code_error_boundary(
            PartitionExecutionError,
            lambda: (
                "Error occurred during the evaluation of the `tags_for_partition` function for"
                f" partitioned config on job '{job_def.name}'"
            ),
        ):
            tags = job_def.get_tags_for_partition_key(partition_name, selected_asset_keys=None)
            return PartitionTagsSnap(name=partition_name, tags=tags)

    except Exception:
        return PartitionExecutionErrorSnap(
            error=serializable_error_info_from_exc_info(sys.exc_info())
        )


def get_external_execution_plan_snapshot(
    repo_def: RepositoryDefinition,
    job_name: str,
    args: ExecutionPlanSnapshotArgs,
):
    job_def = repo_def.get_maybe_subset_job_def(
        job_name,
        op_selection=args.op_selection,
        asset_selection=args.asset_selection,
        asset_check_selection=args.asset_check_selection,
    )

    return snapshot_from_execution_plan(
        create_execution_plan(
            job_def,
            run_config=args.run_config,
            step_keys_to_execute=args.step_keys_to_execute,
            known_state=args.known_state,
            instance_ref=args.instance_ref,
            repository_load_data=repo_def.repository_load_data,
        ),
        args.job_snapshot_id,
    )


def get_partition_set_execution_param_data(
    repo_def: RepositoryDefinition,
    partition_set_name: str,
    partition_names: Sequence[str],
    instance_ref: InstanceRef | None = None,
) -> PartitionSetExecutionParamSnap | PartitionExecutionErrorSnap:
    (
        job_def,
        _partitions_def,
        partitioned_config,
    ) = _get_job_partitions_and_config_for_partition_set_name(repo_def, partition_set_name)

    try:
        partition_data = []
        for key in partition_names:

            def _error_message_fn(partition_name: str):
                return lambda: (
                    "Error occurred during the partition config and tag generation for"
                    f" '{partition_name}' in partitioned config on job '{job_def.name}'"
                )

            with user_code_error_boundary(PartitionExecutionError, _error_message_fn(key)):
                run_config = partitioned_config.get_run_config_for_partition_key(key)
                tags = partitioned_config.get_tags_for_partition_key(key, job_name=job_def.name)

            partition_data.append(
                PartitionExecutionParamSnap(
                    name=key,
                    tags=tags,
                    run_config=run_config,
                )
            )

        return PartitionSetExecutionParamSnap(partition_data=partition_data)
    except Exception:
        return PartitionExecutionErrorSnap(
            error=serializable_error_info_from_exc_info(sys.exc_info())
        )


def get_notebook_data(notebook_path):
    check.str_param(notebook_path, "notebook_path")

    if not notebook_path.endswith(".ipynb"):
        raise Exception(
            "unexpected file extension for notebooks. Please provide a path that ends with"
            " '.ipynb'."
        )

    requested_path = os.path.abspath(notebook_path)
    working_dir = os.path.abspath(os.getcwd())

    common_prefix = os.path.commonpath([requested_path, working_dir])
    if common_prefix != working_dir:
        raise Exception(
            "Access denied. Notebook path must be within the current working directory."
        )

    with open(requested_path, "rb") as f:
        content = f.read()
        return content


@functools.cache
def _poll_pool() -> ThreadPoolExecutor:
    """One pool for the server's life, capped so polls that never return cannot pile up threads."""
    return ThreadPoolExecutor(
        max_workers=MAX_CONCURRENT_POLLS, thread_name_prefix="external-run-poll"
    )


@functools.cache
def _cancel_pool() -> ThreadPoolExecutor:
    return ThreadPoolExecutor(
        max_workers=MAX_CONCURRENT_CANCELS, thread_name_prefix="external-run-cancel"
    )


_poll_pool_lock = threading.Lock()
# ``_poll_key`` of polls and cancels submitted and not yet finished, with their request's time limit
# and whether each is a cancel; a handle whose last one is still running is reported as busy rather
# than sent again.
_polls_in_flight: dict[tuple[str, ...], tuple[float, bool]] = {}
# When each of those started running, so one still waiting for a thread doesn't count as stuck.
_polls_started: dict[tuple[str, ...], float] = {}
# How many requests are building each connection's resources, keyed like
# ``_connection_lookup_key``. A setup that hangs holds its request's thread, so a poll does not start
# another while one is going, and cancels start at most _MAX_CANCEL_SETUPS.
_builds_in_flight: dict[tuple[str, str, str], int] = {}
_build_finished = threading.Condition(_poll_pool_lock)
# Cancels building one connection at once. The host sends a cancel once, so a cancel waits for a
# slot rather than fail on another request's setup, but setups that hang hold only this many.
_MAX_CANCEL_SETUPS = 4


def poll_external_runs(
    repo_def: RepositoryDefinition,
    instance_ref: InstanceRef,
    items: Sequence[ExternalRunToPoll],
    timeout: int,
    cancel: bool = False,
) -> PollExternalRunsResult:
    """Call ``poll``, or with ``cancel`` call ``cancel``, on the connection behind each external
    run, in parallel.

    ``timeout`` covers the polls, not building the resources. A resource whose setup hangs holds
    one request's thread; later requests for the same resources report an error instead.
    """
    try:
        if len(items) > MAX_POLL_ITEMS:
            raise DagsterInvariantViolationError(
                f"A poll request may carry at most {MAX_POLL_ITEMS} items, got {len(items)};"
                " split the batch."
            )
        action = "cancel" if cancel else "poll"
        threads = MAX_CONCURRENT_CANCELS if cancel else MAX_CONCURRENT_POLLS
        if _stuck_poll_count(cancel=cancel) >= threads:
            # Every thread is held, so nothing in this request could run: fail it as a whole
            # rather than report each item as queued.
            raise DagsterInvariantViolationError(
                f"All {threads} {action} threads on this code server are held by {action}s past"
                f" their time limit, so no external run can be sent a {action}. An external-run"
                f" connection's {action} is likely making a network call with no time limit."
            )
        with ExitStack() as stack:
            instance = stack.enter_context(DagsterInstance.from_ref(instance_ref))
            connections = _build_connections(
                repo_def, items, instance, stack, cancel=cancel, setup_wait=timeout
            )
            # a future, None for a handle whose last poll is still running, or why there is no
            # connection to poll with
            polls: list[Future[ExternalRunStatus | None] | PollError | None] = []
            # items with the same connection and handle, such as two runs reattached to the same
            # work, share one poll
            submitted: dict[tuple[str, ...], Future[ExternalRunStatus | None] | None] = {}
            for item in items:
                connection = connections[_connection_lookup_key(item)]
                if isinstance(connection, PollError):
                    polls.append(connection)
                    continue
                # a cancel is not held up by a poll of the same handle that is still running
                key = (*_poll_key(item), "cancel") if cancel else _poll_key(item)
                if key not in submitted:
                    submitted[key] = _submit_poll(
                        connection, item.handle, key, cancel=cancel, timeout=timeout
                    )
                polls.append(submitted[key])
            if cancel:
                _wait_for_cancels(
                    {key: call for key, call in submitted.items() if call is not None}, timeout
                )
            else:
                # One deadline for the batch, so hung polls cannot add up to N * timeout. Queued
                # polls are cancelled so they do not run later against torn-down resources.
                _, not_done = wait([p for p in polls if isinstance(p, Future)], timeout=timeout)
                for future in not_done:
                    future.cancel()
            results = [_poll_outcome(poll, timeout, action) for poll in polls]

        return PollExternalRunsResult(results=results, cancelled=cancel)
    except Exception:
        return PollExternalRunsResult(
            results=[], error=serializable_error_info_from_exc_info(sys.exc_info())
        )


def _wait_for_cancels(
    calls: Mapping[tuple[str, ...], "Future[ExternalRunStatus | None]"], timeout: float
) -> None:
    """Wait for each cancel to return, or to run for ``timeout`` seconds. The host sends a cancel
    once, so one still waiting for a thread gets CANCEL_START_WAIT_SECONDS more to start, then its
    full ``timeout``; one that hasn't started by then is dropped.
    """
    start_by = time.monotonic() + timeout + CANCEL_START_WAIT_SECONDS
    pending = dict(calls)
    while pending:
        now = time.monotonic()
        with _poll_pool_lock:
            started = {key: _polls_started.get(key) for key in pending}
        deadlines = {}
        for key, call in list(pending.items()):
            started_at = started[key]
            deadline = start_by if started_at is None else started_at + timeout
            # A call that starts after the read can't be dropped; its start deadline then
            # applies until the next pass reads its start time.
            if now >= deadline and (started_at is not None or call.cancel()):
                del pending[key]
            else:
                deadlines[key] = deadline
        if pending:
            wait(
                pending.values(),
                timeout=max(0.0, min(deadlines.values()) - now),
                return_when=FIRST_COMPLETED,
            )
            pending = {key: call for key, call in pending.items() if not call.done()}


def _build_connections(
    repo_def: RepositoryDefinition,
    items: Sequence[ExternalRunToPoll],
    instance: DagsterInstance,
    stack: ExitStack,
    *,
    cancel: bool,
    setup_wait: float,
) -> dict[tuple[str, str, str], ExternalRunConnection | PollError]:
    """One connection per job, resource key, and resource config among ``items``.

    A connection that cannot be built is replaced by the reason, so the rest of the batch is still
    polled. A cancel waits up to ``setup_wait`` seconds in all for setup slots.
    """
    connections: dict[tuple[str, str, str], ExternalRunConnection | PollError] = {}
    setup_deadline = time.monotonic() + setup_wait
    for item in items:
        key = _connection_lookup_key(item)
        if key in connections:
            continue
        with _build_finished:
            if cancel:
                started = _build_finished.wait_for(
                    lambda key=key: _builds_in_flight.get(key, 0) < _MAX_CANCEL_SETUPS,
                    timeout=max(0.0, setup_deadline - time.monotonic()),
                )
                busy = (
                    None
                    if started
                    else f"{_MAX_CANCEL_SETUPS} earlier requests are still setting up resource"
                    f" {item.resource_key!r} for job {item.job_name}; their setup may not be"
                    " returning"
                )
            else:
                busy = (
                    f"an earlier request is still setting up resource {item.resource_key!r} for"
                    f" job {item.job_name}; its setup may not be returning"
                    if _builds_in_flight.get(key, 0)
                    else None
                )
            if busy is not None:
                connections[key] = PollError(kind=PollErrorKind.POLLER_BUSY, message=busy)
                continue
            _builds_in_flight[key] = _builds_in_flight.get(key, 0) + 1
        try:
            connections[key] = _build_connection(repo_def, item, instance, stack)
        except Exception as err:
            connections[key] = _unavailable(err, "cancel" if cancel else "poll")
        finally:
            with _build_finished:
                _builds_in_flight[key] -= 1
                if not _builds_in_flight[key]:
                    del _builds_in_flight[key]
                _build_finished.notify_all()
    return connections


def _unavailable(err: Exception, action: str) -> PollError:
    return PollError(
        kind=PollErrorKind.RESOURCE_UNAVAILABLE,
        message=f"could not get a connection to {action} with ({type(err).__name__}: {err})",
    )


def _submit_poll(
    connection: ExternalRunConnection,
    handle: ExternalRunLaunchHandle,
    key: tuple[str, ...],
    *,
    cancel: bool,
    timeout: float,
) -> "Future[ExternalRunStatus | None] | None":
    """Queue one poll, or cancel, on the shared pool, or None if the handle's last one has not
    finished.
    """
    with _poll_pool_lock:
        if key in _polls_in_flight:
            return None
        # its own limit, since a cancel's request allows less time than a poll's
        _polls_in_flight[key] = (timeout, cancel)
        # under the lock, so concurrent first requests create one pool
        pool = _cancel_pool() if cancel else _poll_pool()

    def _release(_: "Future[ExternalRunStatus | None]") -> None:
        with _poll_pool_lock:
            _polls_in_flight.pop(key, None)
            _polls_started.pop(key, None)

    def _run() -> "ExternalRunStatus | None":
        with _poll_pool_lock:
            _polls_started[key] = time.monotonic()
        return _poll_or_cancel(connection, handle, cancel)

    future = pool.submit(_run)
    # done callbacks also fire on cancel, so a queued poll that never runs still frees its key
    future.add_done_callback(_release)
    return future


def _poll_or_cancel(
    connection: ExternalRunConnection, handle: ExternalRunLaunchHandle, cancel: bool
) -> "ExternalRunStatus | None":
    if cancel:
        # A connection's cancel may return the engine's response, which the result has no field for.
        connection.cancel(handle)
        return None
    return connection.poll(handle)


def _stuck_poll_count(*, cancel: bool) -> int:
    """How many polls, or with ``cancel`` cancels, have run longer than the time limit of the
    request that sent them.
    """
    now = time.monotonic()
    with _poll_pool_lock:
        return sum(
            1
            for key, (limit, is_cancel) in _polls_in_flight.items()
            if is_cancel == cancel and key in _polls_started and now > _polls_started[key] + limit
        )


def _connection_lookup_key(item: ExternalRunToPoll) -> tuple[str, str, str]:
    # runs of one job share a connection only when their resource config matches
    return (item.job_name, item.resource_key, json.dumps(item.resources_config, sort_keys=True))


def _poll_key(item: ExternalRunToPoll) -> tuple[str, str, str, str, str]:
    # with the connection, since two engines of one kind can return the same run id
    return (*_connection_lookup_key(item), item.handle.engine_name, item.handle.external_run_id)


def _build_connection(
    repo_def: RepositoryDefinition,
    item: ExternalRunToPoll,
    instance: DagsterInstance,
    stack: ExitStack,
) -> ExternalRunConnection:
    """Instantiate the resource behind this external run and return its connection."""
    from dagster._core.execution.resources_init import get_transitive_required_resource_keys

    # A job's resources include the top-level ones and those bound to the job or its assets.
    job_resources = repo_def.get_job(item.job_name).resource_defs
    if item.resource_key not in job_resources:
        raise DagsterInvariantViolationError(
            f"Job {item.job_name} has no resource {item.resource_key!r} to reach external run"
            f" {item.handle.external_run_id} with."
        )
    required_keys = get_transitive_required_resource_keys({item.resource_key}, job_resources)
    resources = stack.enter_context(
        build_resources(
            {k: job_resources[k] for k in required_keys},
            instance=instance,
            resource_config={k: v for k, v in item.resources_config.items() if k in required_keys},
        )
    )
    return external_run_connection_from(getattr(resources, item.resource_key))


def _poll_outcome(
    poll: "Future[ExternalRunStatus | None] | PollError | None", timeout: int, action: str
) -> ExternalRunPollResult:
    """The item's status (None after a cancel), or why the ``action`` ("poll" or "cancel")
    failed.
    """
    if isinstance(poll, PollError):
        error = poll
    elif poll is None:
        error = PollError(
            kind=PollErrorKind.POLLER_BUSY,
            message=f"an earlier {action} of this handle is still running",
        )
    elif poll.cancelled():
        # a cancel gets longer to start, since the host sends it once
        waited = timeout + (CANCEL_START_WAIT_SECONDS if action == "cancel" else 0)
        error = PollError(
            kind=PollErrorKind.POLLER_BUSY,
            message=f"{action} was still queued when the {waited}s deadline passed",
        )
    elif not poll.done():
        error = PollError(
            kind=PollErrorKind.TIMED_OUT, message=f"{action} did not return within {timeout}s"
        )
    else:
        try:
            return ExternalRunPollResult(status=poll.result())
        except Exception as e:
            error = PollError(
                kind=PollErrorKind.POLL_FAILED, message=f"{action} raised {type(e).__name__}: {e}"
            )
    return ExternalRunPollResult(status=None, error=error)
