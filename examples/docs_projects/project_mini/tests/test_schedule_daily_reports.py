from datetime import UTC, datetime
from pathlib import Path

import dagster as dg
import pytest
from dagster._core.test_utils import freeze_time
from project_mini.defs.schedule_daily_reports import daily_orders  # ty: ignore[import-not-found]


@freeze_time(datetime(2026, 2, 4, 6, 5, tzinfo=UTC))
def test_daily_orders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(daily_orders, "folder", tmp_path)
    repo = dg.load_definitions_from_module(daily_orders).get_repository_def()
    context = dg.build_schedule_context(
        scheduled_execution_time=datetime(2026, 2, 4, 6, tzinfo=UTC),
        repository_def=repo,
    )
    sensor = dg.build_sensor_context(repository_def=repo)
    day = "2026-02-03"
    schedule = repo.get_schedule_def("report_schedule")
    [request] = schedule.evaluate_tick(context).run_requests
    assert request.partition_key == day
    assert daily_orders.if_ready.evaluate_tick(context).skip_message
    assert not daily_orders.on_delivery.evaluate_tick(sensor).run_requests

    source = tmp_path / f"orders-{day}.txt"
    source.write_text("A101\nA102\n")
    [ready] = daily_orders.if_ready.evaluate_tick(context).run_requests
    assert ready.partition_key == day
    [delivery] = daily_orders.on_delivery.evaluate_tick(sensor).run_requests
    assert delivery.run_key == delivery.partition_key == day

    job = repo.get_job("report")
    assert job.execute_in_process(partition_key=day).output_for_node("daily_orders") == 2
    source.write_text("A101\nA102\nA103\n\n")
    [correction] = daily_orders.on_delivery.evaluate_tick(sensor).run_requests
    assert correction.run_key == delivery.run_key
    assert job.execute_in_process(partition_key=day).output_for_node("daily_orders") == 3
