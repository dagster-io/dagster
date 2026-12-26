import importlib
import sqlite3
from contextlib import closing
from unittest import mock

import pytest

import dagster as dg

SNIPPETS = "docs_snippets.guides.test.validate-data-before-dashboards"
orders_pipeline = importlib.import_module(f"{SNIPPETS}.orders_pipeline")
automated_daily_revenue = importlib.import_module(f"{SNIPPETS}.automated_daily_revenue")
publish_schedule = importlib.import_module(f"{SNIPPETS}.publish_schedule")
refresh_dashboard = importlib.import_module(f"{SNIPPETS}.refresh_dashboard")

PIPELINE_DEFS = dg.load_definitions_from_module(orders_pipeline)
DAILY_REVENUE = dg.AssetKey("daily_revenue")
DASHBOARD_CLIENT = refresh_dashboard.DashboardClient(base_url="https://bi.example.com")
CORRECTED_REVENUE = [("2026-01-05", 4, 555.5)]


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(orders_pipeline, "DB_PATH", tmp_path / "orders.db")


@pytest.fixture
def instance():
    with dg.instance_for_test() as instance:
        yield instance


@pytest.fixture
def refresh_request():
    with mock.patch("requests.post") as post:
        yield post


def run_job(instance, batch):
    defs = dg.Definitions.merge(
        PIPELINE_DEFS,
        dg.Definitions(
            assets=[refresh_dashboard.revenue_dashboard],
            schedules=[publish_schedule.publish_schedule],
            resources={"dashboard_client": DASHBOARD_CLIENT},
        ),
    )
    return defs.resolve_job_def("publish_daily_revenue").execute_in_process(
        instance=instance,
        run_config={"ops": {"raw_orders": {"config": {"batch": batch}}}},
        raise_on_error=False,
    )


def run_pipeline(instance, batch, selection=None):
    return dg.materialize(
        [*PIPELINE_DEFS.assets, *PIPELINE_DEFS.asset_checks],
        instance=instance,
        selection=selection,
        run_config={"ops": {"raw_orders": {"config": {"batch": batch}}}}
        if selection is None
        else None,
        raise_on_error=False,
    )


def materialized(result):
    return {
        event.asset_key.to_user_string()
        for event in result.get_asset_materialization_events()
    }


def checks(result):
    return {
        evaluation.check_name: (evaluation.passed, evaluation.severity)
        for evaluation in result.get_asset_check_evaluations()
    }


def read_table(name):
    with closing(sqlite3.connect(orders_pipeline.DB_PATH)) as conn:
        return conn.execute(f"SELECT * FROM {name}").fetchall()


def test_bad_data_blocks_then_remediated_data_publishes(instance):
    blocked = run_pipeline(instance, "original")

    assert not blocked.success
    assert materialized(blocked) == {"raw_orders", "curated_orders"}
    assert checks(blocked)["amounts_are_valid"] == (
        False,
        dg.AssetCheckSeverity.ERROR,
    )
    assert instance.get_latest_materialization_event(DAILY_REVENUE) is None
    # The checked table was already written when its check failed
    assert (1004, "2026-01-05", "US", -310.0) in read_table("curated_orders")
    with pytest.raises(sqlite3.OperationalError, match="no such table"):
        read_table("daily_revenue")

    remediated = run_pipeline(instance, "corrected")

    assert remediated.success
    assert "daily_revenue" in materialized(remediated)
    assert checks(remediated) == {
        "amounts_are_valid": (True, dg.AssetCheckSeverity.ERROR),
        "region_is_populated": (False, dg.AssetCheckSeverity.WARN),
    }
    assert read_table("daily_revenue") == CORRECTED_REVENUE


def test_blocked_run_keeps_last_published_table(instance):
    assert run_pipeline(instance, "corrected").success
    assert not run_pipeline(instance, "original").success
    assert read_table("daily_revenue") == CORRECTED_REVENUE


def test_separate_run_is_not_blocked(instance):
    assert not run_pipeline(instance, "original").success

    result = run_pipeline(instance, "original", selection="daily_revenue")

    assert result.success
    assert read_table("daily_revenue") == [("2026-01-05", 4, -64.5)]


