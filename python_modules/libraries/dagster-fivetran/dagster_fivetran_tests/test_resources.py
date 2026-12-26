import re
import warnings
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest
import responses
from dagster import AssetExecutionContext, AssetKey, Failure, RetryRequested, asset
from dagster._config.field_utils import EnvVar
from dagster._core.definitions.materialize import materialize
from dagster._core.definitions.metadata.metadata_set import TableMetadataSet
from dagster._core.test_utils import environ
from dagster._vendored.dateutil import parser
from dagster_fivetran import FivetranOutput, FivetranSyncConfig, FivetranWorkspace, fivetran_assets
from dagster_fivetran.resources import FIVETRAN_QUOTA_RESCHEDULE_MAX_RETRIES, FivetranResource
from dagster_fivetran.translator import (
    MIN_TIME_STR,
    DagsterFivetranTranslator,
    FivetranConnectorSetupStateType,
    FivetranConnectorTableProps,
)

from dagster_fivetran_tests.conftest import (
    FIVETRAN_API_BASE,
    FIVETRAN_API_VERSION,
    SAMPLE_SCHEMA_CONFIG_FOR_CONNECTOR,
    SAMPLE_SUCCESS_MESSAGE,
    TEST_ACCOUNT_ID,
    TEST_API_KEY,
    TEST_API_SECRET,
    TEST_DESTINATION_DATABASE,
    TEST_DESTINATION_SERVICE,
    TEST_MAX_TIME_STR,
    TEST_PREVIOUS_MAX_TIME_STR,
    TEST_SCHEMA_NAME,
    TEST_TABLE_NAME,
    get_fivetran_connector_api_url,
    get_sample_connection_details,
    list_connectors_for_group_sample,
)


def test_basic_resource_request(
    connector_id: str,
    destination_id: str,
    group_id: str,
    all_api_mocks: responses.RequestsMock,
) -> None:
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )
    client = resource.get_client()

    # fetch workspace data calls
    client.list_connectors_for_group(group_id=group_id)
    client.get_destination_details(destination_id=destination_id)
    client.get_groups()
    client.get_schema_config_for_connector(connector_id=connector_id)

    assert len(all_api_mocks.calls) == 4
    assert "Basic" in all_api_mocks.calls[0].request.headers["Authorization"]
    assert group_id in all_api_mocks.calls[0].request.url
    assert destination_id in all_api_mocks.calls[1].request.url
    assert "groups" in all_api_mocks.calls[2].request.url
    assert f"{connector_id}/schemas" in all_api_mocks.calls[3].request.url

    # connector details calls
    all_api_mocks.calls.reset()
    client.get_connector_details(connector_id=connector_id)
    client.update_schedule_type_for_connector(connector_id=connector_id, schedule_type="auto")

    assert len(all_api_mocks.calls) == 2
    assert connector_id in all_api_mocks.calls[0].request.url
    assert connector_id in all_api_mocks.calls[1].request.url
    assert all_api_mocks.calls[1].request.method == "PATCH"

    # columns config calls
    all_api_mocks.calls.reset()
    client.get_columns_config_for_table(
        connector_id=connector_id, schema_name=TEST_SCHEMA_NAME, table_name=TEST_TABLE_NAME
    )
    assert len(all_api_mocks.calls) == 1
    assert (
        f"{connector_id}/schemas/{TEST_SCHEMA_NAME}/tables/{TEST_TABLE_NAME}/columns"
        in all_api_mocks.calls[0].request.url
    )

    # sync calls
    all_api_mocks.calls.reset()
    client.start_sync(connector_id=connector_id)
    assert len(all_api_mocks.calls) == 3
    assert f"{connector_id}/force" in all_api_mocks.calls[2].request.url

    # resync calls
    all_api_mocks.calls.reset()
    client.start_resync(connector_id=connector_id, resync_parameters=None)
    assert len(all_api_mocks.calls) == 3
    assert f"{connector_id}/resync" in all_api_mocks.calls[2].request.url

    # resync calls with parameters
    all_api_mocks.calls.reset()
    client.start_resync(connector_id=connector_id, resync_parameters={"property1": ["string"]})
    assert len(all_api_mocks.calls) == 3
    assert f"{connector_id}/schemas/tables/resync" in all_api_mocks.calls[2].request.url

    # poll calls
    # Succeeded poll
    all_api_mocks.calls.reset()
    client.poll_sync(
        connector_id=connector_id,
        previous_sync_completed_at=parser.parse(MIN_TIME_STR),
    )
    assert len(all_api_mocks.calls) == 1

    # Timed out poll
    all_api_mocks.calls.reset()
    with pytest.raises(Failure, match=f"Sync for connector '{connector_id}' timed out"):
        client.poll_sync(
            connector_id=connector_id,
            # The poll process will time out because the value of
            # `FivetranConnector.last_sync_completed_at` does not change in the test
            previous_sync_completed_at=parser.parse(TEST_MAX_TIME_STR),
            poll_timeout=2,
            poll_interval=1,
        )

    # Failed poll
    all_api_mocks.calls.reset()
    # Replace the mock API call and set `failed_at` as more recent that `succeeded_at`
    all_api_mocks.replace(
        method_or_response=responses.GET,
        url=get_fivetran_connector_api_url(connector_id),
        json=get_sample_connection_details(
            succeeded_at=TEST_PREVIOUS_MAX_TIME_STR, failed_at=TEST_MAX_TIME_STR
        ),
        status=200,
    )
    with pytest.raises(Failure, match=f"Sync for connector '{connector_id}' failed!"):
        client.poll_sync(
            connector_id=connector_id,
            previous_sync_completed_at=parser.parse(MIN_TIME_STR),
            poll_timeout=2,
            poll_interval=1,
        )


