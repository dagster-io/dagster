import sys
from unittest import mock

from dagster import DagsterInstance, DagsterRun
from dagster._core.code_pointer import FileCodePointer
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.launcher.base import ResumeRunContext
from dagster._core.origin import JobPythonOrigin, RepositoryPythonOrigin
from dagster._grpc.types import ResumeRunArgs
from dagster._serdes import deserialize_value
from dagster_cloud.execution.cloud_run_launcher.process import PID_TAG, CloudProcessRunLauncher


def test_resume_run_starts_a_worker_in_resume_mode():
    run = DagsterRun(
        job_name="suspended_job",
        run_id="run-1",
        job_code_origin=JobPythonOrigin(
            job_name="suspended_job",
            repository_origin=RepositoryPythonOrigin(
                executable_path=sys.executable, code_pointer=FileCodePointer("defs.py", "defs")
            ),
        ),
    )
    instance = mock.MagicMock(spec=DagsterInstance)
    launcher = CloudProcessRunLauncher()
    launcher.register_instance(instance)
    assert launcher.supports_resume_run

    module = "dagster_cloud.execution.cloud_run_launcher.process"
    with (
        mock.patch(f"{module}.get_instance_ref_for_user_code") as mock_ref,
        mock.patch(f"{module}.open_ipc_subprocess") as mock_open,
    ):
        mock_ref.return_value = None
        mock_open.return_value.pid = 4242
        launcher.resume_run(
            ResumeRunContext(
                dagster_run=run,
                workspace=None,
                resume_attempt_number=1,
                resume_mode=ResumeMode.SUSPENSION,
            )
        )

    [(args,), _] = mock_open.call_args
    assert args[-3:-1] == ["api", "resume_run"]
    resume_args = deserialize_value(args[-1], ResumeRunArgs)
    assert resume_args.run_id == "run-1"
    assert resume_args.resume_mode == ResumeMode.SUSPENSION
    assert resume_args.resume_attempt_number == 1
    instance.add_run_tags.assert_called_once_with("run-1", {PID_TAG: "4242"})
