import shutil
import tempfile
import textwrap
from pathlib import Path
from unittest.mock import MagicMock, PropertyMock

import pytest
from dagster_dg_cli.cli.utils import _workspace_entry_for_project
from dagster_dg_core.context import DG_PROJECT_PYTHON_EXECUTABLE_ENV_VAR
from dagster_dg_core.utils import activate_venv, discover_repo_root, is_windows, pushd
from dagster_shared.utils import environ
from dagster_test.components.test_utils.test_cases import BASIC_INVALID_VALUE, BASIC_MISSING_VALUE
from dagster_test.dg_utils.utils import (
    ProxyRunner,
    assert_projects_loaded_and_exit,
    assert_runner_result,
    create_project_from_components,
    find_free_port,
    install_editable_dg_dev_packages_to_venv,
    isolated_example_project_foo_bar,
    isolated_example_workspace,
    launch_dev_command,
)

# Tests that call `launch_dev_command` are marked `serial` and run in their own tox env
# (see tox.ini). They are not a thread-safety problem: each test uses its own tempdir and a
# `find_free_port()`-allocated port. The issue is resource contention — each test does one or more
# `uv sync`s and then spawns `dg dev`, which must boot `dagster-webserver` and answer a request
# within a 90s handshake window (`_ping_webserver` in dagster_test.dg_utils.utils). Running four of
# these in parallel under xdist starved webserver startup enough to blow past that deadline on CI.


@pytest.mark.serial
@pytest.mark.skipif(is_windows(), reason="Temporarily skipping (signal issues in CLI)..")
def test_dev_workspace_context_success(monkeypatch):
    # The command will use `uv tool run dagster dev` to start the webserver if it
    # cannot find a venv with `dagster` and `dagster-webserver` installed. `uv tool run` will
    # pull the `dagster` package from PyPI. To avoid this, we ensure the workspace directory has a
    # venv with `dagster` and `dagster-webserver` installed.
    dagster_git_repo_dir = str(discover_repo_root(Path(__file__)))
    with (
        ProxyRunner.test() as runner,
        isolated_example_workspace(runner, create_venv=True) as workspace_path,
        environ({"DAGSTER_GIT_REPO_DIR": dagster_git_repo_dir}),
    ):
        with activate_venv(workspace_path / ".venv"):
            result = runner.invoke_create_dagster(
                "project",
                "--use-editable-dagster",
                "project-1",
                "--uv-sync",
            )
            assert_runner_result(result)
            result = runner.invoke_create_dagster(
                "project",
                "--use-editable-dagster",
                "project-2",
                "--uv-sync",
            )
            assert_runner_result(result)

            (Path("project-2") / "src" / "project_2" / "defs" / "my_asset.py").write_text(
                "import dagster as dg\n\n@dg.asset\ndef my_asset(): pass"
            )
            port = find_free_port()
            dev_process = launch_dev_command(["--port", str(port)])
            projects = {"project-1", "project-2"}
            assert_projects_loaded_and_exit(projects, port, dev_process)


@pytest.mark.serial
@pytest.mark.skipif(is_windows(), reason="Temporarily skipping (signal issues in CLI)..")
def test_dev_workspace_context_set_python_executable_from_env_file():
    """Test that the dg dev command properly loads env files from the workspace and projects."""
    dagster_git_repo_dir = str(discover_repo_root(Path(__file__)))
    with (
        ProxyRunner.test() as runner,
        isolated_example_workspace(runner, create_venv=True) as workspace_path,
        environ({"DAGSTER_GIT_REPO_DIR": dagster_git_repo_dir}),
    ):
        with activate_venv(workspace_path / ".venv"):
            result = runner.invoke_create_dagster(
                "project",
                "--use-editable-dagster",
                "project-1",
                "--uv-sync",
            )
            assert_runner_result(result)

            # Now we move the venv to a different location to test
            # DG_PROJECT_PYTHON_EXECUTABLE_ENV_VAR is used.
            Path("project-1/.env").write_text(
                f"{DG_PROJECT_PYTHON_EXECUTABLE_ENV_VAR}=../._venv/bin/python\n", encoding="utf-8"
            )
            shutil.move("project-1/.venv", "._venv")

            result = runner.invoke_create_dagster(
                "project",
                "--use-editable-dagster",
                "project-2",
                "--uv-sync",
            )
            assert_runner_result(result)

            # test with quoted value
            Path("project-2/.env").write_text(
                f"{DG_PROJECT_PYTHON_EXECUTABLE_ENV_VAR}=._venv/bin/python\n", encoding="utf-8"
            )
            shutil.move("project-2/.venv", "project-2/._venv")

            port = find_free_port()
            with (
                tempfile.NamedTemporaryFile() as stdout_file,
                open(stdout_file.name, "w", encoding="utf-8") as stdout,
            ):
                dev_process = launch_dev_command(["--port", str(port)], stdout=stdout)
                projects = {"project-1", "project-2"}
                assert_projects_loaded_and_exit(projects, port, dev_process)

                assert ("Environment variables will not be injected") not in Path(
                    stdout_file.name
                ).read_text(encoding="utf-8")