def test_list_connectors_for_group_cursor(connector_id: str, group_id: str):
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )
    client = resource.get_client()

    setup_state = FivetranConnectorSetupStateType.CONNECTED.value

    # Create mock responses to mock API behavior for the "list connectors for group" endpoint
    def _mock_interaction():
        with responses.RequestsMock() as response:
            # initial state, a cursor is returned, we will do a second call
            response.add(
                method=responses.GET,
                url=f"{FIVETRAN_API_BASE}/{FIVETRAN_API_VERSION}/groups/{group_id}/connectors",
                json=list_connectors_for_group_sample(
                    setup_state=setup_state, next_cursor="some_cursor"
                ),
                status=200,
            )
            # final state, no cursor so we break after the second call
            response.add(
                method=responses.GET,
                url=f"{FIVETRAN_API_BASE}/{FIVETRAN_API_VERSION}/groups/{group_id}/connectors",
                json=list_connectors_for_group_sample(setup_state=setup_state, next_cursor=None),
                status=200,
            )
            connectors = client.list_connectors_for_group(group_id=group_id)
            assert len(response.calls) == 2
            assert "cursor=some_cursor" in cast("str", response.calls[1].request.url)
            return connectors

    assert len(cast("list", _mock_interaction())) == 2


def test_get_groups_cursor(group_id: str):
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )
    client = resource.get_client()

    def _groups_page(page_group_id: str, next_cursor: str | None = None) -> dict:
        return {
            "code": "Success",
            "message": "Operation performed.",
            "data": {
                "items": [{"id": page_group_id, "name": page_group_id}],
                **({"next_cursor": next_cursor} if next_cursor else {}),
            },
        }

    with responses.RequestsMock() as response:
        # initial state, a cursor is returned, we will do a second call
        response.add(
            method=responses.GET,
            url=f"{FIVETRAN_API_BASE}/{FIVETRAN_API_VERSION}/groups",
            json=_groups_page(group_id, next_cursor="some_cursor"),
            status=200,
        )
        # final state, no cursor so we break after the second call
        response.add(
            method=responses.GET,
            url=f"{FIVETRAN_API_BASE}/{FIVETRAN_API_VERSION}/groups",
            json=_groups_page("other_group_id"),
            status=200,
        )
        groups = client.get_groups()["items"]

        assert len(response.calls) == 2
        assert "cursor=some_cursor" in cast("str", response.calls[1].request.url)

    assert [group["id"] for group in groups] == [group_id, "other_group_id"]


