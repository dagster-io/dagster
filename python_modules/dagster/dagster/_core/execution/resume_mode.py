from enum import Enum

from dagster._serdes import whitelist_for_serdes


@whitelist_for_serdes
class ResumeMode(Enum):
    """Why a worker is attaching to a run that already has RUN_START."""

    # the run's worker died; the new worker replays the event log to skip finished steps
    FAILURE = "FAILURE"
    # the run is SUSPENDED; the new worker plans only the unfinished steps
    SUSPENSION = "SUSPENSION"
