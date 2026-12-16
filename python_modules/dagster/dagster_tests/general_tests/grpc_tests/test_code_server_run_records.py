import threading
from unittest import mock

import dagster as dg
import dagster._check as check
import pytest
from dagster._core.events import DagsterEventType
from dagster._core.storage.dagster_run import DagsterRunStatus
from dagster._core.storage.tags import RESUME_ATTEMPT_NUMBER_TAG
from dagster._core.utils import make_new_run_id
from dagster._grpc.__generated__ import dagster_api_pb2
from dagster._grpc.impl import StartRunInSubprocessSuccessful
from dagster._grpc.server import DagsterApiServer
from dagster._grpc.types import (
    CanCancelExecutionRequest,
    CanCancelExecutionResult,
    CancelExecutionRequest,
    CancelExecutionResult,
)


def _server_with_records(records: dict) -> DagsterApiServer:
    # Only the run bookkeeping is under test, so skip loading code.
    server = DagsterApiServer.__new__(DagsterApiServer)
    server._executions = dict(records)  # noqa: SLF001
    server._termination_events = {run_id: mock.Mock() for run_id in records}  # noqa: SLF001
    server._termination_times = {}  # noqa: SLF001
    server._execution_lock = threading.Lock()  # noqa: SLF001
    server._shutdown_once_executions_finish_event = threading.Event()  # noqa: SLF001
    return server


def _process(alive: bool, exitcode: int | None = None) -> mock.Mock:
    process = mock.Mock(exitcode=exitcode)
    process.is_alive.return_value = alive
    return process


@pytest.mark.parametrize(
    "tracked_alive, tracked_attempt, requested_attempt, stale, running",
    [
        pytest.param(True, 2, 1, True, False, id="older_attempt"),
        # the newer worker's exit still gets checked by the orphaned-run check
        pytest.param(False, 2, 1, True, False, id="older_attempt_after_the_newer_worker_exited"),
        pytest.param(True, 2, 2, False, True, id="repeat_of_a_running_attempt"),
        pytest.param(False, 2, 2, False, False, id="repeat_after_the_attempt_exited"),
        pytest.param(True, 1, 2, False, False, id="newer_attempt"),
        pytest.param(True, None, 1, False, False, id="first_resume_of_a_run"),
        pytest.param(True, 2, None, False, False, id="unnumbered_request"),
    ],
)
def test_how_a_start_request_compares_with_the_tracked_worker(
    tracked_alive: bool,
    tracked_attempt: int | None,
    requested_attempt: int | None,
    stale: bool,
    running: bool,
):
    server = _server_with_records(
        {"run-1": (_process(tracked_alive), mock.Mock(), tracked_attempt)}
    )
    assert server._is_stale_resume_request("run-1", requested_attempt) is stale  # noqa: SLF001
    assert server._is_running_resume_attempt("run-1", requested_attempt) is running  # noqa: SLF001


def test_the_first_worker_exiting_after_the_run_was_resumed_does_not_fail_it():
    # The host tagged the run and moved it to STARTING before the code server saw the run's first
    # worker exit.
    with dg.instance_for_test() as instance:
        run = instance.add_run(
            dg.DagsterRun(
                job_name="job",
                run_id=make_new_run_id(),
                status=DagsterRunStatus.STARTING,
                tags={RESUME_ATTEMPT_NUMBER_TAG: "1"},
            )
        )
        instance.report_dagster_event(
            dg.DagsterEvent(DagsterEventType.RUN_SUSPENDED.value, job_name="job"),
            run_id=run.run_id,
        )
        instance.run_storage.handle_run_event(
            run.run_id, dg.DagsterEvent(DagsterEventType.RUN_STARTING.value, job_name="job")
        )
        server = _server_with_records(
            {run.run_id: (_process(alive=False, exitcode=0), instance.get_ref(), None)}
        )

        server._check_for_orphaned_runs()  # noqa: SLF001

        assert run.run_id not in server._executions  # noqa: SLF001
        assert check.not_none(instance.get_run_by_id(run.run_id)).status == (
            DagsterRunStatus.STARTING
        )