@pytest.mark.parametrize(
    "method, n_polls, succeed_at_end",
    [
        ("sync_and_poll", 0, True),
        ("sync_and_poll", 0, False),
        ("sync_and_poll", 4, True),
        ("sync_and_poll", 4, False),
        ("sync_and_poll", 30, True),
        ("resync_and_poll", 0, True),
        ("resync_and_poll", 0, False),
        ("resync_and_poll", 4, True),
        ("resync_and_poll", 4, False),
        ("resync_and_poll", 30, True),
    ],
    ids=[
        "sync_short_success",
        "sync_short_failure",
        "sync_medium_success",
        "sync_medium_failure",
        "sync_long_success",
        "resync_short_success",
        "resync_short_failure",
        "resync_medium_success",
        "resync_medium_failure",
        "resync_long_success",
    ],
)
def test_sync_and_poll_client_methods(method, n_polls, succeed_at_end, connector_id):
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )
    client = resource.get_client()

    test_connector_api_url = get_fivetran_connector_api_url(connector_id)
    test_sync_api_url = (
        f"{test_connector_api_url}/force"
        if method == "sync_and_poll"
        else f"{test_connector_api_url}/resync"
    )

    test_succeeded_at = TEST_MAX_TIME_STR
    test_failed_at = TEST_PREVIOUS_MAX_TIME_STR
    # Set `failed_at` as more recent that `succeeded_at` if the sync and poll process is expected to fail
    if not succeed_at_end:
        test_succeeded_at = TEST_PREVIOUS_MAX_TIME_STR
        test_failed_at = TEST_MAX_TIME_STR

    # Create mock responses to mock full sync and poll behavior, used only in this test
    def _mock_interaction():
        with responses.RequestsMock() as response:
            response.add(
                responses.GET,
                f"{test_connector_api_url}/schemas",
                json=SAMPLE_SCHEMA_CONFIG_FOR_CONNECTOR,
            )
            response.add(responses.PATCH, test_connector_api_url, json=SAMPLE_SUCCESS_MESSAGE)
            response.add(responses.POST, test_sync_api_url, json=SAMPLE_SUCCESS_MESSAGE)
            # initial state
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=MIN_TIME_STR, failed_at=MIN_TIME_STR
                ),
            )
            # n polls before updating
            for _ in range(n_polls):
                response.add(
                    responses.GET,
                    test_connector_api_url,
                    json=get_sample_connection_details(
                        succeeded_at=MIN_TIME_STR, failed_at=MIN_TIME_STR
                    ),
                )
            # final state will be updated
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=test_succeeded_at, failed_at=test_failed_at
                ),
            )
            test_method = getattr(client, method)
            return test_method(connector_id, poll_interval=0.1)

    if succeed_at_end:
        assert _mock_interaction() == FivetranOutput(
            connector_details=get_sample_connection_details(
                succeeded_at=test_succeeded_at, failed_at=test_failed_at
            )["data"],
            schema_config=SAMPLE_SCHEMA_CONFIG_FOR_CONNECTOR["data"],
        )
    else:
        with pytest.raises(Failure, match="failed!"):
            _mock_interaction()


@pytest.mark.parametrize(
    "method",
    [
        "sync_and_poll",
        "resync_and_poll",
    ],
    ids=[
        "sync_paused_connector",
        "resync_paused_connector",
    ],
)
def test_sync_and_poll_client_methods_with_paused_connector(method, connector_id):
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )
    client = resource.get_client()

    test_connector_api_url = get_fivetran_connector_api_url(connector_id)

    # Create mock responses to mock sync and poll behavior with a paused connector
    def _mock_interaction():
        with responses.RequestsMock() as response:
            response.add(
                responses.GET,
                f"{test_connector_api_url}/schemas",
                json=SAMPLE_SCHEMA_CONFIG_FOR_CONNECTOR,
            )
            # initial state
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=MIN_TIME_STR, failed_at=MIN_TIME_STR, paused=True
                ),
            )
            test_method = getattr(client, method)
            return test_method(connector_id, poll_interval=0.1)

    assert _mock_interaction() is None


def test_start_sync_connector_setup_states(connector_id: str) -> None:
    client = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID,
        api_key=TEST_API_KEY,
        api_secret=TEST_API_SECRET,
        disable_schedule_on_trigger=False,
    ).get_client()
    test_connector_api_url = get_fivetran_connector_api_url(connector_id)

    def _connection_details(setup_state: str, paused: bool = False) -> dict[str, Any]:
        details = dict(
            get_sample_connection_details(
                succeeded_at=MIN_TIME_STR, failed_at=MIN_TIME_STR, paused=paused
            )
        )
        data = details["data"]
        details["data"] = {**data, "status": {**data["status"], "setup_state": setup_state}}
        return details

    # A broken connector is force-synced, since a successful sync is what clears the broken state
    with responses.RequestsMock() as response:
        response.add(
            responses.GET,
            test_connector_api_url,
            json=_connection_details(FivetranConnectorSetupStateType.BROKEN.value),
        )
        response.add(responses.POST, f"{test_connector_api_url}/force", json=SAMPLE_SUCCESS_MESSAGE)
        client.start_sync(connector_id)
        assert response.calls[-1].request.method == "POST"
        assert response.calls[-1].request.url == f"{test_connector_api_url}/force"

    # Paused connectors and any setup state other than connected or broken are refused,
    # and the error reports the actual state
    for details, match in [
        (
            _connection_details(FivetranConnectorSetupStateType.INCOMPLETE.value),
            "setup_state=incomplete, sync_state=scheduled",
        ),
        (_connection_details("some_unknown_state"), "setup_state=some_unknown_state"),
        (
            _connection_details(FivetranConnectorSetupStateType.CONNECTED.value, paused=True),
            "paused=True, setup_state=connected",
        ),
    ]:
        with responses.RequestsMock() as response:
            response.add(responses.GET, test_connector_api_url, json=details)
            with pytest.raises(Failure, match=match):
                client.start_sync(connector_id)
            assert len(response.calls) == 1