@pytest.mark.serial
@pytest.mark.skipif(is_windows(), reason="Temporarily skipping (signal issues in CLI)..")
def test_dev_workspace_load_env_files(monkeypatch):
    """Test that the dg dev command properly loads env files from the workspace and projects."""
    dagster_git_repo_dir = str(discover_repo_root(Path(__file__)))
    with (
        ProxyRunner.test() as runner,
        isolated_example_workspace(runner, create_venv=True) as workspace_path,
        environ({"DAGSTER_GIT_REPO_DIR": dagster_git_repo_dir}),
    ):
        with activate_venv(workspace_path / ".venv"):
            Path(".env").write_text("WORKSPACE_ENV_VAR=1\nOVERWRITTEN_ENV_VAR=3", encoding="utf-8")
            result = runner.invoke_create_dagster(
                "project",
                "--use-editable-dagster",
                "project-1",
                "--uv-sync",
            )
            assert_runner_result(result)
            result = runner.invoke_create_dagster(
                "project",
                "--use-editable-dagster",
                "project-2",
                "--uv-sync",
            )
            assert_runner_result(result)

            (Path("project-2") / ".env").write_text("PROJECT_ENV_VAR=2\nOVERWRITTEN_ENV_VAR=4")

            (Path("project-2") / "src" / "project_2" / "defs" / "my_def.py").write_text(
                textwrap.dedent("""
                import os

                assert os.environ["PROJECT_ENV_VAR"] == "2"
                assert os.environ["WORKSPACE_ENV_VAR"] == "1"
                assert os.environ["OVERWRITTEN_ENV_VAR"] == "4"
                """).strip()
            )
            port = find_free_port()
            with (
                tempfile.NamedTemporaryFile() as stdout_file,
                open(stdout_file.name, "w", encoding="utf-8") as stdout,
            ):
                dev_process = launch_dev_command(["--port", str(port)], stdout=stdout)
                projects = {"project-1", "project-2"}
                assert_projects_loaded_and_exit(projects, port, dev_process)

                assert ("Environment variables will not be injected") not in Path(
                    stdout_file.name
                ).read_text(encoding="utf-8")


@pytest.mark.serial
@pytest.mark.skipif(is_windows(), reason="Temporarily skipping (signal issues in CLI)..")
def test_dev_project_context_success():
    with (
        ProxyRunner.test() as runner,
        isolated_example_project_foo_bar(runner, uv_sync=True) as project_path,
    ):
        venv_path = project_path / ".venv"
        install_editable_dg_dev_packages_to_venv(venv_path)

        with activate_venv(venv_path):
            port = find_free_port()
            dev_process = launch_dev_command(["--port", str(port)])
            assert_projects_loaded_and_exit({"foo-bar"}, port, dev_process)


