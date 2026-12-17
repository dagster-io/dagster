"""Agent handling of the two requests behind suspended runs."""

from unittest import mock

import grpc
import pytest
from dagster import DagsterRun, DagsterRunStatus
from dagster._core.definitions.external_run_status import ExternalRunState, ExternalRunStatus
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle
from dagster._core.errors import DagsterUserCodeUnreachableError
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.launcher.base import ResumeRunContext
from dagster._core.launcher.default_run_launcher import DefaultRunLauncher
from dagster._core.remote_origin import (
    RegisteredCodeLocationOrigin,
    RemoteJobOrigin,
    RemoteRepositoryOrigin,
)
from dagster._core.storage.tags import RESUME_ATTEMPT_NUMBER_TAG, RESUMED_WORKER_ATTEMPT_NUMBER_TAG
from dagster._grpc.types import (
    ExternalRunPollResult,
    ExternalRunToPoll,
    PollError,
    PollErrorKind,
    PollExternalRunsArgs,
    PollExternalRunsResult,
)
from dagster._serdes import serialize_value
from dagster._time import get_current_timestamp
from dagster._utils.error import SerializableErrorInfo
from dagster_cloud.agent.dagster_cloud_agent import (
    AGENT_MAX_EXTERNAL_RUN_CANCEL_THREADPOOL_WORKERS,
    AGENT_MAX_EXTERNAL_RUN_POLL_THREADPOOL_WORKERS,
    DagsterCloudAgent,
)
from dagster_cloud.api.dagster_cloud_api import (
    DagsterCloudApi,
    DagsterCloudApiErrorResponse,
    DagsterCloudApiGrpcResponse,
    DagsterCloudApiRequest,
    DagsterCloudApiSuccess,
    ResumeSuspendedRunArgs,
)
from dagster_cloud.util import NON_ISOLATED_RUN_TAG_PAIR, SERVER_HANDLE_TAG

AGENT_MODULE = "dagster_cloud.agent.dagster_cloud_agent"
DEPLOYMENT = "prod"
LOCATION = RegisteredCodeLocationOrigin("orders_location")
REPOSITORY = RemoteRepositoryOrigin(LOCATION, "__repository__")


def _request(api: DagsterCloudApi, args) -> DagsterCloudApiRequest:
    return DagsterCloudApiRequest(
        request_id="req", request_api=api, request_args=args, deployment_name=DEPLOYMENT
    )


def _run(isolated: bool) -> DagsterRun:
    return DagsterRun(
        job_name="suspended_job",
        run_id="run-1",
        tags={} if isolated else {NON_ISOLATED_RUN_TAG_PAIR[0]: NON_ISOLATED_RUN_TAG_PAIR[1]},
        remote_job_origin=RemoteJobOrigin(REPOSITORY, "suspended_job"),
    )


def _on_attempt(run: DagsterRun, attempt: str) -> DagsterRun:
    """The run as the host sends it: tagged with the resume attempt, other tags kept."""
    return run.with_tags({**run.tags, RESUME_ATTEMPT_NUMBER_TAG: attempt})


def _identity_tags(agent: DagsterCloudAgent) -> dict[str, str]:
    return {"dagster/agent_id": agent._instance.instance_uuid}  # noqa: SLF001


class _Unimplemented(grpc.RpcError):
    def code(self):
        return grpc.StatusCode.UNIMPLEMENTED


@pytest.fixture
def agent(agent_instance) -> DagsterCloudAgent:
    return DagsterCloudAgent(agent_instance)


@pytest.fixture
def from_ref():
    with mock.patch("dagster_cloud.agent.dagster_cloud_agent.DagsterInstance.from_ref") as from_ref:
        yield from_ref


@pytest.fixture
def scoped_instance(from_ref):
    return from_ref.return_value.__enter__.return_value


