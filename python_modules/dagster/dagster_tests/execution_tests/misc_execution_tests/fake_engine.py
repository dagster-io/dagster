"""A stand-in for an external execution engine, for tests of step suspension alone.

State lives in one JSON file per external run under a directory named by ``STATE_DIR_ENV_VAR``,
so step subprocesses and the test process see the same engine. ``suspending_asset`` builds a step
that starts work in the engine and suspends; a resumed attempt reports the engine's state. The
external run is identified by run id and step key, so no handle is needed.
"""

import json
import os
import uuid
from pathlib import Path

import dagster as dg

STATE_DIR_ENV_VAR = "SUSPENSION_FAKE_STATE_DIR"
ENGINE_NAME = "fake"


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data: dict) -> None:
    # Whole and renamed, so a poll running at the same time never reads half a file.
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def _path(state_dir: str, external_id: str) -> Path:
    return Path(state_dir) / f"{external_id}.json"


def external_id_for(run_id: str, step_key: str) -> str:
    return f"{run_id}_{step_key}"


def register_external_run(state_dir: str, external_id: str) -> None:
    """Record a run in the fake engine; registering the same id again counts another start."""
    path = _path(state_dir, external_id)
    if path.exists():
        data = _read(path)
        data["starts"] += 1
    else:
        data = {"state": "RUNNING", "starts": 1}
    _write(path, data)


def list_external_runs(state_dir: str) -> dict[str, dict]:
    return {path.stem: _read(path) for path in sorted(Path(state_dir).glob("*.json"))}


def set_state(state_dir: str, external_id: str, state: str, message: str | None = None) -> None:
    path = _path(state_dir, external_id)
    data = _read(path)
    data.update(state=state, message=message)
    _write(path, data)


def complete_all(state_dir: str) -> None:
    for external_id, data in list_external_runs(state_dir).items():
        if data["state"] == "RUNNING":
            set_state(state_dir, external_id, "COMPLETED")


def suspending_asset(spec: dg.AssetSpec, pool: str | None = None) -> dg.AssetsDefinition:
    """An asset whose step starts work in the fake engine and suspends until it finishes.

    First attempt: start the work, mark the step to suspend, return. Resumed attempt: report the
    result, or suspend again if the work is still running because another step resumed the run.
    """

    @dg.multi_asset(name=spec.key.to_python_identifier(), specs=[spec], pool=pool)
    def _step(context: dg.AssetExecutionContext):
        state_dir = os.environ[STATE_DIR_ENV_VAR]
        step_context = context.get_step_execution_context()
        external_id = external_id_for(context.run_id, step_context.step.key)
        path = _path(state_dir, external_id)
        if not path.exists():
            register_external_run(state_dir, external_id)
            context.log.info(f"Started {ENGINE_NAME} run {external_id}; suspending")
            step_context.set_suspend_on_exit()
            return
        data = _read(path)
        if data["state"] == "RUNNING":
            context.log.info(f"{ENGINE_NAME} run {external_id} still running; suspending again")
            step_context.set_suspend_on_exit()
            return
        if data["state"] == "FAILED":
            raise dg.Failure(f"Fake run {external_id} failed: {data.get('message')}")
        yield dg.MaterializeResult(metadata={"external_id": external_id})

    return _step
