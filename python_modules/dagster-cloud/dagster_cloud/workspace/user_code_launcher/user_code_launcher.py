# The following allows logging calls with extra arguments
# ruff: noqa: PLE1205
import asyncio
import functools
import hashlib
import json
import logging
import os
import sys
import tempfile
import threading
import time
import zlib
from abc import abstractmethod, abstractproperty
from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from contextlib import AbstractContextManager
from io import BytesIO
from pathlib import Path
from typing import Any, Generic, NamedTuple, TypeAlias, TypeVar, cast

import dagster._check as check
import grpc
from dagster import BoolSource, Field, IntSource
from dagster._api.list_repositories import gen_list_repositories_grpc
from dagster._core.definitions.selector import JobSelector
from dagster._core.errors import DagsterUserCodeUnreachableError
from dagster._core.instance import MayHaveInstanceWeakref
from dagster._core.launcher import RunLauncher
from dagster._core.remote_origin import (
    CodeLocationOrigin,
    RegisteredCodeLocationOrigin,
    RemoteRepositoryOrigin,
)
from dagster._core.remote_representation.external_data import (
    extract_serialized_job_snap_from_serialized_job_data_snap,
)
from dagster._grpc.client import DagsterGrpcClient
from dagster._grpc.types import GetCurrentImageResult, ListRepositoriesResponse
from dagster._serdes import (
    deserialize_value,
    pack_value,
    serialize_value,
    unpack_value,
    whitelist_for_serdes,
)
from dagster._time import get_current_timestamp
from dagster._utils.error import (
    SerializableErrorInfo,
    serializable_error_info_from_exc_info,
    truncate_serialized_error,
)
from dagster._utils.merger import merge_dicts
from dagster._utils.typed_dict import init_optional_typeddict
from dagster_cloud_cli.core.errors import raise_http_error
from dagster_cloud_cli.core.presigned_url import PresignedUrl
from dagster_cloud_cli.core.workspace import CodeLocationDeployData
from dagster_shared.record import copy, record
from typing_extensions import Self

from dagster_cloud.agent.queries import GET_AGENTS_QUERY
from dagster_cloud.api.dagster_cloud_api import (
    CheckSnapshotResult,
    ConfirmUploadResult,
    DagsterCloudCodeLocationManifest,
    DagsterCloudCodeLocationUpdateResponse,
    DagsterCloudCodeLocationUpdateResult,
    DagsterCloudRepositoryManifest,
    DagsterCloudUploadLocationData,
    DagsterCloudUploadRepositoryData,
    DagsterCloudUploadWorkspaceEntry,
    DagsterCloudUploadWorkspaceResponse,
    FileFormat,
    SnapshotType,
    StoredSnapshot,
    UserCodeDeploymentType,
)
from dagster_cloud.execution.monitoring import (
    CloudCodeServerHeartbeat,
    CloudCodeServerHeartbeatMetadata,
    CloudCodeServerStatus,
    CloudCodeServerUtilizationMetrics,
    CloudContainerResourceLimits,
    CloudRunWorkerStatus,
    CloudRunWorkerStatuses,
    start_run_worker_monitoring_thread,
)
from dagster_cloud.instance import DagsterCloudAgentInstance
from dagster_cloud.pex.grpc.client import MultiPexGrpcClient
from dagster_cloud.pex.grpc.types import (
    CreatePexServerArgs,
    GetPexServersArgs,
    PexServerHandle,
    ShutdownPexServerArgs,
)
from dagster_cloud.util import diff_serializable_namedtuple_map
from dagster_cloud.workspace.user_code_launcher.utils import get_instance_ref_for_user_code

DEFAULT_SERVER_PROCESS_STARTUP_TIMEOUT = 180
DEFAULT_MAX_TTL_SERVERS = 25
ACTIVE_AGENT_HEARTBEAT_INTERVAL = int(
    os.getenv("DAGSTER_CLOUD_ACTIVE_AGENT_HEARTBEAT_INTERVAL", "600")
)


USER_CODE_LAUNCHER_RECONCILE_SLEEP_SECONDS = 1
USER_CODE_LAUNCHER_RECONCILE_METRICS_SLEEP_SECONDS = 60

# Check on pending delete servers every 30th reconcile
PENDING_DELETE_SERVER_CHECK_INTERVAL = 30

# How often to sync actual_entries with server liveness
ACTUAL_ENTRIES_REFRESH_INTERVAL = 30

DEFAULT_START_RETRY_BACKOFF_SECONDS = 300

# Upper bound on code servers created at once by launchers that allow concurrent spinup.
DEFAULT_SERVER_SPINUP_MAX_WORKERS = 8
SERVER_SPINUP_MAX_WORKERS_ENV_VAR = "DAGSTER_CLOUD_CODE_SERVER_SPINUP_MAX_WORKERS"
SERVER_WAIT_MAX_WORKERS = 32

# Image errors that a retry cannot fix (missing tag, bad name, wrong architecture, bad config).
# Matched case-insensitively; the ones that need a pull context are ambiguous on their own.
_PERMANENT_IMAGE_ERROR_MARKERS = (
    "errimageneverpull",
    "invalidimagename",
    "createcontainerconfigerror",
    "invalid reference format",
)
# Wording that places an error in an image pull (the Docker SDK never says "pull" for a missing tag)
_IMAGE_PULL_CONTEXT_MARKERS = ("pull", "images/create", "failed to resolve reference", "manifest")
_PERMANENT_IMAGE_PULL_ERROR_MARKERS = (
    "manifest unknown",
    "not found",
    "notfound",
    "no matching manifest",
)
# An expired pull token looks the same as bad credentials, and a retry fixes the former, so a
# line that mentions auth is never permanent even when the registry also answered 404 / not found.
_AUTH_ERROR_MARKERS = (
    "pull access denied",
    "unauthorized",
    "authentication required",
    "requested access to the resource is denied",
)


class InvalidCodeLocationImageError(Exception):
    """The location's image setting can never work with this launcher; only a redeploy fixes it."""


def is_permanent_image_error(error: SerializableErrorInfo) -> bool:
    """Whether a start failure is an image problem that retrying will not fix.

    Everything else (registry timeouts, rate limits, 5xx, startup timeouts, auth failures)
    counts as retryable. Lines are classified independently: a Kubernetes start error carries
    the pod's log tail and warning events, so an unrelated "not found" in user logs must not
    combine with a "Back-off pulling image" event into a permanent verdict.
    """
    if error.cls_name == InvalidCodeLocationImageError.__name__:
        return True
    for line in error.message.lower().splitlines():
        if any(marker in line for marker in _AUTH_ERROR_MARKERS):
            continue
        if any(marker in line for marker in _PERMANENT_IMAGE_ERROR_MARKERS):
            return True
        if any(marker in line for marker in _IMAGE_PULL_CONTEXT_MARKERS) and any(
            marker in line for marker in _PERMANENT_IMAGE_PULL_ERROR_MARKERS
        ):
            return True
    return False


@record
class _StartRetryState:
    """Retry budget for one location, scoped to the version that failed."""

    update_timestamp: float
    attempts: int
    last_attempt_at: float


CLEANUP_SERVER_GRACE_PERIOD_SECONDS = int(
    os.getenv("DAGSTER_CLOUD_CLEANUP_SERVER_GRACE_PERIOD_SECONDS", "3600")
)

ServerHandle = TypeVar("ServerHandle")
T = TypeVar("T")

DEPLOYMENT_INFO_QUERY = """
    query DeploymentInfo {
         deploymentInfo {
             deploymentType
         }
     }
"""

INIT_UPLOAD_LOCATIONS_QUERY = """
    query WorkspaceEntries {
        workspace {
            workspaceEntries {
                locationName
            }
        }
    }
"""

DEFAULT_SERVER_TTL_SECONDS = 60 * 60 * 24


def async_serialize_exceptions(func):
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except Exception:
            # Capture and return exception details and stack trace
            return serializable_error_info_from_exc_info(sys.exc_info())

    return wrapper


@whitelist_for_serdes(storage_field_names={"code_location_deploy_data": "code_deployment_metadata"})
class UserCodeLauncherEntry(
    NamedTuple(
        "_UserCodeLauncherEntry",
        [
            ("code_location_deploy_data", CodeLocationDeployData),
            ("update_timestamp", float),
        ],
    )
):
    def __new__(
        cls,
        code_location_deploy_data,
        update_timestamp,
    ):
        return super().__new__(
            cls,
            check.inst_param(
                code_location_deploy_data, "code_location_deploy_data", CodeLocationDeployData
            ),
            check.float_param(update_timestamp, "update_timestamp"),
        )


SHARED_USER_CODE_LAUNCHER_CONFIG = {
    "server_ttl": Field(
        {
            "full_deployments": Field(
                {
                    "enabled": Field(
                        BoolSource,
                        is_required=True,
                        description=(
                            "Whether to shut down servers created by the agent for full deployments"
                            " when they are not serving requests"
                        ),
                    ),
                    "ttl_seconds": Field(
                        IntSource,
                        is_required=False,
                        default_value=DEFAULT_SERVER_TTL_SECONDS,
                        description=(
                            "If the `enabled` flag is set , how long to leave a server running for"
                            " a once it has been launched. Decreasing this value will cause fewer"
                            " servers to be running at once, but request latency may increase if"
                            " more requests need to wait for a server to launch"
                        ),
                    ),
                },
                is_required=False,
            ),
            "branch_deployments": Field(
                {
                    # No enabled flag, because branch deployments always have a TTL
                    "ttl_seconds": Field(
                        IntSource,
                        is_required=False,
                        default_value=DEFAULT_SERVER_TTL_SECONDS,
                        description=(
                            "How long to leave a server for a branch deployment running once it has"
                            " been launched. Decreasing this value will cause fewer servers to be"
                            " running at once, but request latency may increase if more requests"
                            " need to wait for a server to launch"
                        ),
                    ),
                },
                is_required=False,
            ),
            "max_servers": Field(
                IntSource,
                is_required=False,
                default_value=DEFAULT_MAX_TTL_SERVERS,
                description=(
                    "In addition to the TTL, ensure that the maximum number of servers that are up"
                    " at any given time and not currently serving requests stays below this number."
                ),
            ),
            "enabled": Field(
                BoolSource,
                is_required=False,
                description="Deprecated - use `full_deployments.enabled` instead",
            ),
            "ttl_seconds": Field(
                IntSource,
                is_required=False,
                description="Deprecated - use `full_deployments.ttl_seconds` instead",
            ),
        },
        is_required=False,
    ),
    "defer_job_snapshots": Field(
        BoolSource,
        is_required=False,
        default_value=True,
        description=("Deprecated - no longer used"),
    ),
    "direct_snapshot_uploads": Field(
        BoolSource,
        is_required=False,
        default_value=True,
        description=("Opt-out for uploading definition snapshots directly to blob storage."),
    ),
    "upload_snapshots_on_startup": Field(
        BoolSource,
        is_required=False,
        default_value=True,
        description=(
            "Upload information about outdated code locations to Dagster Cloud whenever the "
            "agent starts up. Only locations where the control plane indicates data is outdated "
            "will be uploaded."
        ),
    ),
    "code_location_start_retry": Field(
        {
            "max_attempts": Field(
                IntSource,
                is_required=False,
                default_value=0,
                description=(
                    "How many times to retry a code location whose code server failed to start"
                    " (for example an image pull failure or startup timeout) after Dagster Cloud"
                    " has been told about the failure. The count resets when a new version of the"
                    " location is deployed. Code errors such as import errors are never retried."
                    " 0 disables retries."
                ),
            ),
            "backoff_seconds": Field(
                IntSource,
                is_required=False,
                default_value=DEFAULT_START_RETRY_BACKOFF_SECONDS,
                description=("Delay before the first retry. The delay doubles after each attempt."),
            ),
        },
        is_required=False,
    ),
    "requires_healthcheck": Field(
        BoolSource,
        is_required=False,
        default_value=False,
        description=(
            "Whether the agent update process expects a readiness sentinel to be written before an"
            " agent is considered healthy. If using zero-downtime agent updates, this should be set"
            " to True."
        ),
    ),
}

DeploymentAndLocation: TypeAlias = tuple[str, str]
UserCodeLauncherEntryMap: TypeAlias = dict[DeploymentAndLocation, UserCodeLauncherEntry]


class ServerEndpoint(
    NamedTuple(
        "_ServerEndpoint",
        [
            ("host", str),
            ("port", int | None),
            ("socket", str | None),
            ("metadata", list[tuple[str, str]] | None),
        ],
    )
):
    def __new__(cls, host, port, socket, metadata=None):
        return super().__new__(
            cls,
            check.str_param(host, "host"),
            check.opt_int_param(port, "port"),
            check.opt_str_param(socket, "socket"),
            check.opt_list_param(metadata, "metadata"),
        )

    def create_client(self) -> DagsterGrpcClient:
        return DagsterGrpcClient(
            port=self.port, socket=self.socket, host=self.host, metadata=self.metadata
        )

    def create_multipex_client(self) -> MultiPexGrpcClient:
        return MultiPexGrpcClient(port=self.port, socket=self.socket, host=self.host)

    def with_metadata(self, metadata: list[tuple[str, str]] | None):
        return self._replace(metadata=metadata)


