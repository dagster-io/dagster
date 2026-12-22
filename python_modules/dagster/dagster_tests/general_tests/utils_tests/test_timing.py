import pytest
from dagster._utils.timing import TimerResult, time_execution_scope
from dagster_shared.utils.timing import format_duration


def test_format_duration():
    timing_pairs = [
        (0.0, "0.0ms"),
        (0.84123, "0.84ms"),
        (5.67822, "5.68ms"),
        (10.123, "10ms"),
        (533.12123, "533ms"),
        (4567.123123, "4.57s"),
        (320000.1232, "5m20s"),
        (3910056.123, "1h5m"),
        (9022312.1233, "2h30m"),
    ]

    for ms, time_str in timing_pairs:
        assert format_duration(ms) == time_str


def test_basic_usage():
    with time_execution_scope() as timer_result:
        pass

    assert timer_result
    assert isinstance(timer_result.millis, float)
    assert isinstance(timer_result.seconds, float)


def test_wrong_usage():
    with pytest.raises(Exception):
        timer_result = TimerResult()
        assert timer_result.millis

    with pytest.raises(Exception):
        timer_result = TimerResult()
        assert timer_result.seconds


def test_time_execution_scope_on_error(monkeypatch):
    times = iter([1.0, 1.25])
    monkeypatch.setattr("dagster._utils.timing.seven.time_fn", lambda: next(times))

    with pytest.raises(ValueError, match="operation failed"):
        with time_execution_scope() as timer_result:
            raise ValueError("operation failed")

    assert timer_result.seconds == 0.25
    assert timer_result.millis == 250
