import json
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest
from dagster_cloud_cli.commands.ci import (
    DEFAULT_HYBRID_AGENT_HEARTBEAT_TIMEOUT,
    DEFAULT_SERVERLESS_AGENT_HEARTBEAT_TIMEOUT,
    state,
)
from dagster_cloud_cli.entrypoint import app
from dagster_cloud_cli.gql import DagsterPlusDeploymentAgentType
from dagster_cloud_cli.types import CliEventTags
from dagster_cloud_cli.utils import DEFAULT_PYTHON_VERSION
from typer.testing import CliRunner

DAGSTER_CLOUD_YAML = """
locations:
    - location_name: a
      code_source:
          package_name: a
    - location_name: b
      code_source:
          module_name: b
    - location_name: c
      build:
          directory: subdir
          registry: example.com/some-image-name
      code_source:
          module_name: c
      image: docker/c
      working_directory: c
    - location_name: d
      code_source:
          autoload_defs_module_name: autoload_me
"""

AGENT_QUEUE_DAGSTER_CLOUD_YAML = """
locations:
    - location_name: a
      code_source:
          package_name: a
      agent_queue: my-agent-queue
"""


@contextmanager
def with_dagster_yaml(text):
    pwd = os.getcwd()
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            os.mkdir(os.path.join(tmpdir, "subdir"))
            yaml_path = os.path.join(tmpdir, "dagster_cloud.yaml")
            with open(yaml_path, "w", encoding="utf-8") as f:
                f.write(text)
            os.chdir(tmpdir)
            yield tmpdir
    finally:
        os.chdir(pwd)


def test_ci_init_local_branch_deployment(monkeypatch, mocker, empty_config) -> None:
    monkeypatch.setenv("DAGSTER_CLOUD_ORGANIZATION", "some-org")
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "some-org:fake-token")

    with tempfile.TemporaryDirectory() as statedir:
        with with_dagster_yaml(DAGSTER_CLOUD_YAML) as project_dir:
            runner = CliRunner()
            monkeypatch.setenv("DAGSTER_BUILD_STATEDIR", statedir)

            mocker.patch(
                "dagster_cloud_cli.commands.ci.code_location.get_local_branch_name",
                return_value="my-branch",
            )

            mocker.patch(
                "dagster_cloud_cli.commands.metrics.get_source",
                return_value=CliEventTags.source.cli,
            )
            mocker.patch(
                "dagster_cloud_cli.commands.ci.code_location.get_local_repo_name",
                return_value="my-repo",
            )

            mocker.patch(
                "dagster_cloud_cli.commands.ci.code_location._get_local_commit_hash",
                return_value="my-commit-hash",
            )

            mocker.patch(
                "dagster_cloud_cli.gql.create_or_update_branch_deployment",
                return_value="my-branch-deployment",
            )

            result = runner.invoke(
                app,
                [
                    "ci",
                    "init",
                    f"--project-dir={project_dir}",
                    "--deployment=prod",
                    "--require-branch-deployment",
                    "--commit-hash=hash-1234",
                    "--git-url=http://some-git-url",
                    "--status-url=http://github/run-url",
                ],
                catch_exceptions=False,
            )
            assert not result.exit_code, result.output

            # 'status' should return a list of code locations
            result = runner.invoke(app, ["ci", "status"])
            assert not result.exit_code
            locations = [json.loads(line) for line in result.output.splitlines()]
            assert ["a", "b", "c", "d"] == sorted([loc["location_name"] for loc in locations])
            location_a = locations[0]
            # overwrite test timestamp
            location_a["history"][0]["timestamp"] = "-"
            assert location_a == {
                "build": {
                    "build_config": None,
                    "commit_hash": "hash-1234",
                    "git_url": "http://some-git-url",
                    # Discovery finds nothing: the project dir is a temp dir, not
                    # a checkout, and no CI environment variables are set.
                    "git_provider": None,
                    "repo_owner": None,
                    "repo_name": None,
                    "base_branch": None,
                    "defs_base_path": None,
                },
                "build_output": None,
                "location_name": "a",
                "deployment_name": "my-branch-deployment",
                "is_branch_deployment": True,
                "location_file": f"{project_dir}/dagster_cloud.yaml",
                "selected": True,
                "url": "https://some-org.dagster.cloud",
                "history": [{"log": "initialized", "status": "pending", "timestamp": "-"}],
                "status_url": "http://github/run-url",
                "defs_state_info": None,
                "project_dir": f"{project_dir}",
            }


