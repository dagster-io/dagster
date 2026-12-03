from pathlib import Path

import pytest
from buildkite_shared.context import PythonPackage, discover_python_packages
from dagster_buildkite.defines import GIT_REPO_ROOT


@pytest.fixture(autouse=True)
def _chdir_to_repo_root(monkeypatch):
    monkeypatch.chdir(GIT_REPO_ROOT)


@pytest.fixture(scope="session")
def packages() -> dict[str, PythonPackage]:
    return {pkg.name: pkg for pkg in sorted(discover_python_packages(Path(GIT_REPO_ROOT)))}
