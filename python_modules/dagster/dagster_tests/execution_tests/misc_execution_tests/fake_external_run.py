"""The fake engine from ``fake_engine`` behind an external-run connection, and a resource that
consumes the connection, for tests of the framework helpers and the poll RPC.
"""

import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import dagster as dg
from dagster._core.definitions.external_run_connection import ExternalRunConnection
from dagster._core.definitions.external_run_status import ExternalRunState, ExternalRunStatus
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle
from dagster._core.execution.external_run import materialize_externally

from dagster_tests.execution_tests.misc_execution_tests.fake_engine import (
    _read,
    _write,
    list_external_runs as list_external_runs,
    register_external_run as register_external_run,
    set_state as set_state,
)


def external_id_for_key(idempotency_key: str) -> str:
    return idempotency_key.replace(":", "_")


class FakeConnection(ExternalRunConnection):
    engine_name = "fake"

    def __init__(self, state_dir: str):
        self.state_dir = state_dir

    def _path(self, external_id: str) -> Path:
        return Path(self.state_dir) / f"{external_id}.json"

    def launch(self, context, *, idempotency_key: str) -> ExternalRunLaunchHandle:
        external_id = external_id_for_key(idempotency_key)
        register_external_run(self.state_dir, external_id)
        return self.launch_handle(
            context, external_run_id=external_id, external_run_url=f"http://fake/{external_id}"
        )

    def poll(self, handle: ExternalRunLaunchHandle) -> ExternalRunStatus:
        data = _read(self._path(handle.external_run_id))
        return ExternalRunStatus(state=ExternalRunState(data["state"]), message=data.get("message"))

    def fetch_result(self, context, handle: ExternalRunLaunchHandle) -> dg.MaterializeResult:
        data = _read(self._path(handle.external_run_id))
        if data["state"] == "RUNNING":
            raise dg.DagsterInvariantViolationError(
                f"fetch_result called on {handle.external_run_id} while it is still running"
            )
        if data["state"] == "FAILED":
            raise dg.Failure(f"Fake run {handle.external_run_id} failed: {data.get('message')}")
        return dg.MaterializeResult(metadata={"external_id": handle.external_run_id})

    def cancel(self, handle: ExternalRunLaunchHandle) -> None:
        path = self._path(handle.external_run_id)
        data = _read(path)
        data.update(state="FAILED", message="canceled")
        _write(path, data)


class SlowFakeConnection(FakeConnection):
    engine_name = "slow"

    def __init__(self, state_dir: str, poll_seconds: float):
        super().__init__(state_dir)
        self.poll_seconds = poll_seconds

    def poll(self, handle: ExternalRunLaunchHandle) -> ExternalRunStatus:
        time.sleep(self.poll_seconds)
        return super().poll(handle)

    def cancel(self, handle: ExternalRunLaunchHandle) -> None:
        time.sleep(self.poll_seconds)
        super().cancel(handle)


class BrokenFakeConnection(FakeConnection):
    engine_name = "broken"

    def poll(self, handle: ExternalRunLaunchHandle) -> ExternalRunStatus:
        raise RuntimeError("engine unreachable")

    def cancel(self, handle: ExternalRunLaunchHandle) -> None:
        raise RuntimeError("engine unreachable")


class AnsweringFakeConnection(FakeConnection):
    """Returns the engine's response from cancel, as a client that passes it through does."""

    def cancel(self, handle: ExternalRunLaunchHandle) -> Any:
        super().cancel(handle)
        return {"external_run_id": handle.external_run_id, "state": "CANCELLING"}


class FlakyFakeConnection(FakeConnection):
    """Polls raise while ``set_poll_raises`` has switched them on, once any polls it allowed
    first have been used.
    """

    def poll(self, handle: ExternalRunLaunchHandle) -> ExternalRunStatus:
        path = _poll_raises_path(self.state_dir)
        if path.exists():
            allowed = int(path.read_text() or 0)
            if allowed == 0:
                raise RuntimeError("engine briefly unreachable")
            path.write_text(str(allowed - 1))
        return super().poll(handle)


def _poll_raises_path(state_dir: str) -> Path:
    return Path(state_dir) / "poll_raises"


def set_poll_raises(state_dir: str, raises: bool, *, after: int = 0) -> None:
    """Make polls raise, after ``after`` more polls that succeed, or stop them raising."""
    if raises:
        _poll_raises_path(state_dir).write_text(str(after))
    else:
        _poll_raises_path(state_dir).unlink(missing_ok=True)


class FakeEngineResource(dg.ConfigurableResource):
    """A resource that consumes a connection to the fake engine, as an integration's resource
    would consume its engine's connection.
    """

    state_dir: str
    # "fake", "slow" (each poll and cancel takes poll_seconds), "broken" (every poll raises), "flaky"
    # (polls raise while set_poll_raises is on), or "answers" (cancel returns the engine's response)
    behavior: str = "fake"
    poll_seconds: float = 5.0

    def get_external_run_connection(self) -> FakeConnection:
        if self.behavior == "slow":
            return SlowFakeConnection(self.state_dir, self.poll_seconds)
        if self.behavior == "broken":
            return BrokenFakeConnection(self.state_dir)
        if self.behavior == "flaky":
            return FlakyFakeConnection(self.state_dir)
        if self.behavior == "answers":
            return AnsweringFakeConnection(self.state_dir)
        return FakeConnection(self.state_dir)


def external_asset(resource_key: str, spec: dg.AssetSpec) -> dg.AssetsDefinition:
    """A single-asset step materialized through the fake engine resource at ``resource_key``."""
    return external_assets(resource_key, spec.key.to_python_identifier(), [spec])


def external_assets(
    resource_key: str, name: str, specs: Sequence[dg.AssetSpec]
) -> dg.AssetsDefinition:
    """A step that materializes each of its assets through its own external run on the fake
    engine resource at ``resource_key``, using the framework helper for each.
    """

    @dg.multi_asset(name=name, specs=specs, required_resource_keys={resource_key})
    def _step(context: dg.AssetExecutionContext):
        resource = getattr(context.resources, resource_key)
        for spec in specs:
            yield from materialize_externally(context, resource, spec.key)

    return _step