def test_ci_init(monkeypatch, mocker, empty_config) -> None:
    monkeypatch.setenv("DAGSTER_CLOUD_ORGANIZATION", "some-org")
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "some-org:fake-token")

    with tempfile.TemporaryDirectory() as statedir:
        with with_dagster_yaml(DAGSTER_CLOUD_YAML) as project_dir:
            runner = CliRunner()
            result = runner.invoke(app, ["ci", "init", f"--project-dir={project_dir}"])
            # statedir not specified
            assert result.exit_code
            monkeypatch.setenv("DAGSTER_BUILD_STATEDIR", statedir)
            result = runner.invoke(app, ["ci", "init", f"--project-dir={project_dir}"])
            assert result.exit_code, result.output
            assert "deployment" in result.output

            result = runner.invoke(
                app,
                [
                    "ci",
                    "init",
                    f"--project-dir={project_dir}",
                    "--deployment=prod",
                    "--commit-hash=hash-1234",
                    "--git-url=http://some-git-url",
                    "--status-url=http://github/run-url",
                ],
            )
            assert not result.exit_code

            # 'status' should return a list of code locations
            result = runner.invoke(app, ["ci", "status"])
            assert not result.exit_code
            locations = [json.loads(line) for line in result.output.splitlines()]
            assert ["a", "b", "c", "d"] == sorted([loc["location_name"] for loc in locations])
            location_a = locations[0]
            # overwrite test timestamp
            location_a["history"][0]["timestamp"] = "-"
            assert location_a == {
                "build": {
                    "build_config": None,
                    "commit_hash": "hash-1234",
                    "git_url": "http://some-git-url",
                    # Discovery finds nothing: the project dir is a temp dir, not
                    # a checkout, and no CI environment variables are set.
                    "git_provider": None,
                    "repo_owner": None,
                    "repo_name": None,
                    "base_branch": None,
                    "defs_base_path": None,
                },
                "build_output": None,
                "location_name": "a",
                "deployment_name": "prod",
                "is_branch_deployment": False,
                "location_file": f"{project_dir}/dagster_cloud.yaml",
                "selected": True,
                "url": "https://some-org.dagster.cloud",
                "history": [{"log": "initialized", "status": "pending", "timestamp": "-"}],
                "status_url": "http://github/run-url",
                "defs_state_info": None,
                "project_dir": f"{project_dir}",
            }

            location_auto = locations[3]
            location_auto["history"][0]["timestamp"] = "-"

        with with_dagster_yaml(DAGSTER_CLOUD_YAML) as project_dir:
            runner = CliRunner()
            monkeypatch.setenv("DAGSTER_BUILD_STATEDIR", statedir)
            result = runner.invoke(
                app,
                [
                    "ci",
                    "init",
                    f"--project-dir={project_dir}",
                    "--location-name=a",
                    "--location-name=c",
                    "--deployment=prod-1",
                ],
            )
            assert not result.exit_code, result.output
            result = runner.invoke(app, ["ci", "status"])
            locations = [json.loads(line) for line in result.output.splitlines()]
            assert ["a", "c"] == [loc["location_name"] for loc in locations]
            assert ["prod-1", "prod-1"] == [loc["deployment_name"] for loc in locations]

            # ensure branch deployment is used if available
            mocker.patch(
                "dagster_cloud_cli.commands.ci.create_or_update_deployment_from_context",
                return_value="branch-deployment",
            )
            result = runner.invoke(
                app,
                [
                    "ci",
                    "init",
                    f"--project-dir={project_dir}",
                    "--location-name=a",
                    "--deployment=prod-2",
                ],
            )
            assert not result.exit_code, result.output
            result = runner.invoke(app, ["ci", "status"])
            locations = [json.loads(line) for line in result.output.splitlines()]
            assert ["branch-deployment"] == [loc["deployment_name"] for loc in locations]


