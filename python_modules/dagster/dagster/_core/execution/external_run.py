"""Steps that start work in an external engine and suspend until it finishes.

The framework records each launch as an ``EXTERNAL_RUN_LAUNCHED`` event carrying the
connection's :py:class:`ExternalRunLaunchHandle` and the assets and partitions the work covers, and each
result a step reads as an ``EXTERNAL_RUN_RESULT_FETCHED`` event. The host polls every launch that
has no fetched result and whose step has not ended. The step itself suspends through
``set_suspend_on_exit`` and, once resumed, reads the launch events back to find the work it started.
"""

import itertools
from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING

from dagster._core.definitions.asset_key import AssetKey
from dagster._core.definitions.events import Failure
from dagster._core.definitions.external_run_connection import (
    external_run_connection_from,
    provides_external_run_connection,
)
from dagster._core.definitions.external_run_status import ExternalRunState, ExternalRunStatus
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle
from dagster._core.events import DagsterEvent, DagsterEventType, ExternalRunLaunchedData
from dagster._core.execution.retries import runs_continued_from_failure
from dagster._core.storage.dagster_run import DagsterRun, DagsterRunStatus
from dagster._core.storage.tags import EXTERNAL_WORK_LAUNCHED, EXTERNAL_WORK_TAG
from dagster._record import copy

if TYPE_CHECKING:
    from dagster._core.definitions.partitions.partition_key_range import PartitionKeyRange
    from dagster._core.definitions.result import MaterializeResult
    from dagster._core.execution.context.asset_execution_context import AssetExecutionContext
    from dagster._core.execution.context.op_execution_context import OpExecutionContext
    from dagster._core.instance import DagsterInstance


def launch_external_run(
    context: "OpExecutionContext | AssetExecutionContext",
    connection: object,
    *,
    asset_keys: Sequence[AssetKey] = (),
    idempotency_key: str | None = None,
) -> ExternalRunLaunchHandle:
    """Start work in an external engine and record it in the run's event log.

    Launches the work through the engine's connection and writes an ``EXTERNAL_RUN_LAUNCHED``
    event for the current step carrying the handle and, for each of ``asset_keys``, the
    partition range this run covers (none for an unpartitioned asset). Does not suspend the
    step; pair it with ``context.get_step_execution_context().set_suspend_on_exit()``, or use
    :py:func:`materialize_externally`, which does both.

    The host polls the run through one of the step's resources: ``connection`` itself when it is
    one, otherwise the one step resource that provides a connection. With neither, this raises
    ``Failure`` before launching, since nothing could poll the run later. It also raises
    ``Failure`` before launching when the instance says the run can't suspend.

    Args:
        context: The step's context.
        connection: A resource from an integration that supports external runs, or the
            connection to the engine that such a resource provides.
        asset_keys: The assets the external run materializes; empty for an op that owns none.
        idempotency_key: Passed to the engine; defaults to the run id, step key, retry number,
            and how many launches this attempt has already recorded. An attempt that starts over
            after crashing finds the work already started, while a second launch in the same
            attempt, or a retry after a failure, starts new work.
    """
    engine = external_run_connection_from(connection)
    resource_key = _polling_resource_key(context, connection)
    step_context = context.get_step_execution_context()
    step_key = step_context.step.key
    if not step_context.can_suspend_run:
        # Checked before launching, so a run that could never resume leaves no work running.
        raise Failure(
            "This run can't suspend while external work runs, so the step did not start it. In"
            " Dagster+, the organization must have suspended runs enabled, and every agent serving"
            " the run must support them. In open-source Dagster, set suspended_runs.enabled in"
            " dagster.yaml; nothing there resumes a suspended run on its own yet."
        )
    # computed before launching, so an error here cannot leave started work with no record of it
    partition_ranges_by_asset_key = {key: _partition_ranges(context, key) for key in asset_keys}
    if context.run.tags.get(EXTERNAL_WORK_TAG) != EXTERNAL_WORK_LAUNCHED:
        # before launching, so recorded work is tagged even if the step stops right after the record
        _tag_run_with_external_work(context)
    handle = engine.launch(
        context,
        idempotency_key=idempotency_key or _default_idempotency_key(context, step_key),
    )
    launched = ExternalRunLaunchedData(
        handle=handle,
        resource_key=resource_key,
        partition_ranges_by_asset_key=partition_ranges_by_asset_key,
    )
    context.instance.report_dagster_event(
        DagsterEvent.external_run_launched(context.job_name, step_key, launched),
        context.run_id,
    )
    # again, in case the host checked the run before the record, as after a forced termination
    _tag_run_with_external_work(context, after_record=True)
    return handle