@pytest.mark.parametrize("amount", ["N/A", "$310.00", "", None, "-1"])
def test_invalid_amount_blocks(instance, monkeypatch, amount):
    order = (1005, "2026-01-05", "US", amount)
    monkeypatch.setitem(orders_pipeline.ORDER_BATCHES, "corrected", [order])

    result = run_pipeline(instance, "corrected")

    assert not result.success
    assert not checks(result)["amounts_are_valid"][0]
    assert "daily_revenue" not in materialized(result)


@pytest.mark.parametrize("region", ["", "  ", None])
def test_missing_region_warns(instance, monkeypatch, region):
    order = (1005, "2026-01-05", region, "10")
    monkeypatch.setitem(orders_pipeline.ORDER_BATCHES, "corrected", [order])

    result = run_pipeline(instance, "corrected")

    assert result.success
    assert not checks(result)["region_is_populated"][0]


def test_job_includes_checks(instance):
    defs = dg.Definitions.merge(
        PIPELINE_DEFS,
        dg.Definitions(schedules=[publish_schedule.publish_schedule]),
    )
    result = defs.resolve_job_def("publish_daily_revenue").execute_in_process(
        instance=instance, raise_on_error=False
    )

    assert not result.success
    assert "daily_revenue" not in materialized(result)


def test_dashboard_refresh_follows_publication(instance, refresh_request):
    assert not run_job(instance, "original").success
    refresh_request.assert_not_called()

    assert run_job(instance, "corrected").success
    refresh_request.assert_called_once_with(
        "https://bi.example.com/dashboards/revenue/refresh"
    )


@pytest.mark.parametrize(
    ("blocking", "severity", "downstream_runs"),
    [
        (True, dg.AssetCheckSeverity.ERROR, False),
        (True, dg.AssetCheckSeverity.WARN, True),
        (False, dg.AssetCheckSeverity.ERROR, True),
        (False, dg.AssetCheckSeverity.WARN, True),
    ],
)
def test_blocking_requires_error_severity(blocking, severity, downstream_runs):
    @dg.asset
    def upstream(): ...

    @dg.asset_check(asset=upstream, blocking=blocking)
    def failing_check():
        return dg.AssetCheckResult(passed=False, severity=severity)

    @dg.asset(deps=[upstream])
    def downstream(): ...

    result = dg.materialize([upstream, failing_check, downstream], raise_on_error=False)

    assert result.success is downstream_runs
    assert ("downstream" in materialized(result)) is downstream_runs


@pytest.mark.parametrize("blocking", [True, False])
def test_check_exception(blocking):
    @dg.asset
    def upstream(): ...

    @dg.asset_check(asset=upstream, blocking=blocking)
    def broken_check() -> dg.AssetCheckResult:
        raise Exception("warehouse unreachable")

    @dg.asset(deps=[upstream])
    def downstream(): ...

    result = dg.materialize([upstream, broken_check, downstream], raise_on_error=False)

    assert not result.success
    assert ("downstream" in materialized(result)) is not blocking


@pytest.mark.parametrize("severity", list(dg.AssetCheckSeverity))
@pytest.mark.parametrize("wait_for_checks", [True, False])
def test_automation_condition_check_status(instance, severity, wait_for_checks):
    condition = (
        automated_daily_revenue.publish_condition
        if wait_for_checks
        else dg.AutomationCondition.eager()
    )

    @dg.asset
    def upstream(): ...

    @dg.asset_check(asset=upstream, blocking=True)
    def upstream_check(context: dg.AssetCheckExecutionContext):
        return dg.AssetCheckResult(
            passed="passed" in context.run.tags, severity=severity
        )

    @dg.asset(deps=[upstream], automation_condition=condition)
    def downstream(): ...

    defs = dg.Definitions(assets=[upstream, downstream], asset_checks=[upstream_check])
    result = dg.evaluate_automation_conditions(defs, instance)

    dg.materialize([upstream, upstream_check], instance=instance, raise_on_error=False)
    result = dg.evaluate_automation_conditions(defs, instance, cursor=result.cursor)
    assert result.total_requested == (0 if wait_for_checks else 1)

    if wait_for_checks:
        dg.materialize(
            [upstream, upstream_check], instance=instance, tags={"passed": "true"}
        )
        result = dg.evaluate_automation_conditions(defs, instance, cursor=result.cursor)
        assert result.total_requested == 1
