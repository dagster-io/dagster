from typing import Any
from unittest.mock import Mock

import pytest
from dagster_rest_resources.__generated__.create_custom_metric import (
    CreateCustomMetric,
    CreateCustomMetricCreateCustomMetricCreateCustomMetricSuccess,
    CreateCustomMetricCreateCustomMetricCreateCustomMetricSuccessCustomMetric,
    CreateCustomMetricCreateCustomMetricCustomMetricError,
    CreateCustomMetricCreateCustomMetricPythonError,
    CreateCustomMetricCreateCustomMetricUnauthorizedError,
)
from dagster_rest_resources.__generated__.delete_custom_metric import (
    DeleteCustomMetric,
    DeleteCustomMetricDeleteCustomMetricCustomMetricError,
    DeleteCustomMetricDeleteCustomMetricDeleteCustomMetricSuccess,
    DeleteCustomMetricDeleteCustomMetricPythonError,
    DeleteCustomMetricDeleteCustomMetricUnauthorizedError,
)
from dagster_rest_resources.__generated__.enums import ReportingUnitType
from dagster_rest_resources.__generated__.get_custom_metrics_limits import (
    GetCustomMetricsLimits,
    GetCustomMetricsLimitsCustomMetricsLimits,
)
from dagster_rest_resources.__generated__.input_types import CustomMetricInput
from dagster_rest_resources.__generated__.list_custom_metrics import (
    ListCustomMetrics,
    ListCustomMetricsCustomMetrics,
)
from dagster_rest_resources.__generated__.update_custom_metric import (
    UpdateCustomMetric,
    UpdateCustomMetricUpdateCustomMetricCustomMetricError,
    UpdateCustomMetricUpdateCustomMetricPythonError,
    UpdateCustomMetricUpdateCustomMetricUnauthorizedError,
    UpdateCustomMetricUpdateCustomMetricUpdateCustomMetricSuccess,
    UpdateCustomMetricUpdateCustomMetricUpdateCustomMetricSuccessCustomMetric,
)
from dagster_rest_resources.api.custom_metric import DgApiCustomMetricApi
from dagster_rest_resources.gql_client import IGraphQLClient
from dagster_rest_resources.schemas.exception import (
    DagsterPlusClientError,
    DagsterPlusServerError,
    DagsterPlusUnauthorizedError,
)

DASHED_METRIC_ID = "6f1c0a8e-0000-0000-0000-000000000001"
METRIC_FIELDS: dict[str, Any] = {
    "id": "6f1c0a8e000000000000000000000001",
    "metadataKey": "rows_written",
    "displayName": "Rows written",
    "description": None,
    "unitType": ReportingUnitType.INTEGER,
    "createTimestamp": 1.0,
    "updateTimestamp": 1.0,
}


class TestListCustomMetrics:
    def test_returns_metrics(self):
        client = Mock(spec=IGraphQLClient)
        client.list_custom_metrics.return_value = ListCustomMetrics(
            customMetrics=[ListCustomMetricsCustomMetrics(**METRIC_FIELDS)]
        )

        result = DgApiCustomMetricApi(client).list_custom_metrics()

        assert [m.metadata_key for m in result.items] == ["rows_written"]
        assert result.items[0].unit_type == ReportingUnitType.INTEGER


class TestGetCustomMetricsLimits:
    def test_returns_limits(self):
        client = Mock(spec=IGraphQLClient)
        client.get_custom_metrics_limits.return_value = GetCustomMetricsLimits(
            customMetricsLimits=GetCustomMetricsLimitsCustomMetricsLimits(
                maxCustomMetrics=10, currentCount=3, remaining=7
            )
        )

        result = DgApiCustomMetricApi(client).get_custom_metrics_limits()

        assert (result.max_custom_metrics, result.current_count, result.remaining) == (10, 3, 7)

    def test_missing_limits_raise(self):
        client = Mock(spec=IGraphQLClient)
        client.get_custom_metrics_limits.return_value = GetCustomMetricsLimits(
            customMetricsLimits=None
        )
        with pytest.raises(DagsterPlusServerError, match="none returned"):
            DgApiCustomMetricApi(client).get_custom_metrics_limits()


