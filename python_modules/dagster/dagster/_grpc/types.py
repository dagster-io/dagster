import base64
import zlib
from collections.abc import Mapping, Sequence
from enum import Enum
from typing import AbstractSet, Any  # noqa: UP035

from dagster_shared.record import IHaveNew, copy, record, record_custom
from dagster_shared.serdes.objects.models.defs_state_info import DefsStateInfo
from dagster_shared.serdes.serdes import SetToSequenceFieldSerializer

import dagster._check as check
from dagster._core.code_pointer import CodePointer
from dagster._core.definitions.asset_checks.asset_check_spec import AssetCheckKey
from dagster._core.definitions.events import AssetKey
from dagster._core.definitions.external_run_status import ExternalRunStatus
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle
from dagster._core.execution.plan.state import KnownExecutionState
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.execution.retries import RetryMode
from dagster._core.instance.ref import InstanceRef
from dagster._core.origin import JobPythonOrigin, get_python_environment_entry_point
from dagster._core.remote_origin import CodeLocationOrigin, RemoteJobOrigin, RemoteRepositoryOrigin
from dagster._core.remote_representation.external_data import (
    DEFAULT_MODE_NAME,
    job_name_for_partition_set_snap_name,
)
from dagster._serdes import serialize_value, whitelist_for_serdes
from dagster._utils.error import SerializableErrorInfo


@whitelist_for_serdes(
    storage_field_names={
        "job_origin": "pipeline_origin",
        "job_snapshot_id": "pipeline_snapshot_id",
        "op_selection": "solid_selection",
    }
)
@record
class ExecutionPlanSnapshotArgs:
    job_origin: RemoteJobOrigin
    op_selection: Sequence[str]
    run_config: Mapping[str, object]
    step_keys_to_execute: Sequence[str] | None
    job_snapshot_id: str
    known_state: KnownExecutionState | None = None
    instance_ref: InstanceRef | None = None
    asset_selection: AbstractSet[AssetKey] | None = None
    asset_check_selection: AbstractSet[AssetCheckKey] | None = None
    mode: str = DEFAULT_MODE_NAME


def _get_entry_point(origin: JobPythonOrigin):
    return (
        origin.repository_origin.entry_point
        if origin.repository_origin.entry_point
        else get_python_environment_entry_point(origin.executable_path)
    )


@whitelist_for_serdes(
    storage_field_names={
        "job_origin": "pipeline_origin",
        "run_id": "pipeline_run_id",
    }
)
@record_custom
class ExecuteRunArgs(IHaveNew):
    # Deprecated, only needed for back-compat since it can be pulled from the PipelineRun
    job_origin: JobPythonOrigin
    run_id: str
    instance_ref: InstanceRef | None
    set_exit_code_on_failure: bool | None

    def __new__(
        cls,
        job_origin: JobPythonOrigin,
        run_id: str,
        instance_ref: InstanceRef | None,
        set_exit_code_on_failure: bool | None = None,
    ):
        return super().__new__(
            cls,
            job_origin=job_origin,
            run_id=run_id,
            instance_ref=instance_ref,
            # for back-compat: only True or None allowed
            set_exit_code_on_failure=True if set_exit_code_on_failure is True else None,
        )

    def get_command_args(self) -> Sequence[str]:
        return [
            *_get_entry_point(self.job_origin),
            "api",
            "execute_run",
            serialize_value(self),
        ]


