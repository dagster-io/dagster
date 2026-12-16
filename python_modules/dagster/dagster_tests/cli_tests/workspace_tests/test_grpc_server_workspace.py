from contextlib import ExitStack

import click
import dagster as dg
import pytest
from click.testing import CliRunner
from dagster._check import CheckError
from dagster._cli.utils import assert_no_remaining_opts
from dagster._cli.workspace.cli_target import workspace_opts_to_load_target
from dagster._core.errors import DagsterUserCodeUnreachableError
from dagster._core.remote_origin import GrpcServerCodeLocationOrigin
from dagster._core.test_utils import environ
from dagster._core.workspace.load import location_origins_from_config
from dagster._core.workspace.load_target import GrpcServerTarget
from dagster._grpc.server import GrpcServerProcess
from dagster_shared import seven
from dagster_shared.cli import WorkspaceOpts, workspace_options
from dagster_shared.yaml_utils import safe_load_yaml


@pytest.fixture
def instance():
    with dg.instance_for_test() as instance:
        yield instance


@pytest.mark.skipif(seven.IS_WINDOWS, reason="no named sockets on Windows")
def test_grpc_socket_workspace(instance):
    with GrpcServerProcess(
        instance_ref=instance.get_ref(), wait_on_exit=True
    ) as first_server_process:
        first_server = first_server_process.create_client()
        with GrpcServerProcess(
            instance_ref=instance.get_ref(), wait_on_exit=True
        ) as second_server_process:
            second_server = second_server_process.create_client()
            first_socket = first_server.socket
            second_socket = second_server.socket
            workspace_yaml = f"""
load_from:
- grpc_server:
    host: localhost
    socket: {first_socket}
- grpc_server:
    socket: {second_socket}
    location_name: 'local_port_default_host'
                """

            origins = location_origins_from_config(
                safe_load_yaml(workspace_yaml),
                # fake out as if it were loaded by a yaml file in this directory
                dg.file_relative_path(__file__, "not_a_real.yaml"),
            )

            with ExitStack() as stack:
                code_locations = {
                    name: stack.enter_context(origin.create_location(instance))
                    for name, origin in origins.items()
                }
                assert len(code_locations) == 2

                default_location_name = f"grpc:localhost:{first_socket}"
                assert code_locations.get(default_location_name)
                local_port = code_locations.get(default_location_name)

                assert local_port.socket == first_socket  # ty: ignore[missing-attribute, missing-union-attribute]
                assert local_port.host == "localhost"  # ty: ignore[missing-attribute, missing-union-attribute]
                assert local_port.port is None  # ty: ignore[missing-attribute, missing-union-attribute]

                assert code_locations.get("local_port_default_host")
                local_port_default_host = code_locations.get("local_port_default_host")

                assert local_port_default_host.socket == second_socket  # ty: ignore[missing-attribute, missing-union-attribute]
                assert local_port_default_host.host == "localhost"  # ty: ignore[missing-attribute, missing-union-attribute]
                assert local_port_default_host.port is None  # ty: ignore[missing-attribute, missing-union-attribute]

                assert all(map(lambda x: x.name, code_locations.values()))


def test_grpc_server_env_vars():
    with environ(
        {
            "FOO_PORT": "1234",
            "FOO_SOCKET": "barsocket",
            "FOO_HOST": "barhost",
        }
    ):
        valid_yaml = """
    load_from:
        - grpc_server:
            host:
              env: FOO_HOST
            port:
              env: FOO_PORT
            location_name: 'my_grpc_server_port'
        - grpc_server:
            host:
              env: FOO_HOST
            socket:
              env: FOO_SOCKET
            location_name: 'my_grpc_server_socket'
    """

        origins = location_origins_from_config(
            safe_load_yaml(valid_yaml),
            dg.file_relative_path(__file__, "not_a_real.yaml"),
        )

        assert len(origins) == 2

        port_origin = origins["my_grpc_server_port"]
        assert isinstance(origins["my_grpc_server_port"], GrpcServerCodeLocationOrigin)

        assert port_origin.port == 1234  # ty: ignore[missing-attribute]
        assert port_origin.host == "barhost"  # ty: ignore[missing-attribute]

        socket_origin = origins["my_grpc_server_socket"]
        assert isinstance(origins["my_grpc_server_socket"], GrpcServerCodeLocationOrigin)

        assert socket_origin.socket == "barsocket"  # ty: ignore[missing-attribute]
        assert socket_origin.host == "barhost"  # ty: ignore[missing-attribute]