def test_fivetran_sync_and_poll_materialization_method(
    connector_id: str,
    fetch_workspace_data_api_mocks: responses.RequestsMock,
    sync_and_poll: MagicMock,
    capsys: pytest.CaptureFixture,
) -> None:
    with environ({"FIVETRAN_API_KEY": TEST_API_KEY, "FIVETRAN_API_SECRET": TEST_API_SECRET}):
        workspace = FivetranWorkspace(
            account_id=TEST_ACCOUNT_ID,
            api_key=EnvVar("FIVETRAN_API_KEY"),
            api_secret=EnvVar("FIVETRAN_API_SECRET"),
        )

        @fivetran_assets(connector_id=connector_id, workspace=workspace, name=connector_id)
        def my_fivetran_assets(context: AssetExecutionContext, fivetran: FivetranWorkspace):
            yield from fivetran.sync_and_poll(context=context)

        # Mocked FivetranClient.sync_and_poll returns API response where all connector tables are expected
        result = materialize(
            [my_fivetran_assets],
            resources={"fivetran": workspace},
        )
        assert result.success
        asset_materializations = [
            event
            for event in result.events_for_node(connector_id)
            if event.event_type_value == "ASSET_MATERIALIZATION"
        ]
        assert len(asset_materializations) == 4
        materialized_asset_keys = {
            asset_materialization.asset_key for asset_materialization in asset_materializations
        }
        assert len(materialized_asset_keys) == 4
        assert my_fivetran_assets.keys == materialized_asset_keys

        # Mocked FivetranClient.sync_and_poll returns API response
        # where one expected table is missing and an unexpected table is present
        result = materialize(
            [my_fivetran_assets],
            resources={"fivetran": workspace},
        )

        assert result.success
        asset_materializations = [
            event
            for event in result.events_for_node(connector_id)
            if event.event_type_value == "ASSET_MATERIALIZATION"
        ]
        assert len(asset_materializations) == 4
        materialized_asset_keys = {
            asset_materialization.asset_key for asset_materialization in asset_materializations
        }
        assert len(materialized_asset_keys) == 4
        assert my_fivetran_assets.keys != materialized_asset_keys
        assert (
            AssetKey(["schema_name_in_destination_1", "another_table_name_in_destination_1"])
            in materialized_asset_keys
        )
        assert (
            AssetKey(["schema_name_in_destination_1", "table_name_in_destination_1"])
            not in materialized_asset_keys
        )

        captured = capsys.readouterr()
        assert re.search(
            r"dagster - WARNING - (?s:.)+ - An unexpected asset was materialized", captured.err
        )
        assert re.search(
            r"dagster - WARNING - (?s:.)+ - Assets were not materialized", captured.err
        )

        # Mocked FivetranClient.sync_and_poll returns None if the connector is paused
        result = materialize(
            [my_fivetran_assets],
            resources={"fivetran": workspace},
        )
        assert result.success
        asset_materializations = [
            event
            for event in result.events_for_node(connector_id)
            if event.event_type_value == "ASSET_MATERIALIZATION"
        ]
        assert len(asset_materializations) == 0

        captured = capsys.readouterr()
        assert re.search(
            r"dagster - WARNING - (?s:.)+ - The connector with ID (?s:.)+ has not been synced.",
            captured.err,
        )