@whitelist_for_serdes(
    storage_field_names={
        "job_origin": "pipeline_origin",
        "run_id": "pipeline_run_id",
    },
    skip_when_none_fields={"resume_mode", "resume_attempt_number"},
)
@record_custom
class ResumeRunArgs(IHaveNew):
    # Deprecated, only needed for back-compat since it can be pulled from the DagsterRun
    job_origin: JobPythonOrigin
    run_id: str
    instance_ref: InstanceRef | None
    set_exit_code_on_failure: bool | None
    # None means ResumeMode.FAILURE, what every resume meant before runs could suspend
    resume_mode: ResumeMode | None
    resume_attempt_number: int | None

    def __new__(
        cls,
        *,
        job_origin: JobPythonOrigin,
        run_id: str,
        instance_ref: InstanceRef | None,
        set_exit_code_on_failure: bool | None = None,
        resume_mode: ResumeMode | None = None,
        resume_attempt_number: int | None = None,
    ):
        return super().__new__(
            cls,
            job_origin=job_origin,
            run_id=run_id,
            instance_ref=instance_ref,
            # for back-compat: only True or None allowed
            set_exit_code_on_failure=True if set_exit_code_on_failure is True else None,
            resume_mode=resume_mode,
            resume_attempt_number=resume_attempt_number,
        )

    def get_command_args(self) -> Sequence[str]:
        return [
            *_get_entry_point(self.job_origin),
            "api",
            "resume_run",
            serialize_value(self),
        ]


@whitelist_for_serdes(
    storage_name="ExecuteExternalPipelineArgs",
    storage_field_names={
        "job_origin": "pipeline_origin",
        "run_id": "pipeline_run_id",
    },
    skip_when_none_fields={"resume_mode", "resume_attempt_number"},
)
@record
class ExecuteExternalJobArgs:
    job_origin: RemoteJobOrigin
    run_id: str
    instance_ref: InstanceRef | None
    resume_mode: ResumeMode | None = None
    resume_attempt_number: int | None = None


@whitelist_for_serdes(
    storage_field_names={
        "job_origin": "pipeline_origin",
        "run_id": "pipeline_run_id",
    }
)
@record_custom
class ExecuteStepArgs(IHaveNew):
    # Deprecated, only needed for back-compat since it can be pulled from the DagsterRun
    job_origin: JobPythonOrigin
    run_id: str
    step_keys_to_execute: Sequence[str] | None
    instance_ref: InstanceRef | None
    retry_mode: RetryMode | None
    known_state: KnownExecutionState | None
    should_verify_step: bool | None
    print_serialized_events: bool

    def __new__(
        cls,
        job_origin: JobPythonOrigin,
        run_id: str,
        step_keys_to_execute: Sequence[str] | None,
        instance_ref: InstanceRef | None = None,
        retry_mode: RetryMode | None = None,
        known_state: KnownExecutionState | None = None,
        should_verify_step: bool | None = None,
        print_serialized_events: bool | None = None,
    ):
        return super().__new__(
            cls,
            job_origin=job_origin,
            run_id=run_id,
            step_keys_to_execute=step_keys_to_execute,
            instance_ref=instance_ref,
            retry_mode=retry_mode,
            known_state=known_state,
            should_verify_step=should_verify_step if should_verify_step is not None else False,
            print_serialized_events=(
                print_serialized_events if print_serialized_events is not None else False
            ),
        )

    def _get_compressed_args(self) -> str:
        # Compress, then base64 encode so we can pass it around as a str
        return base64.b64encode(zlib.compress(serialize_value(self).encode())).decode()

    def get_command_args(self, skip_serialized_namedtuple: bool = False) -> Sequence[str]:
        """Get the command args to run this step. If skip_serialized_namedtuple is True, then get_command_env should
        be used to pass the args to Click using an env var.
        """
        return [
            *_get_entry_point(self.job_origin),
            "api",
            "execute_step",
            *(
                ["--compressed-input-json", self._get_compressed_args()]
                if not skip_serialized_namedtuple
                else []
            ),
        ]

    def get_command_env(self) -> Sequence[Mapping[str, str]]:
        """Get the env vars for overriding the Click args of this step. Used in conjuction with
        get_command_args(skip_serialized_namedtuple=True).
        """
        return [
            {"name": "DAGSTER_COMPRESSED_EXECUTE_STEP_ARGS", "value": self._get_compressed_args()},
        ]


@whitelist_for_serdes
@record
class LoadableRepositorySymbol:
    repository_name: str
    attribute: str


