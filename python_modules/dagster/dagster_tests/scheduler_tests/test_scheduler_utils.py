MINUTE_BOUNDARY = 1670596320

import datetime
import types

import pytest
from dagster._scheduler.scheduler import _get_next_scheduler_iteration_time
from dagster._utils import schedules
from dagster._utils.schedules import has_nonzero_minute_offset


def test_next_iteration_time():
    assert MINUTE_BOUNDARY % 60 == 0

    assert _get_next_scheduler_iteration_time(MINUTE_BOUNDARY) == MINUTE_BOUNDARY + 60
    assert _get_next_scheduler_iteration_time(MINUTE_BOUNDARY + 0.01) == MINUTE_BOUNDARY + 60
    assert _get_next_scheduler_iteration_time(MINUTE_BOUNDARY + 30) == MINUTE_BOUNDARY + 60
    assert _get_next_scheduler_iteration_time(MINUTE_BOUNDARY + 59.99) == MINUTE_BOUNDARY + 60

    assert _get_next_scheduler_iteration_time(MINUTE_BOUNDARY + 60) == MINUTE_BOUNDARY + 120


@pytest.mark.parametrize(
    "timezone, expected",
    [
        ("UTC", False),
        ("America/New_York", False),
        ("Europe/Malta", False),
        ("Asia/Kolkata", True),
        ("Australia/Lord_Howe", True),
        ("America/St_Johns", True),
    ],
)
def test_has_nonzero_minute_offset(timezone: str, expected: bool) -> None:
    has_nonzero_minute_offset.cache_clear()
    assert has_nonzero_minute_offset(timezone) is expected
    has_nonzero_minute_offset.cache_clear()


def test_has_nonzero_minute_offset_does_not_depend_on_the_current_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Australia/Lord_Howe is +11:00 in January and +10:30 in July.

    The answer must not depend on today's date. The old implementation read the wall clock,
    so a process started in January answered False for the rest of the year.
    """

    class _JanuaryDatetime(datetime.datetime):
        @classmethod
        def now(cls, tz: datetime.tzinfo | None = None) -> "_JanuaryDatetime":
            return cls(2026, 1, 15, 12, tzinfo=tz)

    monkeypatch.setattr(
        schedules,
        "datetime",
        types.SimpleNamespace(datetime=_JanuaryDatetime, timezone=datetime.timezone),
    )
    has_nonzero_minute_offset.cache_clear()
    try:
        assert has_nonzero_minute_offset("Australia/Lord_Howe") is True
        assert has_nonzero_minute_offset("America/New_York") is False
    finally:
        has_nonzero_minute_offset.cache_clear()
