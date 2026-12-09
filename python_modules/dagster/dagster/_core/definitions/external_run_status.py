from collections.abc import Mapping
from enum import Enum

from dagster._record import record
from dagster._serdes import whitelist_for_serdes


@whitelist_for_serdes
class ExternalRunState(Enum):
    """Coarse state of work running in an external engine, as reported by a connection's ``poll``."""

    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@whitelist_for_serdes
@record
class ExternalRunStatus:
    """One status read of external work.

    Args:
        state (ExternalRunState): Whether the work is still running, finished successfully, or failed.
        message (Optional[str]): Engine-specific detail, e.g. the engine's own state name.
        metadata (Mapping[str, str]): Small extra details worth surfacing.
    """

    state: ExternalRunState
    message: str | None = None
    metadata: Mapping[str, str] = {}

    @property
    def is_terminal(self) -> bool:
        return self.state is not ExternalRunState.RUNNING
