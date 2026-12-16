import os
from unittest import mock

import dagster as dg
import pytest
from dagster import (
    DagsterEventType,
    _check as check,
)
from dagster._core.definitions.executor_definition import in_process_executor
from dagster._core.definitions.job_base import InMemoryJob
from dagster._core.events import PIPELINE_RUN_STATUS_TO_EVENT_TYPE, RunFailureReason
from dagster._core.events.log import EventLogEntry, construct_event_logger
from dagster._core.execution.api import (
    create_execution_plan,
    execute_plan_iterator,
    execute_run,
    execute_run_iterator,
)
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.snowflake_partner import (
    SNOWFLAKE_PARTNER_CONNECTION_IDENTIFIER,
    SNOWFLAKE_PARTNER_ENV_VAR,
)
from dagster._core.storage.dagster_run import DagsterRunStatus
from dagster._core.storage.tags import RESUME_ATTEMPT_NUMBER_TAG
from dagster._core.test_utils import create_run_for_test
from dagster._grpc.impl import core_execute_run


@dg.resource
def resource_a(context):
    context.log.info("CALLING A")
    yield "A"
    context.log.info("CLEANING A")
    yield  # add the second yield here to test teardown generator exit handling


@dg.resource
def resource_b(context):
    context.log.info("CALLING B")
    yield "B"
    context.log.info("CLEANING B")
    yield  # add the second yield here to test teardown generator exit handling


@dg.op(required_resource_keys={"a", "b"})
def resource_op(_):
    return "A"


@dg.op
def simple_op():
    pass


@dg.job
def simple_job():
    simple_op()


def test_execute_run_iterator():
    records: list[dg.EventLogEntry] = []

    def event_callback(record: EventLogEntry) -> None:
        assert isinstance(record, dg.EventLogEntry)
        records.append(record)

    with dg.instance_for_test() as instance:
        job_def = dg.GraphDefinition(
            name="basic_resource_job",
            node_defs=[resource_op],
        ).to_job(
            resource_defs={"a": resource_a, "b": resource_b},
            logger_defs={"callback": construct_event_logger(event_callback)},
            executor_def=in_process_executor,
        )
        dagster_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"loggers": {"callback": {}}},
        )

        iterator = execute_run_iterator(
            InMemoryJob(job_def),
            dagster_run,
            instance=instance,
            # reconstructable(job_def), dagster_run, instance=instance
        )

        event_type = None
        while event_type != "STEP_START":
            event = next(iterator)
            event_type = event.event_type_value

        iterator.close()  # ty: ignore[missing-attribute]
        events = [record.dagster_event for record in records if record.is_dagster_event]
        messages = [record.user_message for record in records if not record.is_dagster_event]
        job_failure_events = [event for event in events if event.is_job_failure]  # ty: ignore[missing-attribute, missing-union-attribute]
        assert len(job_failure_events) == 1
        assert "GeneratorExit" in job_failure_events[0].job_failure_data.error.message  # ty: ignore[missing-attribute, missing-union-attribute]
        assert len([message for message in messages if message == "CLEANING A"]) > 0
        assert len([message for message in messages if message == "CLEANING B"]) > 0

        dagster_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"loggers": {"callback": {}}},
        ).with_status(DagsterRunStatus.SUCCESS)

        events = list(execute_run_iterator(InMemoryJob(job_def), dagster_run, instance=instance))

        assert any(
            [
                "Ignoring a run worker that started after the run had already finished." in event
                for event in events
            ]
        )

        with dg.instance_for_test(
            overrides={
                "run_launcher": {
                    "module": "dagster_tests.daemon_tests.test_monitoring_daemon",
                    "class": "MockRunLauncher",
                },
                "run_monitoring": {"enabled": True, "max_resume_run_attempts": 3},
            }
        ) as run_monitoring_instance:
            dagster_run = instance.create_run_for_job(
                job_def=job_def,
                run_config={"loggers": {"callback": {}}},
            ).with_status(DagsterRunStatus.CANCELING)

            event = next(
                execute_run_iterator(
                    InMemoryJob(job_def),
                    dagster_run,
                    instance=run_monitoring_instance,
                )
            )
            assert event.message is not None
            assert (
                "Ignoring a duplicate run that was started from somewhere other than the run"
                " monitor daemon" in event.message
            )

            with pytest.raises(
                check.CheckError,
                match=r"in state DagsterRunStatus.CANCELING, expected STARTED, STARTING or SUSPENDED "
                r"because it's resuming from a run worker failure or a suspension",
            ):
                execute_run_iterator(
                    InMemoryJob(job_def),
                    dagster_run,
                    instance=run_monitoring_instance,
                    resume_mode=ResumeMode.FAILURE,
                )

        dagster_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"loggers": {"callback": {}}},
        ).with_status(DagsterRunStatus.CANCELED)

        events = list(execute_run_iterator(InMemoryJob(job_def), dagster_run, instance=instance))

        assert len(events) == 1
        assert (
            events[0].message
            == "Not starting execution since the run was canceled before execution could start"
        )