@pytest.fixture(params=["prod", "branch-deployment-1234"])
def deployment_name(request):
    return request.param


@pytest.fixture
def project_dir():
    with tempfile.TemporaryDirectory():
        with with_dagster_yaml(DAGSTER_CLOUD_YAML) as the_project_dir:
            yield the_project_dir


@pytest.fixture
def initialized_runner(deployment_name, monkeypatch, project_dir):
    monkeypatch.setenv("DAGSTER_CLOUD_ORGANIZATION", "some-org")
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "some-org:some-token")
    statedir = os.path.join(project_dir, "tmp")
    monkeypatch.setenv("DAGSTER_BUILD_STATEDIR", statedir)

    runner = CliRunner()

    result = runner.invoke(
        app,
        [
            "ci",
            "init",
            f"--project-dir={project_dir}",
            f"--deployment={deployment_name}",
            "--commit-hash=hash-4354",
        ],
    )
    assert not result.exit_code, result.output
    yield runner


@pytest.fixture
def initialized_agent_queue_runner(deployment_name, monkeypatch):
    monkeypatch.setenv("DAGSTER_CLOUD_ORGANIZATION", "some-org")
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "some-org:some-token")
    with tempfile.TemporaryDirectory():
        with with_dagster_yaml(AGENT_QUEUE_DAGSTER_CLOUD_YAML) as project_dir:
            statedir = os.path.join(project_dir, "tmp")
            monkeypatch.setenv("DAGSTER_BUILD_STATEDIR", statedir)

            runner = CliRunner()

            result = runner.invoke(
                app,
                [
                    "ci",
                    "init",
                    f"--project-dir={project_dir}",
                    f"--deployment={deployment_name}",
                    "--commit-hash=hash-4354",
                ],
            )
            assert not result.exit_code, result.output
            yield runner


def get_locations(runner):
    result = runner.invoke(app, ["ci", "status"])
    assert not result.exit_code
    return [json.loads(line) for line in result.output.splitlines()]


def test_ci_selection(initialized_runner: CliRunner) -> None:
    assert len(get_locations(initialized_runner)) == 4

    initialized_runner.invoke(app, ["ci", "locations-deselect", "a", "c"])
    selected = [
        location["location_name"]
        for location in get_locations(initialized_runner)
        if location["selected"]
    ]
    assert ["b", "d"] == sorted(selected)

    initialized_runner.invoke(app, ["ci", "locations-select", "c"])
    selected = [
        location["location_name"]
        for location in get_locations(initialized_runner)
        if location["selected"]
    ]
    assert ["b", "c", "d"] == sorted(selected)