def test_all_grpc_workspace_opts_reach_origin():
    """Every gRPC workspace option must survive the CLI -> load target -> origin path.

    The origin is what configures the gRPC client, so an option dropped along the way is
    silently ignored rather than rejected.
    """
    captured_origins: list[GrpcServerCodeLocationOrigin] = []

    @click.command(name="test_grpc_opts_command")
    @workspace_options
    def command(**opts: object):
        workspace_opts = WorkspaceOpts.extract_from_cli_options(opts)
        assert_no_remaining_opts(opts)
        target = workspace_opts_to_load_target(workspace_opts)
        assert isinstance(target, GrpcServerTarget)
        captured_origins.extend(target.create_origins())

    runner = CliRunner()
    for args in (
        ["--grpc-port", "4000", "--grpc-host", "barhost", "--use-ssl"],
        ["--grpc-socket", "barsocket", "--grpc-host", "barhost", "--use-ssl"],
        ["--grpc-port", "4000"],
    ):
        result = runner.invoke(command, args)
        assert result.exit_code == 0, result.output

    port_origin, socket_origin, default_origin = captured_origins

    # Compared as whole records rather than field by field, so an option the CLI fails to
    # thread through surfaces here without needing an assertion of its own.
    assert port_origin == GrpcServerCodeLocationOrigin(host="barhost", port=4000, use_ssl=True)
    assert socket_origin == GrpcServerCodeLocationOrigin(
        host="barhost", socket="barsocket", use_ssl=True
    )
    assert default_origin == GrpcServerCodeLocationOrigin(
        host="localhost", port=4000, use_ssl=False
    )


def test_ssl_grpc_server_workspace(instance):
    with GrpcServerProcess(
        instance_ref=instance.get_ref(), force_port=True, wait_on_exit=True
    ) as server_process:
        client = server_process.create_client()
        assert client.heartbeat(echo="Hello")

        port = server_process.port
        ssl_yaml = f"""
load_from:
- grpc_server:
    host: localhost
    port: {port}
    ssl: true
"""
        origins = location_origins_from_config(
            safe_load_yaml(ssl_yaml),
            # fake out as if it were loaded by a yaml file in this directory
            dg.file_relative_path(__file__, "not_a_real.yaml"),
        )
        origin = next(iter(origins.values()))
        assert origin.use_ssl  # ty: ignore[missing-attribute]

        # Actually connecting to the server will fail since it's expecting SSL
        # and we didn't set up the server with SSL
        try:
            with origin.create_location(instance):
                assert False
        except DagsterUserCodeUnreachableError:
            pass


def test_port_range(instance):
    with environ({"DAGSTER_PORT_RANGE": "12345-12399"}):
        with GrpcServerProcess(
            instance_ref=instance.get_ref(), force_port=True, wait_on_exit=True
        ) as server_process:
            assert server_process.port
            assert server_process.port >= 12345
            assert server_process.port <= 12399

    with pytest.raises(Exception, match="DAGSTER_PORT_RANGE must be of the form"):
        with environ({"DAGSTER_PORT_RANGE": "wat"}):
            with GrpcServerProcess(
                instance_ref=instance.get_ref(), force_port=True, wait_on_exit=True
            ) as server_process:
                pass


def test_grpc_server_workspace(instance):
    with GrpcServerProcess(
        instance_ref=instance.get_ref(), force_port=True, wait_on_exit=True
    ) as first_server_process:
        first_server = first_server_process.create_client()
        with GrpcServerProcess(
            instance_ref=instance.get_ref(), force_port=True, wait_on_exit=True
        ) as second_server_process:
            second_server = second_server_process.create_client()
            first_port = first_server.port
            second_port = second_server.port
            workspace_yaml = f"""
load_from:
- grpc_server:
    host: localhost
    port: {first_port}
- grpc_server:
    port: {second_port}
    location_name: 'local_port_default_host'
                """

            origins = location_origins_from_config(
                safe_load_yaml(workspace_yaml),
                # fake out as if it were loaded by a yaml file in this directory
                dg.file_relative_path(__file__, "not_a_real.yaml"),
            )

            with ExitStack() as stack:
                code_locations = {
                    name: stack.enter_context(origin.create_location(instance))
                    for name, origin in origins.items()
                }
                assert len(code_locations) == 2

                default_location_name = f"grpc:localhost:{first_port}"
                assert code_locations.get(default_location_name)
                local_port = code_locations.get(default_location_name)

                assert local_port.port == first_port  # ty: ignore[missing-attribute, missing-union-attribute]
                assert local_port.host == "localhost"  # ty: ignore[missing-attribute, missing-union-attribute]
                assert local_port.socket is None  # ty: ignore[missing-attribute, missing-union-attribute]

                assert code_locations.get("local_port_default_host")
                local_port_default_host = code_locations.get("local_port_default_host")

                assert local_port_default_host.port == second_port  # ty: ignore[missing-attribute, missing-union-attribute]
                assert local_port_default_host.host == "localhost"  # ty: ignore[missing-attribute, missing-union-attribute]
                assert local_port_default_host.socket is None  # ty: ignore[missing-attribute, missing-union-attribute]

                assert all(map(lambda x: x.name, code_locations.values()))


def test_cannot_set_socket_and_port():
    workspace_yaml = """
load_from:
  - grpc_server:
      socket: myname
      port: 5678
    """

    with pytest.raises(CheckError, match="must supply either a socket or a port"):
        location_origins_from_config(
            safe_load_yaml(workspace_yaml),
            # fake out as if it were loaded by a yaml file in this directory
            dg.file_relative_path(__file__, "not_a_real.yaml"),
        )
