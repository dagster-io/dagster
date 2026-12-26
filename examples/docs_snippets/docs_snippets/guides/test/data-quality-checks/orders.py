# start_asset
import pandas as pd

import dagster as dg

COLUMNS = ["order_id", "customer_id", "quantity", "unit_price", "order_total"]

GOOD_ORDERS = [
    (1001, "C-1", 2, 10.0, 20.0),
    (1002, "C-2", 1, 15.0, 15.0),
    (1003, "C-3", 3, 5.0, 15.0),
    (1004, "C-1", 1, 30.0, 30.0),
    (1005, "C-4", 4, 2.5, 10.0),
]

# One missing customer, one repeated order ID, one wrong total, quantities sent as
# floats, and one row fewer than expected.
BAD_ORDERS = [
    (1001, "C-1", 2.0, 10.0, 20.0),
    (1002, None, 1.0, 15.0, 15.0),
    (1002, "C-3", 3.0, 5.0, 15.0),
    (1004, "C-1", 1.0, 30.0, 25.0),
]


class OrdersConfig(dg.Config):
    use_bad_data: bool = False


@dg.asset
def orders(config: OrdersConfig) -> pd.DataFrame:
    rows = BAD_ORDERS if config.use_bad_data else GOOD_ORDERS
    return pd.DataFrame(rows, columns=COLUMNS)


# end_asset


# start_helper
def sample_rows(rows: pd.DataFrame, limit: int = 5) -> dg.TableMetadataValue:
    """Show the first few failing rows as a table in the Dagster UI."""
    return dg.MetadataValue.table(
        records=[
            dg.TableRecord(
                {
                    column: "null" if pd.isna(value) else str(value)
                    for column, value in row.items()
                }
            )
            for row in rows.head(limit).to_dict(orient="records")
        ],
        schema=dg.TableSchema(columns=[dg.TableColumn(name) for name in rows.columns]),
    )


# end_helper


# start_null_check
class NullCheckConfig(dg.Config):
    max_null_fraction: float = 0.0


@dg.asset_check(asset=orders, description="Every order has a customer ID")
def customer_id_not_null(
    config: NullCheckConfig, orders: pd.DataFrame
) -> dg.AssetCheckResult:
    failing = orders[orders["customer_id"].isna()]
    null_fraction = len(failing) / max(len(orders), 1)
    return dg.AssetCheckResult(
        passed=null_fraction <= config.max_null_fraction,
        metadata={
            "failing_rows": len(failing),
            "null_fraction": null_fraction,
            "max_null_fraction": config.max_null_fraction,
            "sample_rows": sample_rows(failing),
        },
    )


# end_null_check


# start_unique_check
class UniqueCheckConfig(dg.Config):
    max_duplicate_rows: int = 0


@dg.asset_check(asset=orders, description="Each order ID appears once")
def order_id_unique(
    config: UniqueCheckConfig, orders: pd.DataFrame
) -> dg.AssetCheckResult:
    failing = orders[orders["order_id"].duplicated(keep=False)]
    return dg.AssetCheckResult(
        passed=len(failing) <= config.max_duplicate_rows,
        metadata={
            "failing_rows": len(failing),
            "max_duplicate_rows": config.max_duplicate_rows,
            "sample_rows": sample_rows(failing),
        },
    )


# end_unique_check


# start_schema_check
EXPECTED_SCHEMA = {
    "order_id": "integer",
    "customer_id": "string",
    "quantity": "integer",
    "unit_price": "floating",
    "order_total": "floating",
}


@dg.asset_check(asset=orders, description="Columns and types match what we expect")
def expected_schema(orders: pd.DataFrame) -> dg.AssetCheckResult:
    actual_schema = {
        column: pd.api.types.infer_dtype(orders[column], skipna=True)
        for column in orders.columns
    }
    missing = sorted(EXPECTED_SCHEMA.keys() - actual_schema.keys())
    unexpected = sorted(actual_schema.keys() - EXPECTED_SCHEMA.keys())
    wrong_types = {
        column: {"expected": expected, "actual": actual_schema[column]}
        for column, expected in EXPECTED_SCHEMA.items()
        if column in actual_schema and actual_schema[column] != expected
    }
    return dg.AssetCheckResult(
        passed=not (missing or unexpected or wrong_types),
        metadata={
            "missing_columns": missing,
            "unexpected_columns": unexpected,
            "wrong_types": wrong_types,
        },
    )


# end_schema_check


# start_row_count_check
class RowCountCheckConfig(dg.Config):
    min_rows: int = 5


@dg.asset_check(asset=orders, description="The table has at least the usual row count")
def minimum_row_count(
    config: RowCountCheckConfig, orders: pd.DataFrame
) -> dg.AssetCheckResult:
    return dg.AssetCheckResult(
        passed=len(orders) >= config.min_rows,
        severity=dg.AssetCheckSeverity.WARN,
        metadata={"row_count": len(orders), "min_rows": config.min_rows},
    )


# end_row_count_check


# start_business_rule_check
class OrderTotalCheckConfig(dg.Config):
    tolerance: float = 0.01


@dg.asset_check(asset=orders, description="Order total equals quantity x unit price")
def order_total_matches(
    config: OrderTotalCheckConfig, orders: pd.DataFrame
) -> dg.AssetCheckResult:
    expected_total = orders["quantity"] * orders["unit_price"]
    difference = (orders["order_total"] - expected_total).abs()
    # A missing value makes the difference NaN, which counts as a failure.
    failing = orders[~(difference <= config.tolerance)]
    return dg.AssetCheckResult(
        passed=failing.empty,
        metadata={
            "failing_rows": len(failing),
            "tolerance": config.tolerance,
            "sample_rows": sample_rows(failing.assign(expected_total=expected_total)),
        },
    )


# end_business_rule_check


# start_job
orders_quality_checks = dg.define_asset_job(
    "orders_quality_checks",
    selection=dg.AssetSelection.checks_for_assets(orders),
)
# end_job
