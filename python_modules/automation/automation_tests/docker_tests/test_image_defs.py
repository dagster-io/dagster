import subprocess
from pathlib import Path
from typing import NamedTuple

import pytest
from automation.docker.image_defs import copy_directories, copy_tracked_files, get_image
from dagster._utils import discover_oss_root


@pytest.fixture(name="repo")
def repo_fixture(tmpdir):
    """Test repo.

    repo/
    ├── .git/
    ├── bar/
    │   └── bar.txt
    └── foo/
        └── foo.txt
    """
    root = (tmpdir / "repo").mkdir()
    with root.as_cwd():
        subprocess.call(["git", "init", "-q"])
        (root / "foo").mkdir()
        (root / "foo" / "foo.txt").write("Hello, foo!")
        (root / "bar").mkdir()
        (root / "bar" / "bar.txt").write("Hello, bar!")

    return root


def test_copy_directories(tmpdir, repo):
    with tmpdir.as_cwd():
        destination = "build_cache"

        # Copy a directory
        with copy_directories(["foo"], repo, destination=destination):
            assert (repo / destination / "foo" / "foo.txt").exists()
            assert not (repo / destination / "bar" / "bar.txt").exists()
        assert not (repo / destination).exists()

        # Copy multiple directories
        with copy_directories(["foo", "bar"], repo, destination=destination):
            assert (repo / destination / "foo" / "foo.txt").exists()
            assert (repo / destination / "bar" / "bar.txt").exists()
        assert not (repo / destination).exists()


def test_copy_directories_does_not_exist(tmpdir, repo):
    with tmpdir.as_cwd():
        destination = "build_cache"

        with pytest.raises(Exception):
            with copy_directories(["bad dir"], repo, destination=destination):
                pass
        assert not (repo / destination).exists()


def test_copy_directories_not_a_git_repo(tmpdir, repo):
    (repo / ".git").remove()

    with tmpdir.as_cwd():
        destination = "build_cache"

        with pytest.raises(Exception):
            with copy_directories(["foo"], repo, destination=destination):
                pass
        assert not (repo / destination).exists()


@pytest.fixture(name="tracked_repo")
def tracked_repo_fixture(tmpdir):
    """Test repo with tracked and untracked files.

    repo/
    ├── .git/
    ├── .gitignore        (tracked, ignores node_modules/)
    ├── pkg/
    │   ├── lib/mod.py    (tracked)
    │   ├── gone.py       (tracked, deleted from the working tree)
    │   ├── scratch.txt   (untracked)
    │   └── node_modules/dep.js (ignored)
    └── script.py         (tracked)
    """
    root = (tmpdir / "repo").mkdir()
    (root / ".gitignore").write("node_modules/\n")
    (root / "pkg" / "lib").ensure(dir=True)
    (root / "pkg" / "lib" / "mod.py").write("x = 1")
    (root / "pkg" / "scratch.txt").write("scratch")
    (root / "pkg" / "node_modules").mkdir()
    (root / "pkg" / "node_modules" / "dep.js").write("dep")
    (root / "pkg" / "gone.py").write("y = 2")
    (root / "script.py").write("print()")
    with root.as_cwd():
        subprocess.check_call(["git", "init", "-q"])
        subprocess.check_call(
            ["git", "add", ".gitignore", "pkg/lib/mod.py", "pkg/gone.py", "script.py"]
        )
    (root / "pkg" / "gone.py").remove()
    return root


@pytest.mark.parametrize(
    ("relative_path", "copied"),
    [
        ("pkg/lib/mod.py", True),
        ("script.py", True),
        ("pkg/gone.py", False),
        ("pkg/scratch.txt", False),
        ("pkg/node_modules/dep.js", False),
    ],
)
def test_copy_tracked_files(tracked_repo, relative_path, copied):
    with copy_tracked_files(["pkg", "script.py"], tracked_repo, destination="build_cache"):
        assert (tracked_repo / "build_cache" / relative_path).exists() == copied
    assert not (tracked_repo / "build_cache").exists()


def test_copy_tracked_files_replaces_leftover_build_dir(tracked_repo):
    (tracked_repo / "build_cache").mkdir()
    (tracked_repo / "build_cache" / "stale.txt").write("stale")
    with copy_tracked_files(["pkg"], tracked_repo, destination="build_cache"):
        assert (tracked_repo / "build_cache" / "pkg" / "lib" / "mod.py").exists()
        assert not (tracked_repo / "build_cache" / "stale.txt").exists()


def test_copy_directories_replaces_leftover_build_dir(repo):
    (repo / "build_cache").mkdir()
    (repo / "build_cache" / "stale.txt").write("stale")
    with copy_directories(["foo"], repo, destination="build_cache"):
        assert (repo / "build_cache" / "foo" / "foo.txt").exists()
        assert not (repo / "build_cache" / "stale.txt").exists()


class BuildContext(NamedTuple):
    cwd: Path
    files: set[str]


@pytest.fixture(scope="module")
def buildkite_test_build_context(tmp_path_factory) -> BuildContext:
    """The files in the real buildkite-test build context, copied once for the module."""
    cwd = tmp_path_factory.mktemp("buildkite-test")
    image = get_image("buildkite-test")
    with image.build_cm(str(cwd), oss_root=discover_oss_root(Path(image.path))):
        build_cache = cwd / "build_cache"
        files = {str(f.relative_to(build_cache)) for f in build_cache.rglob("*") if f.is_file()}
    return BuildContext(cwd, files)


@pytest.mark.parametrize(
    "relative_path",
    [
        "scripts/install_dev_python_modules.py",
        "python_modules/dagster/pyproject.toml",
        "integration_tests/python_modules/dagster-k8s-test-infra/pyproject.toml",
        "helm/dagster/schema/pyproject.toml",
    ],
)
def test_buildkite_test_build_context_has_dev_install_inputs(
    buildkite_test_build_context, relative_path
):
    assert relative_path in buildkite_test_build_context.files


def test_buildkite_test_build_context_is_removed_after_build(buildkite_test_build_context):
    assert not (buildkite_test_build_context.cwd / "build_cache").exists()


def test_get_image(tmpdir):
    get_image("dagster-celery-k8s")

    with pytest.raises(Exception) as e:
        get_image("hello-world", images_path=str(tmpdir))
    assert "could not find image hello-world" in str(e.value)

    hello_world = tmpdir / "hello-world"
    hello_world.mkdir()
    (hello_world / "Dockerfile").write("FROM hello-world")

    image = get_image("hello-world", images_path=str(tmpdir))
    assert image.image == "hello-world"
    assert image.path == hello_world
