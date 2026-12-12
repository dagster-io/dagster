import json
import logging
import math
import os
import time
import warnings
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import cached_property, partial
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin

import requests
from dagster import (
    AssetExecutionContext,
    AssetKey,
    AssetMaterialization,
    Config,
    Definitions,
    Failure,
    InitResourceContext,
    MaterializeResult,
    MetadataValue,
    RetryRequested,
    __version__,
    _check as check,
    get_dagster_logger,
    resource,
)
from dagster._annotations import deprecated, public
from dagster._config.pythonic_config import ConfigurableResource
from dagster._core.definitions.assets.definition.asset_spec import AssetSpec
from dagster._core.definitions.definitions_load_context import StateBackedDefinitionsLoader
from dagster._core.definitions.repository_definition.repository_definition import RepositoryLoadData
from dagster._core.definitions.resource_definition import dagster_maintained_resource
from dagster._record import as_dict, record
from dagster._utils.cached_method import cached_method
from dagster._vendored.dateutil import parser
from dagster_shared.serdes import deserialize_value
from pydantic import Field
from requests.auth import HTTPBasicAuth
from requests.exceptions import RequestException

from dagster_fivetran.constants import (
    FIVETRAN_RECONSTRUCTION_METADATA_KEY_PREFIX,
    FIVETRAN_SNAPSHOT_ENV_VAR_NAME,
)
from dagster_fivetran.fivetran_event_iterator import FivetranEventIterator
from dagster_fivetran.translator import (
    ConnectorSelectorFn,
    DagsterFivetranTranslator,
    FivetranConnector,
    FivetranConnectorScheduleType,
    FivetranDestination,
    FivetranMetadataSet,
    FivetranSchemaConfig,
    FivetranWorkspaceData,
    build_fivetran_connector_table_props,
)
from dagster_fivetran.types import FivetranOutput
from dagster_fivetran.utils import (
    DAGSTER_FIVETRAN_TRANSLATOR_METADATA_KEY,
    get_fivetran_connector_url,
    get_fivetran_logs_url,
    get_translator_from_fivetran_assets,
    metadata_for_table,
)

FIVETRAN_API_BASE = "https://api.fivetran.com"
FIVETRAN_API_VERSION = "v1"
FIVETRAN_CONNECTOR_ENDPOINT = "connectors"
FIVETRAN_API_VERSION_PATH = f"{FIVETRAN_API_VERSION}/"
FIVETRAN_CONNECTOR_PATH = f"{FIVETRAN_CONNECTOR_ENDPOINT}/"

# default polling interval (in seconds)
DEFAULT_POLL_INTERVAL = 10


# Maximum number of retries when Fivetran reschedules a sync due to quota limits.
FIVETRAN_QUOTA_RESCHEDULE_MAX_RETRIES = int(
    os.getenv("DAGSTER_FIVETRAN_QUOTA_RESCHEDULE_MAX_RETRIES", "3")
)

DISABLE_SCHEDULE_ON_TRIGGER_DESCRIPTION = (
    "Whether to set a connector's Fivetran schedule to manual each time this resource triggers "
    "a sync. True removes the connector's Fivetran schedule and, with it, Fivetran's automatic "
    "retry of failed syncs. False lets Fivetran keep its schedule and retries while Dagster can "
    "still trigger extra syncs. Defaults to True; the default will change to False in a future "
    "release."
)


# The fields default to None rather than this value so that an explicit setting equal to it isn't
# dropped as a default when Dagster rebuilds the resource for a run.
_DISABLE_SCHEDULE_ON_TRIGGER_DEFAULT = True


def _resolve_disable_schedule_on_trigger(value: bool | None) -> bool:
    return _DISABLE_SCHEDULE_ON_TRIGGER_DEFAULT if value is None else value


def _warn_if_disable_schedule_on_trigger_unset(value: bool | None) -> None:
    if value is not None:
        return
    warnings.warn(
        "`disable_schedule_on_trigger` is unset, so it defaults to True, which removes the "
        "connector's Fivetran schedule and Fivetran's automatic retry of failed syncs. The "
        "default will change to False in a future release. Set `disable_schedule_on_trigger` "
        "explicitly to silence this warning.",
        FutureWarning,
        stacklevel=3,
    )


