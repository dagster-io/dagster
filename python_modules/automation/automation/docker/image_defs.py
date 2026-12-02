# ruff: noqa: T201
import contextlib
import os
import shutil
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import dagster._check as check
from dagster._utils import discover_oss_root

from automation.docker.dagster_docker import DagsterDockerImage, default_images_path
from automation.git import git_repo_root


def get_dagster_repo() -> str:
    return git_repo_root()


@contextlib.contextmanager
def copy_directories(
    paths: list[str], cwd: str, destination: str = "build_cache"
) -> Iterator[None]:
    check.invariant(os.path.exists(cwd), "Image directory does not exist")
    build_cache_dir = os.path.join(cwd, destination)
    # A killed build leaves its build dir behind.
    shutil.rmtree(build_cache_dir, ignore_errors=True)

    try:
        os.mkdir(build_cache_dir)

        paths_to_copy = []
        for path in paths:
            src_path = os.path.join(discover_oss_root(Path(cwd)), path)
            check.invariant(
                os.path.exists(src_path), "Path for copying to image build does not exist"
            )

            _, dest_name = os.path.split(path)
            dest_path = os.path.join(build_cache_dir, dest_name)

            paths_to_copy.append((src_path, dest_path))

        for src_path, dest_path in paths_to_copy:
            print(f"Syncing {src_path} to build dir {dest_path}...")
            if os.path.isdir(src_path):
                shutil.copytree(src_path, dest_path)
            else:
                shutil.copy(src_path, dest_path)
        yield

    finally:
        shutil.rmtree(build_cache_dir)