class TestCreateCustomMetric:
    def test_creates(self):
        client = Mock(spec=IGraphQLClient)
        client.create_custom_metric.return_value = CreateCustomMetric(
            createCustomMetric=CreateCustomMetricCreateCustomMetricCreateCustomMetricSuccess(
                __typename="CreateCustomMetricSuccess",
                customMetric=CreateCustomMetricCreateCustomMetricCreateCustomMetricSuccessCustomMetric(
                    **METRIC_FIELDS
                ),
            )
        )

        result = DgApiCustomMetricApi(client).create_custom_metric(
            metadata_key="rows_written",
            display_name="Rows written",
            unit_type=ReportingUnitType.INTEGER,
        )

        client.create_custom_metric.assert_called_once_with(
            custom_metric_input=CustomMetricInput(
                metadataKey="rows_written",
                displayName="Rows written",
                description=None,
                unitType=ReportingUnitType.INTEGER,
            )
        )
        assert result.id == METRIC_FIELDS["id"]

    def test_custom_metric_error_is_a_client_error(self):
        client = Mock(spec=IGraphQLClient)
        client.create_custom_metric.return_value = CreateCustomMetric(
            createCustomMetric=CreateCustomMetricCreateCustomMetricCustomMetricError(
                __typename="CustomMetricError", message="limit reached"
            )
        )
        with pytest.raises(DagsterPlusClientError, match="limit reached"):
            DgApiCustomMetricApi(client).create_custom_metric(metadata_key="rows_written")

    def test_unauthorized_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.create_custom_metric.return_value = CreateCustomMetric(
            createCustomMetric=CreateCustomMetricCreateCustomMetricUnauthorizedError(
                __typename="UnauthorizedError", message="not available"
            )
        )
        with pytest.raises(DagsterPlusUnauthorizedError, match="not available"):
            DgApiCustomMetricApi(client).create_custom_metric(metadata_key="rows_written")

    def test_python_error_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.create_custom_metric.return_value = CreateCustomMetric(
            createCustomMetric=CreateCustomMetricCreateCustomMetricPythonError(
                __typename="PythonError", message=""
            )
        )
        with pytest.raises(DagsterPlusServerError, match="Error creating custom metric"):
            DgApiCustomMetricApi(client).create_custom_metric(metadata_key="rows_written")


class TestUpdateCustomMetric:
    def test_sends_only_the_given_fields(self):
        client = Mock(spec=IGraphQLClient)
        client.update_custom_metric.return_value = UpdateCustomMetric(
            updateCustomMetric=UpdateCustomMetricUpdateCustomMetricUpdateCustomMetricSuccess(
                __typename="UpdateCustomMetricSuccess",
                customMetric=UpdateCustomMetricUpdateCustomMetricUpdateCustomMetricSuccessCustomMetric(
                    **METRIC_FIELDS
                ),
            )
        )

        result = DgApiCustomMetricApi(client).update_custom_metric(
            METRIC_FIELDS["id"], display_name="Rows"
        )

        assert result.id == METRIC_FIELDS["id"]
        update_input = client.update_custom_metric.call_args.kwargs["custom_metric_update_input"]
        # The server treats a sent null as "clear this field", so unset fields must stay unsent.
        assert update_input.model_dump(by_alias=True, exclude_unset=True) == {"displayName": "Rows"}

    def test_none_clears_a_field(self):
        client = Mock(spec=IGraphQLClient)
        client.update_custom_metric.return_value = UpdateCustomMetric(
            updateCustomMetric=UpdateCustomMetricUpdateCustomMetricUpdateCustomMetricSuccess(
                __typename="UpdateCustomMetricSuccess",
                customMetric=UpdateCustomMetricUpdateCustomMetricUpdateCustomMetricSuccessCustomMetric(
                    **METRIC_FIELDS
                ),
            )
        )

        DgApiCustomMetricApi(client).update_custom_metric(METRIC_FIELDS["id"], unit_type=None)

        update_input = client.update_custom_metric.call_args.kwargs["custom_metric_update_input"]
        assert update_input.model_dump(by_alias=True, exclude_unset=True) == {"unitType": None}

    def test_sends_a_dashed_id_as_hex(self):
        client = Mock(spec=IGraphQLClient)
        client.update_custom_metric.return_value = UpdateCustomMetric(
            updateCustomMetric=UpdateCustomMetricUpdateCustomMetricUpdateCustomMetricSuccess(
                __typename="UpdateCustomMetricSuccess",
                customMetric=UpdateCustomMetricUpdateCustomMetricUpdateCustomMetricSuccessCustomMetric(
                    **METRIC_FIELDS
                ),
            )
        )

        DgApiCustomMetricApi(client).update_custom_metric(DASHED_METRIC_ID, display_name="Rows")

        assert (
            client.update_custom_metric.call_args.kwargs["custom_metric_id"] == METRIC_FIELDS["id"]
        )

    def test_requires_a_change(self):
        client = Mock(spec=IGraphQLClient)
        with pytest.raises(DagsterPlusClientError, match="at least one"):
            DgApiCustomMetricApi(client).update_custom_metric(METRIC_FIELDS["id"])
        client.update_custom_metric.assert_not_called()

    def test_rejects_an_id_that_is_not_a_uuid(self):
        client = Mock(spec=IGraphQLClient)
        with pytest.raises(DagsterPlusClientError, match="not a UUID"):
            DgApiCustomMetricApi(client).update_custom_metric("rows_written", display_name="Rows")
        client.update_custom_metric.assert_not_called()

    @pytest.mark.parametrize(
        ("error", "exc_type"),
        [
            (
                UpdateCustomMetricUpdateCustomMetricCustomMetricError(
                    __typename="CustomMetricError", message=""
                ),
                DagsterPlusClientError,
            ),
            (
                UpdateCustomMetricUpdateCustomMetricUnauthorizedError(
                    __typename="UnauthorizedError", message=""
                ),
                DagsterPlusUnauthorizedError,
            ),
            (
                UpdateCustomMetricUpdateCustomMetricPythonError(
                    __typename="PythonError", message=""
                ),
                DagsterPlusServerError,
            ),
        ],
    )
    def test_errors_raise(self, error, exc_type):
        client = Mock(spec=IGraphQLClient)
        client.update_custom_metric.return_value = UpdateCustomMetric(updateCustomMetric=error)
        with pytest.raises(exc_type, match="Error updating custom metric"):
            DgApiCustomMetricApi(client).update_custom_metric(
                METRIC_FIELDS["id"], display_name="Rows"
            )