def test_restart_running_run_worker():
    def event_callback(_record):
        pass

    with dg.instance_for_test() as instance:
        job_def = dg.GraphDefinition(
            name="basic_resource_pipeline",
            node_defs=[resource_op],
        ).to_job(
            resource_defs={"a": resource_a, "b": resource_b},
            logger_defs={"callback": construct_event_logger(event_callback)},
        )
        dagster_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"loggers": {"callback": {}}},
        ).with_status(DagsterRunStatus.STARTED)

        events = list(execute_run_iterator(InMemoryJob(job_def), dagster_run, instance=instance))

        assert any(
            [
                f"{dagster_run.job_name} ({dagster_run.run_id}) started a new run worker"  # ty: ignore[unsupported-operator]
                " while the run was already in state DagsterRunStatus.STARTED. " in event.message
                for event in events
            ]
        )
        assert any(
            [
                event
                and event.is_run_failure
                and event.job_failure_data.failure_reason == RunFailureReason.RUN_WORKER_RESTART
                for event in events
            ]
        )

        assert instance.get_run_by_id(dagster_run.run_id).status == DagsterRunStatus.FAILURE  # ty: ignore[missing-attribute, missing-union-attribute]


def test_start_run_worker_after_run_failure():
    def event_callback(_record):
        pass

    with dg.instance_for_test() as instance:
        job_def = dg.GraphDefinition(
            name="basic_resource_pipeline",
            node_defs=[resource_op],
        ).to_job(
            resource_defs={"a": resource_a, "b": resource_b},
            logger_defs={"callback": construct_event_logger(event_callback)},
        )
        dagster_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"loggers": {"callback": {}}},
        ).with_status(DagsterRunStatus.FAILURE)

        event = next(execute_run_iterator(InMemoryJob(job_def), dagster_run, instance=instance))
        assert event.message is not None
        assert (
            "Ignoring a run worker that started after the run had already finished."
            in event.message
        )


def test_execute_canceled_state():
    def event_callback(_record):
        pass

    with dg.instance_for_test() as instance:
        job_def = dg.GraphDefinition(
            name="basic_resource_pipeline",
            node_defs=[resource_op],
        ).to_job(
            resource_defs={"a": resource_a, "b": resource_b},
            logger_defs={"callback": construct_event_logger(event_callback)},
        )
        dagster_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"loggers": {"callback": {}}},
        ).with_status(DagsterRunStatus.CANCELED)

        with pytest.raises(dg.DagsterInvariantViolationError):
            execute_run(
                InMemoryJob(job_def),
                dagster_run,
                instance=instance,
            )

        logs = instance.all_logs(dagster_run.run_id)

        assert len(logs) == 1
        assert (
            "Not starting execution since the run was canceled before execution could start"
            in logs[0].message
        )

        iter_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"loggers": {"callback": {}}},
        ).with_status(DagsterRunStatus.CANCELED)

        iter_events = list(execute_run_iterator(InMemoryJob(job_def), iter_run, instance=instance))

        assert len(iter_events) == 1
        assert iter_events[0].message is not None
        assert (
            "Not starting execution since the run was canceled before execution could start"
            in iter_events[0].message
        )


def test_execute_run_bad_state():
    records = []

    def event_callback(record):
        assert isinstance(record, dg.EventLogEntry)
        records.append(record)

    with dg.instance_for_test() as instance:
        job_def = dg.GraphDefinition(
            name="basic_resource_pipeline",
            node_defs=[resource_op],
        ).to_job(
            resource_defs={"a": resource_a, "b": resource_b},
            logger_defs={"callback": construct_event_logger(event_callback)},
        )
        dagster_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"loggers": {"callback": {}}},
        ).with_status(DagsterRunStatus.SUCCESS)

        with pytest.raises(
            check.CheckError,
            match=rf"Run basic_resource_pipeline \({dagster_run.run_id}\) in state"
            r" DagsterRunStatus.SUCCESS, expected NOT_STARTED or STARTING",
        ):
            execute_run(InMemoryJob(job_def), dagster_run, instance=instance)