def test_fivetran_sync_and_poll_with_translator_using_destination_props(
    connector_id: str,
    fetch_workspace_data_api_mocks: responses.RequestsMock,
    sync_and_poll: MagicMock,
    capsys: pytest.CaptureFixture,
) -> None:
    class DatabasePrefixTranslator(DagsterFivetranTranslator):
        def get_asset_spec(self, props: FivetranConnectorTableProps):  # pyright: ignore[reportIncompatibleMethodOverride]
            spec = super().get_asset_spec(props)
            assert props.database is not None
            return spec.replace_attributes(key=spec.key.with_prefix(props.database))

    workspace = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )

    @fivetran_assets(
        connector_id=connector_id,
        workspace=workspace,
        name=connector_id,
        dagster_fivetran_translator=DatabasePrefixTranslator(),
    )
    def my_fivetran_assets(context: AssetExecutionContext, fivetran: FivetranWorkspace):
        yield from fivetran.sync_and_poll(context=context)

    assert all(key.path[0] == TEST_DESTINATION_DATABASE for key in my_fivetran_assets.keys)

    # All synced tables are in the assets def: keys come from the specs and match the selection
    result = materialize([my_fivetran_assets], resources={"fivetran": workspace})
    assert result.success
    materializations = result.asset_materializations_for_node(connector_id)
    assert {m.asset_key for m in materializations} == my_fivetran_assets.keys
    for m in materializations:
        table_metadata = TableMetadataSet.extract(m.metadata)
        assert table_metadata.storage_kind == TEST_DESTINATION_SERVICE
        assert (table_metadata.table_name or "").startswith(f"{TEST_DESTINATION_DATABASE}.")
    assert not re.search(r"An unexpected asset was materialized", capsys.readouterr().err)

    # The second mocked sync output has a table missing from the assets def; it is translated
    # with complete props, using the destination fetched once for the run
    def destination_request_count() -> int:
        return sum(
            "/destinations/" in call.request.url for call in fetch_workspace_data_api_mocks.calls
        )

    destination_requests_before = destination_request_count()
    result = materialize([my_fivetran_assets], resources={"fivetran": workspace})
    assert result.success
    assert sync_and_poll.call_count == 2
    assert destination_request_count() == destination_requests_before + 1
    fallback_key = AssetKey(
        [
            TEST_DESTINATION_DATABASE,
            "schema_name_in_destination_1",
            "another_table_name_in_destination_1",
        ]
    )
    assert fallback_key not in my_fivetran_assets.keys
    assert fallback_key in {
        m.asset_key for m in result.asset_materializations_for_node(connector_id)
    }
    assert f"An unexpected asset was materialized: {fallback_key}" in capsys.readouterr().err


def test_fivetran_sync_and_poll_destination_fetch_failure(
    connector_id: str,
    fetch_workspace_data_api_mocks: responses.RequestsMock,
    sync_and_poll: MagicMock,
    capsys: pytest.CaptureFixture,
) -> None:
    workspace = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )

    @fivetran_assets(connector_id=connector_id, workspace=workspace, name=connector_id)
    def my_fivetran_assets(context: AssetExecutionContext, fivetran: FivetranWorkspace):
        yield from fivetran.sync_and_poll(context=context)

    # The sync has landed, so a failed destination lookup still materializes the selected assets
    with patch(
        "dagster_fivetran.resources.FivetranClient.get_destination_details",
        side_effect=Failure("destination lookup failed"),
    ):
        result = materialize([my_fivetran_assets], resources={"fivetran": workspace})

    assert result.success
    materializations = result.asset_materializations_for_node(connector_id)
    assert {m.asset_key for m in materializations} == my_fivetran_assets.keys
    for m in materializations:
        assert TableMetadataSet.extract(m.metadata).storage_kind is None
    assert "Materializing without destination metadata" in capsys.readouterr().err