@whitelist_for_serdes
@record_custom
class ListRepositoriesResponse(IHaveNew):
    repository_symbols: Sequence[LoadableRepositorySymbol]
    executable_path: str | None
    repository_code_pointer_dict: Mapping[str, CodePointer]
    entry_point: Sequence[str] | None
    container_image: str | None
    container_context: Mapping[str, Any] | None
    dagster_library_versions: Mapping[str, str] | None
    defs_state_info: DefsStateInfo | None

    def __new__(
        cls,
        repository_symbols: Sequence[LoadableRepositorySymbol],
        executable_path: str | None = None,
        repository_code_pointer_dict: Mapping[str, CodePointer] | None = None,
        entry_point: Sequence[str] | None = None,
        container_image: str | None = None,
        container_context: Mapping[str, Any] | None = None,
        dagster_library_versions: Mapping[str, str] | None = None,
        defs_state_info: DefsStateInfo | None = None,
    ):
        return super().__new__(
            cls,
            repository_symbols=repository_symbols,
            executable_path=executable_path,
            repository_code_pointer_dict=(
                repository_code_pointer_dict if repository_code_pointer_dict is not None else {}
            ),
            entry_point=entry_point,
            container_image=container_image,
            container_context=container_context,
            dagster_library_versions=dagster_library_versions,
            defs_state_info=defs_state_info,
        )


@whitelist_for_serdes
@record_custom
class ListRepositoriesInput(IHaveNew):
    module_name: str | None
    python_file: str | None
    working_directory: str | None
    attribute: str | None

    def __new__(
        cls,
        module_name: str | None,
        python_file: str | None,
        working_directory: str | None,
        attribute: str | None,
    ):
        check.invariant(not (module_name and python_file), "Must set only one")
        check.invariant(module_name or python_file, "Must set at least one")
        return super().__new__(
            cls,
            module_name=module_name,
            python_file=python_file,
            working_directory=working_directory,
            attribute=attribute,
        )


@whitelist_for_serdes
@record
class PartitionArgs:
    repository_origin: RemoteRepositoryOrigin
    # This is here for backcompat. it's expected to always be f"{job_name}_partition_set".
    partition_set_name: str
    partition_name: str
    job_name: str | None = None
    instance_ref: InstanceRef | None = None

    def get_job_name(self) -> str:
        if self.job_name:
            return self.job_name
        else:
            return job_name_for_partition_set_snap_name(self.partition_set_name)


@whitelist_for_serdes
@record
class PartitionNamesArgs:
    repository_origin: RemoteRepositoryOrigin
    # This is here for backcompat. it's expected to always be f"{job_name}_partition_set".
    partition_set_name: str
    # This is introduced in the same release that we're making it possible for an asset job
    # to target assets with different PartitionsDefinitions. Prior user code versions can
    # (and do) safely ignore this parameter, because, in those versions, the job name on its
    # own is enough to specify which PartitionsDefinition to use.
    job_name: str | None = None

    def get_job_name(self) -> str:
        if self.job_name:
            return self.job_name
        else:
            return job_name_for_partition_set_snap_name(self.partition_set_name)


@whitelist_for_serdes
@record
class PartitionSetExecutionParamArgs:
    repository_origin: RemoteRepositoryOrigin
    partition_set_name: str
    partition_names: Sequence[str]
    instance_ref: InstanceRef | None = None


@whitelist_for_serdes(
    storage_name="PipelineSubsetSnapshotArgs",
    storage_field_names={
        "job_origin": "pipeline_origin",
        "op_selection": "solid_selection",
    },
    # asset_selection previously was erroneously represented as a sequence
    field_serializers={"asset_selection": SetToSequenceFieldSerializer},
)
@record_custom
class JobSubsetSnapshotArgs(IHaveNew):
    job_origin: RemoteJobOrigin
    op_selection: Sequence[str] | None
    asset_selection: AbstractSet[AssetKey] | None
    asset_check_selection: AbstractSet[AssetCheckKey] | None
    include_parent_snapshot: bool

    def __new__(
        cls,
        job_origin: RemoteJobOrigin,
        op_selection: Sequence[str] | None,
        asset_selection: AbstractSet[AssetKey] | None = None,
        asset_check_selection: AbstractSet[AssetCheckKey] | None = None,
        include_parent_snapshot: bool | None = None,
    ):
        return super().__new__(
            cls,
            job_origin=job_origin,
            op_selection=op_selection,
            asset_selection=asset_selection,
            asset_check_selection=asset_check_selection,
            include_parent_snapshot=(
                include_parent_snapshot if include_parent_snapshot is not None else True
            ),
        )