@deprecated(breaking_version="0.30", additional_warn_text="Use `FivetranWorkspace` instead.")
class FivetranResource(ConfigurableResource):
    """This class exposes methods on top of the Fivetran REST API."""

    api_key: str = Field(description="The Fivetran API key to use for this resource.")
    api_secret: str = Field(description="The Fivetran API secret to use for this resource.")
    disable_schedule_on_trigger: bool | None = Field(
        default=None, description=DISABLE_SCHEDULE_ON_TRIGGER_DESCRIPTION
    )
    request_max_retries: int = Field(
        default=3,
        description=(
            "The maximum number of times requests to the Fivetran API should be retried "
            "before failing."
        ),
    )
    request_retry_delay: float = Field(
        default=0.25,
        description="Time (in seconds) to wait between each request retry.",
    )

    @classmethod
    def _is_dagster_maintained(cls) -> bool:
        return True

    def setup_for_execution(self, context: InitResourceContext) -> None:
        _warn_if_disable_schedule_on_trigger_unset(self.disable_schedule_on_trigger)

    @property
    def _auth(self) -> HTTPBasicAuth:
        return HTTPBasicAuth(self.api_key, self.api_secret)

    @property
    @cached_method
    def _log(self) -> logging.Logger:
        return get_dagster_logger()

    @property
    def api_base_url(self) -> str:
        return urljoin(FIVETRAN_API_BASE, FIVETRAN_API_VERSION_PATH)

    @property
    def api_connector_url(self) -> str:
        return urljoin(self.api_base_url, FIVETRAN_CONNECTOR_PATH)

    def make_connector_request(
        self, method: str, endpoint: str, data: str | None = None
    ) -> Mapping[str, Any]:
        return self.make_request(method, urljoin(FIVETRAN_CONNECTOR_PATH, endpoint), data)

    def make_request(
        self,
        method: str,
        endpoint: str,
        data: str | None = None,
        *,
        raise_on_not_found_error: bool = True,
    ) -> Mapping[str, Any]:
        """Creates and sends a request to the desired Fivetran Connector API endpoint.

        Args:
            method (str): The http method to use for this request (e.g. "POST", "GET", "PATCH").
            endpoint (str): The Fivetran API endpoint to send this request to.
            data (Optional[str]): JSON-formatted data string to be included in the request.
            raise_on_not_found_error (bool): If False, a 404 returns an empty dict without retrying.

        Returns:
            Dict[str, Any]: Parsed json data from the response to this request
        """
        url = urljoin(self.api_base_url, endpoint)
        headers = {
            "User-Agent": f"dagster-fivetran/{__version__}",
            "Content-Type": "application/json;version=2",
        }

        num_retries = 0
        while True:
            try:
                response = requests.request(
                    method=method,
                    url=url,
                    headers=headers,
                    auth=self._auth,
                    data=data,
                    timeout=int(os.getenv("DAGSTER_FIVETRAN_CONNECTOR_REQUEST_TIMEOUT", "60")),
                )
                response.raise_for_status()
                resp_dict = response.json()
                return resp_dict["data"] if "data" in resp_dict else resp_dict
            except RequestException as e:
                if (
                    not raise_on_not_found_error
                    and e.response is not None
                    and e.response.status_code == 404
                ):
                    self._log.warning(f"Fivetran API returned 404 for url: {url}.")
                    return {}
                self._log.error("Request to Fivetran API failed: %s", e)
                if num_retries == self.request_max_retries:
                    break
                num_retries += 1
                time.sleep(self.request_retry_delay)

        raise Failure(f"Max retries ({self.request_max_retries}) exceeded with url: {url}.")

    def get_connector_details(self, connector_id: str) -> Mapping[str, Any]:
        """Gets details about a given connector from the Fivetran Connector API.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.

        Returns:
            Dict[str, Any]: Parsed json data from the response to this request
        """
        return self.make_connector_request(method="GET", endpoint=connector_id)

    def _assert_syncable_connector(self, connector_id: str):
        """Confirms that a given connector is eligible to sync. Will raise a Failure in the event that
        the connector is either paused or not in a syncable setup state.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
        """
        FivetranConnector.from_connector_details(
            self.get_connector_details(connector_id)
        ).validate_syncable()

    def get_connector_sync_status(self, connector_id: str) -> tuple[datetime, bool, str]:
        """Gets details about the status of the most recent Fivetran sync operation for a given
        connector.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.

        Returns:
            Tuple[datetime.datetime, bool, str]:
                Tuple representing the timestamp of the last completeded sync, if it succeeded, and
                the currently reported sync status.
        """
        connector_details = self.get_connector_details(connector_id)

        min_time_str = "0001-01-01 00:00:00+00"
        succeeded_at = parser.parse(connector_details["succeeded_at"] or min_time_str)
        failed_at = parser.parse(connector_details["failed_at"] or min_time_str)

        return (
            max(succeeded_at, failed_at),
            succeeded_at > failed_at,
            connector_details["status"]["sync_state"],
        )

    def update_connector(
        self, connector_id: str, properties: Mapping[str, Any] | None = None
    ) -> Mapping[str, Any]:
        """Updates properties of a Fivetran Connector.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            properties (Dict[str, Any]): The properties to be updated. For a comprehensive list of
                properties, see the [Fivetran docs](https://fivetran.com/docs/rest-api/connectors#modifyaconnector).

        Returns:
            Dict[str, Any]: Parsed json data representing the API response.
        """
        return self.make_connector_request(
            method="PATCH", endpoint=connector_id, data=json.dumps(properties)
        )

    def update_schedule_type(
        self, connector_id: str, schedule_type: str | None = None
    ) -> Mapping[str, Any]:
        """Updates the schedule type property of the connector to either "auto" or "manual".

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            schedule_type (Optional[str]): Either "auto" (to turn the schedule on) or "manual" (to
                turn it off).

        Returns:
            Dict[str, Any]: Parsed json data representing the API response.
        """
        if schedule_type not in ["auto", "manual"]:
            check.failed(f"schedule_type must be either 'auto' or 'manual': got '{schedule_type}'")
        return self.update_connector(connector_id, properties={"schedule_type": schedule_type})

    def get_connector_schema_config(self, connector_id: str) -> Mapping[str, Any]:
        return self.make_connector_request("GET", endpoint=f"{connector_id}/schemas")

    def start_sync(self, connector_id: str) -> Mapping[str, Any]:
        """Initiates a sync of a Fivetran connector.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.

        Returns:
            Dict[str, Any]: Parsed json data representing the connector details API response after
                the sync is started.
        """
        if _resolve_disable_schedule_on_trigger(self.disable_schedule_on_trigger):
            self._log.info("Disabling Fivetran sync schedule.")
            self.update_schedule_type(connector_id, "manual")
        self._assert_syncable_connector(connector_id)
        self.make_connector_request(method="POST", endpoint=f"{connector_id}/force")
        connector_details = self.get_connector_details(connector_id)
        self._log.info(
            f"Sync initialized for connector_id={connector_id}. View this sync in the Fivetran UI: "
            + get_fivetran_connector_url(connector_details)
        )
        return connector_details

    def start_resync(
        self, connector_id: str, resync_parameters: Mapping[str, Sequence[str]] | None = None
    ) -> Mapping[str, Any]:
        """Initiates a historical sync of all data for multiple schema tables within a Fivetran connector.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            resync_parameters (Optional[Dict[str, List[str]]]): Optional resync parameters to send to the Fivetran API.
                An example payload can be found here: https://fivetran.com/docs/rest-api/connectors#request_7

        Returns:
            Dict[str, Any]: Parsed json data representing the connector details API response after
                the resync is started.
        """
        if _resolve_disable_schedule_on_trigger(self.disable_schedule_on_trigger):
            self._log.info("Disabling Fivetran sync schedule.")
            self.update_schedule_type(connector_id, "manual")
        self._assert_syncable_connector(connector_id)
        self.make_connector_request(
            method="POST",
            endpoint=(
                f"{connector_id}/schemas/tables/resync"
                if resync_parameters is not None
                else f"{connector_id}/resync"
            ),
            data=json.dumps(resync_parameters) if resync_parameters is not None else None,
        )
        connector_details = self.get_connector_details(connector_id)
        self._log.info(
            f"Sync initialized for connector_id={connector_id}. View this resync in the Fivetran"
            " UI: " + get_fivetran_connector_url(connector_details)
        )
        return connector_details

    def poll_sync(
        self,
        connector_id: str,
        initial_last_sync_completion: datetime,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        poll_timeout: float | None = None,
    ) -> Mapping[str, Any]:
        """Given a Fivetran connector and the timestamp at which the previous sync completed, poll
        until the next sync completes.

        The previous sync completion time is necessary because the only way to tell when a sync
        completes is when this value changes.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            initial_last_sync_completion (datetime.datetime): The timestamp of the last completed sync
                (successful or otherwise) for this connector, prior to running this method.
            poll_interval (float): The time (in seconds) that will be waited between successive polls.
            poll_timeout (float): The maximum time that will waited before this operation is timed
                out. By default, this will never time out.

        Returns:
            Dict[str, Any]: Parsed json data representing the API response.
        """
        poll_start = datetime.now()
        while True:
            (
                curr_last_sync_completion,
                curr_last_sync_succeeded,
                curr_sync_state,
            ) = self.get_connector_sync_status(connector_id)
            self._log.info(f"Polled '{connector_id}'. Status: [{curr_sync_state}]")

            if curr_last_sync_completion > initial_last_sync_completion:
                break

            if poll_timeout and datetime.now() > poll_start + timedelta(seconds=poll_timeout):
                raise Failure(
                    f"Sync for connector '{connector_id}' timed out after "
                    f"{datetime.now() - poll_start}."
                )

            # Sleep for the configured time interval before polling again.
            time.sleep(poll_interval)

        connector_details = self.get_connector_details(connector_id)
        if not curr_last_sync_succeeded:
            raise Failure(
                f"Sync for connector '{connector_id}' failed!",
                metadata={
                    "connector_details": MetadataValue.json(connector_details),
                    "log_url": MetadataValue.url(get_fivetran_logs_url(connector_details)),
                },
            )
        return connector_details

    def sync_and_poll(
        self,
        connector_id: str,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        poll_timeout: float | None = None,
    ) -> FivetranOutput:
        """Initializes a sync operation for the given connector, and polls until it completes.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            poll_interval (float): The time (in seconds) that will be waited between successive polls.
            poll_timeout (float): The maximum time that will waited before this operation is timed
                out. By default, this will never time out.

        Returns:
            :py:class:`~FivetranOutput`:
                Object containing details about the connector and the tables it updates
        """
        schema_config = self.get_connector_schema_config(connector_id)
        init_last_sync_timestamp, _, _ = self.get_connector_sync_status(connector_id)
        self.start_sync(connector_id)
        final_details = self.poll_sync(
            connector_id,
            init_last_sync_timestamp,
            poll_interval=poll_interval,
            poll_timeout=poll_timeout,
        )
        return FivetranOutput(connector_details=final_details, schema_config=schema_config)

    def resync_and_poll(
        self,
        connector_id: str,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        poll_timeout: float | None = None,
        resync_parameters: Mapping[str, Sequence[str]] | None = None,
    ) -> FivetranOutput:
        """Initializes a historical resync operation for the given connector, and polls until it completes.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            resync_parameters (Dict[str, List[str]]): The payload to send to the Fivetran API.
                This should be a dictionary with schema names as the keys and a list of tables
                to resync as the values.
            poll_interval (float): The time (in seconds) that will be waited between successive polls.
            poll_timeout (float): The maximum time that will waited before this operation is timed
                out. By default, this will never time out.

        Returns:
            :py:class:`~FivetranOutput`:
                Object containing details about the connector and the tables it updates
        """
        schema_config = self.get_connector_schema_config(connector_id)
        init_last_sync_timestamp, _, _ = self.get_connector_sync_status(connector_id)
        self.start_resync(connector_id, resync_parameters)
        final_details = self.poll_sync(
            connector_id,
            init_last_sync_timestamp,
            poll_interval=poll_interval,
            poll_timeout=poll_timeout,
        )
        return FivetranOutput(connector_details=final_details, schema_config=schema_config)

    def get_destination_details(self, destination_id: str) -> Mapping[str, Any]:
        """Fetches details about a given destination from the Fivetran API."""
        return self.make_request("GET", f"destinations/{destination_id}")


