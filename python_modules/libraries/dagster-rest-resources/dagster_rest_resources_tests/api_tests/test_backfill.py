from unittest.mock import Mock

import pytest
from dagster_rest_resources.__generated__.cancel_backfill import (
    CancelBackfill,
    CancelBackfillCancelPartitionBackfillCancelBackfillSuccess,
    CancelBackfillCancelPartitionBackfillPythonError,
    CancelBackfillCancelPartitionBackfillUnauthorizedError,
)
from dagster_rest_resources.__generated__.enums import BulkActionStatus, RunStatus
from dagster_rest_resources.__generated__.get_backfill import (
    GetBackfill,
    GetBackfillPartitionBackfillOrErrorBackfillNotFoundError,
    GetBackfillPartitionBackfillOrErrorPartitionBackfill,
    GetBackfillPartitionBackfillOrErrorPartitionBackfillAssetBackfillData,
    GetBackfillPartitionBackfillOrErrorPartitionBackfillAssetBackfillDataAssetBackfillStatusesAssetPartitionsStatusCounts as PartitionedStatus,
    GetBackfillPartitionBackfillOrErrorPartitionBackfillAssetBackfillDataAssetBackfillStatusesAssetPartitionsStatusCountsAssetKey as PartitionedStatusKey,
    GetBackfillPartitionBackfillOrErrorPartitionBackfillAssetBackfillDataAssetBackfillStatusesUnpartitionedAssetStatus as UnpartitionedStatus,
    GetBackfillPartitionBackfillOrErrorPartitionBackfillAssetBackfillDataAssetBackfillStatusesUnpartitionedAssetStatusAssetKey as UnpartitionedStatusKey,
    GetBackfillPartitionBackfillOrErrorPartitionBackfillError,
    GetBackfillPartitionBackfillOrErrorPartitionBackfillPartitionStatusCounts,
    GetBackfillPartitionBackfillOrErrorPythonError,
)
from dagster_rest_resources.__generated__.get_backfill_status import (
    GetBackfillStatus,
    GetBackfillStatusPartitionBackfillOrErrorBackfillNotFoundError,
    GetBackfillStatusPartitionBackfillOrErrorPartitionBackfill,
    GetBackfillStatusPartitionBackfillOrErrorPythonError,
)
from dagster_rest_resources.__generated__.input_types import (
    AssetKeyInput,
    ExecutionTag,
    PartitionRangeSelector,
    PartitionsByAssetSelector,
    PartitionSetSelector,
    PartitionsSelector,
    RepositorySelector,
)
from dagster_rest_resources.__generated__.launch_backfill import (
    LaunchBackfill,
    LaunchBackfillLaunchPartitionBackfillInvalidOutputError,
    LaunchBackfillLaunchPartitionBackfillInvalidStepError,
    LaunchBackfillLaunchPartitionBackfillLaunchBackfillSuccess,
    LaunchBackfillLaunchPartitionBackfillPartitionKeysNotFoundError,
    LaunchBackfillLaunchPartitionBackfillPipelineNotFoundError,
    LaunchBackfillLaunchPartitionBackfillPythonError,
    LaunchBackfillLaunchPartitionBackfillRunConfigValidationInvalid,
    LaunchBackfillLaunchPartitionBackfillRunConfigValidationInvalidErrors,
)
from dagster_rest_resources.__generated__.list_job_partition_sets import (
    ListJobPartitionSets,
    ListJobPartitionSetsPartitionSetsOrErrorPartitionSets,
    ListJobPartitionSetsPartitionSetsOrErrorPartitionSetsResults,
    ListJobPartitionSetsPartitionSetsOrErrorPipelineNotFoundError,
    ListJobPartitionSetsPartitionSetsOrErrorPythonError,
)
from dagster_rest_resources.api.run import DgApiRunApi
from dagster_rest_resources.gql_client import IGraphQLClient
from dagster_rest_resources.schemas.exception import (
    DagsterPlusClientError,
    DagsterPlusServerError,
    DagsterPlusUnauthorizedError,
)