def test_poll_forwards_to_the_code_server_with_an_instance_ref(agent):
    args = PollExternalRunsArgs(
        repository_origin=REPOSITORY, instance_ref=None, items=[], timeout=5
    )
    client = mock.Mock()
    client.poll_external_runs.return_value = "serialized result"
    with mock.patch.object(agent, "_get_grpc_client", return_value=client):
        response = agent._handle_api_request(  # noqa: SLF001
            _request(DagsterCloudApi.POLL_EXTERNAL_RUNS, args),
            DEPLOYMENT,
            False,
            mock.Mock(),
        )

    assert response == DagsterCloudApiGrpcResponse(serialized_response_or_error="serialized result")
    [(forwarded,), _] = client.poll_external_runs.call_args
    assert forwarded.repository_origin == REPOSITORY
    assert forwarded.instance_ref is not None


def test_poll_explains_an_outdated_code_server(agent):
    args = PollExternalRunsArgs(
        repository_origin=REPOSITORY, instance_ref=None, items=[], timeout=5
    )
    client = mock.Mock()
    error = DagsterUserCodeUnreachableError("unreachable")
    error.__cause__ = _Unimplemented()
    client.poll_external_runs.side_effect = error
    with (
        mock.patch.object(agent, "_get_grpc_client", return_value=client),
        pytest.raises(Exception, match="cannot poll external runs"),
    ):
        agent._handle_api_request(  # noqa: SLF001
            _request(DagsterCloudApi.POLL_EXTERNAL_RUNS, args),
            DEPLOYMENT,
            False,
            mock.Mock(),
        )


def _cancel_args(run_id: str | None = "run-1", cancel: bool = True) -> PollExternalRunsArgs:
    return PollExternalRunsArgs(
        repository_origin=REPOSITORY,
        instance_ref=None,
        items=[
            ExternalRunToPoll(
                handle=ExternalRunLaunchHandle(
                    engine_name="fake",
                    external_run_id=external_id,
                    step_key=f"step_{external_id}",
                    retry_number=0,
                    launched_at=0.0,
                ),
                job_name="suspended_job",
                resource_key="fake",
            )
            for external_id in ["a", "b"]
        ],
        timeout=5,
        cancel=cancel,
        run_id=run_id,
    )


def _outdated_code_server() -> Exception:
    error = DagsterUserCodeUnreachableError("unreachable")
    error.__cause__ = _Unimplemented()
    return error


NOT_CANCELLED = "Could not cancel external run(s) a for step step_a, b for step step_b"
RUNNING = ExternalRunPollResult(status=ExternalRunStatus(state=ExternalRunState.RUNNING))


