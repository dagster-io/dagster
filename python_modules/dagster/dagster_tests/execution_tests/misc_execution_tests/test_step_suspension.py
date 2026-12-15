import tempfile
from unittest import mock

import dagster as dg
import dagster._check as check
import pytest
from dagster._check import CheckError
from dagster._core.definitions.job_base import InMemoryJob
from dagster._core.events import DagsterEventType, StepFailureData, StepSuccessData
from dagster._core.execution.api import create_execution_plan, execute_run_iterator
from dagster._core.execution.plan.active import ActiveExecution
from dagster._core.execution.plan.outputs import StepOutputHandle
from dagster._core.execution.plan.state import KnownExecutionState, _all_logs_by_page
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.execution.retries import RetryMode
from dagster._core.execution.stats import (
    SUSPENDED_MARKER,
    StepEventStatus,
    build_run_step_stats_snapshot_from_events,
)
from dagster._core.storage.dagster_run import DagsterRunStatus
from dagster._core.storage.event_log.base import EventLogConnection

from dagster_tests.execution_tests.misc_execution_tests.test_active import rebuild

# Stands in for work that continues outside the step. The suspending step reads it on every attempt.
EXTERNAL_STATE = {"state": "RUNNING"}


@pytest.fixture(autouse=True)
def _reset_external_state():
    EXTERNAL_STATE["state"] = "RUNNING"


def _suspend(context: dg.OpExecutionContext | dg.AssetExecutionContext) -> None:
    context.get_step_execution_context().set_suspend_on_exit()


@dg.multi_asset(specs=[dg.AssetSpec("external_table")])
def waits_on_external(context: dg.AssetExecutionContext):
    if EXTERNAL_STATE["state"] == "COMPLETED":
        yield dg.MaterializeResult(asset_key="external_table", metadata={"rows": 1})
    elif EXTERNAL_STATE["state"] == "FAILED":
        raise dg.Failure("external work failed")
    else:
        _suspend(context)


@dg.asset(deps=["external_table"])
def report():
    return "report"


@dg.asset
def plain_asset():
    return 1


@dg.asset
def boom_asset():
    raise Exception("boom")


defs = dg.Definitions(assets=[waits_on_external, report], executor=dg.in_process_executor)
job_def = defs.resolve_implicit_global_asset_job_def()


def _run(instance: dg.DagsterInstance, run_id: str) -> dg.DagsterRun:
    return check.not_none(instance.get_run_by_id(run_id))


def _events(instance: dg.DagsterInstance, run_id: str) -> list[dg.DagsterEvent]:
    return [entry.dagster_event for entry in instance.all_logs(run_id) if entry.dagster_event]


def _event_types(instance: dg.DagsterInstance, run_id: str) -> list[DagsterEventType]:
    return [event.event_type for event in _events(instance, run_id)]


def _step_event_types(
    instance: dg.DagsterInstance, run_id: str, step_key: str
) -> list[DagsterEventType]:
    return [e.event_type for e in _events(instance, run_id) if e.step_key == step_key]


def _resume(instance: dg.DagsterInstance, run_id: str, job=job_def) -> None:
    list(
        execute_run_iterator(
            InMemoryJob(job), _run(instance, run_id), instance, resume_mode=ResumeMode.SUSPENSION
        )
    )


def test_run_suspends_and_holds_downstream():
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)

        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.SUSPENDED

        event_types = _event_types(instance, result.run_id)
        assert event_types.count(DagsterEventType.RUN_START) == 1
        assert DagsterEventType.RUN_SUCCESS not in event_types
        assert DagsterEventType.RUN_FAILURE not in event_types
        assert DagsterEventType.STEP_SKIPPED not in event_types

        # The step's attempt ended suspended, not successful, and materialized nothing.
        assert _step_event_types(instance, result.run_id, "waits_on_external")[-1] == (
            DagsterEventType.STEP_SUSPENDED
        )
        assert DagsterEventType.STEP_SUCCESS not in event_types
        assert DagsterEventType.ASSET_MATERIALIZATION not in event_types

        # The downstream step waits: planned, but neither started nor skipped.
        assert _step_event_types(instance, result.run_id, "report") == [
            DagsterEventType.ASSET_MATERIALIZATION_PLANNED
        ]

        [suspended] = [
            e
            for e in _events(instance, result.run_id)
            if e.event_type == DagsterEventType.RUN_SUSPENDED
        ]
        assert suspended.message == (
            "Run suspended: step(s) waits_on_external suspended. The run will be resumed by a"
            " later worker."
        )
        assert event_types[-1] == DagsterEventType.RUN_SUSPENDED


