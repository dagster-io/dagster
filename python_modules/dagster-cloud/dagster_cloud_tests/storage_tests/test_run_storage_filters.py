from unittest.mock import Mock

import pytest
from dagster._core.storage.dagster_run import RunsFilter
from dagster._core.storage.tags import BACKFILL_ID_TAG, PARTITION_NAME_TAG
from dagster_cloud.storage.runs.storage import GraphQLRunStorage


def test_backfill_filters_as_tags() -> None:
    client = Mock()
    client.execute.return_value = {"data": {"runs": {"getRunIds": ["run"]}}}
    storage = GraphQLRunStorage(override_graphql_client=client)
    filters = RunsFilter(backfill_id="first", partitions=["a", "b"], tags={"team": "data"})
    assert storage.get_run_ids(filters) == ["run"]
    tags = client.execute.call_args.kwargs["variable_values"]["filters"]["tags"]
    assert {tag["key"]: tag for tag in tags} == {
        "team": {"key": "team", "value": "data"},
        BACKFILL_ID_TAG: {"key": BACKFILL_ID_TAG, "value": "first"},
        PARTITION_NAME_TAG: {"key": PARTITION_NAME_TAG, "values": ["a", "b"]},
    }
    assert filters.tags == {"team": "data"}


def test_partition_filter_intersects_explicit_tag() -> None:
    client = Mock()
    client.execute.return_value = {"data": {"runs": {"getRunsCount": 1}}}
    storage = GraphQLRunStorage(override_graphql_client=client)
    filters = RunsFilter(partitions=["a", "b"], tags={PARTITION_NAME_TAG: ["b", "c"]})
    assert storage.get_runs_count(filters) == 1
    assert client.execute.call_args.kwargs["variable_values"]["filters"]["tags"] == [
        {"key": PARTITION_NAME_TAG, "values": ["b"]}
    ]


@pytest.mark.parametrize(
    "filters, tag_key",
    [
        (RunsFilter(partitions=[]), PARTITION_NAME_TAG),
        (RunsFilter(partitions=["a"], tags={PARTITION_NAME_TAG: "b"}), PARTITION_NAME_TAG),
        (RunsFilter(backfill_id="first", tags={BACKFILL_ID_TAG: "other"}), BACKFILL_ID_TAG),
    ],
)
def test_empty_tag_values_are_forwarded(filters: RunsFilter, tag_key: str) -> None:
    client = Mock()
    client.execute.return_value = {"data": {"runs": {"getRunIds": []}}}
    storage = GraphQLRunStorage(override_graphql_client=client)
    storage.get_run_ids(filters)
    assert client.execute.call_args.kwargs["variable_values"]["filters"]["tags"] == [
        {"key": tag_key, "values": []}
    ]
