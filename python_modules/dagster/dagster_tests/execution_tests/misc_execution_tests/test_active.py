import math
import tempfile
import time
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager

import dagster as dg
import pytest
from dagster._check import CheckError
from dagster._core.errors import DagsterExecutionInterruptedError
from dagster._core.events import DagsterEventType, EngineEventData
from dagster._core.execution.api import create_execution_plan
from dagster._core.execution.plan.active import ActiveExecution
from dagster._core.execution.plan.instance_concurrency_context import InstanceConcurrencyContext
from dagster._core.execution.plan.objects import StepRetryData, StepSuccessData, StepSuspendedData
from dagster._core.execution.plan.outputs import StepOutputData, StepOutputHandle
from dagster._core.execution.plan.step import ExecutionStep
from dagster._core.execution.retries import RetryMode
from dagster._core.storage.tags import GLOBAL_CONCURRENCY_TAG
from dagster._core.utils import make_new_run_id
from dagster._utils.error import SerializableErrorInfo


def rebuild(
    active_execution: ActiveExecution, events: Iterable[dg.DagsterEvent]
) -> Sequence[ExecutionStep]:
    """Replay events and return the steps possibly in flight. Every event, replayed or skipped,
    must be yielded back in order, since the executor passes them on to the run's event stream.
    """
    events = list(events)
    replay = active_execution.rebuild_from_events(events)
    yielded = []
    while True:
        try:
            yielded.append(next(replay))
        except StopIteration as done:
            assert yielded == events
            return done.value


def define_foo_job():
    @dg.op
    def foo_op():
        pass

    @dg.job
    def foo_job():
        foo_op()

    return foo_job


def test_recover_with_step_in_flight():
    foo_job = define_foo_job()

    with dg.instance_for_test():
        with pytest.raises(
            dg.DagsterInvariantViolationError,
            match="Execution finished without completing the execution plan",
        ):
            with create_execution_plan(foo_job).start(RetryMode.DISABLED) as active_execution:
                steps = active_execution.get_steps_to_execute()
                assert len(steps) == 1
                step_1 = steps[0]
                assert step_1.key == "foo_op"

                active_execution.handle_event(
                    dg.DagsterEvent(
                        DagsterEventType.STEP_START.value,
                        job_name=foo_job.name,
                        step_key=step_1.key,
                    )
                )

        # CRASH!- we've closed the active execution. Now we recover, spinning up a new one

        with create_execution_plan(foo_job).start(RetryMode.DISABLED) as active_execution:
            possibly_in_flight_steps = rebuild(
                active_execution,
                [
                    dg.DagsterEvent(
                        DagsterEventType.STEP_START.value,
                        job_name=foo_job.name,
                        step_key=step_1.key,
                    )
                ],
            )
            assert possibly_in_flight_steps == [step_1]

            assert not active_execution.get_steps_to_execute()

            active_execution.handle_event(
                dg.DagsterEvent(
                    DagsterEventType.STEP_SUCCESS.value,
                    job_name=foo_job.name,
                    event_specific_data=StepSuccessData(duration_ms=10.0),
                    step_key=step_1.key,
                )
            )


def define_two_op_job():
    @dg.op
    def foo_op():
        pass

    @dg.op
    def bar_op(_data):
        pass

    @dg.job
    def two_op_job():
        bar_op(foo_op())

    return two_op_job


def test_recover_in_between_steps():
    two_op_job = define_two_op_job()

    events = [
        dg.DagsterEvent(
            DagsterEventType.STEP_START.value,
            job_name=two_op_job.name,
            step_key="foo_op",
        ),
        dg.DagsterEvent(
            DagsterEventType.STEP_OUTPUT.value,
            job_name=two_op_job.name,
            event_specific_data=StepOutputData(
                StepOutputHandle(step_key="foo_op", output_name="result")
            ),
            step_key="foo_op",
        ),
        dg.DagsterEvent(
            DagsterEventType.STEP_SUCCESS.value,
            job_name=two_op_job.name,
            event_specific_data=StepSuccessData(duration_ms=10.0),
            step_key="foo_op",
        ),
    ]

    with dg.instance_for_test():
        with pytest.raises(
            dg.DagsterInvariantViolationError,
            match="Execution finished without completing the execution plan",
        ):
            with create_execution_plan(two_op_job).start(RetryMode.DISABLED) as active_execution:
                steps = active_execution.get_steps_to_execute()
                assert len(steps) == 1
                step_1 = steps[0]
                assert step_1.key == "foo_op"

                active_execution.handle_event(events[0])
                active_execution.handle_event(events[1])
                active_execution.handle_event(events[2])

        # CRASH!- we've closed the active execution. Now we recover, spinning up a new one

        with create_execution_plan(two_op_job).start(RetryMode.DISABLED) as active_execution:
            possibly_in_flight_steps = rebuild(active_execution, events)
            assert len(possibly_in_flight_steps) == 1
            step_2 = possibly_in_flight_steps[0]
            assert step_2.key == "bar_op"

            assert not active_execution.get_steps_to_execute()

            active_execution.handle_event(
                dg.DagsterEvent(
                    DagsterEventType.STEP_START.value,
                    job_name=two_op_job.name,
                    step_key="bar_op",
                )
            )
            active_execution.handle_event(
                dg.DagsterEvent(
                    DagsterEventType.STEP_SUCCESS.value,
                    job_name=two_op_job.name,
                    event_specific_data=StepSuccessData(duration_ms=10.0),
                    step_key="bar_op",
                )
            )


