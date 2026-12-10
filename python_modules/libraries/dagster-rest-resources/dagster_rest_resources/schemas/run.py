from pydantic import BaseModel

from dagster_rest_resources.schemas.enums import DgApiBulkActionStatus, DgApiRunStatus
from dagster_rest_resources.schemas.util import DgApiTruncatedList


class DgApiRunTag(BaseModel):
    key: str
    value: str


class DgApiRunStats(BaseModel):
    steps_succeeded: int
    steps_failed: int
    materializations: int
    expectations: int


class DgApiRun(BaseModel):
    id: str
    status: DgApiRunStatus
    created_at: float
    started_at: float | None = None
    ended_at: float | None = None
    job_name: str | None = None
    tags: list[DgApiRunTag] | None = None
    # only populated by get_run; listing runs does not fetch them
    run_config_yaml: str | None = None
    stats: DgApiRunStats | None = None


class DgApiRunList(DgApiTruncatedList[DgApiRun]):
    pass


class DgApiRunLaunchResult(BaseModel):
    run_id: str
    status: DgApiRunStatus
    job_name: str | None = None


class DgApiRunTerminateResult(BaseModel):
    run_id: str
    status: DgApiRunStatus


class DgApiRunReexecuteResult(BaseModel):
    run_id: str
    status: DgApiRunStatus
    job_name: str
    root_run_id: str | None = None
    parent_run_id: str | None = None


class DgApiBackfillReexecuteResult(BaseModel):
    backfill_id: str
    launched_run_ids: list[str] = []


class DgApiBackfillIdResult(BaseModel):
    backfill_id: str


class DgApiAssetBackfillStatus(BaseModel):
    """Progress of one asset in an asset backfill. An unpartitioned asset counts as one partition."""

    asset_key: str
    num_partitions_targeted: int
    num_partitions_in_progress: int
    num_partitions_materialized: int
    num_partitions_failed: int


class DgApiBackfillRunStatusCount(BaseModel):
    run_status: DgApiRunStatus
    count: int


class DgApiBackfill(BaseModel):
    """A backfill's status and progress.

    Asset backfills report progress per asset in `asset_statuses`; job backfills report
    partitions per run status in `run_status_counts`.
    """

    id: str
    status: DgApiBulkActionStatus
    is_asset_backfill: bool
    job_name: str | None = None
    creation_time: float
    end_timestamp: float | None = None
    num_partitions: int | None = None
    # Asset backfills always report 0, so only job backfills set this.
    num_cancelable: int | None = None
    error: str | None = None
    asset_statuses: list[DgApiAssetBackfillStatus] = []
    run_status_counts: list[DgApiBackfillRunStatusCount] = []