def test_suspended_step_with_no_downstream_still_suspends_the_run():
    with dg.instance_for_test() as instance:
        result = dg.materialize([waits_on_external], instance=instance)
        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.SUSPENDED
        assert DagsterEventType.RUN_SUCCESS not in _event_types(instance, result.run_id)


def test_resumed_run_reruns_suspended_step_then_downstream():
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED

        # The work finishes; the control plane resumes the run with a new worker.
        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, result.run_id)

        assert _run(instance, result.run_id).status == DagsterRunStatus.SUCCESS
        event_types = _event_types(instance, result.run_id)
        assert event_types.count(DagsterEventType.RUN_START) == 1
        assert event_types.count(DagsterEventType.RUN_SUSPENDED) == 1
        assert event_types.count(DagsterEventType.RUN_RESUMED) == 1
        assert event_types.index(DagsterEventType.RUN_SUSPENDED) < event_types.index(
            DagsterEventType.RUN_RESUMED
        )
        assert event_types.count(DagsterEventType.RUN_SUCCESS) == 1
        assert DagsterEventType.STEP_SKIPPED not in event_types
        materialized = [
            e.asset_key
            for e in _events(instance, result.run_id)
            if e.event_type == DagsterEventType.ASSET_MATERIALIZATION
        ]
        assert materialized == [dg.AssetKey("external_table"), dg.AssetKey("report")]
        # One step: started, suspended, resumed by the second worker, then succeeded.
        lifecycle = {
            DagsterEventType.STEP_START,
            DagsterEventType.STEP_SUSPENDED,
            DagsterEventType.STEP_RESUMED,
            DagsterEventType.STEP_SUCCESS,
        }
        assert [
            e
            for e in _step_event_types(instance, result.run_id, "waits_on_external")
            if e in lifecycle
        ] == [
            DagsterEventType.STEP_START,
            DagsterEventType.STEP_SUSPENDED,
            DagsterEventType.STEP_RESUMED,
            DagsterEventType.STEP_SUCCESS,
        ]
        # Step stats see one attempt drawn as two boxes, with a "suspended" marker over the gap.
        [stats] = [
            s
            for s in instance.get_run_step_stats(result.run_id)
            if s.step_key == "waits_on_external"
        ]
        assert stats.attempts == 1
        assert stats.status == StepEventStatus.SUCCESS
        [marker] = stats.markers
        assert marker.key == SUSPENDED_MARKER
        before, after = stats.attempts_list
        assert before.end_time == marker.start_time
        assert after.start_time == marker.end_time
        assert after.end_time == stats.end_time
        # The box that ended with the suspension is keyed, so the UI draws it as suspended.
        assert [box.key for box in stats.attempts_list] == [SUSPENDED_MARKER, None]


def test_a_step_that_suspends_twice_keys_both_suspended_boxes():
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        # Resumed while the work still runs, so the step suspends again.
        _resume(instance, result.run_id)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, result.run_id)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUCCESS

        [stats] = [
            s
            for s in instance.get_run_step_stats(result.run_id)
            if s.step_key == "waits_on_external"
        ]
        assert stats.attempts == 1
        assert [box.key for box in stats.attempts_list] == [
            SUSPENDED_MARKER,
            SUSPENDED_MARKER,
            None,
        ]


