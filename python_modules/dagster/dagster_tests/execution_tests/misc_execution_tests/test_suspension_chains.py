"""Chained suspensions on every executor: a resumed run leaves its finished steps alone."""

import os
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import dagster as dg
import dagster._check as check
import pytest
from dagster._core.definitions.reconstruct import ReconstructableJob
from dagster._core.events import DagsterEventType
from dagster._core.execution.api import execute_run_iterator
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.execution.stats import SUSPENDED_MARKER
from dagster._core.storage.dagster_run import DagsterRunStatus
from dagster._core.test_utils import environ

from dagster_tests.execution_tests.engine_tests.test_step_delegating_executor import TestStepHandler
from dagster_tests.execution_tests.misc_execution_tests import suspension_chain_jobs
from dagster_tests.execution_tests.misc_execution_tests.fake_engine import (
    STATE_DIR_ENV_VAR,
    complete_all,
    list_external_runs,
    set_state,
)
from dagster_tests.execution_tests.misc_execution_tests.suspension_chain_jobs import EXECUTORS


@pytest.fixture(params=sorted(EXECUTORS))
def executor(request) -> str:
    return request.param


@pytest.fixture
def state_dir() -> Iterator[str]:
    TestStepHandler.reset()
    with tempfile.TemporaryDirectory() as d, environ({STATE_DIR_ENV_VAR: d}):
        yield d
    TestStepHandler.wait_for_processes()


def _job(shape: str, executor: str) -> ReconstructableJob:
    return dg.build_reconstructable_job(
        suspension_chain_jobs.__name__,
        "make_chain_job",
        reconstructable_kwargs={"shape": shape, "executor": executor},
    )


def _run(instance: dg.DagsterInstance, run_id: str) -> dg.DagsterRun:
    return check.not_none(instance.get_run_by_id(run_id))


def _events(instance: dg.DagsterInstance, run_id: str) -> list[dg.DagsterEvent]:
    return [entry.dagster_event for entry in instance.all_logs(run_id) if entry.dagster_event]


def _materialized(instance: dg.DagsterInstance, run_id: str) -> list[str]:
    return [
        check.not_none(e.asset_key).to_user_string()
        for e in _events(instance, run_id)
        if e.is_step_materialization
    ]


def _state_dir() -> str:
    return os.environ[STATE_DIR_ENV_VAR]


def _assert_suspended(instance: dg.DagsterInstance, run_id: str, waiting_on: set[str]) -> None:
    run = _run(instance, run_id)
    assert run.status == DagsterRunStatus.SUSPENDED
    # External ids are "<run id>_<step key>" (see fake_engine.suspending_asset).
    running = {
        external_id.split("_", 1)[1]
        for external_id, data in list_external_runs(_state_dir()).items()
        if data["state"] == "RUNNING"
    }
    assert running == waiting_on


def _complete(run_id: str, step_key: str) -> None:
    set_state(_state_dir(), f"{run_id}_{step_key}", "COMPLETED")


def _launch(job: ReconstructableJob, instance: dg.DagsterInstance) -> str:
    return dg.execute_job(job, instance=instance, raise_on_error=False).run_id


def _resume(job: ReconstructableJob, instance: dg.DagsterInstance, run_id: str) -> None:
    list(
        execute_run_iterator(
            job, _run(instance, run_id), instance, resume_mode=ResumeMode.SUSPENSION
        )
    )


def _assert_finished_once(
    instance: dg.DagsterInstance,
    run_id: str,
    expected: list[str],
    attempts: dict[str, int] | None = None,
) -> None:
    assert _run(instance, run_id).status == DagsterRunStatus.SUCCESS
    events = _events(instance, run_id)
    event_types = [e.event_type for e in events]
    assert event_types.count(DagsterEventType.RUN_START) == 1
    assert event_types.count(DagsterEventType.RUN_SUCCESS) == 1
    assert DagsterEventType.STEP_SKIPPED not in event_types
    assert _materialized(instance, run_id) == expected
    # Every suspending step started its external work exactly once.
    assert {data["starts"] for data in list_external_runs(_state_dir()).values()} == {1}
    # Every step started exactly once. A suspending step was resumed once per resume that touched
    # it: once to report, plus once per extra suspension, unless stated otherwise.
    starts = [e.step_key for e in events if e.is_step_start]
    assert {step: starts.count(step) for step in set(starts)} == dict.fromkeys(set(starts), 1)
    resumed = [e.step_key for e in events if e.is_step_resumed]
    suspending_steps = {
        external_id.split("_", 1)[1] for external_id in list_external_runs(_state_dir())
    }
    expected_resumed = {
        step: (attempts or {}).get(step, 2) - 1 for step in set(starts) if step in suspending_steps
    }
    assert {step: resumed.count(step) for step in set(resumed)} == expected_resumed