def define_concurrency_job(use_tags):
    if use_tags:
        tags = {GLOBAL_CONCURRENCY_TAG: "foo"}
        concurrency_kwarg = None
    else:
        tags = None
        concurrency_kwarg = "foo"

    @dg.op(tags=tags, pool=concurrency_kwarg)
    def foo_op():
        pass

    @dg.op(tags=tags, pool=concurrency_kwarg)
    def bar_op():
        pass

    @dg.job
    def foo_job():
        foo_op()
        bar_op()

    return foo_job


@pytest.mark.parametrize("use_tags", [True, False])
def test_active_concurrency(use_tags):
    foo_job = define_concurrency_job(use_tags)
    run_id = make_new_run_id()

    with tempfile.TemporaryDirectory() as temp_dir:
        with dg.instance_for_test(
            overrides={
                "event_log_storage": {
                    "module": "dagster._utils.test",
                    "class": "ConcurrencyEnabledSqliteTestEventLogStorage",
                    "config": {"base_dir": temp_dir},
                },
                "concurrency": {
                    "pools": {"granularity": "op"},
                },
            }
        ) as instance:
            assert instance.event_log_storage.supports_global_concurrency_limits

            instance.event_log_storage.set_concurrency_slots("foo", 1)
            run = instance.create_run_for_job(foo_job, run_id=run_id)

            with pytest.raises(
                dg.DagsterInvariantViolationError,
                match="Execution finished without completing the execution plan",
            ):
                with InstanceConcurrencyContext(instance, run) as instance_concurrency_context:
                    with create_execution_plan(foo_job).start(
                        RetryMode.DISABLED,
                        instance_concurrency_context=instance_concurrency_context,
                    ) as active_execution:
                        steps = active_execution.get_steps_to_execute()
                        assert len(steps) == 1
                        step_1 = steps[0]

                        foo_info = instance.event_log_storage.get_concurrency_info("foo")
                        assert foo_info.active_slot_count == 1
                        assert foo_info.active_run_ids == {run_id}
                        assert foo_info.pending_step_count == 1
                        assert foo_info.assigned_step_count == 1

                        active_execution.handle_event(
                            dg.DagsterEvent(
                                DagsterEventType.STEP_START.value,
                                job_name=foo_job.name,
                                step_key=step_1.key,
                            )
                        )

            foo_info = instance.event_log_storage.get_concurrency_info("foo")
            assert foo_info.active_slot_count == 1
            assert foo_info.active_run_ids == {run_id}
            assert foo_info.pending_step_count == 0
            assert foo_info.assigned_step_count == 1


class MockInstanceConcurrencyContext(InstanceConcurrencyContext):
    def __init__(self, interval: float):
        self._interval = interval
        self._pending_timeouts = defaultdict(float)
        self._pending_claims = set()

    @property
    def global_concurrency_keys(self) -> set[str]:
        return {"foo"}

    def claim(self, concurrency_key: str, step_key: str, priority: int = 0):  # ty: ignore[incompatible-method-override, lost-keyword-for-regular-parameter]
        self._pending_claims.add(step_key)
        return False

    def interval_to_next_pending_claim_check(self) -> float:
        return self._interval

    def pending_claim_steps(self) -> list[str]:
        return list(self._pending_claims)

    def has_pending_claims(self) -> bool:
        return len(self._pending_claims) > 0

    def free_step(self, step_key) -> None:
        pass