@pytest.mark.parametrize("suspensions", [1, 2])
def test_step_stats_built_a_few_events_at_a_time_match_building_them_at_once(suspensions: int):
    """Dagster+ stores step stats built from a stored copy plus the events after it."""
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        for _ in range(suspensions - 1):
            _resume(instance, result.run_id)
        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, result.run_id)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUCCESS

        entries = instance.all_logs(result.run_id)
        at_once = build_run_step_stats_snapshot_from_events(result.run_id, entries)
        snapshot = None
        for entry in entries:
            snapshot = build_run_step_stats_snapshot_from_events(result.run_id, [entry], snapshot)
        assert snapshot is not None
        assert snapshot.step_key_stats == at_once.step_key_stats
        [stats] = [s for s in at_once.step_key_stats if s.step_key == "waits_on_external"]
        assert [box.key for box in stats.attempts_list] == [SUSPENDED_MARKER] * suspensions + [None]


def test_resumed_run_fails_when_the_resumed_step_fails():
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED

        EXTERNAL_STATE["state"] = "FAILED"
        _resume(instance, result.run_id)

        assert _run(instance, result.run_id).status == DagsterRunStatus.FAILURE
        event_types = _event_types(instance, result.run_id)
        assert DagsterEventType.STEP_FAILURE in event_types
        assert DagsterEventType.ASSET_MATERIALIZATION not in event_types
        assert DagsterEventType.STEP_START not in _step_event_types(
            instance, result.run_id, "report"
        )


def test_rebuild_from_events_reruns_the_suspended_step():
    """The step-delegating executor replays the log on resume; the suspended step must come back."""
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        suspended_events = _events(instance, result.run_id)

    # Events the step emits once the work has finished, taken from a real run.
    EXTERNAL_STATE["state"] = "COMPLETED"
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        completed_events = [
            e
            for e in _events(instance, result.run_id)
            if e.step_key == "waits_on_external"
            and not e.is_step_start
            and e.event_type != DagsterEventType.ASSET_MATERIALIZATION_PLANNED
        ]

    plan = create_execution_plan(job_def)
    with ActiveExecution(plan, retry_mode=RetryMode.DISABLED) as active:
        assert rebuild(active, suspended_events) == []
        assert not active.is_complete()
        [step] = active.get_steps_to_execute()
        assert step.key == "waits_on_external"
        # Downstream stays pending until the suspended step finishes.
        assert active.get_steps_to_execute() == []

        for event in completed_events:
            active.handle_event(event)
        [step] = active.get_steps_to_execute()
        assert step.key == "report"
        active.handle_event(
            dg.DagsterEvent(
                event_type_value=DagsterEventType.STEP_SUCCESS.value,
                job_name=job_def.name,
                step_key="report",
                event_specific_data=StepSuccessData(duration_ms=1.0),
            )
        )
        assert active.is_complete()


def test_rebuild_from_events_after_the_suspended_step_ran_twice():
    """A worker resuming a run that already resumed once sees both attempts of the step."""
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, result.run_id)
        # Drop the downstream step's events, as if the worker died right after the suspended
        # step reported its result.
        events = [e for e in _events(instance, result.run_id) if e.step_key != "report"]

    plan = create_execution_plan(job_def)
    with ActiveExecution(plan, retry_mode=RetryMode.DISABLED) as active:
        possibly_in_flight = rebuild(active, events)
        assert [step.key for step in possibly_in_flight] == ["report"]
        active.handle_event(
            dg.DagsterEvent(
                event_type_value=DagsterEventType.STEP_SUCCESS.value,
                job_name=job_def.name,
                step_key="report",
                event_specific_data=StepSuccessData(duration_ms=1.0),
            )
        )
        assert active.is_complete()


def test_active_execution_is_complete_with_a_suspended_step():
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        suspended_events = _events(instance, result.run_id)

    plan = create_execution_plan(job_def)
    with ActiveExecution(plan, retry_mode=RetryMode.DISABLED) as active:
        [step] = active.get_steps_to_execute()
        assert step.key == "waits_on_external"
        for event in suspended_events:
            if event.step_key == "waits_on_external" and event.is_step_event:
                active.handle_event(event)
        assert active.get_steps_to_execute() == []
        assert active._suspended == {"waits_on_external"}  # noqa: SLF001
        assert active.is_complete()