def test_async_then_async(state_dir: str, executor: str):
    job = _job("async_then_async", executor)
    with dg.instance_for_test() as instance:
        run_id = _launch(job, instance)
        _assert_suspended(instance, run_id, waiting_on={"a"})

        complete_all(state_dir)
        _resume(job, instance, run_id)
        _assert_suspended(instance, run_id, waiting_on={"b"})
        assert _materialized(instance, run_id) == ["a"]

        complete_all(state_dir)
        _resume(job, instance, run_id)
        _assert_finished_once(instance, run_id, ["a", "b", "c"])


def test_plain_async_plain_async_plain(state_dir: str, executor: str):
    job = _job("interleaved", executor)
    with dg.instance_for_test() as instance:
        run_id = _launch(job, instance)
        _assert_suspended(instance, run_id, waiting_on={"a"})
        assert _materialized(instance, run_id) == ["p1"]

        complete_all(state_dir)
        _resume(job, instance, run_id)
        _assert_suspended(instance, run_id, waiting_on={"b"})
        assert _materialized(instance, run_id) == ["p1", "a", "p2"]

        complete_all(state_dir)
        _resume(job, instance, run_id)
        _assert_finished_once(instance, run_id, ["p1", "a", "p2", "b", "p3"])


def test_a_resume_reads_a_log_longer_than_one_page(state_dir: str):
    """The step-delegating executor reads the log a page at a time. A resume starts reading after
    the old log, so no finished step's old events reach its main loop.
    """
    job = _job("interleaved", "step_delegating")
    with dg.instance_for_test() as instance, environ({"DAGSTER_EXECUTOR_POP_EVENTS_LIMIT": "5"}):
        run_id = _launch(job, instance)
        complete_all(state_dir)
        _resume(job, instance, run_id)
        _assert_suspended(instance, run_id, waiting_on={"b"})

        complete_all(state_dir)
        _resume(job, instance, run_id)
        _assert_finished_once(instance, run_id, ["p1", "a", "p2", "b", "p3"])


def test_two_independent_suspensions_resume_together(state_dir: str, executor: str):
    job = _job("two_independent", executor)
    with dg.instance_for_test() as instance:
        run_id = _launch(job, instance)
        _assert_suspended(instance, run_id, waiting_on={"a", "b"})

        complete_all(state_dir)
        _resume(job, instance, run_id)
        assert sorted(_materialized(instance, run_id)) == ["a", "b", "c"]
        _assert_finished_once(instance, run_id, _materialized(instance, run_id))


def test_downstream_unblocks_as_each_suspended_step_completes(state_dir: str, executor: str):
    job = _job("two_branches", executor)
    with dg.instance_for_test() as instance:
        run_id = _launch(job, instance)
        _assert_suspended(instance, run_id, waiting_on={"a", "b"})

        # Only a finishes; the resumed run materializes a and its downstream, then suspends on b.
        _complete(run_id, "a")
        _resume(job, instance, run_id)
        _assert_suspended(instance, run_id, waiting_on={"b"})
        assert _materialized(instance, run_id) == ["a", "c"]
        # b suspended twice: once at launch, once more when a's completion resumed the run.
        assert (
            len([e for e in _events(instance, run_id) if e.is_step_suspended and e.step_key == "b"])
            == 2
        )

        _complete(run_id, "b")
        _resume(job, instance, run_id)
        # b ran three times: start, suspend again, report.
        _assert_finished_once(instance, run_id, ["a", "c", "b", "d"], attempts={"b": 3})


def test_failed_external_work_fails_the_resumed_run(state_dir: str, executor: str):
    job = _job("async_then_async", executor)
    with dg.instance_for_test() as instance:
        run_id = _launch(job, instance)
        _assert_suspended(instance, run_id, waiting_on={"a"})

        set_state(state_dir, f"{run_id}_a", "FAILED", message="boom")
        _resume(job, instance, run_id)

        assert _run(instance, run_id).status == DagsterRunStatus.FAILURE
        assert _materialized(instance, run_id) == []
        [failure] = [e for e in _events(instance, run_id) if e.is_step_failure]
        assert failure.step_key == "a"
        assert "boom" in check.not_none(failure.step_failure_data.error).message
        # Downstream of the failed step never started.
        assert "b" not in {e.step_key for e in _events(instance, run_id) if e.is_step_start}