def latest_external_run(
    context: "OpExecutionContext | AssetExecutionContext",
    connection: object,
    *,
    asset_key: AssetKey | None = None,
) -> ExternalRunLaunchedData | None:
    """The most recent external run this step launched for this run through the same resource as
    ``connection``, or None.

    With ``asset_key``, only launches that cover that asset count. A resumed or retried step calls
    this to find the work it started before, and a re-execution from failure that has not launched
    yet also looks in its parent runs. Work from an earlier attempt or a parent run that has not
    failed is reattached: recorded again for this attempt, so the host polls it, and returned. If
    that work failed, this returns None, so the step launches new work.

    Args:
        context: The step's context.
        connection: The connection, or a resource that provides one, as passed to
            :py:func:`launch_external_run`. It also checks the status of work found in a parent
            run.
        asset_key: Only consider launches that cover this asset.
    """
    step_key = context.get_step_execution_context().step.key
    resource_key = _polling_resource_key(context, connection)
    launched = _latest_launch_in_run(
        context.instance,
        context.run_id,
        step_key=step_key,
        resource_key=resource_key,
        asset_key=asset_key,
    )
    if launched is not None:
        if launched.handle.retry_number < context.retry_number:
            # An earlier attempt launched this, and the host stopped polling it when that attempt
            # ended in a retry: work that has not failed is recorded again for this attempt.
            status = _poll_or_running(context, connection, launched.handle)
            if status.state == ExternalRunState.FAILED:
                return None
            return _record_reattach(context, step_key, launched, "an earlier attempt")
        return launched
    return _reattach_from_parent_runs(
        context, connection, step_key=step_key, resource_key=resource_key, asset_key=asset_key
    )


def materialize_externally(
    context: "AssetExecutionContext",
    connection: object,
    asset_key: AssetKey | None = None,
) -> Iterator["MaterializeResult"]:
    """Materialize an asset through work in an external engine, suspending the run meanwhile.

    ``yield from`` this in the step that owns the asset. On the first attempt it launches the
    work, records it, marks the step to suspend, and yields nothing; the run suspends once
    nothing else can run. On the resumed attempt it finds the launch in the run's event log and
    yields the engine's result, or, if the work is still running because the run was resumed for
    another step, marks the step to suspend again. A retry after the work failed launches it again.

    Args:
        context: The step's context.
        connection: A resource from an integration that supports external runs, or the
            connection to the engine that such a resource provides.
        asset_key: The asset being materialized; defaults to the context's asset key.

    Examples:
        .. code-block:: python

            @dg.asset(required_resource_keys={"prefect"})
            def orders_summary(context: dg.AssetExecutionContext):
                yield from materialize_externally(context, context.resources.prefect)
    """
    engine = external_run_connection_from(connection)
    key = asset_key if asset_key is not None else context.asset_key
    step_context = context.get_step_execution_context()
    output_name = context.assets_def.get_output_name_for_asset_key(key)
    if step_context.was_output_produced_before_suspending(output_name):
        # An earlier attempt reported this asset; the run was resumed for the step's other work.
        return

    previous = latest_external_run(context, connection, asset_key=key)
    status = _poll_or_running(context, engine, previous.handle) if previous is not None else None
    if (
        previous is None
        or status is None
        or (status.state == ExternalRunState.FAILED and previous.reattached)
    ):
        # Nothing launched yet, or work that an earlier attempt or run started has failed:
        # launch it again rather than fail this attempt on it.
        if previous is not None:
            # so the host stops polling the failed work, which the new launch replaces
            context.instance.report_dagster_event(
                DagsterEvent.external_run_result_fetched(
                    context.job_name,
                    step_context.step.key,
                    previous.handle,
                    f"External run {previous.handle.external_run_id} from"
                    f" {previous.handle.engine_name} failed; launching new work in its place.",
                ),
                context.run_id,
            )
        launch_external_run(
            context,
            connection,
            asset_keys=[key],
            idempotency_key=_idempotency_key(
                context, step_context.step.key, key.to_python_identifier()
            ),
        )
        step_context.set_suspend_on_exit()
        return

    if status.is_terminal:
        result = fetch_external_run_result(context, connection, previous.handle)
        # A result may leave the key off; a step that owns several assets needs it.
        yield result if result.asset_key is not None else result._replace(asset_key=key)
        return
    # Resumed for another step's work: suspend again until this work is done too. The launch is
    # already recorded, so there is nothing new to write.
    context.log.info(f"External run {previous.handle.external_run_id} is still running; suspending")
    step_context.set_suspend_on_exit()


