from collections.abc import Sequence
from datetime import datetime, timezone
from itertools import islice

import dagster as dg
import pytest
from dagster._core.remote_origin import RegisteredCodeLocationOrigin
from dagster._core.remote_representation.external import RemoteSchedule
from dagster._core.remote_representation.external_data import ScheduleSnap
from dagster._core.remote_representation.handle import RepositoryHandle


@dg.job
def scheduled_job():
    pass


def _execution_times(
    cron_schedule: str | Sequence[str],
    start: datetime,
    execution_timezone: str = "America/New_York",
    ascending: bool = True,
) -> list[datetime]:
    schedule_def = dg.ScheduleDefinition(
        job=scheduled_job, cron_schedule=cron_schedule, execution_timezone=execution_timezone
    )
    repository_def = dg.Definitions(schedules=[schedule_def]).get_repository_def()
    schedule = RemoteSchedule(
        ScheduleSnap.from_def(schedule_def, repository_def),
        RepositoryHandle(
            repository_name=repository_def.name,
            code_location_origin=RegisteredCodeLocationOrigin(location_name="test"),
            repository_python_origin=None,
            display_metadata={},
        ),
    )
    ticks = schedule.execution_time_iterator(start.timestamp(), ascending=ascending)
    return [tick.astimezone(timezone.utc) for tick in islice(ticks, 3)]


def _utc(hour: int, minute: int) -> datetime:
    return datetime(2026, 11, 1, hour, minute, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "cron_schedule", [["30 1 * * *", "30 * * * *"], ["30 * * * *", "30 1 * * *"]]
)
def test_composite_schedule_keeps_both_fall_back_instants(cron_schedule):
    assert _execution_times(cron_schedule, _utc(4, 45)) == [
        _utc(5, 30),
        _utc(6, 30),
        _utc(7, 30),
    ]


@pytest.mark.parametrize(
    ("ascending", "start", "expected"),
    [
        (True, _utc(4, 45), [_utc(5, 30), _utc(6, 0), _utc(6, 30)]),
        (False, _utc(7, 0), [_utc(6, 30), _utc(6, 0), _utc(5, 30)]),
    ],
)
def test_composite_schedule_merges_by_instant(ascending, start, expected):
    assert _execution_times(["0 1 * * *", "30 * * * *"], start, ascending=ascending) == expected


def test_single_hourly_schedule_keeps_both_fall_back_instants():
    assert _execution_times("30 * * * *", _utc(4, 45)) == [
        _utc(5, 30),
        _utc(6, 30),
        _utc(7, 30),
    ]


def test_composite_schedule_deduplicates_same_instant():
    assert _execution_times(
        ["30 6 * * *", "30 * * * *"], _utc(5, 15), execution_timezone="UTC"
    ) == [_utc(5, 30), _utc(6, 30), _utc(7, 30)]
