from unittest import mock

import pytest
from dagster._core.code_pointer import FileCodePointer
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.launcher.base import ResumeRunContext
from dagster._core.origin import JobPythonOrigin, RepositoryPythonOrigin
from dagster._core.test_utils import create_run_for_test, instance_for_test
from dagster._grpc.types import ResumeRunArgs
from dagster._serdes import deserialize_value
from dagster_docker.docker_run_launcher import DockerRunLauncher


@pytest.mark.parametrize("resume_mode", [None, ResumeMode.SUSPENSION])
def test_resume_run_tells_the_worker_why(resume_mode):
    launcher = DockerRunLauncher(image="fake-image")
    job_code_origin = JobPythonOrigin(
        "demo_job",
        RepositoryPythonOrigin(
            executable_path="python", code_pointer=FileCodePointer("demo.py", "demo_repo")
        ),
    )
    with instance_for_test() as instance:
        launcher.register_instance(instance)
        run = create_run_for_test(instance, job_name="demo_job", job_code_origin=job_code_origin)
        with mock.patch.object(launcher, "_launch_container_with_command") as launch:
            launcher.resume_run(
                ResumeRunContext(
                    dagster_run=run,
                    workspace=None,
                    resume_attempt_number=1,
                    resume_mode=resume_mode,
                )
            )

    (launched_run, image, command), _ = launch.call_args
    assert launched_run.run_id == run.run_id and image == "fake-image"
    assert command[-3:-1] == ["api", "resume_run"]
    args = deserialize_value(command[-1], ResumeRunArgs)
    assert args.run_id == run.run_id
    assert args.resume_mode == resume_mode
    assert args.resume_attempt_number == 1