def define_concurrency_retry_job(use_tags):
    if use_tags:
        tags = {GLOBAL_CONCURRENCY_TAG: "foo"}
        concurrency_kwarg = None
    else:
        tags = None
        concurrency_kwarg = "foo"

    @dg.op(tags=tags, pool=concurrency_kwarg)
    def foo_op():
        pass

    @dg.op
    def bar_op():
        pass

    @dg.job
    def foo_job():
        foo_op()
        bar_op()

    return foo_job


@pytest.mark.parametrize("use_tags", [True, False])
def test_active_concurrency_sleep(use_tags):
    instance_concurrency_context = MockInstanceConcurrencyContext(2.0)
    foo_job = define_concurrency_retry_job(use_tags)
    with pytest.raises(dg.DagsterExecutionInterruptedError):
        with create_execution_plan(foo_job).start(
            RetryMode.ENABLED,
            instance_concurrency_context=instance_concurrency_context,
        ) as active_execution:
            steps = active_execution.get_steps_to_execute()

            assert len(steps) == 1
            step = steps[0]
            assert step.key == "bar_op"

            # start the step
            active_execution.handle_event(
                dg.DagsterEvent(
                    DagsterEventType.STEP_START.value,
                    job_name=foo_job.name,
                    step_key=step.key,
                )
            )

            assert instance_concurrency_context.has_pending_claims()
            assert math.isclose(active_execution.sleep_interval(), 2.0, abs_tol=0.1)

            error_info = SerializableErrorInfo("Exception", [], None)

            # retry the step
            active_execution.handle_event(
                dg.DagsterEvent(
                    DagsterEventType.STEP_UP_FOR_RETRY.value,
                    job_name=foo_job.name,
                    step_key=step.key,
                    event_specific_data=StepRetryData(error=error_info, seconds_to_wait=1),
                )
            )
            assert math.isclose(active_execution.sleep_interval(), 1.0, abs_tol=0.1)
            active_execution.mark_interrupted()

    instance_concurrency_context = MockInstanceConcurrencyContext(2.0)
    with pytest.raises(dg.DagsterExecutionInterruptedError):
        with create_execution_plan(foo_job).start(
            RetryMode.ENABLED,
            instance_concurrency_context=instance_concurrency_context,
        ) as active_execution:
            steps = active_execution.get_steps_to_execute()

            assert len(steps) == 1
            step = steps[0]
            assert step.key == "bar_op"

            # start the step
            active_execution.handle_event(
                dg.DagsterEvent(
                    DagsterEventType.STEP_START.value,
                    job_name=foo_job.name,
                    step_key=step.key,
                )
            )

            assert instance_concurrency_context.has_pending_claims()
            assert math.isclose(active_execution.sleep_interval(), 2.0, abs_tol=0.1)

            error_info = SerializableErrorInfo("Exception", [], None)

            # retry the step
            active_execution.handle_event(
                dg.DagsterEvent(
                    DagsterEventType.STEP_UP_FOR_RETRY.value,
                    job_name=foo_job.name,
                    step_key=step.key,
                    event_specific_data=StepRetryData(error=error_info, seconds_to_wait=3),
                )
            )
            assert math.isclose(active_execution.sleep_interval(), 2.0, abs_tol=0.1)
            active_execution.mark_interrupted()


@pytest.mark.parametrize("use_tags", [True, False])
def test_active_concurrency_changing_default(use_tags):
    foo_job = define_concurrency_job(use_tags)
    run_id = make_new_run_id()

    with tempfile.TemporaryDirectory() as temp_dir:
        overrides = {
            "event_log_storage": {
                "module": "dagster._utils.test",
                "class": "ConcurrencyEnabledSqliteTestEventLogStorage",
                "config": {"base_dir": temp_dir},
            },
        }
        if not use_tags:
            # pools will use run granularity if the granularity is not specified, so test that
            # by specifying it
            overrides["concurrency"] = {"pools": {"granularity": "op"}}
        with dg.instance_for_test(overrides=overrides) as instance:
            assert instance.event_log_storage.supports_global_concurrency_limits

            instance.event_log_storage.set_concurrency_slots("foo", 0)
            run = instance.create_run_for_job(foo_job, run_id=run_id)

            with InstanceConcurrencyContext(instance, run) as instance_concurrency_context:
                with create_execution_plan(foo_job).start(
                    RetryMode.DISABLED,
                    instance_concurrency_context=instance_concurrency_context,
                ) as active_execution:
                    steps = active_execution.get_steps_to_execute()
                    assert len(steps) == 0

                    assert instance_concurrency_context.has_pending_claims()
                    instance.event_log_storage.delete_concurrency_limit("foo")

                    time.sleep(1)

                    steps = active_execution.get_steps_to_execute()
                    assert len(steps) == 2

                    assert not instance_concurrency_context.has_pending_claims()

                    step_1, step_2 = steps
                    active_execution.handle_event(
                        dg.DagsterEvent(
                            DagsterEventType.STEP_START.value,
                            job_name=foo_job.name,
                            step_key=step_1.key,
                        )
                    )
                    active_execution.handle_event(
                        dg.DagsterEvent(
                            DagsterEventType.STEP_SUCCESS.value,
                            job_name=foo_job.name,
                            step_key=step_1.key,
                            event_specific_data=StepSuccessData(duration_ms=1.0),
                        )
                    )
                    active_execution.handle_event(
                        dg.DagsterEvent(
                            DagsterEventType.STEP_START.value,
                            job_name=foo_job.name,
                            step_key=step_2.key,
                        )
                    )
                    active_execution.handle_event(
                        dg.DagsterEvent(
                            DagsterEventType.STEP_SUCCESS.value,
                            job_name=foo_job.name,
                            step_key=step_2.key,
                            event_specific_data=StepSuccessData(duration_ms=1.0),
                        )
                    )


