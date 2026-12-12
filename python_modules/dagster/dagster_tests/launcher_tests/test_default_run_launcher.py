import json
import os
import pathlib
import re
import sys
import tempfile
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, cast

import dagster as dg
import pytest
from dagster import (
    DagsterEvent,
    DagsterEventType,
    _check as check,
)
from dagster._core.errors import DagsterLaunchFailedError
from dagster._core.execution.plan.objects import StepSuccessData
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.instance import DagsterInstance
from dagster._core.storage.dagster_run import DagsterRunStatus
from dagster._core.storage.tags import GRPC_INFO_TAG, RESUME_ATTEMPT_NUMBER_TAG
from dagster._core.test_utils import (
    environ,
    poll_for_event,
    poll_for_finished_run,
    poll_for_step_start,
)
from dagster._core.utils import make_new_run_id
from dagster._core.workspace.context import WorkspaceProcessContext, WorkspaceRequestContext
from dagster._core.workspace.load_target import PythonFileTarget
from dagster._grpc.client import DagsterGrpcClient
from dagster._grpc.server import CLEANUP_TICK, _exited_on_purpose
from dagster._grpc.types import (
    CanCancelExecutionRequest,
    CanCancelExecutionResult,
    CancelExecutionRequest,
    ExecuteExternalJobArgs,
    GetCurrentRunsResult,
)
from dagster_shared import seven

if TYPE_CHECKING:
    from dagster._core.remote_representation.code_location import GrpcServerCodeLocation


@dg.op
def noop_op(_):
    pass


@dg.job
def noop_job():
    pass


@dg.op(
    retry_policy=dg.RetryPolicy(
        max_retries=2,
    )
)
def crashy_op(_):
    os._exit(1)


@dg.job
def crashy_job():
    crashy_op()


@dg.op
def exity_op(_):
    sys.exit(1)


@dg.job
def exity_job():
    exity_op()


class SleepyOpConfig(dg.Config):
    raise_keyboard_interrupt: bool = False
    crash_after_termination: bool = False


@dg.op
def sleepy_op(config: SleepyOpConfig):
    assert not (config.raise_keyboard_interrupt and config.crash_after_termination)

    while True:
        try:
            time.sleep(0.1)

        except dg.DagsterExecutionInterruptedError:
            if config.raise_keyboard_interrupt:
                # simulates a custom signal handler that has overridden ours
                # to raise a normal KeyboardInterrupt
                raise KeyboardInterrupt
            elif config.crash_after_termination:
                # simulates a crash after termination was initiated
                os._exit(1)
            else:
                raise


@dg.job
def sleepy_job():
    sleepy_op()


@dg.op
def slow_sudop(_):
    time.sleep(4)


@dg.job
def slow_job():
    slow_sudop()


@dg.op
def return_one(_):
    return 1


@dg.op
def multiply_by_2(_, num):
    return num * 2


@dg.op
def multiply_by_3(_, num):
    return num * 3


@dg.op
def add(_, num1, num2):
    return num1 + num2


@dg.op
def op_that_emits_duplicate_step_success_event(context):
    # emits a duplicate step success event which will mess up the execution
    # machinery and fail the run worker

    # Wait for the other op to start so that it will be terminated mid-execution
    poll_for_step_start(context.instance, context.dagster_run.run_id, message="sleepy_op")

    yield DagsterEvent.step_success_event(
        context._step_execution_context,  # noqa
        StepSuccessData(duration_ms=50.0),
    )
    yield dg.Output(5)


@dg.job
def job_that_fails_run_worker():
    sleepy_op()
    op_that_emits_duplicate_step_success_event()


@dg.job
def math_diamond():
    one = return_one()
    add(multiply_by_2(one), multiply_by_3(one))


class SuspendConfig(dg.Config):
    # stands in for the external work: it is done once this file exists
    signal_file: str
    # if set, a resumed attempt keeps running until this file exists
    release_file: str | None = None


@dg.multi_asset(specs=[dg.AssetSpec("external_table")])
def suspending_asset(context: dg.AssetExecutionContext, config: SuspendConfig):
    if pathlib.Path(config.signal_file).exists():
        while config.release_file and not pathlib.Path(config.release_file).exists():
            time.sleep(0.1)
        yield dg.MaterializeResult(asset_key="external_table")
    else:
        context.get_step_execution_context().set_suspend_on_exit()


@dg.asset(deps=["external_table"])
def downstream_of_suspension():
    return 1


suspending_job = dg.define_asset_job(
    "suspending_job",
    selection=[suspending_asset, downstream_of_suspension],
    executor_def=dg.in_process_executor,
)


@dg.repository
def nope():
    return [
        noop_job,
        crashy_job,
        exity_job,
        sleepy_job,
        slow_job,
        math_diamond,
        job_that_fails_run_worker,
        suspending_asset,
        downstream_of_suspension,
        suspending_job,
    ]


def run_configs():
    return [
        None,
        {"execution": {"config": {"in_process": {}}}},
    ]


