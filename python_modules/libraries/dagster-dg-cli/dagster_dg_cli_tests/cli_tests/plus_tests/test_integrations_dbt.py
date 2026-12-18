import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from dagster_cloud_cli.commands.ci import state
from dagster_dg_cli.cli.plus.integrations.dbt import _discover_dbt_projects
from dagster_test.dg_utils.utils import ProxyRunner

# dbt-core does not support Python 3.14: importing it pulls in dbt_common, whose
# module-level mashumaro schema build fails on 3.14's union types.
pytestmark = pytest.mark.skipif(
    sys.version_info >= (3, 14), reason="dbt-core does not support Python 3.14"
)


def _create_unnormalized_dbt_project_file(tmp_path: Path) -> tuple[Path, Path]:
    """Create a DbtProject file whose project_dir includes an un-normalized '..' segment."""
    dagster_dir = tmp_path / "dagster"
    dagster_dir.mkdir()
    dbt_dir = tmp_path / "dbt" / "analytics"
    dbt_dir.mkdir(parents=True)
    (dbt_dir / "dbt_project.yml").write_text('name: "analytics"\n', encoding="utf-8")

    defs_file = dagster_dir / "defs.py"
    defs_file.write_text(
        "\n".join(
            [
                "from pathlib import Path",
                "from dagster_dbt import DbtProject",
                "",
                f'project = DbtProject(project_dir=Path(r"{dagster_dir}") / ".." / "dbt" / "analytics", state_path="prod-state")',
                "",
            ]
        ),
        encoding="utf-8",
    )
    expected_manifest = dbt_dir / "prod-state" / "manifest.json"
    return defs_file, expected_manifest


def test_discover_dbt_projects_from_file_named_dbt(tmp_path: Path) -> None:
    """A user file named dbt.py must not be imported under the module name `dbt`.

    Doing so replaces dbt-core in sys.modules, and dbt's mashumaro-generated
    deserializers then fail with `module 'dbt' has no attribute 'contracts'`.
    """
    # deferred like the CLI's own dagster_dbt import, so collection doesn't
    # require dbt-core
    import dbt

    user_file = tmp_path / "dbt.py"
    user_file.write_text('SENTINEL = "user module"\n')

    assert _discover_dbt_projects(components_path=None, file_path=user_file) == []

    assert sys.modules["dbt"] is dbt
    assert not hasattr(dbt, "SENTINEL")


@pytest.mark.parametrize("is_branch", [False, True])
def test_manage_manifest_normalizes_dotdot_artifact_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dg_plus_cli_config: Path,
    is_branch: bool,
) -> None:
    defs_file, expected_manifest = _create_unnormalized_dbt_project_file(tmp_path)
    statedir = tmp_path / "statedir"
    monkeypatch.setenv("DAGSTER_BUILD_STATEDIR", str(statedir))

    store = state.FileStore(str(statedir))
    store.save(
        state.LocationState(
            url="https://hooli.dagster.cloud",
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
    monkeypatch.setattr(
        "dagster_cloud_cli.core.artifacts.upload_organization_artifact", upload_mock
    )
    monkeypatch.setattr(
        "dagster_cloud_cli.core.artifacts.download_organization_artifact", download_mock
    )

    with ProxyRunner.test() as runner:
        result = runner.invoke(
            "plus",
            "integrations",
            "dbt",
            "manage-manifest",
            "--file",
            str(defs_file),
            "--key-prefix",
            "org-scoped/",
        )

    assert result.exit_code == 0, result.output + " " + str(result.exception)
    expected_key = f"org-scoped/{os.fspath(expected_manifest)}"
    assert ".." not in expected_key

    active_mock = download_mock if is_branch else upload_mock
    inactive_mock = upload_mock if is_branch else download_mock
    active_mock.assert_called_once()
    inactive_mock.assert_not_called()
    assert active_mock.call_args.kwargs["key"] == expected_key


def test_download_manifest_normalizes_dotdot_artifact_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dg_plus_cli_config: Path,
) -> None:
    defs_file, expected_manifest = _create_unnormalized_dbt_project_file(tmp_path)
    download_mock = MagicMock()
    monkeypatch.setattr(
        "dagster_cloud_cli.core.artifacts.download_organization_artifact", download_mock
    )

    with ProxyRunner.test() as runner:
        result = runner.invoke(
            "plus",
            "integrations",
            "dbt",
            "download-manifest",
            "--file",
            str(defs_file),
            "--key-prefix",
            "org-scoped/",
        )

    assert result.exit_code == 0, result.output + " " + str(result.exception)
    expected_key = f"org-scoped/{os.fspath(expected_manifest)}"
    assert ".." not in expected_key
    download_mock.assert_called_once()
    assert download_mock.call_args.kwargs["key"] == expected_key
