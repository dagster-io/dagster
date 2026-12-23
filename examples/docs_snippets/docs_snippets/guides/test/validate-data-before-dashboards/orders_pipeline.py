import sqlite3
from contextlib import closing
from pathlib import Path

import dagster as dg

DB_PATH = Path(__file__).with_name("orders.db")

# (order_id, order_date, region, amount)
GOOD_ORDERS = [
    (1001, "2026-01-05", " us ", "120.00"),
    (1002, "2026-01-05", "EU", "80.50"),
]
MISSING_REGION = (1003, "2026-01-05", "", "45.00")

ORDER_BATCHES = {
    # Order 1004 arrives with the wrong sign
    "original": [*GOOD_ORDERS, MISSING_REGION, (1004, "2026-01-05", "US", "-310.00")],
    "corrected": [*GOOD_ORDERS, MISSING_REGION, (1004, "2026-01-05", "US", "310.00")],
}


def replace_table(name: str, columns: str, query: str) -> None:
    """Replace a table in one transaction, so readers never see a partial result."""
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("BEGIN")
        conn.execute(f"DROP TABLE IF EXISTS {name}")
        conn.execute(f"CREATE TABLE {name} ({columns})")
        conn.execute(f"INSERT INTO {name} {query}")


def find_order_ids(condition: str) -> list[int]:
    with closing(sqlite3.connect(DB_PATH)) as conn:
        rows = conn.execute(f"SELECT order_id FROM curated_orders WHERE {condition}")
        return [order_id for (order_id,) in rows]


class RawOrdersConfig(dg.Config):
    batch: str = "original"


@dg.asset
def raw_orders(config: RawOrdersConfig) -> None:
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("DROP TABLE IF EXISTS raw_orders")
        conn.execute(
            "CREATE TABLE raw_orders (order_id INTEGER, order_date TEXT, region TEXT, amount TEXT)"
        )
        conn.executemany(
            "INSERT INTO raw_orders VALUES (?, ?, ?, ?)", ORDER_BATCHES[config.batch]
        )


@dg.asset(deps=[raw_orders])
def curated_orders() -> None:
    # SQLite converts amounts to REAL on insert and leaves values it can't convert as text
    replace_table(
        "curated_orders",
        "order_id INTEGER, order_date TEXT, region TEXT, amount REAL",
        """
        SELECT order_id, order_date, UPPER(TRIM(region)), amount
        FROM raw_orders
        """,
    )


# highlight-start
@dg.asset_check(asset=curated_orders, blocking=True)
def amounts_are_valid() -> dg.AssetCheckResult:
    order_ids = find_order_ids("typeof(amount) <> 'real' OR amount < 0")
    return dg.AssetCheckResult(
        passed=not order_ids,
        metadata={"failing_order_ids": order_ids},
    )


# highlight-end


@dg.asset_check(asset=curated_orders)
def region_is_populated() -> dg.AssetCheckResult:
    order_ids = find_order_ids("region IS NULL OR region = ''")
    return dg.AssetCheckResult(
        passed=not order_ids,
        severity=dg.AssetCheckSeverity.WARN,
        metadata={"failing_order_ids": order_ids},
    )


# The only table the dashboard reads
@dg.asset(deps=[curated_orders])
def daily_revenue() -> None:
    replace_table(
        "daily_revenue",
        "order_date TEXT, orders INTEGER, revenue REAL",
        """
        SELECT order_date, COUNT(*), SUM(amount)
        FROM curated_orders
        GROUP BY order_date
        """,
    )