@pytest.mark.parametrize(
    ("answer", "messages", "raises"),
    [
        pytest.param(
            PollExternalRunsResult(
                results=[
                    ExternalRunPollResult(status=None),
                    ExternalRunPollResult(
                        status=None,
                        error=PollError(
                            kind=PollErrorKind.POLL_FAILED,
                            message="cancel raised RuntimeError: down",
                        ),
                    ),
                ],
                cancelled=True,
            ),
            [
                "Cancel accepted for external run(s) a for step step_a.",
                "Could not cancel external run(s) b for step step_b"
                " (POLL_FAILED: cancel raised RuntimeError: down).",
            ],
            None,
            id="one-cancelled-one-failed",
        ),
        pytest.param(
            PollExternalRunsResult(results=[RUNNING, RUNNING]),
            [f"{NOT_CANCELLED} (the code server predates cancelling external runs)."],
            None,
            id="polled-instead",
        ),
        pytest.param(
            PollExternalRunsResult(
                results=[],
                error=SerializableErrorInfo(
                    message="DagsterInvariantViolationError: boom\nmore detail\n",
                    stack=[],
                    cls_name=None,
                ),
                cancelled=True,
            ),
            [f"{NOT_CANCELLED} (the code server failed: DagsterInvariantViolationError: boom)."],
            None,
            id="code-server-failed",
        ),
        pytest.param(
            PollExternalRunsResult(results=[ExternalRunPollResult(status=None)], cancelled=True),
            [f"{NOT_CANCELLED} (the code server answered for 1 of them)."],
            None,
            id="wrong-result-count",
        ),
        pytest.param(
            DagsterUserCodeUnreachableError("deadline exceeded"),
            [
                f"{NOT_CANCELLED} (the request failed: DagsterUserCodeUnreachableError: deadline"
                " exceeded)."
            ],
            "deadline exceeded",
            id="code-server-unreachable",
        ),
        pytest.param(
            _outdated_code_server(),
            [
                f"{NOT_CANCELLED} (the request failed: Exception: Code location orders_location"
                " runs a version of dagster that cannot poll external runs. Redeploy it with a"
                " newer version.)."
            ],
            "cannot poll external runs",
            id="code-server-too-old",
        ),
    ],
)
def test_the_agent_writes_a_cancels_outcome_to_the_runs_log(
    agent, scoped_instance, answer, messages, raises
):
    # The host does not wait for a cancel's answer, so the agent, which sees every outcome, writes it.
    client = mock.Mock()
    if isinstance(answer, Exception):
        client.poll_external_runs.side_effect = answer
    else:
        client.poll_external_runs.return_value = serialize_value(answer)
    request = _request(DagsterCloudApi.POLL_EXTERNAL_RUNS, _cancel_args())
    with mock.patch.object(agent, "_get_grpc_client", return_value=client):
        if raises:
            # the request's own error, after the outcome is written
            with pytest.raises(Exception, match=raises):
                agent._handle_api_request(request, DEPLOYMENT, False, mock.Mock())  # noqa: SLF001
        else:
            agent._handle_api_request(request, DEPLOYMENT, False, mock.Mock())  # noqa: SLF001

    calls = scoped_instance.report_engine_event.call_args_list
    assert [c.args[0] for c in calls] == messages
    assert all(c.kwargs == {"run_id": "run-1", "job_name": "suspended_job"} for c in calls)


@pytest.mark.parametrize(
    "args",
    [
        pytest.param(_cancel_args(cancel=False), id="poll"),
        pytest.param(_cancel_args(run_id=None), id="cancel-without-a-run"),
    ],
)
def test_only_a_cancel_for_a_run_writes_to_a_runs_log(agent, scoped_instance, args):
    client = mock.Mock()
    client.poll_external_runs.return_value = serialize_value(
        PollExternalRunsResult(results=[RUNNING, RUNNING])
    )
    with mock.patch.object(agent, "_get_grpc_client", return_value=client):
        agent._handle_api_request(  # noqa: SLF001
            _request(DagsterCloudApi.POLL_EXTERNAL_RUNS, args), DEPLOYMENT, False, mock.Mock()
        )

    scoped_instance.report_engine_event.assert_not_called()


CANCELLED_BOTH = PollExternalRunsResult(
    results=[ExternalRunPollResult(status=None), ExternalRunPollResult(status=None)],
    cancelled=True,
)
ONE_CANCELLED_ONE_FAILED = PollExternalRunsResult(
    results=[
        ExternalRunPollResult(status=None),
        ExternalRunPollResult(
            status=None, error=PollError(kind=PollErrorKind.POLL_FAILED, message="down")
        ),
    ],
    cancelled=True,
)
CANCELLED_A = "Cancel accepted for external run(s) a for step step_a."
CANCELLED_BOTH_MESSAGE = "Cancel accepted for external run(s) a for step step_a, b for step step_b."
FAILED_B = "Could not cancel external run(s) b for step step_b (POLL_FAILED: down)."
UNREACHABLE = (
    f"{NOT_CANCELLED} (the request failed: DagsterUserCodeUnreachableError: deadline exceeded)."
)
NOT_WRITTEN = "Could not write the outcome of cancelling external runs to the log of run run-1."
NOT_CLOSED = (
    "Could not close the instance used to write the outcome of cancelling external runs to the log"
    " of run run-1."
)


def _host_unreachable() -> Exception:
    return Exception("host unreachable")


