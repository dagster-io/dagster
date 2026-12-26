import importlib

import dagster as dg

snippet = importlib.import_module(
    "docs_snippets.guides.test.data-quality-checks.orders"
)


def _checks():
    return [
        snippet.customer_id_not_null,
        snippet.order_id_unique,
        snippet.expected_schema,
        snippet.minimum_row_count,
        snippet.order_total_matches,
    ]


def _materialize(instance, ops_config=None):
    result = dg.materialize(
        [snippet.orders, *_checks()],
        instance=instance,
        run_config={"ops": ops_config or {}},
    )
    assert result.success
    return _by_name(result)


def _by_name(result):
    return {e.check_name: e for e in result.get_asset_check_evaluations()}


def _metadata(evaluation):
    values = {key: value.value for key, value in evaluation.metadata.items()}
    if "sample_rows" in evaluation.metadata:
        values["sample_rows"] = [
            record.data for record in evaluation.metadata["sample_rows"].records
        ]
    return values


BAD_DATA = {"orders": {"config": {"use_bad_data": True}}}


def test_good_data_passes_every_check():
    with dg.DagsterInstance.ephemeral() as instance:
        evaluations = _materialize(instance)

    assert {name: e.passed for name, e in evaluations.items()} == {
        "customer_id_not_null": True,
        "order_id_unique": True,
        "expected_schema": True,
        "minimum_row_count": True,
        "order_total_matches": True,
    }
    assert _metadata(evaluations["minimum_row_count"]) == {
        "row_count": 5,
        "min_rows": 5,
    }
    assert _metadata(evaluations["customer_id_not_null"])["sample_rows"] == []


def test_bad_data_fails_every_check():
    with dg.DagsterInstance.ephemeral() as instance:
        evaluations = _materialize(instance, BAD_DATA)

    error, warn = dg.AssetCheckSeverity.ERROR, dg.AssetCheckSeverity.WARN
    assert {name: (e.passed, e.severity) for name, e in evaluations.items()} == {
        "customer_id_not_null": (False, error),
        "order_id_unique": (False, error),
        "expected_schema": (False, error),
        "minimum_row_count": (False, warn),
        "order_total_matches": (False, error),
    }

    missing_customer = {
        "order_id": "1002",
        "customer_id": "null",
        "quantity": "1.0",
        "unit_price": "15.0",
        "order_total": "15.0",
    }
    assert _metadata(evaluations["customer_id_not_null"]) == {
        "failing_rows": 1,
        "null_fraction": 0.25,
        "max_null_fraction": 0.0,
        "sample_rows": [missing_customer],
    }

    duplicates = _metadata(evaluations["order_id_unique"])
    assert duplicates["failing_rows"] == 2
    assert [row["order_id"] for row in duplicates["sample_rows"]] == ["1002", "1002"]

    assert _metadata(evaluations["expected_schema"]) == {
        "missing_columns": [],
        "unexpected_columns": [],
        "wrong_types": {"quantity": {"expected": "integer", "actual": "floating"}},
    }
    assert _metadata(evaluations["minimum_row_count"]) == {
        "row_count": 4,
        "min_rows": 5,
    }
    assert _metadata(evaluations["order_total_matches"]) == {
        "failing_rows": 1,
        "tolerance": 0.01,
        "sample_rows": [
            {
                "order_id": "1004",
                "customer_id": "C-1",
                "quantity": "1.0",
                "unit_price": "30.0",
                "order_total": "25.0",
                "expected_total": "30.0",
            }
        ],
    }


def test_thresholds_are_configurable():
    with dg.DagsterInstance.ephemeral() as instance:
        evaluations = _materialize(
            instance,
            {
                **BAD_DATA,
                "orders_customer_id_not_null": {"config": {"max_null_fraction": 0.3}},
                "orders_order_id_unique": {"config": {"max_duplicate_rows": 2}},
                "orders_minimum_row_count": {"config": {"min_rows": 4}},
                "orders_order_total_matches": {"config": {"tolerance": 5.0}},
            },
        )

    assert {name for name, e in evaluations.items() if not e.passed} == {
        "expected_schema"
    }


def test_checks_job_runs_without_materializing():
    defs = dg.Definitions(
        assets=[snippet.orders],
        asset_checks=_checks(),
        jobs=[snippet.orders_quality_checks],
    )
    with dg.DagsterInstance.ephemeral() as instance:
        _materialize(instance, BAD_DATA)
        result = defs.resolve_job_def("orders_quality_checks").execute_in_process(
            instance=instance
        )

    assert result.success
    assert result.get_asset_materialization_events() == []
    evaluations = _by_name(result)
    assert len(evaluations) == 5
    assert not any(e.passed for e in evaluations.values())