def test_run_without_suspension_is_unchanged():
    with dg.instance_for_test() as instance:
        result = dg.materialize([plain_asset], instance=instance)
        assert result.success
        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.SUCCESS
        assert DagsterEventType.RUN_SUSPENDED not in _event_types(instance, result.run_id)


def test_step_failure_wins_over_suspension():
    with dg.instance_for_test() as instance:
        result = dg.materialize(
            [waits_on_external, boom_asset], instance=instance, raise_on_error=False
        )
        assert not result.success
        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.FAILURE
        assert DagsterEventType.RUN_SUSPENDED not in _event_types(instance, result.run_id)


@dg.multi_asset(specs=[dg.AssetSpec("external_table")])
def suspend_then_get_terminated(context: dg.AssetExecutionContext):
    _suspend(context)
    # The run is canceled after the step suspends, before the run-end event is written.
    context.instance.report_run_canceling(_run(context.instance, context.run_id))


def test_a_run_canceled_after_its_step_suspends_ends_canceled():
    with dg.instance_for_test() as instance:
        result = dg.materialize(
            [suspend_then_get_terminated], instance=instance, raise_on_error=False
        )
        assert not result.success
        assert _run(instance, result.run_id).status == DagsterRunStatus.CANCELED
        types = _event_types(instance, result.run_id)
        assert DagsterEventType.RUN_CANCELED in types
        assert DagsterEventType.RUN_SUSPENDED not in types