class DagsterCloudGrpcServer(
    NamedTuple(
        "_DagsterCloudGrpcServer",
        [
            ("server_handle", Any),  # No Generic NamedTuples yet sadly
            ("server_endpoint", ServerEndpoint),
            ("code_location_deploy_data", CodeLocationDeployData),
        ],
    ),
):
    def __new__(
        cls,
        server_handle: Any,
        server_endpoint: ServerEndpoint,
        code_location_deploy_data: CodeLocationDeployData,
    ):
        return super().__new__(
            cls,
            server_handle,
            check.inst_param(server_endpoint, "server_endpoint", ServerEndpoint),
            check.inst_param(
                code_location_deploy_data, "code_location_deploy_data", CodeLocationDeployData
            ),
        )


_SUPPORTED_FILE_FORMATS = [FileFormat.GZIPPED_JSON, FileFormat.JSON]


def _file_for_format(obj_bytes: bytes, fmt: str):
    if fmt == FileFormat.JSON:
        return BytesIO(obj_bytes)
    elif fmt == FileFormat.GZIPPED_JSON:
        return BytesIO(zlib.compress(obj_bytes))
    else:
        check.failed(f"Unexpected file format {fmt}")


def _only_defs_state_info_changed(
    desired: CodeLocationDeployData,
    actual: CodeLocationDeployData,
) -> bool:
    """Return True when the only field differing between desired and actual is
    ``defs_state_info``. Lets the reconciler take the in-place ReloadCodeWithState
    fast path instead of a full destroy-and-recreate.
    """
    if desired == actual:
        return False
    if desired.defs_state_info == actual.defs_state_info:
        return False
    return copy(desired, defs_state_info=actual.defs_state_info) == actual


