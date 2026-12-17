import tempfile
from collections.abc import Iterator
from unittest import mock

import dagster as dg
import dagster._check as check
import pytest
from dagster._core.definitions.external_run_connection import (
    ExternalRunConnection,
    external_run_connection_from,
)
from dagster._core.definitions.external_run_status import ExternalRunState, ExternalRunStatus
from dagster._core.definitions.job_base import InMemoryJob
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle
from dagster._core.events import DagsterEvent, DagsterEventType, ExternalRunLaunchedData
from dagster._core.execution import external_run
from dagster._core.execution.api import execute_run_iterator
from dagster._core.execution.external_run import (
    fetch_external_run_result,
    latest_external_run,
    launch_external_run,
    materialize_externally,
)
from dagster._core.execution.plan.state import KnownExecutionState
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.storage.dagster_run import DagsterRunStatus
from dagster._core.storage.event_log.base import EventLogConnection
from dagster._core.storage.tags import (
    ASSET_PARTITION_RANGE_END_TAG,
    ASSET_PARTITION_RANGE_START_TAG,
    EXTERNAL_WORK_CANCEL_CHECKED,
    EXTERNAL_WORK_LAUNCHED,
    EXTERNAL_WORK_TAG,
    RESUME_RETRY_TAG,
)
from dagster._utils.error import SerializableErrorInfo

from dagster_tests.execution_tests.misc_execution_tests.fake_external_run import (
    FakeConnection,
    FakeEngineResource,
    external_asset,
    external_assets,
    list_external_runs,
    set_poll_raises,
    set_state,
)

# Open-source instances don't let a run suspend unless this is set.
SUSPENDED_RUNS_ENABLED = {"suspended_runs": {"enabled": True}}


@pytest.fixture
def state_dir() -> Iterator[str]:
    with tempfile.TemporaryDirectory() as d:
        yield d


@dg.asset(deps=["orders_summary"])
def orders_report() -> int:
    return 1


@dg.asset
def raw_orders() -> int:
    return 1


def _defs(state_dir: str, extra_assets=(), spec: dg.AssetSpec | None = None) -> dg.Definitions:
    return dg.Definitions(
        assets=[
            external_asset("fake", spec or dg.AssetSpec("orders_summary", kinds={"fake"})),
            *extra_assets,
        ],
        resources={"fake": FakeEngineResource(state_dir=state_dir)},
        executor=dg.in_process_executor,
    )


def _run(instance: dg.DagsterInstance, run_id: str) -> dg.DagsterRun:
    return check.not_none(instance.get_run_by_id(run_id))


def _events(instance: dg.DagsterInstance, run_id: str) -> list[dg.DagsterEvent]:
    return [entry.dagster_event for entry in instance.all_logs(run_id) if entry.dagster_event]


def _launches(instance: dg.DagsterInstance, run_id: str) -> list[dg.DagsterEvent]:
    return [e for e in _events(instance, run_id) if e.is_external_run_launched]


def _fetched_ids(instance: dg.DagsterInstance, run_id: str) -> list[str]:
    """The external run ids whose results a step fetched, in log order."""
    return [
        e.external_run_result_fetched_data.handle.external_run_id
        for e in _events(instance, run_id)
        if e.event_type == DagsterEventType.EXTERNAL_RUN_RESULT_FETCHED
    ]


def _reexecute(
    job_def: dg.JobDefinition,
    instance: dg.DagsterInstance,
    parent_run_id: str,
    *,
    from_failure: bool,
) -> str:
    """Execute a child run of ``parent_run_id``, tagged as a re-execution from failure or not."""
    run = instance.create_run_for_job(
        job_def,
        parent_run_id=parent_run_id,
        root_run_id=parent_run_id,
        tags={RESUME_RETRY_TAG: "true"} if from_failure else {},
    )
    list(execute_run_iterator(InMemoryJob(job_def), run, instance))
    return run.run_id


def _complete_and_resume(
    job_def: dg.JobDefinition, instance: dg.DagsterInstance, run_id: str, state_dir: str
) -> None:
    for external_id in list_external_runs(state_dir):
        set_state(state_dir, external_id, "COMPLETED")
    _resume(job_def, instance, run_id)
    assert _run(instance, run_id).status == DagsterRunStatus.SUCCESS


def _materialized_partitions(instance: dg.DagsterInstance, run_id: str) -> list[str]:
    return sorted(
        check.not_none(e.step_materialization_data.materialization.partition)
        for e in _events(instance, run_id)
        if e.is_step_materialization
    )


def _step_failure_error(
    instance: dg.DagsterInstance, run_id: str, step_key: str
) -> SerializableErrorInfo:
    [failure] = [
        e for e in _events(instance, run_id) if e.is_step_failure and e.step_key == step_key
    ]
    return check.not_none(failure.step_failure_data.error)


def _step_failure_message(instance: dg.DagsterInstance, run_id: str, step_key: str) -> str:
    return _step_failure_error(instance, run_id, step_key).message


def _resume(job_def: dg.JobDefinition, instance: dg.DagsterInstance, run_id: str) -> None:
    list(
        execute_run_iterator(
            InMemoryJob(job_def),
            _run(instance, run_id),
            instance,
            resume_mode=ResumeMode.SUSPENSION,
        )
    )


def test_external_run_suspends_then_resumes_with_result(state_dir: str):
    job_def = _defs(state_dir, [orders_report]).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance)
        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.SUSPENDED
        # so the host can find the work to cancel if the run is stopped
        assert run.tags[EXTERNAL_WORK_TAG] == EXTERNAL_WORK_LAUNCHED

        # The framework recorded the launch once, with the handle and the asset it covers.
        [launched] = _launches(instance, run.run_id)
        data = launched.external_run_launched_data
        assert launched.step_key == "orders_summary"
        assert data.handle.engine_name == "fake"
        assert data.resource_key == "fake"
        assert data.partition_ranges_by_asset_key == {dg.AssetKey("orders_summary"): ()}
        assert launched.message == f"Launched external run {data.handle.external_run_id} via fake."
        assert _events(instance, run.run_id)[-1].event_type == DagsterEventType.RUN_SUSPENDED

        [(external_id, external_run)] = list_external_runs(state_dir).items()
        assert external_id == data.handle.external_run_id
        assert external_run["starts"] == 1

        set_state(state_dir, external_id, "COMPLETED")
        _resume(job_def, instance, run.run_id)

        assert _run(instance, run.run_id).status == DagsterRunStatus.SUCCESS
        materialized = [
            e.asset_key for e in _events(instance, run.run_id) if e.is_step_materialization
        ]
        assert materialized == [dg.AssetKey("orders_summary"), dg.AssetKey("orders_report")]
        # The resumed attempt reported the result; it neither started nor recorded the work again.
        assert list_external_runs(state_dir)[external_id]["starts"] == 1
        assert len(_launches(instance, run.run_id)) == 1
        assert _fetched_ids(instance, run.run_id) == [external_id]