def _launched(backfill_id: str = "bf-1") -> LaunchBackfill:
    return LaunchBackfill(
        launchPartitionBackfill=LaunchBackfillLaunchPartitionBackfillLaunchBackfillSuccess(
            __typename="LaunchBackfillSuccess", backfillId=backfill_id
        )
    )


def _sent_params(client: Mock):
    return client.launch_backfill.call_args.kwargs["backfill_params"]


def _wire_params(client: Mock) -> dict:
    """The params as the generated client serializes them for the request."""
    return _sent_params(client).model_dump(by_alias=True, exclude_unset=True)


def _partition_sets(*names: str) -> ListJobPartitionSets:
    return ListJobPartitionSets(
        partitionSetsOrError=ListJobPartitionSetsPartitionSetsOrErrorPartitionSets(
            __typename="PartitionSets",
            results=[
                ListJobPartitionSetsPartitionSetsOrErrorPartitionSetsResults(name=n) for n in names
            ],
        )
    )


class TestCreateAssetBackfill:
    def test_partition_keys_select_assets_and_names(self):
        client = Mock(spec=IGraphQLClient)
        client.launch_backfill.return_value = _launched()

        result = DgApiRunApi(client).create_asset_backfill(
            asset_keys=[["orders"]],
            partition_keys=["2024-01-01"],
            tags={"team": "data"},
        )

        params = _sent_params(client)
        assert params.asset_selection == [AssetKeyInput(path=["orders"])]
        assert params.partition_names == ["2024-01-01"]
        assert params.tags == [ExecutionTag(key="team", value="data")]
        assert result.backfill_id == "bf-1"

    def test_partition_ranges_apply_to_every_asset(self):
        client = Mock(spec=IGraphQLClient)
        client.launch_backfill.return_value = _launched()

        DgApiRunApi(client).create_asset_backfill(
            asset_keys=[["orders"], ["customers"]],
            partition_ranges=[("2024-01-01", "2024-01-31")],
        )

        selector = PartitionsSelector(
            ranges=[PartitionRangeSelector(start="2024-01-01", end="2024-01-31")]
        )
        assert _sent_params(client).partitions_by_assets == [
            PartitionsByAssetSelector(assetKey=AssetKeyInput(path=["orders"]), partitions=selector),
            PartitionsByAssetSelector(
                assetKey=AssetKeyInput(path=["customers"]), partitions=selector
            ),
        ]
        assert _sent_params(client).asset_selection is None

    def test_all_partitions(self):
        client = Mock(spec=IGraphQLClient)
        client.launch_backfill.return_value = _launched()

        DgApiRunApi(client).create_asset_backfill(asset_keys=[["orders"]], all_partitions=True)

        assert _sent_params(client).all_partitions is True
        assert _sent_params(client).partition_names is None

    @pytest.mark.parametrize(
        "selection",
        [
            {},
            {"partition_keys": ["a"], "all_partitions": True},
            {"partition_keys": ["a"], "partition_ranges": [("a", "b")]},
        ],
    )
    def test_requires_exactly_one_partition_selection(self, selection):
        client = Mock(spec=IGraphQLClient)
        with pytest.raises(DagsterPlusClientError, match="exactly one"):
            DgApiRunApi(client).create_asset_backfill(asset_keys=[["orders"]], **selection)
        client.launch_backfill.assert_not_called()

    def test_rejects_empty_partition_keys(self):
        client = Mock(spec=IGraphQLClient)
        with pytest.raises(DagsterPlusClientError, match="partition_keys must not be empty"):
            DgApiRunApi(client).create_asset_backfill(asset_keys=[["orders"]], partition_keys=[])
        client.launch_backfill.assert_not_called()

    def test_unknown_partition_keys_are_a_client_error(self):
        client = Mock(spec=IGraphQLClient)
        client.launch_backfill.return_value = LaunchBackfill(
            launchPartitionBackfill=LaunchBackfillLaunchPartitionBackfillPartitionKeysNotFoundError(
                __typename="PartitionKeysNotFoundError", message="nope not found"
            )
        )
        with pytest.raises(DagsterPlusClientError, match="nope not found"):
            DgApiRunApi(client).create_asset_backfill(asset_keys=[["orders"]], partition_keys=["x"])

    def test_requires_an_asset_key(self):
        client = Mock(spec=IGraphQLClient)
        with pytest.raises(DagsterPlusClientError, match="At least one asset key"):
            DgApiRunApi(client).create_asset_backfill(asset_keys=[], all_partitions=True)
        client.launch_backfill.assert_not_called()

    def test_sends_run_config(self):
        client = Mock(spec=IGraphQLClient)
        client.launch_backfill.return_value = _launched()

        DgApiRunApi(client).create_asset_backfill(
            asset_keys=[["orders"]], all_partitions=True, run_config={"ops": {}}
        )

        assert _sent_params(client).run_config_data == {"ops": {}}

    @pytest.mark.parametrize(
        ("error", "exc_type", "match"),
        [
            (
                LaunchBackfillLaunchPartitionBackfillPythonError(
                    __typename="PythonError", message="boom"
                ),
                DagsterPlusServerError,
                "PythonError: boom",
            ),
            (
                LaunchBackfillLaunchPartitionBackfillPipelineNotFoundError(
                    __typename="PipelineNotFoundError", message="no job"
                ),
                DagsterPlusClientError,
                "PipelineNotFoundError: no job",
            ),
            (
                LaunchBackfillLaunchPartitionBackfillInvalidStepError(
                    __typename="InvalidStepError", invalidStepKey="my_op"
                ),
                DagsterPlusClientError,
                "InvalidStepError: my_op",
            ),
            (
                LaunchBackfillLaunchPartitionBackfillInvalidOutputError(
                    __typename="InvalidOutputError", stepKey="my_op", invalidOutputName="out"
                ),
                DagsterPlusClientError,
                "InvalidOutputError: out",
            ),
            (
                LaunchBackfillLaunchPartitionBackfillRunConfigValidationInvalid(
                    __typename="RunConfigValidationInvalid",
                    errors=[
                        LaunchBackfillLaunchPartitionBackfillRunConfigValidationInvalidErrors(
                            __typename="MissingFieldConfigError", message="missing a"
                        ),
                        LaunchBackfillLaunchPartitionBackfillRunConfigValidationInvalidErrors(
                            __typename="FieldNotDefinedConfigError", message="extra b"
                        ),
                    ],
                ),
                DagsterPlusClientError,
                "RunConfigValidationInvalid: missing a; extra b",
            ),
        ],
    )
    def test_launch_errors_raise(self, error, exc_type, match):
        client = Mock(spec=IGraphQLClient)
        client.launch_backfill.return_value = LaunchBackfill(launchPartitionBackfill=error)
        with pytest.raises(exc_type, match=match):
            DgApiRunApi(client).create_asset_backfill(asset_keys=[["orders"]], all_partitions=True)