class DagsterCloudUserCodeLauncher(
    AbstractContextManager, MayHaveInstanceWeakref[DagsterCloudAgentInstance], Generic[ServerHandle]
):
    def __init__(
        self,
        server_ttl: dict | None = None,
        server_process_startup_timeout=None,
        upload_snapshots_on_startup: bool = True,
        requires_healthcheck: bool = False,
        code_server_metrics: Mapping[str, Any] | None = None,
        agent_metrics: Mapping[str, Any] | None = None,
        direct_snapshot_uploads: bool = False,
        code_location_start_retry: Mapping[str, Any] | None = None,
        # ignored old setting, allowed to flow through to avoid breakage
        defer_job_snapshots: bool = True,
    ):
        self._grpc_servers: dict[
            DeploymentAndLocation, DagsterCloudGrpcServer | SerializableErrorInfo
        ] = {}
        self._first_unavailable_times: dict[DeploymentAndLocation, float] = {}

        self._pending_delete_grpc_server_handles: set[ServerHandle] = set()
        self._grpc_servers_lock = threading.Lock()
        self._per_location_metrics: dict[
            DeploymentAndLocation, CloudCodeServerUtilizationMetrics
        ] = defaultdict(lambda: init_optional_typeddict(CloudCodeServerUtilizationMetrics))

        self._multipex_servers: dict[DeploymentAndLocation, DagsterCloudGrpcServer] = {}

        self._server_ttl_config = check.opt_dict_param(server_ttl, "server_ttl")
        self._direct_snapshot_uploads = direct_snapshot_uploads
        self.upload_outdated_snapshots_on_startup = check.bool_param(
            upload_snapshots_on_startup, "upload_snapshots_on_startup"
        )
        self._requires_healthcheck = check.bool_param(requires_healthcheck, "requires_healthcheck")

        # periodically reconciles to make desired = actual
        self._desired_entries: dict[DeploymentAndLocation, UserCodeLauncherEntry] = {}
        # set once the agent has fetched the workspace, so readiness isn't signaled on an empty pass
        self._has_desired_entries = False
        self._actual_entries: dict[DeploymentAndLocation, UserCodeLauncherEntry] = {}
        self._last_refreshed_actual_entries = 0
        self._last_cleaned_up_dangling_code_servers = 0
        self._metadata_lock = threading.Lock()

        self._upload_locations: set[DeploymentAndLocation] = set()
        self._control_plane_error_locations: set[DeploymentAndLocation] = set()
        self._control_plane_outdated_locations: set[DeploymentAndLocation] = set()

        self._start_retry_state: dict[DeploymentAndLocation, _StartRetryState] = {}

        self._logger = logging.getLogger("dagster_cloud.user_code_launcher")
        self._event_logger = logging.getLogger("cloud-events")
        self._started: bool = False
        self._run_worker_monitoring_thread = None
        self._run_worker_monitoring_thread_shutdown_event = None
        self._run_worker_deployments_to_check: set[str] = set()
        self._run_worker_statuses_dict: dict[str, list[CloudRunWorkerStatus]] = {}
        self._run_worker_monitoring_lock = threading.Lock()

        self._in_progress_reconcile_start_time = time.time()
        self._reconcile_count = 0
        self._ready_to_serve_requests = False
        self._reconcile_grpc_metadata_shutdown_event = threading.Event()
        self._reconcile_grpc_metadata_thread = None

        self._reconcile_location_utilization_metrics_shutdown_event = threading.Event()
        self._reconcile_location_utilization_metrics_thread = None

        self._server_process_startup_timeout = check.opt_int_param(
            server_process_startup_timeout,
            "server_process_startup_timeout",
            DEFAULT_SERVER_PROCESS_STARTUP_TIMEOUT,
        )

        start_retry = check.opt_mapping_param(
            code_location_start_retry, "code_location_start_retry", key_type=str
        )
        self._start_retry_max_attempts: int = start_retry.get("max_attempts", 0)
        self._start_retry_backoff_seconds: int = start_retry.get(
            "backoff_seconds", DEFAULT_START_RETRY_BACKOFF_SECONDS
        )

        self._code_server_metrics_config = code_server_metrics
        self._agent_metrics_config = agent_metrics
        super().__init__()

    def get_active_grpc_server_handles(self) -> list[ServerHandle]:
        with self._grpc_servers_lock:
            return [
                s.server_handle
                for s in self._grpc_servers.values()
                if not isinstance(s, SerializableErrorInfo)
            ] + list(self._pending_delete_grpc_server_handles)

    def get_active_agent_ids(self) -> set[str] | None:
        try:
            result = self._instance.organization_scoped_graphql_client().execute(
                GET_AGENTS_QUERY,
                {"heartbeatedSince": time.time() - ACTIVE_AGENT_HEARTBEAT_INTERVAL},
            )
        except:
            self._logger.exception(
                "Could not connect to graphql server to "
                "retrieve active agent_ids. Dangling code servers from other agents will not be removed."
            )
            return None
        self._logger.info(f"Active agent ids response: {result}")
        return set(agent_data["id"] for agent_data in result["data"]["agents"])

    @property
    def code_server_metrics_enabled(self) -> bool:
        return (
            self._code_server_metrics_config["enabled"]
            if self._code_server_metrics_config
            else False
        )

    @property
    def agent_metrics_enabled(self) -> bool:
        return self._agent_metrics_config["enabled"] if self._agent_metrics_config else False

    @property
    def server_ttl_enabled_for_full_deployments(self) -> bool:
        if "enabled" in self._server_ttl_config:
            return self._server_ttl_config["enabled"]

        if "full_deployments" not in self._server_ttl_config:
            return False

        return self._server_ttl_config["full_deployments"].get("enabled", True)

    @property
    def full_deployment_ttl_seconds(self) -> int:
        if "ttl_seconds" in self._server_ttl_config:
            return self._server_ttl_config["ttl_seconds"]

        return self._server_ttl_config.get("full_deployments", {}).get(
            "ttl_seconds", DEFAULT_SERVER_TTL_SECONDS
        )

    @property
    def branch_deployment_ttl_seconds(self) -> int:
        return self._server_ttl_config.get("branch_deployments", {}).get(
            "ttl_seconds", DEFAULT_SERVER_TTL_SECONDS
        )

    @abstractproperty
    def user_code_deployment_type(self) -> UserCodeDeploymentType:
        raise NotImplementedError()

    @property
    def server_ttl_max_servers(self) -> int:
        return self._server_ttl_config.get("max_servers", DEFAULT_MAX_TTL_SERVERS)

    def start(self, run_reconcile_thread=True, run_metrics_thread=True):
        # Initialize
        check.invariant(
            not self._started,
            "Called start() on a DagsterCloudUserCodeLauncher that was already started",
        )
        # Begin spinning user code up and down
        self._started = True

        if self._instance.user_code_launcher.run_launcher().supports_check_run_worker_health and (
            self._instance.deployment_names or self._instance.include_all_serverless_deployments
        ):
            self._logger.debug("Starting run worker monitoring.")
            self._start_run_worker_monitoring()
        else:
            self._logger.debug(
                "Not starting run worker monitoring, because it's not supported on this agent."
            )

        self._graceful_cleanup_servers(
            include_own_servers=True  # shouldn't be any of our own servers at this part, but won't hurt either
        )

        if run_reconcile_thread:
            self._reconcile_grpc_metadata_thread = threading.Thread(
                target=self._reconcile_thread,
                args=(self._reconcile_grpc_metadata_shutdown_event,),
                name="grpc-reconcile-watch",
                daemon=True,
            )
            self._reconcile_grpc_metadata_thread.start()

        if run_metrics_thread and self.code_server_metrics_enabled:
            self._logger.info("Starting metrics reconciliation thread")
            self._reconcile_location_utilization_metrics_thread = threading.Thread(
                target=self._update_metrics_thread,
                args=(self._reconcile_location_utilization_metrics_shutdown_event,),
                name="location-utilization-metrics",
                daemon=True,
            )
            self._reconcile_location_utilization_metrics_thread.start()
        else:
            self._logger.info("Metrics not enabled: not starting metrics reconciliation thread.")

    def _start_run_worker_monitoring(self):
        # Utility method to be overridden by serverless subclass to change the monitoring interval
        (
            self._run_worker_monitoring_thread,
            self._run_worker_monitoring_thread_shutdown_event,
        ) = start_run_worker_monitoring_thread(
            self._instance,
            self._run_worker_deployments_to_check,
            self._run_worker_statuses_dict,
            self._run_worker_monitoring_lock,
        )

    def is_run_worker_monitoring_thread_alive(self):
        return (
            self._run_worker_monitoring_thread is not None
            and self._run_worker_monitoring_thread.is_alive()
        )

    def update_run_worker_monitoring_deployments(self, deployment_names):
        with self._run_worker_monitoring_lock:
            self._run_worker_deployments_to_check.clear()
            self._run_worker_deployments_to_check.update(deployment_names)

    def get_cloud_run_worker_statuses(self, deployment_names):
        supports_check = self._instance.run_launcher.supports_check_run_worker_health

        if not supports_check:
            return {
                deployment_name: CloudRunWorkerStatuses(
                    [],
                    run_worker_monitoring_supported=False,
                    run_worker_monitoring_thread_alive=None,
                )
                for deployment_name in deployment_names
            }

        self._logger.debug("Getting cloud run worker statuses for a heartbeat")

        with self._run_worker_monitoring_lock:
            # values are immutable, don't need deepcopy
            statuses_dict = self._run_worker_statuses_dict.copy()
        self._logger.debug(f"Returning statuses_dict: {statuses_dict}")

        is_alive = self.is_run_worker_monitoring_thread_alive()

        return {
            deployment_name: CloudRunWorkerStatuses(
                statuses=statuses_dict.get(deployment_name, []),
                run_worker_monitoring_supported=True,
                run_worker_monitoring_thread_alive=is_alive,
            )
            for deployment_name in deployment_names
        }

    def supports_origin(self, code_location_origin: CodeLocationOrigin) -> bool:
        return isinstance(code_location_origin, RegisteredCodeLocationOrigin)

    @property
    def supports_reload(self) -> bool:
        return False

    def _update_workspace_entry(
        self,
        deployment_name: str,
        workspace_entry: DagsterCloudUploadWorkspaceEntry,
        server_or_error: DagsterCloudGrpcServer | SerializableErrorInfo,
    ) -> None:
        if self._direct_snapshot_uploads:
            self._update_workspace_entry_direct_upload(
                deployment_name,
                workspace_entry,
                server_or_error,
            )
        else:
            self._update_workspace_entry_server_upload(
                deployment_name,
                workspace_entry,
                server_or_error,
            )

    def _ensure_snapshot_uploaded(
        self,
        deployment_name: str,
        snapshot_type: str,
        serialized_object: str,
    ) -> StoredSnapshot:
        object_bytes = serialized_object.encode("utf-8")
        sha1 = hashlib.sha1(object_bytes).hexdigest()
        byte_count = len(object_bytes)
        response = self._instance.requests_managed_retries_session.get(
            self._instance.dagster_cloud_check_snapshot_url,
            headers=self._instance.headers_for_deployment(deployment_name),
            params={
                "type": snapshot_type,
                "sha1": sha1,
                "size": byte_count,
                "formats": _SUPPORTED_FILE_FORMATS,
            },
            timeout=self._instance.dagster_cloud_api_timeout,
            proxies=self._instance.dagster_cloud_api_proxies,
        )
        raise_http_error(response)

        result = unpack_value(response.json(), CheckSnapshotResult)

        if not result.stored_snapshot:
            upload_data = check.not_none(
                result.upload_data,
                "upload_data expected when stored_snapshot is None",
            )
            file = _file_for_format(object_bytes, upload_data.format)
            response = PresignedUrl(upload_data.presigned_put_url).request(
                "PUT",
                session=self._instance.requests_managed_retries_session_for_presigned_url_puts,
                data=file,
                timeout=self._instance.dagster_cloud_api_timeout,
            )
            raise_http_error(response)

            response = self._instance.requests_managed_retries_session.put(
                self._instance.dagster_cloud_confirm_upload_url,
                headers=self._instance.headers_for_deployment(deployment_name),
                json=pack_value(upload_data),
                timeout=self._instance.dagster_cloud_api_timeout,
                proxies=self._instance.dagster_cloud_api_proxies,
            )
            raise_http_error(response)
            result = unpack_value(response.json(), ConfirmUploadResult)
            return result.stored_snapshot

        return result.stored_snapshot

    def _update_workspace_entry_direct_upload(
        self,
        deployment_name: str,
        workspace_entry: DagsterCloudUploadWorkspaceEntry,
        server_or_error: DagsterCloudGrpcServer | SerializableErrorInfo,
    ) -> None:
        # updated scheme, uploading definitions to blob storage via signed urls
        error_snap = None
        manifest = None
        if workspace_entry.serialized_error_info:
            error_snap = self._ensure_snapshot_uploaded(
                deployment_name,
                SnapshotType.ERROR,
                serialize_value(workspace_entry.serialized_error_info),
            )
        elif isinstance(server_or_error, SerializableErrorInfo):
            error_snap = self._ensure_snapshot_uploaded(
                deployment_name,
                SnapshotType.ERROR,
                serialize_value(server_or_error),
            )
        elif workspace_entry.upload_location_data:
            repos = []
            for repo_data in workspace_entry.upload_location_data.upload_repository_datas:
                stored_snapshot = self._ensure_snapshot_uploaded(
                    deployment_name,
                    SnapshotType.REPOSITORY,
                    repo_data.serialized_repository_data,
                )
                repos.append(
                    DagsterCloudRepositoryManifest(
                        name=repo_data.repository_name,
                        code_pointer=repo_data.code_pointer,
                        stored_snapshot=stored_snapshot,
                    )
                )

            manifest = DagsterCloudCodeLocationManifest(
                repositories=repos,
                executable_path=workspace_entry.upload_location_data.executable_path,
                container_image=workspace_entry.upload_location_data.container_image,
                dagster_library_versions=workspace_entry.upload_location_data.dagster_library_versions,
                code_location_deploy_data=workspace_entry.code_location_deploy_data,
            )
        else:
            check.failed(
                "Expected DagsterCloudUploadWorkspaceEntry to have either location data or error, had neither."
            )

        result = DagsterCloudCodeLocationUpdateResult(
            location_name=workspace_entry.location_name,
            error_snapshot=error_snap,
            manifest=manifest,
        )

        res = self._instance.requests_managed_retries_session.put(
            self._instance.dagster_cloud_code_location_update_result_url,
            headers=self._instance.headers_for_deployment(deployment_name),
            json=pack_value(result),
            timeout=self._instance.dagster_cloud_api_timeout,
            proxies=self._instance.dagster_cloud_api_proxies,
        )
        raise_http_error(res)
        first_response = unpack_value(res.json(), DagsterCloudCodeLocationUpdateResponse)
        if first_response.updated:
            self._logger.info(
                "Code location update result for"
                f" {deployment_name}:{workspace_entry.location_name} - {first_response.message}"
            )
            return

        missing = check.not_none(
            first_response.missing_job_snapshots,
            "Expected missing_job_snapshots when updated is false.",
        )
        server = check.inst(
            server_or_error,
            DagsterCloudGrpcServer,
            "Server should not be in error state if there are missing snapshots.",
        )
        self._logger.info(f"Uploading {len(missing)} job snapshots.")
        with ThreadPoolExecutor() as executor:
            _ = list(
                executor.map(
                    lambda job_selector: self.upload_job_snap_direct(
                        deployment_name,
                        job_selector,
                        server,
                    ),
                    missing,
                )
            )
        res = self._instance.requests_managed_retries_session.put(
            self._instance.dagster_cloud_code_location_update_result_url,
            headers=self._instance.headers_for_deployment(deployment_name),
            json=pack_value(result),
            timeout=self._instance.dagster_cloud_api_timeout,
            proxies=self._instance.dagster_cloud_api_proxies,
        )
        raise_http_error(res)
        second_response = unpack_value(res.json(), DagsterCloudCodeLocationUpdateResponse)
        if not second_response.updated:
            if second_response.missing_job_snapshots:
                # this condition is expected to be extremely unlikely
                raise Exception(
                    "Code location update failed, job definitions changed while uploading:"
                    f" {second_response.missing_job_snapshots}"
                )
            else:
                raise Exception(f"Code location update failed: {second_response.message}")

        self._logger.info(
            "Code location update result for"
            f" {deployment_name}:{workspace_entry.location_name} - {second_response.message}"
        )

    def _update_workspace_entry_server_upload(
        self,
        deployment_name: str,
        workspace_entry: DagsterCloudUploadWorkspaceEntry,
        server_or_error: DagsterCloudGrpcServer | SerializableErrorInfo,
    ) -> None:
        # legacy scheme, uploading definitions blobs to web server
        with tempfile.TemporaryDirectory() as temp_dir:
            dst = os.path.join(temp_dir, "workspace_entry.tmp")
            with open(dst, "wb") as f:
                f.write(zlib.compress(serialize_value(workspace_entry).encode("utf-8")))

            with open(dst, "rb") as f:
                self._logger.info(
                    f"Uploading workspace entry for {deployment_name}:{workspace_entry.location_name} ({os.path.getsize(dst)} bytes)"
                )

                resp = self._instance.requests_managed_retries_session.put(
                    self._instance.dagster_cloud_upload_workspace_entry_url,
                    headers=self._instance.headers_for_deployment(deployment_name),
                    data={},
                    files={"workspace_entry.tmp": f},
                    timeout=self._instance.dagster_cloud_api_timeout,
                    proxies=self._instance.dagster_cloud_api_proxies,
                )
                raise_http_error(resp)

            response = deserialize_value(resp.text, DagsterCloudUploadWorkspaceResponse)
            self._logger.info(
                "Workspace entry for"
                f" {deployment_name}:{workspace_entry.location_name} {response.message}"
            )

            # if the update took we are all done
            if response.updated or isinstance(server_or_error, SerializableErrorInfo):
                return

            # if not there must be missing job snapshots, upload them and then try again
            missing = response.missing_job_snapshots
            if missing is None:
                check.failed(
                    "Unexpected state: workspace was not updated but no required job snapshots were"
                    " returned."
                )

            self._logger.info(f"Uploading {len(missing)} job snapshots.")
            with ThreadPoolExecutor() as executor:
                futures = [
                    executor.submit(
                        self.upload_job_snapshot, deployment_name, job_selector, server_or_error
                    )
                    for job_selector in missing
                ]
                wait(futures)
                # trigger any exceptions to throw
                _ = [f.result() for f in futures]

            with open(dst, "rb") as f:
                resp = self._instance.requests_managed_retries_session.put(
                    self._instance.dagster_cloud_upload_workspace_entry_url,
                    headers=self._instance.headers_for_deployment(deployment_name),
                    data={},
                    files={"workspace_entry.tmp": f},
                    timeout=self._instance.dagster_cloud_api_timeout,
                    proxies=self._instance.dagster_cloud_api_proxies,
                )
                raise_http_error(resp)

            response = deserialize_value(resp.text, DagsterCloudUploadWorkspaceResponse)

            if not response.updated:
                if response.missing_job_snapshots:
                    # this condition is expected to be extremely unlikely
                    raise Exception(
                        "Workspace entry upload failed, job definitions changed while uploading:"
                        f" {response.missing_job_snapshots}"
                    )
                else:
                    raise Exception(f"Workspace entry upload failed: {response.message}")

            self._logger.info(
                "Workspace entry for"
                f" {deployment_name}:{workspace_entry.location_name} {response.message}"
            )

    async def gen_list_repositories_response(
        self,
        client: DagsterGrpcClient,
    ) -> "ListRepositoriesResponse":
        return await gen_list_repositories_grpc(
            client,
            timeout=int(os.getenv("DAGSTER_CLOUD_LIST_REPOSITORIES_GRPC_TIMEOUT", "180")),
        )

    async def _get_upload_location_data(
        self,
        deployment_name: str,
        location_name: str,
        server: DagsterCloudGrpcServer,
    ) -> DagsterCloudUploadLocationData:
        location_origin = self._get_code_location_origin(location_name)
        client = server.server_endpoint.create_client()

        list_repositories_response = await self.gen_list_repositories_response(client)

        upload_repo_datas: list[DagsterCloudUploadRepositoryData] = []

        for (
            repository_name,
            code_pointer,
        ) in list_repositories_response.repository_code_pointer_dict.items():
            if os.getenv("DAGSTER_CLOUD_USE_STREAMING_EXTERNAL_REPOSITORY"):
                external_repository_chunks = [
                    chunk
                    async for chunk in client.gen_streaming_external_repository(
                        remote_repository_origin=RemoteRepositoryOrigin(
                            location_origin,
                            repository_name,
                        ),
                        defer_snapshots=True,
                    )
                ]

                serialized_repository_data = "".join(
                    [
                        chunk["serialized_external_repository_chunk"]
                        for chunk in external_repository_chunks
                    ]
                )
            else:
                serialized_repository_data = await client.gen_external_repository(
                    remote_repository_origin=RemoteRepositoryOrigin(
                        location_origin,
                        repository_name,
                    ),
                    defer_snapshots=True,
                )

            # Don't deserialize in case there are breaking changes - let the server do it
            upload_repo_datas.append(
                DagsterCloudUploadRepositoryData(
                    repository_name=repository_name,
                    code_pointer=code_pointer,
                    serialized_repository_data=serialized_repository_data,
                )
            )

        return DagsterCloudUploadLocationData(
            upload_repository_datas=upload_repo_datas,
            container_image=list_repositories_response.container_image
            # fallback to grpc call for versions that do not include it in response
            or deserialize_value(client.get_current_image(), GetCurrentImageResult).current_image,
            executable_path=list_repositories_response.executable_path,
            dagster_library_versions=list_repositories_response.dagster_library_versions,
        )

    def _update_location_error(
        self,
        deployment_name: str,
        location_name: str,
        error_info: SerializableErrorInfo,
        metadata: CodeLocationDeployData,
    ):
        self._logger.error(
            f"Unable to update {deployment_name}:{location_name}. Updating location with error data:"
            f" {error_info!s}."
        )

        error_character_size_limit = int(
            os.getenv("DAGSTER_CLOUD_CODE_LOCATION_UPLOAD_ERROR_SIZE_LIMIT", "500000")
        )

        # Update serialized error
        errored_workspace_entry = DagsterCloudUploadWorkspaceEntry(
            location_name=location_name,
            code_location_deploy_data=metadata,
            upload_location_data=None,
            serialized_error_info=truncate_serialized_error(
                error_info, error_character_size_limit, max_depth=5
            ),
        )

        self._update_workspace_entry(
            deployment_name, errored_workspace_entry, server_or_error=error_info
        )

    async def _try_update_location_data(
        self,
        deployment_name: str,
        location_name: str,
        server_or_error: DagsterCloudGrpcServer | SerializableErrorInfo,
        metadata: CodeLocationDeployData,
    ):
        try:
            await self._update_location_data(
                deployment_name,
                location_name,
                server_or_error,
                metadata,
            )
        except Exception:
            self._logger.error(
                f"Error while writing location data for {deployment_name}:{location_name}:"
                f" {serializable_error_info_from_exc_info(sys.exc_info())}"
            )

    async def _update_location_data(
        self,
        deployment_name: str,
        location_name: str,
        server_or_error: DagsterCloudGrpcServer | SerializableErrorInfo,
        metadata: CodeLocationDeployData,
    ) -> None:
        """Attempt to update Dagster Cloud with snapshots for this code location. If there's a failure
        writing (e.g. a timeout while generating the needed snapshots), will attempt to upload the
        error state to Dagster Cloud instead, then raise an Exception that must be caught and handled
        in the reconciliation loop in the callsite.
        """
        self._logger.info(f"Fetching metadata for {deployment_name}:{location_name}")

        if isinstance(server_or_error, SerializableErrorInfo):
            self._update_location_error(
                deployment_name,
                location_name,
                error_info=server_or_error,
                metadata=metadata,
            )
            return

        try:
            loaded_workspace_entry = DagsterCloudUploadWorkspaceEntry(
                location_name=location_name,
                code_location_deploy_data=metadata,
                upload_location_data=await self._get_upload_location_data(
                    deployment_name,
                    location_name,
                    server_or_error,
                ),
                serialized_error_info=None,
            )

            self._logger.info(
                f"Updating {deployment_name}:{location_name} with repository load data"
            )

            self._update_workspace_entry(deployment_name, loaded_workspace_entry, server_or_error)
        except Exception:
            # Try to write the error to cloud.
            self._update_location_error(
                deployment_name,
                location_name,
                error_info=serializable_error_info_from_exc_info(sys.exc_info()),
                metadata=metadata,
            )
            raise

    @property
    @abstractmethod
    def requires_images(self) -> bool:
        pass

    def _resolve_image(self, metadata: CodeLocationDeployData) -> str | None:
        return metadata.image

    def _get_existing_pex_servers(
        self, deployment_name: str, location_name: str
    ) -> list[PexServerHandle]:
        server = self._multipex_servers.get((deployment_name, location_name))

        if not server:
            return []

        _server_handle, server_endpoint, _code_location_deploy_data = server
        try:
            return (
                server_endpoint.create_multipex_client()
                .get_pex_servers(
                    GetPexServersArgs(
                        deployment_name=deployment_name,
                        location_name=location_name,
                    )
                )
                .server_handles
            )
        except:
            error_info = serializable_error_info_from_exc_info(sys.exc_info())

            self._logger.error(
                "Error while fetching existing PEX servers from multipex server for"
                f" {deployment_name}:{location_name}: {error_info}"
            )
            return []

    @abstractmethod
    def _get_standalone_dagster_server_handles_for_location(
        self, deployment_name: str, location_name: str
    ) -> Collection[ServerHandle]:
        """Return a list of 'handles' that represent all running servers for a given location
        that are running the dagster grpc server as the entry point (i.e. are not multipex
        servers). Typically this will be a single server (unless an error was previous raised
        during a reconciliation loop. ServerHandle can be any type that is sufficient to uniquely
        identify the server and can be passed into _remove_server_handle to remove the server.
        """

    def _get_multipex_server_handles_for_location(
        self, deployment_name: str, location_name: str
    ) -> Collection[ServerHandle]:
        """Return a list of 'handles' that represent all servers running the multipex server
        entrypoint.
        """
        return []

    @abstractmethod
    def _start_new_server_spinup(
        self,
        deployment_name: str,
        location_name: str,
        desired_entry: UserCodeLauncherEntry,
    ) -> DagsterCloudGrpcServer:
        """Create a new server for the given location using the given metadata as configuration
        and return a ServerHandle indicating where it can be found. Any waiting for the server
        to happen should happen in _wait_for_new_server_ready.
        """

    @async_serialize_exceptions
    async def _wait_for_new_multipex_server(
        self,
        _deployment_name: str,
        _location_name: str,
        _server_handle: ServerHandle,
        multipex_endpoint: ServerEndpoint,
    ):
        await self._wait_for_server_process(
            multipex_endpoint.create_multipex_client(),
            timeout=self._server_process_startup_timeout,
        )

    @async_serialize_exceptions
    async def _wait_for_new_server_ready_and_possibly_upload(
        self,
        to_update_key: DeploymentAndLocation,
        server_or_error: DagsterCloudGrpcServer | SerializableErrorInfo,
        desired_entry: UserCodeLauncherEntry,
        should_upload: bool,
    ):
        deployment_name, location_name = to_update_key

        code_location_deploy_data = desired_entry.code_location_deploy_data
        pex_metadata = code_location_deploy_data.pex_metadata
        deployment_info = (
            f"(pex_tag={pex_metadata.pex_tag}, python_version={pex_metadata.python_version})"
            if pex_metadata
            else f"(image={code_location_deploy_data})"
        )
        if not isinstance(server_or_error, SerializableErrorInfo):
            try:
                self._logger.info(
                    f"Waiting for new grpc server for {deployment_name}:{location_name} for {deployment_info} to be ready..."
                )
                await self._wait_for_new_server_ready(
                    deployment_name,
                    location_name,
                    desired_entry,
                    server_or_error.server_handle,
                    server_or_error.server_endpoint,
                )
            except Exception:
                error_info = serializable_error_info_from_exc_info(sys.exc_info())
                self._logger.error(
                    f"Error while waiting for server for {deployment_name}:{location_name} for {deployment_info} to be"
                    f" ready: {error_info}"
                )
                server_or_error = error_info

        if should_upload:
            await self._try_update_location_data(
                deployment_name,
                location_name,
                server_or_error,
                desired_entry.code_location_deploy_data,
            )

        # Once we've verified that the new server has uploaded its data successfully, swap in
        # the server to start serving new requests
        with self._grpc_servers_lock:
            self._grpc_servers[to_update_key] = server_or_error
            self._first_unavailable_times.pop(to_update_key, None)

    @abstractmethod
    async def _wait_for_new_server_ready(
        self,
        deployment_name: str,
        location_name: str,
        desired_entry: UserCodeLauncherEntry,
        server_handle: ServerHandle,
        server_endpoint: ServerEndpoint,
    ) -> None:
        """Wait for a newly-created server to be ready."""

    def _remove_pex_server_handle(
        self,
        _deployment_name,
        _location_name,
        _server_handle: ServerHandle,
        server_endpoint: ServerEndpoint,
        pex_server_handle: PexServerHandle,
    ) -> None:
        multi_pex_client = server_endpoint.create_multipex_client()
        multi_pex_client.shutdown_pex_server(ShutdownPexServerArgs(server_handle=pex_server_handle))

    @abstractmethod
    def _remove_server_handle(self, server_handle: ServerHandle) -> None:
        """Shut down any resources associated with the given handle. Called both during updates
        to spin down the old server once a new server has been spun up, and during removal.
        """

    @property
    def supports_get_current_runs_for_server_handle(self) -> bool:
        return False

    def get_current_runs_for_server_handle(self, server_handle: ServerHandle) -> Sequence[str]:
        raise NotImplementedError()

    def _graceful_remove_server_handle(self, server_handle: ServerHandle):
        """Check if there are non isolated runs and wait for them to finish before shutting down
        the server.
        """
        if not self.supports_get_current_runs_for_server_handle:
            return self._remove_server_handle(server_handle)

        run_ids = None
        try:
            run_ids = self.get_current_runs_for_server_handle(server_handle)
        except Exception:
            self._logger.error(
                f"Failure connecting to server with handle {server_handle}, going to shut it down:"
                f" {serializable_error_info_from_exc_info(sys.exc_info())}"
            )

        if run_ids:
            self._logger.info(
                f"Waiting for run_ids [{', '.join(run_ids)}] to finish before shutting down server"
                f" {server_handle}"
            )
            with self._grpc_servers_lock:
                self._pending_delete_grpc_server_handles.add(server_handle)
        else:
            if run_ids == []:  # If it's None, the grpc call failed
                self._logger.info(f"No runs, shutting down server {server_handle}")
            self._remove_server_handle(server_handle)
            with self._grpc_servers_lock:
                self._pending_delete_grpc_server_handles.discard(server_handle)

    def _cleanup_servers(
        self, active_agent_ids: set[str] | None, include_own_servers: bool
    ) -> None:
        """Remove all servers, across all deployments and locations."""
        with ThreadPoolExecutor() as executor:
            futures = []
            for handle in self._list_server_handles():
                self._logger.info(f"Attempting to cleanup server {handle}")
                if self._can_cleanup_server(
                    handle, active_agent_ids, include_own_servers=include_own_servers
                ):
                    self._logger.info(f"Can remove server {handle}. Cleaning up.")
                    futures.append(executor.submit(self._remove_server_handle, handle))
                else:
                    self._logger.info(f"Cannot remove server {handle}. Not cleaning up.")

            wait(futures)
            for future in futures:
                try:
                    future.result()
                except:
                    self._logger.exception("Error cleaning up server")

    @abstractmethod
    def _list_server_handles(self) -> list[ServerHandle]:
        """Return a list of all server handles across all deployments and locations."""

    @abstractmethod
    def get_agent_id_for_server(self, handle: ServerHandle) -> str | None:
        """Returns the agent_id that created a particular GRPC server."""

    @abstractmethod
    def get_server_create_timestamp(self, handle: ServerHandle) -> float | None:
        """Returns the update_timestamp value from the given code server."""

    def _can_cleanup_server(
        self, handle: ServerHandle, active_agent_ids: set[str] | None, include_own_servers: bool
    ) -> bool:
        """Returns true if we can clean up the server identified by the handle without issues (server was started by this agent, or agent is no longer active)."""
        agent_id_for_server = self.get_agent_id_for_server(handle)
        self._logger.debug(
            f"For server {handle}; agent_id is {agent_id_for_server} while current agent_id is"
            f" {self._instance.instance_uuid}."
        )
        self._logger.debug(f"All active agent ids: {active_agent_ids}")

        # if it's a legacy server that never set an agent ID:
        if not agent_id_for_server:
            return True

        if self._instance.instance_uuid == agent_id_for_server:
            return include_own_servers

        try:
            update_timestamp_for_server = self.get_server_create_timestamp(handle)
        except:
            self._logger.exception(f"Failure fetching service creation timestamp for {handle}")
            return False

        # Clean up servers that were created more than CLEANUP_SERVER_GRACE_PERIOD_SECONDS
        # seconds ago (to avoid race conditions) and were created by some agent that is now
        # inactive, to ensure that servers are eventually cleaned up by the next agent
        # when an agent crashes
        if (
            update_timestamp_for_server
            and update_timestamp_for_server
            >= get_current_timestamp() - CLEANUP_SERVER_GRACE_PERIOD_SECONDS
        ):
            self._logger.info("Not cleaning up server since it was recently created")
            return False

        return (active_agent_ids is not None) and (agent_id_for_server not in active_agent_ids)

    def _graceful_cleanup_servers(self, include_own_servers: bool):  # ServerHandles
        active_agent_ids = self.get_active_agent_ids()
        if not self.supports_get_current_runs_for_server_handle:
            return self._cleanup_servers(active_agent_ids, include_own_servers=include_own_servers)

        handles = self._list_server_handles()
        servers_to_remove: list[ServerHandle] = []
        with self._grpc_servers_lock:
            servers_to_remove.extend(
                handle
                for handle in handles
                if self._can_cleanup_server(
                    handle, active_agent_ids, include_own_servers=include_own_servers
                )
            )
            self._pending_delete_grpc_server_handles.update(servers_to_remove)
        for server_handle in servers_to_remove:
            self._graceful_remove_server_handle(server_handle)

    @abstractmethod
    def run_launcher(self) -> RunLauncher:
        pass

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exception_type, exception_value, traceback):
        if self._reconcile_grpc_metadata_thread:
            self._reconcile_grpc_metadata_shutdown_event.set()
            self._reconcile_grpc_metadata_thread.join()

        if self._run_worker_monitoring_thread:
            self._run_worker_monitoring_thread_shutdown_event.set()  # ty: ignore[missing-attribute, missing-union-attribute]
            self._run_worker_monitoring_thread.join()

        if self._reconcile_location_utilization_metrics_thread:
            self._reconcile_location_utilization_metrics_shutdown_event.set()
            self._reconcile_location_utilization_metrics_thread.join()

        if self._started:
            self._graceful_cleanup_servers(include_own_servers=True)

        super().__exit__(exception_value, exception_value, traceback)

    def add_upload_metadata_for_deployment(
        self,
        deployment_name: str,
        upload_metadata: dict[DeploymentAndLocation, UserCodeLauncherEntry],
        *,
        control_plane_error_locations: set[DeploymentAndLocation],
        control_plane_outdated_locations: set[DeploymentAndLocation],
    ):
        """Add locations from a single deployment to be uploaded in the next reconciliation loop.

        Only replaces error/outdated state for the given deployment, preserving
        state for other deployments.
        """
        with self._metadata_lock:
            self._upload_locations = self._upload_locations.union(upload_metadata)
            self._desired_entries = merge_dicts(self._desired_entries, upload_metadata)
            self._control_plane_error_locations = {
                k for k in self._control_plane_error_locations if k[0] != deployment_name
            } | control_plane_error_locations
            self._control_plane_outdated_locations = {
                k for k in self._control_plane_outdated_locations if k[0] != deployment_name
            } | control_plane_outdated_locations

    def update_grpc_metadata(
        self,
        desired_metadata: dict[DeploymentAndLocation, UserCodeLauncherEntry],
        *,
        control_plane_error_locations: set[DeploymentAndLocation],
        control_plane_outdated_locations: set[DeploymentAndLocation],
        upload_outdated: bool = False,
    ):
        check.dict_param(
            desired_metadata,
            "desired_metadata",
            key_type=tuple,
            value_type=UserCodeLauncherEntry,
        )

        with self._metadata_lock:
            # Need to be careful here to not wipe out locations that are marked to be uploaded
            # before they get a chance to be uploaded - make sure those locations and their
            # metadata don't get removed until the upload happens
            keys_to_keep = self._upload_locations.difference(desired_metadata)
            metadata_to_keep = {
                key_to_keep: self._desired_entries[key_to_keep] for key_to_keep in keys_to_keep
            }
            self._desired_entries = merge_dicts(metadata_to_keep, desired_metadata)
            self._has_desired_entries = True
            self._control_plane_error_locations = control_plane_error_locations
            self._control_plane_outdated_locations = control_plane_outdated_locations
            if upload_outdated:
                self._upload_locations = self._upload_locations.union(
                    control_plane_outdated_locations
                )

    @abstractmethod
    def get_code_server_resource_limits(
        self, deployment_name: str, location_name: str
    ) -> CloudContainerResourceLimits:
        pass

    def record_resource_limit_metrics_all_locations(self):
        for deployment_name, location_name in self._actual_entries.keys():
            if self.code_server_metrics_enabled:
                metadata = self.get_code_server_resource_limits(deployment_name, location_name)
                self._per_location_metrics[(deployment_name, location_name)]["resource_limits"] = (
                    metadata
                )
                self._logger.info(
                    f"Updated resource limits for location {location_name} in deployment {deployment_name}: {metadata}"
                )

    def update_utilization_metrics_all_locations(self):
        endpoints_or_errors = self.get_grpc_endpoints()
        for (deployment_name, location_name), endpoint_or_error in endpoints_or_errors.items():
            if isinstance(endpoint_or_error, ServerEndpoint):
                endpoint = endpoint_or_error
                raw_metrics_str = (
                    endpoint.create_client().ping("").get("serialized_server_utilization_metrics")
                )
                if not raw_metrics_str or raw_metrics_str == "":
                    continue
                metrics = json.loads(raw_metrics_str)
                self._logger.info(
                    f"Updated code server metrics for location {location_name} in deployment {deployment_name}: {metrics}"
                )
                for key, val in metrics.items():
                    self._per_location_metrics[(deployment_name, location_name)][key] = val

    def _get_code_location_origin(self, location_name: str) -> RegisteredCodeLocationOrigin:
        return RegisteredCodeLocationOrigin(location_name)

    @property
    def _reconcile_interval(self):
        return PENDING_DELETE_SERVER_CHECK_INTERVAL

    def _reconcile_thread(self, shutdown_event):
        while True:
            shutdown_event.wait(USER_CODE_LAUNCHER_RECONCILE_SLEEP_SECONDS)
            if shutdown_event.is_set():
                break

            try:
                self.reconcile()
            except Exception:
                self._logger.error(
                    f"Failure updating user code servers: {serializable_error_info_from_exc_info(sys.exc_info())}"
                )

    def _cleanup_server_check_interval(self):
        return int(os.getenv("DAGSTER_CLOUD_CLEANUP_SERVER_CHECK_INTERVAL", "1800"))

    def reconcile(self) -> None:
        with self._metadata_lock:
            desired_entries = self._desired_entries.copy()
            has_desired_entries = self._has_desired_entries
            upload_locations = self._upload_locations.copy()
            self._upload_locations = set()
            control_plane_error_locations = self._control_plane_error_locations.copy()
            control_plane_outdated_locations = self._control_plane_outdated_locations.copy()

        now = get_current_timestamp()

        if not self._last_refreshed_actual_entries:
            self._last_refreshed_actual_entries = now

        if not self._last_cleaned_up_dangling_code_servers:
            self._last_cleaned_up_dangling_code_servers = now

        cleanup_server_check_interval = self._cleanup_server_check_interval()

        if (
            cleanup_server_check_interval
            and now - self._last_cleaned_up_dangling_code_servers > cleanup_server_check_interval
        ):
            try:
                self._graceful_cleanup_servers(include_own_servers=False)
            except:
                self._logger.exception("Failed to clean up dangling code servers.")
            self._last_cleaned_up_dangling_code_servers = now

        if now - self._last_refreshed_actual_entries > ACTUAL_ENTRIES_REFRESH_INTERVAL:
            try:
                upload_locations |= self._refresh_actual_entries(
                    desired_entries,
                    control_plane_error_locations,
                    control_plane_outdated_locations,
                    upload_locations,
                )
            except:
                self._logger.exception("Failed to refresh actual entries.")
            self._last_refreshed_actual_entries = now

        self._in_progress_reconcile_start_time = time.time()

        self._reconcile(
            desired_entries,
            upload_locations,
            check_on_pending_delete_servers=self._reconcile_count % self._reconcile_interval == 0,
        )
        # Without a healthcheck there's no old agent to cover for this one, so start claiming
        # right away; each request still waits for its own location's server.
        if not self._ready_to_serve_requests and (
            has_desired_entries or not self._requires_healthcheck
        ):
            if self._requires_healthcheck:
                try:
                    self._write_readiness_sentinel()
                except:
                    self._logger.exception("Failed to write readiness sentinel file.")

            self._logger.info(
                f"Started polling for requests from {self._instance.dagster_cloud_url}"
            )
            self._ready_to_serve_requests = True

        self._in_progress_reconcile_start_time = None
        self._reconcile_count += 1

    def _update_metrics_thread(self, shutdown_event):
        while True:
            shutdown_event.wait(USER_CODE_LAUNCHER_RECONCILE_METRICS_SLEEP_SECONDS)
            if shutdown_event.is_set():
                break

            try:
                self.record_resource_limit_metrics_all_locations()
                self.update_utilization_metrics_all_locations()
                self._logger.info(
                    f"Current code server utilization metrics: {self._per_location_metrics}"
                )
            except Exception:
                self._logger.error(
                    f"Failure updating user code server metrics: {serializable_error_info_from_exc_info(sys.exc_info())}"
                )

    @property
    def ready_to_serve_requests(self) -> bool:
        return self._ready_to_serve_requests

    @property
    def has_reconciled(self) -> bool:
        return self._reconcile_count > 0

    @property
    def in_progress_reconcile_start_time(self) -> float | None:
        return self._in_progress_reconcile_start_time

    def _make_check_on_running_server_endpoint(
        self, server_endpoint: ServerEndpoint
    ) -> Callable[[], ListRepositoriesResponse | SerializableErrorInfo]:
        return lambda: deserialize_value(
            server_endpoint.create_client().list_repositories(),
            (ListRepositoriesResponse, SerializableErrorInfo),
        )

    def _check_server_health(
        self,
        running_locations: dict[DeploymentAndLocation, ServerEndpoint],
        unavailable_server_timeout: int,
    ) -> None:
        with ThreadPoolExecutor(
            max_workers=max(
                len(running_locations),
                int(os.getenv("DAGSTER_CLOUD_CODE_SERVER_HEALTH_CHECK_MAX_WORKERS", "8")),
            ),
            thread_name_prefix="dagster_cloud_agent_server_health_check",
        ) as executor:
            futures = {}
            for deployment_location, endpoint_or_error in running_locations.items():
                futures[
                    executor.submit(self._make_check_on_running_server_endpoint(endpoint_or_error))
                ] = deployment_location

            for future in as_completed(futures):
                deployment_location = futures[future]

                deployment_name, location_name = deployment_location
                try:
                    response_or_error = future.result()
                    # Successful ping resets the tracked last unavailable time for this code server, if set
                    self._first_unavailable_times.pop(deployment_location, None)
                    if isinstance(response_or_error, SerializableErrorInfo):
                        # This can happen if the server was previously healthy but restarted
                        # and moved into an error state - attempt to recover
                        self._logger.exception(
                            f"Code server for {deployment_name}:{location_name} unexpectedly moved into an error state. Deploying a new code server. Observed error: \n{response_or_error.to_string()}"
                        )
                        self._trigger_recovery_server_restart(deployment_location)
                    elif deployment_location in self._control_plane_error_locations:
                        with self._metadata_lock:
                            if deployment_location in self._desired_entries:
                                self._logger.info(
                                    "Code server for %s:%s recovered from a control plane error. "
                                    "Scheduling a metadata re-upload.",
                                    deployment_name,
                                    location_name,
                                )
                                self._upload_locations.add(deployment_location)
                except Exception as e:
                    if (
                        isinstance(e, DagsterUserCodeUnreachableError)
                        and isinstance(e.__cause__, grpc.RpcError)
                        and cast("grpc.RpcError", e.__cause__).code()  # ty: ignore[missing-attribute, redundant-cast]
                        in {grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.UNKNOWN}
                    ):
                        first_unavailable_time = self._first_unavailable_times.get(
                            deployment_location
                        )

                        now = get_current_timestamp()

                        if not first_unavailable_time:
                            self._logger.warning(
                                f"Code server for {deployment_name}:{location_name} failed a health check. If it continues failing for more than {unavailable_server_timeout} seconds, a replacement code server will be deployed."
                            )
                            # Initialize the first unavailable time if set
                            self._first_unavailable_times[deployment_location] = now
                        elif now > first_unavailable_time + unavailable_server_timeout:
                            self._logger.warning(
                                f"Code server for {deployment_name}:{location_name} has been unresponsive for more than {unavailable_server_timeout} seconds. Deploying a new code server."
                            )
                            self._trigger_recovery_server_restart(deployment_location)

                    else:
                        self._logger.exception(
                            f"Code server for {deployment_name}:{location_name} health check failed, but the error did not indicate that the server was unavailable."
                        )
                        self._first_unavailable_times.pop(deployment_location, None)

    def _should_trigger_recovery(
        self,
        location_key: DeploymentAndLocation,
        server_or_error: DagsterCloudGrpcServer | SerializableErrorInfo,
        desired_entries: dict[DeploymentAndLocation, UserCodeLauncherEntry],
        control_plane_error_locations: set[DeploymentAndLocation],
        control_plane_outdated_locations: set[DeploymentAndLocation],
        upload_locations: set[DeploymentAndLocation],
    ) -> bool:
        """Whether a location needs a recovery redeploy.

        Returns True when the agent has a local error for a location but the
        server reports it as healthy and up-to-date, and the normal
        reconciliation diff would not already handle the location
        (actual == desired with matching timestamps).
        """
        if not isinstance(server_or_error, SerializableErrorInfo):
            return False  # local code server is healthy, no recovery needed
        if location_key in control_plane_error_locations:
            return False  # control plane agrees there is an error, don't retry
        if location_key in control_plane_outdated_locations:
            return False  # control plane is still being updated - wait to see if there is an error
        if location_key in upload_locations:
            return False  # the result is about to be uploaded by us
        actual_entry = self._actual_entries.get(location_key)
        desired_entry = desired_entries.get(location_key)
        if actual_entry is None or desired_entry is None:
            return False  # about to be added or removed in normal reconciliation, no need to retry
        if actual_entry.update_timestamp != desired_entry.update_timestamp:
            return False  # about to be updated in normal reconciliation, no need to retry
        return True

    def _should_retry_failed_start(
        self,
        *,
        location_key: DeploymentAndLocation,
        server_or_error: DagsterCloudGrpcServer | SerializableErrorInfo,
        desired_entries: dict[DeploymentAndLocation, UserCodeLauncherEntry],
        control_plane_outdated_locations: set[DeploymentAndLocation],
        upload_locations: set[DeploymentAndLocation],
    ) -> bool:
        """Whether a location whose code server failed to start is due for another attempt.

        - Only server-level failures (image pull, startup timeout) are stored as errors in
          `_grpc_servers`; code load errors leave a running server and are never retried.
        - Attempts are capped per deploy and back off exponentially.
        """
        max_attempts = self._start_retry_max_attempts
        if max_attempts <= 0 or not isinstance(server_or_error, SerializableErrorInfo):
            return False
        if location_key in control_plane_outdated_locations or location_key in upload_locations:
            return False
        actual_entry = self._actual_entries.get(location_key)
        desired_entry = desired_entries.get(location_key)
        if (
            actual_entry is None
            or desired_entry is None
            or actual_entry.update_timestamp != desired_entry.update_timestamp
        ):
            return False  # normal reconciliation is handling this location

        now = get_current_timestamp()
        state = self._start_retry_state.get(location_key)
        if state is None or state.update_timestamp != desired_entry.update_timestamp:
            state = _StartRetryState(
                update_timestamp=desired_entry.update_timestamp, attempts=0, last_attempt_at=now
            )
            self._start_retry_state[location_key] = state

        if state.attempts >= max_attempts:
            return False
        if is_permanent_image_error(server_or_error):
            self._start_retry_state[location_key] = copy(state, attempts=max_attempts)
            self._logger.warning(
                "Not retrying failed start of %s:%s: the image error looks permanent "
                "(for example a missing tag or an invalid image name). Fix the image and redeploy.",
                location_key[0],
                location_key[1],
            )
            return False
        if now - state.last_attempt_at < self._start_retry_backoff_seconds * 2**state.attempts:
            return False

        self._start_retry_state[location_key] = copy(
            state, attempts=state.attempts + 1, last_attempt_at=now
        )
        self._logger.warning(
            "Retrying failed start of %s:%s (attempt %s of %s)",
            location_key[0],
            location_key[1],
            state.attempts + 1,
            max_attempts,
        )
        return True

    def _trigger_recovery_server_restart(self, deployment_location: DeploymentAndLocation):
        del self._actual_entries[deployment_location]

        if deployment_location in self._first_unavailable_times:
            del self._first_unavailable_times[deployment_location]

        # redeploy the multipex server in this case as well to ensure a fresh start
        # if it resource contrained (and ensure that we don't try to create the same
        # PexServerHandle again and delete the code location in a loop)
        if deployment_location in self._multipex_servers:
            del self._multipex_servers[deployment_location]

    def _refresh_actual_entries(
        self,
        desired_entries: dict[DeploymentAndLocation, UserCodeLauncherEntry],
        control_plane_error_locations: set[DeploymentAndLocation],
        control_plane_outdated_locations: set[DeploymentAndLocation],
        upload_locations: set[DeploymentAndLocation],
    ) -> set[DeploymentAndLocation]:
        """Returns the locations whose (retried) result must be uploaded this cycle."""
        to_upload: set[DeploymentAndLocation] = set()
        for deployment_location, multipex_server in self._multipex_servers.copy().items():
            if deployment_location in self._actual_entries:
                # If a multipex server exists, we query it over gRPC
                # to make sure the pex server is still available.

                # First verify that the multipex server is running
                try:
                    multipex_server.server_endpoint.create_multipex_client().ping("")
                except:
                    # If it isn't, this is expected if ECS is currently spinning up this service
                    # after it crashed. In this case, we want to wait for it to fully come up
                    # before we remove actual entries. This ensures the recon loop uses the ECS
                    # replacement multipex server and not try to spin up a new multipex server.
                    self._logger.info(
                        "Multipex server entry exists but server is not running. "
                        "Will wait for server to come up."
                    )
                    return to_upload
                deployment_name, location_name = deployment_location

                # If we expect there to be a running code location here but there is none,
                if not self._get_existing_pex_servers(deployment_name, location_name):
                    with self._grpc_servers_lock:
                        grpc_server_or_error = self._grpc_servers.get(deployment_location)

                    if isinstance(grpc_server_or_error, DagsterCloudGrpcServer):
                        self._logger.warning(
                            "Pex servers disappeared for running code location %s:%s. Removing actual entries to"
                            " activate reconciliation logic and deploy a new code server and multipex server.",
                            deployment_name,
                            location_name,
                        )
                        self._trigger_recovery_server_restart(deployment_location)

        # Check to see if any servers have become unresponsive
        unavailable_server_timeout = int(
            os.getenv(
                "DAGSTER_CLOUD_CODE_SERVER_HEALTH_CHECK_REDEPLOY_TIMEOUT",
                str(self._server_process_startup_timeout),
            )
        )

        if unavailable_server_timeout >= 0:
            running_locations = {
                deployment_location: endpoint_or_error
                for deployment_location, endpoint_or_error in self.get_grpc_endpoints().items()
                if (
                    isinstance(endpoint_or_error, ServerEndpoint)
                    and deployment_location in self._actual_entries
                )
            }

            if running_locations:
                self._check_server_health(running_locations, unavailable_server_timeout)

        # Optional bounded retry of code servers that failed to start
        with self._grpc_servers_lock:
            failed_starts = []
            for location_key, server_or_error in self._grpc_servers.items():
                if not isinstance(server_or_error, SerializableErrorInfo):
                    # A running server ends the failure episode; a later one gets a fresh budget
                    self._start_retry_state.pop(location_key, None)
                elif self._should_retry_failed_start(
                    location_key=location_key,
                    server_or_error=server_or_error,
                    desired_entries=desired_entries,
                    control_plane_outdated_locations=control_plane_outdated_locations,
                    upload_locations=upload_locations,
                ):
                    failed_starts.append(location_key)
        for location_key in failed_starts:
            self._trigger_recovery_server_restart(location_key)
            # The control plane still has the error; upload the new result either way
            to_upload.add(location_key)

        # Recovery: if the server has no error for a location but we have a local
        # error, force a redeploy to resolve transient failures. Only trigger recovery
        # when the normal reconciliation diff would not already handle the location
        # (i.e. the location is in both actual and desired with matching timestamps).
        if os.environ.get("DAGSTER_CLOUD_DISABLE_LOCAL_ERROR_SERVER_RECOVERY"):
            return to_upload

        with self._grpc_servers_lock:
            for location_key, server_or_error in self._grpc_servers.items():
                if self._should_trigger_recovery(
                    location_key,
                    server_or_error,
                    desired_entries,
                    control_plane_error_locations,
                    control_plane_outdated_locations,
                    upload_locations,
                ):
                    deployment_name, location_name = location_key
                    self._logger.warning(
                        "Triggering recovery redeploy for %s:%s - server has no error "
                        "but agent has a local error from a previous failed deployment.",
                        deployment_name,
                        location_name,
                    )
                    self._trigger_recovery_server_restart(location_key)
        return to_upload

    SENTINEL_BASE_DIR_ENV_VAR = "DAGSTER_CLOUD_AGENT_SENTINEL_DIR"

    @property
    def _default_sentinel_dir(self) -> str | None:
        """Override in subclasses to set the default sentinel directory.

        Returns None (no sentinels) in this base class. ECS returns '/opt', K8s returns '/tmp'.
        Can always be overridden via the DAGSTER_CLOUD_AGENT_SENTINEL_DIR env var.
        """
        return None

    @property
    def sentinel_dir(self) -> str | None:
        env_val = os.environ.get(self.SENTINEL_BASE_DIR_ENV_VAR)
        if env_val is not None:
            return env_val or None  # empty string disables sentinels
        return self._default_sentinel_dir

    def _write_readiness_sentinel(self) -> None:
        """Write a sentinel file to indicate that the agent is alive and grpc servers have been spun up."""
        sentinel_dir = self.sentinel_dir
        if not sentinel_dir:
            return
        Path(sentinel_dir, "finished_initial_reconciliation_sentinel.txt").touch(exist_ok=True)
        self._logger.info(
            "Wrote readiness sentinel: indicating that agent is ready to serve requests"
        )

    def _check_for_image(self, metadata: CodeLocationDeployData):
        image = self._resolve_image(metadata)

        if self.requires_images and not image:
            raise InvalidCodeLocationImageError(
                "Your agent's configuration requires you to specify an image. "
                "Use the `--image` flag when specifying your location to tell the agent "
                "which image to use to load your code."
            )

        if (not self.requires_images) and image:
            raise InvalidCodeLocationImageError(
                "Your agent's configuration cannot load locations that specify a Docker image."
                " Either update your location to not include an image, or change the"
                " `user_code_launcher` field in your agent's `dagster.yaml` file to a launcher that"
                " can load Docker images. "
            )

        if image and (image != image.strip()):
            raise InvalidCodeLocationImageError(
                f"Invalid image '{image}'. Images must not have leading or trailing whitespace."
            )

    def _deployments_and_locations_to_string(
        self,
        deployments_and_locations: set[DeploymentAndLocation],
        entries: dict[DeploymentAndLocation, UserCodeLauncherEntry],
    ):
        return (
            "{"
            + ", ".join(
                sorted(
                    [
                        f"({dep}, {loc}, {entries[(dep, loc)].update_timestamp})"
                        for dep, loc in deployments_and_locations
                    ]
                )
            )
            + "}"
        )

    def _check_running_multipex_server(self, multipex_server: DagsterCloudGrpcServer):
        multipex_server.server_endpoint.create_multipex_client().ping("")

    async def _gather_tasks(self, tasks):
        # Single async function that can be passed into asyncio.run
        tasks = list(tasks)
        # The wait coroutines push blocking calls through asyncio.to_thread, which uses the
        # loop's default executor. Its default size derives from cpu_count, so on a small
        # container the waiters would serialize on it. Each call holds a thread only briefly,
        # so a fixed cap keeps the thread count bounded for very large deployments.
        asyncio.get_running_loop().set_default_executor(
            ThreadPoolExecutor(
                max_workers=max(min(len(tasks), SERVER_WAIT_MAX_WORKERS), 1),
                thread_name_prefix="dagster_cloud_agent_server_wait",
            )
        )
        return await asyncio.gather(*tasks)

    @property
    def _max_concurrent_server_spinups(self) -> int:
        """How many locations may be set up at once during a reconcile.

        Defaults to serial. Launchers whose spinup path is safe to run from several threads
        override this; ones that allocate host ports are not.
        """
        return 1

    @staticmethod
    def _server_spinup_max_workers_from_env() -> int:
        return int(os.getenv(SERVER_SPINUP_MAX_WORKERS_ENV_VAR, DEFAULT_SERVER_SPINUP_MAX_WORKERS))

    def _map_locations(
        self,
        fn: Callable[[DeploymentAndLocation], T],
        keys: Collection[DeploymentAndLocation],
    ) -> dict[DeploymentAndLocation, T]:
        """Call fn once per location, on a thread pool when the launcher allows it.

        Results are collected on the calling thread so workers never write shared state.
        """
        max_workers = min(self._max_concurrent_server_spinups, len(keys))
        if max_workers <= 1:
            return {key: fn(key) for key in keys}
        with ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="dagster_cloud_agent_server_spinup"
        ) as executor:
            futures = {key: executor.submit(fn, key) for key in keys}

        # Only the first failure propagates, so log the rest or they would vanish with
        # their futures.
        failures = [
            (key, error) for key, future in futures.items() if (error := future.exception())
        ]
        for (deployment_name, location_name), error in failures[1:]:
            self._logger.error(f"Error while setting up {deployment_name}:{location_name}: {error}")
        if failures:
            raise failures[0][1]
        return {key: future.result() for key, future in futures.items()}

    def _reconcile(
        self,
        desired_entries: dict[DeploymentAndLocation, UserCodeLauncherEntry],
        upload_locations: set[DeploymentAndLocation],
        check_on_pending_delete_servers: bool,
    ):
        if check_on_pending_delete_servers:
            with self._grpc_servers_lock:
                handles = self._pending_delete_grpc_server_handles.copy()
            if handles:
                self._logger.info("Checking on pending delete servers")
            for handle in handles:
                self._graceful_remove_server_handle(handle)

        diff = diff_serializable_namedtuple_map(
            desired_entries,
            self._actual_entries,
            update_key_fn=lambda entry: entry.update_timestamp,
        )
        has_changes = diff.to_add or diff.to_update or diff.to_remove or upload_locations

        if not has_changes:
            return

        goal_str = self._deployments_and_locations_to_string(
            set(desired_entries.keys()), desired_entries
        )
        to_add_str = self._deployments_and_locations_to_string(diff.to_add, desired_entries)
        to_update_str = self._deployments_and_locations_to_string(diff.to_update, desired_entries)
        to_remove_str = self._deployments_and_locations_to_string(
            diff.to_remove, self._actual_entries
        )
        to_upload_str = self._deployments_and_locations_to_string(upload_locations, desired_entries)

        start_time = time.time()

        self._logger.info(
            f"Reconciling to reach {goal_str}. To add: {to_add_str}. To update: {to_update_str}. To"
            f" remove: {to_remove_str}. To upload: {to_upload_str}."
        )

        # Fast path: for to_update entries where the only diff in
        # code_location_deploy_data is defs_state_info AND this launcher has
        # opted in (``supports_in_place_pin_reload``), ask the running gRPC
        # server to swap its pin in-place via ReloadCodeWithState rather than
        # spinning up a new server. Launchers that haven't opted in fall
        # through to the standard destroy-and-recreate path below. Falls back
        # on any RPC error.
        to_update_pin_only: set[DeploymentAndLocation] = set()
        for to_update_key in diff.to_update:
            actual_entry = self._actual_entries.get(to_update_key)
            if actual_entry is None:
                continue
            if not _only_defs_state_info_changed(
                desired_entries[to_update_key].code_location_deploy_data,
                actual_entry.code_location_deploy_data,
            ):
                continue
            if not self.supports_in_place_pin_reload(to_update_key, desired_entries[to_update_key]):
                continue
            try:
                self._reload_pin_in_place(to_update_key, desired_entries[to_update_key])
                to_update_pin_only.add(to_update_key)
            except Exception:
                self._logger.exception(
                    f"In-place defs_state_info reload failed for {to_update_key};"
                    " falling back to full server recreate."
                )

        to_update_keys = (diff.to_add | diff.to_update) - to_update_pin_only

        # Handles for all running standalone Dagster GRPC servers
        existing_standalone_dagster_server_handles: dict[
            DeploymentAndLocation, Collection[ServerHandle]
        ] = {}

        # Handles for all running Dagster multipex servers (which can each host multiple grpc subprocesses)
        existing_multipex_server_handles: dict[DeploymentAndLocation, Collection[ServerHandle]] = {}

        # For each location, all currently running pex servers on the current multipex server
        existing_pex_server_handles: dict[DeploymentAndLocation, list[PexServerHandle]] = {}

        # Dagster grpc servers created in this loop (including both standalone grpc servers
        # and pex servers on a multipex server) - or an error that explains why it couldn't load
        new_dagster_servers: dict[
            DeploymentAndLocation, DagsterCloudGrpcServer | SerializableErrorInfo
        ] = {}

        # Multipex servers created in this loop (a new multipex server might not always
        # be created on each loop even if the code has changed, as long as the base image
        # is the same)
        new_multipex_servers: dict[DeploymentAndLocation, DagsterCloudGrpcServer] = {}

        multipex_results = self._map_locations(
            lambda key: self._prepare_multipex_server_for_location(key, desired_entries[key]),
            to_update_keys,
        )
        for to_update_key, (handles, new_multipex_server, error_info) in multipex_results.items():
            existing_multipex_server_handles[to_update_key] = handles
            if new_multipex_server:
                new_multipex_servers[to_update_key] = new_multipex_server
            if error_info:
                new_dagster_servers[to_update_key] = error_info

        # For each new multi-pex server, wait for it to be ready. If it fails, put
        # the location that was planned to use it into an error state

        tasks = {}

        for to_update_key, multipex_server in new_multipex_servers.items():
            deployment_name, location_name = to_update_key

            self._logger.info(
                f"Waiting for new multipex server for {deployment_name}:{location_name} to be ready"
            )
            tasks[to_update_key] = self._wait_for_new_multipex_server(
                deployment_name,
                location_name,
                multipex_server.server_handle,
                multipex_server.server_endpoint,
            )

        # Wait for each new multipex server concurrently
        results = asyncio.run(self._gather_tasks(tasks.values()))

        results_with_keys = dict(zip(tasks.keys(), results))

        for to_update_key, result in results_with_keys.items():
            deployment_name, location_name = to_update_key

            if isinstance(result, SerializableErrorInfo):
                error_info = result

                self._logger.error(
                    f"Error while waiting for multipex server for {deployment_name}:{location_name}:"
                    f" {error_info}"
                )
                new_dagster_servers[to_update_key] = error_info
                # Clear out this multipex server so we don't try to use it again
                del self._multipex_servers[to_update_key]

        # Now that any needed multipex servers have been created, spin up dagster servers
        # (either as standalone servers or within a multipex server). Skip locations where a
        # previous step already failed.
        server_results = self._map_locations(
            lambda key: self._create_dagster_server_for_location(key, desired_entries[key]),
            [
                key
                for key in to_update_keys
                if not isinstance(new_dagster_servers.get(key), SerializableErrorInfo)
            ],
        )
        for to_update_key, (
            standalone_handles,
            pex_handles,
            server_or_error,
        ) in server_results.items():
            existing_standalone_dagster_server_handles[to_update_key] = standalone_handles
            existing_pex_server_handles[to_update_key] = pex_handles
            new_dagster_servers[to_update_key] = server_or_error

        tasks = {}

        # Wait for all new dagster servers (standalone or within a multipex server) to be ready
        # concurrently, possibly uploading the results to Dagster servers if requested
        for to_update_key in to_update_keys:
            server_or_error = new_dagster_servers[to_update_key]
            tasks[to_update_key] = self._wait_for_new_server_ready_and_possibly_upload(
                to_update_key,
                server_or_error,
                desired_entries[to_update_key],
                should_upload=to_update_key in upload_locations,
            )

        results = asyncio.run(self._gather_tasks(tasks.values()))
        results_with_keys = dict(zip(tasks.keys(), results))
        for to_update_key, result in results_with_keys.items():
            deployment_name, location_name = to_update_key

            # Don't expect any uncaught exceptions here, but can't hurt
            if isinstance(result, SerializableErrorInfo):
                error_info = serializable_error_info_from_exc_info(sys.exc_info())
                self._logger.error(
                    f"Error while waiting for new server for {deployment_name}:{location_name}:"
                    f" {error_info}"
                )

        upload_locations.difference_update(to_update_keys)

        for to_update_key in to_update_keys:
            deployment_name, location_name = to_update_key

            # Remove any old standalone grpc server containers
            server_handles = existing_standalone_dagster_server_handles.get(to_update_key, [])
            removed_any_servers = False

            if server_handles:
                removed_any_servers = True
                self._logger.info(
                    f"Removing {len(server_handles)} existing servers for {deployment_name}:{location_name}"
                )

            for server_handle in server_handles:
                try:
                    # TODO - telemetry of removing standalone servers
                    self._graceful_remove_server_handle(server_handle)
                except Exception:
                    self._logger.error(
                        "Error while cleaning up after updating server for"
                        f" {deployment_name}:{location_name}: {serializable_error_info_from_exc_info(sys.exc_info())}"
                    )

            # Remove any existing multipex servers other than the current one for each location
            multipex_server_handles = existing_multipex_server_handles.get(to_update_key, [])

            current_multipex_server = self._get_multipex_server(
                deployment_name,
                location_name,
                desired_entries[to_update_key].code_location_deploy_data,
            )

            for multipex_server_handle in multipex_server_handles:
                current_multipex_server_handle = (
                    current_multipex_server.server_handle if current_multipex_server else None
                )

                if (
                    not current_multipex_server_handle
                    or current_multipex_server_handle != multipex_server_handle
                ):
                    self._logger.info(
                        f"Removing old multipex server for {deployment_name}:{location_name}"
                    )

                    try:
                        # TODO - telemetry of removing multipex server
                        self._graceful_remove_server_handle(multipex_server_handle)
                    except Exception:
                        self._logger.error(
                            "Error while cleaning up old multipex server for"
                            f" {deployment_name}:{location_name}: {serializable_error_info_from_exc_info(sys.exc_info())}"
                        )

            # On the current multipex server, shut down any old pex servers
            pex_server_handles = existing_pex_server_handles.get(to_update_key)
            if current_multipex_server and pex_server_handles:
                removed_any_servers = True
                self._logger.info(
                    f"Removing {len(pex_server_handles)} grpc processes from multipex server for"
                    f" {deployment_name}:{location_name}"
                )
                for pex_server_handle in pex_server_handles:
                    try:
                        # TODO - telemetry of removing pex server
                        self._remove_pex_server_handle(
                            deployment_name,
                            location_name,
                            current_multipex_server.server_handle,
                            current_multipex_server.server_endpoint,
                            pex_server_handle,
                        )
                    except Exception:
                        self._logger.error(
                            "Error while cleaning up after updating server for"
                            f" {deployment_name}:{location_name}: {serializable_error_info_from_exc_info(sys.exc_info())}"
                        )

            if removed_any_servers:
                self._logger.info(
                    f"Removed all previous servers for {deployment_name}:{location_name}"
                )

            # Always update our actual entries
            self._actual_entries[to_update_key] = desired_entries[to_update_key]

        for to_remove_key in diff.to_remove:
            deployment_name, location_name = to_remove_key
            try:
                # TODO - telemetry of removing location's server
                self._remove_server(deployment_name, location_name)
            except Exception:
                self._logger.error(
                    f"Error while removing server for {deployment_name}:{location_name}:"
                    f" {serializable_error_info_from_exc_info(sys.exc_info())}"
                )

            with self._grpc_servers_lock:
                del self._grpc_servers[to_remove_key]
            del self._actual_entries[to_remove_key]
            self._start_retry_state.pop(to_remove_key, None)

            if to_remove_key in self._multipex_servers:
                del self._multipex_servers[to_remove_key]

        # Upload any locations that were requested to be uploaded, but weren't updated
        # as part of this reconciliation loop

        tasks = {}
        for location in upload_locations:
            with self._grpc_servers_lock:
                server_or_error = self._grpc_servers[location]

            deployment_name, location_name = location
            tasks[location] = self._try_update_location_data(
                deployment_name,
                location_name,
                server_or_error,
                self._actual_entries[location].code_location_deploy_data,
            )

        if tasks:
            results = asyncio.run(self._gather_tasks(tasks.values()))

        seconds = time.time() - start_time
        self._logger.info(f"Finished reconciling in {seconds} seconds.")
        self._event_logger.info(
            "user_code_launcher.RECONCILED",
            {"event_name": "user_code_launcher.RECONCILED", "duration_seconds": seconds},
        )

    def _prepare_multipex_server_for_location(
        self,
        to_update_key: DeploymentAndLocation,
        desired_entry: UserCodeLauncherEntry,
    ) -> tuple[
        Collection[ServerHandle], DagsterCloudGrpcServer | None, SerializableErrorInfo | None
    ]:
        """Find or create the multipex server a pex location needs.

        Returns the location's pre-existing multipex handles (cleaned up at the end of the
        reconcile), the multipex server created here if any, and the error if setup failed.
        May run on a worker thread; it only touches self._multipex_servers under its own key.
        """
        deployment_name, location_name = to_update_key
        code_location_deploy_data = desired_entry.code_location_deploy_data

        existing_handles = self._get_multipex_server_handles_for_location(
            deployment_name, location_name
        )

        if not code_location_deploy_data.pex_metadata:
            # This key is no longer a multipex server
            self._multipex_servers.pop(to_update_key, None)
            return existing_handles, None, None

        try:
            # See if a multipex server exists that satisfies this new metadata or if
            # one needs to be created
            multipex_server = self._get_multipex_server(
                deployment_name, location_name, code_location_deploy_data
            )

            if multipex_server:
                try:
                    self._check_running_multipex_server(multipex_server)
                except:
                    error_info = serializable_error_info_from_exc_info(sys.exc_info())
                    self._logger.error(
                        "Spinning up a new multipex server for"
                        f" {deployment_name}:{location_name} since the existing one failed"
                        f" with the following error: {error_info}"
                    )
                    multipex_server = None

            desired_pex_metadata = code_location_deploy_data.pex_metadata
            desired_python_version = (
                desired_pex_metadata.python_version if desired_pex_metadata else None
            )
            multipex_server_repr = f"{deployment_name}:{location_name} image={code_location_deploy_data.image} python_version={desired_python_version}"
            if multipex_server:
                self._logger.info(f"Found running multipex server for {multipex_server_repr}")
                return existing_handles, None, None

            self._logger.info(f"Creating new multipex server for {multipex_server_repr}")
            # confirm it's a valid image since _start_new_server_spinup will launch a container
            self._check_for_image(code_location_deploy_data)

            multipex_server = self._start_new_server_spinup(
                deployment_name, location_name, desired_entry
            )
            self._multipex_servers[to_update_key] = multipex_server
            assert self._get_multipex_server(
                deployment_name, location_name, code_location_deploy_data
            )
            return existing_handles, multipex_server, None
        except Exception:
            error_info = serializable_error_info_from_exc_info(sys.exc_info())
            self._logger.error(
                "Error while setting up multipex server for"
                f" {deployment_name}:{location_name}: {error_info}"
            )
            return existing_handles, None, error_info

    def _create_dagster_server_for_location(
        self,
        to_update_key: DeploymentAndLocation,
        desired_entry: UserCodeLauncherEntry,
    ) -> tuple[
        Collection[ServerHandle],
        list[PexServerHandle],
        DagsterCloudGrpcServer | SerializableErrorInfo,
    ]:
        """Start the location's dagster server (standalone or on its multipex server).

        Returns the standalone and pex server handles that existed beforehand (cleaned up at
        the end of the reconcile) and the new server, or the error if it could not be started.
        May run on a worker thread.
        """
        deployment_name, location_name = to_update_key
        existing_standalone_handles: Collection[ServerHandle] = []
        existing_pex_handles: list[PexServerHandle] = []
        try:
            self._logger.info(f"Updating server for {deployment_name}:{location_name}")
            existing_standalone_handles = self._get_standalone_dagster_server_handles_for_location(
                deployment_name, location_name
            )
            existing_pex_handles = self._get_existing_pex_servers(deployment_name, location_name)

            self._check_for_image(desired_entry.code_location_deploy_data)

            server = self._start_new_dagster_server(deployment_name, location_name, desired_entry)
            self._logger.info(f"Created a new server for {to_update_key}")
            return existing_standalone_handles, existing_pex_handles, server
        except Exception:
            error_info = serializable_error_info_from_exc_info(sys.exc_info())
            self._logger.error(
                f"Error while updating server for {deployment_name}:{location_name}: {error_info}"
            )
            return existing_standalone_handles, existing_pex_handles, error_info

    def has_grpc_endpoint(self, deployment_name: str, location_name: str) -> bool:
        with self._grpc_servers_lock:
            return (deployment_name, location_name) in self._grpc_servers

    def _get_multipex_server(
        self,
        deployment_name,
        location_name,
        code_location_deploy_data,
    ) -> DagsterCloudGrpcServer | None:
        if not code_location_deploy_data.pex_metadata:
            return None

        cand_server = self._multipex_servers.get((deployment_name, location_name))

        if not cand_server:
            return None

        cand_python_version = (
            cand_server.code_location_deploy_data.pex_metadata.python_version
            if cand_server.code_location_deploy_data.pex_metadata
            else None
        )
        python_version = (
            code_location_deploy_data.pex_metadata.python_version
            if code_location_deploy_data.pex_metadata
            else None
        )
        if (
            (cand_server.code_location_deploy_data.image == code_location_deploy_data.image)
            and (cand_python_version == python_version)
            and (
                cand_server.code_location_deploy_data.container_context
                == code_location_deploy_data.container_context
            )
        ):
            return cand_server

        return None

    def _create_pex_server(
        self,
        deployment_name: str,
        location_name: str,
        desired_entry: UserCodeLauncherEntry,
        multipex_server: DagsterCloudGrpcServer,
    ):
        multipex_endpoint = multipex_server.server_endpoint
        multipex_client = multipex_endpoint.create_multipex_client()
        multipex_client.create_pex_server(
            CreatePexServerArgs(
                server_handle=PexServerHandle(
                    deployment_name=deployment_name,
                    location_name=location_name,
                    metadata_update_timestamp=int(desired_entry.update_timestamp),
                ),
                code_location_deploy_data=desired_entry.code_location_deploy_data,
                instance_ref=get_instance_ref_for_user_code(
                    self._instance.ref_for_deployment(deployment_name)
                ),
            )
        )

    def supports_in_place_pin_reload(
        self,
        key: DeploymentAndLocation,
        desired_entry: UserCodeLauncherEntry,
    ) -> bool:
        """Whether this launcher can apply a new ``defs_state_info`` to the
        running gRPC server in place (via ``ReloadCodeWithState``) instead of
        spinning up a fresh one.

        Default is False: the safe fallback is a full destroy-and-recreate.
        Subclasses override to True only when their restart semantics
        guarantee that a platform-induced restart cannot silently revert the
        in-memory pin to a stale value from the persisted spec — e.g.
        launcher-managed restart (``ProcessUserCodeLauncher``) or a code
        path that keeps the spec in sync with the in-memory state.
        """
        return False

    def _reload_pin_in_place(
        self,
        key: DeploymentAndLocation,
        desired_entry: UserCodeLauncherEntry,
    ) -> None:
        """Apply a new ``defs_state_info`` to the already-running gRPC server
        for ``key`` without restarting it.

        Pushes the new pin via ``ReloadCodeWithState`` and, on success,
        updates the launcher's cached ``_grpc_servers`` and ``_actual_entries``
        so subsequent reconciler ticks see no diff. Raises on RPC error so
        the caller can decide whether to fall back to a full recreate.

        Single-endpoint scope today — when a code-server service has multiple
        replicas behind a load balancer, only the replica the gRPC call lands
        on is updated. Multi-replica fan-out (enumerate pods/tasks + patch
        the K8s/ECS spec so new pods read the new pin) is a follow-up that
        belongs in the launcher subclass.
        """
        deployment_name, location_name = key
        with self._grpc_servers_lock:
            server = self._grpc_servers.get(key)
        if not isinstance(server, DagsterCloudGrpcServer):
            raise DagsterUserCodeUnreachableError(
                f"No running server for {deployment_name}:{location_name}; cannot reload in place."
            )

        client = server.server_endpoint.create_client()
        new_defs_state_info = desired_entry.code_location_deploy_data.defs_state_info
        serialized = serialize_value(new_defs_state_info) if new_defs_state_info else ""
        reply = client.reload_code_with_state(serialized_defs_state_info=serialized)
        if reply.serialized_error:
            error = deserialize_value(reply.serialized_error, SerializableErrorInfo)
            raise Exception(
                f"In-place reload failed for {deployment_name}:{location_name}: {error.message}"
            )

        # Refresh cached deploy data so other consumers (multipex matching,
        # heartbeats, etc.) see the new pin. The existing _try_update_location_data
        # step in _reconcile will re-upload the workspace snapshot for any
        # location still in upload_locations, picking up the new defs.
        with self._grpc_servers_lock:
            self._grpc_servers[key] = DagsterCloudGrpcServer(
                server.server_handle,
                server.server_endpoint,
                desired_entry.code_location_deploy_data,
            )
        self._actual_entries[key] = desired_entry

    def _start_new_dagster_server(
        self, deployment_name: str, location_name: str, desired_entry: UserCodeLauncherEntry
    ) -> DagsterCloudGrpcServer:
        if desired_entry.code_location_deploy_data.pex_metadata:
            multipex_server = self._get_multipex_server(
                deployment_name, location_name, desired_entry.code_location_deploy_data
            )

            assert multipex_server  # should have been started earlier or we should never reach here

            self._create_pex_server(deployment_name, location_name, desired_entry, multipex_server)

            server_handle = multipex_server.server_handle
            multipex_endpoint = multipex_server.server_endpoint

            # start a new pex server on the multipexer, which we can count on already existing
            return DagsterCloudGrpcServer(
                server_handle,
                multipex_endpoint.with_metadata(
                    [
                        ("has_pex", "1"),
                        ("deployment", deployment_name),
                        ("location", location_name),
                        ("timestamp", str(int(desired_entry.update_timestamp))),
                    ],
                ),
                desired_entry.code_location_deploy_data,
            )
        else:
            return self._start_new_server_spinup(deployment_name, location_name, desired_entry)

    def get_grpc_endpoint(
        self,
        deployment_name: str,
        location_name: str,
    ) -> ServerEndpoint:
        with self._grpc_servers_lock:
            server = self._grpc_servers.get((deployment_name, location_name))

        if not server:
            raise DagsterUserCodeUnreachableError(
                f"No server endpoint exists for {deployment_name}:{location_name}"
            )

        if isinstance(server, SerializableErrorInfo):
            # Consider raising the original exception here instead of a wrapped one
            raise DagsterUserCodeUnreachableError(
                f"Failure loading server endpoint for {deployment_name}:{location_name}:\n{server}"
            )

        return server.server_endpoint

    def get_grpc_server(
        self,
        deployment_name: str,
        location_name: str,
    ) -> DagsterCloudGrpcServer:
        with self._grpc_servers_lock:
            server = self._grpc_servers.get((deployment_name, location_name))

        if not server:
            raise DagsterUserCodeUnreachableError(
                f"No server endpoint exists for {deployment_name}:{location_name}"
            )

        if isinstance(server, SerializableErrorInfo):
            # Consider raising the original exception here instead of a wrapped one
            raise DagsterUserCodeUnreachableError(
                f"Failure loading server endpoint for {deployment_name}:{location_name}:\n{server}"
            )

        return server

    def get_grpc_server_heartbeats(self) -> dict[str, list[CloudCodeServerHeartbeat]]:
        endpoint_or_errors = self.get_grpc_endpoints()
        with self._metadata_lock:
            desired_entries = set(self._desired_entries.keys())

        heartbeats: dict[str, list[CloudCodeServerHeartbeat]] = {}
        for entry_key in desired_entries:
            deployment_name, location_name = entry_key
            endpoint_or_error = endpoint_or_errors.get(entry_key)
            metadata: CloudCodeServerHeartbeatMetadata = {}
            if self.code_server_metrics_enabled:
                metadata["utilization_metrics"] = self._per_location_metrics.get(
                    entry_key, init_optional_typeddict(CloudCodeServerUtilizationMetrics)
                )

            error = (
                endpoint_or_error if isinstance(endpoint_or_error, SerializableErrorInfo) else None
            )

            if error:
                status = CloudCodeServerStatus.FAILED
            elif endpoint_or_error:
                status = CloudCodeServerStatus.RUNNING
            else:
                # no endpoint yet means it's still being created
                status = CloudCodeServerStatus.STARTING

            if deployment_name not in heartbeats:
                heartbeats[deployment_name] = []

            heartbeat_error_size_limit = int(
                os.getenv("DAGSTER_CLOUD_CODE_SERVER_HEARTBEAT_ERROR_SIZE_LIMIT", "5000")
            )

            truncated_error = (
                truncate_serialized_error(
                    endpoint_or_error, heartbeat_error_size_limit, max_depth=2
                )
                if isinstance(endpoint_or_error, SerializableErrorInfo)
                else None
            )

            heartbeats[deployment_name].append(
                CloudCodeServerHeartbeat(
                    location_name,
                    server_status=status,
                    error=truncated_error,
                    metadata=metadata,
                )
            )

        return heartbeats

    def get_grpc_endpoints(
        self,
    ) -> dict[DeploymentAndLocation, ServerEndpoint | SerializableErrorInfo]:
        with self._grpc_servers_lock:
            return {
                key: val if isinstance(val, SerializableErrorInfo) else val.server_endpoint
                for key, val in self._grpc_servers.items()
            }

    def _remove_server(self, deployment_name: str, location_name: str):
        self._logger.info(f"Removing server for {deployment_name}:{location_name}")
        existing_standalone_dagster_server_handles = (
            self._get_standalone_dagster_server_handles_for_location(deployment_name, location_name)
        )
        for server_handle in existing_standalone_dagster_server_handles:
            self._graceful_remove_server_handle(server_handle)

        existing_multipex_server_handles = self._get_multipex_server_handles_for_location(
            deployment_name, location_name
        )
        for server_handle in existing_multipex_server_handles:
            self._graceful_remove_server_handle(server_handle)

    async def _wait_for_dagster_server_process(
        self,
        client: DagsterGrpcClient,
        timeout,
        additional_check: Callable[[], None] | None = None,
        get_timeout_debug_info: Callable[[], Any] | None = None,
    ) -> None:
        await self._wait_for_server_process(
            client, timeout, additional_check, get_timeout_debug_info=get_timeout_debug_info
        )
        # Call a method that raises an exception if there was an error importing the code
        await self.gen_list_repositories_response(client)

    async def _wait_for_server_process(
        self,
        client: DagsterGrpcClient | MultiPexGrpcClient,
        timeout,
        additional_check: Callable[[], None] | None = None,
        additional_check_interval: int = 5,
        get_timeout_debug_info: Callable[[], Any] | None = None,
    ) -> None:
        start_time = time.time()

        last_error = None

        last_additional_check_time = None

        # Many servers are awaited concurrently on one event loop, and a ping to a server whose
        # network is not up yet blocks until it times out, so keep the blocking calls off the loop.
        while True:
            try:
                await asyncio.to_thread(client.ping, "")
                break
            except Exception:
                last_error = serializable_error_info_from_exc_info(sys.exc_info())

            if time.time() - start_time > timeout:
                timeout_debug_info = ""
                if get_timeout_debug_info:
                    try:
                        timeout_debug_info = await asyncio.to_thread(get_timeout_debug_info)
                    except Exception:
                        self._logger.exception("Failure fetching debug info after a timeout")

                raise Exception(
                    f"Timed out after waiting {timeout}s for server"
                    f" {client.host}:{client.port or client.socket}."
                    + (f"\n\n{timeout_debug_info}" if timeout_debug_info else "")
                    + f"\n\nMost recent connection error: {last_error}"
                )

            await asyncio.sleep(1)

            if additional_check and (
                not last_additional_check_time
                or time.time() - last_additional_check_time > additional_check_interval
            ):
                last_additional_check_time = time.time()
                await asyncio.to_thread(additional_check)

    def upload_job_snapshot(
        self,
        deployment_name: str,
        job_selector: JobSelector,
        server: DagsterCloudGrpcServer,
    ):
        with tempfile.TemporaryDirectory() as temp_dir:
            client = server.server_endpoint.create_client()
            location_origin = self._get_code_location_origin(job_selector.location_name)
            response = client.external_job(
                RemoteRepositoryOrigin(location_origin, job_selector.repository_name),
                job_selector.job_name,
                timeout=int(os.getenv("DAGSTER_CLOUD_EXTERNAL_JOB_GRPC_TIMEOUT", "180")),
            )
            if not response.serialized_job_data:
                error = (
                    deserialize_value(response.serialized_error, SerializableErrorInfo)
                    if response.serialized_error
                    else "no captured error"
                )
                raise Exception(f"Error fetching job data in code server:\n{error}")

            dst = os.path.join(temp_dir, "job.tmp")
            with open(dst, "wb") as f:
                f.write(zlib.compress(response.serialized_job_data.encode("utf-8")))

            with open(dst, "rb") as f:
                resp = self._instance.requests_managed_retries_session.put(
                    self._instance.dagster_cloud_upload_job_snap_url,
                    headers=self._instance.headers_for_deployment(deployment_name),
                    data={},
                    files={"job.tmp": f},
                    timeout=self._instance.dagster_cloud_api_timeout,
                    proxies=self._instance.dagster_cloud_api_proxies,
                )
                raise_http_error(resp)
                self._logger.info(
                    "Successfully uploaded job snapshot for"
                    f" {job_selector.job_name}@{job_selector.repository_name} ({os.path.getsize(dst)} bytes)"
                )
                return response

    def upload_job_snap_direct(
        self,
        deployment_name: str,
        job_selector: JobSelector,
        server: DagsterCloudGrpcServer,
    ):
        client = server.server_endpoint.create_client()
        location_origin = self._get_code_location_origin(job_selector.location_name)
        response = client.external_job(
            RemoteRepositoryOrigin(location_origin, job_selector.repository_name),
            job_selector.job_name,
        )
        if not response.serialized_job_data:
            error = (
                deserialize_value(response.serialized_error, SerializableErrorInfo)
                if response.serialized_error
                else "no captured error"
            )
            raise Exception(f"Error fetching job data in code server:\n{error}")

        job_snapshot = extract_serialized_job_snap_from_serialized_job_data_snap(
            response.serialized_job_data
        )
        return self._ensure_snapshot_uploaded(
            deployment_name,
            SnapshotType.JOB,
            job_snapshot,
        )