def test_ci_build_docker(
    mocker, monkeypatch, deployment_name: str, initialized_runner: CliRunner, project_dir: str
) -> None:
    assert len(get_locations(initialized_runner)) == 4

    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "fake-token")
    mocker.patch(
        "dagster_cloud_cli.commands.ci.utils.get_registry_info",
        return_value={"registry_url": "example.com/image-registry"},
    )
    build_image = mocker.patch("dagster_cloud_cli.docker_utils.build_image", return_value=0)
    upload_image = mocker.patch("dagster_cloud_cli.docker_utils.upload_image", return_value=0)
    mark_cli_event = mocker.patch("dagster_cloud_cli.gql.mark_cli_event", return_value=True)

    initialized_runner.invoke(app, ["ci", "locations-deselect", "a", "d"])
    result = initialized_runner.invoke(app, ["ci", "build"])
    assert not result.exit_code, result.output

    assert len(build_image.call_args_list) == 2
    assert len(upload_image.call_args_list) == 2
    assert len(mark_cli_event.call_args_list) == 2

    (b_build_dir, b_tag, b_registry_info), b_kwargs = build_image.call_args_list[0]
    (b_upload_tag, b_upload_registry_info), _ = upload_image.call_args_list[0]
    assert b_build_dir == project_dir
    assert b_tag.startswith(f"{deployment_name}-b")
    assert b_registry_info["registry_url"] == "example.com/image-registry"
    assert b_kwargs["base_image"] == "python:3.11-slim"
    assert b_kwargs["env_vars"] == []
    assert b_upload_tag == b_tag
    assert b_upload_registry_info == b_registry_info

    (c_build_dir, c_tag, _c_registry_info), b_kwargs = build_image.call_args_list[1]
    assert c_tag.startswith(f"{deployment_name}-c")
    assert c_build_dir == os.path.join(project_dir, "subdir")

    # test overriding some defaults
    build_image.reset_mock()
    upload_image.reset_mock()
    result = initialized_runner.invoke(
        app,
        [
            "ci",
            "build",
            "--docker-base-image=custom-base-image",
            "--docker-env=A=1",
            "--docker-env=B=2",
        ],
    )
    assert not result.exit_code, result.output

    (b_build_dir, b_tag, b_registry_info), b_kwargs = build_image.call_args_list[0]
    assert b_build_dir == project_dir
    assert b_registry_info["registry_url"] == "example.com/image-registry"
    assert b_kwargs["base_image"] == "custom-base-image"
    assert b_kwargs["env_vars"] == ["A=1", "B=2"]

    # test custom Dockerfile
    build_image.reset_mock()
    upload_image.reset_mock()
    result = initialized_runner.invoke(
        app,
        ["ci", "build", "--dockerfile-path=Dockerfile.test"],
    )
    assert not result.exit_code, result.output
    (b_build_dir, b_tag, b_registry_info), b_kwargs = build_image.call_args_list[0]
    assert b_kwargs["dockerfile_path"] == "Dockerfile.test"
    assert not b_kwargs.get("use_editable_dagster")

    # test editable dagster
    build_image.reset_mock()
    upload_image.reset_mock()
    result = initialized_runner.invoke(
        app,
        ["ci", "build", "--dockerfile-path=Dockerfile.test", "--use-editable-dagster"],
    )
    assert not result.exit_code, result.output
    (b_build_dir, b_tag, b_registry_info), b_kwargs = build_image.call_args_list[0]
    assert b_kwargs["use_editable_dagster"]