def test_fivetran_resync_and_poll_materialization_method(
    connector_id: str,
    fetch_workspace_data_api_mocks: responses.RequestsMock,
    resync_and_poll: MagicMock,
    capsys: pytest.CaptureFixture,
) -> None:
    with environ({"FIVETRAN_API_KEY": TEST_API_KEY, "FIVETRAN_API_SECRET": TEST_API_SECRET}):
        workspace = FivetranWorkspace(
            account_id=TEST_ACCOUNT_ID,
            api_key=EnvVar("FIVETRAN_API_KEY"),
            api_secret=EnvVar("FIVETRAN_API_SECRET"),
        )

        @fivetran_assets(connector_id=connector_id, workspace=workspace, name=connector_id)
        def my_fivetran_assets(
            context: AssetExecutionContext,
            fivetran: FivetranWorkspace,
            config: FivetranSyncConfig,
        ):
            yield from fivetran.sync_and_poll(context=context, config=config)

        # Mocked FivetranClient.resync_and_poll returns API response where all connector tables are expected
        result = materialize(
            [my_fivetran_assets],
            resources={"fivetran": workspace},
            run_config={"ops": {connector_id: {"config": {"resync": True}}}},
        )
        assert result.success
        asset_materializations = [
            event
            for event in result.events_for_node(connector_id)
            if event.event_type_value == "ASSET_MATERIALIZATION"
        ]
        assert len(asset_materializations) == 4
        materialized_asset_keys = {
            asset_materialization.asset_key for asset_materialization in asset_materializations
        }
        assert len(materialized_asset_keys) == 4
        assert my_fivetran_assets.keys == materialized_asset_keys

        # Mocked FivetranClient.resync_and_poll returns API response
        # where one expected table is missing and an unexpected table is present
        result = materialize(
            [my_fivetran_assets],
            resources={"fivetran": workspace},
            run_config={"ops": {connector_id: {"config": {"resync": True}}}},
        )

        assert result.success
        asset_materializations = [
            event
            for event in result.events_for_node(connector_id)
            if event.event_type_value == "ASSET_MATERIALIZATION"
        ]
        assert len(asset_materializations) == 4
        materialized_asset_keys = {
            asset_materialization.asset_key for asset_materialization in asset_materializations
        }
        assert len(materialized_asset_keys) == 4
        assert my_fivetran_assets.keys != materialized_asset_keys
        assert (
            AssetKey(["schema_name_in_destination_1", "another_table_name_in_destination_1"])
            in materialized_asset_keys
        )
        assert (
            AssetKey(["schema_name_in_destination_1", "table_name_in_destination_1"])
            not in materialized_asset_keys
        )

        captured = capsys.readouterr()
        assert re.search(
            r"dagster - WARNING - (?s:.)+ - An unexpected asset was materialized", captured.err
        )
        assert re.search(
            r"dagster - WARNING - (?s:.)+ - Assets were not materialized", captured.err
        )

        # Mocked FivetranClient.resync_and_poll returns None if the connector is paused
        result = materialize(
            [my_fivetran_assets],
            resources={"fivetran": workspace},
            run_config={"ops": {connector_id: {"config": {"resync": True}}}},
        )
        assert result.success
        asset_materializations = [
            event
            for event in result.events_for_node(connector_id)
            if event.event_type_value == "ASSET_MATERIALIZATION"
        ]
        assert len(asset_materializations) == 0

        captured = capsys.readouterr()
        assert re.search(
            r"dagster - WARNING - (?s:.)+ - The connector with ID (?s:.)+ has not been resynced.",
            captured.err,
        )


def test_fivetran_resync_and_poll_with_resync_parameters(
    connector_id: str,
    fetch_workspace_data_api_mocks: responses.RequestsMock,
    resync_and_poll: MagicMock,
) -> None:
    with environ({"FIVETRAN_API_KEY": TEST_API_KEY, "FIVETRAN_API_SECRET": TEST_API_SECRET}):
        workspace = FivetranWorkspace(
            account_id=TEST_ACCOUNT_ID,
            api_key=EnvVar("FIVETRAN_API_KEY"),
            api_secret=EnvVar("FIVETRAN_API_SECRET"),
        )

        @fivetran_assets(connector_id=connector_id, workspace=workspace, name=connector_id)
        def my_fivetran_assets(
            context: AssetExecutionContext,
            fivetran: FivetranWorkspace,
            config: FivetranSyncConfig,
        ):
            yield from fivetran.sync_and_poll(context=context, config=config)

        result = materialize(
            [my_fivetran_assets],
            resources={"fivetran": workspace},
            run_config={
                "ops": {
                    connector_id: {
                        "config": {
                            "resync": True,
                            "resync_parameters": {
                                "schema_name_in_destination_1": ["table_name_in_destination_1"],
                            },
                        }
                    }
                }
            },
        )
        assert result.success

        # Verify resync_and_poll was called with the correct parameters
        resync_and_poll.assert_called_with(
            connector_id=connector_id,
            resync_parameters={"schema_name_in_destination_1": ["table_name_in_destination_1"]},
        )