def test_a_resume_plan_leaves_out_finished_steps():
    """The resumed worker hands out the suspended step first, and its downstream step waits on it."""
    job_with_plain = dg.Definitions(
        assets=[plain_asset, waits_on_external, report], executor=dg.in_process_executor
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test() as instance:
        result = job_with_plain.execute_in_process(instance=instance)
        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.SUSPENDED
        events = _events(instance, run.run_id)
        assert any(e.is_step_success and e.step_key == "plain_asset" for e in events)

        step_keys, known_state = KnownExecutionState.build_for_suspended_run_resume(instance, run)
        assert sorted(step_keys) == ["report", "waits_on_external"]
        assert known_state.retries_before_suspending == {"waits_on_external": 0}
        plan = create_execution_plan(
            job_with_plain, step_keys_to_execute=step_keys, known_state=known_state
        )

        with ActiveExecution(plan, retry_mode=RetryMode.DISABLED) as active:
            [step] = active.get_steps_to_execute()
            assert step.key == "waits_on_external"
            active.handle_event(
                dg.DagsterEvent(
                    event_type_value=DagsterEventType.STEP_FAILURE.value,
                    job_name=job_with_plain.name,
                    step_key="waits_on_external",
                    event_specific_data=StepFailureData(error=None, user_failure_data=None),
                )
            )
            # The executor drains the abandon queue and marks each step; the waiting downstream step
            # is what is in it.
            [abandoned] = active.get_steps_to_abandon()
            assert abandoned.key == "report"
            active.mark_abandoned(abandoned.key)
            assert active.is_complete()


@pytest.mark.parametrize(
    "page_size",
    [
        pytest.param(1, id="one_event_per_read"),
        pytest.param(2, id="two_events_per_read"),
        pytest.param(1000, id="whole_log_in_one_read"),
    ],
)
def test_the_resume_plan_reads_every_page_of_the_log(page_size: int):
    """Dagster+ caps a run-log read that has no limit and marks the rest with has_more."""
    job_with_plain = dg.Definitions(
        assets=[plain_asset, waits_on_external, report], executor=dg.in_process_executor
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test() as instance:
        result = job_with_plain.execute_in_process(instance=instance)
        run = _run(instance, result.run_id)
        storage = instance.event_log_storage
        read_records = storage.get_records_for_run

        def read_capped_records(run_id, cursor=None, of_type=None, limit=None, ascending=True):
            capped_limit = page_size if limit is None else min(limit, page_size)
            return read_records(run_id, cursor, of_type, capped_limit, ascending)

        with mock.patch.object(storage, "get_records_for_run", side_effect=read_capped_records):
            step_keys, known_state = KnownExecutionState.build_for_suspended_run_resume(
                instance, run
            )

    # plain_asset finished before the run suspended, so it is not run again.
    assert sorted(step_keys) == ["report", "waits_on_external"]
    assert known_state.retries_before_suspending == {"waits_on_external": 0}
    parent_state = check.not_none(known_state.parent_state)
    assert StepOutputHandle("plain_asset", "result") in parent_state.produced_outputs


def test_reading_the_log_by_page_stops_when_the_cursor_stops_advancing():
    stuck = EventLogConnection(records=[], cursor="stuck", has_more=True)
    with dg.instance_for_test() as instance:
        with mock.patch.object(instance, "get_records_for_run", return_value=stuck) as read:
            assert list(_all_logs_by_page(instance, "run", {DagsterEventType.STEP_START})) == []
    assert read.call_count == 2


@pytest.mark.parametrize(
    "resume_mode, allowed",
    [
        pytest.param(ResumeMode.SUSPENSION, True, id="from_suspension"),
        pytest.param(ResumeMode.FAILURE, False, id="from_failure"),
    ],
)
def test_suspended_run_must_be_resumed_from_suspension(resume_mode, allowed):
    """Resuming a SUSPENDED run as a crash recovery would re-run the whole plan, so it raises."""
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED

        def resume() -> None:
            list(
                execute_run_iterator(
                    InMemoryJob(job_def),
                    _run(instance, result.run_id),
                    instance,
                    resume_mode=resume_mode,
                )
            )

        if allowed:
            resume()
            # The work is still running, so the resumed run suspends again.
            assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
            assert DagsterEventType.RUN_RESUMED in [
                e.event_type for e in _events(instance, result.run_id)
            ]
        else:
            with pytest.raises(CheckError, match=r"only be resumed with ResumeMode\.SUSPENSION"):
                resume()
            assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED


# --- a job of plain ops, no assets, suspends and resumes the same way -------------------------


@dg.op
def wait_for_external(context: dg.OpExecutionContext) -> str | None:
    if EXTERNAL_STATE["state"] == "COMPLETED":
        return "done"
    _suspend(context)
    return None


@dg.op
def consume(upstream: str) -> str:
    return upstream + "!"


@dg.job(executor_def=dg.in_process_executor)
def op_job():
    consume(wait_for_external())


def test_an_op_job_suspends_and_resumes():
    with dg.instance_for_test() as instance:
        result = op_job.execute_in_process(instance=instance, raise_on_error=False)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        # No output was produced: a suspending op returns None and its output comes later.
        assert DagsterEventType.STEP_OUTPUT not in _event_types(instance, result.run_id)
        assert _step_event_types(instance, result.run_id, "consume") == []

        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, result.run_id, job=op_job)

        assert _run(instance, result.run_id).status == DagsterRunStatus.SUCCESS
        types = _event_types(instance, result.run_id)
        assert types.count(DagsterEventType.STEP_OUTPUT) == 2
        assert types.count(DagsterEventType.RUN_START) == 1
        assert types.count(DagsterEventType.RUN_RESUMED) == 1


@dg.op(out={"maybe": dg.Out(str, is_required=False)})
def produces_nothing():
    # leaves out its optional output, so the steps that need it are skipped
    yield from ()


@dg.op
def needs_both(maybe: str, upstream: str) -> str:
    return maybe + upstream


@dg.job(executor_def=dg.in_process_executor)
def skip_after_resume_job():
    needs_both(produces_nothing(), wait_for_external())


def test_a_step_missing_a_finished_steps_output_is_skipped_after_a_resume():
    """The skip is decided only once every upstream step has finished, which here is after the
    resume, by when the step that left out its output is no longer in the plan.
    """
    with dg.instance_for_test() as instance:
        result = skip_after_resume_job.execute_in_process(instance=instance, raise_on_error=False)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        assert _step_event_types(instance, result.run_id, "needs_both") == []

        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, result.run_id, job=skip_after_resume_job)

        assert _run(instance, result.run_id).status == DagsterRunStatus.SUCCESS
        assert _step_event_types(instance, result.run_id, "needs_both") == [
            DagsterEventType.STEP_SKIPPED
        ]