def test_a_run_that_cannot_suspend_fails_before_starting_external_work(state_dir: str):
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance, raise_on_error=False)

        assert _run(instance, result.run_id).status == DagsterRunStatus.FAILURE
        assert "can't suspend" in _step_failure_message(instance, result.run_id, "orders_summary")
        assert list_external_runs(state_dir) == {}
        assert _launches(instance, result.run_id) == []


def test_failed_external_work_fails_the_run(state_dir: str):
    job_def = _defs(state_dir, [orders_report]).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance)
        [external_id] = list_external_runs(state_dir)
        set_state(state_dir, external_id, "FAILED", message="boom")

        _resume(job_def, instance, result.run_id)

        assert _run(instance, result.run_id).status == DagsterRunStatus.FAILURE
        assert f"Fake run {external_id} failed: boom" in _step_failure_message(
            instance, result.run_id, "orders_summary"
        )
        events = _events(instance, result.run_id)
        assert not any(e.is_step_materialization for e in events)
        assert not any(e.is_step_start and e.step_key == "orders_report" for e in events)


def test_a_poll_that_raises_on_resume_suspends_the_step_again(state_dir: str):
    # The host treats a poll that raises as still running, so the step does too.
    job_def = dg.Definitions(
        assets=[external_asset("broken", dg.AssetSpec("flaky_engine"))],
        resources={"broken": FakeEngineResource(state_dir=state_dir, behavior="broken")},
        executor=dg.in_process_executor,
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance)
        _resume(job_def, instance, result.run_id)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        assert not any(e.is_step_failure for e in _events(instance, result.run_id))
        assert any(
            "Could not check external run" in entry.user_message
            and "RuntimeError: engine unreachable" in entry.user_message
            for entry in instance.all_logs(result.run_id)
        )


def test_a_resume_before_the_work_finished_suspends_again_without_a_new_launch(state_dir: str):
    job_def = _defs(state_dir, [orders_report]).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance)
        _resume(job_def, instance, result.run_id)

        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.SUSPENDED
        events = _events(instance, run.run_id)
        assert len([e for e in events if e.is_external_run_launched]) == 1
        assert [e.step_key for e in events if e.is_step_suspended] == [
            "orders_summary",
            "orders_summary",
        ]
        assert not any(e.is_step_start and e.step_key == "orders_report" for e in events)
        [(external_id, external_run)] = list_external_runs(state_dir).items()
        assert external_run["starts"] == 1

        set_state(state_dir, external_id, "COMPLETED")
        _resume(job_def, instance, run.run_id)
        assert _run(instance, run.run_id).status == DagsterRunStatus.SUCCESS


def test_steps_finished_before_the_launch_do_not_run_again(state_dir: str):
    spec = dg.AssetSpec("orders_summary", deps=["raw_orders"])
    job_def = _defs(
        state_dir, [raw_orders, orders_report], spec=spec
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance)
        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.SUSPENDED

        # The resume plan contains the suspended step and what waits on it, not the finished upstream.
        step_keys, _ = KnownExecutionState.build_for_suspended_run_resume(instance, run)
        assert step_keys == ["orders_summary", "orders_report"]

        [external_id] = list_external_runs(state_dir)
        set_state(state_dir, external_id, "COMPLETED")
        _resume(job_def, instance, run.run_id)

        assert _run(instance, run.run_id).status == DagsterRunStatus.SUCCESS
        events = _events(instance, run.run_id)
        assert [e.step_key for e in events if e.is_step_start] == [
            "raw_orders",
            "orders_summary",
            "orders_report",
        ]
        assert [e.step_key for e in events if e.is_step_resumed] == ["orders_summary"]


def test_a_step_with_two_external_runs_resumes_each_on_its_own(state_dir: str):
    job_def = dg.Definitions(
        assets=[external_assets("fake", "pair", [dg.AssetSpec("a"), dg.AssetSpec("b")])],
        resources={"fake": FakeEngineResource(state_dir=state_dir)},
        executor=dg.in_process_executor,
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance)
        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.SUSPENDED

        launches = {
            check.not_none(e.external_run_launched_data.asset_keys[0]): e.external_run_launched_data
            for e in _launches(instance, run.run_id)
        }
        assert set(launches) == {dg.AssetKey("a"), dg.AssetKey("b")}
        a_id = launches[dg.AssetKey("a")].handle.external_run_id
        b_id = launches[dg.AssetKey("b")].handle.external_run_id
        assert a_id != b_id

        # Only a finishes: the resumed step materializes a and suspends again for b.
        set_state(state_dir, a_id, "COMPLETED")
        _resume(job_def, instance, run.run_id)
        assert _run(instance, run.run_id).status == DagsterRunStatus.SUSPENDED
        events = _events(instance, run.run_id)
        assert [e.asset_key for e in events if e.is_step_materialization] == [dg.AssetKey("a")]
        assert len(_launches(instance, run.run_id)) == 2
        assert _fetched_ids(instance, run.run_id) == [a_id]

        # Then b finishes: the step materializes b without touching a again.
        set_state(state_dir, b_id, "COMPLETED")
        _resume(job_def, instance, run.run_id)
        assert _run(instance, run.run_id).status == DagsterRunStatus.SUCCESS
        assert [
            e.asset_key for e in _events(instance, run.run_id) if e.is_step_materialization
        ] == [dg.AssetKey("a"), dg.AssetKey("b")]
        assert all(r["starts"] == 1 for r in list_external_runs(state_dir).values())
        assert _fetched_ids(instance, run.run_id) == [a_id, b_id]


@dg.asset(required_resource_keys={"fake"}, retry_policy=dg.RetryPolicy(max_retries=1))
def retried_external(context: dg.AssetExecutionContext):
    yield from materialize_externally(context, context.resources.fake)


