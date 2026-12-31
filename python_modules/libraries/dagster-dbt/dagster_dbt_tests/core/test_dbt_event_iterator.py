from unittest import mock

from dagster_dbt.core import dbt_event_iterator


def test_fetch_column_metadata_survives_schema_metadata_error() -> None:
    invocation = mock.MagicMock()
    # a column without `name` / `data_type` makes building the schema metadata fail
    invocation._get_columns_from_dbt_resource_props.return_value.columns = [object()]  # noqa: SLF001
    invocation.project_dir = "."
    resource_props = {"unique_id": "model.test.foo", "original_file_path": "models/foo.sql"}

    with mock.patch.object(
        dbt_event_iterator, "_get_dbt_resource_props_from_event", return_value=resource_props
    ):
        metadata = dbt_event_iterator._fetch_column_metadata(  # noqa: SLF001
            invocation, mock.MagicMock(), with_column_lineage=False
        )

    assert metadata == {}