@dg.op
def plain_upstream() -> int:
    return 1


@dg.op
def fails_then_suspends_then_finishes(context: dg.OpExecutionContext) -> int | None:
    if EXTERNAL_STATE["state"] == "FAILED":
        raise dg.Failure("external work failed")
    if EXTERNAL_STATE["state"] == "RUNNING":
        _suspend(context)
        return None
    return 2


@dg.op
def adds(external: int, plain: int) -> int:
    return external + plain


@dg.job(executor_def=dg.in_process_executor)
def re_executed_job():
    adds(fails_then_suspends_then_finishes(), plain_upstream())


def test_a_resumed_re_execution_runs_a_step_whose_input_came_from_the_parent_run():
    """plain_upstream ran only in the parent run, so its output is there, not in this run."""
    job = dg.reconstructable(re_executed_job)
    with dg.instance_for_test() as instance:
        EXTERNAL_STATE["state"] = "FAILED"
        parent = dg.execute_job(job, instance, raise_on_error=False)
        EXTERNAL_STATE["state"] = "RUNNING"
        child = dg.execute_job(
            job,
            instance,
            reexecution_options=dg.ReexecutionOptions.from_failure(parent.run_id, instance),
            raise_on_error=False,
        )
        assert _run(instance, child.run_id).status == DagsterRunStatus.SUSPENDED
        assert _step_event_types(instance, child.run_id, "plain_upstream") == []

        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, child.run_id, job=re_executed_job)

        assert _run(instance, child.run_id).status == DagsterRunStatus.SUCCESS
        assert DagsterEventType.STEP_SUCCESS in _step_event_types(instance, child.run_id, "adds")


# --- an op output produced before suspending is not asked for again --------------------------


@dg.op(out={"early": dg.Out(str), "late": dg.Out(str)})
def early_then_late(context: dg.OpExecutionContext):
    if EXTERNAL_STATE["state"] == "COMPLETED":
        # The resumed attempt produces only the output it suspended for.
        yield dg.Output("late value", output_name="late")
    else:
        yield dg.Output("early value", output_name="early")
        _suspend(context)


@dg.op
def join(early: str, late: str) -> str:
    return f"{early} + {late}"


def test_an_op_output_produced_before_suspending_is_not_asked_for_again():
    with tempfile.TemporaryDirectory() as base_dir:

        @dg.job(
            executor_def=dg.in_process_executor,
            resource_defs={"io_manager": dg.FilesystemIOManager(base_dir=base_dir)},
        )
        def two_output_job():
            early, late = early_then_late()
            join(early, late)

        with dg.instance_for_test() as instance:
            result = two_output_job.execute_in_process(instance=instance, raise_on_error=False)
            assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED

            EXTERNAL_STATE["state"] = "COMPLETED"
            _resume(instance, result.run_id, job=two_output_job)

            assert _run(instance, result.run_id).status == DagsterRunStatus.SUCCESS
            outputs = [
                (e.step_key, e.step_output_data.output_name)
                for e in _events(instance, result.run_id)
                if e.is_successful_output
            ]
            # Each output was produced once, by the attempt that yielded it.
            assert outputs == [
                ("early_then_late", "early"),
                ("early_then_late", "late"),
                ("join", "result"),
            ]


@dg.op(out=dg.DynamicOut(str))
def fans_out_then_suspends(context: dg.OpExecutionContext):
    yield dg.DynamicOutput("a", mapping_key="a")
    _suspend(context)


RETRY_NUMBERS: list[int] = []


@dg.asset(retry_policy=dg.RetryPolicy(max_retries=1))
def fails_then_suspends(context: dg.AssetExecutionContext):
    RETRY_NUMBERS.append(context.retry_number)
    if context.retry_number == 0:
        raise Exception("first attempt fails")
    if EXTERNAL_STATE["state"] != "COMPLETED":
        _suspend(context)
        return
    return 1


