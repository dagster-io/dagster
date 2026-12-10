import logging
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import MagicMock, patch

import pytest
import requests
import responses
from dagster import Failure
from dagster_fivetran import FivetranWorkspace
from dagster_fivetran.resources import FIVETRAN_MAX_RETRY_AFTER_SECONDS, FivetranClient

from dagster_fivetran_tests.conftest import (
    SAMPLE_SCHEMA_CONFIG_FOR_CONNECTOR,
    TEST_ACCOUNT_ID,
    TEST_API_KEY,
    TEST_API_SECRET,
    TEST_CONNECTOR_ID,
    get_fivetran_connector_api_url,
    get_sample_connection_details,
)

MAX_RETRIES = 3
CONNECTOR_URL = get_fivetran_connector_api_url(TEST_CONNECTOR_ID)
SCHEMAS_URL = f"{CONNECTOR_URL}/schemas"

# ##### FIXTURES


@pytest.fixture
def client() -> FivetranClient:
    return FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID,
        api_key=TEST_API_KEY,
        api_secret=TEST_API_SECRET,
        request_max_retries=MAX_RETRIES,
        request_retry_delay=0.25,
        request_backoff_factor=2.0,
    ).get_client()


@pytest.fixture
def sleep() -> Iterator[MagicMock]:
    with patch("dagster_fivetran.resources.time.sleep") as mock_sleep:
        yield mock_sleep


# ##### TESTS


def test_retries_exhausted_without_response(client: FivetranClient, sleep: MagicMock) -> None:
    with responses.RequestsMock() as rsps:
        rsps.add(responses.GET, CONNECTOR_URL, body=requests.ConnectionError("conn refused"))
        rsps.add(responses.GET, CONNECTOR_URL, body=requests.ConnectionError("conn refused"))
        rsps.add(
            responses.GET,
            CONNECTOR_URL,
            body=requests.exceptions.ChunkedEncodingError("connection dropped mid-body"),
        )
        rsps.add(responses.GET, CONNECTOR_URL, body=requests.Timeout("read timed out"))

        with pytest.raises(Failure, match="Max retries \\(3\\) exceeded") as exc_info:
            client.get_connector_details(TEST_CONNECTOR_ID)

        assert len(rsps.calls) == MAX_RETRIES + 1
        assert isinstance(exc_info.value.__cause__, requests.Timeout)
        assert [c.args[0] for c in sleep.call_args_list] == [0.5, 1.0, 2.0]


def test_reports_error_from_final_attempt(client: FivetranClient, sleep: MagicMock) -> None:
    # HTTP error, then connection errors: the connection error is what ended the retries.
    with responses.RequestsMock() as rsps:
        rsps.add(responses.GET, CONNECTOR_URL, status=503)
        for _ in range(MAX_RETRIES):
            rsps.add(responses.GET, CONNECTOR_URL, body=requests.ConnectionError("final"))

        with pytest.raises(Failure) as exc_info:
            client.get_connector_details(TEST_CONNECTOR_ID)

        assert isinstance(exc_info.value.__cause__, requests.ConnectionError)
        assert "503" not in str(exc_info.value)

    # Connection errors, then an HTTP error: the HTTP error is reported.
    with responses.RequestsMock() as rsps:
        for _ in range(MAX_RETRIES):
            rsps.add(responses.GET, CONNECTOR_URL, body=requests.ConnectionError("early"))
        rsps.add(responses.GET, CONNECTOR_URL, status=502)

        with pytest.raises(Failure, match="502 Server Error"):
            client.get_connector_details(TEST_CONNECTOR_ID)

        assert len(rsps.calls) == MAX_RETRIES + 1


def test_retries_only_retryable_errors(
    client: FivetranClient, sleep: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    # 5xx is retried until success.
    with responses.RequestsMock() as rsps:
        rsps.add(responses.GET, CONNECTOR_URL, status=500)
        rsps.add(responses.GET, CONNECTOR_URL, json=get_sample_connection_details("", ""))

        assert client.get_connector_details(TEST_CONNECTOR_ID)["id"]
        assert len(rsps.calls) == 2

    # Expected 404s for never-synced connectors cost a single request and log no error.
    caplog.clear()
    with responses.RequestsMock() as rsps:
        rsps.add(responses.GET, SCHEMAS_URL, status=404)

        assert (
            client.get_schema_config_for_connector(
                TEST_CONNECTOR_ID, raise_on_not_found_error=False
            )
            == {}
        )
        assert len(rsps.calls) == 1
        assert not [r for r in caplog.records if r.levelno >= logging.ERROR]

    # Other 4xx fail immediately.
    for status in (400, 401, 403, 404):
        with responses.RequestsMock() as rsps:
            rsps.add(responses.GET, CONNECTOR_URL, status=status)

            with pytest.raises(Failure, match=str(status)):
                client.get_connector_details(TEST_CONNECTOR_ID)

            assert len(rsps.calls) == 1

    # A non-retryable error with no response fails immediately, chained to the cause.
    with responses.RequestsMock() as rsps:
        rsps.add(responses.GET, CONNECTOR_URL, body=requests.TooManyRedirects("loop"))

        with pytest.raises(Failure, match="Request to Fivetran API failed") as exc_info:
            client.get_connector_details(TEST_CONNECTOR_ID)

        assert isinstance(exc_info.value.__cause__, requests.TooManyRedirects)
        assert len(rsps.calls) == 1

    sleep.assert_called_once()


def test_429_honors_retry_after(client: FivetranClient, sleep: MagicMock) -> None:
    retry_at = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=30), usegmt=True)
    with responses.RequestsMock() as rsps:
        rsps.add(responses.GET, SCHEMAS_URL, status=429, headers={"Retry-After": "7"})
        rsps.add(responses.GET, SCHEMAS_URL, status=429, headers={"Retry-After": "3600"})
        rsps.add(responses.GET, SCHEMAS_URL, status=429, headers={"Retry-After": retry_at})
        rsps.add(responses.GET, SCHEMAS_URL, json=SAMPLE_SCHEMA_CONFIG_FOR_CONNECTOR)

        assert client.get_schema_config_for_connector(TEST_CONNECTOR_ID)
        assert len(rsps.calls) == 4

    delays = [c.args[0] for c in sleep.call_args_list]
    assert delays[0] == 7
    assert delays[1] == FIVETRAN_MAX_RETRY_AFTER_SECONDS
    assert 20 < delays[2] <= 30

    # Missing or unparseable Retry-After falls back to the backoff delay.
    sleep.reset_mock()
    with responses.RequestsMock() as rsps:
        rsps.add(responses.GET, SCHEMAS_URL, status=429)
        rsps.add(responses.GET, SCHEMAS_URL, status=429, headers={"Retry-After": "soon"})
        rsps.add(responses.GET, SCHEMAS_URL, status=429, headers={"Retry-After": "nan"})
        rsps.add(responses.GET, SCHEMAS_URL, json=SAMPLE_SCHEMA_CONFIG_FOR_CONNECTOR)

        assert client.get_schema_config_for_connector(TEST_CONNECTOR_ID)

    assert [c.args[0] for c in sleep.call_args_list] == [0.5, 1.0, 2.0]