def test_ci_deploy_docker(
    mocker, monkeypatch, deployment_name: str, initialized_runner: CliRunner
) -> None:
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "fake-token")
    mock_get_registry_info = mocker.patch(
        "dagster_cloud_cli.commands.ci.utils.get_registry_info",
        return_value={"registry_url": "example.com/image-registry"},
    )
    mocker.patch("dagster_cloud_cli.docker_utils.build_image", return_value=0)
    mocker.patch("dagster_cloud_cli.docker_utils.upload_image", return_value=0)
    deploy_code_locations = mocker.patch("dagster_cloud_cli.gql.deploy_code_locations")
    wait_for_load = mocker.patch("dagster_cloud_cli.commands.ci.wait_for_load")
    mark_cli_event = mocker.patch("dagster_cloud_cli.gql.mark_cli_event", return_value=True)
    mocker.patch(
        "dagster_cloud_cli.gql.fetch_agent_type",
        return_value=DagsterPlusDeploymentAgentType.SERVERLESS,
    )
    initialized_runner.invoke(app, ["ci", "locations-deselect", "a", "d"])
    result = initialized_runner.invoke(app, ["ci", "build"])
    assert not result.exit_code, result.output

    # registry info must be scoped to the target deployment (per-deployment Harbor tenant)
    assert mock_get_registry_info.call_args_list
    for call_args in mock_get_registry_info.call_args_list:
        assert call_args.args[1] == deployment_name

    result = initialized_runner.invoke(app, ["ci", "deploy"])
    assert not result.exit_code, result.output

    assert len(deploy_code_locations.call_args_list) == 1
    assert len(wait_for_load.call_args_list) == 1
    assert len(mark_cli_event.call_args_list) == 3  # 2 for building 2 locations, 1 for deploy

    (gql_shim, locations_document), _ = deploy_code_locations.call_args_list[0]
    assert locations_document == {
        "locations": [
            {
                "code_source": {"module_name": "b"},
                "git": {"commit_hash": "hash-4354"},
                "image": f"example.com/image-registry:{deployment_name}-b-hash-4354",
                "location_name": "b",
            },
            {
                "code_source": {"module_name": "c"},
                "git": {"commit_hash": "hash-4354"},
                "image": f"example.com/image-registry:{deployment_name}-c-hash-4354",
                "location_name": "c",
                "working_directory": "c",
            },
        ]
    }
    assert gql_shim.url == f"https://some-org.dagster.cloud/{deployment_name}/graphql"
    (_, wait_location_args), wait_kwargs = wait_for_load.call_args_list[0]
    assert wait_location_args == ["b", "c"]
    assert wait_kwargs["url"] == f"https://some-org.dagster.cloud/{deployment_name}"

    assert [call_kwarg["event_type"].name for (_, call_kwarg) in mark_cli_event.call_args_list] == [
        "BUILD",
        "BUILD",
        "DEPLOY",
    ]

    for _, call_kwarg in mark_cli_event.call_args_list:
        assert "subcommand:dagster-cloud-ci" in call_kwarg["tags"]

    # first location (a) is deselected
    assert {
        location["location_name"]: location["history"][-1]["status"]
        for location in get_locations(initialized_runner)
    } == {"a": "pending", "d": "pending", "b": "success", "c": "success"}


def test_ci_deploy_missing_build(
    mocker, monkeypatch, deployment_name: str, initialized_runner: CliRunner
) -> None:
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "fake-token")
    mocker.patch(
        "dagster_cloud_cli.commands.ci.utils.get_registry_info",
        return_value={"registry_url": "example.com/image-registry"},
    )

    initialized_runner.invoke(app, ["ci", "locations-deselect", "a", "d"])
    result = initialized_runner.invoke(app, ["ci", "deploy"])
    assert result.exit_code, result.output

    assert (
        "Cannot deploy because the following locations have not been built: b, c. Use 'ci build' (in Dagster+ Serverless) or `ci set-build-output` (in Dagster+ Hybrid) to build locations."
        in result.output
    )

    initialized_runner.invoke(app, ["ci", "locations-deselect", "b"])

    result = initialized_runner.invoke(app, ["ci", "deploy"])
    assert result.exit_code, result.output

    assert (
        "Cannot deploy because the following location has not been built: c. Use 'ci build' (in Dagster+ Serverless) or `ci set-build-output` (in Dagster+ Hybrid) to build locations."
        in result.output
    )


def test_ci_set_build_output(initialized_runner: CliRunner):
    result = initialized_runner.invoke(app, ["ci", "set-build-output", "--image-tag=1234"])
    assert result.exit_code
    assert "Error: No build:registry:" in result.output

    initialized_runner.invoke(app, ["ci", "locations-deselect", "a", "b", "d"])
    result = initialized_runner.invoke(app, ["ci", "set-build-output", "--image-tag=1234"])
    assert not result.exit_code, result.output
    c_location = next(
        location
        for location in get_locations(initialized_runner)
        if location["location_name"] == "c"
    )
    assert c_location["build_output"]["image"] == "example.com/some-image-name:1234"