@pytest.mark.parametrize(
    ("answer", "writes", "instance", "attempted", "logged"),
    [
        pytest.param(
            serialize_value(CANCELLED_BOTH),
            _host_unreachable,
            "ok",
            [CANCELLED_BOTH_MESSAGE],
            [f"{NOT_WRITTEN} {CANCELLED_BOTH_MESSAGE}"],
            id="write-fails",
        ),
        # Only what did not reach the run's log is repeated in the agent's log.
        pytest.param(
            serialize_value(ONE_CANCELLED_ONE_FAILED),
            lambda: [None, _host_unreachable()],
            "ok",
            [CANCELLED_A, FAILED_B],
            [f"{NOT_WRITTEN} {FAILED_B}"],
            id="second-write-fails",
        ),
        # Every message reached the run's log, so the agent does not say one is missing.
        pytest.param(
            serialize_value(CANCELLED_BOTH),
            lambda: None,
            "close-fails",
            [CANCELLED_BOTH_MESSAGE],
            [NOT_CLOSED],
            id="close-fails",
        ),
        # Each failure is logged with its own error.
        pytest.param(
            serialize_value(ONE_CANCELLED_ONE_FAILED),
            lambda: [None, _host_unreachable()],
            "close-fails",
            [CANCELLED_A, FAILED_B],
            [f"{NOT_WRITTEN} {FAILED_B}", NOT_CLOSED],
            id="write-and-close-fail",
        ),
        pytest.param(
            serialize_value(CANCELLED_BOTH),
            lambda: None,
            "open-fails",
            [],
            [f"{NOT_WRITTEN} {CANCELLED_BOTH_MESSAGE}"],
            id="open-fails",
        ),
        pytest.param(
            serialize_value(CANCELLED_BOTH),
            lambda: None,
            "enter-fails",
            [],
            [f"{NOT_WRITTEN} {CANCELLED_BOTH_MESSAGE}"],
            id="enter-fails",
        ),
        pytest.param(
            DagsterUserCodeUnreachableError("deadline exceeded"),
            _host_unreachable,
            "ok",
            [UNREACHABLE],
            [f"{NOT_WRITTEN} {UNREACHABLE}"],
            id="write-fails-after-the-request-failed",
        ),
        pytest.param(
            "not a result",
            lambda: None,
            "ok",
            [],
            [NOT_WRITTEN],
            id="unreadable-result",
        ),
    ],
)
def test_a_cancel_outcome_that_cannot_be_written_goes_to_the_agents_log(
    agent, from_ref, scoped_instance, answer, writes, instance, attempted, logged
):
    client = mock.Mock()
    if isinstance(answer, Exception):
        client.poll_external_runs.side_effect = answer
    else:
        client.poll_external_runs.return_value = answer
    scoped_instance.report_engine_event.side_effect = writes()
    if instance == "open-fails":
        from_ref.side_effect = _host_unreachable()
    elif instance == "enter-fails":
        from_ref.return_value.__enter__.side_effect = _host_unreachable()
    elif instance == "close-fails":
        from_ref.return_value.__exit__.side_effect = _host_unreachable()
    request = _request(DagsterCloudApi.POLL_EXTERNAL_RUNS, _cancel_args())
    with (
        mock.patch.object(agent, "_get_grpc_client", return_value=client),
        mock.patch.object(agent, "_logger") as logger,
    ):
        if isinstance(answer, Exception):
            # The request's own error is raised, not the failed write's.
            with pytest.raises(DagsterUserCodeUnreachableError, match="deadline exceeded"):
                agent._handle_api_request(request, DEPLOYMENT, False, mock.Mock())  # noqa: SLF001
        else:
            # The code server's answer still goes back, though nothing reads it.
            response = agent._handle_api_request(  # noqa: SLF001
                request, DEPLOYMENT, False, mock.Mock()
            )
            assert response == DagsterCloudApiGrpcResponse(serialized_response_or_error=answer)

    calls = scoped_instance.report_engine_event.call_args_list
    assert [c.args[0] for c in calls] == attempted
    assert all(c.kwargs == {"run_id": "run-1", "job_name": "suspended_job"} for c in calls)
    assert [c.args for c in logger.exception.call_args_list] == [(m,) for m in logged]


