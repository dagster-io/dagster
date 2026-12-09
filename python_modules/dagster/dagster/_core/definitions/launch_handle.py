import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from dagster._record import record
from dagster._serdes import whitelist_for_serdes

if TYPE_CHECKING:
    from dagster._core.execution.context.asset_execution_context import AssetExecutionContext
    from dagster._core.execution.context.op_execution_context import OpExecutionContext


@whitelist_for_serdes
@record
class ExternalRunLaunchHandle:
    """Durable record of an external run launched by a step.

    Written to the event log at launch so that a later execution of the same step (a resumed
    run worker, a step retry, or a re-execution of the run from failure) can find the external
    run and reattach to it instead of launching a duplicate.
    """

    engine_name: str
    external_run_id: str
    step_key: str
    retry_number: int
    launched_at: float
    external_run_url: str | None = None
    extras: Mapping[str, Any] = {}


def new_launch_handle(
    context: "OpExecutionContext | AssetExecutionContext",
    *,
    engine_name: str,
    external_run_id: str,
    external_run_url: str | None = None,
    extras: Mapping[str, Any] | None = None,
) -> ExternalRunLaunchHandle:
    """The handle for external work the current step just started.

    A directly invoked context (``build_asset_context``), as in a client's unit tests, has no
    step behind it; the handle then records an empty step key and attempt 0.
    """
    # imported here: the execution context modules import this one through the events module
    from dagster._core.execution.context.invocation import BaseDirectExecutionContext

    if isinstance(context, BaseDirectExecutionContext):
        step_key, retry_number = "", 0
    else:
        step_key = context.get_step_execution_context().step.key
        retry_number = context.retry_number
    return ExternalRunLaunchHandle(
        engine_name=engine_name,
        external_run_id=external_run_id,
        step_key=step_key,
        retry_number=retry_number,
        launched_at=time.time(),
        external_run_url=external_run_url,
        extras=dict(extras) if extras else {},
    )