def _check_event_log_contains(event_log, expected_type_and_message):
    types_and_messages = [
        (e.dagster_event.event_type_value, e.message) for e in event_log if e.is_dagster_event
    ]
    for expected_event_type, expected_message_fragment in expected_type_and_message:
        assert any(
            event_type == expected_event_type and expected_message_fragment in message
            for event_type, message in types_and_messages
        ), f"Missing {expected_event_type}:{expected_message_fragment}"


@pytest.mark.parametrize(
    "run_config",
    run_configs(),
)
def test_successful_run(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
    run_config: Mapping[str, Any],
):
    remote_job = workspace.get_code_location("test").get_repository("nope").get_full_job("noop_job")

    dagster_run = instance.create_run_for_job(
        job_def=noop_job,
        run_config=run_config,
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )
    run_id = dagster_run.run_id

    run = instance.get_run_by_id(run_id)
    assert run
    assert run.status == DagsterRunStatus.NOT_STARTED

    instance.launch_run(run_id=dagster_run.run_id, workspace=workspace)

    dagster_run = instance.get_run_by_id(run_id)
    assert dagster_run
    assert dagster_run.run_id == run_id

    dagster_run = poll_for_finished_run(instance, run_id)
    assert dagster_run.status == DagsterRunStatus.SUCCESS


@pytest.mark.parametrize(
    "resume_attempt_number",
    [
        pytest.param(None, id="unnumbered"),
        # As Dagster+ does: the run is moved to STARTING with the attempt number before the
        # request, and the worker moves it to STARTED.
        pytest.param(1, id="numbered-attempt"),
    ],
)
def test_resume_suspended_run(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
    resume_attempt_number: int | None,
):
    code_location = workspace.get_code_location("test")
    remote_job = code_location.get_repository("nope").get_full_job("suspending_job")
    job_def = dg.Definitions(
        assets=[suspending_asset, downstream_of_suspension], jobs=[suspending_job]
    ).resolve_job_def("suspending_job")

    with tempfile.TemporaryDirectory() as tmpdir:
        signal_file = str(pathlib.Path(tmpdir) / "external_work_done")
        dagster_run = instance.create_run_for_job(
            job_def=job_def,
            run_config={"ops": {"suspending_asset": {"config": {"signal_file": signal_file}}}},
            remote_job_origin=remote_job.get_remote_origin(),
            job_code_origin=remote_job.get_python_origin(),
        )
        run_id = dagster_run.run_id

        instance.launch_run(run_id=run_id, workspace=workspace)
        poll_for_event(instance, run_id, event_type="RUN_SUSPENDED", message="Run suspended")
        poll_for_event(
            instance, run_id, event_type="ENGINE_EVENT", message="Process for run exited"
        )
        # Wait for the code server's orphaned-run check to clear the exited worker; it must leave
        # the run suspended rather than fail it.
        client = cast("GrpcServerCodeLocation", code_location).client
        deadline = time.time() + 30
        while dg.deserialize_value(
            client.can_cancel_execution(CanCancelExecutionRequest(run_id=run_id)),
            CanCancelExecutionResult,
        ).can_cancel:
            assert time.time() < deadline, "the code server never cleared the exited worker"
            time.sleep(0.1)

        suspended_run = check.not_none(instance.get_run_by_id(run_id))
        assert suspended_run.status == DagsterRunStatus.SUSPENDED

        if resume_attempt_number is not None:
            instance.add_run_tags(run_id, {RESUME_ATTEMPT_NUMBER_TAG: str(resume_attempt_number)})
            instance.run_storage.handle_run_event(
                run_id,
                dg.DagsterEvent(
                    event_type_value=DagsterEventType.RUN_STARTING.value,
                    job_name=suspended_run.job_name,
                ),
            )
            suspended_run = check.not_none(instance.get_run_by_id(run_id))

        # The external work finishes; start a second worker for the same run.
        pathlib.Path(signal_file).touch()
        dg.DefaultRunLauncher.launch_run_from_grpc_client(
            instance,
            suspended_run,
            client,
            resume_mode=ResumeMode.SUSPENSION,
            resume_attempt_number=resume_attempt_number,
        )

        finished_run = poll_for_finished_run(instance, run_id)
        assert finished_run.status == DagsterRunStatus.SUCCESS

        event_types = [
            e.dagster_event.event_type
            for e in instance.all_logs(run_id)
            if e.is_dagster_event and e.dagster_event
        ]
        assert event_types.count(DagsterEventType.RUN_START) == 1
        assert event_types.count(DagsterEventType.RUN_SUSPENDED) == 1
        assert event_types.count(DagsterEventType.RUN_RESUMED) == 1
        assert event_types.count(DagsterEventType.RUN_SUCCESS) == 1
        assert event_types.count(DagsterEventType.ASSET_MATERIALIZATION) == 2
        _check_event_log_contains(
            instance.all_logs(run_id),
            [
                ("ENGINE_EVENT", "Started process for run"),
                ("RUN_SUSPENDED", "Run suspended"),
                ("ENGINE_EVENT", "Started process for resuming run"),
            ],
        )