def test_execute_plan_iterator():
    records = []

    def event_callback(record):
        assert isinstance(record, dg.EventLogEntry)
        records.append(record)

    with dg.instance_for_test() as instance:
        job_def = dg.GraphDefinition(
            name="basic_resource_pipeline",
            node_defs=[resource_op],
        ).to_job(
            resource_defs={"a": resource_a, "b": resource_b},
            logger_defs={"callback": construct_event_logger(event_callback)},
        )
        run_config = {"loggers": {"callback": {}}}

        execution_plan = create_execution_plan(job_def, run_config=run_config)
        dagster_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"loggers": {"callback": {}}},
            execution_plan=execution_plan,
        )

        iterator = execute_plan_iterator(
            execution_plan,
            InMemoryJob(job_def),
            dagster_run,
            instance,
            run_config=run_config,
        )

        event_type = None
        while event_type != "STEP_START":
            event = next(iterator)
            event_type = event.event_type_value

        iterator.close()  # ty: ignore[missing-attribute]
        messages = [record.user_message for record in records if not record.is_dagster_event]
        assert len([message for message in messages if message == "CLEANING A"]) > 0
        assert len([message for message in messages if message == "CLEANING B"]) > 0


def test_core_execute_run_sets_snowflake_partner_env_var(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(SNOWFLAKE_PARTNER_ENV_VAR, raising=False)

    with dg.instance_for_test() as instance:
        run = instance.create_run_for_job(job_def=simple_job, run_config={})
        list(core_execute_run(dg.reconstructable(simple_job), run, instance, inject_env_vars=False))

    assert os.environ[SNOWFLAKE_PARTNER_ENV_VAR] == SNOWFLAKE_PARTNER_CONNECTION_IDENTIFIER


def test_core_execute_run_preserves_snowflake_partner_env_var(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(SNOWFLAKE_PARTNER_ENV_VAR, "CustomerApp")

    with dg.instance_for_test() as instance:
        run = instance.create_run_for_job(job_def=simple_job, run_config={})
        list(core_execute_run(dg.reconstructable(simple_job), run, instance, inject_env_vars=False))

    assert os.environ[SNOWFLAKE_PARTNER_ENV_VAR] == "CustomerApp"


def test_run_fails_while_loading_code():
    with dg.instance_for_test() as instance:
        recon_job = dg.reconstructable(simple_job)
        run = instance.create_run_for_job(
            job_def=simple_job,
            run_config={},
        )

        gen_execute_run = core_execute_run(recon_job, run, instance, inject_env_vars=False)

        # Run is moved to failure while the code is still loading
        instance.run_storage.handle_run_event(
            run.run_id,  # fail one after two has fails and three has succeeded
            dg.DagsterEvent(
                message="run monitoring killed it",
                event_type_value=DagsterEventType.PIPELINE_FAILURE.value,
                job_name="simple_job",
            ),
        )

        list(gen_execute_run)

        # Execution is stopped, stays in failure state
        assert instance.get_run_by_id(run.run_id).status == DagsterRunStatus.FAILURE  # ty: ignore[missing-attribute, missing-union-attribute]


@pytest.mark.parametrize(
    ("status", "tagged_attempt", "stale"),
    [
        pytest.param(DagsterRunStatus.STARTING, "1", False, id="current"),
        pytest.param(DagsterRunStatus.SUSPENDED, "1", True, id="moved-back-to-suspended"),
        pytest.param(DagsterRunStatus.STARTING, "2", True, id="newer-attempt"),
        pytest.param(DagsterRunStatus.STARTED, "1", True, id="already-started"),
    ],
)
def test_resume_worker_writes_run_resumed_or_exits(status, tagged_attempt, stale):
    """A worker for resume attempt N executes only if it moves the run from STARTING with
    attempt N in its tags to STARTED.
    """
    with dg.instance_for_test() as instance:
        run = create_run_for_test(
            instance,
            job_name=simple_job.name,
            status=DagsterRunStatus.STARTING,
            tags={RESUME_ATTEMPT_NUMBER_TAG: "1"},
        )
        # The worker has the run as it was read when it started; storage has changed since.
        instance.add_run_tags(run.run_id, {RESUME_ATTEMPT_NUMBER_TAG: tagged_attempt})
        if status != DagsterRunStatus.STARTING:
            instance.run_storage.handle_run_event(
                run.run_id,
                dg.DagsterEvent(
                    event_type_value=PIPELINE_RUN_STATUS_TO_EVENT_TYPE[status].value,
                    job_name=run.job_name,
                ),
            )
        with mock.patch(
            "dagster._grpc.impl.execute_run_iterator", return_value=iter([])
        ) as execute:
            events = list(
                core_execute_run(
                    dg.reconstructable(simple_job),
                    run,
                    instance,
                    inject_env_vars=False,
                    resume_mode=ResumeMode.SUSPENSION,
                    resume_attempt_number=1,
                )
            )
        resumed = instance.get_records_for_run(
            run.run_id, of_type=DagsterEventType.RUN_RESUMED
        ).records
        stored_run = instance.get_run_by_id(run.run_id)
        assert stored_run

    if stale:
        execute.assert_not_called()
        [event] = events
        assert event.is_engine_event
        assert event.message == (
            "Exiting without executing: this worker is for resume attempt 1, but the run is not"
            f" STARTING on that attempt; its status is {status.value} and its resume attempt"
            f" number is {tagged_attempt}."
        )
        assert resumed == []
        assert stored_run.status == status
    else:
        execute.assert_called_once()
        assert execute.call_args.kwargs["resume_mode"] == ResumeMode.SUSPENSION
        # The run handed to execution is already STARTED, so it does not report RUN_RESUMED again.
        assert execute.call_args.args[1].status == DagsterRunStatus.STARTED
        assert [event.event_type for event in events] == [DagsterEventType.RUN_RESUMED]
        assert len(resumed) == 1
        assert stored_run.status == DagsterRunStatus.STARTED


def test_resume_worker_exits_when_its_run_resumed_write_raises():
    with dg.instance_for_test() as instance:
        run = create_run_for_test(
            instance,
            job_name=simple_job.name,
            status=DagsterRunStatus.STARTING,
            tags={RESUME_ATTEMPT_NUMBER_TAG: "1"},
        )
        with (
            mock.patch.object(
                type(instance),
                "report_dagster_event_if_status",
                side_effect=Exception("database unavailable"),
            ),
            mock.patch("dagster._grpc.impl.execute_run_iterator") as execute,
        ):
            # Returns rather than raising, so the worker exits cleanly.
            events = list(
                core_execute_run(
                    dg.reconstructable(simple_job),
                    run,
                    instance,
                    inject_env_vars=False,
                    resume_mode=ResumeMode.SUSPENSION,
                    resume_attempt_number=1,
                )
            )

        execute.assert_not_called()
        [event] = events
        assert (
            event.message
            == "Exiting without executing: storing the RUN_RESUMED event for resume attempt 1 failed."
        )
        assert not instance.get_records_for_run(
            run.run_id, of_type=DagsterEventType.RUN_RESUMED
        ).records
        stored_run = instance.get_run_by_id(run.run_id)
        assert stored_run and stored_run.status == DagsterRunStatus.STARTING


def test_resume_worker_executes_when_only_storing_run_resumed_fails():
    """Once the run's status is STARTED, the worker executes even if storing RUN_RESUMED failed."""
    with dg.instance_for_test() as instance:
        assert not instance.event_log_storage.handles_run_events_in_store_event
        run = create_run_for_test(
            instance,
            job_name=simple_job.name,
            status=DagsterRunStatus.STARTING,
            tags={RESUME_ATTEMPT_NUMBER_TAG: "1"},
        )
        with (
            mock.patch.object(
                type(instance.event_log_storage),
                "store_event",
                side_effect=Exception("event log unavailable"),
            ),
            mock.patch("dagster._grpc.impl.execute_run_iterator", return_value=iter([])) as execute,
        ):
            events = list(
                core_execute_run(
                    dg.reconstructable(simple_job),
                    run,
                    instance,
                    inject_env_vars=False,
                    resume_mode=ResumeMode.SUSPENSION,
                    resume_attempt_number=1,
                )
            )

        execute.assert_called_once()
        assert [event.event_type for event in events] == [DagsterEventType.RUN_RESUMED]
        stored_run = instance.get_run_by_id(run.run_id)
        assert stored_run and stored_run.status == DagsterRunStatus.STARTED


def test_resume_worker_exits_cleanly_when_it_cannot_reach_storage_at_all():
    with dg.instance_for_test() as instance:
        run = create_run_for_test(
            instance,
            job_name=simple_job.name,
            status=DagsterRunStatus.STARTING,
            tags={RESUME_ATTEMPT_NUMBER_TAG: "1"},
        )
        with (
            mock.patch.object(
                type(instance),
                "report_dagster_event_if_status",
                side_effect=Exception("storage unreachable"),
            ),
            mock.patch.object(
                type(instance), "report_engine_event", side_effect=Exception("storage unreachable")
            ),
            mock.patch("dagster._grpc.impl.execute_run_iterator") as execute,
        ):
            events = list(
                core_execute_run(
                    dg.reconstructable(simple_job),
                    run,
                    instance,
                    inject_env_vars=False,
                    resume_mode=ResumeMode.SUSPENSION,
                    resume_attempt_number=1,
                )
            )

        execute.assert_not_called()
        assert events == []