class TestBackfillRequestOmitsUnsetFields:
    # The server crashes on an explicit null for fields like `tags` and `allPartitions`.
    def test_asset_backfill_by_keys(self):
        client = Mock(spec=IGraphQLClient)
        client.launch_backfill.return_value = _launched()

        DgApiRunApi(client).create_asset_backfill(asset_keys=[["orders"]], partition_keys=["a"])

        assert _wire_params(client) == {
            "assetSelection": [{"path": ["orders"]}],
            "partitionNames": ["a"],
        }

    def test_asset_backfill_of_all_partitions(self):
        client = Mock(spec=IGraphQLClient)
        client.launch_backfill.return_value = _launched()

        DgApiRunApi(client).create_asset_backfill(asset_keys=[["orders"]], all_partitions=True)

        assert _wire_params(client) == {
            "assetSelection": [{"path": ["orders"]}],
            "allPartitions": True,
        }

    def test_job_backfill_by_keys(self):
        client = Mock(spec=IGraphQLClient)
        client.list_job_partition_sets.return_value = _partition_sets("daily_job_partition_set")
        client.launch_backfill.return_value = _launched()

        DgApiRunApi(client).create_job_backfill(
            job_name="daily_job",
            repository_location_name="loc",
            repository_name="repo",
            partition_keys=["2024-01-01"],
        )

        assert set(_wire_params(client)) == {"selector", "partitionNames"}

    def test_job_backfill_of_all_partitions(self):
        client = Mock(spec=IGraphQLClient)
        client.list_job_partition_sets.return_value = _partition_sets("daily_job_partition_set")
        client.launch_backfill.return_value = _launched()

        DgApiRunApi(client).create_job_backfill(
            job_name="daily_job",
            repository_location_name="loc",
            repository_name="repo",
            all_partitions=True,
        )

        wire = _wire_params(client)
        assert set(wire) == {"selector", "allPartitions"}
        assert wire["allPartitions"] is True