def _suspended_run(instance: DagsterInstance, workspace: WorkspaceRequestContext, config: dict):
    """A run of suspending_job that has suspended once, and its code location."""
    code_location = workspace.get_code_location("test")
    remote_job = code_location.get_repository("nope").get_full_job("suspending_job")
    job_def = dg.Definitions(
        assets=[suspending_asset, downstream_of_suspension], jobs=[suspending_job]
    ).resolve_job_def("suspending_job")
    run = instance.create_run_for_job(
        job_def=job_def,
        run_config={"ops": {"suspending_asset": {"config": config}}},
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )
    instance.launch_run(run_id=run.run_id, workspace=workspace)
    poll_for_event(instance, run.run_id, event_type="RUN_SUSPENDED", message="Run suspended")
    poll_for_event(
        instance, run.run_id, event_type="ENGINE_EVENT", message="Process for run exited"
    )
    return check.not_none(instance.get_run_by_id(run.run_id)), code_location


def _move_to_starting(instance: DagsterInstance, run: dg.DagsterRun, attempt: int) -> dg.DagsterRun:
    """As the host does before a resume request: the attempt number, then STARTING."""
    instance.add_run_tags(run.run_id, {RESUME_ATTEMPT_NUMBER_TAG: str(attempt)})
    instance.run_storage.handle_run_event(
        run.run_id,
        dg.DagsterEvent(
            event_type_value=DagsterEventType.RUN_STARTING.value, job_name=run.job_name
        ),
    )
    return check.not_none(instance.get_run_by_id(run.run_id))


def _resume_through_code_server(
    instance: DagsterInstance, run: dg.DagsterRun, code_location, attempt: int
) -> None:
    dg.DefaultRunLauncher.launch_run_from_grpc_client(
        instance,
        run,
        cast("GrpcServerCodeLocation", code_location).client,
        resume_mode=ResumeMode.SUSPENSION,
        resume_attempt_number=attempt,
    )


def test_a_resumed_worker_for_an_out_of_date_attempt_leaves_the_run_alone(
    instance: DagsterInstance, workspace: WorkspaceRequestContext
):
    with tempfile.TemporaryDirectory() as tmpdir:
        run, code_location = _suspended_run(
            instance, workspace, {"signal_file": str(pathlib.Path(tmpdir) / "done")}
        )
        # The host has moved on to attempt 2 before attempt 1's worker starts.
        run = _move_to_starting(instance, run, attempt=2)
        _resume_through_code_server(instance, run, code_location, attempt=1)
        poll_for_event(
            instance, run.run_id, event_type="ENGINE_EVENT", message="Exiting without executing"
        )
        # Give the code server's orphaned-run check a chance to see the exited worker.
        time.sleep(4 * CLEANUP_TICK + 1)

        assert check.not_none(instance.get_run_by_id(run.run_id)).status == (
            DagsterRunStatus.STARTING
        )
        assert not instance.all_logs(run.run_id, of_type=DagsterEventType.RUN_FAILURE)

        # Attempt 2's worker then resumes the run as usual.
        (pathlib.Path(tmpdir) / "done").touch()
        _resume_through_code_server(instance, run, code_location, attempt=2)
        assert poll_for_finished_run(instance, run.run_id).status == DagsterRunStatus.SUCCESS


def test_a_late_worker_for_an_older_attempt_does_not_untrack_the_running_one(
    instance: DagsterInstance, workspace: WorkspaceRequestContext
):
    with tempfile.TemporaryDirectory() as tmpdir:
        signal_file = pathlib.Path(tmpdir) / "done"
        release_file = pathlib.Path(tmpdir) / "release"
        run, code_location = _suspended_run(
            instance,
            workspace,
            {"signal_file": str(signal_file), "release_file": str(release_file)},
        )
        # Attempt 2's worker resumes the run and keeps running until released.
        signal_file.touch()
        run = _move_to_starting(instance, run, attempt=2)
        _resume_through_code_server(instance, run, code_location, attempt=2)
        poll_for_event(instance, run.run_id, event_type="RUN_RESUMED", message=None)

        # A late request for attempt 1 starts a worker that exits without executing.
        _resume_through_code_server(instance, run, code_location, attempt=1)
        poll_for_event(
            instance, run.run_id, event_type="ENGINE_EVENT", message="Exiting without executing"
        )
        time.sleep(4 * CLEANUP_TICK + 1)

        # The code server still tracks attempt 2's worker, so it can still cancel it.
        current_runs = dg.deserialize_value(
            cast("GrpcServerCodeLocation", code_location).client.get_current_runs(),
            GetCurrentRunsResult,
        ).current_runs
        assert run.run_id in current_runs
        assert check.not_none(instance.get_run_by_id(run.run_id)).status == (
            DagsterRunStatus.STARTED
        )

        release_file.touch()
        assert poll_for_finished_run(instance, run.run_id).status == DagsterRunStatus.SUCCESS