@deprecated(breaking_version="0.30", additional_warn_text="Use `FivetranWorkspace` instead.")
@dagster_maintained_resource
@resource(config_schema=FivetranResource.to_config_schema())
def fivetran_resource(context: InitResourceContext) -> FivetranResource:
    """This resource allows users to programatically interface with the Fivetran REST API to launch
    syncs and monitor their progress. This currently implements only a subset of the functionality
    exposed by the API.

    For a complete set of documentation on the Fivetran REST API, including expected response JSON
    schemae, see the `Fivetran API Docs <https://fivetran.com/docs/rest-api/connectors>`_.

    To configure this resource, we recommend using the `configured
    <https://legacy-docs.dagster.io/concepts/configuration/configured>`_ method.

    **Examples:**

    .. code-block:: python

        from dagster import job
        from dagster_fivetran import fivetran_resource

        my_fivetran_resource = fivetran_resource.configured(
            {
                "api_key": {"env": "FIVETRAN_API_KEY"},
                "api_secret": {"env": "FIVETRAN_API_SECRET"},
            }
        )

        @job(resource_defs={"fivetran":my_fivetran_resource})
        def my_fivetran_job():
            ...

    """
    return FivetranResource.from_resource_context(context)


# ------------------
# Reworked resources
# ------------------

# The upper limit is 1000 according to the Fivetran API documentation
# https://fivetran.com/docs/rest-api/getting-started/pagination#queryparameters
DAGSTER_FIVETRAN_LIST_CONNECTIONS_FOR_GROUP_INDIVIDUAL_REQUEST_LIMIT = int(
    os.getenv("DAGSTER_FIVETRAN_LIST_CONNECTIONS_FOR_GROUP_INDIVIDUAL_REQUEST_LIMIT", "1000")
)

FIVETRAN_MAX_RETRY_AFTER_SECONDS = 60


def _is_retryable_request_error(e: RequestException) -> bool:
    if isinstance(
        e, (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError)
    ):
        return True
    return e.response is not None and (
        e.response.status_code == 429 or e.response.status_code >= 500
    )


def _retry_after_seconds(response: requests.Response) -> float | None:
    """Parse a Retry-After header (seconds or HTTP date), capped at FIVETRAN_MAX_RETRY_AFTER_SECONDS."""
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
    if not math.isfinite(seconds):
        return None
    return min(max(seconds, 0.0), FIVETRAN_MAX_RETRY_AFTER_SECONDS)