def test_ci_deploy_docker_hybrid(
    mocker, monkeypatch, deployment_name: str, initialized_runner: CliRunner
) -> None:
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "fake-token")
    mocker.patch(
        "dagster_cloud_cli.commands.ci.utils.get_registry_info",
        return_value={"registry_url": "example.com/image-registry"},
    )
    mocker.patch("dagster_cloud_cli.docker_utils.build_image", return_value=0)
    mocker.patch("dagster_cloud_cli.docker_utils.upload_image", return_value=0)
    deploy_code_locations = mocker.patch("dagster_cloud_cli.gql.deploy_code_locations")
    wait_for_load = mocker.patch("dagster_cloud_cli.commands.ci.wait_for_load")
    mocker.patch("dagster_cloud_cli.gql.mark_cli_event", return_value=True)
    mocker.patch(
        "dagster_cloud_cli.gql.fetch_agent_type",
        return_value=DagsterPlusDeploymentAgentType.HYBRID,
    )
    result = initialized_runner.invoke(app, ["ci", "build"])
    assert not result.exit_code, result.output
    result = initialized_runner.invoke(app, ["ci", "deploy"])
    assert not result.exit_code, result.output

    assert len(deploy_code_locations.call_args_list) == 1
    assert len(wait_for_load.call_args_list) == 1

    assert (
        wait_for_load.call_args_list[0][1]["agent_heartbeat_timeout"]
        == DEFAULT_HYBRID_AGENT_HEARTBEAT_TIMEOUT
    )


def test_ci_deploy_docker_serverless_agent_queue(
    mocker, monkeypatch, deployment_name: str, initialized_agent_queue_runner: CliRunner
) -> None:
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "fake-token")
    mocker.patch(
        "dagster_cloud_cli.commands.ci.utils.get_registry_info",
        return_value={"registry_url": "example.com/image-registry"},
    )
    mocker.patch("dagster_cloud_cli.docker_utils.build_image", return_value=0)
    mocker.patch("dagster_cloud_cli.docker_utils.upload_image", return_value=0)
    deploy_code_locations = mocker.patch("dagster_cloud_cli.gql.deploy_code_locations")
    wait_for_load = mocker.patch("dagster_cloud_cli.commands.ci.wait_for_load")
    mocker.patch("dagster_cloud_cli.gql.mark_cli_event", return_value=True)
    mocker.patch(
        "dagster_cloud_cli.gql.fetch_agent_type",
        return_value=DagsterPlusDeploymentAgentType.SERVERLESS,
    )
    result = initialized_agent_queue_runner.invoke(app, ["ci", "build"])
    assert not result.exit_code, result.output
    result = initialized_agent_queue_runner.invoke(app, ["ci", "deploy"])
    assert not result.exit_code, result.output

    assert len(deploy_code_locations.call_args_list) == 1
    assert len(wait_for_load.call_args_list) == 1

    assert (
        wait_for_load.call_args_list[0][1]["agent_heartbeat_timeout"]
        == DEFAULT_HYBRID_AGENT_HEARTBEAT_TIMEOUT
    )