def test_poll_sync_rescheduled_connector(connector_id: str) -> None:
    """Test that poll_sync raises RetryRequested when Fivetran reschedules a sync due to quota limits."""
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )
    client = resource.get_client()

    test_connector_api_url = get_fivetran_connector_api_url(connector_id)

    # The rescheduled_for time is after the previous sync completion (MIN_TIME_STR),
    # indicating Fivetran has rescheduled the sync (e.g., due to quota limits).
    # Use a far-future time so seconds_to_wait is positive.
    rescheduled_time = "2099-06-01T12:00:00.000000Z"

    def _mock_interaction():
        with responses.RequestsMock() as response:
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=MIN_TIME_STR,
                    failed_at=MIN_TIME_STR,
                    rescheduled_for=rescheduled_time,
                ),
            )
            client.poll_sync(
                connector_id=connector_id,
                previous_sync_completed_at=parser.parse(MIN_TIME_STR),
                poll_timeout=2,
                poll_interval=0.1,
            )

    with pytest.raises(RetryRequested) as exc_info:
        _mock_interaction()

    retry = exc_info.value
    assert retry.max_retries == FIVETRAN_QUOTA_RESCHEDULE_MAX_RETRIES
    assert retry.seconds_to_wait is not None
    assert retry.seconds_to_wait > 0


def test_poll_sync_rescheduled_for_in_past_is_ignored(connector_id: str) -> None:
    """Test that a rescheduled_for timestamp in the past (before previous sync) is ignored."""
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )
    client = resource.get_client()

    test_connector_api_url = get_fivetran_connector_api_url(connector_id)

    # rescheduled_for is before the previous_sync_completed_at, so it should be ignored
    old_rescheduled_time = "0001-01-01 00:00:00+00"

    def _mock_interaction():
        with responses.RequestsMock() as response:
            # First poll: sync not yet completed, rescheduled_for is old
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=MIN_TIME_STR,
                    failed_at=MIN_TIME_STR,
                    rescheduled_for=old_rescheduled_time,
                ),
            )
            # Second poll: sync completed successfully
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=TEST_MAX_TIME_STR,
                    failed_at=TEST_PREVIOUS_MAX_TIME_STR,
                ),
            )
            return client.poll_sync(
                connector_id=connector_id,
                previous_sync_completed_at=parser.parse(MIN_TIME_STR),
                poll_interval=0.1,
            )

    # Should succeed without raising
    result = _mock_interaction()
    assert result is not None
    assert result["id"] == connector_id


@pytest.mark.parametrize(
    "schedule_type, sync_state",
    [
        ("auto", "rescheduled"),
        (None, "rescheduled"),
        # A stale rescheduled_for while the triggered sync is running.
        ("manual", "syncing"),
        # A first poll that still shows the reschedule from before the sync request.
        ("manual", "rescheduled"),
    ],
)
def test_poll_sync_rescheduled_no_retry(
    connector_id: str, schedule_type: str | None, sync_state: str
) -> None:
    """With retry_on_reschedule=False, poll_sync keeps polling unless Fivetran will never run the sync."""
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID,
        api_key=TEST_API_KEY,
        api_secret=TEST_API_SECRET,
        retry_on_reschedule=False,
    )
    client = resource.get_client()

    test_connector_api_url = get_fivetran_connector_api_url(connector_id)

    rescheduled_time = "2099-06-01T12:00:00.000000Z"

    def _mock_interaction():
        with responses.RequestsMock() as response:
            # First poll: rescheduled, but retry_on_reschedule=False so keep polling
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=MIN_TIME_STR,
                    failed_at=MIN_TIME_STR,
                    rescheduled_for=rescheduled_time,
                    schedule_type=schedule_type,
                    sync_state=sync_state,
                ),
            )
            # Second poll: sync completed successfully
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=TEST_MAX_TIME_STR,
                    failed_at=TEST_PREVIOUS_MAX_TIME_STR,
                ),
            )
            return client.poll_sync(
                connector_id=connector_id,
                previous_sync_completed_at=parser.parse(MIN_TIME_STR),
                poll_interval=0.1,
            )

    # Should succeed without raising RetryRequested
    result = _mock_interaction()
    assert result is not None
    assert result["id"] == connector_id


def test_poll_sync_rescheduled_no_retry_manual_connector_fails(connector_id: str) -> None:
    """Fivetran never runs a rescheduled sync on a manual connector, so poll_sync fails on the
    second poll in a row that shows the reschedule.
    """
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID,
        api_key=TEST_API_KEY,
        api_secret=TEST_API_SECRET,
        retry_on_reschedule=False,
    )
    client = resource.get_client()

    test_connector_api_url = get_fivetran_connector_api_url(connector_id)
    rescheduled_time = "2099-06-01T12:00:00.000000Z"

    # Uppercase is what this package writes in managed reconciliation.
    for schedule_type, sync_state in [("manual", "rescheduled"), ("MANUAL", "RESCHEDULED")]:
        with responses.RequestsMock() as response:
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=MIN_TIME_STR,
                    failed_at=MIN_TIME_STR,
                    rescheduled_for=rescheduled_time,
                    schedule_type=schedule_type,
                    sync_state=sync_state,
                ),
            )
            with pytest.raises(Failure) as exc_info:
                client.poll_sync(
                    connector_id=connector_id,
                    previous_sync_completed_at=parser.parse(MIN_TIME_STR),
                    poll_interval=0.1,
                )
            assert len(response.calls) == 2

        message = str(exc_info.value)
        assert connector_id in message
        assert rescheduled_time in message
        assert "manual" in message
        assert f"https://fivetran.com/dashboard/connections/{connector_id}" in message
        assert "disable_schedule_on_trigger=False" in message