class FivetranClient:
    """This class exposes methods on top of the Fivetran REST API."""

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        request_max_retries: int,
        request_retry_delay: float,
        request_backoff_factor: float,
        disable_schedule_on_trigger: bool,
        retry_on_reschedule: bool = True,
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        self.request_max_retries = request_max_retries
        self.request_retry_delay = request_retry_delay
        self.request_backoff_factor = request_backoff_factor
        self.disable_schedule_on_trigger = disable_schedule_on_trigger
        self.retry_on_reschedule = retry_on_reschedule

    @property
    def _auth(self) -> HTTPBasicAuth:
        return HTTPBasicAuth(self.api_key, self.api_secret)

    @property
    @cached_method
    def _log(self) -> logging.Logger:
        return get_dagster_logger()

    @property
    def api_base_url(self) -> str:
        return f"{FIVETRAN_API_BASE}/{FIVETRAN_API_VERSION}"

    @property
    def api_connector_url(self) -> str:
        return f"{self.api_base_url}/{FIVETRAN_CONNECTOR_ENDPOINT}"

    def _make_connector_request(
        self, method: str, endpoint: str, data: str | None = None
    ) -> Mapping[str, Any]:
        return self._make_and_handle_request(
            method, f"{FIVETRAN_CONNECTOR_ENDPOINT}/{endpoint}", data
        )

    def _make_and_handle_request(
        self,
        method: str,
        endpoint: str,
        data: str | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        """Creates, sends and handles a request to the desired Fivetran API endpoint.

        Args:
            method (str): The http method to use for this request (e.g. "POST", "GET", "PATCH").
            endpoint (str): The Fivetran API endpoint to send this request to.
            data (Optional[str]): JSON-formatted data string to be included in the request.
            params (Optional[Dict[str, Any]]): JSON-formatted query params to be included in the request.

        Returns:
            Dict[str, Any]: Parsed json data from the response to this request.
        """
        response = self._make_request(method=method, endpoint=endpoint, data=data, params=params)
        try:
            response.raise_for_status()
            resp_dict = response.json()
            return resp_dict["data"] if "data" in resp_dict else resp_dict
        except RequestException as e:
            raise Failure(
                f"Max retries ({self.request_max_retries}) exceeded with url: {response.url}. Caused by {e}"
            )

    def _make_request(
        self,
        method: str,
        endpoint: str,
        data: str | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> requests.Response:
        """Creates and sends a request to the desired Fivetran API endpoint.

        Args:
            method (str): The http method to use for this request (e.g. "POST", "GET", "PATCH").
            endpoint (str): The Fivetran API endpoint to send this request to.
            data (Optional[str]): JSON-formatted data string to be included in the request.
            params (Optional[Dict[str, Any]]): JSON-formatted query params to be included in the request.

        Returns:
            Optional[requests.Response]: The `requests.Response` object for the request.
        """
        url = f"{self.api_base_url}/{endpoint}"
        headers = {
            "User-Agent": f"dagster-fivetran/{__version__}",
            "Content-Type": "application/json;version=2",
        }

        num_retries = 0
        while True:
            response = None
            try:
                response = requests.request(
                    method=method,
                    url=url,
                    headers=headers,
                    auth=self._auth,
                    data=data,
                    params=params,
                    timeout=int(os.getenv("DAGSTER_FIVETRAN_API_REQUEST_TIMEOUT", "60")),
                )
                response.raise_for_status()
                return response
            except RequestException as e:
                retryable = _is_retryable_request_error(e)
                if retryable:
                    self._log.error("Request to Fivetran API failed: %s", e)
                if not retryable or num_retries == self.request_max_retries:
                    if response is not None:
                        return response
                    if retryable:
                        raise Failure(
                            f"Max retries ({self.request_max_retries}) exceeded with url: {url}. Caused by {e}"
                        ) from e
                    raise Failure(
                        f"Request to Fivetran API failed with url: {url}. Caused by {e}"
                    ) from e
                num_retries += 1
                delay = self.request_retry_delay * (self.request_backoff_factor**num_retries)
                if response is not None and response.status_code == 429:
                    retry_after = _retry_after_seconds(response)
                    if retry_after is not None:
                        delay = retry_after
                self._log.info(
                    f"Retrying Fivetran API request in {delay:.2f}s "
                    f"(attempt {num_retries}/{self.request_max_retries})."
                )
                time.sleep(delay)

    def get_connector_details(self, connector_id: str) -> Mapping[str, Any]:
        """Gets details about a given connector from the Fivetran API.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.

        Returns:
            Dict[str, Any]: Parsed json data from the response to this request.
        """
        return self._make_connector_request(method="GET", endpoint=connector_id)

    def list_connectors_for_group(self, group_id: str) -> Sequence[Mapping[str, Any]]:
        """Fetches a list of all connectors for a given group from the Fivetran API.

        Args:
            group_id (str): The Fivetran Group ID.

        Returns:
            List[Dict[str, Any]]: A List of parsed json data from the response to this request.
        """
        return self._list_all_items(endpoint=f"groups/{group_id}/connectors")

    def _list_all_items(self, endpoint: str) -> Sequence[Mapping[str, Any]]:
        """Fetches the items of every page of a paginated Fivetran API list endpoint.

        Args:
            endpoint (str): The Fivetran API list endpoint to send the requests to.

        Returns:
            List[Dict[str, Any]]: The items of all pages of the response.
        """
        results = []
        cursor = None
        while True:
            data = self._make_and_handle_request(
                method="GET",
                endpoint=endpoint,
                params={
                    "limit": DAGSTER_FIVETRAN_LIST_CONNECTIONS_FOR_GROUP_INDIVIDUAL_REQUEST_LIMIT,
                    **({"cursor": cursor} if cursor else {}),
                },
            )
            results.extend(data["items"])
            # https://fivetran.com/docs/rest-api/getting-started/pagination
            cursor = data.get("next_cursor")
            if not cursor:
                break
        return results

    def get_schema_config_for_connector(
        self, connector_id: str, raise_on_not_found_error: bool = True
    ) -> Mapping[str, Any]:
        """Fetches the connector schema config for a given connector from the Fivetran API.

        Args:
            connector_id (str): The Fivetran Connector ID.
            raise_on_not_found_error (bool):
                Whether to raise an exception if a 404 error is encountered. Defaults to True.

        Returns:
            Dict[str, Any]: Parsed json data from the response to this request.
        """
        response = self._make_request("GET", f"connectors/{connector_id}/schemas")
        try:
            response.raise_for_status()
            resp_dict = response.json()
            return resp_dict["data"] if "data" in resp_dict else resp_dict
        except RequestException as e:
            # In some cases, the schema config doesn't exist,
            # even if the connector is connected and the schema status is ready.
            # The Fivetran API request fails with a 404 error in that case.
            if (
                not raise_on_not_found_error
                and e.response is not None
                and e.response.status_code == 404
            ):
                self._log.warning(
                    f"Schema config was not found for connector with ID {connector_id}."
                )
                return {}
            else:
                # If the conditions are not met, we raise the error as we do for other endpoints.
                raise Failure(
                    f"Max retries ({self.request_max_retries}) exceeded with url: {response.url}. Caused by {e}"
                )

    def get_destination_details(self, destination_id: str) -> Mapping[str, Any]:
        """Fetches details about a given destination from the Fivetran API.

        Args:
            destination_id (str): The Fivetran Destination ID.

        Returns:
            Dict[str, Any]: Parsed json data from the response to this request.
        """
        return self._make_and_handle_request("GET", f"destinations/{destination_id}")

    def get_groups(self) -> Mapping[str, Any]:
        """Fetches all groups from the Fivetran API.

        Returns:
            Dict[str, Any]: Parsed json data from the response to this request.
        """
        return {"items": self._list_all_items(endpoint="groups")}

    def update_schedule_type_for_connector(
        self, connector_id: str, schedule_type: str
    ) -> Mapping[str, Any]:
        """Updates the schedule type property of the connector to either "auto" or "manual".

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            schedule_type (str): Either "auto" (to turn the schedule on) or "manual" (to
                turn it off).

        Returns:
            Dict[str, Any]: Parsed json data representing the API response.
        """
        schedule_types = {s for s in FivetranConnectorScheduleType}
        if schedule_type not in schedule_types:
            check.failed(
                f"The schedule_type for connector {connector_id} must be in {schedule_types}: "
                f"got '{schedule_type}'"
            )
        return self._make_connector_request(
            method="PATCH", endpoint=connector_id, data=json.dumps({"schedule_type": schedule_type})
        )

    def get_columns_config_for_table(
        self, connector_id: str, schema_name: str, table_name: str
    ) -> Mapping[str, Any]:
        """Fetches the source table columns config for a given table from the Fivetran API.

        Args:
            connector_id (str): The Fivetran Connector ID.
            schema_name (str): The Fivetran Schema name.
            table_name (str): The Fivetran Table name.

        Returns:
            Dict[str, Any]: Parsed json data from the response to this request.
        """
        return self._make_connector_request(
            method="GET",
            endpoint=f"{connector_id}/schemas/{quote(schema_name, safe='')}/tables/{quote(table_name, safe='')}/columns",
        )

    def start_sync(self, connector_id: str) -> None:
        """Initiates a sync of a Fivetran connector.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.

        """
        request_fn = partial(
            self._make_connector_request, method="POST", endpoint=f"{connector_id}/force"
        )
        self._start_sync(request_fn=request_fn, connector_id=connector_id)

    def start_resync(
        self, connector_id: str, resync_parameters: Mapping[str, Sequence[str]] | None = None
    ) -> None:
        """Initiates a historical sync of all data for multiple schema tables within a Fivetran connector.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            resync_parameters (Optional[Dict[str, List[str]]]): Optional resync parameters to send to the Fivetran API.
                An example payload can be found here: https://fivetran.com/docs/rest-api/connectors#request_7
        """
        request_fn = partial(
            self._make_connector_request,
            method="POST",
            endpoint=(
                f"{connector_id}/schemas/tables/resync"
                if resync_parameters is not None
                else f"{connector_id}/resync"
            ),
            data=json.dumps(resync_parameters) if resync_parameters is not None else None,
        )
        self._start_sync(request_fn=request_fn, connector_id=connector_id)

    def _start_sync(self, request_fn: Callable[[], Mapping[str, Any]], connector_id: str) -> None:
        connector = FivetranConnector.from_connector_details(
            connector_details=self.get_connector_details(connector_id)
        )
        connector.validate_syncable()
        if self.disable_schedule_on_trigger:
            self._log.info(f"Disabling Fivetran sync schedule for connector {connector_id}.")
            self.update_schedule_type_for_connector(connector_id, "manual")
        request_fn()
        self._log.info(
            f"Sync initialized for connector {connector_id}. View this sync in the Fivetran"
            " UI: " + connector.url
        )

    def poll_sync(
        self,
        connector_id: str,
        previous_sync_completed_at: datetime,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        poll_timeout: float | None = None,
    ) -> Mapping[str, Any]:
        """Given a Fivetran connector and the timestamp at which the previous sync completed, poll
        until the next sync completes.

        The previous sync completion time is necessary because the only way to tell when a sync
        completes is when this value changes.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            previous_sync_completed_at (datetime.datetime): The datetime of the previous completed sync
                (successful or otherwise) for this connector, prior to running this method.
            poll_interval (float): The time (in seconds) that will be waited between successive polls.
            poll_timeout (float): The maximum time that will wait before this operation is timed
                out. By default, this will never time out.

        Returns:
            Dict[str, Any]: Parsed json data representing the API response.
        """
        poll_start = datetime.now()
        prev_poll_manual_reschedule = False
        while True:
            connector_details = self.get_connector_details(connector_id)
            connector = FivetranConnector.from_connector_details(
                connector_details=connector_details
            )
            self._log.info(f"Polled '{connector_id}'. Status: [{connector.sync_state}]")

            if connector.last_sync_completed_at > previous_sync_completed_at:
                break

            curr_poll_manual_reschedule = False
            if connector.is_rescheduled:
                rescheduled_at = parser.parse(connector.rescheduled_for)
                seconds_to_wait = max(
                    0,
                    (rescheduled_at - datetime.now(timezone.utc)).total_seconds(),
                )
                if self.retry_on_reschedule:
                    self._log.warning(
                        f"Connector '{connector_id}' was rescheduled by Fivetran to "
                        f"{connector.rescheduled_for} (likely due to quota limits). "
                        f"update_state={connector.update_state or ''}. "
                        f"Requesting retry in {seconds_to_wait:.0f}s. "
                        f"Logs: {connector.url}"
                    )
                    raise RetryRequested(
                        max_retries=FIVETRAN_QUOTA_RESCHEDULE_MAX_RETRIES,
                        seconds_to_wait=seconds_to_wait,
                    )
                elif (
                    connector.sync_state.lower() == "rescheduled"
                    and (connector.schedule_type or "").lower()
                    == FivetranConnectorScheduleType.MANUAL
                ):
                    # sync_state skips a stale rescheduled_for; two polls in a row skip a first
                    # poll that still shows the state from before the sync request.
                    if prev_poll_manual_reschedule:
                        raise Failure(
                            f"Connector '{connector_id}' was rescheduled by Fivetran to "
                            f"{connector.rescheduled_for} (likely due to quota limits). The "
                            "connector's schedule type is manual, so Fivetran will not run the "
                            "rescheduled sync. Set retry_on_reschedule=True to retry the sync "
                            "after the rescheduled time, or set the connector's schedule back to "
                            "auto (with disable_schedule_on_trigger=False so Dagster doesn't "
                            f"switch it to manual). Logs: {connector.url}"
                        )
                    curr_poll_manual_reschedule = True
                else:
                    self._log.info(
                        f"Connector '{connector_id}' was rescheduled by Fivetran to "
                        f"{connector.rescheduled_for} (likely due to quota limits). "
                        f"retry_on_reschedule=False, continuing to poll."
                    )
            prev_poll_manual_reschedule = curr_poll_manual_reschedule

            if poll_timeout and datetime.now() > poll_start + timedelta(seconds=poll_timeout):
                raise Failure(
                    f"Sync for connector '{connector_id}' timed out after "
                    f"{datetime.now() - poll_start}."
                )

            # Sleep for the configured time interval before polling again.
            time.sleep(poll_interval)

        if not connector.is_last_sync_successful:
            raise Failure(
                f"Sync for connector '{connector_id}' failed!",
                metadata={
                    "connector_details": MetadataValue.json(connector_details),
                    "log_url": MetadataValue.url(connector.url),
                },
            )
        return connector_details

    def sync_and_poll(
        self,
        connector_id: str,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        poll_timeout: float | None = None,
    ) -> FivetranOutput | None:
        """Initializes a sync operation for the given connector, and polls until it completes.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            poll_interval (float): The time (in seconds) that will be waited between successive polls.
            poll_timeout (float): The maximum time that will wait before this operation is timed
                out. By default, this will never time out.

        Returns:
            Optional[FivetranOutput]:
                Returns a :py:class:`~FivetranOutput` object containing details
                about the connector and the tables it synced. If the connector is not synced, None is returned.
        """
        return self._sync_and_poll(
            sync_fn=self.start_sync,
            connector_id=connector_id,
            poll_interval=poll_interval,
            poll_timeout=poll_timeout,
        )

    def resync_and_poll(
        self,
        connector_id: str,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        poll_timeout: float | None = None,
        resync_parameters: Mapping[str, Sequence[str]] | None = None,
    ) -> FivetranOutput | None:
        """Initializes a historical resync operation for the given connector, and polls until it completes.

        Args:
            connector_id (str): The Fivetran Connector ID. You can retrieve this value from the
                "Setup" tab of a given connector in the Fivetran UI.
            resync_parameters (Dict[str, List[str]]): The payload to send to the Fivetran API.
                This should be a dictionary with schema names as the keys and a list of tables
                to resync as the values.
            poll_interval (float): The time (in seconds) that will be waited between successive polls.
            poll_timeout (float): The maximum time that will wait before this operation is timed
                out. By default, this will never time out.

        Returns:
            Optional[FivetranOutput]:
                Returns a :py:class:`~FivetranOutput` object containing details
                about the connector and the tables it synced. If the connector is not synced, None is returned.
        """
        return self._sync_and_poll(
            sync_fn=partial(self.start_resync, resync_parameters=resync_parameters),
            connector_id=connector_id,
            poll_interval=poll_interval,
            poll_timeout=poll_timeout,
        )

    def _sync_and_poll(
        self,
        sync_fn: Callable,
        connector_id: str,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        poll_timeout: float | None = None,
    ) -> FivetranOutput | None:
        schema_config_details = self.get_schema_config_for_connector(connector_id)
        connector = FivetranConnector.from_connector_details(
            connector_details=self.get_connector_details(connector_id)
        )
        if connector.paused:
            self._log.warning(
                f"Cannot sync connector {connector.name} with ID {connector.id} because the connector is paused. "
                "Make sure the connector is enabled before syncing it."
            )
            return None
        sync_fn(connector_id=connector_id)
        final_details = self.poll_sync(
            connector_id=connector_id,
            previous_sync_completed_at=connector.last_sync_completed_at,
            poll_interval=poll_interval,
            poll_timeout=poll_timeout,
        )
        return FivetranOutput(connector_details=final_details, schema_config=schema_config_details)


class FivetranSyncConfig(Config):
    """Configuration for controlling Fivetran sync behavior.

    Attributes:
        resync: If True, performs a historical resync. If False, performs a normal sync.
        resync_parameters: Optional parameters to control which tables to resync.
            If not provided with resync=True, all tables will be resynced.
            Example: {"schema_name": ["table1", "table2"], "another_schema": ["table3"]}
    """

    resync: bool = Field(
        default=False,
        description="Whether to perform a historical resync instead of a normal sync",
    )
    resync_parameters: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Optional parameters to control which tables to resync. "
            "If not provided with resync=True, all tables will be resynced."
        ),
    )


