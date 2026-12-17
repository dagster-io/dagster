import pytest
import responses
from dagster import Failure
from dagster_census import CensusOutput, CensusResource
from responses import matchers

from dagster_census_tests.utils import (
    TEST_ACTIVATION_ID,
    get_destination_data,
    get_source_data,
    get_sync_data,
    get_sync_run_data,
    get_sync_trigger_data,
    get_v2_activation_data,
    get_v2_sync_data,
)

V2_BASE_URL = "https://app.getcensus.com/api/v2"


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


def test_resource_init():
    cen_resource = CensusResource(api_key="foo")

    assert type(cen_resource) is CensusResource
    assert cen_resource.api_base_url == "https://app.getcensus.com/api/v1"


def test_resource_init_v2():
    cen_resource = CensusResource(api_key="foo", api_version="v2")

    assert cen_resource.api_base_url == V2_BASE_URL


def test_v1_uses_basic_auth():
    census = CensusResource(api_key="foo")
    with responses.RequestsMock() as rsps:
        rsps.add(rsps.GET, "https://app.getcensus.com/api/v1/syncs/52", json=get_sync_data())
        census.get_sync(sync_id=52)
        assert rsps.calls[0].request.headers["Authorization"].startswith("Basic ")


def test_v2_uses_bearer_auth():
    census = CensusResource(api_key="foo", api_version="v2")
    with responses.RequestsMock() as rsps:
        rsps.add(rsps.GET, f"{V2_BASE_URL}/syncs/52", json=get_v2_sync_data())
        census.get_sync(sync_id=52)
        assert rsps.calls[0].request.headers["Authorization"] == "Bearer foo"


def test_get_activation():
    census = CensusResource(api_key="foo", api_version="v2")
    with responses.RequestsMock() as rsps:
        rsps.add(
            rsps.GET,
            f"{V2_BASE_URL}/activations/{TEST_ACTIVATION_ID}",
            json=get_v2_activation_data(),
        )
        assert census.get_activation(activation_id=TEST_ACTIVATION_ID) == get_v2_activation_data()


def test_get_activation_v1_fails():
    census = CensusResource(api_key="foo")
    with pytest.raises(Failure):
        census.get_activation(activation_id=TEST_ACTIVATION_ID)


@pytest.mark.parametrize("force_full_sync", [True, False])
def test_trigger_sync_v2(force_full_sync):
    census = CensusResource(api_key="foo", api_version="v2")
    with responses.RequestsMock() as rsps:
        rsps.add(
            rsps.POST,
            f"{V2_BASE_URL}/syncs/52/trigger",
            json=get_sync_trigger_data(),
            match=[matchers.query_param_matcher({"force_full_sync": str(force_full_sync).lower()})],
        )
        assert census.trigger_sync(sync_id=52, force_full_sync=force_full_sync)
        assert rsps.calls[0].request.body is None


def test_trigger_sync_and_poll_v2():
    census = CensusResource(api_key="foo", api_version="v2")
    with responses.RequestsMock() as rsps:
        rsps.add(rsps.GET, f"{V2_BASE_URL}/syncs/52", json=get_v2_sync_data())
        rsps.add(
            rsps.GET,
            f"{V2_BASE_URL}/activations/{TEST_ACTIVATION_ID}",
            json=get_v2_activation_data(),
        )
        rsps.add(rsps.GET, f"{V2_BASE_URL}/sources/15", json=get_source_data())
        rsps.add(rsps.POST, f"{V2_BASE_URL}/syncs/52/trigger", json=get_sync_trigger_data())
        rsps.add(rsps.GET, f"{V2_BASE_URL}/sync_runs/94", json=get_sync_run_data())
        result = census.trigger_sync_and_poll(sync_id=52, poll_interval=0)
        assert result == CensusOutput(
            sync_run=get_sync_run_data()["data"],
            source=get_source_data()["data"],
            destination=get_v2_activation_data()["data"],
        )