def test_recover_replays_every_step_event_with_the_full_plan():
    """Crash recovery has the run's full plan, so no step event is skipped on replay.

    Run-level events carry no step key and fall through ``handle_event`` untouched, as before.
    An event for a step the plan does not know still trips the in-flight invariant, which proves
    the replay is not silently dropping events on this path.
    """
    two_op_job = define_two_op_job()
    run_level = dg.DagsterEvent(
        DagsterEventType.ENGINE_EVENT.value,
        job_name=two_op_job.name,
        event_specific_data=EngineEventData(),
    )
    foo_start = dg.DagsterEvent(
        DagsterEventType.STEP_START.value, job_name=two_op_job.name, step_key="foo_op"
    )
    foo_output = dg.DagsterEvent(
        DagsterEventType.STEP_OUTPUT.value,
        job_name=two_op_job.name,
        event_specific_data=StepOutputData(
            StepOutputHandle(step_key="foo_op", output_name="result")
        ),
        step_key="foo_op",
    )
    foo_success = dg.DagsterEvent(
        DagsterEventType.STEP_SUCCESS.value,
        job_name=two_op_job.name,
        event_specific_data=StepSuccessData(duration_ms=10.0),
        step_key="foo_op",
    )
    stranger_success = dg.DagsterEvent(
        DagsterEventType.STEP_SUCCESS.value,
        job_name=two_op_job.name,
        event_specific_data=StepSuccessData(duration_ms=10.0),
        step_key="not_in_this_plan",
    )

    with dg.instance_for_test():
        plan = create_execution_plan(two_op_job)
        assert not plan.known_state.retries_before_suspending
        with plan.start(RetryMode.DISABLED) as active_execution:
            [bar] = rebuild(active_execution, [run_level, foo_start, foo_output, foo_success])
            assert bar.key == "bar_op"
            active_execution.handle_event(
                dg.DagsterEvent(
                    DagsterEventType.STEP_START.value, job_name=two_op_job.name, step_key="bar_op"
                )
            )
            active_execution.handle_event(
                dg.DagsterEvent(
                    DagsterEventType.STEP_SUCCESS.value,
                    job_name=two_op_job.name,
                    event_specific_data=StepSuccessData(duration_ms=10.0),
                    step_key="bar_op",
                )
            )

        with pytest.raises(CheckError, match="not known to be in flight"):
            with create_execution_plan(two_op_job).start(RetryMode.DISABLED) as active_execution:
                rebuild(active_execution, [stranger_success])


def test_recovery_keeps_a_retry_wait_the_log_ends_in_and_ends_one_the_retry_started_after():
    foo_job = define_foo_job()
    error_info = SerializableErrorInfo("Exception", [], None)

    def event(event_type: DagsterEventType, data=None) -> dg.DagsterEvent:
        return dg.DagsterEvent(
            event_type.value, job_name=foo_job.name, step_key="foo_op", event_specific_data=data
        )

    waiting = [
        event(DagsterEventType.STEP_START),
        event(
            DagsterEventType.STEP_UP_FOR_RETRY,
            StepRetryData(error=error_info, seconds_to_wait=600),
        ),
    ]
    with dg.instance_for_test():
        # The worker was replaced during the wait: the step waits again rather than retry now.
        with pytest.raises(DagsterExecutionInterruptedError, match="Steps waiting to retry"):
            with create_execution_plan(foo_job).start(RetryMode.ENABLED) as active_execution:
                assert rebuild(active_execution, waiting) == []
                assert active_execution.get_steps_to_execute() == []
                assert active_execution.sleep_interval() > 500
                active_execution.mark_interrupted()

        # The retry ran after the wait, so replaying it does not wait.
        with create_execution_plan(foo_job).start(RetryMode.ENABLED) as active_execution:
            rebuild(
                active_execution,
                [
                    *waiting,
                    event(DagsterEventType.STEP_RESTARTED),
                    event(DagsterEventType.STEP_SUCCESS, StepSuccessData(duration_ms=10.0)),
                ],
            )
            assert active_execution.is_complete()