def fetch_external_run_result(
    context: "OpExecutionContext | AssetExecutionContext",
    connection: object,
    handle: ExternalRunLaunchHandle,
) -> "MaterializeResult":
    """Read a finished external run's result and record that the step has it.

    The ``EXTERNAL_RUN_RESULT_FETCHED`` event tells the host to stop polling this external run.
    Raises ``Failure`` if the external run failed, as the connection's ``fetch_result`` does.
    """
    result = external_run_connection_from(connection).fetch_result(context, handle)
    step_key = context.get_step_execution_context().step.key
    context.instance.report_dagster_event(
        DagsterEvent.external_run_result_fetched(context.job_name, step_key, handle),
        context.run_id,
    )
    return result


def external_runs_launched_by_step(
    context: "OpExecutionContext | AssetExecutionContext", step_key: str
) -> Sequence[ExternalRunLaunchedData]:
    """Every external run this step launched earlier in the same run, oldest first.

    A step that resumes after suspending reads these to find the work it started instead of
    starting it again. The latest entry for a given asset is the one to poll or fetch.
    """
    return _launches_in_run(context.instance, context.run_id, step_key)


def _launches_in_run(
    instance: "DagsterInstance", run_id: str, step_key: str
) -> Sequence[ExternalRunLaunchedData]:
    # imported here, since plan.state loads the instance module at import time
    from dagster._core.execution.plan.state import _all_logs_by_page

    return [
        entry.get_dagster_event().external_run_launched_data
        for entry in _all_logs_by_page(
            instance, run_id, of_type={DagsterEventType.EXTERNAL_RUN_LAUNCHED}
        )
        if entry.step_key == step_key
    ]


def _latest_launch_in_run(
    instance: "DagsterInstance",
    run_id: str,
    *,
    step_key: str,
    resource_key: str,
    asset_key: AssetKey | None,
) -> ExternalRunLaunchedData | None:
    for launched in reversed(_launches_in_run(instance, run_id, step_key)):
        if launched.resource_key != resource_key:
            continue
        if asset_key is None or asset_key in launched.partition_ranges_by_asset_key:
            return launched
    return None


