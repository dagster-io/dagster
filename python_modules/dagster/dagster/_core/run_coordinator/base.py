from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, NamedTuple

from dagster._core.instance import MayHaveInstanceWeakref, T_DagsterInstance
from dagster._core.storage.dagster_run import DagsterRun

if TYPE_CHECKING:
    from dagster._core.instance import DagsterInstance
    from dagster._core.workspace.context import BaseWorkspaceRequestContext


class SubmitRunContext(NamedTuple):
    """Context available within a run coordinator's submit_run method."""

    dagster_run: DagsterRun
    workspace: "BaseWorkspaceRequestContext"

    def get_request_header(self, key: str) -> str | None:
        from dagster._core.workspace.context import WorkspaceRequestContext

        # if there is a source
        if isinstance(self.workspace, WorkspaceRequestContext) and self.workspace.source:
            headers = getattr(self.workspace.source, "headers", None)
            # and it has a headers property
            if headers:
                # do a get against it
                return headers.get(key)

        # otherwise return None
        return None


class RunCoordinator(ABC, MayHaveInstanceWeakref[T_DagsterInstance]):
    @abstractmethod
    def submit_run(self, context: SubmitRunContext) -> DagsterRun:
        """Submit a run to the run coordinator for execution.

        Args:
            context (SubmitRunContext): information about the submission - every run coordinator
            will need the PipelineRun, and some run coordinators may need information from the
            WorkspaceRequestContext from which the run was launched.

        Returns:
            PipelineRun: The queued run
        """

    @abstractmethod
    def cancel_run(self, run_id: str) -> bool:
        """Cancels a run. The run may be queued in the coordinator, or it may have been launched.

        Returns False is the process was already canceled. Returns true if the cancellation was
        successful.
        """

    def dispose(self) -> None:
        """Do any resource cleanup that should happen when the DagsterInstance is
        cleaning itself up.
        """


def cancel_suspended_run(instance: "DagsterInstance", run: DagsterRun) -> None:
    """A suspended run has no worker to stop, so it is canceled where it waits."""
    instance.report_run_canceling(
        run,
        message=(
            "Canceling the run while it waits on external work. The external work was not"
            " cancelled."
        ),
    )
    instance.report_run_canceled(run)


def cancel_queued_run(instance: "DagsterInstance", run: DagsterRun) -> None:
    """A queued run has no worker yet, so it is canceled in the queue."""
    instance.report_run_canceling(run, message="Canceling run from the queue.")
    instance.report_run_canceled(run)
