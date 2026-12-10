import uuid
from dataclasses import dataclass
from types import EllipsisType

from dagster_rest_resources.__generated__.enums import ReportingUnitType
from dagster_rest_resources.__generated__.input_types import (
    CustomMetricInput,
    CustomMetricUpdateInput,
)
from dagster_rest_resources.gql_client import IGraphQLClient
from dagster_rest_resources.schemas.custom_metric import (
    DgApiCustomMetric,
    DgApiCustomMetricDeleteResult,
    DgApiCustomMetricList,
    DgApiCustomMetricsLimits,
)
from dagster_rest_resources.schemas.exception import (
    DagsterPlusClientError,
    DagsterPlusServerError,
    error_for_typename,
)


@dataclass(frozen=True)
class DgApiCustomMetricApi:
    _client: IGraphQLClient

    def list_custom_metrics(self) -> DgApiCustomMetricList:
        metrics = self._client.list_custom_metrics().custom_metrics
        return DgApiCustomMetricList(
            items=[DgApiCustomMetric.model_validate(m, from_attributes=True) for m in metrics]
        )

    def get_custom_metrics_limits(self) -> DgApiCustomMetricsLimits:
        limits = self._client.get_custom_metrics_limits().custom_metrics_limits
        if limits is None:
            raise DagsterPlusServerError("Error fetching custom metric limits: none returned")
        return DgApiCustomMetricsLimits(
            max_custom_metrics=limits.max_custom_metrics,
            current_count=limits.current_count,
            remaining=limits.remaining,
        )

    def create_custom_metric(
        self,
        *,
        metadata_key: str,
        display_name: str | None = None,
        description: str | None = None,
        unit_type: ReportingUnitType | None = None,
    ) -> DgApiCustomMetric:
        result = self._client.create_custom_metric(
            custom_metric_input=CustomMetricInput(
                metadataKey=metadata_key,
                displayName=display_name,
                description=description,
                unitType=unit_type,
            )
        ).create_custom_metric

        match result.typename__:
            case "CreateCustomMetricSuccess":
                return DgApiCustomMetric.model_validate(
                    result.custom_metric,  # ty: ignore[unresolved-attribute]
                    from_attributes=True,
                )
            case _:
                raise error_for_typename(result.typename__)(
                    f"Error creating custom metric: {result.message}"  # ty: ignore[unresolved-attribute]
                )

    def update_custom_metric(
        self,
        custom_metric_id: str,
        *,
        display_name: str | EllipsisType | None = ...,
        description: str | EllipsisType | None = ...,
        unit_type: ReportingUnitType | EllipsisType | None = ...,
    ) -> DgApiCustomMetric:
        """Update the given fields; ``...`` leaves a field unchanged and ``None`` clears it."""
        changes = {
            alias: value
            for alias, value in (
                ("displayName", display_name),
                ("description", description),
                ("unitType", unit_type),
            )
            if value is not ...
        }
        if not changes:
            raise DagsterPlusClientError(
                "Pass at least one of display_name, description, or unit_type to update."
            )

        result = self._client.update_custom_metric(
            custom_metric_id=_hex_id(custom_metric_id),
            custom_metric_update_input=CustomMetricUpdateInput(**changes),
        ).update_custom_metric

        match result.typename__:
            case "UpdateCustomMetricSuccess":
                return DgApiCustomMetric.model_validate(
                    result.custom_metric,  # ty: ignore[unresolved-attribute]
                    from_attributes=True,
                )
            case _:
                raise error_for_typename(result.typename__)(
                    f"Error updating custom metric: {result.message}"  # ty: ignore[unresolved-attribute]
                )

    def delete_custom_metric(self, custom_metric_id: str) -> DgApiCustomMetricDeleteResult:
        result = self._client.delete_custom_metric(
            custom_metric_id=_hex_id(custom_metric_id)
        ).delete_custom_metric

        match result.typename__:
            case "DeleteCustomMetricSuccess":
                return DgApiCustomMetricDeleteResult(id=result.custom_metric_id)  # ty: ignore[unresolved-attribute]
            case _:
                raise error_for_typename(result.typename__)(
                    f"Error deleting custom metric: {result.message}"  # ty: ignore[unresolved-attribute]
                )


def _hex_id(custom_metric_id: str) -> str:
    """Normalize to the dashless form the server returns, so ids round-trip unchanged."""
    try:
        return uuid.UUID(custom_metric_id).hex
    except ValueError:
        raise DagsterPlusClientError(
            f"Invalid custom metric id: {custom_metric_id!r} is not a UUID."
        ) from None
