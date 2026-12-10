import pytest
import responses
from dagster import AssetKey, EnvVar
from dagster._core.definitions.assets.definition.asset_spec import AssetSpec
from dagster._core.definitions.metadata.table import TableColumn, TableSchema
from dagster._core.definitions.tags import has_kind
from dagster._core.instance_for_test import environ
from dagster_fivetran import FivetranResource
from dagster_fivetran.asset_defs import (
    DagsterFivetranTranslator,
    FivetranConnectorTableProps,
    load_assets_from_fivetran_instance,
)

from dagster_fivetran_tests.deprecated.utils import (
    get_complex_sample_connector_schema_config,
    mock_responses,
)


class CustomDagsterFivetranTranslator(DagsterFivetranTranslator):
    def get_asset_spec(self, props: FivetranConnectorTableProps) -> AssetSpec:
        asset_spec = super().get_asset_spec(props)
        return asset_spec.replace_attributes(
            key=asset_spec.key.with_prefix("my_prefix"),
            metadata={"foo": "bar", **asset_spec.metadata},
            group_name="custom_group_name",
        )


@responses.activate
@pytest.mark.parametrize(
    ("translator, custom_prefix, custom_metadata, custom_group_name"),
    [
        (DagsterFivetranTranslator, [], {}, None),
        (CustomDagsterFivetranTranslator, ["my_prefix"], {"foo": "bar"}, "custom_group_name"),
    ],
)
def test_load_from_instance_with_translator(
    translator, custom_prefix, custom_metadata, custom_group_name
) -> None:
    with environ({"FIVETRAN_API_KEY": "some_key", "FIVETRAN_API_SECRET": "some_secret"}):
        ft_resource = FivetranResource(
            api_key=EnvVar("FIVETRAN_API_KEY"), api_secret=EnvVar("FIVETRAN_API_SECRET")
        )

        mock_responses(ft_resource)

        ft_cacheable_assets = load_assets_from_fivetran_instance(
            ft_resource,
            poll_interval=10,
            poll_timeout=600,
            translator=translator,
        )
        ft_assets = ft_cacheable_assets.build_definitions(
            ft_cacheable_assets.compute_cacheable_data()
        )

        # Create set of expected asset keys
        tables = {
            AssetKey([*custom_prefix, "xyz1", "abc2"]),
            AssetKey([*custom_prefix, "xyz1", "abc1"]),
            AssetKey([*custom_prefix, "abc", "xyz"]),
        }

        # Check schema metadata is added correctly to asset def
        assets_def = ft_assets[0]

        assert any(
            metadata.get("dagster/column_schema")
            == (
                TableSchema(
                    columns=[
                        TableColumn(name="column_1", type=""),
                        TableColumn(name="column_2", type=""),
                        TableColumn(name="column_3", type=""),
                    ]
                )
            )
            for metadata in assets_def.metadata_by_key.values()
        ), str(assets_def.metadata_by_key)

        for key, metadata in assets_def.metadata_by_key.items():
            assert metadata.get("dagster/table_name") == (
                "example_database." + ".".join(key.path[-2:])
            )
            assert has_kind(assets_def.tags_by_key[key], "snowflake")

        for key, value in custom_metadata.items():
            assert all(metadata[key] == value for metadata in assets_def.metadata_by_key.values())
        assert ft_assets[0].keys == tables
        assert all(
            [
                ft_assets[0].group_names_by_key.get(t)
                == (custom_group_name or "some_service_some_name")
                for t in tables
            ]
        ), str(ft_assets[0].group_names_by_key)
        assert len(ft_assets[0].op.output_defs) == len(tables)


@responses.activate
def test_load_from_instance_connector_setup_states() -> None:
    ft_resource = FivetranResource(
        api_key="some_key", api_secret="some_secret", request_retry_delay=0
    )
    mock_responses(ft_resource)
    responses.replace(
        responses.GET,
        ft_resource.api_base_url + "groups/some_group/connectors",
        json={
            "items": [
                {
                    "id": "broken_connector",
                    "service": "some_service",
                    "schema": "some_service.some_name",
                    "status": {"setup_state": "broken"},
                },
                {
                    "id": "broken_no_schemas_connector",
                    "service": "third_service",
                    "schema": "third_service.third_name",
                    "status": {"setup_state": "broken"},
                },
                {
                    "id": "broken_not_found_connector",
                    "service": "fourth_service",
                    "schema": "fourth_service.fourth_name",
                    "status": {"setup_state": "broken"},
                },
                {
                    "id": "incomplete_connector",
                    "service": "other_service",
                    "schema": "other_service.other_name",
                    "status": {"setup_state": "incomplete"},
                },
                {
                    "id": "unknown_state_connector",
                    "service": "fifth_service",
                    "schema": "fifth_service.fifth_name",
                    "status": {"setup_state": "some_unknown_state"},
                },
            ]
        },
    )
    responses.add(
        responses.GET,
        f"{ft_resource.api_connector_url}broken_connector/schemas",
        json=get_complex_sample_connector_schema_config(),
    )

    responses.add(
        responses.GET,
        f"{ft_resource.api_connector_url}broken_no_schemas_connector/schemas",
        json={"data": {"enable_new_by_default": True}},
    )
    responses.add(
        responses.GET,
        f"{ft_resource.api_connector_url}broken_not_found_connector/schemas",
        status=404,
    )

    ft_cacheable_assets = load_assets_from_fivetran_instance(ft_resource)
    ft_assets = ft_cacheable_assets.build_definitions(ft_cacheable_assets.compute_cacheable_data())

    # The broken connector with schemas is kept. Broken connectors whose schemas are missing or
    # not found are skipped, and other setup states are skipped without fetching their schemas.
    assert len(ft_assets) == 1
    assert ft_assets[0].keys == {
        AssetKey(["xyz1", "abc2"]),
        AssetKey(["xyz1", "abc1"]),
        AssetKey(["abc", "xyz"]),
    }
    urls = [call.request.url for call in responses.calls]
    assert not any(
        "incomplete_connector" in url or "unknown_state_connector" in url for url in urls
    )
    # A 404 on a broken connector's schemas is not retried
    assert sum("broken_not_found_connector" in url for url in urls) == 1