@pytest.mark.parametrize(
    ("fail_before_suspending", "expected"),
    [
        pytest.param(
            True,
            [
                DagsterEventType.STEP_START,
                DagsterEventType.STEP_UP_FOR_RETRY,
                DagsterEventType.STEP_RESTARTED,
                DagsterEventType.STEP_SUSPENDED,
                DagsterEventType.STEP_RESUMED,
                DagsterEventType.STEP_SUCCESS,
            ],
            id="retried-then-suspended",
        ),
        pytest.param(
            False,
            [
                DagsterEventType.STEP_START,
                DagsterEventType.STEP_SUSPENDED,
                DagsterEventType.STEP_RESUMED,
                DagsterEventType.STEP_UP_FOR_RETRY,
                DagsterEventType.STEP_RESTARTED,
                DagsterEventType.STEP_SUCCESS,
            ],
            id="suspended-then-retried",
        ),
    ],
)
def test_the_resumed_attempt_opens_with_step_resumed_and_a_retry_with_step_restarted(
    state_dir: str, executor: str, fail_before_suspending: bool, expected: list
):
    job = dg.build_reconstructable_job(
        suspension_chain_jobs.__name__,
        "make_retry_job",
        reconstructable_kwargs={
            "fail_before_suspending": fail_before_suspending,
            "executor": executor,
        },
    )
    with dg.instance_for_test() as instance:
        run_id = _launch(job, instance)
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        (Path(state_dir) / suspension_chain_jobs.RETRIED_STEP_DONE_FILE).touch()
        _resume(job, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUCCESS

        lifecycle = set(expected)
        assert [e.event_type for e in _events(instance, run_id) if e.event_type in lifecycle] == (
            expected
        )
        # Two attempts, and the "suspended" segment ends when the step is resumed.
        [stats] = instance.get_run_step_stats(run_id)
        assert stats.attempts == 2
        [marker] = [m for m in stats.markers if m.key == SUSPENDED_MARKER]
        assert marker.start_time is not None and marker.end_time is not None


def test_a_resume_after_a_delayed_retry_does_not_wait_again(state_dir: str, executor: str):
    """The step waited before its retry, then suspended. Replaying the retry on resume does not
    start the wait over.
    """
    job = dg.build_reconstructable_job(
        suspension_chain_jobs.__name__,
        "make_retry_job",
        reconstructable_kwargs={
            "fail_before_suspending": True,
            "executor": executor,
            "retry_delay": 0.5,
        },
    )
    with dg.instance_for_test() as instance:
        run_id = _launch(job, instance)
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        (Path(state_dir) / suspension_chain_jobs.RETRIED_STEP_DONE_FILE).touch()
        _resume(job, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUCCESS


@pytest.mark.parametrize(
    "case",
    [
        suspension_chain_jobs.RETRY_AFTER_THE_RESUMED_ATTEMPT,
        suspension_chain_jobs.RESUMED_ATTEMPT_AFTER_A_RETRY,
    ],
)
def test_an_output_only_a_failed_attempt_produced_is_required_again(
    state_dir: str, executor: str, case: str
):
    """The last attempt yields only "late"; "early" came from an attempt that failed, so the step
    fails rather than skip it. The step-delegating executor replays that attempt's output on resume.
    """
    job = dg.build_reconstructable_job(
        suspension_chain_jobs.__name__,
        "make_failed_output_job",
        reconstructable_kwargs={"case": case, "executor": executor},
    )
    with dg.instance_for_test() as instance:
        run_id = _launch(job, instance)
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        (Path(state_dir) / suspension_chain_jobs.RETRIED_STEP_DONE_FILE).touch()
        _resume(job, instance, run_id)

        assert _run(instance, run_id).status == DagsterRunStatus.FAILURE
        [failure] = [e for e in _events(instance, run_id) if e.is_step_failure]
        assert (
            'non-optional output "early"' in check.not_none(failure.step_failure_data.error).message
        )


def test_a_resume_waits_for_a_concurrency_slot_another_run_took(state_dir: str, executor: str):
    """A suspended step frees its slot, and another run takes it. The resumed step waits for the
    slot instead of failing the run.
    """
    job = dg.build_reconstructable_job(
        suspension_chain_jobs.__name__,
        "make_pooled_job",
        reconstructable_kwargs={"executor": executor},
    )
    pool = suspension_chain_jobs.POOL
    with (
        tempfile.TemporaryDirectory() as storage_dir,
        dg.instance_for_test(
            overrides={
                "event_log_storage": {
                    "module": "dagster._utils.test",
                    "class": "ConcurrencyEnabledSqliteTestEventLogStorage",
                    "config": {"base_dir": storage_dir},
                },
                "concurrency": {"pools": {"granularity": "op"}},
            }
        ) as instance,
    ):
        storage = instance.event_log_storage
        storage.set_concurrency_slots(pool, 1)
        run_id = _launch(job, instance)
        _assert_suspended(instance, run_id, waiting_on={"a"})
        assert storage.claim_concurrency_slot(pool, "other_run", "other_step").is_claimed

        complete_all(state_dir)
        resume = threading.Thread(target=_resume, args=(job, instance, run_id))
        resume.start()
        deadline = time.time() + 60
        while run_id not in storage.get_concurrency_info(pool).pending_run_ids:
            assert resume.is_alive(), "the resume ended before waiting for the slot"
            assert time.time() < deadline, "the resumed step never waited for the slot"
            time.sleep(0.1)

        storage.free_concurrency_slot_for_step("other_run", "other_step")
        resume.join(timeout=60)
        assert not resume.is_alive()
        _assert_finished_once(instance, run_id, ["a"])
