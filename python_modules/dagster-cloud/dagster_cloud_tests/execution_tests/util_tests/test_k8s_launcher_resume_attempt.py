from unittest import mock

from dagster import DagsterRun
from dagster._core.storage.tags import RESUME_ATTEMPT_NUMBER_TAG
from dagster_cloud.execution.cloud_run_launcher.k8s import CloudK8sRunLauncher
from dagster_k8s.job import get_job_name_from_run_id


def _launcher() -> CloudK8sRunLauncher:
    return CloudK8sRunLauncher.__new__(CloudK8sRunLauncher)


def test_resume_attempt_number_comes_from_the_run_tag():
    launcher = _launcher()
    run = DagsterRun(job_name="foo", run_id="run-1", tags={RESUME_ATTEMPT_NUMBER_TAG: "2"})
    assert launcher._get_resume_attempt_number(run) == 2  # noqa: SLF001
    assert launcher._get_resume_attempt_number(DagsterRun(job_name="foo", run_id="run-1")) is None  # noqa: SLF001


def test_health_check_looks_at_the_resumed_workers_job():
    launcher = _launcher()
    launcher._api_client = mock.Mock()  # noqa: SLF001
    launcher._api_client.get_job_status.return_value = None  # noqa: SLF001
    run = DagsterRun(job_name="foo", run_id="run-1", tags={RESUME_ATTEMPT_NUMBER_TAG: "2"})
    with mock.patch.object(CloudK8sRunLauncher, "get_container_context_for_run") as ctx:
        ctx.return_value.namespace = "ns"
        launcher.check_run_worker_health(run)
    launcher._api_client.get_job_status.assert_called_once_with(  # noqa: SLF001
        namespace="ns", job_name=get_job_name_from_run_id("run-1", resume_attempt_number=2)
    )