class FivetranWorkspace(ConfigurableResource):
    """This class represents a Fivetran workspace and provides utilities
    to interact with Fivetran APIs.
    """

    account_id: str = Field(description="The Fivetran account ID.")
    api_key: str = Field(description="The Fivetran API key to use for this resource.")
    api_secret: str = Field(description="The Fivetran API secret to use for this resource.")
    snapshot_path: str | None = Field(
        default=None,
        description=(
            "Path to a snapshot file to load Fivetran data from,"
            "rather than fetching it from the Fivetran API."
        ),
    )
    request_max_retries: int = Field(
        default=3,
        description=(
            "The maximum number of times requests to the Fivetran API should be retried "
            "before failing."
        ),
    )
    request_retry_delay: float = Field(
        default=0.25,
        description="Time (in seconds) to wait between each request retry.",
    )
    request_backoff_factor: float = Field(
        default=1.0,
        description="Multiplier applied to the delay between retries. Set to >1 for exponential backoff.",
    )
    disable_schedule_on_trigger: bool | None = Field(
        default=None, description=DISABLE_SCHEDULE_ON_TRIGGER_DESCRIPTION
    )
    retry_on_reschedule: bool = Field(
        default=True,
        description=(
            "Whether to raise RetryRequested when Fivetran reschedules a sync "
            "due to quota limits. When False, polling continues until Fivetran runs "
            "the rescheduled sync, or raises Failure if the connector's schedule type "
            "is manual, since Fivetran never runs rescheduled syncs for manual "
            "connectors. Defaults to True."
        ),
    )

    @cached_property
    def _log(self) -> logging.Logger:
        return get_dagster_logger()

    @cached_property
    def snapshot(self) -> RepositoryLoadData | None:
        snapshot = None
        if self.snapshot_path and not os.getenv(FIVETRAN_SNAPSHOT_ENV_VAR_NAME):
            snapshot = deserialize_value(
                Path(self.snapshot_path).read_text(encoding="utf-8"), RepositoryLoadData
            )
        return snapshot

    @cached_method
    def get_client(self) -> FivetranClient:
        _warn_if_disable_schedule_on_trigger_unset(self.disable_schedule_on_trigger)
        return FivetranClient(
            api_key=self.api_key,
            api_secret=self.api_secret,
            request_max_retries=self.request_max_retries,
            request_retry_delay=self.request_retry_delay,
            request_backoff_factor=self.request_backoff_factor,
            disable_schedule_on_trigger=_resolve_disable_schedule_on_trigger(
                self.disable_schedule_on_trigger
            ),
            retry_on_reschedule=self.retry_on_reschedule,
        )

    @cached_method
    def fetch_fivetran_workspace_data(
        self,
    ) -> FivetranWorkspaceData:
        """Retrieves all Fivetran content from the workspace and returns it as a FivetranWorkspaceData object.

        Returns:
            FivetranWorkspaceData: A snapshot of the Fivetran workspace's content.
        """
        connectors_by_id = {}
        destinations_by_id = {}
        schema_configs_by_connector_id = {}

        client = self.get_client()
        groups = client.get_groups()["items"]

        if not groups:
            self._log.warning(
                "No Fivetran groups found. This may indicate that your API credentials lack "
                "permission to access any groups. Check your Fivetran RBAC settings "
                "to ensure your API key has access to the relevant groups."
            )

        for group in groups:
            group_id = group["id"]

            destination_details = client.get_destination_details(destination_id=group_id)
            destination = FivetranDestination.from_destination_details(
                destination_details=destination_details
            )

            destinations_by_id[destination.id] = destination

            connectors_details = client.list_connectors_for_group(group_id=group_id)
            for connector_details in connectors_details:
                connector = FivetranConnector.from_connector_details(
                    connector_details=connector_details,
                )
                # Broken is a transient state set by a failed sync, so those connectors are kept
                if not (connector.is_connected or connector.is_broken):
                    self._log.warning(
                        f"Ignoring connector `{connector.name}` with setup_state={connector.setup_state}. "
                        f"Dagster requires a connector to be set up before fetching its data."
                    )
                    continue

                schema_config_details = client.get_schema_config_for_connector(
                    connector_id=connector.id, raise_on_not_found_error=False
                )
                schema_config = (
                    FivetranSchemaConfig.from_schema_config_details(
                        schema_config_details=schema_config_details
                    )
                    if schema_config_details
                    else None
                )

                # A connector that has not been synced yet has no `schemas` field in its schema config.
                # Schemas are required for creating the asset definitions,
                # so connectors for which the schemas are missing are discarded.
                if not schema_config or not schema_config.has_schemas:
                    self._log.warning(
                        f"Ignoring connector `{connector.name}`. "
                        f"Dagster requires connector schema information to represent this connector, "
                        f"which is not available until this connector has been run for the first time."
                    )
                    continue

                if connector.is_broken:
                    self._log.warning(
                        f"Connector `{connector.name}` is broken. Its assets are still loaded; "
                        "the next successful sync will clear this state."
                    )

                connectors_by_id[connector.id] = connector
                schema_configs_by_connector_id[connector.id] = schema_config

        return FivetranWorkspaceData(
            connectors_by_id=connectors_by_id,
            destinations_by_id=destinations_by_id,
            schema_configs_by_connector_id=schema_configs_by_connector_id,
        )

    def get_or_fetch_workspace_data(
        self,
    ) -> FivetranWorkspaceData:
        """Retrieves all Fivetran content from the workspace using the FivetranWorkspaceDefsLoader
        and returns it as a FivetranWorkspaceData object. If the workspace data has already been fetched,
        the cached FivetranWorkspaceData object is returned.

        Returns:
            FivetranWorkspaceData: A snapshot of the Fivetran workspace's content.
        """
        return FivetranWorkspaceDefsLoader(
            workspace=self,
            translator=DagsterFivetranTranslator(),
            snapshot=self.snapshot,
        ).get_or_fetch_state()

    @cached_method
    def load_asset_specs(
        self,
        dagster_fivetran_translator: DagsterFivetranTranslator | None = None,
        connector_selector_fn: ConnectorSelectorFn | None = None,
    ) -> Sequence[AssetSpec]:
        """Returns a list of AssetSpecs representing the Fivetran content in the workspace.

        Args:
            dagster_fivetran_translator (Optional[DagsterFivetranTranslator], optional): The translator to use
                to convert Fivetran content into :py:class:`dagster.AssetSpec`.
                Defaults to :py:class:`DagsterFivetranTranslator`.
            connector_selector_fn (Optional[ConnectorSelectorFn]):
                A function that allows for filtering which Fivetran connector assets are created for.

        Returns:
            List[AssetSpec]: The set of assets representing the Fivetran content in the workspace.

        Examples:
            Loading the asset specs for a given Fivetran workspace:

            .. code-block:: python
                from dagster_fivetran import FivetranWorkspace, load_fivetran_asset_specs

                import dagster as dg

                fivetran_workspace = FivetranWorkspace(
                    account_id=dg.EnvVar("FIVETRAN_ACCOUNT_ID"),
                    api_key=dg.EnvVar("FIVETRAN_API_KEY"),
                    api_secret=dg.EnvVar("FIVETRAN_API_SECRET"),
                )

                fivetran_specs = fivetran_workspace.load_asset_specs()
                defs = dg.Definitions(assets=[*fivetran_specs], resources={"fivetran": fivetran_workspace}
        """
        dagster_fivetran_translator = dagster_fivetran_translator or DagsterFivetranTranslator()

        with self.process_config_and_initialize_cm() as initialized_workspace:
            return [
                spec.merge_attributes(
                    metadata={DAGSTER_FIVETRAN_TRANSLATOR_METADATA_KEY: dagster_fivetran_translator}
                )
                for spec in check.is_list(
                    FivetranWorkspaceDefsLoader(
                        workspace=initialized_workspace,
                        translator=dagster_fivetran_translator,
                        connector_selector_fn=connector_selector_fn,
                        snapshot=self.snapshot,
                    )
                    .build_defs()
                    .assets,
                    AssetSpec,
                )
            ]

    def _generate_materialization(
        self,
        fivetran_output: FivetranOutput,
        dagster_fivetran_translator: DagsterFivetranTranslator,
        connector: FivetranConnector,
        destination: FivetranDestination | None,
        asset_keys_by_table: Mapping[tuple[str, str, str], AssetKey],
    ):
        sync_completed_at = connector.last_sync_completed_at.timestamp()
        schema_config = FivetranSchemaConfig.from_schema_config_details(
            schema_config_details=fivetran_output.schema_config
        )

        for schema_source_name, schema in schema_config.schemas.items():
            if not schema.enabled:
                continue

            for table_source_name, table in schema.tables.items():
                if not table.enabled:
                    continue

                asset_key = asset_keys_by_table.get(
                    (connector.id, schema.name_in_destination, table.name_in_destination)
                )
                # Only tables missing from the assets def (e.g. enabled in Fivetran after the
                # last state refresh) are re-translated.
                if asset_key is None:
                    asset_key = dagster_fivetran_translator.get_asset_spec(
                        props=build_fivetran_connector_table_props(
                            connector=connector,
                            destination=destination,
                            schema_config=schema_config,
                            schema=schema,
                            table=table,
                        )
                    ).key

                yield AssetMaterialization(
                    asset_key=asset_key,
                    description=(
                        f"Table generated via Fivetran sync: {schema.name_in_destination}.{table.name_in_destination}"
                    ),
                    metadata={
                        **metadata_for_table(
                            as_dict(table),
                            get_fivetran_connector_url(fivetran_output.connector_details),
                            include_column_info=True,
                            database=destination.database if destination else None,
                            schema=schema.name_in_destination,
                            table=table.name_in_destination,
                            service=destination.service if destination else None,
                        ),
                        **FivetranMetadataSet(
                            connector_id=connector.id,
                            connector_name=connector.name,
                            destination_id=connector.destination_id,
                            destination_schema_name=schema.name_in_destination,
                            destination_table_name=table.name_in_destination,
                            source_schema_name=schema_source_name,
                            source_table_name=table_source_name,
                            sync_completed_at=sync_completed_at,
                        ),
                    },
                )

    def _materialize_fivetran_output(
        self,
        context: AssetExecutionContext,
        fivetran_output: FivetranOutput,
    ):
        assets_def = context.assets_def
        asset_keys_by_table = {}
        for spec in assets_def.specs:
            fivetran_metadata = FivetranMetadataSet.extract(spec.metadata)
            if (
                fivetran_metadata.connector_id
                and fivetran_metadata.destination_schema_name
                and fivetran_metadata.destination_table_name
            ):
                asset_keys_by_table[
                    (
                        fivetran_metadata.connector_id,
                        fivetran_metadata.destination_schema_name,
                        fivetran_metadata.destination_table_name,
                    )
                ] = spec.key

        connector = FivetranConnector.from_connector_details(
            connector_details=fivetran_output.connector_details
        )
        # The sync has already landed data, so a failed lookup only drops destination metadata.
        try:
            destination = FivetranDestination.from_destination_details(
                destination_details=self.get_client().get_destination_details(
                    destination_id=connector.destination_id
                )
            )
        except Failure as e:
            context.log.warning(
                f"Failed to fetch details for destination '{connector.destination_id}'. "
                f"Materializing without destination metadata. Error: {e}"
            )
            destination = None

        materialized_asset_keys = set()
        for materialization in self._generate_materialization(
            fivetran_output=fivetran_output,
            dagster_fivetran_translator=get_translator_from_fivetran_assets(assets_def),
            connector=connector,
            destination=destination,
            asset_keys_by_table=asset_keys_by_table,
        ):
            # Scan through all tables actually created, if it was expected then emit a MaterializeResult.
            # Otherwise, emit a runtime AssetMaterialization.
            if materialization.asset_key in context.selected_asset_keys:
                yield MaterializeResult(
                    asset_key=materialization.asset_key, metadata=materialization.metadata
                )
                materialized_asset_keys.add(materialization.asset_key)
            else:
                context.log.warning(
                    f"An unexpected asset was materialized: {materialization.asset_key}. "
                    f"Yielding a materialization event."
                )
                yield materialization

        unmaterialized_asset_keys = context.selected_asset_keys - materialized_asset_keys
        if unmaterialized_asset_keys:
            context.log.warning(f"Assets were not materialized: {unmaterialized_asset_keys}")

    @public
    def sync_and_poll(
        self,
        context: AssetExecutionContext,
        config: FivetranSyncConfig | None = None,
    ) -> FivetranEventIterator[AssetMaterialization | MaterializeResult]:
        """Executes a sync and poll process to materialize Fivetran assets.
            This method can only be used in the context of an asset execution.

        Args:
            context (AssetExecutionContext): The execution context
                from within `@fivetran_assets`.
            config (Optional[FivetranSyncConfig]): Optional configuration to control sync behavior.
                If config.resync is True, performs a historical resync instead of a normal sync.
                If config.resync_parameters is provided, only the specified tables will be resynced.

        Returns:
            Iterator[Union[AssetMaterialization, MaterializeResult]]: An iterator of MaterializeResult
                or AssetMaterialization.

        Examples:
            Normal sync (without config):

            .. code-block:: python

                from dagster import AssetExecutionContext
                from dagster_fivetran import FivetranWorkspace, fivetran_assets

                @fivetran_assets(connector_id="my_connector", workspace=fivetran_workspace)
                def my_fivetran_assets(context: AssetExecutionContext, fivetran: FivetranWorkspace):
                    yield from fivetran.sync_and_poll(context=context)

            Historical resync of specific tables (config passed at runtime):

            .. code-block:: python

                from dagster import AssetExecutionContext
                from dagster_fivetran import FivetranWorkspace, FivetranSyncConfig, fivetran_assets

                @fivetran_assets(connector_id="my_connector", workspace=fivetran_workspace)
                def my_fivetran_assets(
                    context: AssetExecutionContext,
                    fivetran: FivetranWorkspace,
                    config: FivetranSyncConfig,
                ):
                    # When materializing, pass config with:
                    # resync=True
                    # resync_parameters={"schema_name": ["table1", "table2"]}
                    yield from fivetran.sync_and_poll(context=context, config=config)

            Full historical resync (config passed at runtime):

            .. code-block:: python

                from dagster import AssetExecutionContext
                from dagster_fivetran import FivetranWorkspace, FivetranSyncConfig, fivetran_assets

                @fivetran_assets(connector_id="my_connector", workspace=fivetran_workspace)
                def my_fivetran_assets(
                    context: AssetExecutionContext,
                    fivetran: FivetranWorkspace,
                    config: FivetranSyncConfig,
                ):
                    # When materializing, pass config with resync=True to resync all tables
                    yield from fivetran.sync_and_poll(context=context, config=config)
        """
        if config and config.resync:
            return FivetranEventIterator(
                events=self._resync_and_poll(
                    context=context, resync_parameters=config.resync_parameters
                ),
                fivetran_workspace=self,
                context=context,
            )
        else:
            return FivetranEventIterator(
                events=self._sync_and_poll(context=context),
                fivetran_workspace=self,
                context=context,
            )

    def _sync_and_poll(self, context: AssetExecutionContext):
        assets_def = context.assets_def
        connector_id = next(
            check.not_none(FivetranMetadataSet.extract(spec.metadata).connector_id)
            for spec in assets_def.specs
        )

        client = self.get_client()
        fivetran_output = client.sync_and_poll(
            connector_id=connector_id,
        )

        # The FivetranOutput is None if the connector hasn't been synced
        if not fivetran_output:
            context.log.warning(
                f"The connector with ID {connector_id} is currently paused and so it has not been synced. "
                f"Make sure that your connector is enabled before syncing it with Dagster."
            )
            return

        yield from self._materialize_fivetran_output(
            context=context, fivetran_output=fivetran_output
        )

    def _resync_and_poll(
        self,
        context: AssetExecutionContext,
        resync_parameters: Mapping[str, Sequence[str]] | None = None,
    ):
        assets_def = context.assets_def
        connector_id = next(
            check.not_none(FivetranMetadataSet.extract(spec.metadata).connector_id)
            for spec in assets_def.specs
        )

        client = self.get_client()
        fivetran_output = client.resync_and_poll(
            connector_id=connector_id,
            resync_parameters=resync_parameters,
        )

        # The FivetranOutput is None if the connector hasn't been synced
        if not fivetran_output:
            context.log.warning(
                f"The connector with ID {connector_id} is currently paused and so it has not been resynced. "
                f"Make sure that your connector is enabled before resyncing it with Dagster."
            )
            return

        yield from self._materialize_fivetran_output(
            context=context, fivetran_output=fivetran_output
        )


