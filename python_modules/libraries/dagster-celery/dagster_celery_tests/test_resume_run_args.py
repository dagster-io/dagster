from unittest import mock

import pytest
from dagster import DagsterInstance
from dagster._core.code_pointer import FileCodePointer
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.launcher.base import ResumeRunContext
from dagster._core.origin import JobPythonOrigin, RepositoryPythonOrigin
from dagster._core.test_utils import create_run_for_test, instance_for_test
from dagster._grpc.types import ResumeRunArgs
from dagster._serdes import pack_value, unpack_value
from dagster_celery import tasks
from dagster_celery.launcher import CeleryRunLauncher

JOB_CODE_ORIGIN = JobPythonOrigin(
    "demo_job",
    RepositoryPythonOrigin(
        executable_path="python", code_pointer=FileCodePointer("demo.py", "demo_repo")
    ),
)


@pytest.mark.parametrize("resume_mode", [None, ResumeMode.SUSPENSION])
def test_launcher_packs_the_flag_into_the_resume_task(resume_mode):
    launcher = CeleryRunLauncher(
        default_queue="dagster", broker="memory://", backend="cache+memory://"
    )
    with instance_for_test() as instance:
        launcher.register_instance(instance)
        run = create_run_for_test(instance, job_name="demo_job", job_code_origin=JOB_CODE_ORIGIN)
        with mock.patch.object(launcher, "_launch_celery_task_run") as launch:
            launcher.resume_run(
                ResumeRunContext(
                    dagster_run=run,
                    workspace=None,
                    resume_attempt_number=3,
                    resume_mode=resume_mode,
                )
            )

    signature = launch.call_args.kwargs["task_signature"]
    args = unpack_value(signature.kwargs["execute_job_args_packed"], as_type=ResumeRunArgs)
    assert args.run_id == run.run_id
    assert args.resume_mode == resume_mode
    assert args.resume_attempt_number == 3


@pytest.mark.parametrize("resume_mode", [None, ResumeMode.SUSPENSION])
def test_resume_task_passes_the_flag_to_the_worker(resume_mode):
    launcher = CeleryRunLauncher(
        default_queue="dagster", broker="memory://", backend="cache+memory://"
    )
    with instance_for_test() as instance:
        args = ResumeRunArgs(
            job_origin=JOB_CODE_ORIGIN,
            run_id="run-1",
            instance_ref=instance.get_ref(),
            resume_mode=resume_mode,
            resume_attempt_number=3,
        )
        with (
            mock.patch.object(DagsterInstance, "get", return_value=instance),
            mock.patch.object(tasks, "_resume_run_command_body", return_value=0) as body,
        ):
            assert tasks.create_resume_job_task(launcher.celery)(pack_value(args)) == 0

    assert body.call_args.kwargs["run_id"] == "run-1"
    assert body.call_args.kwargs["resume_mode"] == (resume_mode or ResumeMode.FAILURE)
    assert body.call_args.kwargs["resume_attempt_number"] == 3