def test_a_resumed_retry_keeps_its_retry_number():
    RETRY_NUMBERS.clear()
    retried_job = dg.Definitions(
        assets=[fails_then_suspends], executor=dg.in_process_executor
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test() as instance:
        result = retried_job.execute_in_process(instance=instance, raise_on_error=False)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED

        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, result.run_id, job=retried_job)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUCCESS
        # The first attempt failed and was retried; the retry suspended and was resumed.
        assert RETRY_NUMBERS == [0, 1, 1]
        assert [
            t
            for t in _step_event_types(instance, result.run_id, "fails_then_suspends")
            if t in _LIFECYCLE
        ] == [
            DagsterEventType.STEP_START,
            DagsterEventType.STEP_UP_FOR_RETRY,
            DagsterEventType.STEP_RESTARTED,
            DagsterEventType.STEP_SUSPENDED,
            DagsterEventType.STEP_RESUMED,
            DagsterEventType.STEP_SUCCESS,
        ]
        # Two attempts, the second drawn as two boxes around a closed "suspended" segment.
        [stats] = [
            s
            for s in instance.get_run_step_stats(result.run_id)
            if s.step_key == "fails_then_suspends"
        ]
        assert stats.attempts == 2
        [marker] = [m for m in stats.markers if m.key == SUSPENDED_MARKER]
        _, before, after = stats.attempts_list
        assert before.end_time == marker.start_time
        assert after.start_time == marker.end_time
        assert [box.key for box in stats.attempts_list] == [None, SUSPENDED_MARKER, None]


_LIFECYCLE = {
    DagsterEventType.STEP_START,
    DagsterEventType.STEP_UP_FOR_RETRY,
    DagsterEventType.STEP_RESTARTED,
    DagsterEventType.STEP_SUSPENDED,
    DagsterEventType.STEP_RESUMED,
    DagsterEventType.STEP_SUCCESS,
}


@dg.asset(retry_policy=dg.RetryPolicy(max_retries=1))
def suspends_then_fails_once(context: dg.AssetExecutionContext):
    if EXTERNAL_STATE["state"] != "COMPLETED":
        _suspend(context)
        return
    if context.retry_number == 0:
        raise Exception("fails once after resuming")
    return 1


def test_a_retry_after_the_resumed_attempt_opens_with_step_restarted():
    retried_job = dg.Definitions(
        assets=[suspends_then_fails_once], executor=dg.in_process_executor
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test() as instance:
        result = retried_job.execute_in_process(instance=instance)
        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, result.run_id, job=retried_job)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUCCESS
        assert [
            t
            for t in _step_event_types(instance, result.run_id, "suspends_then_fails_once")
            if t in _LIFECYCLE
        ] == [
            DagsterEventType.STEP_START,
            DagsterEventType.STEP_SUSPENDED,
            DagsterEventType.STEP_RESUMED,
            DagsterEventType.STEP_UP_FOR_RETRY,
            DagsterEventType.STEP_RESTARTED,
            DagsterEventType.STEP_SUCCESS,
        ]


def test_a_step_with_dynamic_outputs_cannot_suspend():
    @dg.job(executor_def=dg.in_process_executor)
    def dynamic_job():
        fans_out_then_suspends()

    with dg.instance_for_test() as instance:
        result = dynamic_job.execute_in_process(instance=instance, raise_on_error=False)
        assert _run(instance, result.run_id).status == DagsterRunStatus.FAILURE
        [failure] = [e for e in _events(instance, result.run_id) if e.is_step_failure]
        error = check.not_none(failure.step_failure_data.error)
        assert "cannot suspend because it has dynamic outputs (result)" in error.message


# --- one step, several assets: an asset materialized before suspending is not asked for again ---


@dg.multi_asset(
    name="snapshot_and_summary", specs=[dg.AssetSpec("snapshot"), dg.AssetSpec("summary")]
)
def snapshot_and_summary(context: dg.AssetExecutionContext):
    if EXTERNAL_STATE["state"] == "COMPLETED":
        # The resumed attempt reports only the asset it suspended on.
        yield dg.MaterializeResult(asset_key="summary", metadata={"rows": 1})
    else:
        yield dg.MaterializeResult(asset_key="snapshot", metadata={"rows": 100})
        _suspend(context)