def test_poll_sync_rescheduled_retry_default(connector_id: str) -> None:
    """Test that poll_sync raises RetryRequested with default retry_on_reschedule=True."""
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )
    client = resource.get_client()
    assert client.retry_on_reschedule is True

    test_connector_api_url = get_fivetran_connector_api_url(connector_id)
    rescheduled_time = "2099-06-01T12:00:00.000000Z"

    def _mock_interaction():
        with responses.RequestsMock() as response:
            response.add(
                responses.GET,
                test_connector_api_url,
                json=get_sample_connection_details(
                    succeeded_at=MIN_TIME_STR,
                    failed_at=MIN_TIME_STR,
                    rescheduled_for=rescheduled_time,
                ),
            )
            client.poll_sync(
                connector_id=connector_id,
                previous_sync_completed_at=parser.parse(MIN_TIME_STR),
                poll_timeout=2,
                poll_interval=0.1,
            )

    with pytest.raises(RetryRequested) as exc_info:
        _mock_interaction()

    retry = exc_info.value
    assert retry.max_retries == FIVETRAN_QUOTA_RESCHEDULE_MAX_RETRIES
    assert retry.seconds_to_wait is not None
    assert retry.seconds_to_wait > 0


def test_fetch_workspace_data_empty_groups_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that a warning is logged when no groups are returned from Fivetran API."""
    resource = FivetranWorkspace(
        account_id=TEST_ACCOUNT_ID, api_key=TEST_API_KEY, api_secret=TEST_API_SECRET
    )

    empty_groups_response = {
        "code": "Success",
        "message": "Operation performed.",
        "data": {
            "items": [],
        },
    }

    with responses.RequestsMock() as response:
        response.add(
            method=responses.GET,
            url=f"{FIVETRAN_API_BASE}/{FIVETRAN_API_VERSION}/groups",
            json=empty_groups_response,
            status=200,
        )

        workspace_data = resource.fetch_fivetran_workspace_data()

        # Verify empty workspace data is returned
        assert len(workspace_data.connectors_by_id) == 0
        assert len(workspace_data.destinations_by_id) == 0

        # Verify warning was logged
        assert any("No Fivetran groups found" in record.message for record in caplog.records)
        assert any("RBAC" in record.message for record in caplog.records)


def test_disable_schedule_on_trigger_default_warning() -> None:
    # Goes through materialize so the resource is rebuilt for the run, which is where an explicit
    # value equal to the field default would be dropped.
    @asset
    def workspace_asset(fivetran: FivetranWorkspace) -> bool:
        return fivetran.get_client().disable_schedule_on_trigger

    @asset
    def legacy_asset(fivetran: FivetranResource) -> None: ...

    def _run(asset_def, resource) -> tuple[list[warnings.WarningMessage], object]:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = materialize([asset_def], resources={"fivetran": resource})
        default_warnings = [w for w in caught if "disable_schedule_on_trigger" in str(w.message)]
        return default_warnings, result.output_for_node(asset_def.op.name)

    creds = dict(api_key=TEST_API_KEY, api_secret=TEST_API_SECRET)

    caught, disabled = _run(workspace_asset, FivetranWorkspace(account_id=TEST_ACCOUNT_ID, **creds))
    assert len(caught) == 1
    assert issubclass(caught[0].category, FutureWarning)
    assert "default will change to False" in str(caught[0].message)
    assert disabled is True

    for value in (True, False):
        workspace = FivetranWorkspace(
            account_id=TEST_ACCOUNT_ID, disable_schedule_on_trigger=value, **creds
        )
        caught, disabled = _run(workspace_asset, workspace)
        assert caught == []
        assert disabled is value

    assert len(_run(legacy_asset, FivetranResource(**creds))[0]) == 1
    for value in (True, False):
        legacy = FivetranResource(disable_schedule_on_trigger=value, **creds)
        assert _run(legacy_asset, legacy)[0] == []