def test_ci_deploy_pex(
    mocker, monkeypatch, deployment_name: str, initialized_runner: CliRunner
) -> None:
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "fake-token")
    build_upload_pex = mocker.patch(
        "dagster_cloud_cli.pex_utils.build_upload_pex",
        return_value={"image": "pex-base-image", "pex_tag": "deps-123.pex:source-456.pex"},
    )
    deploy_code_locations = mocker.patch("dagster_cloud_cli.gql.deploy_code_locations")
    wait_for_load = mocker.patch("dagster_cloud_cli.commands.ci.wait_for_load")

    mocker.patch(
        "dagster_cloud_cli.gql.fetch_agent_type",
        return_value=DagsterPlusDeploymentAgentType.SERVERLESS,
    )

    initialized_runner.invoke(app, ["ci", "locations-deselect", "a"])
    result = initialized_runner.invoke(
        app,
        [
            "ci",
            "build",
            "--build-strategy=python-executable",
            "--pex-deps-cache-from=from-cache",
            "--pex-deps-cache-to=to-cache",
        ],
    )
    assert not result.exit_code, result.output
    _, b_build_upload_pex_kwargs = build_upload_pex.call_args_list[0]
    assert b_build_upload_pex_kwargs["kwargs"]["deps_cache_from"] == "from-cache"
    assert b_build_upload_pex_kwargs["kwargs"]["deps_cache_to"] == "to-cache"

    result = initialized_runner.invoke(app, ["ci", "deploy"])
    assert not result.exit_code, result.output

    assert len(deploy_code_locations.call_args_list) == 1
    assert len(wait_for_load.call_args_list) == 1

    assert (
        wait_for_load.call_args_list[0][1]["agent_heartbeat_timeout"]
        == DEFAULT_SERVERLESS_AGENT_HEARTBEAT_TIMEOUT
    )

    (gql_shim, locations_document), _ = deploy_code_locations.call_args_list[0]
    assert sorted(locations_document["locations"], key=lambda x: x["location_name"]) == [
        {
            "location_name": "b",
            "code_source": {"module_name": "b"},
            "git": {"commit_hash": "hash-4354"},
            "image": "pex-base-image",
            "pex_metadata": {
                "pex_tag": "deps-123.pex:source-456.pex",
                "python_version": DEFAULT_PYTHON_VERSION,
            },
        },
        {
            "location_name": "c",
            "code_source": {"module_name": "c"},
            "git": {"commit_hash": "hash-4354"},
            "image": "pex-base-image",
            "pex_metadata": {
                "pex_tag": "deps-123.pex:source-456.pex",
                "python_version": DEFAULT_PYTHON_VERSION,
            },
            "working_directory": "c",
        },
        {
            "location_name": "d",
            "code_source": {"autoload_defs_module_name": "autoload_me"},
            "git": {"commit_hash": "hash-4354"},
            "image": "pex-base-image",
            "pex_metadata": {
                "pex_tag": "deps-123.pex:source-456.pex",
                "python_version": DEFAULT_PYTHON_VERSION,
            },
        },
    ]
    assert gql_shim.url == f"https://some-org.dagster.cloud/{deployment_name}/graphql"

    (_, wait_location_args), wait_kwargs = wait_for_load.call_args_list[0]
    assert sorted(wait_location_args) == ["b", "c", "d"]
    assert wait_kwargs["url"] == f"https://some-org.dagster.cloud/{deployment_name}"


def test_ci_notify_includes_deployment_name(
    mocker, deployment_name: str, initialized_runner: CliRunner, project_dir: str
) -> None:
    """Test that notify scopes PR comments by deployment name via orig_text."""
    mocker.patch(
        "dagster_cloud_cli.commands.metrics.get_source",
        return_value=CliEventTags.source.github,
    )
    mock_event = mocker.MagicMock()
    mock_event.github_sha = "abc123"
    mocker.patch(
        "dagster_cloud_cli.commands.ci.github_context.get_github_event",
        return_value=mock_event,
    )

    result = initialized_runner.invoke(
        app,
        ["ci", "notify", f"--project-dir={project_dir}"],
        catch_exceptions=False,
    )
    assert not result.exit_code, result.output

    mock_event.update_pr_comment.assert_called_once()
    call_kwargs = mock_event.update_pr_comment.call_args
    body = call_kwargs[0][0]
    orig_text = call_kwargs[1]["orig_text"]

    # The deployment name should appear in both the body and orig_text
    assert f"Dagster Cloud (`{deployment_name}`)" in body
    assert orig_text == f"Dagster Cloud (`{deployment_name}`)"


def test_ci_branch_deployment(
    mocker,
    monkeypatch,
    empty_config,
) -> None:
    monkeypatch.setenv("DAGSTER_CLOUD_API_TOKEN", "fake-token")
    mocker.patch(
        "dagster_cloud_cli.commands.ci.create_or_update_deployment_from_context",
        return_value="branch-dep-name",
    )
    with with_dagster_yaml(DAGSTER_CLOUD_YAML) as project_dir:
        runner = CliRunner()
        result = runner.invoke(
            app,
            [
                "ci",
                "branch-deployment",
                project_dir,
                "--base-deployment-name=base-dep-name",
            ],
        )
        assert result.exit_code

        monkeypatch.setenv("DAGSTER_CLOUD_ORGANIZATION", "someorg")
        result = runner.invoke(
            app,
            [
                "ci",
                "branch-deployment",
                project_dir,
            ],
        )
        assert not result.exit_code
        assert result.output.strip() == "branch-dep-name"

        monkeypatch.delenv("DAGSTER_CLOUD_ORGANIZATION")
        monkeypatch.setenv("DAGSTER_CLOUD_URL", "https://someurl")
        assert not result.exit_code
        assert result.output.strip() == "branch-dep-name"