def load_fivetran_asset_specs(
    workspace: FivetranWorkspace,
    dagster_fivetran_translator: DagsterFivetranTranslator | None = None,
    connector_selector_fn: ConnectorSelectorFn | None = None,
) -> Sequence[AssetSpec]:
    """Returns a list of AssetSpecs representing the Fivetran content in the workspace.

    Args:
        workspace (FivetranWorkspace): The Fivetran workspace to fetch assets from.
        dagster_fivetran_translator (Optional[DagsterFivetranTranslator], optional): The translator to use
            to convert Fivetran content into :py:class:`dagster.AssetSpec`.
            Defaults to :py:class:`DagsterFivetranTranslator`.
        connector_selector_fn (Optional[ConnectorSelectorFn]):
                A function that allows for filtering which Fivetran connector assets are created for.

    Returns:
        List[AssetSpec]: The set of assets representing the Fivetran content in the workspace.

    Examples:
        Loading the asset specs for a given Fivetran workspace:

        .. code-block:: python

            from dagster_fivetran import FivetranWorkspace, load_fivetran_asset_specs

            import dagster as dg

            fivetran_workspace = FivetranWorkspace(
                account_id=dg.EnvVar("FIVETRAN_ACCOUNT_ID"),
                api_key=dg.EnvVar("FIVETRAN_API_KEY"),
                api_secret=dg.EnvVar("FIVETRAN_API_SECRET"),
            )

            fivetran_specs = load_fivetran_asset_specs(fivetran_workspace)
            defs = dg.Definitions(assets=[*fivetran_specs], resources={"fivetran": fivetran_workspace}
    """
    return workspace.load_asset_specs(
        dagster_fivetran_translator=dagster_fivetran_translator,
        connector_selector_fn=connector_selector_fn,
    )


@record
class FivetranWorkspaceDefsLoader(StateBackedDefinitionsLoader[FivetranWorkspaceData]):
    workspace: FivetranWorkspace
    translator: DagsterFivetranTranslator
    connector_selector_fn: ConnectorSelectorFn | None = None
    snapshot: RepositoryLoadData | None = None

    @property
    def defs_key(self) -> str:
        return f"{FIVETRAN_RECONSTRUCTION_METADATA_KEY_PREFIX}/{self.workspace.account_id}"

    def fetch_state(self) -> FivetranWorkspaceData:
        if self.snapshot and self.defs_key in self.snapshot.reconstruction_metadata:
            return deserialize_value(self.snapshot.reconstruction_metadata[self.defs_key])  # type: ignore
        return self.workspace.fetch_fivetran_workspace_data()

    def defs_from_state(self, state: FivetranWorkspaceData) -> Definitions:
        all_asset_specs = [
            self.translator.get_asset_spec(props)
            for props in state.to_workspace_data_selection(
                connector_selector_fn=self.connector_selector_fn
            ).to_fivetran_connector_table_props_data()
        ]

        return Definitions(assets=all_asset_specs)