# Different storage field name for backcompat
@whitelist_for_serdes(storage_field_names={"code_location_origin": "repository_location_origin"})
@record
class NotebookPathArgs:
    code_location_origin: CodeLocationOrigin
    notebook_path: str


@whitelist_for_serdes
@record_custom
class ExternalScheduleExecutionArgs(IHaveNew):
    repository_origin: RemoteRepositoryOrigin
    instance_ref: InstanceRef | None
    schedule_name: str
    scheduled_execution_timestamp: float | None
    scheduled_execution_timezone: str | None
    log_key: Sequence[str]
    timeout: int | None

    def __new__(
        cls,
        repository_origin: RemoteRepositoryOrigin,
        instance_ref: InstanceRef | None,
        schedule_name: str,
        scheduled_execution_timestamp: float | None = None,
        scheduled_execution_timezone: str | None = None,
        log_key: Sequence[str] | None = None,
        timeout: int | None = None,
    ):
        return super().__new__(
            cls,
            repository_origin=repository_origin,
            instance_ref=instance_ref,
            schedule_name=schedule_name,
            scheduled_execution_timestamp=scheduled_execution_timestamp,
            scheduled_execution_timezone=scheduled_execution_timezone,
            log_key=log_key if log_key is not None else [],
            timeout=timeout,
        )


@whitelist_for_serdes
@record_custom
class SensorExecutionArgs(IHaveNew):
    repository_origin: RemoteRepositoryOrigin
    instance_ref: InstanceRef | None
    sensor_name: str
    last_tick_completion_time: float | None
    last_run_key: str | None
    cursor: str | None
    log_key: Sequence[str]
    timeout: int | None
    last_sensor_start_time: float | None
    # deprecated
    last_completion_time: float | None

    def __new__(
        cls,
        repository_origin: RemoteRepositoryOrigin,
        instance_ref: InstanceRef | None,
        sensor_name: str,
        last_tick_completion_time: float | None = None,
        last_run_key: str | None = None,
        cursor: str | None = None,
        log_key: Sequence[str] | None = None,
        timeout: int | None = None,
        last_sensor_start_time: float | None = None,
        # deprecated param
        last_completion_time: float | None = None,
    ):
        # populate both last_tick_completion_time and last_completion_time for backcompat, so that
        # older versions can still construct the correct context object.  We manually create the
        # normalized value here instead of using normalize_renamed_param so that we can avoid the
        # check.invariant that would be triggered by setting both values.
        normalized_last_tick_completion_time = (
            last_tick_completion_time if last_tick_completion_time else last_completion_time
        )
        return super().__new__(
            cls,
            repository_origin=repository_origin,
            instance_ref=instance_ref,
            sensor_name=sensor_name,
            last_tick_completion_time=normalized_last_tick_completion_time,
            last_run_key=last_run_key,
            cursor=cursor,
            log_key=log_key if log_key is not None else [],
            timeout=timeout,
            last_sensor_start_time=last_sensor_start_time,
            last_completion_time=normalized_last_tick_completion_time,
        )

    def with_default_timeout(self, timeout: int) -> "SensorExecutionArgs":
        """If the timeout is not explicitly set, provides a default timeout which is used for the sensor execution."""
        if self.timeout is None:
            return copy(self, timeout=timeout)
        return self


@whitelist_for_serdes
@record
class ExternalJobArgs:
    repository_origin: RemoteRepositoryOrigin
    instance_ref: InstanceRef
    name: str


@whitelist_for_serdes
@record
class ShutdownServerResult:
    success: bool
    serializable_error_info: SerializableErrorInfo | None


@whitelist_for_serdes
@record
class CancelExecutionRequest:
    run_id: str


@whitelist_for_serdes
@record
class CancelExecutionResult:
    success: bool
    message: str | None
    serializable_error_info: SerializableErrorInfo | None


@whitelist_for_serdes
@record
class CanCancelExecutionRequest:
    run_id: str