@pytest.mark.skipif(
    is_windows() == "Windows", reason="Temporarily skipping (signal issues in CLI).."
)
def test_dev_has_options_of_dagster_dev():
    from dagster._cli.dev import dev_command as dagster_dev_command
    from dagster_dg_cli.cli.dev import dev_command as dev_command

    exclude_dagster_dev_params = {
        # Exclude options that are used to set the target. `dg dev` does not use.
        "empty_workspace",
        "workspace",
        "python_file",
        "module_name",
        "package_name",
        "attribute",
        "working_directory",
        "grpc_port",
        "grpc_socket",
        "grpc_host",
        "use_ssl",
        # Misc others to exclude
        "use_legacy_code_server_behavior",
        "shutdown_pipe",
    }

    dg_dev_param_names = {param.name for param in dev_command.params}
    dagster_dev_param_names = {param.name for param in dagster_dev_command.params}
    dagster_dev_params_to_check = dagster_dev_param_names - exclude_dagster_dev_params

    unmatched_params = dagster_dev_params_to_check - dg_dev_param_names
    assert not unmatched_params, f"dg dev missing params: {unmatched_params}"


def test_implicit_yaml_check_from_dg_dev() -> None:
    with (
        ProxyRunner.test() as runner,
        create_project_from_components(
            runner,
            BASIC_MISSING_VALUE.component_path,
            BASIC_INVALID_VALUE.component_path,
            local_component_defn_to_inject=BASIC_MISSING_VALUE.component_type_filepath,
            in_workspace=False,
        ) as tmpdir,
    ):
        with pushd(str(tmpdir)):
            result = runner.invoke("dev")
            assert result.exit_code != 0, str(result.output)

            assert BASIC_INVALID_VALUE.check_error_msg and BASIC_MISSING_VALUE.check_error_msg
            BASIC_INVALID_VALUE.check_error_msg(str(result.output))
            BASIC_MISSING_VALUE.check_error_msg(str(result.output))


def test_implicit_yaml_check_from_dg_dev_in_workspace_context() -> None:
    with (
        ProxyRunner.test() as runner,
        create_project_from_components(
            runner,
            BASIC_MISSING_VALUE.component_path,
            BASIC_INVALID_VALUE.component_path,
            local_component_defn_to_inject=BASIC_MISSING_VALUE.component_type_filepath,
            in_workspace=True,
        ) as tmpdir,
    ):
        with pushd(Path(tmpdir).parent):
            result = runner.invoke("dev", "--check-yaml")
            assert result.exit_code != 0, str(result.output)

            assert "--check-yaml is not currently supported in a workspace context" in str(
                result.output
            )

        # It is supported and is the default in a project context within a workspace
        with pushd(tmpdir):
            result = runner.invoke("dev", "--check-yaml")
            assert result.exit_code != 0, str(result.output)

            assert BASIC_INVALID_VALUE.check_error_msg and BASIC_MISSING_VALUE.check_error_msg
            BASIC_INVALID_VALUE.check_error_msg(str(result.output))
            BASIC_MISSING_VALUE.check_error_msg(str(result.output))


@pytest.mark.serial
@pytest.mark.skipif(is_windows(), reason="Temporarily skipping (signal issues in CLI)..")
def test_dev_uses_active_venv_when_flag_set():
    """Test that dev command logs the active venv Python when --use-active-venv is set."""
    dagster_git_repo_dir = str(discover_repo_root(Path(__file__)))
    with (
        ProxyRunner.test() as runner,
        isolated_example_workspace(runner, create_venv=True) as workspace_path,
        environ({"DAGSTER_GIT_REPO_DIR": dagster_git_repo_dir}),
    ):
        venv_path = workspace_path / ".venv"
        install_editable_dg_dev_packages_to_venv(venv_path)

        with activate_venv(venv_path):
            # Create a project
            result = runner.invoke_create_dagster(
                "project", "--use-editable-dagster", "test-project", "--uv-sync"
            )
            assert_runner_result(result)

            # Start dev server with --use-active-venv flag and capture output
            port = find_free_port()
            with (
                tempfile.NamedTemporaryFile() as stdout_file,
                tempfile.NamedTemporaryFile() as stderr_file,
                open(stdout_file.name, "w", encoding="utf-8") as stdout,
                open(stderr_file.name, "w", encoding="utf-8") as stderr,
            ):
                dev_process = launch_dev_command(
                    ["--port", str(port), "--use-active-venv"], stdout=stdout, stderr=stderr
                )
                # The "Using active Python environment:" line is emitted before
                # the webserver boots, so webserver readiness implies the echo
                # has already happened.
                assert_projects_loaded_and_exit({"test-project"}, port, dev_process)

                combined_output = Path(stdout_file.name).read_text(encoding="utf-8") + Path(
                    stderr_file.name
                ).read_text(encoding="utf-8")
                assert "Using active Python environment:" in combined_output, (
                    f"Expected log message about using active Python environment, but got:\n{combined_output}"
                )


