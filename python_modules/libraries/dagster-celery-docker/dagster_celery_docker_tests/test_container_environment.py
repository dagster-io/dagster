from types import SimpleNamespace

import dagster_celery_docker.executor as executor
import pytest


class _FakeCeleryApp:
    def task(self, **_kwargs):
        return lambda fn: fn


def _run_docker_task(monkeypatch, container_kwargs: dict) -> dict:
    """Run the celery docker task with Dagster and Docker faked out; return the env it used."""
    monkeypatch.setattr(
        executor,
        "unpack_value",
        lambda packed, as_type: SimpleNamespace(
            instance_ref="ref",
            run_id="run-id",
            step_keys_to_execute=["step"],
            get_command_args=lambda: ["dagster", "api", "execute_step"],
        ),
    )
    monkeypatch.setattr(executor, "serialize_value", lambda value: value)
    monkeypatch.setattr(
        executor,
        "DagsterInstance",
        SimpleNamespace(
            from_ref=lambda ref: SimpleNamespace(
                get_run_by_id=lambda run_id: SimpleNamespace(),
                report_engine_event=lambda *args, **kwargs: "engine-event",
            )
        ),
    )
    run_calls = []
    monkeypatch.setattr(
        executor.docker.client,
        "from_env",
        lambda: SimpleNamespace(
            containers=SimpleNamespace(run=lambda *args, **kwargs: run_calls.append(kwargs) or b"")
        ),
    )

    task = executor.create_docker_task(_FakeCeleryApp())
    task(
        SimpleNamespace(request=SimpleNamespace(hostname="worker")),
        {},
        {"image": "busybox", "container_kwargs": container_kwargs},
    )
    assert len(run_calls) == 1
    return run_calls[0]["environment"]


def test_list_environment_value_containing_equals(monkeypatch):
    env = _run_docker_task(
        monkeypatch, {"environment": ["TOKEN=a=b", "URL=postgres://u@h/db?sslmode=require"]}
    )
    assert env == {"TOKEN": "a=b", "URL": "postgres://u@h/db?sslmode=require"}


def test_dict_environment(monkeypatch):
    env = _run_docker_task(monkeypatch, {"environment": {"TOKEN": "a=b"}})
    assert env == {"TOKEN": "a=b"}


@pytest.mark.parametrize("value", ["", "plain"])
def test_list_environment_simple_values(monkeypatch, value):
    env = _run_docker_task(monkeypatch, {"environment": [f"KEY={value}"]})
    assert env == {"KEY": value}