def test_a_repeat_request_for_a_running_attempt_starts_no_second_worker(
    instance: DagsterInstance, workspace: WorkspaceRequestContext
):
    with tempfile.TemporaryDirectory() as tmpdir:
        signal_file = pathlib.Path(tmpdir) / "done"
        release_file = pathlib.Path(tmpdir) / "release"
        run, code_location = _suspended_run(
            instance,
            workspace,
            {"signal_file": str(signal_file), "release_file": str(release_file)},
        )
        signal_file.touch()
        run = _move_to_starting(instance, run, attempt=2)
        _resume_through_code_server(instance, run, code_location, attempt=2)
        poll_for_event(instance, run.run_id, event_type="RUN_RESUMED", message=None)

        # The same request again, as a retry would send it.
        _resume_through_code_server(instance, run, code_location, attempt=2)
        time.sleep(4 * CLEANUP_TICK + 1)
        assert check.not_none(instance.get_run_by_id(run.run_id)).status == (
            DagsterRunStatus.STARTED
        )

        release_file.touch()
        assert poll_for_finished_run(instance, run.run_id).status == DagsterRunStatus.SUCCESS
        resumed_workers = [
            entry
            for entry in instance.all_logs(run.run_id, of_type=DagsterEventType.ENGINE_EVENT)
            if "Started process for resuming run" in entry.message
        ]
        assert len(resumed_workers) == 1


def test_a_resume_before_the_code_server_sees_the_first_worker_exit_still_runs(
    instance: DagsterInstance, workspace: WorkspaceRequestContext
):
    with tempfile.TemporaryDirectory() as tmpdir:
        signal_file = pathlib.Path(tmpdir) / "done"
        run, code_location = _suspended_run(instance, workspace, {"signal_file": str(signal_file)})
        signal_file.touch()
        run = _move_to_starting(instance, run, attempt=1)
        # The orphaned-run check sees the first worker's exit only now, with the run STARTING.
        time.sleep(4 * CLEANUP_TICK + 1)
        assert check.not_none(instance.get_run_by_id(run.run_id)).status == (
            DagsterRunStatus.STARTING
        )

        _resume_through_code_server(instance, run, code_location, attempt=1)
        assert poll_for_finished_run(instance, run.run_id).status == DagsterRunStatus.SUCCESS


@pytest.mark.parametrize(
    "status, attempt_tag, worker_attempt, suspended, expected",
    [
        pytest.param(
            DagsterRunStatus.SUSPENDED, None, None, True, True, id="first_worker_suspended"
        ),
        pytest.param(
            DagsterRunStatus.STARTED, None, None, False, False, id="first_worker_unfinished"
        ),
        pytest.param(
            DagsterRunStatus.STARTING, "1", None, True, True, id="first_worker_after_resume"
        ),
        # attempt 1's worker may be running on another code server
        pytest.param(
            DagsterRunStatus.STARTED, "1", None, True, True, id="first_worker_after_resume_started"
        ),
        pytest.param(
            DagsterRunStatus.STARTED,
            None,
            None,
            True,
            True,
            id="first_worker_after_unnumbered_resume",
        ),
        pytest.param(DagsterRunStatus.STARTED, "2", 2, True, False, id="resumed_worker_unfinished"),
        pytest.param(DagsterRunStatus.STARTED, "3", 2, True, True, id="resumed_worker_out_of_date"),
        pytest.param(DagsterRunStatus.STARTING, "2", 2, True, True, id="resumed_worker_never_ran"),
    ],
)
def test_which_clean_worker_exits_are_on_purpose(
    status: DagsterRunStatus,
    attempt_tag: str | None,
    worker_attempt: int | None,
    suspended: bool,
    expected: bool,
):
    """``suspended``: the run's log has a RUN_SUSPENDED event."""
    tags = {RESUME_ATTEMPT_NUMBER_TAG: attempt_tag} if attempt_tag is not None else {}
    run = dg.DagsterRun(job_name="job", run_id=make_new_run_id(), status=status, tags=tags)
    with dg.instance_for_test() as instance:
        if suspended:
            instance.add_run(run)
            instance.report_dagster_event(
                dg.DagsterEvent(DagsterEventType.RUN_SUSPENDED.value, job_name="job"),
                run_id=run.run_id,
            )
        assert _exited_on_purpose(instance, run, worker_attempt) is expected


def test_execute_external_job_args_resume_mode(workspace: WorkspaceRequestContext):
    remote_job = workspace.get_code_location("test").get_repository("nope").get_full_job("noop_job")
    args = ExecuteExternalJobArgs(
        job_origin=remote_job.get_remote_origin(), run_id="run", instance_ref=None
    )
    assert args.resume_mode is None
    # An ordinary launch sends the same payload as before runs could suspend.
    assert (
        not {"resume_mode", "resume_attempt_number"} & json.loads(dg.serialize_value(args)).keys()
    )
    assert dg.deserialize_value(dg.serialize_value(args), ExecuteExternalJobArgs) == args

    resumed = ExecuteExternalJobArgs(
        job_origin=remote_job.get_remote_origin(),
        run_id="run",
        instance_ref=None,
        resume_mode=ResumeMode.SUSPENSION,
    )
    assert dg.deserialize_value(dg.serialize_value(resumed), ExecuteExternalJobArgs) == resumed