@contextlib.contextmanager
def copy_tracked_files(
    paths: list[str],
    cwd: str,
    destination: str = "build_cache",
    oss_root: Path | None = None,
) -> Iterator[None]:
    """Copy the git-tracked files under `paths` into `cwd/destination`, keeping their layout.

    - Copying only tracked files leaves out local build output such as `node_modules` and `.venv`.
    - Tracked files deleted from the working tree are skipped.
    - `paths` are relative to `oss_root`, which defaults to the OSS root containing `cwd`.
    """
    check.invariant(os.path.exists(cwd), "Image directory does not exist")
    oss_root = oss_root or discover_oss_root(Path(cwd))
    build_dir = Path(cwd) / destination
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", *paths], cwd=oss_root, text=True
    ).split("\0")
    files = [f for f in tracked if f and (oss_root / f).is_file()]
    check.invariant(files, f"No tracked files under {paths} to copy to image build")

    # A killed build leaves its build dir behind.
    shutil.rmtree(build_dir, ignore_errors=True)
    build_dir.mkdir()
    try:
        print(f"Copying {len(files)} tracked files to build dir {build_dir}...")
        for f in files:
            (build_dir / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(oss_root / f, build_dir / f)
        yield
    finally:
        shutil.rmtree(build_dir)


@contextlib.contextmanager
def buildkite_test_cm(cwd: str, oss_root: Path | None = None) -> Iterator[None]:
    # The image's Python dependency snapshot is built by running
    # install_dev_python_modules.py against this checkout, so it needs the script and every
    # package it installs, plus the packages their `tool.uv.sources` paths point at.
    with copy_tracked_files(
        [
            "scripts/install_dev_python_modules.py",
            "python_modules",
            "integration_tests/python_modules/dagster-k8s-test-infra",
            "helm/dagster/schema",
        ],
        cwd,
        oss_root=oss_root,
    ):
        yield


@contextlib.contextmanager
def k8s_example_cm(cwd: str) -> Iterator[None]:
    with copy_directories(
        [
            "examples/deploy_k8s/example_project",
        ],
        cwd,
    ):
        yield


def get_core_celery_k8s_dirs() -> list[str]:
    return [
        "python_modules/dagster",
        "python_modules/libraries/dagster-postgres",
        "python_modules/libraries/dagster-celery",
        "python_modules/libraries/dagster-k8s",
        "python_modules/libraries/dagster-celery-k8s",
    ]


def get_core_k8s_dirs() -> list[str]:
    return [
        "python_modules/dagster",
        "python_modules/libraries/dagster-postgres",
        "python_modules/libraries/dagster-k8s",
    ]


@contextlib.contextmanager
def k8s_example_editable_cm(cwd: str) -> Iterator[None]:
    with copy_directories(
        get_core_celery_k8s_dirs()
        + [
            "python_modules/libraries/dagster-aws",
        ],
        cwd,
    ):
        with copy_directories(
            ["examples/deploy_k8s/example_project"], cwd, destination="example_project"
        ):
            yield


@contextlib.contextmanager
def k8s_webserver_editable_cm(cwd: str) -> Iterator[None]:
    print(
        "!!!!! WARNING: You must call `just rebuild_ui` after making changes to the Dagster UI"
        " !!!!\n"
    )
    with copy_directories(
        get_core_celery_k8s_dirs()
        + [
            "python_modules/dagster-graphql",
            "python_modules/dagster-webserver",
        ],
        cwd,
    ):
        yield


@contextlib.contextmanager
def k8s_dagit_example(cwd: str) -> Iterator[None]:
    with copy_directories(
        get_core_celery_k8s_dirs()
        + [
            "python_modules/libraries/dagster-aws",
            "python_modules/dagster-graphql",
            "python_modules/dagster-webserver",
        ],
        cwd,
    ):
        with copy_directories(
            ["examples/deploy_k8s/example_project"], cwd, destination="example_project"
        ):
            yield


@contextlib.contextmanager
def k8s_celery_worker_editable_cm(cwd: str) -> Iterator[None]:
    with copy_directories(
        get_core_celery_k8s_dirs(),
        cwd,
    ):
        yield


@contextlib.contextmanager
def user_code_example_cm(cwd: str) -> Iterator[None]:
    with copy_directories(
        [
            "examples/deploy_k8s/deploy_k8s",
        ],
        cwd,
    ):
        yield


@contextlib.contextmanager
def user_code_example_editable_cm(cwd: str) -> Iterator[None]:
    with copy_directories(
        get_core_celery_k8s_dirs() + ["python_modules/libraries/dagster-aws"],
        cwd,
    ):
        with copy_directories(
            ["examples/deploy_k8s/example_project"], cwd, destination="example_project"
        ):
            yield


@contextlib.contextmanager
def dagster_k8s_editable_cm(cwd: str) -> Iterator[None]:
    print(
        "!!!!! WARNING: You must call `just rebuild_ui` after making changes to the Dagster"
        " UI!!!!\n"
    )
    with copy_directories(
        get_core_k8s_dirs()
        + [
            "python_modules/dagster-graphql",
            "python_modules/dagster-webserver",
            "python_modules/libraries/dagster-aws",
        ],
        cwd,
    ):
        yield


@contextlib.contextmanager
def dagster_celery_k8s_editable_cm(cwd: str) -> Iterator[None]:
    print(
        "!!!!! WARNING: You must call `just rebuild_ui` after making changes to the Dagster"
        " UI!!!!\n"
    )
    with copy_directories(
        get_core_celery_k8s_dirs()
        + [
            "python_modules/dagster-graphql",
            "python_modules/dagster-webserver",
            "python_modules/libraries/dagster-aws",
        ],
        cwd,
    ):
        yield


# Some images have custom build context manager functions, listed here
CUSTOM_BUILD_CONTEXTMANAGERS: dict[str, Callable] = {
    "user-code-example": user_code_example_cm,
    "user-code-example-editable": user_code_example_editable_cm,
    "dagster-k8s-editable": dagster_k8s_editable_cm,
    "dagster-celery-k8s-editable": dagster_celery_k8s_editable_cm,
    "buildkite-test": buildkite_test_cm,
}


def list_images(images_path: str | None = None) -> list[DagsterDockerImage]:
    """List all images that we manage.

    Returns:
        List[DagsterDockerImage]: A list of all images managed by this tool.
    """
    images_path = images_path or default_images_path()
    image_folders = [f.name for f in os.scandir(images_path) if f.is_dir()]

    images = []
    for image in image_folders:
        img = DagsterDockerImage(image, images_path=images_path)
        if image in CUSTOM_BUILD_CONTEXTMANAGERS:
            img = img._replace(build_cm=CUSTOM_BUILD_CONTEXTMANAGERS[image])
        images.append(img)
    return images


def get_image(name: str, images_path: str | None = None) -> DagsterDockerImage:
    """Retrieve the image information from the list defined above."""
    image = next((img for img in list_images(images_path=images_path) if img.image == name), None)
    return check.not_none(image, f"could not find image {name}")