@pytest.mark.parametrize("is_branch", [False, True])
def test_ci_project_manage_state_normalizes_dotdot_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, empty_config, is_branch: bool
) -> None:
    dagster_dir = tmp_path / "dagster"
    dagster_dir.mkdir()
    dbt_dir = tmp_path / "dbt" / "analytics"
    dbt_dir.mkdir(parents=True)
    defs_file = dagster_dir / "defs.py"
    defs_file.write_text("# test defs\n", encoding="utf-8")

    fake_project = SimpleNamespace(
        state_path=dagster_dir / ".." / "dbt" / "analytics" / "prod-state",
        manifest_path=dbt_dir / "target" / "manifest.json",
    )

    fake_dagster_dbt = ModuleType("dagster_dbt")
    fake_dagster_dbt.DbtProject = object  # type: ignore[attr-defined]
    fake_code_pointer = ModuleType("dagster._core.code_pointer")
    fake_code_pointer.load_python_file = MagicMock()  # type: ignore[attr-defined]
    fake_loader_utils = ModuleType("dagster._core.definitions.module_loaders.utils")
    fake_loader_utils.find_objects_in_module_of_types = MagicMock(return_value=[fake_project])  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "dagster_dbt", fake_dagster_dbt)
    monkeypatch.setitem(sys.modules, "dagster", ModuleType("dagster"))
    monkeypatch.setitem(sys.modules, "dagster._core", ModuleType("dagster._core"))
    monkeypatch.setitem(sys.modules, "dagster._core.code_pointer", fake_code_pointer)
    monkeypatch.setitem(
        sys.modules, "dagster._core.definitions", ModuleType("dagster._core.definitions")
    )
    monkeypatch.setitem(
        sys.modules,
        "dagster._core.definitions.module_loaders",
        ModuleType("dagster._core.definitions.module_loaders"),
    )
    monkeypatch.setitem(
        sys.modules,
        "dagster._core.definitions.module_loaders.utils",
        fake_loader_utils,
    )

    statedir = tmp_path / "statedir"
    monkeypatch.setenv("DAGSTER_BUILD_STATEDIR", str(statedir))
    state.FileStore(str(statedir)).save(
        state.LocationState(
            url="https://some-org.dagster.cloud",
            deployment_name="branch-1" if is_branch else "prod",
            location_file="dagster_cloud.yaml",
            location_name="loc",
            is_branch_deployment=is_branch,
            build=state.BuildMetadata(git_url=None, commit_hash=None, build_config=None),
            status_url=None,
        )
    )

    upload_mock = MagicMock()
    download_mock = MagicMock()
    monkeypatch.setattr("dagster_cloud_cli.commands.ci.upload_organization_artifact", upload_mock)
    monkeypatch.setattr(
        "dagster_cloud_cli.commands.ci.download_organization_artifact", download_mock
    )

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "ci",
            "dagster-dbt",
            "project",
            "manage-state",
            "--file",
            str(defs_file),
            "--key-prefix",
            "org-scoped/",
        ],
        catch_exceptions=False,
    )

    assert result.exit_code == 0, result.output
    expected_key = f"org-scoped/{os.fspath(dbt_dir / 'prod-state' / 'manifest.json')}"
    assert ".." not in expected_key

    active_mock = download_mock if is_branch else upload_mock
    inactive_mock = upload_mock if is_branch else download_mock
    active_mock.assert_called_once()
    inactive_mock.assert_not_called()
    assert active_mock.call_args.args[0] == expected_key