@whitelist_for_serdes
@record
class CanCancelExecutionResult:
    can_cancel: bool


@whitelist_for_serdes
@record
class StartRunResult:
    success: bool
    message: str | None
    serializable_error_info: SerializableErrorInfo | None


@whitelist_for_serdes
@record
class GetCurrentImageResult:
    current_image: str | None
    serializable_error_info: SerializableErrorInfo | None


@whitelist_for_serdes
@record
class GetCurrentRunsResult:
    current_runs: Sequence[str]
    serializable_error_info: SerializableErrorInfo | None


# Polls are network calls; a few at a time is plenty for one tick against one code location.
MAX_CONCURRENT_POLLS = 8
# Cancels run on threads of their own, so one isn't dropped behind slow polls.
MAX_CONCURRENT_CANCELS = 4
# A cancel still waiting for a thread when its request's time limit passes gets this much longer to
# start, then its full time limit, since the host sends each cancel once.
CANCEL_START_WAIT_SECONDS = 20
# Items per request, bounding how many polls one request queues on the pool; callers split larger
# batches.
MAX_POLL_ITEMS = 64


@whitelist_for_serdes
@record
class ExternalRunToPoll:
    """One launched external run to poll, through the resource at ``resource_key`` among the
    resources of ``job_name``, the job of the run that launched it.
    """

    handle: ExternalRunLaunchHandle
    job_name: str
    resource_key: str
    # the "resources" section of that run's config, so a resource configured at launch is built
    # with the config the run used
    resources_config: Mapping[str, Any] = {}


@whitelist_for_serdes
@record
class PollExternalRunsArgs:
    """Ask a code server to poll the connections behind a batch of external runs, or with
    ``cancel``, to cancel the external runs.
    """

    repository_origin: RemoteRepositoryOrigin
    # The connections' resources are built against this instance. None only on the way from the host
    # to the agent, which fills in the user-code instance before the code server sees the request;
    # the code server rejects a request without one.
    instance_ref: InstanceRef | None
    items: Sequence[ExternalRunToPoll]
    # seconds allowed for the whole batch of poll calls; a poll still outstanding when it
    # passes is reported as timed out
    timeout: int = 30
    # Call each connection's cancel instead of its poll. A code server that predates this field
    # drops it and polls, and its result does not set ``cancelled``.
    cancel: bool = False
    # With ``cancel``, the run the external runs belong to. The host does not wait for the answer,
    # so the agent writes the outcome to this run's log.
    run_id: str | None = None

    @property
    def grpc_timeout(self) -> int:
        # the batch deadline plus a margin for loading definitions. A cancel also waits up to
        # its time limit for a setup slot, and one that starts at the last moment still gets its
        # full time limit.
        waits = self.timeout + (2 * self.timeout + CANCEL_START_WAIT_SECONDS if self.cancel else 0)
        return waits + 30


@whitelist_for_serdes
class PollErrorKind(Enum):
    """Why an external run's state could not be read."""

    # the resource behind the run, or its connection, could not be built
    RESOURCE_UNAVAILABLE = "RESOURCE_UNAVAILABLE"
    # the connection's poll raised
    POLL_FAILED = "POLL_FAILED"
    # the poll did not return before the batch deadline
    TIMED_OUT = "TIMED_OUT"
    # an earlier poll or resource setup has not returned, or no poll thread was free
    POLLER_BUSY = "POLLER_BUSY"


@whitelist_for_serdes
@record
class PollError:
    kind: PollErrorKind
    message: str


@whitelist_for_serdes
@record
class ExternalRunPollResult:
    """One external run's state, or, with ``status`` None, why it could not be read. For a cancel,
    ``status`` is None, and ``error`` is set only if the cancel failed.
    """

    status: ExternalRunStatus | None
    error: PollError | None = None


@whitelist_for_serdes
@record
class PollExternalRunsResult:
    # one per requested item, in order; empty when error is set
    results: Sequence[ExternalRunPollResult]
    error: SerializableErrorInfo | None = None
    # whether the code server called cancel, as ``PollExternalRunsArgs.cancel`` asked
    cancelled: bool = False
