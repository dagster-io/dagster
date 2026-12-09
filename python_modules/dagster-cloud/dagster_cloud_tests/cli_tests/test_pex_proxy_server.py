from unittest import mock

import grpc
import pytest
from dagster._core.remote_origin import RegisteredCodeLocationOrigin, RemoteRepositoryOrigin
from dagster._grpc.__generated__ import dagster_api_pb2
from dagster._grpc.client import DEFAULT_GRPC_TIMEOUT
from dagster._grpc.types import PollExternalRunsArgs
from dagster._serdes import serialize_value
from dagster_cloud.pex.grpc.server.server import DagsterPexProxyApiServer
from dagster_cloud.pex.grpc.types import PexServerHandle

ARGS = PollExternalRunsArgs(
    repository_origin=RemoteRepositoryOrigin(RegisteredCodeLocationOrigin("loc"), "__repository__"),
    instance_ref=None,
    items=[],
)
REQUEST = dagster_api_pb2.PollExternalRunsRequest(
    serialized_poll_external_runs_args=serialize_value(ARGS)
)


def _context() -> mock.Mock:
    context = mock.Mock()
    context.invocation_metadata.return_value = [
        ("deployment", "prod"),
        ("location", "loc"),
        ("timestamp", "1"),
    ]
    return context


class _Unimplemented(grpc.RpcError):
    def code(self):
        return grpc.StatusCode.UNIMPLEMENTED

    def details(self):
        return "Method not implemented!"


def test_poll_external_runs_is_passed_to_the_locations_code_server():
    client = mock.Mock()
    manager = mock.Mock()
    manager.get_pex_grpc_client_or_error.return_value = client

    reply = DagsterPexProxyApiServer(manager).PollExternalRuns(REQUEST, _context())

    assert reply is client._get_response.return_value  # noqa: SLF001
    client._get_response.assert_called_once_with(  # noqa: SLF001
        "PollExternalRuns", REQUEST, max(DEFAULT_GRPC_TIMEOUT, ARGS.grpc_timeout)
    )
    manager.get_pex_grpc_client_or_error.assert_called_once_with(PexServerHandle("prod", "loc", 1))


def test_a_code_server_without_the_call_answers_unimplemented_through_the_proxy():
    # The agent checks a code server's version with an empty poll and reads UNIMPLEMENTED as "too
    # old to resume", so the proxy must pass that code on rather than replace it.
    client = mock.Mock()
    client._get_response.side_effect = _Unimplemented()  # noqa: SLF001
    manager = mock.Mock()
    manager.get_pex_grpc_client_or_error.return_value = client
    context = _context()
    context.abort.side_effect = RuntimeError("aborted")

    with pytest.raises(RuntimeError, match="aborted"):
        DagsterPexProxyApiServer(manager).PollExternalRuns(REQUEST, context)

    context.abort.assert_called_once_with(grpc.StatusCode.UNIMPLEMENTED, "Method not implemented!")