def test_successful_run_from_pending(
    instance: DagsterInstance, pending_workspace: WorkspaceRequestContext
):
    run_id = make_new_run_id()
    code_location = pending_workspace.get_code_location("test2")
    remote_job = code_location.get_repository("pending").get_full_job("my_cool_asset_job")
    remote_execution_plan = code_location.get_execution_plan(
        remote_job=remote_job,
        run_config={},
        step_keys_to_execute=None,
        known_state=None,
    )

    call_counts = instance.run_storage.get_cursor_values(
        {
            "compute_cacheable_data_called_a",
            "compute_cacheable_data_called_b",
            "get_definitions_called_a",
            "get_definitions_called_b",
        }
    )
    assert call_counts.get("compute_cacheable_data_called_a") == "1"
    assert call_counts.get("compute_cacheable_data_called_b") == "1"
    assert call_counts.get("get_definitions_called_a") == "1"
    assert call_counts.get("get_definitions_called_b") == "1"

    created_run = instance.create_run(
        job_name="my_cool_asset_job",
        run_id=run_id,
        run_config=None,
        resolved_op_selection=None,
        step_keys_to_execute=None,
        status=None,
        tags=None,
        root_run_id=None,
        parent_run_id=None,
        job_snapshot=remote_job.job_snapshot,
        execution_plan_snapshot=remote_execution_plan.execution_plan_snapshot,
        parent_job_snapshot=remote_job.parent_job_snapshot,
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
        asset_selection=None,
        op_selection=None,
        asset_check_selection=None,
        asset_graph=code_location.get_repository(
            remote_job.repository_handle.repository_name
        ).asset_graph,
    )

    run_id = created_run.run_id

    assert check.not_none(instance.get_run_by_id(run_id)).status == DagsterRunStatus.NOT_STARTED

    instance.launch_run(run_id=run_id, workspace=pending_workspace)

    stored_run = check.not_none(instance.get_run_by_id(run_id))
    assert created_run.run_id == stored_run.run_id
    assert created_run.execution_plan_snapshot_id == stored_run.execution_plan_snapshot_id
    assert created_run.has_repository_load_data and stored_run.has_repository_load_data

    finished_run = poll_for_finished_run(instance, run_id)
    assert finished_run.status == DagsterRunStatus.SUCCESS

    call_counts = instance.run_storage.get_cursor_values(
        {
            "compute_cacheable_data_called_a",
            "compute_cacheable_data_called_b",
            "get_definitions_called_a",
            "get_definitions_called_b",
        }
    )
    assert call_counts.get("compute_cacheable_data_called_a") == "1"
    assert call_counts.get("compute_cacheable_data_called_b") == "1"
    # once at initial load time, once inside the run launch process, once for each (3) subprocess
    # upper bound of 5 here because race conditions result in lower count sometimes
    assert int(call_counts["get_definitions_called_a"]) < 6
    assert int(call_counts["get_definitions_called_b"]) < 6


def test_invalid_instance_run():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        correct_run_storage_dir = os.path.join(temp_dir, "history", "")
        wrong_run_storage_dir = os.path.join(temp_dir, "wrong", "")

        with environ({"RUN_STORAGE_ENV": correct_run_storage_dir}):
            with dg.instance_for_test(
                temp_dir=temp_dir,
                overrides={
                    "run_storage": {
                        "module": "dagster._core.storage.runs",
                        "class": "SqliteRunStorage",
                        "config": {"base_dir": {"env": "RUN_STORAGE_ENV"}},
                    }
                },
            ) as instance:
                # Server won't be able to load the run from run storage
                with environ({"RUN_STORAGE_ENV": wrong_run_storage_dir}):
                    with WorkspaceProcessContext(
                        instance,
                        PythonFileTarget(
                            python_file=dg.file_relative_path(
                                __file__, "test_default_run_launcher.py"
                            ),
                            attribute="nope",
                            working_directory=None,
                            location_name="test",
                        ),
                    ) as workspace_process_context:
                        workspace = workspace_process_context.create_request_context()
                        remote_job = (
                            workspace.get_code_location("test")
                            .get_repository("nope")
                            .get_full_job("noop_job")
                        )

                        run = instance.create_run_for_job(
                            job_def=noop_job,
                            remote_job_origin=remote_job.get_remote_origin(),
                            job_code_origin=remote_job.get_python_origin(),
                        )
                        with pytest.raises(
                            DagsterLaunchFailedError,
                            match=re.escape(
                                f"gRPC server could not load run {run.run_id} in order to execute it"
                            ),
                        ):
                            instance.launch_run(run_id=run.run_id, workspace=workspace)

                        failed_run = instance.get_run_by_id(run.run_id)
                        assert failed_run.status == DagsterRunStatus.FAILURE  # ty: ignore[unresolved-attribute]