class TestCreateJobBackfill:
    def test_uses_the_jobs_partition_set(self):
        client = Mock(spec=IGraphQLClient)
        client.list_job_partition_sets.return_value = _partition_sets("daily_job_partition_set")
        client.launch_backfill.return_value = _launched()

        DgApiRunApi(client).create_job_backfill(
            job_name="daily_job",
            repository_location_name="loc",
            repository_name="repo",
            partition_keys=["2024-01-01"],
        )

        repo = RepositorySelector(repositoryLocationName="loc", repositoryName="repo")
        client.list_job_partition_sets.assert_called_once_with(
            repository_selector=repo, job_name="daily_job"
        )
        params = _sent_params(client)
        assert params.selector == PartitionSetSelector(
            partitionSetName="daily_job_partition_set", repositorySelector=repo
        )
        assert params.partition_names == ["2024-01-01"]

    def test_unpartitioned_job_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.list_job_partition_sets.return_value = _partition_sets()
        with pytest.raises(DagsterPlusClientError, match="not partitioned"):
            DgApiRunApi(client).create_job_backfill(
                job_name="adhoc",
                repository_location_name="loc",
                repository_name="repo",
                all_partitions=True,
            )
        client.launch_backfill.assert_not_called()

    def test_several_partition_sets_raise(self):
        client = Mock(spec=IGraphQLClient)
        client.list_job_partition_sets.return_value = _partition_sets("set_a", "set_b")
        with pytest.raises(DagsterPlusClientError, match="several partition sets: set_a, set_b"):
            DgApiRunApi(client).create_job_backfill(
                job_name="daily_job",
                repository_location_name="loc",
                repository_name="repo",
                all_partitions=True,
            )
        client.launch_backfill.assert_not_called()

    @pytest.mark.parametrize(
        "selection", [{}, {"partition_keys": ["2024-01-01"], "all_partitions": True}]
    )
    def test_requires_exactly_one_partition_selection(self, selection):
        client = Mock(spec=IGraphQLClient)
        with pytest.raises(DagsterPlusClientError, match="exactly one"):
            DgApiRunApi(client).create_job_backfill(
                job_name="daily_job",
                repository_location_name="loc",
                repository_name="repo",
                **selection,
            )
        client.list_job_partition_sets.assert_not_called()

    def test_rejects_empty_partition_keys(self):
        client = Mock(spec=IGraphQLClient)
        with pytest.raises(DagsterPlusClientError, match="partition_keys must not be empty"):
            DgApiRunApi(client).create_job_backfill(
                job_name="daily_job",
                repository_location_name="loc",
                repository_name="repo",
                partition_keys=[],
            )
        client.list_job_partition_sets.assert_not_called()

    def test_job_not_found_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.list_job_partition_sets.return_value = ListJobPartitionSets(
            partitionSetsOrError=ListJobPartitionSetsPartitionSetsOrErrorPipelineNotFoundError(
                __typename="PipelineNotFoundError", message=""
            )
        )
        with pytest.raises(DagsterPlusClientError, match="Job not found"):
            DgApiRunApi(client).create_job_backfill(
                job_name="missing",
                repository_location_name="loc",
                repository_name="repo",
                all_partitions=True,
            )
        client.launch_backfill.assert_not_called()

    def test_python_error_finding_partition_sets_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.list_job_partition_sets.return_value = ListJobPartitionSets(
            partitionSetsOrError=ListJobPartitionSetsPartitionSetsOrErrorPythonError(
                __typename="PythonError", message=""
            )
        )
        with pytest.raises(DagsterPlusServerError, match="Error finding partitions"):
            DgApiRunApi(client).create_job_backfill(
                job_name="daily_job",
                repository_location_name="loc",
                repository_name="repo",
                all_partitions=True,
            )
        client.launch_backfill.assert_not_called()


