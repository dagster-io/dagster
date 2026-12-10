import logging
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle, new_launch_handle
from dagster._core.definitions.metadata import MetadataValue, TextMetadataValue
from dagster._core.events import DagsterEventType, EngineEventData
from dagster._core.execution.retries import runs_continued_from_failure
from dagster._core.storage.dagster_run import DagsterRun
from dagster._serdes import deserialize_value, serialize_value

if TYPE_CHECKING:
    from dagster._core.execution.context.asset_execution_context import AssetExecutionContext
    from dagster._core.execution.context.op_execution_context import OpExecutionContext
    from dagster._core.instance import DagsterInstance

_logger = logging.getLogger(__name__)

PIPES_LAUNCH_HANDLE_METADATA_KEY = "dagster_pipes/launch_handle"
EXTERNAL_RUN_URL_METADATA_KEY = "external run url"


def record_external_launch(
    context: "OpExecutionContext | AssetExecutionContext",
    *,
    engine_name: str,
    external_run_id: str,
    external_run_url: str | None = None,
    extras: Mapping[str, Any] | None = None,
) -> ExternalRunLaunchHandle:
    """Persist a :py:class:`ExternalRunLaunchHandle` for the current step as an engine event.

    Call immediately after starting the external run, before polling it.
    """
    handle = new_launch_handle(
        context,
        engine_name=engine_name,
        external_run_id=external_run_id,
        external_run_url=external_run_url,
        extras=extras,
    )
    _report_handle_event(
        context, handle, f"[pipes] Launched external run {external_run_id} via {engine_name}."
    )
    return handle


def record_external_reattach(
    context: "OpExecutionContext | AssetExecutionContext",
    handle: ExternalRunLaunchHandle,
) -> ExternalRunLaunchHandle:
    """Persist a reattachment to a previously launched external run.

    Re-emits the handle (with the current retry number) so the freshest handle lives in
    the current run's event log, and the launch → reattach chain is auditable.
    """
    updated = ExternalRunLaunchHandle(
        engine_name=handle.engine_name,
        external_run_id=handle.external_run_id,
        step_key=context.get_step_execution_context().step.key,
        retry_number=context.retry_number,
        launched_at=handle.launched_at,
        external_run_url=handle.external_run_url,
        extras=handle.extras,
    )
    _report_handle_event(
        context,
        updated,
        f"[pipes] Reattached to in-progress external run {handle.external_run_id} via"
        f" {handle.engine_name}.",
    )
    return updated


def _report_handle_event(
    context: "OpExecutionContext | AssetExecutionContext",
    handle: ExternalRunLaunchHandle,
    message: str,
) -> None:
    metadata: dict[str, MetadataValue] = {
        PIPES_LAUNCH_HANDLE_METADATA_KEY: MetadataValue.text(serialize_value(handle))
    }
    if handle.external_run_url:
        metadata[EXTERNAL_RUN_URL_METADATA_KEY] = MetadataValue.url(handle.external_run_url)
    context.instance.report_engine_event(
        message,
        dagster_run=context.dagster_run,
        engine_event_data=EngineEventData(metadata=metadata),
        step_key=handle.step_key,
    )


def find_latest_launch_handle(
    context: "OpExecutionContext | AssetExecutionContext",
    *,
    engine_name: str,
) -> ExternalRunLaunchHandle | None:
    """Find the most recent launch handle recorded by `engine_name` for the current step.

    Searches the current run's event log first (covering step retries and resumed run
    workers), then walks the parent run chain — but only across from-failure retries, so
    that an intentional re-execution (e.g. all steps) launches fresh instead of adopting
    the prior execution's external run.

    Suggested client policy: reattach when the external run is still in progress or
    succeeded; launch fresh when it terminally failed (a retry exists to re-execute) or
    when no handle is found.
    """
    return find_latest_launch_handle_for_run(
        instance=context.instance,
        run=context.dagster_run,
        step_key=context.get_step_execution_context().step.key,
        engine_name=engine_name,
    )


def find_latest_launch_handle_for_run(
    *,
    instance: "DagsterInstance",
    run: DagsterRun,
    step_key: str,
    engine_name: str,
) -> ExternalRunLaunchHandle | None:
    for current in runs_continued_from_failure(instance, run):
        handle = _latest_handle_in_run(instance, current.run_id, step_key, engine_name)
        if handle:
            return handle
    return None


def _latest_handle_in_run(
    instance: "DagsterInstance", run_id: str, step_key: str, engine_name: str
) -> ExternalRunLaunchHandle | None:
    entries = instance.all_logs(run_id, of_type=DagsterEventType.ENGINE_EVENT)
    for entry in reversed(entries):
        if entry.step_key != step_key or entry.dagster_event is None:
            continue
        metadata = entry.dagster_event.engine_event_data.metadata
        value = metadata.get(PIPES_LAUNCH_HANDLE_METADATA_KEY)
        if not isinstance(value, TextMetadataValue) or value.value is None:
            continue
        try:
            handle = deserialize_value(value.value, ExternalRunLaunchHandle)
        except Exception:
            # An unreadable handle (e.g. written by a different dagster version) must
            # not cause the step to fail.
            _logger.warning("Ignoring unreadable launch handle in run %s", run_id, exc_info=True)
            continue

        if handle.step_key == step_key and handle.engine_name == engine_name:
            return handle
    return None