def test_resume_non_isolated_run_through_the_code_server(agent, scoped_instance):
    run = _on_attempt(_run(isolated=False), "2")
    user_code_launcher = mock.Mock()
    scoped_instance.get_run_by_id.return_value = run.with_status(DagsterRunStatus.STARTING)
    server = user_code_launcher.get_grpc_server.return_value
    server.server_handle = "server-2"

    with mock.patch.object(DefaultRunLauncher, "launch_run_from_grpc_client") as launch:
        response = agent._handle_api_request(  # noqa: SLF001
            _request(DagsterCloudApi.RESUME_SUSPENDED_RUN, ResumeSuspendedRunArgs(dagster_run=run)),
            DEPLOYMENT,
            False,
            user_code_launcher,
        )

    assert response == DagsterCloudApiSuccess()
    user_code_launcher.get_grpc_server.assert_called_once_with(DEPLOYMENT, LOCATION.location_name)
    scoped_instance.add_run_tags.assert_called_once_with(
        "run-1", new_tags={**_identity_tags(agent), SERVER_HANDLE_TAG: "server-2"}
    )
    launch.assert_called_once_with(
        scoped_instance,
        run,
        server.server_endpoint.create_client.return_value,
        resume_mode=ResumeMode.SUSPENSION,
        resume_attempt_number=2,
    )
    [message] = [c.args[0] for c in scoped_instance.report_engine_event.call_args_list]
    assert message.endswith("is resuming run run-1")
    # The agent checked the server's version with an empty poll before starting the worker, through
    # the same client.
    server.server_endpoint.create_client.assert_called_once_with()
    client = server.server_endpoint.create_client.return_value
    [empty_poll] = [c.args[0] for c in client.poll_external_runs.call_args_list]
    assert empty_poll.items == [] and empty_poll.repository_origin == REPOSITORY
    assert empty_poll.instance_ref is not None


@pytest.mark.parametrize("isolated", [False, True], ids=["non-isolated", "isolated"])
def test_resume_raises_for_an_outdated_code_server(agent, scoped_instance, isolated):
    run = _on_attempt(_run(isolated=isolated), "1")
    scoped_instance.get_run_launcher_for_run.return_value.supports_resume_run = True
    scoped_instance.get_run_by_id.return_value = run.with_status(DagsterRunStatus.STARTING)
    user_code_launcher = mock.Mock()
    client = (
        user_code_launcher.get_grpc_server.return_value.server_endpoint.create_client.return_value
    )
    client.poll_external_runs.side_effect = DagsterUserCodeUnreachableError("no such rpc")
    client.poll_external_runs.side_effect.__cause__ = _Unimplemented()

    with (
        mock.patch.object(DefaultRunLauncher, "launch_run_from_grpc_client") as launch,
        pytest.raises(Exception, match="cannot resume suspended runs"),
    ):
        agent._handle_api_request(  # noqa: SLF001
            _request(DagsterCloudApi.RESUME_SUSPENDED_RUN, ResumeSuspendedRunArgs(dagster_run=run)),
            DEPLOYMENT,
            False,
            user_code_launcher,
        )

    launch.assert_not_called()
    scoped_instance.get_run_launcher_for_run.return_value.resume_run.assert_not_called()
    scoped_instance.add_run_tags.assert_not_called()


