import copy
import itertools
import re
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
import responses
from dagster import (
    AssetCheckEvaluation,
    AssetKey,
    AssetMaterialization,
    DagsterInstance,
    SensorResult,
    _check as check,
    build_sensor_context,
)
from dagster._core.test_utils import freeze_time
from dagster._serdes import deserialize_value
from dagster_dbt.cloud_v2.resources import DbtCloudWorkspace
from dagster_dbt.cloud_v2.run_handler import DbtCloudJobRunResults
from dagster_dbt.cloud_v2.sensor_builder import (
    DbtCloudPollingSensorCursor,
    build_dbt_cloud_polling_sensor,
)
from dagster_dbt.cloud_v2.types import DbtCloudJobRunStatusType
from dagster_dbt.dagster_dbt_translator import DagsterDbtTranslator

from dagster_dbt_tests.cloud_v2.conftest import (
    SAMPLE_EMPTY_BATCH_LIST_RUNS_RESPONSE,
    SAMPLE_LIST_RUN_ARTIFACTS,
    TEST_ACCOUNT_ID,
    TEST_ANOTHER_JOB_ID,
    TEST_ENVIRONMENT_ID,
    TEST_PROJECT_ID,
    TEST_REST_API_BASE_URL,
    TEST_RUN_ID,
    TEST_RUN_URL,
    build_and_invoke_sensor,
    fully_loaded_repo_from_dbt_cloud_workspace,
    get_sample_list_runs_sample,
    get_sample_run_data,
    get_sample_run_results_json,
)


def test_sensor_name(workspace: DbtCloudWorkspace) -> None:
    sensor = build_dbt_cloud_polling_sensor(workspace=workspace)
    assert (
        sensor.name
        == f"dbt_cloud_{TEST_ACCOUNT_ID}_{TEST_PROJECT_ID}_{TEST_ENVIRONMENT_ID}__run_status_sensor"
    )


def test_asset_events(
    init_load_context: None, instance: DagsterInstance, all_api_mocks: responses.RequestsMock
) -> None:
    """One materialization per refable and one check evaluation per dbt test."""
    result, _ = build_and_invoke_sensor(
        instance=instance,
    )
    mats = [event for event in result.asset_events if isinstance(event, AssetMaterialization)]
    checks = [event for event in result.asset_events if isinstance(event, AssetCheckEvaluation)]
    assert len(mats) == 8
    assert len(checks) == 20

    first_asset_mat = next(
        mat for mat in mats if mat.metadata["unique_id"].value == "model.jaffle_shop.customers"
    )
    expected_metadata_keys = {
        "dagster_dbt/completed_at_timestamp",
        "unique_id",
        "invocation_id",
        "run_url",
        "execution_duration",
        "status",
    }
    assert set(first_asset_mat.metadata.keys()) == expected_metadata_keys
    assert first_asset_mat.metadata["run_url"].value == TEST_RUN_URL

    # Check evaluations map to the asset the test targets and report pass status.
    assert all(evaluation.passed for evaluation in checks)
    customers_checks = [
        evaluation for evaluation in checks if evaluation.asset_key == AssetKey(["customers"])
    ]
    assert {evaluation.check_name for evaluation in customers_checks} == {
        "not_null_customers_customer_id",
        "unique_customers_customer_id",
    }


def test_runs_triggered_by_dagster(
    init_load_context: None,
    instance: DagsterInstance,
    sensor_runs_triggered_by_dagster_api_mocks: responses.RequestsMock,
    capsys: pytest.CaptureFixture,
) -> None:
    """Test the case where runs were triggered by Dagster."""
    result, _ = build_and_invoke_sensor(
        instance=instance,
    )
    assert len(result.asset_events) == 0

    captured = capsys.readouterr()
    assert re.search(
        r"dagster - INFO - Run (?s:.)+ was triggered by Dagster. Continuing.", captured.err
    )


def test_runs_triggered_by_stale_dagster_job(
    init_load_context: None,
    instance: DagsterInstance,
    sensor_runs_triggered_by_stale_dagster_job_api_mocks: responses.RequestsMock,
    capsys: pytest.CaptureFixture,
) -> None:
    """Test that runs from a stale adhoc job (old naming convention) are still filtered out."""
    result, _ = build_and_invoke_sensor(
        instance=instance,
    )
    assert len(result.asset_events) == 0

    captured = capsys.readouterr()
    assert re.search(
        r"dagster - INFO - Run (?s:.)+ was triggered by Dagster. Continuing.", captured.err
    )


