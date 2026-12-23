from types import SimpleNamespace

import pytest
from dagster_aws.pipes import message_readers
from dagster_aws.pipes.message_readers import PipesCloudWatchLogReader, tail_cloudwatch_events


class _FakeCloudWatchClient:
    """Returns canned GetLogEvents responses, one per call."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0
        self.exceptions = SimpleNamespace(
            ThrottlingException=type("ThrottlingException", (Exception,), {})
        )

    def get_log_events(self, **kwargs):
        self.calls += 1
        return self._responses.pop(0)


def _response(*messages):
    return {
        "events": [{"message": message} for message in messages],
        "nextForwardToken": "token",
    }


def test_tail_cloudwatch_events_sleeps_between_empty_polls(monkeypatch):
    sleeps = []
    monkeypatch.setattr(message_readers.time, "sleep", sleeps.append)
    client = _FakeCloudWatchClient([_response(), _response(), _response("hello")])

    events = next(tail_cloudwatch_events(client, "group", "stream", interval=2.5))

    assert [event["message"] for event in events] == ["hello"]
    # Two empty responses -> two pauses instead of a tight polling loop.
    assert sleeps == [2.5, 2.5]


def test_tail_cloudwatch_events_does_not_sleep_while_events_flow(monkeypatch):
    sleeps = []
    monkeypatch.setattr(message_readers.time, "sleep", sleeps.append)
    client = _FakeCloudWatchClient([_response("one"), _response("two")])

    tail = tail_cloudwatch_events(client, "group", "stream", interval=2.5)

    assert [event["message"] for event in next(tail)] == ["one"]
    assert [event["message"] for event in next(tail)] == ["two"]
    assert sleeps == []


def test_tail_cloudwatch_events_rejects_negative_interval():
    client = _FakeCloudWatchClient([_response("hello")])

    with pytest.raises(ValueError, match="interval must be non-negative"):
        next(tail_cloudwatch_events(client, "group", "stream", interval=-1))


def test_cloudwatch_log_reader_rejects_negative_interval():
    client = _FakeCloudWatchClient([_response("hello")])

    with pytest.raises(ValueError, match="interval must be non-negative"):
        PipesCloudWatchLogReader(client=client, interval=-1)
