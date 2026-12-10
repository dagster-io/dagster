from dagster._core.storage.dagster_run import DagsterRun
from dagster._core.storage.tags import RESUME_ATTEMPT_NUMBER_TAG
from dagster_k8s import K8sRunLauncher


class CloudK8sRunLauncher(K8sRunLauncher):
    # Avoid call to `count_resume_run_attempts`, since resuming runs is not currently
    # supported in cloud and the method makes repeated event log calls.
    @property
    def supports_run_worker_crash_recovery(self):
        return False

    def _get_resume_attempt_number(self, run: DagsterRun) -> int | None:
        # The base class includes this number in the resumed worker's Job identifier, and uses it
        # to find that Job for health checks, termination, and debug info.
        value = run.tags.get(RESUME_ATTEMPT_NUMBER_TAG)
        return int(value) if value else None