class TestGetBackfill:
    def test_reports_asset_progress(self):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill.return_value = GetBackfill(
            partitionBackfillOrError=GetBackfillPartitionBackfillOrErrorPartitionBackfill(
                __typename="PartitionBackfill",
                id="bf-1",
                status=BulkActionStatus.REQUESTED,
                isAssetBackfill=True,
                jobName=None,
                creationTime=1.0,
                endTimestamp=None,
                numPartitions=10,
                numCancelable=2,
                error=None,
                partitionStatusCounts=[],
                assetBackfillData=GetBackfillPartitionBackfillOrErrorPartitionBackfillAssetBackfillData(
                    assetBackfillStatuses=[
                        PartitionedStatus(
                            __typename="AssetPartitionsStatusCounts",
                            assetKey=PartitionedStatusKey(path=["orders"]),
                            numPartitionsTargeted=10,
                            numPartitionsInProgress=2,
                            numPartitionsMaterialized=7,
                            numPartitionsFailed=1,
                        ),
                        UnpartitionedStatus(
                            __typename="UnpartitionedAssetStatus",
                            assetKey=UnpartitionedStatusKey(path=["summary"]),
                            inProgress=False,
                            materialized=True,
                            failed=False,
                        ),
                    ]
                ),
            )
        )

        result = DgApiRunApi(client).get_backfill("bf-1")

        assert result.status == BulkActionStatus.REQUESTED
        assert result.num_cancelable is None
        assert [(s.asset_key, s.num_partitions_materialized) for s in result.asset_statuses] == [
            ("orders", 7),
            ("summary", 1),
        ]

    def test_reports_job_run_status_counts(self):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill.return_value = GetBackfill(
            partitionBackfillOrError=GetBackfillPartitionBackfillOrErrorPartitionBackfill(
                __typename="PartitionBackfill",
                id="bf-2",
                status=BulkActionStatus.COMPLETED,
                isAssetBackfill=False,
                jobName="daily_job",
                creationTime=1.0,
                endTimestamp=2.0,
                numPartitions=3,
                numCancelable=0,
                error=GetBackfillPartitionBackfillOrErrorPartitionBackfillError(
                    message="2 partitions failed"
                ),
                partitionStatusCounts=[
                    GetBackfillPartitionBackfillOrErrorPartitionBackfillPartitionStatusCounts(
                        runStatus=RunStatus.SUCCESS, count=3
                    )
                ],
                assetBackfillData=None,
            )
        )

        result = DgApiRunApi(client).get_backfill("bf-2")

        assert result.asset_statuses == []
        assert result.num_cancelable == 0
        assert result.run_status_counts[0].count == 3
        assert result.error == "2 partitions failed"

    def test_not_found_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill.return_value = GetBackfill(
            partitionBackfillOrError=GetBackfillPartitionBackfillOrErrorBackfillNotFoundError(
                __typename="BackfillNotFoundError", message=""
            )
        )
        with pytest.raises(DagsterPlusClientError, match="Backfill not found"):
            DgApiRunApi(client).get_backfill("missing")

    def test_python_error_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill.return_value = GetBackfill(
            partitionBackfillOrError=GetBackfillPartitionBackfillOrErrorPythonError(
                __typename="PythonError", message=""
            )
        )
        with pytest.raises(DagsterPlusServerError, match="Error fetching backfill"):
            DgApiRunApi(client).get_backfill("bf-1")