@pytest.mark.parametrize(
    "run_config",
    run_configs(),
)
@pytest.mark.skipif(
    seven.IS_WINDOWS,
    reason="Crashy jobs leave resources open on windows, causing filesystem contention",
)
def test_crashy_run(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
    run_config: Mapping[str, Any],
):
    remote_job = (
        workspace.get_code_location("test").get_repository("nope").get_full_job("crashy_job")
    )

    run = instance.create_run_for_job(
        job_def=crashy_job,
        run_config=run_config,
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )

    run_id = run.run_id

    run = instance.get_run_by_id(run_id)
    assert run
    assert run.status == DagsterRunStatus.NOT_STARTED

    instance.launch_run(run.run_id, workspace)

    failed_run = instance.get_run_by_id(run_id)

    assert failed_run
    assert failed_run.run_id == run_id

    failed_run = poll_for_finished_run(instance, run_id, timeout=30)
    assert failed_run.status == DagsterRunStatus.FAILURE

    event_records = instance.all_logs(run_id)

    if run_config is None:
        message = "Multiprocess executor: child process for step crashy_op unexpectedly exited"
    else:
        message = f"Run execution process for {run_id} unexpectedly exited"

    assert _message_exists(event_records, message)

    if run_config is None:
        # verify the step retried once before failing
        run_logs = instance.all_logs(run_id)
        _check_event_log_contains(
            run_logs,
            [
                (
                    "STEP_UP_FOR_RETRY",
                    'Execution of step "crashy_op" failed and has requested a retry.',
                ),
                (
                    "STEP_RESTARTED",
                    'Started re-execution (attempt # 2) of step "crashy_op"',
                ),
                (
                    "ENGINE_EVENT",
                    "Multiprocess executor: child process for step crashy_op unexpectedly exited",
                ),
                (
                    "STEP_UP_FOR_RETRY",
                    'Execution of step "crashy_op" failed and has requested a retry.',
                ),
                (
                    "STEP_RESTARTED",
                    'Started re-execution (attempt # 3) of step "crashy_op"',
                ),
                (
                    "STEP_FAILURE",
                    'Execution of step "crashy_op" failed.',
                ),
            ],
        )


@pytest.mark.parametrize("run_config", run_configs())
@pytest.mark.skipif(
    seven.IS_WINDOWS,
    reason="Crashy jobs leave resources open on windows, causing filesystem contention",
)
def test_exity_run(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
    run_config: Mapping[str, Any],
):
    remote_job = (
        workspace.get_code_location("test").get_repository("nope").get_full_job("exity_job")
    )

    run = instance.create_run_for_job(
        job_def=exity_job,
        run_config=run_config,
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )

    run_id = run.run_id

    run = instance.get_run_by_id(run_id)
    assert run
    assert run.status == DagsterRunStatus.NOT_STARTED

    instance.launch_run(run.run_id, workspace)

    failed_run = instance.get_run_by_id(run_id)

    assert failed_run
    assert failed_run.run_id == run_id

    failed_run = poll_for_finished_run(instance, run_id, timeout=30)
    assert failed_run.status == DagsterRunStatus.FAILURE

    event_records = instance.all_logs(run_id)

    assert _message_exists(event_records, 'Execution of step "exity_op" failed.')
    assert _message_exists(
        event_records,
        "Execution of run for \"exity_job\" failed. Steps failed: ['exity_op']",
    )


@pytest.mark.parametrize(
    "run_config",
    [
        None,  # multiprocess
        {"execution": {"config": {"in_process": {}}}},  # in-process
        {  # raise KeyboardInterrupt on termination
            "ops": {"sleepy_op": {"config": {"raise_keyboard_interrupt": True}}}
        },
        pytest.param(
            {  # crash on termination
                "ops": {"sleepy_op": {"config": {"crash_after_termination": True}}}
            },
            marks=pytest.mark.skipif(
                seven.IS_WINDOWS, reason="Crashes manifest differently on windows"
            ),
        ),
    ],
)
def test_terminated_run(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
    run_config: Mapping[str, Any],
):
    remote_job = (
        workspace.get_code_location("test").get_repository("nope").get_full_job("sleepy_job")
    )
    run = instance.create_run_for_job(
        job_def=sleepy_job,
        run_config=run_config,
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )

    run_id = run.run_id

    run = instance.get_run_by_id(run_id)
    assert run and run.status == DagsterRunStatus.NOT_STARTED

    instance.launch_run(run.run_id, workspace)

    poll_for_step_start(instance, run_id)

    launcher = instance.run_launcher
    assert launcher.terminate(run_id)

    terminated_run = poll_for_finished_run(instance, run_id, timeout=30)
    terminated_run = instance.get_run_by_id(run_id)
    assert terminated_run and terminated_run.status == DagsterRunStatus.CANCELED

    # termination is a no-op once run is finished
    assert not launcher.terminate(run_id)

    poll_for_event(
        instance,
        run_id,
        event_type="ENGINE_EVENT",
        message="Process for run exited",
    )

    run_logs = instance.all_logs(run_id)

    if run_config is None:  # multiprocess
        _check_event_log_contains(
            run_logs,
            [
                ("PIPELINE_CANCELING", "Sending run termination request."),
                (
                    "ENGINE_EVENT",
                    (
                        "Multiprocess executor: received termination signal - forwarding to active"
                        " child process"
                    ),
                ),
                (
                    "ENGINE_EVENT",
                    "Multiprocess executor: interrupted all active child processes",
                ),
                ("STEP_FAILURE", 'Execution of step "sleepy_op" failed.'),
                (
                    "PIPELINE_CANCELED",
                    'Execution of run for "sleepy_job" canceled.',
                ),
                ("ENGINE_EVENT", "Process for run exited"),
            ],
        )
    elif (
        run_config.get("ops", {})
        .get("sleepy_op", {})
        .get("config", {})
        .get("crash_after_termination")
    ):
        _check_event_log_contains(
            run_logs,
            [
                ("PIPELINE_CANCELING", "Sending run termination request."),
                ("STEP_FAILURE", 'Execution of step "sleepy_op" failed.'),
                (
                    "PIPELINE_CANCELED",
                    "Run failed after it was requested to be terminated.",
                ),
                ("ENGINE_EVENT", "Process for run exited"),
            ],
        )
    else:
        _check_event_log_contains(
            run_logs,
            [
                ("PIPELINE_CANCELING", "Sending run termination request."),
                ("STEP_FAILURE", 'Execution of step "sleepy_op" failed.'),
                (
                    "PIPELINE_CANCELED",
                    'Execution of run for "sleepy_job" canceled.',
                ),
                ("ENGINE_EVENT", "Process for run exited"),
            ],
        )