@pytest.mark.parametrize("attempt", ["1", "2"])
def test_resume_isolated_run_through_a_launcher_that_supports_it(agent, scoped_instance, attempt):
    # The host writes the attempt number to the run's tags before sending the request.
    run = _run(isolated=True).with_tags({RESUME_ATTEMPT_NUMBER_TAG: attempt})
    scoped_instance.get_run_by_id.return_value = run.with_status(DagsterRunStatus.STARTING)
    launcher = scoped_instance.get_run_launcher_for_run.return_value
    launcher.supports_resume_run = True

    response = agent._handle_api_request(  # noqa: SLF001
        _request(DagsterCloudApi.RESUME_SUSPENDED_RUN, ResumeSuspendedRunArgs(dagster_run=run)),
        DEPLOYMENT,
        False,
        mock.Mock(),
    )

    assert response == DagsterCloudApiSuccess()
    launcher.resume_run.assert_called_once_with(
        ResumeRunContext(
            dagster_run=run,
            workspace=None,
            resume_attempt_number=int(attempt),
            resume_mode=ResumeMode.SUSPENSION,
        )
    )
    # The worker's attempt is recorded once the launcher has started it and written its tags.
    writes = [
        call
        for call in scoped_instance.mock_calls
        if call[0] in ("add_run_tags", "get_run_launcher_for_run().resume_run")
    ]
    assert writes == [
        mock.call.add_run_tags("run-1", _identity_tags(agent)),
        mock.call.get_run_launcher_for_run().resume_run(mock.ANY),
        mock.call.add_run_tags("run-1", {RESUMED_WORKER_ATTEMPT_NUMBER_TAG: attempt}),
    ]
    scoped_instance.count_resume_run_attempts.assert_not_called()


@pytest.mark.parametrize(
    "status, current_attempt",
    [
        pytest.param(DagsterRunStatus.STARTING, "3", id="renumbered"),
        pytest.param(DagsterRunStatus.SUSPENDED, "2", id="moved_back_to_suspended"),
    ],
)
@pytest.mark.parametrize("isolated", [True, False], ids=["isolated", "non-isolated"])
def test_a_request_for_an_attempt_the_run_has_moved_past_starts_no_worker(
    agent, scoped_instance, isolated, status, current_attempt
):
    run = _on_attempt(_run(isolated=isolated), "2")
    scoped_instance.get_run_by_id.return_value = _on_attempt(run, current_attempt).with_status(
        status
    )
    launcher = scoped_instance.get_run_launcher_for_run.return_value
    launcher.supports_resume_run = True

    with mock.patch.object(DefaultRunLauncher, "launch_run_from_grpc_client") as launch:
        response = agent._handle_api_request(  # noqa: SLF001
            _request(DagsterCloudApi.RESUME_SUSPENDED_RUN, ResumeSuspendedRunArgs(dagster_run=run)),
            DEPLOYMENT,
            False,
            mock.Mock(),
        )

    assert response == DagsterCloudApiSuccess()
    launcher.resume_run.assert_not_called()
    launch.assert_not_called()
    # The current worker's tags are left as they are.
    scoped_instance.add_run_tags.assert_not_called()
    [message] = [c.args[0] for c in scoped_instance.report_engine_event.call_args_list]
    assert message.startswith("Ignoring the request to resume run run-1 for attempt 2")


def test_a_failed_write_of_the_started_attempt_does_not_fail_the_resume(agent, scoped_instance):
    run = _on_attempt(_run(isolated=True), "1")
    scoped_instance.get_run_by_id.return_value = run.with_status(DagsterRunStatus.STARTING)
    launcher = scoped_instance.get_run_launcher_for_run.return_value
    launcher.supports_resume_run = True
    # The identity tags are written; the tag written after the worker started is not.
    scoped_instance.add_run_tags.side_effect = [None, Exception("storage unavailable")]

    response = agent._handle_api_request(  # noqa: SLF001
        _request(DagsterCloudApi.RESUME_SUSPENDED_RUN, ResumeSuspendedRunArgs(dagster_run=run)),
        DEPLOYMENT,
        False,
        mock.Mock(),
    )

    # The worker started, so the host must not count this resume as failed.
    assert response == DagsterCloudApiSuccess()
    launcher.resume_run.assert_called_once()