def test_no_runs(
    init_load_context: None,
    instance: DagsterInstance,
    sensor_no_runs_api_mocks: responses.RequestsMock,
) -> None:
    """Test the case with no runs."""
    result, _ = build_and_invoke_sensor(
        instance=instance,
    )
    assert len(result.asset_events) == 0


_CALLCOUNT = [0]


def _create_datetime_mocker(iter_times: list[datetime]):
    def _mock_get_current_datetime() -> datetime:
        the_time = iter_times[_CALLCOUNT[0]]
        _CALLCOUNT[0] += 1
        return the_time

    return _mock_get_current_datetime


def test_cursor(
    init_load_context: None, instance: DagsterInstance, all_api_mocks: responses.RequestsMock
) -> None:
    """Test the case with no runs."""
    with freeze_time(datetime(2021, 1, 1, tzinfo=timezone.utc)):
        # First, run through a full successful iteration of the sensor.
        # Expect time to move forward, and offset to be 0, since we completed iteration of all runs.
        # Then, run through a partial iteration of the sensor. We mock get_current_datetime to return a time
        # after timeout passes iteration start after the first call, meaning we should pause iteration.
        repo_def = fully_loaded_repo_from_dbt_cloud_workspace()
        sensor = next(iter(repo_def.sensor_defs))
        context = build_sensor_context(repository_def=repo_def, instance=instance)
        result = sensor(context)
        assert isinstance(result, SensorResult)
        assert context.cursor
        new_cursor = deserialize_value(context.cursor, DbtCloudPollingSensorCursor)
        assert (
            new_cursor.finished_at_lower_bound
            == datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp()
        )
        assert new_cursor.finished_at_upper_bound is None
        assert new_cursor.offset == 0

    # Now, we expect that we will not have completed iteration before we need to pause evaluation.
    datetimes = [
        datetime(2021, 2, 1, tzinfo=timezone.utc),  # set initial time
        datetime(2021, 2, 1, 0, 0, 30, tzinfo=timezone.utc),  # initial iteration time
        datetime(
            2022, 2, 2, tzinfo=timezone.utc
        ),  # second iteration time, at which iteration should be paused
    ]
    with patch(
        "dagster._time._mockable_get_current_datetime", wraps=_create_datetime_mocker(datetimes)
    ):
        result = sensor(context)
        assert isinstance(result, SensorResult)
        new_cursor = deserialize_value(context.cursor, DbtCloudPollingSensorCursor)
        # We didn't advance to the next effective timestamp, since we didn't complete iteration
        assert (
            new_cursor.finished_at_lower_bound
            == datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp()
        )
        # We have not yet moved forward
        assert (
            new_cursor.finished_at_upper_bound
            == datetime(2021, 2, 1, tzinfo=timezone.utc).timestamp()
        )
        assert new_cursor.offset == 1

        _CALLCOUNT[0] = 0
        # We weren't able to complete iteration, so we should pause iteration again
        result = sensor(context)
        assert isinstance(result, SensorResult)
        new_cursor = deserialize_value(context.cursor, DbtCloudPollingSensorCursor)
        assert (
            new_cursor.finished_at_lower_bound
            == datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp()
        )
        assert (
            new_cursor.finished_at_upper_bound
            == datetime(2021, 2, 1, tzinfo=timezone.utc).timestamp()
        )
        assert new_cursor.offset == 2

        _CALLCOUNT[0] = 0
        # For the last iteration, the batch result must be None
        all_api_mocks.replace(
            method_or_response=responses.GET,
            url=f"{TEST_REST_API_BASE_URL}/runs",
            json=SAMPLE_EMPTY_BATCH_LIST_RUNS_RESPONSE,
        )

        # Now it should finish iteration.
        result = sensor(context)
        assert isinstance(result, SensorResult)
        new_cursor = deserialize_value(context.cursor, DbtCloudPollingSensorCursor)
        assert (
            new_cursor.finished_at_lower_bound
            == datetime(2021, 2, 1, tzinfo=timezone.utc).timestamp()
        )
        assert new_cursor.finished_at_upper_bound is None
        assert new_cursor.offset == 0


