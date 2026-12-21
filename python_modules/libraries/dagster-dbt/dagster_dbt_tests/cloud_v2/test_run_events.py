import copy

import responses
from dagster import AssetCheckEvaluation, AssetCheckSeverity, AssetMaterialization
from dagster_dbt.cloud_v2.resources import DbtCloudWorkspace
from dagster_dbt.cloud_v2.run_handler import DbtCloudJobRunResults

from dagster_dbt_tests.cloud_v2.conftest import (
    FAILED_TEST_UNIQUE_ID,
    TEST_RUN_URL,
    get_sample_run_results_json,
    get_sample_run_results_json_with_skips,
)


def test_default_asset_events_from_run_results(
    workspace: DbtCloudWorkspace, fetch_workspace_data_api_mocks: responses.RequestsMock
):
    run_results = DbtCloudJobRunResults.from_run_results_json(
        run_results_json=get_sample_run_results_json()
    )

    events = [
        event
        for event in run_results.to_default_asset_events(
            client=workspace.get_client(), manifest=workspace.get_or_fetch_workspace_data().manifest
        )
    ]

    asset_materializations = [event for event in events if isinstance(event, AssetMaterialization)]
    asset_check_evaluations = [event for event in events if isinstance(event, AssetCheckEvaluation)]

    # 8 asset materializations
    assert len(asset_materializations) == 8
    # 20 asset check evaluations
    assert len(asset_check_evaluations) == 20

    # Sanity check
    first_mat = next(mat for mat in sorted(asset_materializations))
    assert first_mat.asset_key.path == ["customers"]
    assert first_mat.metadata["run_url"].value == TEST_RUN_URL

    first_check_eval = next(check_eval for check_eval in sorted(asset_check_evaluations))
    assert first_check_eval.check_name == "not_null_customers_customer_id"
    assert first_check_eval.asset_key.path == ["customers"]
    # dbt Core includes the `failures` count, which we surface as metadata.
    assert "dagster_dbt/failed_row_count" in first_check_eval.metadata


def test_default_asset_events_from_run_results_missing_failures_key(
    workspace: DbtCloudWorkspace, fetch_workspace_data_api_mocks: responses.RequestsMock
):
    run_results_json = copy.deepcopy(dict(get_sample_run_results_json()))
    for result in run_results_json["results"]:
        result.pop("failures", None)

    run_results = DbtCloudJobRunResults.from_run_results_json(run_results_json=run_results_json)

    events = list(
        run_results.to_default_asset_events(
            client=workspace.get_client(),
            manifest=workspace.get_or_fetch_workspace_data().manifest,
        )
    )

    asset_materializations = [event for event in events if isinstance(event, AssetMaterialization)]
    asset_check_evaluations = [event for event in events if isinstance(event, AssetCheckEvaluation)]

    assert len(asset_materializations) == 8
    assert len(asset_check_evaluations) == 20

    # Without a `failures` count, we should not attach failed row count metadata.
    for check_eval in asset_check_evaluations:
        assert "dagster_dbt/failed_row_count" not in check_eval.metadata


def test_default_asset_events_from_run_results_seed_missing_materialized_config(
    workspace: DbtCloudWorkspace, fetch_workspace_data_api_mocks: responses.RequestsMock
):
    # dbt Fusion omits `config.materialized` for seeds. Reading it unconditionally used to
    # raise out of the generator and abort translation for every remaining node in the run.
    manifest = copy.deepcopy(dict(workspace.get_or_fetch_workspace_data().manifest))
    seed_unique_ids = [
        unique_id
        for unique_id, props in manifest["nodes"].items()
        if props["resource_type"] == "seed"
    ]
    assert seed_unique_ids
    for unique_id in seed_unique_ids:
        manifest["nodes"][unique_id]["config"].pop("materialized")

    run_results = DbtCloudJobRunResults.from_run_results_json(
        run_results_json=get_sample_run_results_json()
    )

    events = list(
        run_results.to_default_asset_events(client=workspace.get_client(), manifest=manifest)
    )

    asset_materializations = [event for event in events if isinstance(event, AssetMaterialization)]
    asset_check_evaluations = [event for event in events if isinstance(event, AssetCheckEvaluation)]

    # The seeds are still materialized, and so is every node after them in the run results.
    assert len(asset_materializations) == 8
    assert len(asset_check_evaluations) == 20
    materialized_keys = {mat.asset_key.path[-1] for mat in asset_materializations}
    assert {"raw_customers", "raw_orders", "raw_payments"} <= materialized_keys


def test_default_asset_events_from_run_results_noop_status(
    workspace: DbtCloudWorkspace, fetch_workspace_data_api_mocks: responses.RequestsMock
):
    """Dbt state-reuse produces `status: "no-op"` for models that were skipped
    because state said they were already up-to-date. Those models ARE materialized
    (they exist in the warehouse); we must yield materialization events for them
    so the Dagster asset graph reflects reality — otherwise the run appears to
    have "missed" every reused model.
    """
    run_results_json = copy.deepcopy(dict(get_sample_run_results_json()))

    # Flip every model result to no-op — simulate a state-reuse run where nothing
    # actually re-executed.
    for result in run_results_json["results"]:
        if not result["unique_id"].startswith("test."):
            result["status"] = "no-op"

    run_results = DbtCloudJobRunResults.from_run_results_json(run_results_json=run_results_json)

    events = list(
        run_results.to_default_asset_events(
            client=workspace.get_client(),
            manifest=workspace.get_or_fetch_workspace_data().manifest,
        )
    )

    asset_materializations = [event for event in events if isinstance(event, AssetMaterialization)]

    # Same count as the success case (8 models materialized) — no-op should be
    # treated as success-equivalent.
    assert len(asset_materializations) == 8, (
        f"Expected 8 materializations for no-op models (state reuse should be "
        f"treated as success), got {len(asset_materializations)}"
    )


def test_default_asset_events_from_run_results_skipped_nodes(
    workspace: DbtCloudWorkspace, fetch_workspace_data_api_mocks: responses.RequestsMock
):
    run_results = DbtCloudJobRunResults.from_run_results_json(
        run_results_json=get_sample_run_results_json_with_skips()
    )

    events = list(
        run_results.to_default_asset_events(
            client=workspace.get_client(),
            manifest=workspace.get_or_fetch_workspace_data().manifest,
        )
    )

    asset_materializations = [event for event in events if isinstance(event, AssetMaterialization)]
    asset_check_evaluations = [event for event in events if isinstance(event, AssetCheckEvaluation)]

    # The skipped model is not materialized, and its two skipped tests yield no check result.
    assert len(asset_materializations) == 7
    assert ["customers"] not in [mat.asset_key.path for mat in asset_materializations]
    assert len(asset_check_evaluations) == 18
    assert ["customers"] not in [
        evaluation.asset_key.path for evaluation in asset_check_evaluations
    ]
    evaluations_by_unique_id = {
        evaluation.metadata["unique_id"].value: evaluation for evaluation in asset_check_evaluations
    }

    # A real test failure is still reported as a failed ERROR check.
    failed = evaluations_by_unique_id[FAILED_TEST_UNIQUE_ID]
    assert not failed.passed
    assert failed.severity == AssetCheckSeverity.ERROR
    assert failed.metadata["dagster_dbt/failed_row_count"].value == 3
    assert all(
        evaluation.passed
        for unique_id, evaluation in evaluations_by_unique_id.items()
        if unique_id != FAILED_TEST_UNIQUE_ID
    )