class TestDeleteCustomMetric:
    def test_deletes(self):
        client = Mock(spec=IGraphQLClient)
        client.delete_custom_metric.return_value = DeleteCustomMetric(
            deleteCustomMetric=DeleteCustomMetricDeleteCustomMetricDeleteCustomMetricSuccess(
                __typename="DeleteCustomMetricSuccess", customMetricId=METRIC_FIELDS["id"]
            )
        )

        result = DgApiCustomMetricApi(client).delete_custom_metric(METRIC_FIELDS["id"])

        client.delete_custom_metric.assert_called_once_with(custom_metric_id=METRIC_FIELDS["id"])
        assert result.id == METRIC_FIELDS["id"]

    def test_returns_a_dashed_id_as_hex(self):
        client = Mock(spec=IGraphQLClient)
        client.delete_custom_metric.side_effect = lambda custom_metric_id: DeleteCustomMetric(
            deleteCustomMetric=DeleteCustomMetricDeleteCustomMetricDeleteCustomMetricSuccess(
                __typename="DeleteCustomMetricSuccess", customMetricId=custom_metric_id
            )
        )

        result = DgApiCustomMetricApi(client).delete_custom_metric(DASHED_METRIC_ID)

        assert result.id == METRIC_FIELDS["id"]

    @pytest.mark.parametrize(
        ("error", "exc_type"),
        [
            (
                DeleteCustomMetricDeleteCustomMetricCustomMetricError(
                    __typename="CustomMetricError", message=""
                ),
                DagsterPlusClientError,
            ),
            (
                DeleteCustomMetricDeleteCustomMetricUnauthorizedError(
                    __typename="UnauthorizedError", message=""
                ),
                DagsterPlusUnauthorizedError,
            ),
            (
                DeleteCustomMetricDeleteCustomMetricPythonError(
                    __typename="PythonError", message=""
                ),
                DagsterPlusServerError,
            ),
        ],
    )
    def test_errors_raise(self, error, exc_type):
        client = Mock(spec=IGraphQLClient)
        client.delete_custom_metric.return_value = DeleteCustomMetric(deleteCustomMetric=error)
        with pytest.raises(exc_type, match="Error deleting custom metric"):
            DgApiCustomMetricApi(client).delete_custom_metric(METRIC_FIELDS["id"])