def test_run_with_no_events_does_not_end_window(
    init_load_context: None, instance: DagsterInstance, all_api_mocks: responses.RequestsMock
) -> None:
    first_run = get_sample_run_data(
        run_status=int(DbtCloudJobRunStatusType.SUCCESS), job_id=TEST_ANOTHER_JOB_ID
    )
    second_run = {**first_run, "id": TEST_RUN_ID + 1}
    second_run_results_url = (
        f"{TEST_REST_API_BASE_URL}/runs/{second_run['id']}/artifacts/run_results.json"
    )
    all_api_mocks.replace(
        method_or_response=responses.GET,
        url=f"{TEST_REST_API_BASE_URL}/runs",
        json=get_sample_list_runs_sample(data=[first_run, second_run], count=2, total_count=2),
    )
    all_api_mocks.add(
        method=responses.GET,
        url=f"{TEST_REST_API_BASE_URL}/runs/{second_run['id']}/artifacts",
        json=SAMPLE_LIST_RUN_ARTIFACTS,
    )
    all_api_mocks.add(
        method=responses.GET, url=second_run_results_url, json=get_sample_run_results_json()
    )

    to_default_asset_events = DbtCloudJobRunResults.to_default_asset_events
    call_count = itertools.count()

    def first_run_yields_nothing(self, *args, **kwargs):
        if next(call_count) == 0:
            return iter(())
        return to_default_asset_events(self, *args, **kwargs)

    now = datetime(2021, 2, 1, tzinfo=timezone.utc)
    with (
        freeze_time(now),
        patch.object(DbtCloudJobRunResults, "to_default_asset_events", first_run_yields_nothing),
    ):
        result, context = build_and_invoke_sensor(instance=instance)

    # The second run's events still come through, and both runs were consumed.
    mats = [event for event in result.asset_events if isinstance(event, AssetMaterialization)]
    checks = [event for event in result.asset_events if isinstance(event, AssetCheckEvaluation)]
    assert len(mats) == 8
    assert len(checks) == 20
    assert any(call.request.url == second_run_results_url for call in all_api_mocks.calls)
    cursor = deserialize_value(check.not_none(context.cursor), DbtCloudPollingSensorCursor)
    assert cursor.finished_at_lower_bound == now.timestamp()
    assert cursor.finished_at_upper_bound is None
    assert cursor.offset == 0


def test_check_evaluation_filtering(
    init_load_context: None,
    instance: DagsterInstance,
    all_api_mocks: responses.RequestsMock,
    workspace: DbtCloudWorkspace,
) -> None:
    run_results = copy.deepcopy(get_sample_run_results_json())
    skipped_test = next(
        result for result in run_results["results"] if result["unique_id"].startswith("test.")
    )
    skipped_test["status"] = "skipped"
    all_api_mocks.replace(
        method_or_response=responses.GET,
        url=f"{TEST_REST_API_BASE_URL}/runs/{TEST_RUN_ID}/artifacts/run_results.json",
        json=run_results,
    )

    # Skipped dbt tests are dropped, as in the dbt Core path.
    result, _ = build_and_invoke_sensor(instance=instance)
    checks = [event for event in result.asset_events if isinstance(event, AssetCheckEvaluation)]
    assert len(checks) == 19
    assert skipped_test["unique_id"] not in {c.metadata["unique_id"].value for c in checks}

    # A code location that defines no checks gets only materializations.
    sensor = build_dbt_cloud_polling_sensor(workspace=workspace)
    context = build_sensor_context(
        repository_def=fully_loaded_repo_from_dbt_cloud_workspace(include_checks=False),
        instance=instance,
    )
    result = sensor(context)
    assert isinstance(result, SensorResult)
    assert result.asset_events
    assert all(isinstance(event, AssetMaterialization) for event in result.asset_events)


def test_asset_key_outside_asset_graph(
    init_load_context: None,
    instance: DagsterInstance,
    all_api_mocks: responses.RequestsMock,
    workspace: DbtCloudWorkspace,
) -> None:
    outside_key = AssetKey(["other_location", "customers"])

    class OutsideKeyTranslator(DagsterDbtTranslator):
        def get_asset_key(self, dbt_resource_props):
            if dbt_resource_props["unique_id"] == "model.jaffle_shop.customers":
                return outside_key
            return super().get_asset_key(dbt_resource_props)

    sensor = build_dbt_cloud_polling_sensor(
        workspace=workspace, dagster_dbt_translator=OutsideKeyTranslator()
    )
    context = build_sensor_context(
        repository_def=fully_loaded_repo_from_dbt_cloud_workspace(), instance=instance
    )
    result = sensor(context)

    assert isinstance(result, SensorResult)
    mats = [event for event in result.asset_events if isinstance(event, AssetMaterialization)]
    assert len(mats) == 7
    # The outside model's materialization and its check evaluations are both dropped.
    assert all(event.asset_key != outside_key for event in result.asset_events)
