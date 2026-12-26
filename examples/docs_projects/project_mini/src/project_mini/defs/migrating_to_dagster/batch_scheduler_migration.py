# start_setup
import csv
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import dagster as dg

# Replaces the calendar object that the legacy scheduler applied to the job.
NON_PROCESSING_DATES = {"2026-01-01", "2026-12-25"}

daily_partitions = dg.DailyPartitionsDefinition(
    start_date="2026-01-01", timezone="America/New_York"
)


def batch_dir() -> Path:
    return Path(os.getenv("BATCH_DIR", "/tmp/batch_migration"))


def landing_file(batch_date: str) -> Path:
    return batch_dir() / "landing" / f"orders_{batch_date}.csv"


def done_flag(batch_date: str) -> Path:
    return batch_dir() / "landing" / f"orders_{batch_date}.done"


def connect() -> sqlite3.Connection:
    batch_dir().mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(batch_dir() / "warehouse.db")
    conn.execute("CREATE TABLE IF NOT EXISTS orders (batch_date TEXT, order_id TEXT, amount REAL)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS order_totals (batch_date TEXT, orders INTEGER, total REAL)"
    )
    return conn


# end_setup


# start_assets
@dg.asset(partitions_def=daily_partitions, group_name="batch_migration")
def batch_orders(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    """Load one day's order file."""
    batch_date = context.partition_key
    with landing_file(batch_date).open() as f:
        rows = [(batch_date, row["order_id"], float(row["amount"])) for row in csv.DictReader(f)]

    # Replace the date in one transaction, so a rerun can't duplicate rows.
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM orders WHERE batch_date = ?", (batch_date,))
        conn.executemany("INSERT INTO orders VALUES (?, ?, ?)", rows)

    return dg.MaterializeResult(metadata={"row_count": len(rows)})


@dg.asset(partitions_def=daily_partitions, deps=[batch_orders], group_name="batch_migration")
def batch_order_totals(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    """Total the same day's orders."""
    batch_date = context.partition_key
    with closing(connect()) as conn, conn:
        count, total = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM orders WHERE batch_date = ?",
            (batch_date,),
        ).fetchone()
        conn.execute("DELETE FROM order_totals WHERE batch_date = ?", (batch_date,))
        conn.execute("INSERT INTO order_totals VALUES (?, ?, ?)", (batch_date, count, total))

    return dg.MaterializeResult(metadata={"order_count": count, "total": total})


# end_assets

# start_automation
batch_orders_job = dg.define_asset_job(
    "batch_orders_job", selection=[batch_orders, batch_order_totals]
)


@dg.schedule(
    cron_schedule="0 2 * * *",
    execution_timezone="America/New_York",
    job=batch_orders_job,
)
def batch_orders_schedule(
    context: dg.ScheduleEvaluationContext,
) -> dg.RunRequest | dg.SkipReason:
    """At 02:00, process the previous day unless the calendar excludes it."""
    ended_dates = daily_partitions.get_partition_keys(current_time=context.scheduled_execution_time)
    if not ended_dates:
        return dg.SkipReason("No partition has ended yet")
    batch_date = ended_dates[-1]
    if batch_date in NON_PROCESSING_DATES:
        return dg.SkipReason(f"{batch_date} is not a processing date")
    return dg.RunRequest(partition_key=batch_date)


@dg.sensor(job=batch_orders_job, minimum_interval_seconds=60)
def batch_orders_file_sensor(
    context: dg.SensorEvaluationContext,
) -> Iterator[dg.RunRequest | dg.SkipReason]:
    """Alternative to the schedule: run each date once, when its file is complete."""
    # The upstream system writes the flag last, so a half-written file is never loaded.
    ready = [
        date
        for date in daily_partitions.get_partition_keys()[-7:]
        if date not in NON_PROCESSING_DATES and done_flag(date).exists()
    ]
    if not ready:
        yield dg.SkipReason("No completed files for processing dates in the last 7 days")
    for batch_date in ready:
        yield dg.RunRequest(run_key=batch_date, partition_key=batch_date)


# end_automation
