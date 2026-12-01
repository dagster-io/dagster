from pydantic import BaseModel

from dagster_rest_resources.schemas.enums import DgApiReportingUnitType
from dagster_rest_resources.schemas.util import DgApiList


class DgApiCustomMetric(BaseModel):
    id: str
    metadata_key: str
    display_name: str | None = None
    description: str | None = None
    unit_type: DgApiReportingUnitType | None = None
    create_timestamp: float | None = None
    update_timestamp: float | None = None


class DgApiCustomMetricList(DgApiList[DgApiCustomMetric]):
    pass


class DgApiCustomMetricsLimits(BaseModel):
    max_custom_metrics: int
    current_count: int
    remaining: int


class DgApiCustomMetricDeleteResult(BaseModel):
    id: str