def test_a_failed_start_clears_only_its_own_record():
    newer_worker, late_older_worker = mock.Mock(), mock.Mock()
    server = _server_with_records({"run-1": (newer_worker, mock.Mock(), 2)})

    # A late request for attempt 1 was never recorded; its failure leaves attempt 2's record.
    server._clear_run_started_by("run-1", late_older_worker)  # noqa: SLF001
    assert server._executions["run-1"][0] is newer_worker  # noqa: SLF001

    server._clear_run_started_by("run-1", newer_worker)  # noqa: SLF001
    assert "run-1" not in server._executions  # noqa: SLF001
    assert "run-1" not in server._termination_events  # noqa: SLF001


def test_a_failed_start_with_no_record_does_not_raise():
    server = _server_with_records({})
    server._clear_run_started_by("run-1", mock.Mock())  # noqa: SLF001


def _server_with_one_worker(alive: bool) -> tuple[DagsterApiServer, mock.Mock]:
    server = _server_with_records({"run-1": (_process(alive), mock.Mock(), None)})
    # A dead worker can leave its termination event locked, so a call on it would never return.
    event = mock.Mock()
    event.is_set.side_effect = AssertionError("read the termination event")
    server._termination_events["run-1"] = event  # noqa: SLF001
    return server, event


@pytest.mark.parametrize(
    "alive, cancel_requested, can_cancel",
    [
        pytest.param(True, False, True, id="running"),
        pytest.param(True, True, False, id="cancel-requested"),
        pytest.param(False, False, False, id="exited"),
    ],
)
def test_can_cancel_reads_the_servers_records_not_the_termination_event(
    alive: bool, cancel_requested: bool, can_cancel: bool
):
    server, event = _server_with_one_worker(alive)
    if cancel_requested:
        server._termination_times["run-1"] = 0.0  # noqa: SLF001
    assert _can_cancel(server, "run-1") is can_cancel
    event.is_set.assert_not_called()


def _can_cancel(server: DagsterApiServer, run_id: str) -> bool:
    reply = server.CanCancelExecution(
        dagster_api_pb2.CanCancelExecutionRequest(
            serialized_can_cancel_execution_request=dg.serialize_value(
                CanCancelExecutionRequest(run_id=run_id)
            )
        ),
        mock.Mock(),
    )
    return dg.deserialize_value(
        reply.serialized_can_cancel_execution_result, CanCancelExecutionResult
    ).can_cancel


@pytest.mark.parametrize("alive", [True, False], ids=["running", "exited"])
def test_a_cancel_sets_the_termination_event_only_while_the_worker_is_alive(alive: bool):
    server, event = _server_with_one_worker(alive)
    reply = server.CancelExecution(
        dagster_api_pb2.CancelExecutionRequest(
            serialized_cancel_execution_request=dg.serialize_value(
                CancelExecutionRequest(run_id="run-1")
            )
        ),
        mock.Mock(),
    )
    result = dg.deserialize_value(reply.serialized_cancel_execution_result, CancelExecutionResult)
    assert result.success
    assert event.set.called is alive
    assert "run-1" in server._termination_times  # noqa: SLF001


def test_a_resumed_worker_can_be_cancelled_after_a_cancel_of_the_worker_it_replaced():
    server = _server_with_records({"run-1": (_process(alive=False, exitcode=0), mock.Mock(), None)})
    # A cancel reached the exited worker before the orphaned-run check cleared its record.
    server._termination_times["run-1"] = 0.0  # noqa: SLF001
    server._loaded_repositories = mock.MagicMock()  # noqa: SLF001
    resumed_worker = _process(alive=True)
    server._mp_ctx = mock.Mock()  # noqa: SLF001
    server._mp_ctx.Process.return_value = resumed_worker  # noqa: SLF001
    server._mp_ctx.Queue.return_value.get_nowait.return_value = StartRunInSubprocessSuccessful()  # noqa: SLF001
    args = mock.Mock(run_id="run-1", resume_attempt_number=1)
    with mock.patch("dagster._grpc.server.deserialize_value", return_value=args):
        server.StartRun(
            dagster_api_pb2.StartRunRequest(serialized_execute_run_args=""), mock.Mock()
        )

    assert server._executions["run-1"][0] is resumed_worker  # noqa: SLF001
    assert _can_cancel(server, "run-1")