def _reattach_from_parent_runs(
    context: "OpExecutionContext | AssetExecutionContext",
    connection: object,
    *,
    step_key: str,
    resource_key: str,
    asset_key: AssetKey | None,
) -> ExternalRunLaunchedData | None:
    """The step's latest launch in the parent runs of a re-execution from failure, recorded in
    this run, or None if there is none or its work failed.
    """
    parents = itertools.islice(
        runs_continued_from_failure(context.instance, context.dagster_run), 1, None
    )
    # work a stopped run recorded, which the host cancels, so it's not taken over from an older run
    cancelled: set[tuple[str, str]] = set()
    for parent in parents:
        launched = _latest_launch_in_run(
            context.instance,
            parent.run_id,
            step_key=step_key,
            resource_key=resource_key,
            asset_key=asset_key,
        )
        if launched is None:
            continue
        key = (launched.handle.engine_name, launched.handle.external_run_id)
        # The host leaves work whose result the stopped run fetched, so that work is reused.
        if run_was_stopped(context.instance, parent) and not _result_fetched_after_last_launch(
            context.instance, parent.run_id, step_key, launched.handle
        ):
            cancelled.add(key)
            continue
        if key in cancelled:
            return None
        status = _poll_or_running(context, connection, launched.handle)
        if status.state == ExternalRunState.FAILED:
            return None
        return _record_reattach(context, step_key, launched, f"run {parent.run_id}")
    return None


def _result_fetched_after_last_launch(
    instance: "DagsterInstance", run_id: str, step_key: str, handle: ExternalRunLaunchHandle
) -> bool:
    """Whether the step's last record of this external run is a fetched result. The host reads the
    log in the same order, so a launch recorded after a fetch leaves the work for it to cancel.
    """
    # imported here, since plan.state loads the instance module at import time
    from dagster._core.execution.plan.state import _all_logs_by_page

    fetched = False
    for entry in _all_logs_by_page(
        instance,
        run_id,
        of_type={
            DagsterEventType.EXTERNAL_RUN_LAUNCHED,
            DagsterEventType.EXTERNAL_RUN_RESULT_FETCHED,
        },
    ):
        if entry.step_key != step_key:
            continue
        event = entry.get_dagster_event()
        if event.is_external_run_launched:
            if event.external_run_launched_data.handle.external_run_id == handle.external_run_id:
                fetched = False
        elif (
            event.external_run_result_fetched_data.handle.external_run_id == handle.external_run_id
        ):
            fetched = True
    return fetched


def run_was_stopped(instance: "DagsterInstance", run: DagsterRun) -> bool:
    """Whether an ended run was stopped: canceled, or failed after a stop request
    (``RUN_CANCELING``), as when it passes its maximum runtime. The host cancels a stopped run's
    external work that has no fetched result, so a re-execution doesn't take that work over.
    """
    if run.status == DagsterRunStatus.CANCELED:
        return True
    return run.status == DagsterRunStatus.FAILURE and bool(
        instance.get_records_for_run(
            run.run_id, of_type=DagsterEventType.RUN_CANCELING, limit=1
        ).records
    )


def _partition_ranges(
    context: "OpExecutionContext | AssetExecutionContext", asset_key: AssetKey
) -> Sequence["PartitionKeyRange"]:
    """The partition range this run covers for ``asset_key``; none for an unpartitioned asset."""
    asset_graph = context.job_def.asset_layer.asset_graph
    if not asset_graph.has(asset_key) or asset_graph.get(asset_key).partitions_def is None:
        return []
    if context.has_partition_key or context.has_partition_key_range:
        return [context.partition_key_range]
    return []


def _poll_or_running(
    context: "OpExecutionContext | AssetExecutionContext",
    connection: object,
    handle: ExternalRunLaunchHandle,
) -> ExternalRunStatus:
    """The work's status, or RUNNING if the poll raised, as the host treats a poll that raises:
    the step suspends again rather than failing on what may be a passing engine error.
    """
    try:
        return external_run_connection_from(connection).poll(handle)
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
        context.log.warning(
            f"Could not check external run {handle.external_run_id} ({error}); treating it as"
            " still running"
        )
        return ExternalRunStatus(state=ExternalRunState.RUNNING, message=error)