@pytest.mark.parametrize("isolated", [False, True], ids=["non-isolated", "isolated"])
def test_resume_raises_for_a_request_without_an_attempt_number(agent, scoped_instance, isolated):
    run = _run(isolated=isolated)
    scoped_instance.get_run_by_id.return_value = run.with_status(DagsterRunStatus.STARTING)
    launcher = scoped_instance.get_run_launcher_for_run.return_value
    launcher.supports_resume_run = True

    with pytest.raises(Exception, match=r"carries no .*resume_attempt_number"):
        agent._handle_api_request(  # noqa: SLF001
            _request(DagsterCloudApi.RESUME_SUSPENDED_RUN, ResumeSuspendedRunArgs(dagster_run=run)),
            DEPLOYMENT,
            False,
            mock.Mock(),
        )
    launcher.resume_run.assert_not_called()


def test_resume_isolated_run_fails_clearly_when_the_launcher_cannot_resume(agent, scoped_instance):
    run = _on_attempt(_run(isolated=True), "1")
    scoped_instance.get_run_by_id.return_value = run.with_status(DagsterRunStatus.STARTING)
    launcher = scoped_instance.get_run_launcher_for_run.return_value
    launcher.supports_resume_run = False

    with pytest.raises(Exception, match="does not support resume_run"):
        agent._handle_api_request(  # noqa: SLF001
            _request(DagsterCloudApi.RESUME_SUSPENDED_RUN, ResumeSuspendedRunArgs(dagster_run=run)),
            DEPLOYMENT,
            False,
            mock.Mock(),
        )
    launcher.resume_run.assert_not_called()


@pytest.mark.parametrize("isolated", [True, False], ids=["isolated", "non-isolated"])
@pytest.mark.parametrize(
    "server_unavailable", [True, False], ids=["server-unavailable", "check-unanswered"]
)
def test_a_resume_raises_when_the_code_server_cannot_be_checked(
    agent, scoped_instance, isolated, server_unavailable
):
    # Raising fails this resume attempt, and the host tries again on a later tick.
    run = _on_attempt(_run(isolated=isolated), "1")
    scoped_instance.get_run_by_id.return_value = run.with_status(DagsterRunStatus.STARTING)
    launcher = scoped_instance.get_run_launcher_for_run.return_value
    launcher.supports_resume_run = True
    user_code_launcher = mock.Mock()
    if server_unavailable:
        user_code_launcher.get_grpc_server.side_effect = DagsterUserCodeUnreachableError(
            "reloading"
        )
    else:
        client = user_code_launcher.get_grpc_server.return_value.server_endpoint.create_client.return_value
        client.poll_external_runs.side_effect = DagsterUserCodeUnreachableError("deadline exceeded")

    with (
        mock.patch.object(DefaultRunLauncher, "launch_run_from_grpc_client") as launch,
        pytest.raises(DagsterUserCodeUnreachableError),
    ):
        agent._handle_api_request(  # noqa: SLF001
            _request(DagsterCloudApi.RESUME_SUSPENDED_RUN, ResumeSuspendedRunArgs(dagster_run=run)),
            DEPLOYMENT,
            False,
            user_code_launcher,
        )

    launch.assert_not_called()
    launcher.resume_run.assert_not_called()
    scoped_instance.add_run_tags.assert_not_called()


@pytest.mark.parametrize(
    "api, args, location",
    [
        (
            DagsterCloudApi.POLL_EXTERNAL_RUNS,
            PollExternalRunsArgs(
                repository_origin=REPOSITORY, instance_ref=None, items=[], timeout=5
            ),
            "orders_location",
        ),
        (
            DagsterCloudApi.RESUME_SUSPENDED_RUN,
            ResumeSuspendedRunArgs(dagster_run=_on_attempt(_run(isolated=True), "1")),
            "orders_location",
        ),
        (
            DagsterCloudApi.RESUME_SUSPENDED_RUN,
            ResumeSuspendedRunArgs(
                dagster_run=_on_attempt(_run(isolated=True), "1")._replace(remote_job_origin=None)
            ),
            None,
        ),
    ],
    ids=["poll", "resume", "resume-without-a-location"],
)
def test_requests_wait_for_their_locations_code_server(agent, api, args, location):
    # The agent holds a request tied to a location until that location's code server is up.
    json_request = {"requestApi": api.value, "requestBody": serialize_value(_request(api, args))}
    assert agent._get_location_from_request(json_request) == location  # noqa: SLF001