def test_a_retry_after_the_external_run_failed_launches_it_again(state_dir: str):
    job_def = dg.Definitions(
        assets=[retried_external],
        resources={"fake": FakeEngineResource(state_dir=state_dir)},
        executor=dg.in_process_executor,
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance)
        run_id = result.run_id
        [first_id] = list_external_runs(state_dir)
        set_state(state_dir, first_id, "FAILED", message="boom")

        # The resumed attempt reads the failure, the step is retried, and the retry launches
        # new work under a key the engine has not seen, then suspends on it. The resumed worker
        # read the run already tagged, so it tags it only after recording the new launch.
        with mock.patch.object(instance, "add_run_tags", wraps=instance.add_run_tags) as add_tags:
            _resume(job_def, instance, run_id)
        assert len([c for c in add_tags.call_args_list if EXTERNAL_WORK_TAG in c.args[1]]) == 1
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        first, second = [e.external_run_launched_data.handle for e in _launches(instance, run_id)]
        assert (first.retry_number, second.retry_number) == (0, 1)
        assert first.external_run_id == first_id
        assert second.external_run_id == f"{first_id}_retry-1"

        set_state(state_dir, second.external_run_id, "COMPLETED")
        _resume(job_def, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUCCESS
        assert _fetched_ids(instance, run_id) == [second.external_run_id]
        assert all(r["starts"] == 1 for r in list_external_runs(state_dir).values())


@dg.asset(required_resource_keys={"flaky"}, retry_policy=dg.RetryPolicy(max_retries=1))
def retried_on_a_flaky_engine(context: dg.AssetExecutionContext):
    yield from materialize_externally(context, context.resources.flaky)


def test_a_retry_launches_again_even_if_the_engine_errors_after_reporting_the_failure(
    state_dir: str,
):
    job_def = dg.Definitions(
        assets=[retried_on_a_flaky_engine],
        resources={"flaky": FakeEngineResource(state_dir=state_dir, behavior="flaky")},
        executor=dg.in_process_executor,
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance)
        run_id = result.run_id
        [first_id] = list_external_runs(state_dir)
        set_state(state_dir, first_id, "FAILED")

        # Two polls report the failure (the resumed attempt's, then the retry's lookup) and every
        # poll after that raises. The retry must still launch new work, or the run would suspend
        # with nothing for the host to poll.
        set_poll_raises(state_dir, True, after=2)
        _resume(job_def, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        first, second = [e.external_run_launched_data.handle for e in _launches(instance, run_id)]
        assert (first.retry_number, second.retry_number) == (0, 1)
        assert second.external_run_id == f"{first_id}_retry-1"

        set_poll_raises(state_dir, False)
        set_state(state_dir, second.external_run_id, "COMPLETED")
        _resume(job_def, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUCCESS


def test_a_run_over_a_range_of_partitions_records_the_range(state_dir: str):
    partitions = dg.StaticPartitionsDefinition(["2026-01", "2026-02", "2026-03"])
    spec = dg.AssetSpec("monthly", partitions_def=partitions)
    job_def = _defs(state_dir, spec=spec).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(
            instance=instance,
            tags={
                ASSET_PARTITION_RANGE_START_TAG: "2026-01",
                ASSET_PARTITION_RANGE_END_TAG: "2026-02",
            },
        )
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        [launched] = _launches(instance, result.run_id)
        assert launched.external_run_launched_data.partition_ranges_by_asset_key == {
            dg.AssetKey("monthly"): (dg.PartitionKeyRange("2026-01", "2026-02"),)
        }

        _complete_and_resume(job_def, instance, result.run_id, state_dir)
        assert _materialized_partitions(instance, result.run_id) == ["2026-01", "2026-02"]


@dg.asset(required_resource_keys={"fake"}, retry_policy=dg.RetryPolicy(max_retries=1))
def fails_after_launching(context: dg.AssetExecutionContext):
    yield from materialize_externally(context, context.resources.fake)
    if context.retry_number == 0:
        raise Exception("failed after launching, for a reason unrelated to the external run")


def test_a_retry_reattaches_to_work_its_earlier_attempt_left_running(state_dir: str):
    job_def = dg.Definitions(
        assets=[fails_after_launching],
        resources={"fake": FakeEngineResource(state_dir=state_dir)},
        executor=dg.in_process_executor,
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance, raise_on_error=False)
        run_id = result.run_id
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        [external_id] = list_external_runs(state_dir)

        # The retry records the work again for its own attempt, after the STEP_UP_FOR_RETRY at
        # which the host stops polling the first attempt's launches.
        first, again = [e for e in _launches(instance, run_id)]
        assert [e.external_run_launched_data.handle.retry_number for e in (first, again)] == [0, 1]
        assert again.external_run_launched_data.handle.external_run_id == external_id
        assert again.message == (
            f"Reattached to external run {external_id} via fake, launched by an earlier attempt."
        )
        retry_event = next(
            i for i, e in enumerate(_events(instance, run_id)) if e.is_step_up_for_retry
        )
        assert _events(instance, run_id).index(again) > retry_event
        assert list_external_runs(state_dir)[external_id]["starts"] == 1

        set_state(state_dir, external_id, "COMPLETED")
        _resume(job_def, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUCCESS


@dg.asset(required_resource_keys={"flaky"}, retry_policy=dg.RetryPolicy(max_retries=1))
def fails_after_launching_on_a_flaky_engine(context: dg.AssetExecutionContext):
    yield from materialize_externally(context, context.resources.flaky)
    if context.retry_number == 0:
        raise Exception("failed after launching, for a reason unrelated to the external run")


def test_work_reattached_while_its_status_was_unknown_is_launched_again_if_it_failed(
    state_dir: str,
):
    job_def = dg.Definitions(
        assets=[fails_after_launching_on_a_flaky_engine],
        resources={"flaky": FakeEngineResource(state_dir=state_dir, behavior="flaky")},
        executor=dg.in_process_executor,
    ).resolve_implicit_global_asset_job_def()
    set_poll_raises(state_dir, True)
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        # The retry cannot check the first attempt's work, so it reattaches to it and suspends.
        result = job_def.execute_in_process(instance=instance, raise_on_error=False)
        run_id = result.run_id
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        [first_id] = list_external_runs(state_dir)

        # The work had failed: the retry launches it again rather than failing on it.
        set_poll_raises(state_dir, False)
        set_state(state_dir, first_id, "FAILED")
        _resume(job_def, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        assert sorted(list_external_runs(state_dir)) == [first_id, f"{first_id}_retry-1"]
        assert sum(e.is_step_failure for e in _events(instance, run_id)) == 0
        assert _fetched_ids(instance, run_id) == [first_id]


@dg.asset(partitions_def=dg.StaticPartitionsDefinition(["2026-01", "2026-02"]))
def monthly_local() -> int:
    return 1


def test_an_unpartitioned_asset_in_a_partitioned_run_records_no_ranges(state_dir: str):
    defs = dg.Definitions(
        assets=[monthly_local, external_asset("fake", dg.AssetSpec("catalog"))],
        jobs=[
            dg.define_asset_job(
                "mixed",
                selection=["monthly_local", "catalog"],
                partitions_def=monthly_local.partitions_def,
            )
        ],
        resources={"fake": FakeEngineResource(state_dir=state_dir)},
        executor=dg.in_process_executor,
    )
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = defs.get_job_def("mixed").execute_in_process(
            instance=instance, partition_key="2026-02"
        )
        [launched] = _launches(instance, result.run_id)
        assert launched.external_run_launched_data.partition_ranges_by_asset_key == {
            dg.AssetKey("catalog"): ()
        }


def test_a_re_execution_from_failure_reattaches_to_work_still_running(state_dir: str):
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        parent = job_def.execute_in_process(instance=instance)
        [external_id] = list_external_runs(state_dir)
        # The host has tagged the parent `cancel_checked`; the child, which takes over its work,
        # tags itself.
        instance.add_run_tags(parent.run_id, {EXTERNAL_WORK_TAG: EXTERNAL_WORK_CANCEL_CHECKED})

        child_id = _reexecute(job_def, instance, parent.run_id, from_failure=True)
        assert _run(instance, child_id).status == DagsterRunStatus.SUSPENDED
        assert _run(instance, child_id).tags[EXTERNAL_WORK_TAG] == EXTERNAL_WORK_LAUNCHED
        # The child records the parent's launch, so the host polls it for the child.
        [launched] = _launches(instance, child_id)
        assert launched.external_run_launched_data.handle.external_run_id == external_id
        assert launched.message == (
            f"Reattached to external run {external_id} via fake, launched by run {parent.run_id}."
        )
        assert list_external_runs(state_dir)[external_id]["starts"] == 1

        set_state(state_dir, external_id, "COMPLETED")
        _resume(job_def, instance, child_id)
        assert _run(instance, child_id).status == DagsterRunStatus.SUCCESS
        assert _fetched_ids(instance, child_id) == [external_id]


def _end(instance: dg.DagsterInstance, run_id: str, how: str) -> None:
    run = _run(instance, run_id)
    if how == "canceled":
        instance.report_run_canceled(run)
    elif how == "failed-after-a-stop-request":
        # as when the run passes its maximum runtime
        instance.report_run_canceling(run)
        instance.report_run_failed(_run(instance, run_id))
    else:
        instance.report_run_failed(run)


@pytest.mark.parametrize(
    ("how", "after_launch", "taken_over"),
    [
        # A stopped run's work is cancelled, so a re-execution launches new work.
        ("canceled", "nothing", False),
        ("failed-after-a-stop-request", "nothing", False),
        ("failed", "nothing", True),
        # The host doesn't cancel work whose result was fetched, as before the step failed.
        ("canceled", "result-fetched", True),
        ("failed-after-a-stop-request", "result-fetched", True),
        # A launch after the fetch, as by a retry that reattached, leaves the work to cancel.
        ("canceled", "result-fetched-then-launched-again", False),
        ("failed-after-a-stop-request", "result-fetched-then-launched-again", False),
    ],
)
def test_a_re_execution_takes_over_work_only_from_a_parent_that_was_not_stopped(
    state_dir: str, how: str, after_launch: str, taken_over: bool
):
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        parent_id = job_def.execute_in_process(instance=instance).run_id
        [external_id] = list_external_runs(state_dir)
        if after_launch != "nothing":
            [parent_launch] = _launches(instance, parent_id)
            set_state(state_dir, external_id, "COMPLETED")
            instance.report_dagster_event(
                DagsterEvent.external_run_result_fetched(
                    job_def.name,
                    check.not_none(parent_launch.step_key),
                    parent_launch.external_run_launched_data.handle,
                ),
                parent_id,
            )
            if after_launch == "result-fetched-then-launched-again":
                instance.report_dagster_event(parent_launch, parent_id)
        _end(instance, parent_id, how)

        child_id = _reexecute(job_def, instance, parent_id, from_failure=True)

        [launched] = _launches(instance, child_id)
        data = launched.external_run_launched_data
        assert data.reattached is taken_over
        assert (data.handle.external_run_id == external_id) is taken_over
        assert len(list_external_runs(state_dir)) == (1 if taken_over else 2)


@pytest.mark.parametrize(
    ("stopped_run_took_it_over", "taken_over"),
    [
        # The stopped run's work, which it took over from an older run, is being cancelled.
        (True, False),
        # Work the stopped run never reached is still the older run's to hand on.
        (False, True),
    ],
)
def test_work_a_stopped_run_took_over_is_not_taken_over_again_from_an_older_run(
    state_dir: str, stopped_run_took_it_over: bool, taken_over: bool
):
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        grandparent_id = job_def.execute_in_process(instance=instance).run_id
        _end(instance, grandparent_id, "failed")
        if stopped_run_took_it_over:
            parent_id = _reexecute(job_def, instance, grandparent_id, from_failure=True)
        else:
            parent_id = instance.create_run_for_job(
                job_def,
                parent_run_id=grandparent_id,
                root_run_id=grandparent_id,
                tags={RESUME_RETRY_TAG: "true"},
            ).run_id
        _end(instance, parent_id, "canceled")

        child_id = _reexecute(job_def, instance, parent_id, from_failure=True)

        [launched] = _launches(instance, child_id)
        assert launched.external_run_launched_data.reattached is taken_over


def test_reattached_work_that_failed_is_closed_before_new_work_replaces_it(state_dir: str):
    """The host polls every launch that has no result-fetched event. Without one for the failed
    work, every poll would find it finished and resume the run again.
    """
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        parent = job_def.execute_in_process(instance=instance)
        [external_id] = list_external_runs(state_dir)
        child_id = _reexecute(job_def, instance, parent.run_id, from_failure=True)

        set_state(state_dir, external_id, "FAILED")
        _resume(job_def, instance, child_id)
        assert _run(instance, child_id).status == DagsterRunStatus.SUSPENDED
        _, replacement = _launches(instance, child_id)
        new_id = replacement.external_run_launched_data.handle.external_run_id
        assert new_id != external_id
        events = _events(instance, child_id)
        [closed] = [
            e for e in events if e.event_type == DagsterEventType.EXTERNAL_RUN_RESULT_FETCHED
        ]
        assert closed.external_run_result_fetched_data.handle.external_run_id == external_id
        assert events.index(closed) < events.index(replacement)
        assert closed.message == (
            f"External run {external_id} from fake failed; launching new work in its place."
        )

        set_state(state_dir, new_id, "COMPLETED")
        _resume(job_def, instance, child_id)
        assert _run(instance, child_id).status == DagsterRunStatus.SUCCESS
        assert _fetched_ids(instance, child_id) == [external_id, new_id]


def test_a_re_execution_from_failure_uses_work_that_already_finished(state_dir: str):
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        parent = job_def.execute_in_process(instance=instance)
        [external_id] = list_external_runs(state_dir)
        set_state(state_dir, external_id, "COMPLETED")

        child_id = _reexecute(job_def, instance, parent.run_id, from_failure=True)
        assert _run(instance, child_id).status == DagsterRunStatus.SUCCESS
        assert _fetched_ids(instance, child_id) == [external_id]
        assert list_external_runs(state_dir)[external_id]["starts"] == 1


@pytest.mark.parametrize(
    ("from_failure", "parent_state"),
    [(True, "FAILED"), (False, "RUNNING")],
    ids=["from-failure-after-failed-work", "other-re-execution"],
)
def test_a_re_execution_launches_again(state_dir: str, from_failure: bool, parent_state: str):
    # Failed work is not reattached, and only a re-execution from failure reattaches at all.
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        parent = job_def.execute_in_process(instance=instance)
        [parent_external_id] = list_external_runs(state_dir)
        set_state(state_dir, parent_external_id, parent_state)

        child_id = _reexecute(job_def, instance, parent.run_id, from_failure=from_failure)
        assert _run(instance, child_id).status == DagsterRunStatus.SUSPENDED
        [launched] = _launches(instance, child_id)
        assert launched.external_run_launched_data.handle.external_run_id != parent_external_id
        assert len(list_external_runs(state_dir)) == 2


def test_a_partitioned_asset_records_the_partition_range_it_covers(state_dir: str):
    partitions = dg.StaticPartitionsDefinition(["2026-01", "2026-02", "2026-03"])
    spec = dg.AssetSpec("monthly", partitions_def=partitions)
    job_def = _defs(state_dir, spec=spec).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = job_def.execute_in_process(instance=instance, partition_key="2026-02")
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        [launched] = _launches(instance, result.run_id)
        assert launched.external_run_launched_data.partition_ranges_by_asset_key == {
            dg.AssetKey("monthly"): (dg.PartitionKeyRange("2026-02", "2026-02"),)
        }

        _complete_and_resume(job_def, instance, result.run_id, state_dir)
        assert _materialized_partitions(instance, result.run_id) == ["2026-02"]


# --- a job of plain ops: an external run with no assets --------------------------------------


@dg.op(required_resource_keys={"fake"})
def wait_for_engine(context: dg.OpExecutionContext) -> str | None:
    return _wait_for_engine(context)


@dg.op(required_resource_keys={"fake"}, retry_policy=dg.RetryPolicy(max_retries=1))
def retried_wait_for_engine(context: dg.OpExecutionContext) -> str | None:
    return _wait_for_engine(context)


def _wait_for_engine(context: dg.OpExecutionContext) -> str | None:
    previous = latest_external_run(context, context.resources.fake)
    if previous is None:
        launch_external_run(context, context.resources.fake)
        context.get_step_execution_context().set_suspend_on_exit()
        return None
    connection = context.resources.fake.get_external_run_connection()
    if not connection.poll(previous.handle).is_terminal:
        context.get_step_execution_context().set_suspend_on_exit()
        return None
    fetch_external_run_result(context, context.resources.fake, previous.handle)
    return previous.handle.external_run_id


@dg.op
def report_engine_result(external_id: str) -> str:
    return f"done: {external_id}"


def test_an_op_job_launches_an_external_run_with_no_assets(state_dir: str):
    @dg.job(
        resource_defs={"fake": FakeEngineResource(state_dir=state_dir)},
        executor_def=dg.in_process_executor,
    )
    def engine_job():
        report_engine_result(wait_for_engine())

    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = engine_job.execute_in_process(instance=instance, raise_on_error=False)
        run = _run(instance, result.run_id)
        assert run.status == DagsterRunStatus.SUSPENDED
        [launched] = _launches(instance, run.run_id)
        assert launched.step_key == "wait_for_engine"
        assert launched.external_run_launched_data.partition_ranges_by_asset_key == {}
        assert launched.external_run_launched_data.resource_key == "fake"
        [(external_id, _)] = list_external_runs(state_dir).items()
        assert external_id == f"{run.run_id}_wait_for_engine"

        set_state(state_dir, external_id, "COMPLETED")
        _resume(engine_job, instance, run.run_id)
        assert _run(instance, run.run_id).status == DagsterRunStatus.SUCCESS
        outputs = [e for e in _events(instance, run.run_id) if e.is_successful_output]
        assert [e.step_key for e in outputs] == ["wait_for_engine", "report_engine_result"]
        # The op has no asset to report, so this event is what tells the host it is done.
        assert _fetched_ids(instance, run.run_id) == [external_id]


def test_an_op_retried_after_its_external_run_failed_launches_new_work(state_dir: str):
    @dg.job(
        resource_defs={"fake": FakeEngineResource(state_dir=state_dir)},
        executor_def=dg.in_process_executor,
    )
    def retried_engine_job():
        retried_wait_for_engine()

    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        run_id = retried_engine_job.execute_in_process(instance=instance).run_id
        [first_id] = list_external_runs(state_dir)
        set_state(state_dir, first_id, "FAILED")

        # The resumed attempt reads the failure and the op is retried. The retry's lookup finds no
        # work to continue, so the op launches new work rather than reading the failure again.
        _resume(retried_engine_job, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        first, second = [e.external_run_launched_data.handle for e in _launches(instance, run_id)]
        assert (first.retry_number, second.retry_number) == (0, 1)
        assert second.external_run_id == f"{first_id}_retry-1"

        set_state(state_dir, second.external_run_id, "COMPLETED")
        _resume(retried_engine_job, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUCCESS
        assert _fetched_ids(instance, run_id) == [second.external_run_id]


def test_a_re_execution_from_failure_of_an_op_reattaches(state_dir: str):
    @dg.job(
        resource_defs={"fake": FakeEngineResource(state_dir=state_dir)},
        executor_def=dg.in_process_executor,
    )
    def engine_job():
        report_engine_result(wait_for_engine())

    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        parent = engine_job.execute_in_process(instance=instance, raise_on_error=False)
        [external_id] = list_external_runs(state_dir)

        child_id = _reexecute(engine_job, instance, parent.run_id, from_failure=True)
        [launched] = _launches(instance, child_id)
        assert launched.external_run_launched_data.handle.external_run_id == external_id
        set_state(state_dir, external_id, "COMPLETED")
        _resume(engine_job, instance, child_id)
        assert _run(instance, child_id).status == DagsterRunStatus.SUCCESS
        assert list_external_runs(state_dir)[external_id]["starts"] == 1


@dg.op(required_resource_keys={"fake", "other"})
def launches_through_two_resources(context: dg.OpExecutionContext) -> list[str]:
    launched = [
        launch_external_run(context, context.resources.fake).external_run_id,
        launch_external_run(context, context.resources.other).external_run_id,
    ]
    found = [
        check.not_none(latest_external_run(context, resource)).handle.external_run_id
        for resource in (context.resources.fake, context.resources.other)
    ]
    return [*launched, *found]


def test_the_lookup_finds_the_launch_through_the_resource_it_is_given(state_dir: str):
    @dg.job(
        resource_defs={
            "fake": FakeEngineResource(state_dir=state_dir),
            "other": FakeEngineResource(state_dir=state_dir),
        },
        executor_def=dg.in_process_executor,
    )
    def two_resource_job():
        launches_through_two_resources()

    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = two_resource_job.execute_in_process(instance=instance)
        fake_id, other_id, found_through_fake, found_through_other = result.output_for_node(
            "launches_through_two_resources"
        )
        assert fake_id != other_id
        # The later launch, through "other", is not what the lookup through "fake" returns.
        assert (found_through_fake, found_through_other) == (fake_id, other_id)


@dg.op(required_resource_keys={"fake"})
def launches_twice(context: dg.OpExecutionContext) -> None:
    launch_external_run(context, context.resources.fake)
    launch_external_run(context, context.resources.fake)
    context.get_step_execution_context().set_suspend_on_exit()


def test_two_launches_in_one_attempt_start_two_external_runs(state_dir: str):
    @dg.job(
        resource_defs={"fake": FakeEngineResource(state_dir=state_dir)},
        executor_def=dg.in_process_executor,
    )
    def twice_job():
        launches_twice()

    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = twice_job.execute_in_process(instance=instance)
        ids = [
            e.external_run_launched_data.handle.external_run_id
            for e in _launches(instance, result.run_id)
        ]
        assert ids == [
            f"{result.run_id}_launches_twice",
            f"{result.run_id}_launches_twice_launch-1",
        ]
        assert sorted(list_external_runs(state_dir)) == sorted(ids)


def test_a_step_asks_whether_its_run_can_suspend_once_per_attempt(state_dir: str):
    # In Dagster+ the run worker asks the host, and a step can launch many external runs.
    @dg.job(
        resource_defs={"fake": FakeEngineResource(state_dir=state_dir)},
        executor_def=dg.in_process_executor,
    )
    def twice_job():
        launches_twice()

    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        can_suspend_run = type(instance).can_suspend_run
        with mock.patch.object(
            type(instance), "can_suspend_run", autospec=True, side_effect=can_suspend_run
        ) as asked:
            result = twice_job.execute_in_process(instance=instance)
        assert len(_launches(instance, result.run_id)) == 2
        [call] = asked.call_args_list
        assert call.args[1].run_id == result.run_id


@dg.op(config_schema={"state_dir": str, "with_asset": bool})
def launches_through_a_bare_connection(context: dg.OpExecutionContext) -> None:
    asset_keys = [dg.AssetKey("x")] if context.op_config["with_asset"] else []
    launch_external_run(
        context, FakeConnection(context.op_config["state_dir"]), asset_keys=asset_keys
    )


@pytest.mark.parametrize("with_asset", [False, True], ids=["no-assets", "with-assets"])
def test_a_launch_the_host_could_not_poll_fails_before_starting_any_work(
    state_dir: str, with_asset: bool
):
    # The connection is built in the step, so it is not one of the step's resources, and no step
    # resource provides one for the host to poll through.
    @dg.job(executor_def=dg.in_process_executor)
    def bare_job():
        launches_through_a_bare_connection()

    # Without suspended runs enabled: the configuration error shows before that check.
    with dg.instance_for_test() as instance:
        result = bare_job.execute_in_process(
            instance=instance,
            raise_on_error=False,
            run_config={
                "ops": {
                    "launches_through_a_bare_connection": {
                        "config": {"state_dir": state_dir, "with_asset": with_asset}
                    }
                }
            },
        )
        assert _run(instance, result.run_id).status == DagsterRunStatus.FAILURE
        assert "needs a resource the host can poll the external run through" in (
            _step_failure_message(instance, result.run_id, "launches_through_a_bare_connection")
        )
        assert list_external_runs(state_dir) == {}
        assert _launches(instance, result.run_id) == []


@dg.op(required_resource_keys={"fake"})
def launches_for_an_asset(context: dg.OpExecutionContext) -> None:
    launch_external_run(context, context.resources.fake, asset_keys=[dg.AssetKey("x")])


@pytest.mark.parametrize(
    "overrides, in_cause, error_text",
    [
        # The partition error arrives as the cause of the step failure.
        (SUSPENDED_RUNS_ENABLED, True, "no partition range"),
        # A run that can't suspend fails on that before any partition range is computed.
        ({}, False, "can't suspend"),
    ],
)
def test_a_launch_whose_partition_ranges_raise_starts_no_work(
    state_dir: str,
    monkeypatch: pytest.MonkeyPatch,
    overrides: dict,
    in_cause: bool,
    error_text: str,
):
    # Work started with no launch event would never be polled, and a retry would start it again.
    def _raise(*_args):
        raise Exception("no partition range")

    monkeypatch.setattr(external_run, "_partition_ranges", _raise)

    @dg.job(
        resource_defs={"fake": FakeEngineResource(state_dir=state_dir)},
        executor_def=dg.in_process_executor,
    )
    def asset_launch_job():
        launches_for_an_asset()

    with dg.instance_for_test(overrides=overrides) as instance:
        result = asset_launch_job.execute_in_process(instance=instance, raise_on_error=False)
        assert _run(instance, result.run_id).status == DagsterRunStatus.FAILURE
        error = _step_failure_error(instance, result.run_id, "launches_for_an_asset")
        assert error_text in (check.not_none(error.cause).message if in_cause else error.message)
        assert list_external_runs(state_dir) == {}
        assert _launches(instance, result.run_id) == []


class OtherEngineConnection(FakeConnection):
    engine_name = "other"


@dg.op(config_schema={"state_dir": str}, required_resource_keys={"fake"})
def launches_through_another_engine(context: dg.OpExecutionContext) -> None:
    launch_external_run(context, OtherEngineConnection(context.op_config["state_dir"]))


def test_a_launch_is_not_recorded_under_a_resource_for_another_engine(state_dir: str):
    # The step's one connection resource is for "fake", so polling through it would fail.
    @dg.job(
        resource_defs={"fake": FakeEngineResource(state_dir=state_dir)},
        executor_def=dg.in_process_executor,
    )
    def other_engine_job():
        launches_through_another_engine()

    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = other_engine_job.execute_in_process(
            instance=instance,
            raise_on_error=False,
            run_config={
                "ops": {"launches_through_another_engine": {"config": {"state_dir": state_dir}}}
            },
        )
        assert _run(instance, result.run_id).status == DagsterRunStatus.FAILURE
        assert "whose connection is for fake" in _step_failure_message(
            instance, result.run_id, "launches_through_another_engine"
        )
        assert list_external_runs(state_dir) == {}
        assert _launches(instance, result.run_id) == []


@dg.op(required_resource_keys={"fake"})
def launches_through_its_resources_connection(context: dg.OpExecutionContext) -> None:
    launch_external_run(context, context.resources.fake.get_external_run_connection())
    context.get_step_execution_context().set_suspend_on_exit()


def test_a_connection_is_polled_through_the_one_step_resource_that_provides_one(state_dir: str):
    @dg.job(
        resource_defs={"fake": FakeEngineResource(state_dir=state_dir)},
        executor_def=dg.in_process_executor,
    )
    def connection_job():
        launches_through_its_resources_connection()

    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        result = connection_job.execute_in_process(instance=instance)
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        [launched] = _launches(instance, result.run_id)
        assert launched.external_run_launched_data.resource_key == "fake"


# --- the event and the connection interface ---------------------------------------------------------

HANDLE = ExternalRunLaunchHandle(
    engine_name="fake",
    external_run_id="abc-123",
    step_key="orders_summary",
    retry_number=0,
    launched_at=0.0,
    external_run_url="http://fake.example/runs/abc-123",
    extras={"deployment": "refresh-orders/demo"},
)


@pytest.mark.parametrize("host_checks_during_launch", [False, True], ids=["alone", "host-checks"])
def test_a_run_is_tagged_before_its_launch_is_recorded_and_again_after(
    state_dir: str, host_checks_during_launch: bool
):
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        tag_when_recorded = []
        real_launch, real_report = FakeConnection.launch, instance.report_dagster_event

        def launch(connection, context, **kwargs):
            if host_checks_during_launch:
                # as the host does once the run has ended, as after a forced termination
                instance.add_run_tags(
                    context.run_id, {EXTERNAL_WORK_TAG: EXTERNAL_WORK_CANCEL_CHECKED}
                )
            return real_launch(connection, context, **kwargs)

        def report(event, run_id, *args, **kwargs):
            if event.event_type == DagsterEventType.EXTERNAL_RUN_LAUNCHED:
                tag_when_recorded.append(_run(instance, run_id).tags.get(EXTERNAL_WORK_TAG))
            return real_report(event, run_id, *args, **kwargs)

        with (
            mock.patch.object(FakeConnection, "launch", launch),
            mock.patch.object(instance, "report_dagster_event", side_effect=report),
        ):
            run_id = job_def.execute_in_process(instance=instance).run_id

        # Tagged before the record, so a step stopped right after it leaves the work tagged.
        assert tag_when_recorded == [
            EXTERNAL_WORK_CANCEL_CHECKED if host_checks_during_launch else EXTERNAL_WORK_LAUNCHED
        ]
        # Tagged again after it, so a host check before the record doesn't miss the work.
        assert _run(instance, run_id).tags[EXTERNAL_WORK_TAG] == EXTERNAL_WORK_LAUNCHED


@pytest.mark.parametrize("path", ["launch", "reattach"])
def test_a_step_that_cannot_tag_its_run_first_records_no_work(state_dir: str, path: str):
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        # with reattach, a parent run whose work the re-execution takes over
        parent_id = (
            job_def.execute_in_process(instance=instance).run_id if path == "reattach" else None
        )
        real_add_run_tags = instance.add_run_tags
        writes = 0

        def add_run_tags(run_id, new_tags):
            nonlocal writes
            if EXTERNAL_WORK_TAG in new_tags and run_id != parent_id:
                writes += 1
                if writes == 1:
                    raise Exception("storage unavailable")
            return real_add_run_tags(run_id, new_tags)

        with mock.patch.object(instance, "add_run_tags", side_effect=add_run_tags):
            run_id = (
                job_def.execute_in_process(instance=instance, raise_on_error=False).run_id
                if parent_id is None
                else _reexecute(job_def, instance, parent_id, from_failure=True)
            )

        # Untagged work could never be cancelled, so the step fails before recording any.
        run = _run(instance, run_id)
        assert run.status == DagsterRunStatus.FAILURE
        assert EXTERNAL_WORK_TAG not in run.tags
        assert not _launches(instance, run_id)
        assert [r["starts"] for r in list_external_runs(state_dir).values()] == (
            [] if parent_id is None else [1]
        )
        assert (
            "storage unavailable"
            in _step_failure_error(instance, run_id, "orders_summary").to_string()
        )


def test_a_step_goes_on_if_it_cannot_tag_its_run_again_after_recording_its_work(state_dir: str):
    job_def = _defs(state_dir).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        real_add_run_tags = instance.add_run_tags
        writes = 0

        def add_run_tags(run_id, new_tags):
            nonlocal writes
            if EXTERNAL_WORK_TAG in new_tags:
                writes += 1
                if writes == 2:
                    raise Exception("storage unavailable")
            return real_add_run_tags(run_id, new_tags)

        with mock.patch.object(instance, "add_run_tags", side_effect=add_run_tags):
            result = job_def.execute_in_process(instance=instance)

        # The work is running and recorded, and the tag written before the record stands.
        assert _run(instance, result.run_id).status == DagsterRunStatus.SUSPENDED
        assert _run(instance, result.run_id).tags[EXTERNAL_WORK_TAG] == EXTERNAL_WORK_LAUNCHED
        [warning] = [
            entry.user_message
            for entry in instance.all_logs(result.run_id)
            if "Could not tag the run after recording" in entry.user_message
        ]
        assert "Exception: storage unavailable" in warning


def _capped_page(page: EventLogConnection) -> EventLogConnection:
    # as a capped server read reports: a full page says there may be more
    return EventLogConnection(records=page.records, cursor=page.cursor, has_more=bool(page.records))


def test_a_resumed_step_reads_every_page_of_the_runs_log_to_find_its_launch(state_dir: str):
    job_def = _defs(
        state_dir, extra_assets=[external_asset("fake", dg.AssetSpec("customers_summary"))]
    ).resolve_implicit_global_asset_job_def()
    with dg.instance_for_test(overrides=SUSPENDED_RUNS_ENABLED) as instance:
        run_id = job_def.execute_in_process(instance=instance).run_id
        assert _run(instance, run_id).status == DagsterRunStatus.SUSPENDED
        for external_id in list_external_runs(state_dir):
            set_state(state_dir, external_id, "COMPLETED")

        storage = instance.event_log_storage
        real_read = storage.get_records_for_run
        later_pages = 0

        def one_record_pages(run_id, cursor=None, of_type=None, limit=None, ascending=True):
            nonlocal later_pages
            # only the read of launches alone, the one a resumed step makes
            if of_type not in (
                DagsterEventType.EXTERNAL_RUN_LAUNCHED,
                {DagsterEventType.EXTERNAL_RUN_LAUNCHED},
            ):
                return real_read(run_id, cursor, of_type, limit, ascending)
            if cursor is not None:
                later_pages += 1
            return _capped_page(real_read(run_id, cursor, of_type, 1, ascending))

        # Each step finds its launch, on whichever page it is, so neither launches again.
        with mock.patch.object(storage, "get_records_for_run", side_effect=one_record_pages):
            _resume(job_def, instance, run_id)
        assert _run(instance, run_id).status == DagsterRunStatus.SUCCESS
        assert len(list_external_runs(state_dir)) == 2
        assert later_pages > 0


def test_external_run_launched_event_round_trips():
    data = ExternalRunLaunchedData(
        handle=HANDLE,
        resource_key="fake",
        partition_ranges_by_asset_key={
            dg.AssetKey("a"): [dg.PartitionKeyRange("2026-01", "2026-03")],
            dg.AssetKey("b"): [],
        },
    )
    event = dg.DagsterEvent.external_run_launched("my_job", "orders_summary", data)
    assert event.is_step_event
    assert event.is_external_run_launched
    assert event.asset_key is None
    assert event.external_run_launched_data.asset_keys == (dg.AssetKey("a"), dg.AssetKey("b"))
    round_tripped = dg.deserialize_value(dg.serialize_value(event), dg.DagsterEvent)
    assert round_tripped.external_run_launched_data == data
    assert round_tripped.message == "Launched external run abc-123 via fake."


def test_external_run_result_fetched_event_round_trips():
    event = dg.DagsterEvent.external_run_result_fetched("my_job", "orders_summary", HANDLE)
    assert event.is_step_event
    round_tripped = dg.deserialize_value(dg.serialize_value(event), dg.DagsterEvent)
    assert round_tripped.external_run_result_fetched_data.handle == HANDLE
    assert round_tripped.message == "Fetched the result of external run abc-123 from fake."


def test_external_run_launched_event_rejects_the_wrong_payload():
    with pytest.raises(check.CheckError):
        dg.DagsterEvent(
            event_type_value=DagsterEventType.EXTERNAL_RUN_LAUNCHED.value,
            job_name="my_job",
            event_specific_data=dg.AssetMaterialization("x"),  # type: ignore
        )


def test_fetch_result_on_running_handle_raises(state_dir: str):
    connection = FakeConnection(state_dir)
    context = dg.build_asset_context()
    handle = connection.launch(context, idempotency_key="run:step")
    assert handle.step_key == "" and handle.engine_name == "fake"
    assert not connection.poll(handle).is_terminal
    with pytest.raises(dg.DagsterInvariantViolationError, match="still running"):
        connection.fetch_result(context, handle)
    connection.cancel(handle)
    assert connection.poll(handle).state == ExternalRunState.FAILED
    assert ExternalRunStatus(state=ExternalRunState.COMPLETED).is_terminal


def test_the_helpers_take_a_connection_or_a_resource_that_provides_one(state_dir: str):
    connection = FakeConnection(state_dir)
    assert external_run_connection_from(connection) is connection
    from_resource = external_run_connection_from(FakeEngineResource(state_dir=state_dir))
    assert isinstance(from_resource, FakeConnection)
    assert from_resource.state_dir == state_dir
    # A Pipes client that does not consume a connection provides none.
    assert dg.PipesSubprocessClient().get_external_run_connection() is None
    with pytest.raises(dg.Failure, match="Expected an external-run connection"):
        external_run_connection_from(dg.PipesSubprocessClient())


def test_engine_name_is_inherited_from_an_ancestor_that_chose_one():
    class Named(FakeConnection):
        engine_name = "engine"

    class Unnamed(Named):
        pass

    class Renamed(Named):
        engine_name = "other"

    class Defaulted(ExternalRunConnection):
        pass

    class FromDefault(Defaulted):
        pass

    assert Unnamed.engine_name == "engine"
    assert Renamed.engine_name == "other"
    assert Defaulted.engine_name == "Defaulted"
    # the parent's name was itself a default, so the subclass gets its own
    assert FromDefault.engine_name == "FromDefault"