@pytest.mark.parametrize("run_config", run_configs())
def test_cleanup_after_force_terminate(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
    run_config: Mapping[str, Any],
):
    remote_job = (
        workspace.get_code_location("test").get_repository("nope").get_full_job("sleepy_job")
    )
    run = instance.create_run_for_job(
        job_def=sleepy_job,
        run_config=run_config,
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )

    run_id = run.run_id

    instance.launch_run(run.run_id, workspace)

    poll_for_step_start(instance, run_id)

    # simulate the sequence of events that happen during force-termination:
    # run moves immediately into canceled status while termination happens
    instance.report_run_canceling(run)

    instance.report_run_canceled(run)

    reloaded_run = instance.get_run_by_id(run_id)
    assert reloaded_run
    grpc_info = json.loads(reloaded_run.tags[GRPC_INFO_TAG])
    client = DagsterGrpcClient(
        port=grpc_info.get("port"),
        socket=grpc_info.get("socket"),
        host=grpc_info.get("host"),
    )
    client.cancel_execution(CancelExecutionRequest(run_id=run_id))

    # Wait for the run worker to clean up
    start_time = time.time()
    while True:
        if time.time() - start_time > 30:
            raise Exception("Timed out waiting for cleanup message")

        logs = instance.all_logs(run_id)
        if any(
            [
                "Computational resources were cleaned up after the run was forcibly marked as"
                " canceled." in str(event)
                for event in logs
            ]
        ):
            break

        time.sleep(1)

    run = instance.get_run_by_id(run_id)
    assert run and run.status == DagsterRunStatus.CANCELED


def test_run_remains_canceled_when_steps_finish_after_force_terminate(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
):
    # Simulates force-termination (MARK_AS_CANCELED_IMMEDIATELY) where the cancellation
    # request never reaches the run worker: the run is marked CANCELED while the worker
    # is mid-step, the step then finishes successfully, and the run should stay CANCELED
    # instead of flipping to SUCCESS (#34175).
    remote_job = workspace.get_code_location("test").get_repository("nope").get_full_job("slow_job")
    run = instance.create_run_for_job(
        job_def=slow_job,
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )

    run_id = run.run_id

    instance.launch_run(run.run_id, workspace)

    poll_for_step_start(instance, run_id, message="slow_sudop")

    # simulate the run being marked as canceled while the worker is still executing,
    # without the termination request reaching the worker
    instance.report_run_canceling(run)
    instance.report_run_canceled(run)

    # wait for the run worker to finish executing the step and exit
    poll_for_event(
        instance,
        run_id,
        event_type="ENGINE_EVENT",
        message="Process for run exited",
    )

    logs = instance.all_logs(run_id)
    _check_event_log_contains(
        logs,
        [
            ("STEP_SUCCESS", 'Finished execution of step "slow_sudop"'),
            (
                "ENGINE_EVENT",
                "Execution of steps finished successfully after the run was forcibly marked"
                " as canceled.",
            ),
        ],
    )
    assert not any(
        event.is_dagster_event
        and event.get_dagster_event().event_type == DagsterEventType.PIPELINE_SUCCESS
        for event in logs
    )

    run = instance.get_run_by_id(run_id)
    assert run and run.status == DagsterRunStatus.CANCELED


def _get_engine_events(event_records):
    return [
        er
        for er in event_records
        if er.dagster_event
        and er.dagster_event.event_type
        in {
            DagsterEventType.ENGINE_EVENT,
            DagsterEventType.STEP_WORKER_STARTING,
            DagsterEventType.STEP_WORKER_STARTED,
            DagsterEventType.RESOURCE_INIT_STARTED,
            DagsterEventType.RESOURCE_INIT_SUCCESS,
            DagsterEventType.RESOURCE_INIT_FAILURE,
        }
    ]


def _get_successful_step_keys(event_records):
    step_keys = set()

    for er in event_records:
        if er.dagster_event and er.dagster_event.is_step_success:
            step_keys.add(er.dagster_event.step_key)

    return step_keys


def _message_exists(event_records, message_text):
    for event_record in event_records:
        if message_text in event_record.message:
            return True

    return False