@pytest.mark.parametrize(
    ("api", "body", "pool"),
    [
        pytest.param(
            DagsterCloudApi.POLL_EXTERNAL_RUNS,
            serialize_value(
                _request(DagsterCloudApi.POLL_EXTERNAL_RUNS, _cancel_args(cancel=False))
            ),
            "poll",
            id="poll",
        ),
        # A burst of cancels, as when a backfill of suspended runs is cancelled, would otherwise
        # hold up status checks, or the threads that launch runs.
        pytest.param(
            DagsterCloudApi.POLL_EXTERNAL_RUNS,
            serialize_value(_request(DagsterCloudApi.POLL_EXTERNAL_RUNS, _cancel_args())),
            "cancel",
            id="cancel",
        ),
        pytest.param(DagsterCloudApi.LAUNCH_RUN, "", "main", id="launch"),
        pytest.param(DagsterCloudApi.RESUME_SUSPENDED_RUN, "", "main", id="resume"),
    ],
)
def test_polls_and_cancels_each_run_on_threads_of_their_own(agent, api, body, pool):
    json_request = {"requestApi": api.value, "requestBody": body}
    expected = {
        "poll": agent._external_run_poll_executor,  # noqa: SLF001
        "cancel": agent._external_run_cancel_executor,  # noqa: SLF001
        "main": agent.executor,
    }[pool]
    assert agent._executor_for(json_request) is expected  # noqa: SLF001
    poll_executor = agent._external_run_poll_executor  # noqa: SLF001
    assert poll_executor._max_workers == AGENT_MAX_EXTERNAL_RUN_POLL_THREADPOOL_WORKERS  # noqa: SLF001
    cancel_executor = agent._external_run_cancel_executor  # noqa: SLF001
    assert cancel_executor._max_workers == AGENT_MAX_EXTERNAL_RUN_CANCEL_THREADPOOL_WORKERS  # noqa: SLF001


@pytest.mark.parametrize("cancel", [False, True], ids=["poll", "cancel"])
def test_a_poll_that_waited_too_long_for_a_thread_is_skipped_but_a_cancel_is_not(agent, cancel):
    """The host polls again on its next check, but sends a cancel only once."""
    args = PollExternalRunsArgs(
        repository_origin=REPOSITORY, instance_ref=None, items=[], cancel=cancel
    )
    request = _request(DagsterCloudApi.POLL_EXTERNAL_RUNS, args)
    json_request = {
        "requestId": "req",
        "requestApi": DagsterCloudApi.POLL_EXTERNAL_RUNS.value,
        "requestBody": serialize_value(request),
        "deploymentName": DEPLOYMENT,
        "isBranchDeployment": False,
    }
    with (
        mock.patch(f"{AGENT_MODULE}.upload_api_response") as upload,
        mock.patch(f"{AGENT_MODULE}.UPLOAD_API_RESPONSE_BATCHING_ENABLED", return_value=False),
        mock.patch.object(
            agent, "_handle_api_request", return_value=DagsterCloudApiSuccess()
        ) as handle,
    ):
        agent._process_api_request(  # noqa: SLF001
            json_request,
            mock.Mock(),
            submitted_to_executor_timestamp=get_current_timestamp() - args.grpc_timeout - 1,
        )

    [(_, _, uploaded)] = [c.args for c in upload.call_args_list]
    if cancel:
        handle.assert_called_once()
        assert isinstance(uploaded.response, DagsterCloudApiSuccess)
    else:
        handle.assert_not_called()
        assert isinstance(uploaded.response, DagsterCloudApiErrorResponse)
        assert "Skipped a poll" in uploaded.response.error_infos[0].message
