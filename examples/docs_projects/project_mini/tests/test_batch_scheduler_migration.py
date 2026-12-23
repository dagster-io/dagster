import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

import dagster as dg
import pytest
from dagster._core.test_utils import freeze_time
from project_mini.defs.migrating_to_dagster.batch_scheduler_migration import (  # ty: ignore[unresolved-import]
    batch_order_totals,
    batch_orders,
    batch_orders_file_sensor,
    batch_orders_job,
    batch_orders_schedule,
    done_flag,
    landing_file,
)

BATCH_DATE = "2026-01-05"


@pytest.fixture
def batch_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("BATCH_DIR", str(tmp_path))
    (tmp_path / "landing").mkdir()
    return tmp_path


def write_orders(batch_date: str, *amounts: float) -> None:
    lines = [f"{i},{amount}" for i, amount in enumerate(amounts)]
    landing_file(batch_date).write_text("\n".join(["order_id,amount", *lines]) + "\n")


def run_date(batch_date: str) -> None:
    defs = dg.Definitions(
        assets=[batch_orders, batch_order_totals],
        jobs=[batch_orders_job],
    )
    job = defs.resolve_job_def("batch_orders_job")
    assert job.execute_in_process(partition_key=batch_date).success


def query(batch_dir, sql: str) -> list[tuple]:
    conn = sqlite3.connect(batch_dir / "warehouse.db")
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def test_rerun_replaces_only_the_requested_date(batch_dir):
    write_orders("2026-01-04", 5)
    write_orders(BATCH_DATE, 10, 20)
    run_date("2026-01-04")
    run_date(BATCH_DATE)
    run_date(BATCH_DATE)
    totals = "SELECT * FROM order_totals ORDER BY batch_date"
    assert query(batch_dir, totals) == [("2026-01-04", 1, 5.0), (BATCH_DATE, 2, 30.0)]
    assert query(batch_dir, "SELECT COUNT(*) FROM orders") == [(3,)]

    write_orders(BATCH_DATE, 10, 20, 30)
    run_date(BATCH_DATE)
    assert query(batch_dir, totals) == [("2026-01-04", 1, 5.0), (BATCH_DATE, 3, 60.0)]


@pytest.mark.parametrize(
    ("tick", "expected"),
    [
        (datetime(2026, 1, 6, 2), BATCH_DATE),
        (datetime(2026, 1, 2, 2), None),
        # No partition has ended yet.
        (datetime(2026, 1, 1, 2), None),
    ],
)
def test_schedule_applies_calendar_to_batch_date(tick, expected):
    context = dg.build_schedule_context(
        scheduled_execution_time=tick.replace(tzinfo=ZoneInfo("America/New_York"))
    )
    result = batch_orders_schedule(context)
    if expected is None:
        assert isinstance(result, dg.SkipReason)
    else:
        assert isinstance(result, dg.RunRequest)
        assert result.partition_key == expected


def evaluate_sensor() -> list[dg.RunRequest | dg.SkipReason]:
    with freeze_time(datetime(2026, 1, 6, 12, tzinfo=ZoneInfo("America/New_York"))):
        return list(batch_orders_file_sensor(dg.build_sensor_context()))


def test_sensor_waits_for_done_flag(batch_dir):
    write_orders(BATCH_DATE, 1)
    assert [type(r) for r in evaluate_sensor()] == [dg.SkipReason]

    done_flag(BATCH_DATE).touch()
    assert [(r.run_key, r.partition_key) for r in evaluate_sensor()] == [(BATCH_DATE, BATCH_DATE)]


def test_sensor_applies_calendar(batch_dir):
    for batch_date in ("2026-01-01", "2026-01-02"):
        write_orders(batch_date, 1)
        done_flag(batch_date).touch()
    assert [r.partition_key for r in evaluate_sensor()] == ["2026-01-02"]