def _backfill_with_status(status: BulkActionStatus) -> GetBackfillStatus:
    return GetBackfillStatus(
        partitionBackfillOrError=GetBackfillStatusPartitionBackfillOrErrorPartitionBackfill(
            __typename="PartitionBackfill", status=status
        )
    )


class TestCancelBackfill:
    def test_cancels(self):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill_status.return_value = _backfill_with_status(BulkActionStatus.REQUESTED)
        client.cancel_backfill.return_value = CancelBackfill(
            cancelPartitionBackfill=CancelBackfillCancelPartitionBackfillCancelBackfillSuccess(
                __typename="CancelBackfillSuccess", backfillId="bf-1"
            )
        )

        result = DgApiRunApi(client).action_cancel_backfill("bf-1")

        client.get_backfill_status.assert_called_once_with(backfill_id="bf-1")
        client.cancel_backfill.assert_called_once_with(backfill_id="bf-1")
        assert result.backfill_id == "bf-1"

    @pytest.mark.parametrize(
        "status", [s for s in BulkActionStatus if s != BulkActionStatus.REQUESTED]
    )
    def test_only_a_requested_backfill_can_be_canceled(self, status):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill_status.return_value = _backfill_with_status(status)

        with pytest.raises(
            DagsterPlusClientError,
            match=f"Only a REQUESTED backfill can be canceled; .* is {status.value}",
        ):
            DgApiRunApi(client).action_cancel_backfill("bf-1")

        client.cancel_backfill.assert_not_called()

    def test_missing_backfill_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill_status.return_value = GetBackfillStatus(
            partitionBackfillOrError=GetBackfillStatusPartitionBackfillOrErrorBackfillNotFoundError(
                __typename="BackfillNotFoundError", message=""
            )
        )

        with pytest.raises(DagsterPlusClientError, match="Backfill not found"):
            DgApiRunApi(client).action_cancel_backfill("missing")

        client.cancel_backfill.assert_not_called()

    def test_python_error_fetching_status_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill_status.return_value = GetBackfillStatus(
            partitionBackfillOrError=GetBackfillStatusPartitionBackfillOrErrorPythonError(
                __typename="PythonError", message=""
            )
        )

        with pytest.raises(DagsterPlusServerError, match="Error fetching backfill"):
            DgApiRunApi(client).action_cancel_backfill("bf-1")

        client.cancel_backfill.assert_not_called()

    def test_unauthorized_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill_status.return_value = _backfill_with_status(BulkActionStatus.REQUESTED)
        client.cancel_backfill.return_value = CancelBackfill(
            cancelPartitionBackfill=CancelBackfillCancelPartitionBackfillUnauthorizedError(
                __typename="UnauthorizedError", message=""
            )
        )
        with pytest.raises(DagsterPlusUnauthorizedError, match="Error canceling backfill"):
            DgApiRunApi(client).action_cancel_backfill("bf-1")

    def test_python_error_raises(self):
        client = Mock(spec=IGraphQLClient)
        client.get_backfill_status.return_value = _backfill_with_status(BulkActionStatus.REQUESTED)
        client.cancel_backfill.return_value = CancelBackfill(
            cancelPartitionBackfill=CancelBackfillCancelPartitionBackfillPythonError(
                __typename="PythonError", message=""
            )
        )
        with pytest.raises(DagsterPlusServerError, match="Error canceling backfill"):
            DgApiRunApi(client).action_cancel_backfill("bf-1")