def _record_reattach(
    context: "OpExecutionContext | AssetExecutionContext",
    step_key: str,
    launched: ExternalRunLaunchedData,
    launched_by: str,
) -> ExternalRunLaunchedData:
    # The current retry number, so this work counts as launched by this attempt: if it fails, a
    # step retry launches it again.
    handle = copy(launched.handle, retry_number=context.retry_number)
    reattached = ExternalRunLaunchedData(
        handle=handle,
        resource_key=launched.resource_key,
        partition_ranges_by_asset_key=launched.partition_ranges_by_asset_key,
        reattached=True,
    )
    if context.run.tags.get(EXTERNAL_WORK_TAG) != EXTERNAL_WORK_LAUNCHED:
        _tag_run_with_external_work(context)
    context.instance.report_dagster_event(
        DagsterEvent.external_run_launched(
            context.job_name,
            step_key,
            reattached,
            f"Reattached to external run {handle.external_run_id} via {handle.engine_name},"
            f" launched by {launched_by}.",
        ),
        context.run_id,
    )
    _tag_run_with_external_work(context, after_record=True)
    return reattached


def _tag_run_with_external_work(
    context: "OpExecutionContext | AssetExecutionContext", *, after_record: bool = False
) -> None:
    """Tag the run as having external work, so that once the run ends the host can find the work to
    cancel if the run was stopped.

    A step writes it before recording the work and again after, so recorded work is never left
    untagged, and a host check between the two can't tag the run ``cancel_checked`` before the
    record.
    """
    try:
        context.instance.add_run_tags(context.run_id, {EXTERNAL_WORK_TAG: EXTERNAL_WORK_LAUNCHED})
    except Exception as e:
        if not after_record:
            raise
        # The tag written before the record stands, and failing the step would leave its work
        # running.
        context.log.warning(
            f"Could not tag the run after recording its external work: {type(e).__name__}: {e}"
        )


def _default_idempotency_key(
    context: "OpExecutionContext | AssetExecutionContext", step_key: str
) -> str:
    key = _idempotency_key(context, step_key)
    earlier = [
        launched
        for launched in external_runs_launched_by_step(context, step_key)
        if launched.handle.retry_number == context.retry_number
    ]
    # Counted from recorded launches, so an attempt that crashed before recording gets its key back.
    return f"{key}:launch-{len(earlier)}" if earlier else key


def _idempotency_key(context: "OpExecutionContext | AssetExecutionContext", *parts: str) -> str:
    key = ":".join([context.run_id, *parts])
    # A retry must not get the failed run back from the engine.
    return f"{key}:retry-{context.retry_number}" if context.retry_number else key


def _polling_resource_key(
    context: "OpExecutionContext | AssetExecutionContext", connection: object
) -> str:
    """The key of the step resource the host will poll this external run through."""
    resources = getattr(context.resources, "_asdict", dict)()
    for key, value in resources.items():
        if value is connection:
            return key
    providers = [key for key, value in resources.items() if provides_external_run_connection(value)]
    if len(providers) != 1:
        raise Failure(
            "launch_external_run needs a resource the host can poll the external run through:"
            " pass one of the step's resources, or a connection when exactly one of the step's"
            f" resources provides one. The step has {len(providers)} such resources."
        )
    [key] = providers
    engine = external_run_connection_from(connection).engine_name
    provider_engine = external_run_connection_from(resources[key]).engine_name
    if provider_engine != engine:
        raise Failure(
            f"launch_external_run would record this {engine} launch under resource {key!r}, whose"
            f" connection is for {provider_engine}, so the host could not poll it. Pass a"
            f" resource for {engine} instead."
        )
    return key


def cancel_outcome_messages(outcomes: Sequence[tuple[str, str | None]]) -> Sequence[str]:
    """The run-log messages for cancels, from each external run's description and why its cancel
    failed, or None if the engine accepted it. External runs that failed for the same reason share
    it.
    """
    accepted = [described for described, reason in outcomes if reason is None]
    failed: dict[str, list[str]] = {}
    for described, reason in outcomes:
        if reason is not None:
            failed.setdefault(reason, []).append(described)
    messages = []
    if accepted:
        messages.append(f"Cancel accepted for external run(s) {', '.join(accepted)}.")
    if failed:
        reasons = "; ".join(f"{', '.join(runs)} ({reason})" for reason, runs in failed.items())
        messages.append(f"Could not cancel external run(s) {reasons}.")
    return messages