@pytest.mark.parametrize(
    "run_config",
    run_configs(),
)
def test_single_op_selection_execution(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
    run_config: Mapping[str, Any],
):
    remote_job = (
        workspace.get_code_location("test").get_repository("nope").get_full_job("math_diamond")
    )
    run = instance.create_run_for_job(
        job_def=math_diamond,
        run_config=run_config,
        op_selection=["return_one"],
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )
    run_id = run.run_id

    run = instance.get_run_by_id(run_id)
    assert run and run.status == DagsterRunStatus.NOT_STARTED

    instance.launch_run(run.run_id, workspace)
    finished_run = poll_for_finished_run(instance, run_id)

    event_records = instance.all_logs(run_id)

    assert finished_run
    assert finished_run.run_id == run_id
    assert finished_run.status == DagsterRunStatus.SUCCESS

    assert _get_successful_step_keys(event_records) == {"return_one"}


@pytest.mark.parametrize(
    "run_config",
    run_configs(),
)
def test_multi_op_selection_execution(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
    run_config: Mapping[str, Any],
):
    remote_job = (
        workspace.get_code_location("test").get_repository("nope").get_full_job("math_diamond")
    )

    run = instance.create_run_for_job(
        job_def=math_diamond,
        run_config=run_config,
        op_selection=["return_one", "multiply_by_2"],
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )
    run_id = run.run_id

    run = instance.get_run_by_id(run_id)
    assert run and run.status == DagsterRunStatus.NOT_STARTED

    instance.launch_run(run.run_id, workspace)
    finished_run = poll_for_finished_run(instance, run_id)

    event_records = instance.all_logs(run_id)

    assert finished_run
    assert finished_run.run_id == run_id
    assert finished_run.status == DagsterRunStatus.SUCCESS

    assert _get_successful_step_keys(event_records) == {
        "return_one",
        "multiply_by_2",
    }


@pytest.mark.skipif(
    seven.IS_WINDOWS,
    reason="Failure sequence manifests differently on windows",
)
def test_job_that_fails_run_worker(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
):
    remote_job = (
        workspace.get_code_location("test")
        .get_repository("nope")
        .get_full_job("job_that_fails_run_worker")
    )
    run = instance.create_run_for_job(
        job_def=job_that_fails_run_worker,
        run_config={},
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )
    run_id = run.run_id

    run = instance.get_run_by_id(run_id)
    assert run and run.status == DagsterRunStatus.NOT_STARTED

    instance.launch_run(run.run_id, workspace)
    finished_run = poll_for_finished_run(instance, run_id, timeout=120)
    assert finished_run.status == DagsterRunStatus.FAILURE

    run_logs = instance.all_logs(run_id)
    _check_event_log_contains(
        run_logs,
        [
            (
                "ENGINE_EVENT",
                "Unexpected exception while steps were still in-progress - terminating running steps:",
            ),
            (
                "STEP_FAILURE",
                'Execution of step "sleepy_op" failed.',
            ),
            (
                "PIPELINE_FAILURE",
                'Execution of run for "job_that_fails_run_worker" failed. An exception was thrown during execution.',
            ),
        ],
    )


@pytest.mark.parametrize(
    "run_config",
    run_configs(),
)
def test_engine_events(
    instance: DagsterInstance,
    workspace: WorkspaceRequestContext,
    run_config: Mapping[str, Any],
):
    remote_job = (
        workspace.get_code_location("test").get_repository("nope").get_full_job("math_diamond")
    )
    run = instance.create_run_for_job(
        job_def=math_diamond,
        run_config=run_config,
        remote_job_origin=remote_job.get_remote_origin(),
        job_code_origin=remote_job.get_python_origin(),
    )
    run_id = run.run_id

    run = instance.get_run_by_id(run_id)
    assert run and run.status == DagsterRunStatus.NOT_STARTED

    instance.launch_run(run.run_id, workspace)
    finished_run = poll_for_finished_run(instance, run_id)

    assert finished_run
    assert finished_run.run_id == run_id
    assert finished_run.status == DagsterRunStatus.SUCCESS

    poll_for_event(
        instance,
        run_id,
        event_type="ENGINE_EVENT",
        message="Process for run exited",
    )
    event_records = instance.all_logs(run_id)

    engine_events = _get_engine_events(event_records)

    if run_config is None:  # multiprocess
        messages = [
            "Started process for run",
            "Executing steps using multiprocess executor",
            'Launching subprocess for "return_one"',
            'Executing step "return_one" in subprocess.',
            "Starting initialization of resources",
            "Finished initialization of resources",
            # multiply_by_2 and multiply_by_3 launch and execute in non-deterministic order
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            'Launching subprocess for "add"',
            'Executing step "add" in subprocess',
            "Starting initialization of resources",
            "Finished initialization of resources",
            "Multiprocess executor: parent process exiting",
            "Process for run exited",
        ]
    else:
        messages = [
            "Started process for run",
            "Executing steps in process",
            "Starting initialization of resources",
            "Finished initialization of resources",
            "Finished steps in process",
            "Process for run exited",
        ]

    events_iter = iter(engine_events)
    assert len(engine_events) == len(messages)

    for message in messages:
        next_log = next(events_iter)
        assert message in next_log.message


def test_not_initialized():
    run_launcher = dg.DefaultRunLauncher()
    run_id = make_new_run_id()

    assert run_launcher.join() is None
    assert run_launcher.terminate(run_id) is False