@dg.asset(deps=["snapshot", "summary"])
def needs_snapshot_and_summary():
    return 1


def test_a_step_can_materialize_some_assets_and_suspend_for_the_rest():
    two_asset_job = dg.Definitions(
        assets=[snapshot_and_summary, needs_snapshot_and_summary], executor=dg.in_process_executor
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test() as instance:
        result = two_asset_job.execute_in_process(instance=instance)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        assert _step_event_types(instance, result.run_id, "snapshot_and_summary")[-1] == (
            DagsterEventType.STEP_SUSPENDED
        )
        # Downstream waits for the whole step, including the asset already materialized.
        assert _step_event_types(instance, result.run_id, "needs_snapshot_and_summary") == [
            DagsterEventType.ASSET_MATERIALIZATION_PLANNED
        ]
        _, known_state = KnownExecutionState.build_for_suspended_run_resume(
            instance, _run(instance, result.run_id)
        )
        # The output behind the materialized asset is carried to the resumed worker.
        assert known_state.ready_outputs == {StepOutputHandle("snapshot_and_summary", "snapshot")}
        assert known_state.outputs_before_suspending == {"snapshot_and_summary": ["snapshot"]}

        EXTERNAL_STATE["state"] = "COMPLETED"
        _resume(instance, result.run_id, job=two_asset_job)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUCCESS
        materialized = [
            e.asset_key for e in _events(instance, result.run_id) if e.is_step_materialization
        ]
        # The snapshot was materialized once, by the first attempt; the resumed attempt neither
        # re-yielded it nor had an implicit output filled in for it.
        assert materialized == [
            dg.AssetKey("snapshot"),
            dg.AssetKey("summary"),
            dg.AssetKey("needs_snapshot_and_summary"),
        ]
        assert _step_event_types(instance, result.run_id, "snapshot_and_summary")[-1] == (
            DagsterEventType.STEP_SUCCESS
        )


# --- a function that returns None gets no implicit output while the step suspends -----------


def _single_asset_returning_none():
    @dg.asset(name="returned_none")
    def returned_none(context: dg.AssetExecutionContext) -> None:
        _suspend(context)

    return returned_none


def _spec_asset_returning_none():
    @dg.multi_asset(name="returned_none", specs=[dg.AssetSpec("returned_none")])
    def returned_none(context: dg.AssetExecutionContext) -> None:
        _suspend(context)

    return returned_none


@pytest.mark.parametrize(
    "make_asset",
    [
        pytest.param(_single_asset_returning_none, id="asset"),
        pytest.param(_spec_asset_returning_none, id="multi-asset-with-spec"),
    ],
)
def test_a_function_that_returns_none_while_suspending_materializes_nothing(make_asset):
    with dg.instance_for_test() as instance:
        result = dg.materialize([make_asset()], instance=instance, raise_on_error=False)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        events = _events(instance, result.run_id)
        assert not any(e.is_step_materialization for e in events)
        assert _step_event_types(instance, result.run_id, "returned_none")[-1] == (
            DagsterEventType.STEP_SUSPENDED
        )


@dg.op
def suspends_but_returns_a_value(context: dg.OpExecutionContext) -> str:
    _suspend(context)
    return "this value has nowhere to go"


def test_a_suspending_op_that_returns_a_value_fails_with_a_clear_message():
    @dg.job(executor_def=dg.in_process_executor)
    def bad_job():
        suspends_but_returns_a_value()

    with dg.instance_for_test() as instance:
        result = bad_job.execute_in_process(instance=instance, raise_on_error=False)
        assert _run(instance, result.run_id).status == DagsterRunStatus.FAILURE
        [failure] = [e for e in _events(instance, result.run_id) if e.is_step_failure]
        error = check.not_none(failure.step_failure_data.error)
        messages = []
        while error is not None:
            messages.append(error.message)
            error = error.cause
        assert any("asked to suspend but returned a value" in m for m in messages), messages
