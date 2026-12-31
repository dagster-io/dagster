import datetime
from unittest import mock

import pytest
import responses
from dagster import Failure
from dagster_census import CensusOutput, CensusResource

from dagster_census_tests.utils import (
    get_destination_data,
    get_source_data,
    get_sync_data,
    get_sync_run_data,
    get_sync_trigger_data,
)


def test_get_sync():
    census = CensusResource(api_key="foo")
    with responses.RequestsMock() as rsps:
        rsps.add(
            rsps.GET,
            "https://app.getcensus.com/api/v1/syncs/52",
            json=get_sync_data(),
        )
        assert census.get_sync(sync_id="52")  # ty: ignore[invalid-argument-type]


def test_get_source():
    census = CensusResource(api_key="foo")
    with responses.RequestsMock() as rsps:
        rsps.add(
            rsps.GET,
            "https://app.getcensus.com/api/v1/sources/15",
            json=get_source_data(),
        )
        assert census.get_source(source_id="15")  # ty: ignore[invalid-argument-type]


def test_get_destination():
    census = CensusResource(api_key="foo")
    with responses.RequestsMock() as rsps:
        rsps.add(
            rsps.GET,
            "https://app.getcensus.com/api/v1/destinations/15",
            json=get_destination_data(),
        )
        assert census.get_destination(destination_id="15")  # ty: ignore[invalid-argument-type]


def test_get_sync_run():
    census = CensusResource(api_key="foo")
    with responses.RequestsMock() as rsps:
        rsps.add(
            rsps.GET,
            "https://app.getcensus.com/api/v1/sync_runs/94",
            json=get_sync_run_data(),
        )
        assert census.get_sync_run(sync_run_id="94")  # ty: ignore[invalid-argument-type]


def test_trigger_sync():
    census = CensusResource(api_key="foo")
    with responses.RequestsMock() as rsps:
        rsps.add(
            rsps.POST,
            "https://app.getcensus.com/api/v1/syncs/52/trigger",
            json=get_sync_trigger_data(),
        )
        assert census.trigger_sync(sync_id="52")  # ty: ignore[invalid-argument-type]


def test_trigger_sync_and_poll():
    census = CensusResource(api_key="foo")
    with responses.RequestsMock() as rsps:
        rsps.add(
            rsps.GET,
            "https://app.getcensus.com/api/v1/syncs/52",
            json=get_sync_data(),
        )
        rsps.add(
            rsps.GET,
            "https://app.getcensus.com/api/v1/sources/15",
            json=get_source_data(),
        )
        rsps.add(
            rsps.GET,
            "https://app.getcensus.com/api/v1/destinations/15",
            json=get_destination_data(),
        )
        rsps.add(
            rsps.POST,
            "https://app.getcensus.com/api/v1/syncs/52/trigger",
            json=get_sync_trigger_data(),
        )
        rsps.add(
            rsps.GET,
            "https://app.getcensus.com/api/v1/sync_runs/94",
            json=get_sync_run_data(),
        )
        result = census.trigger_sync_and_poll(sync_id="52", poll_interval=0)  # ty: ignore[invalid-argument-type]
        assert result == CensusOutput(
            sync_run=get_sync_run_data()["data"],
            source=get_source_data()["data"],
            destination=get_destination_data()["data"],
        )


def _sync_run_response(status):
    return {"data": {"id": 94, "sync_id": 52, "status": status}}


def _advance_clock(seconds_per_poll):
    """Patch the clock so that each poll takes the given number of seconds."""
    now = datetime.datetime(2024, 1, 1)

    def _sleep(_):
        nonlocal now
        now += datetime.timedelta(seconds=seconds_per_poll)

    mock_datetime = mock.Mock(wraps=datetime)
    mock_datetime.datetime.now.side_effect = lambda: now
    return mock.patch.multiple(
        "dagster_census.resources",
        datetime=mock_datetime,
        time=mock.Mock(sleep=mock.Mock(side_effect=_sleep)),
    )


def test_poll_sync_run_times_out_while_running():
    census = CensusResource(api_key="foo")
    # The sync would finish on the fifth poll, after the timeout has passed.
    polls = [_sync_run_response("working")] * 4 + [_sync_run_response("completed")]
    with (
        _advance_clock(seconds_per_poll=10),
        mock.patch.object(CensusResource, "get_sync_run", side_effect=polls) as get_sync_run,
        pytest.raises(Failure, match="timed out"),
    ):
        census.poll_sync_run(94, poll_timeout=25)
    assert get_sync_run.call_count == 3


def test_poll_sync_run_returns_run_that_finished():
    census = CensusResource(api_key="foo")
    polls = [_sync_run_response("working"), _sync_run_response("completed")]
    with (
        _advance_clock(seconds_per_poll=20),
        mock.patch.object(CensusResource, "get_sync_run", side_effect=polls),
    ):
        # The sync has already finished when the poll after the timeout sees it.
        assert census.poll_sync_run(94, poll_timeout=30) == _sync_run_response("completed")


def test_resource_init():
    cen_resource = CensusResource(api_key="foo")

    assert type(cen_resource) is CensusResource
    assert cen_resource.api_base_url == "https://app.getcensus.com/api/v1"