# ---------------------------------------------------------------------------
# Tests for missing .venv executable validation (Bug #32923)
# ---------------------------------------------------------------------------


def _make_mock_dg_context(
    project_python_executable: Path,
    project_name: str = "my-project",
) -> MagicMock:
    """Create a mock DgContext with the required attributes for _workspace_entry_for_project."""
    mock_ctx = MagicMock()
    mock_ctx.config.project = True  # truthy to pass the guard
    mock_ctx.code_location_target_module_name = f"{project_name}.definitions"
    mock_ctx.root_module_name = project_name.replace("-", "_")
    mock_ctx.code_location_name = project_name
    mock_ctx.get_path_for_local_module.return_value = Path(f"/workspace/{project_name}/src")

    # project_python_executable is a cached_property on the real DgContext, act as a property
    type(mock_ctx).project_python_executable = PropertyMock(return_value=project_python_executable)
    type(mock_ctx).project_name = PropertyMock(return_value=project_name)
    return mock_ctx


def test_workspace_entry_exits_with_error_when_venv_executable_missing(tmp_path):
    """Bug #32923: When a project's .venv executable does not exist,
    _workspace_entry_for_project should exit with a clear error message
    instead of letting subprocess.Popen raise FileNotFoundError.
    """
    non_existent_exe = tmp_path / ".venv" / "Scripts" / "python.exe"
    mock_ctx = _make_mock_dg_context(
        project_python_executable=non_existent_exe,
        project_name="my-project",
    )

    with pytest.raises(SystemExit) as exc_info:
        _workspace_entry_for_project(mock_ctx, use_executable_path=True)

    assert exc_info.value.code == 1


def test_workspace_entry_error_message_contains_actionable_guidance(tmp_path, capsys):
    """The error message should guide users to create the .venv or use --use-active-venv."""
    non_existent_exe = tmp_path / ".venv" / "Scripts" / "python.exe"
    mock_ctx = _make_mock_dg_context(
        project_python_executable=non_existent_exe,
        project_name="test-project",
    )

    with pytest.raises(SystemExit):
        _workspace_entry_for_project(mock_ctx, use_executable_path=True)

    captured = capsys.readouterr()
    err_output = captured.err
    assert "test-project" in err_output
    assert "python -m venv .venv" in err_output
    assert "dg dev --use-active-venv" in err_output


def test_workspace_entry_succeeds_with_valid_executable(tmp_path):
    """When the executable exists, _workspace_entry_for_project should return
    the entry dict without error.
    """
    exe_path = tmp_path / ".venv" / "Scripts" / "python.exe"
    exe_path.parent.mkdir(parents=True, exist_ok=True)
    exe_path.write_text("")  # create a dummy file

    mock_ctx = _make_mock_dg_context(
        project_python_executable=exe_path,
        project_name="good-project",
    )

    result = _workspace_entry_for_project(mock_ctx, use_executable_path=True)
    assert "python_module" in result
    entry = result["python_module"]
    assert entry["executable_path"] == str(exe_path.resolve())
    assert entry["location_name"] == "good-project"


def test_workspace_entry_skips_validation_when_use_executable_path_is_false(tmp_path):
    """When use_executable_path is False, the executable path is not checked
    and no error should occur even if the .venv doesn't exist.
    """
    non_existent_exe = tmp_path / ".venv" / "Scripts" / "python.exe"
    mock_ctx = _make_mock_dg_context(
        project_python_executable=non_existent_exe,
        project_name="no-venv-project",
    )

    # Should succeed without checking the executable
    result = _workspace_entry_for_project(mock_ctx, use_executable_path=False)
    assert "python_module" in result
    assert "executable_path" not in result["python_module"]