@contextmanager
def _instance_with_one_slot_in_pool_foo() -> Iterator[dg.DagsterInstance]:
    with tempfile.TemporaryDirectory() as temp_dir:
        with dg.instance_for_test(
            overrides={
                "event_log_storage": {
                    "module": "dagster._utils.test",
                    "class": "ConcurrencyEnabledSqliteTestEventLogStorage",
                    "config": {"base_dir": temp_dir},
                },
                "concurrency": {"pools": {"granularity": "op"}},
            }
        ) as instance:
            instance.event_log_storage.set_concurrency_slots("foo", 1)
            yield instance


def _pooled_job() -> dg.JobDefinition:
    @dg.op(pool="foo")
    def pooled_op():
        pass

    @dg.job
    def pooled_job():
        pooled_op()

    return pooled_job


def _pooled_op_event(event_type: DagsterEventType) -> dg.DagsterEvent:
    data = {
        DagsterEventType.STEP_SUSPENDED: StepSuspendedData(duration_ms=1.0),
        DagsterEventType.STEP_SUCCESS: StepSuccessData(duration_ms=1.0),
    }.get(event_type)
    return dg.DagsterEvent(
        event_type.value, job_name="pooled_job", step_key="pooled_op", event_specific_data=data
    )


def _active_slots(instance: dg.DagsterInstance) -> int:
    return instance.event_log_storage.get_concurrency_info("foo").active_slot_count


@pytest.mark.parametrize(
    "replayed, in_flight_after_replay",
    [
        pytest.param(
            [
                DagsterEventType.STEP_START,
                DagsterEventType.STEP_SUSPENDED,
                DagsterEventType.STEP_RESUMED,
            ],
            True,
            id="log_ends_in_the_resumed_attempt",
        ),
        pytest.param(
            [DagsterEventType.STEP_START, DagsterEventType.STEP_SUSPENDED],
            False,
            id="log_ends_suspended",
        ),
    ],
)
def test_a_replayed_suspension_keeps_the_steps_concurrency_slot(
    replayed: list[DagsterEventType], in_flight_after_replay: bool
):
    """The step holds its slot from the replay until it finishes, whether it is still running in
    the worker that resumed it or runs again in this one.
    """
    job = _pooled_job()
    with _instance_with_one_slot_in_pool_foo() as instance:
        run = instance.create_run_for_job(job)
        with InstanceConcurrencyContext(instance, run) as concurrency_context:
            with create_execution_plan(job).start(
                RetryMode.DISABLED, instance_concurrency_context=concurrency_context
            ) as active_execution:
                in_flight = rebuild(active_execution, [_pooled_op_event(t) for t in replayed])
                if in_flight_after_replay:
                    assert [step.key for step in in_flight] == ["pooled_op"]
                else:
                    assert in_flight == []
                    [step] = active_execution.get_steps_to_execute()
                    assert step.key == "pooled_op"
                    active_execution.handle_event(_pooled_op_event(DagsterEventType.STEP_START))
                assert _active_slots(instance) == 1

                active_execution.handle_event(_pooled_op_event(DagsterEventType.STEP_SUCCESS))
                assert _active_slots(instance) == 0


def test_a_suspension_in_this_worker_frees_the_steps_concurrency_slot():
    job = _pooled_job()
    with _instance_with_one_slot_in_pool_foo() as instance:
        run = instance.create_run_for_job(job)
        with InstanceConcurrencyContext(instance, run) as concurrency_context:
            with create_execution_plan(job).start(
                RetryMode.DISABLED, instance_concurrency_context=concurrency_context
            ) as active_execution:
                [step] = active_execution.get_steps_to_execute()
                assert step.key == "pooled_op"
                active_execution.handle_event(_pooled_op_event(DagsterEventType.STEP_START))
                assert _active_slots(instance) == 1

                active_execution.handle_event(_pooled_op_event(DagsterEventType.STEP_SUSPENDED))
                assert _active_slots(instance) == 0
