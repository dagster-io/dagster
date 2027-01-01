import math
from contextlib import ExitStack
from unittest.mock import MagicMock, patch

import dagster as dg
import pytest
from dagster import BackfillPolicy, DagsterInstance
from dagster._core.definitions.partitions.context import partition_loading_context
from dagster._core.execution.asset_backfill import AssetBackfillData, AssetBackfillStatus
from dagster._core.instance.types import DynamicPartitionsStore
from dagster._core.storage.db_io_manager import (
    DbClient,
    DbIOManager,
    DbTypeHandler,
    TablePartitionDimension,
    TableSlice,
)
from dagster._core.storage.tags import (
    ASSET_PARTITION_RANGE_END_TAG,
    ASSET_PARTITION_RANGE_START_TAG,
)
from dagster._core.test_utils import freeze_time
from dagster._time import (
    create_datetime,
    get_current_datetime,
    get_current_timestamp,
    parse_time_string,
)

from dagster_tests.execution_tests.misc_execution_tests.test_asset_backfill import (
    execute_asset_backfill_iteration_consume_generator,
    get_asset_graph,
    run_backfill_to_completion,
)


def test_asset_backfill_not_all_asset_have_backfill_policy() -> None:
    @dg.asset(backfill_policy=None)
    def unpartitioned_upstream_of_partitioned():
        return 1

    @dg.asset(
        partitions_def=dg.DailyPartitionsDefinition("2023-01-01"),
        backfill_policy=BackfillPolicy.single_run(),
        deps=[unpartitioned_upstream_of_partitioned],
    )
    def upstream_daily_partitioned_asset():
        return 1

    assets_by_repo_name = {
        "repo": [
            unpartitioned_upstream_of_partitioned,
            upstream_daily_partitioned_asset,
        ]
    }
    asset_graph = get_asset_graph(assets_by_repo_name)

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=None,
        asset_graph=asset_graph,
        asset_selection=[
            unpartitioned_upstream_of_partitioned.key,
            upstream_daily_partitioned_asset.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=True,
        backfill_start_timestamp=get_current_timestamp(),
    )

    instance = DagsterInstance.ephemeral()
    _, materialized, failed = run_backfill_to_completion(
        asset_graph,
        assets_by_repo_name,
        backfill_data=backfill_data,
        fail_asset_partitions=set(),
        instance=instance,
    )

    assert len(failed) == 0
    assert {akpk.asset_key for akpk in materialized} == {
        unpartitioned_upstream_of_partitioned.key,
        upstream_daily_partitioned_asset.key,
    }

    runs = instance.get_runs(ascending=True)

    # separate runs for the assets (different partitions_def / backfill policy)
    assert len(runs) == 2

    unpartitioned = runs[0]
    assert unpartitioned.tags == {"dagster/backfill": "backfillid_x"}

    partitioned = runs[1]
    assert partitioned.tags.keys() == {
        "dagster/asset_partition_range_end",
        "dagster/asset_partition_range_start",
        "dagster/backfill",
    }


def test_asset_backfill_parent_and_children_have_different_backfill_policy():
    time_now = get_current_datetime()
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")

    @dg.asset(partitions_def=daily_partitions_def, backfill_policy=BackfillPolicy.single_run())
    def upstream_daily_partitioned_asset():
        return 1

    @dg.asset(partitions_def=daily_partitions_def, backfill_policy=BackfillPolicy.multi_run())
    def downstream_daily_partitioned_asset(upstream_daily_partitioned_asset):
        return upstream_daily_partitioned_asset + 1

    assets_by_repo_name = {
        "repo": [
            upstream_daily_partitioned_asset,
            downstream_daily_partitioned_asset,
        ]
    }
    asset_graph = get_asset_graph(assets_by_repo_name)

    backfill_id = "test_backfill_id"
    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=None,
        asset_graph=asset_graph,
        asset_selection=[
            upstream_daily_partitioned_asset.key,
            downstream_daily_partitioned_asset.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=True,
        backfill_start_timestamp=time_now.timestamp(),
    )

    result1 = execute_asset_backfill_iteration_consume_generator(
        backfill_id=backfill_id,
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=DagsterInstance.ephemeral(),
    )
    assert result1.backfill_data != backfill_data
    assert len(result1.run_requests) == 1
    # The first iteration of backfill should only create run request for the upstream asset since
    # the downstream does not have same backfill policy as the upstream.
    assert result1.run_requests[0].asset_selection == [upstream_daily_partitioned_asset.key]


def test_asset_backfill_parent_and_children_have_same_backfill_policy():
    time_now = get_current_datetime()
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")

    @dg.asset(backfill_policy=BackfillPolicy.single_run())
    def upstream_non_partitioned_asset():
        return 1

    @dg.asset(partitions_def=daily_partitions_def, backfill_policy=BackfillPolicy.single_run())
    def upstream_daily_partitioned_asset():
        return 1

    @dg.asset(partitions_def=daily_partitions_def, backfill_policy=BackfillPolicy.single_run())
    def downstream_daily_partitioned_asset(upstream_daily_partitioned_asset):
        return upstream_daily_partitioned_asset + 1

    assets_by_repo_name = {
        "repo": [
            upstream_non_partitioned_asset,
            upstream_daily_partitioned_asset,
            downstream_daily_partitioned_asset,
        ]
    }
    asset_graph = get_asset_graph(assets_by_repo_name)

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=None,
        asset_graph=asset_graph,
        asset_selection=[
            upstream_daily_partitioned_asset.key,
            downstream_daily_partitioned_asset.key,
            upstream_non_partitioned_asset.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=True,
        backfill_start_timestamp=time_now.timestamp(),
    )

    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=DagsterInstance.ephemeral(),
    )
    assert result.backfill_data != backfill_data
    assert len(result.run_requests) == 2

    for run_request in result.run_requests:
        if run_request.tags.__contains__(ASSET_PARTITION_RANGE_START_TAG):
            # single run request for partitioned asset, both parent and the children somce they share same
            # partitions def and backfill policy
            assert run_request.partition_key is None
            assert upstream_daily_partitioned_asset.key in run_request.asset_selection  # ty: ignore[unsupported-operator]
            assert downstream_daily_partitioned_asset.key in run_request.asset_selection  # ty: ignore[unsupported-operator]
            assert run_request.tags.get(ASSET_PARTITION_RANGE_START_TAG) == "2023-01-01"
            assert (
                run_request.tags.get(ASSET_PARTITION_RANGE_END_TAG)
                == daily_partitions_def.get_partition_keys(time_now)[-1]
            )
        else:
            assert run_request.partition_key is None
            assert run_request.asset_selection == [upstream_non_partitioned_asset.key]
            assert run_request.tags.get(ASSET_PARTITION_RANGE_START_TAG) is None
            assert run_request.tags.get(ASSET_PARTITION_RANGE_END_TAG) is None


def test_asset_backfill_parent_and_children_have_same_backfill_policy_but_third_asset_has_different_policy():
    """Tests that when a backfill contains multiple backfill policies, we still group assets with the
    same backfill policy in a single run.
    """
    time_now = get_current_datetime()
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")

    @dg.asset(partitions_def=daily_partitions_def, backfill_policy=BackfillPolicy.multi_run(10))
    def has_different_backfill_policy():
        return 1

    @dg.asset(partitions_def=daily_partitions_def, backfill_policy=BackfillPolicy.multi_run(5))
    def upstream_daily_partitioned_asset():
        return 1

    @dg.asset(partitions_def=daily_partitions_def, backfill_policy=BackfillPolicy.multi_run(5))
    def downstream_daily_partitioned_asset(upstream_daily_partitioned_asset):
        return upstream_daily_partitioned_asset + 1

    assets_by_repo_name = {
        "repo": [
            has_different_backfill_policy,
            upstream_daily_partitioned_asset,
            downstream_daily_partitioned_asset,
        ]
    }
    asset_graph = get_asset_graph(assets_by_repo_name)

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=[
            "2023-03-01",
            "2023-03-02",
            "2023-03-03",
        ],
        asset_graph=asset_graph,
        asset_selection=[
            upstream_daily_partitioned_asset.key,
            downstream_daily_partitioned_asset.key,
            has_different_backfill_policy.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=False,
        backfill_start_timestamp=time_now.timestamp(),
    )

    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=DagsterInstance.ephemeral(),
    )
    assert result.backfill_data != backfill_data
    assert len(result.run_requests) == 2

    for run_request in result.run_requests:
        if upstream_daily_partitioned_asset.key in run_request.asset_selection:  # ty: ignore[unsupported-operator]
            assert downstream_daily_partitioned_asset.key in run_request.asset_selection  # ty: ignore[unsupported-operator]
            assert has_different_backfill_policy.key not in run_request.asset_selection  # ty: ignore[unsupported-operator]


def test_asset_backfill_return_single_run_request_for_non_partitioned():
    @dg.asset(backfill_policy=BackfillPolicy.single_run())
    def unpartitioned_upstream_of_partitioned():
        return 1

    assets_by_repo_name = {
        "repo": [
            unpartitioned_upstream_of_partitioned,
        ]
    }
    asset_graph = get_asset_graph(assets_by_repo_name)

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=None,
        asset_graph=asset_graph,
        asset_selection=[
            unpartitioned_upstream_of_partitioned.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=True,
        backfill_start_timestamp=get_current_timestamp(),
    )
    backfill_id = "test_backfill_id"
    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id=backfill_id,
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=DagsterInstance.ephemeral(),
    )
    assert result.backfill_data != backfill_data
    assert len(result.run_requests) == 1
    assert result.run_requests[0].partition_key is None
    assert result.run_requests[0].tags == {}


def test_asset_backfill_return_single_run_request_for_partitioned():
    time_now = get_current_datetime()
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")

    @dg.asset(partitions_def=daily_partitions_def, backfill_policy=BackfillPolicy.single_run())
    def upstream_daily_partitioned_asset():
        return 1

    assets_by_repo_name = {
        "repo": [
            upstream_daily_partitioned_asset,
        ]
    }
    asset_graph = get_asset_graph(assets_by_repo_name)

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=None,
        asset_graph=asset_graph,
        asset_selection=[
            upstream_daily_partitioned_asset.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=True,
        backfill_start_timestamp=time_now.timestamp(),
    )

    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=DagsterInstance.ephemeral(),
    )
    assert result.backfill_data != backfill_data
    assert len(result.run_requests) == 1
    assert result.run_requests[0].partition_key is None
    assert result.run_requests[0].tags.get(ASSET_PARTITION_RANGE_START_TAG) == "2023-01-01"
    assert (
        result.run_requests[0].tags.get(ASSET_PARTITION_RANGE_END_TAG)
        == daily_partitions_def.get_partition_keys(time_now)[-1]
    )


def test_asset_backfill_return_multiple_run_request_for_partitioned():
    time_now = get_current_datetime()
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition(
        "2023-01-01", end_date="2023-08-11"
    )
    with partition_loading_context(time_now):
        num_of_daily_partitions = daily_partitions_def.get_num_partitions()

    @dg.asset(partitions_def=daily_partitions_def, backfill_policy=BackfillPolicy.multi_run(7))
    def upstream_daily_partitioned_asset():
        return 1

    assets_by_repo_name = {
        "repo": [
            upstream_daily_partitioned_asset,
        ]
    }
    asset_graph = get_asset_graph(assets_by_repo_name)

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=None,
        asset_graph=asset_graph,
        asset_selection=[
            upstream_daily_partitioned_asset.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=True,
        backfill_start_timestamp=time_now.timestamp(),
    )

    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=DagsterInstance.ephemeral(),
    )
    assert result.backfill_data != backfill_data
    assert len(result.run_requests) == math.ceil(num_of_daily_partitions / 7)
    assert result.run_requests[0].partition_key is None
    assert result.run_requests[0].tags.get(ASSET_PARTITION_RANGE_START_TAG) == "2023-01-01"
    assert (
        result.run_requests[-1].tags.get(ASSET_PARTITION_RANGE_END_TAG)
        == daily_partitions_def.get_partition_keys(time_now)[-1]
    )


def test_asset_backfill_status_count_with_backfill_policies():
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")
    weekly_partitions_def = dg.WeeklyPartitionsDefinition("2023-01-01")

    time_now = get_current_datetime()
    with partition_loading_context(time_now):
        num_of_daily_partitions = daily_partitions_def.get_num_partitions()
        num_of_weekly_partitions = weekly_partitions_def.get_num_partitions()

    @dg.asset(backfill_policy=BackfillPolicy.single_run())
    def unpartitioned_upstream_of_partitioned():
        return 1

    @dg.asset(
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.single_run(),
        deps={unpartitioned_upstream_of_partitioned},
    )
    def upstream_daily_partitioned_asset():
        return 2

    @dg.asset(
        partitions_def=weekly_partitions_def,
        backfill_policy=BackfillPolicy.single_run(),
        deps={upstream_daily_partitioned_asset},
    )
    def downstream_weekly_partitioned_asset():
        return 3

    assets_by_repo_name = {
        "repo": [
            unpartitioned_upstream_of_partitioned,
            upstream_daily_partitioned_asset,
            downstream_weekly_partitioned_asset,
        ]
    }
    asset_graph = get_asset_graph(assets_by_repo_name)
    instance = DagsterInstance.ephemeral()

    # Construct a backfill data with all_partitions=True on assets with single run backfill policies.
    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=None,
        asset_graph=asset_graph,
        asset_selection=[
            unpartitioned_upstream_of_partitioned.key,
            upstream_daily_partitioned_asset.key,
            downstream_weekly_partitioned_asset.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=True,
        backfill_start_timestamp=time_now.timestamp(),
    )

    (
        completed_backfill_data,
        _requested_asset_partitions,
        _fail_and_downstream_asset_partitions,
    ) = run_backfill_to_completion(
        instance=instance,
        asset_graph=asset_graph,
        assets_by_repo_name=assets_by_repo_name,
        backfill_data=backfill_data,
        fail_asset_partitions=set(),
    )

    counts = completed_backfill_data.get_backfill_status_per_asset_key(asset_graph)

    assert counts[0].asset_key == unpartitioned_upstream_of_partitioned.key
    assert counts[0].backfill_status == AssetBackfillStatus.MATERIALIZED  # ty: ignore[missing-attribute, missing-union-attribute]

    assert counts[1].asset_key == upstream_daily_partitioned_asset.key
    assert (
        counts[1].partitions_counts_by_status[AssetBackfillStatus.MATERIALIZED]  # ty: ignore[missing-attribute, missing-union-attribute]
        == num_of_daily_partitions
    )
    assert counts[1].num_targeted_partitions == num_of_daily_partitions  # ty: ignore[missing-attribute, missing-union-attribute]

    assert counts[2].asset_key == downstream_weekly_partitioned_asset.key
    assert (
        counts[2].partitions_counts_by_status[AssetBackfillStatus.MATERIALIZED]  # ty: ignore[missing-attribute, missing-union-attribute]
        == num_of_weekly_partitions
    )
    assert counts[2].num_targeted_partitions == num_of_weekly_partitions  # ty: ignore[missing-attribute, missing-union-attribute]


def test_backfill_run_contains_more_than_one_asset():
    upstream_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition(
        "2023-01-01"
    )
    downstream_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition(
        "2023-01-02"
    )

    time_now = get_current_datetime()
    with partition_loading_context(time_now):
        upstream_num_of_partitions = upstream_partitions_def.get_num_partitions()
        downstream_num_of_partitions = downstream_partitions_def.get_num_partitions()

    @dg.asset(partitions_def=upstream_partitions_def, backfill_policy=BackfillPolicy.single_run())
    def upstream_a():
        return 1

    @dg.asset(partitions_def=upstream_partitions_def, backfill_policy=BackfillPolicy.single_run())
    def upstream_b():
        return 2

    @dg.asset(
        partitions_def=downstream_partitions_def,
        backfill_policy=BackfillPolicy.single_run(),
        deps={"upstream_a"},
    )
    def downstream_a():
        return 1

    @dg.asset(
        partitions_def=downstream_partitions_def,
        backfill_policy=BackfillPolicy.single_run(),
        deps={"upstream_b"},
    )
    def downstream_b():
        return 2

    assets_by_repo_name = {"repo": [upstream_a, upstream_b, downstream_a, downstream_b]}
    asset_graph = get_asset_graph(assets_by_repo_name)
    instance = DagsterInstance.ephemeral()

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=None,
        asset_graph=asset_graph,
        asset_selection=[
            upstream_a.key,
            upstream_b.key,
            downstream_a.key,
            downstream_b.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=True,
        backfill_start_timestamp=time_now.timestamp(),
    )

    (
        completed_backfill_data,
        _,
        _,
    ) = run_backfill_to_completion(
        instance=instance,
        asset_graph=asset_graph,
        assets_by_repo_name=assets_by_repo_name,
        backfill_data=backfill_data,
        fail_asset_partitions=set(),
    )

    counts = completed_backfill_data.get_backfill_status_per_asset_key(asset_graph)

    assert counts[0].asset_key == upstream_a.key
    assert (
        counts[0].partitions_counts_by_status[AssetBackfillStatus.MATERIALIZED]  # ty: ignore[missing-attribute, missing-union-attribute]
        == upstream_num_of_partitions
    )
    assert counts[0].partitions_counts_by_status[AssetBackfillStatus.FAILED] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[0].partitions_counts_by_status[AssetBackfillStatus.IN_PROGRESS] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[0].num_targeted_partitions == upstream_num_of_partitions  # ty: ignore[missing-attribute, missing-union-attribute]

    assert counts[1].asset_key == upstream_b.key
    assert (
        counts[1].partitions_counts_by_status[AssetBackfillStatus.MATERIALIZED]  # ty: ignore[missing-attribute, missing-union-attribute]
        == upstream_num_of_partitions
    )
    assert counts[1].partitions_counts_by_status[AssetBackfillStatus.FAILED] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[1].partitions_counts_by_status[AssetBackfillStatus.IN_PROGRESS] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[1].num_targeted_partitions == upstream_num_of_partitions  # ty: ignore[missing-attribute, missing-union-attribute]

    assert counts[2].asset_key == downstream_a.key
    assert (
        counts[2].partitions_counts_by_status[AssetBackfillStatus.MATERIALIZED]  # ty: ignore[missing-attribute, missing-union-attribute]
        == downstream_num_of_partitions
    )
    assert counts[2].partitions_counts_by_status[AssetBackfillStatus.FAILED] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[2].partitions_counts_by_status[AssetBackfillStatus.IN_PROGRESS] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[2].num_targeted_partitions == downstream_num_of_partitions  # ty: ignore[missing-attribute, missing-union-attribute]

    assert counts[3].asset_key == downstream_b.key
    assert (
        counts[3].partitions_counts_by_status[AssetBackfillStatus.MATERIALIZED]  # ty: ignore[missing-attribute, missing-union-attribute]
        == downstream_num_of_partitions
    )
    assert counts[3].partitions_counts_by_status[AssetBackfillStatus.FAILED] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[3].partitions_counts_by_status[AssetBackfillStatus.IN_PROGRESS] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[3].num_targeted_partitions == downstream_num_of_partitions  # ty: ignore[missing-attribute, missing-union-attribute]


def test_dynamic_partitions_multi_run_backfill_policy():
    @dg.asset(
        backfill_policy=BackfillPolicy.multi_run(),
        partitions_def=dg.DynamicPartitionsDefinition(name="apple"),
    )
    def asset1() -> None: ...

    assets_by_repo_name = {"repo": [asset1]}
    asset_graph = get_asset_graph(assets_by_repo_name)

    instance = DagsterInstance.ephemeral()
    instance.add_dynamic_partitions("apple", ["foo", "bar"])

    backfill_data = AssetBackfillData.from_asset_partitions(
        asset_graph=asset_graph,
        asset_selection=[asset1.key],
        dynamic_partitions_store=instance,
        partition_names=["foo", "bar"],
        backfill_start_timestamp=get_current_timestamp(),
        all_partitions=False,
    )

    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=instance,
    )
    assert result.backfill_data != backfill_data
    assert len(result.run_requests) == 2
    assert any(
        run_request.tags.get(ASSET_PARTITION_RANGE_START_TAG) == "foo"
        and run_request.tags.get(ASSET_PARTITION_RANGE_END_TAG) == "foo"
        for run_request in result.run_requests
    )
    assert any(
        run_request.tags.get(ASSET_PARTITION_RANGE_START_TAG) == "bar"
        and run_request.tags.get(ASSET_PARTITION_RANGE_END_TAG) == "bar"
        for run_request in result.run_requests
    )


def test_dynamic_partitions_single_run_backfill_policy():
    @dg.asset(
        backfill_policy=BackfillPolicy.single_run(),
        partitions_def=dg.DynamicPartitionsDefinition(name="apple"),
    )
    def asset1() -> None: ...

    assets_by_repo_name = {"repo": [asset1]}
    asset_graph = get_asset_graph(assets_by_repo_name)

    instance = DagsterInstance.ephemeral()
    instance.add_dynamic_partitions("apple", ["foo", "bar"])

    backfill_data = AssetBackfillData.from_asset_partitions(
        asset_graph=asset_graph,
        asset_selection=[asset1.key],
        dynamic_partitions_store=instance,
        partition_names=["foo", "bar"],
        backfill_start_timestamp=get_current_timestamp(),
        all_partitions=False,
    )

    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=instance,
    )
    assert result.backfill_data != backfill_data
    assert len(result.run_requests) == 1
    assert result.run_requests[0].tags.get(ASSET_PARTITION_RANGE_START_TAG) == "foo"
    assert result.run_requests[0].tags.get(ASSET_PARTITION_RANGE_END_TAG) == "bar"


@pytest.mark.parametrize("same_partitions", [True, False])
def test_assets_backfill_with_partition_mapping(same_partitions):
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")
    if same_partitions:
        # time at which there will be an identical set of partitions for the downstream asset
        test_time = parse_time_string("2023-03-04T00:00:00")
    else:
        test_time = get_current_datetime()

    @dg.asset(
        name="upstream_a",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.multi_run(30),
    )
    def upstream_a():
        return 1

    @dg.asset(
        name="downstream_b",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.multi_run(30),
        deps=[
            dg.AssetDep(
                upstream_a,
                partition_mapping=dg.TimeWindowPartitionMapping(
                    start_offset=-3, end_offset=0, allow_nonexistent_upstream_partitions=True
                ),
            )
        ],
    )
    def downstream_b():
        return 2

    assets_by_repo_name = {"repo": [upstream_a, downstream_b]}
    asset_graph = get_asset_graph(assets_by_repo_name)
    instance = DagsterInstance.ephemeral()

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=[
            "2023-03-01",
            "2023-03-02",
            "2023-03-03",
        ],
        asset_graph=asset_graph,
        asset_selection=[upstream_a.key, downstream_b.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        backfill_start_timestamp=test_time.timestamp(),
        all_partitions=False,
    )
    with freeze_time(test_time):
        result = execute_asset_backfill_iteration_consume_generator(
            backfill_id="test_backfill_id",
            asset_backfill_data=backfill_data,
            asset_graph=asset_graph,
            instance=instance,
        )
    assert len(result.run_requests) == 1

    if same_partitions:
        assert set(result.run_requests[0].asset_selection) == {upstream_a.key, downstream_b.key}  # ty: ignore[invalid-argument-type]
    else:
        assert set(result.run_requests[0].asset_selection) == {upstream_a.key}  # ty: ignore[invalid-argument-type]

    assert result.run_requests[0].tags.get(ASSET_PARTITION_RANGE_START_TAG) == "2023-03-01"
    assert result.run_requests[0].tags.get(ASSET_PARTITION_RANGE_END_TAG) == "2023-03-03"


@pytest.mark.parametrize("same_partitions", [True, False])
def test_assets_backfill_with_partition_mapping_run_to_complete(same_partitions):
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")
    if same_partitions:
        # time at which there will be an identical set of partitions for the downstream asset
        test_time = parse_time_string("2023-03-04T00:00:00")
    else:
        test_time = get_current_datetime()

    @dg.asset(
        name="upstream_a",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.multi_run(30),
    )
    def upstream_a():
        return 1

    @dg.asset(
        name="downstream_b",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.multi_run(30),
        deps=[
            dg.AssetDep(
                upstream_a,
                partition_mapping=dg.TimeWindowPartitionMapping(
                    start_offset=-3, end_offset=0, allow_nonexistent_upstream_partitions=True
                ),
            )
        ],
    )
    def downstream_b():
        return 2

    assets_by_repo_name = {"repo": [upstream_a, downstream_b]}
    asset_graph = get_asset_graph(assets_by_repo_name)
    instance = DagsterInstance.ephemeral()

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=[
            "2023-03-01",
            "2023-03-02",
            "2023-03-03",
        ],
        asset_graph=asset_graph,
        asset_selection=[upstream_a.key, downstream_b.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        backfill_start_timestamp=test_time.timestamp(),
        all_partitions=False,
    )

    (
        completed_backfill_data,
        _,
        _,
    ) = run_backfill_to_completion(
        instance=instance,
        asset_graph=asset_graph,
        assets_by_repo_name=assets_by_repo_name,
        backfill_data=backfill_data,
        fail_asset_partitions=set(),
    )

    counts = completed_backfill_data.get_backfill_status_per_asset_key(asset_graph)
    assert counts[0].asset_key == upstream_a.key
    assert counts[0].partitions_counts_by_status[AssetBackfillStatus.MATERIALIZED] == 3  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[0].partitions_counts_by_status[AssetBackfillStatus.FAILED] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[0].partitions_counts_by_status[AssetBackfillStatus.IN_PROGRESS] == 0  # ty: ignore[missing-attribute, missing-union-attribute]

    assert counts[1].asset_key == downstream_b.key
    assert (
        counts[1].partitions_counts_by_status[AssetBackfillStatus.MATERIALIZED] == 3  # ty: ignore[missing-attribute, missing-union-attribute]
        if same_partitions
        else 6
    )
    assert counts[1].partitions_counts_by_status[AssetBackfillStatus.FAILED] == 0  # ty: ignore[missing-attribute, missing-union-attribute]
    assert counts[1].partitions_counts_by_status[AssetBackfillStatus.IN_PROGRESS] == 0  # ty: ignore[missing-attribute, missing-union-attribute]


def test_assets_backfill_with_partition_mapping_without_backfill_policy():
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")
    time_now = get_current_datetime()

    @dg.asset(
        name="upstream_a",
        partitions_def=daily_partitions_def,
    )
    def upstream_a():
        return 1

    @dg.asset(
        name="downstream_b",
        partitions_def=daily_partitions_def,
        deps=[
            dg.AssetDep(
                upstream_a,
                partition_mapping=dg.TimeWindowPartitionMapping(
                    start_offset=-1, end_offset=0, allow_nonexistent_upstream_partitions=True
                ),
            )
        ],
    )
    def downstream_b():
        return 2

    assets_by_repo_name = {"repo": [upstream_a, downstream_b]}
    asset_graph = get_asset_graph(assets_by_repo_name)
    instance = DagsterInstance.ephemeral()

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=[
            "2023-03-02",
            "2023-03-03",
        ],
        asset_graph=asset_graph,
        asset_selection=[upstream_a.key, downstream_b.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        backfill_start_timestamp=time_now.timestamp(),
        all_partitions=False,
    )
    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=instance,
    )
    assert len(result.run_requests) == 2

    for run_request in result.run_requests:
        # b should not be materialized in the same run as a
        if run_request.partition_key == "2023-03-02":
            assert set(run_request.asset_selection) == {upstream_a.key}  # ty: ignore[invalid-argument-type]
        elif run_request.partition_key == "2023-03-03":
            assert set(run_request.asset_selection) == {upstream_a.key}  # ty: ignore[invalid-argument-type]
        else:
            # should only have the above 2 partitions
            assert False


def test_assets_backfill_with_partition_mapping_with_one_partition_multi_run_backfill_policy():
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")
    time_now = get_current_datetime()

    @dg.asset(
        name="upstream_a",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.multi_run(1),
    )
    def upstream_a():
        return 1

    @dg.asset(
        name="downstream_b",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.multi_run(1),
        deps=[
            dg.AssetDep(
                upstream_a,
                partition_mapping=dg.TimeWindowPartitionMapping(
                    start_offset=-1, end_offset=0, allow_nonexistent_upstream_partitions=True
                ),
            )
        ],
    )
    def downstream_b():
        return 2

    assets_by_repo_name = {"repo": [upstream_a, downstream_b]}
    asset_graph = get_asset_graph(assets_by_repo_name)
    instance = DagsterInstance.ephemeral()

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=[
            "2023-03-02",
            "2023-03-03",
        ],
        asset_graph=asset_graph,
        asset_selection=[upstream_a.key, downstream_b.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        backfill_start_timestamp=time_now.timestamp(),
        all_partitions=False,
    )
    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=instance,
    )
    assert len(result.run_requests) == 2


def test_assets_backfill_with_partition_mapping_with_multi_partitions_multi_run_backfill_policy():
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")
    time_now = get_current_datetime()

    @dg.asset(
        name="upstream_a",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.multi_run(2),
    )
    def upstream_a():
        return 1

    @dg.asset(
        name="downstream_b",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.multi_run(2),
        deps=[
            dg.AssetDep(
                upstream_a,
                partition_mapping=dg.TimeWindowPartitionMapping(
                    start_offset=-1, end_offset=0, allow_nonexistent_upstream_partitions=True
                ),
            )
        ],
    )
    def downstream_b():
        return 2

    assets_by_repo_name = {"repo": [upstream_a, downstream_b]}
    asset_graph = get_asset_graph(assets_by_repo_name)
    instance = DagsterInstance.ephemeral()

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=[
            "2023-03-02",
            "2023-03-03",
            "2023-03-04",
            "2023-03-05",
            "2023-03-06",
            "2023-03-07",
            "2023-03-08",
            "2023-03-09",
        ],
        asset_graph=asset_graph,
        asset_selection=[upstream_a.key, downstream_b.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        backfill_start_timestamp=time_now.timestamp(),
        all_partitions=False,
    )
    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=instance,
    )
    assert len(result.run_requests) == 4

    for run_request in result.run_requests:
        # there is no parallel runs for downstream_b before upstream_a's targeted partitions are materialized
        assert set(run_request.asset_selection) == {upstream_a.key}  # ty: ignore[invalid-argument-type]


def test_assets_backfill_with_partition_mapping_with_single_run_backfill_policy():
    daily_partitions_def: dg.DailyPartitionsDefinition = dg.DailyPartitionsDefinition("2023-01-01")
    test_time = parse_time_string("2023-03-10T00:00:00")

    @dg.asset(
        name="upstream_a",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.single_run(),
    )
    def upstream_a():
        return 1

    @dg.asset(
        name="downstream_b",
        partitions_def=daily_partitions_def,
        backfill_policy=BackfillPolicy.single_run(),
        deps=[
            dg.AssetDep(
                upstream_a,
                partition_mapping=dg.TimeWindowPartitionMapping(
                    start_offset=-1, end_offset=0, allow_nonexistent_upstream_partitions=True
                ),
            )
        ],
    )
    def downstream_b():
        return 2

    assets_by_repo_name = {"repo": [upstream_a, downstream_b]}
    asset_graph = get_asset_graph(assets_by_repo_name)
    instance = DagsterInstance.ephemeral()

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=[
            "2023-03-02",
            "2023-03-03",
            "2023-03-04",
            "2023-03-05",
            "2023-03-06",
            "2023-03-07",
            "2023-03-08",
            "2023-03-09",
        ],
        asset_graph=asset_graph,
        asset_selection=[upstream_a.key, downstream_b.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        backfill_start_timestamp=test_time.timestamp(),
        all_partitions=False,
    )
    with freeze_time(test_time):
        result = execute_asset_backfill_iteration_consume_generator(
            backfill_id="test_backfill_id",
            asset_backfill_data=backfill_data,
            asset_graph=asset_graph,
            instance=instance,
        )

    assert len(result.run_requests) == 1
    assert set(result.run_requests[0].asset_selection) == {upstream_a.key, downstream_b.key}  # ty: ignore[invalid-argument-type]
    assert result.run_requests[0].tags.get(ASSET_PARTITION_RANGE_START_TAG) == "2023-03-02"
    assert result.run_requests[0].tags.get(ASSET_PARTITION_RANGE_END_TAG) == "2023-03-09"


def test_run_request_partition_order():
    @dg.asset(
        partitions_def=dg.DailyPartitionsDefinition("2023-10-01"),
        backfill_policy=BackfillPolicy.multi_run(2),
    )
    def foo():
        pass

    @dg.asset(
        partitions_def=dg.DailyPartitionsDefinition("2023-10-01"),
        backfill_policy=BackfillPolicy.multi_run(2),
        deps={foo},
    )
    def foo_child():
        pass

    assets_by_repo_name = {"repo1": [foo], "repo2": [foo_child]}
    asset_graph = get_asset_graph(assets_by_repo_name)

    asset_backfill_data = AssetBackfillData.from_asset_partitions(
        asset_graph=asset_graph,
        partition_names=[
            "2023-10-05",
            "2023-10-06",
            "2023-10-02",
            "2023-10-01",
            "2023-10-03",
            "2023-10-04",
        ],
        asset_selection=[foo.key, foo_child.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=False,
        backfill_start_timestamp=create_datetime(2023, 10, 7, 0, 0, 0).timestamp(),
    )

    result = execute_asset_backfill_iteration_consume_generator(
        "apple", asset_backfill_data, asset_graph, DagsterInstance.ephemeral()
    )

    assert [run_request.partition_key_range for run_request in result.run_requests] == [
        dg.PartitionKeyRange("2023-10-01", "2023-10-02"),
        dg.PartitionKeyRange("2023-10-03", "2023-10-04"),
        dg.PartitionKeyRange("2023-10-05", "2023-10-06"),
    ]


def test_max_partitions_per_range_1_sets_run_request_partition_key():
    @dg.asset(
        partitions_def=dg.DailyPartitionsDefinition("2023-10-01"),
        backfill_policy=BackfillPolicy.multi_run(1),
    )
    def foo():
        pass

    asset_graph = get_asset_graph({"repo1": [foo]})

    asset_backfill_data = AssetBackfillData.from_asset_partitions(
        asset_graph=asset_graph,
        partition_names=[
            "2023-10-05",
            "2023-10-06",
        ],
        asset_selection=[foo.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=False,
        backfill_start_timestamp=create_datetime(2023, 10, 7, 0, 0, 0).timestamp(),
    )

    result = execute_asset_backfill_iteration_consume_generator(
        "apple", asset_backfill_data, asset_graph, DagsterInstance.ephemeral()
    )

    assert [run_request.partition_key_range for run_request in result.run_requests] == [
        dg.PartitionKeyRange("2023-10-05", "2023-10-05"),
        dg.PartitionKeyRange("2023-10-06", "2023-10-06"),
    ]


# 0 turns off batching
# 2 will require multiple batches to fulfill the backfill
# 10 will require a single to fulfill the backfill
@pytest.mark.parametrize("batch_size", [0, 2, 10])
@pytest.mark.parametrize("throw_store_event_batch_error", [False, True])
def test_single_run_backfill_full_execution(
    batch_size: int, throw_store_event_batch_error: bool, capsys, monkeypatch
):
    time_now = get_current_datetime()

    partitions_def = dg.StaticPartitionsDefinition(["a", "b", "c", "d"])

    @dg.asset(partitions_def=partitions_def, backfill_policy=BackfillPolicy.single_run())
    def partitioned_asset():
        return {"a": 1, "b": 2}

    assets_by_repo_name = {
        "repo": [
            partitioned_asset,
        ]
    }
    asset_graph = get_asset_graph(assets_by_repo_name)

    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=None,
        asset_graph=asset_graph,
        asset_selection=[
            partitioned_asset.key,
        ],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=True,
        backfill_start_timestamp=time_now.timestamp(),
    )

    with dg.instance_for_test() as instance:
        with ExitStack() as stack:
            monkeypatch.setenv("DAGSTER_EVENT_BATCH_SIZE", str(batch_size))
            if throw_store_event_batch_error:
                stack.enter_context(
                    patch(
                        "dagster._core.storage.event_log.base.EventLogStorage.store_event_batch",
                        side_effect=Exception("failed"),
                    )
                )
            run_backfill_to_completion(
                asset_graph,
                assets_by_repo_name,
                backfill_data,
                [],
                instance,
            )
            events = instance.fetch_materializations(partitioned_asset.key, limit=5000).records
            assert len(events) == 4

            if batch_size > 0 and throw_store_event_batch_error:
                stderr = capsys.readouterr().err
                assert "Exception while storing event batch" in stderr
                assert (
                    "Falling back to storing multiple single-event storage requests...\n" in stderr
                )


def _execute_multi_single_run_iteration(partitions_def, partition_names):
    @dg.asset(partitions_def=partitions_def, backfill_policy=BackfillPolicy.single_run())
    def multi_partitioned_asset():
        return 1

    asset_graph = get_asset_graph({"repo": [multi_partitioned_asset]})
    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=partition_names,
        asset_graph=asset_graph,
        asset_selection=[multi_partitioned_asset.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=False,
        backfill_start_timestamp=create_datetime(2023, 12, 5).timestamp(),
    )
    return execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=DagsterInstance.ephemeral(),
    )


def _expanded_partition_keys(partitions_def, run_requests):
    keys = set()
    with partition_loading_context(create_datetime(2023, 12, 5)):
        for run_request in run_requests:
            keys.update(
                str(key)
                for key in partitions_def.get_partition_keys_in_range(
                    dg.PartitionKeyRange(
                        run_request.tags[ASSET_PARTITION_RANGE_START_TAG],
                        run_request.tags[ASSET_PARTITION_RANGE_END_TAG],
                    )
                )
            )
    return keys


def test_asset_backfill_single_run_multi_partitions_partial_inner() -> None:
    partitions_def = dg.MultiPartitionsDefinition(
        {
            "partition": dg.HourlyPartitionsDefinition(create_datetime(2023, 12, 1)),
            "source": dg.StaticPartitionsDefinition(["A", "B", "C"]),
        }
    )
    partition_names = [
        f"2023-12-01-0{hour}:00|{source}" for hour in range(3) for source in ["A", "B"]
    ]

    result = _execute_multi_single_run_iteration(partitions_def, partition_names)

    assert len(result.run_requests) == 1
    run_request = result.run_requests[0]
    assert run_request.partition_key is None
    assert run_request.tags.get(ASSET_PARTITION_RANGE_START_TAG) == "2023-12-01-00:00|A"
    assert run_request.tags.get(ASSET_PARTITION_RANGE_END_TAG) == "2023-12-01-02:00|B"
    assert _expanded_partition_keys(partitions_def, result.run_requests) == set(partition_names)


def test_asset_backfill_single_run_multi_partitions_partial_inner_renamed_dims() -> None:
    partitions_def = dg.MultiPartitionsDefinition(
        {
            "zpartition": dg.HourlyPartitionsDefinition(create_datetime(2023, 12, 1)),
            "asource": dg.StaticPartitionsDefinition(["A", "B", "C"]),
        }
    )
    partition_names = [
        f"{source}|2023-12-01-0{hour}:00" for hour in range(3) for source in ["A", "B"]
    ]

    result = _execute_multi_single_run_iteration(partitions_def, partition_names)

    assert len(result.run_requests) == 1
    run_request = result.run_requests[0]
    assert run_request.tags.get(ASSET_PARTITION_RANGE_START_TAG) == "A|2023-12-01-00:00"
    assert run_request.tags.get(ASSET_PARTITION_RANGE_END_TAG) == "B|2023-12-01-02:00"
    assert _expanded_partition_keys(partitions_def, result.run_requests) == set(partition_names)


def test_asset_backfill_single_run_multi_partitions_non_contiguous_inner_stays_exact() -> None:
    partitions_def = dg.MultiPartitionsDefinition(
        {
            "partition": dg.HourlyPartitionsDefinition(create_datetime(2023, 12, 1)),
            "source": dg.StaticPartitionsDefinition(["A", "B", "C"]),
        }
    )
    # {A, C} cannot be expressed as a single partition key range without also
    # selecting B, so the backfill must keep the per-range run requests.
    partition_names = [
        f"2023-12-01-0{hour}:00|{source}" for hour in range(3) for source in ["A", "C"]
    ]

    result = _execute_multi_single_run_iteration(partitions_def, partition_names)

    assert len(result.run_requests) == 2
    assert _expanded_partition_keys(partitions_def, result.run_requests) == set(partition_names)


def test_asset_backfill_single_run_multi_partitions_missing_corner_stays_exact() -> None:
    partitions_def = dg.MultiPartitionsDefinition(
        {
            "partition": dg.HourlyPartitionsDefinition(create_datetime(2023, 12, 1)),
            "source": dg.StaticPartitionsDefinition(["A", "B", "C"]),
        }
    )
    # Both per-dimension projections are contiguous, but the bounding rectangle
    # (2 hours x {A, B}) would also select 2023-12-01-01:00|B, so the backfill
    # must keep the per-range run requests instead of coalescing.
    partition_names = [
        "2023-12-01-00:00|A",
        "2023-12-01-00:00|B",
        "2023-12-01-01:00|A",
    ]

    result = _execute_multi_single_run_iteration(partitions_def, partition_names)

    assert len(result.run_requests) == 2
    assert _expanded_partition_keys(partitions_def, result.run_requests) == set(partition_names)


def test_asset_backfill_single_run_multi_partitions_dynamic_dimension() -> None:
    instance = DagsterInstance.ephemeral()
    instance.add_dynamic_partitions("dynamic_sources", ["A", "B", "C"])
    partitions_def = dg.MultiPartitionsDefinition(
        {
            "partition": dg.HourlyPartitionsDefinition(create_datetime(2023, 12, 1)),
            "source": dg.DynamicPartitionsDefinition(name="dynamic_sources"),
        }
    )
    partition_names = [
        f"2023-12-01-0{hour}:00|{source}" for hour in range(3) for source in ["A", "B"]
    ]

    @dg.asset(partitions_def=partitions_def, backfill_policy=BackfillPolicy.single_run())
    def multi_partitioned_asset():
        return 1

    asset_graph = get_asset_graph({"repo": [multi_partitioned_asset]})
    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=partition_names,
        asset_graph=asset_graph,
        asset_selection=[multi_partitioned_asset.key],
        dynamic_partitions_store=instance,
        all_partitions=False,
        backfill_start_timestamp=create_datetime(2023, 12, 5).timestamp(),
    )

    result = execute_asset_backfill_iteration_consume_generator(
        backfill_id="test_backfill_id",
        asset_backfill_data=backfill_data,
        asset_graph=asset_graph,
        instance=instance,
    )

    assert len(result.run_requests) == 1
    run_request = result.run_requests[0]
    assert run_request.tags.get(ASSET_PARTITION_RANGE_START_TAG) == "2023-12-01-00:00|A"
    assert run_request.tags.get(ASSET_PARTITION_RANGE_END_TAG) == "2023-12-01-02:00|B"


def test_asset_backfill_single_run_multi_partitions_partial_inner_to_completion() -> None:
    partitions_def = dg.MultiPartitionsDefinition(
        {
            "partition": dg.HourlyPartitionsDefinition(create_datetime(2023, 12, 1)),
            "source": dg.StaticPartitionsDefinition(["A", "B", "C"]),
        }
    )
    partition_names = [
        f"2023-12-01-0{hour}:00|{source}" for hour in range(3) for source in ["A", "B"]
    ]

    @dg.asset(partitions_def=partitions_def, backfill_policy=BackfillPolicy.single_run())
    def multi_partitioned_asset():
        return 1

    assets_by_repo_name = {"repo": [multi_partitioned_asset]}
    asset_graph = get_asset_graph(assets_by_repo_name)
    backfill_data = AssetBackfillData.from_asset_partitions(
        partition_names=partition_names,
        asset_graph=asset_graph,
        asset_selection=[multi_partitioned_asset.key],
        dynamic_partitions_store=MagicMock(spec=DynamicPartitionsStore),
        all_partitions=False,
        backfill_start_timestamp=create_datetime(2023, 12, 5).timestamp(),
    )

    instance = DagsterInstance.ephemeral()
    _, materialized, failed = run_backfill_to_completion(
        asset_graph,
        assets_by_repo_name,
        backfill_data=backfill_data,
        fail_asset_partitions=set(),
        instance=instance,
    )

    assert len(failed) == 0
    assert {akpk.partition_key for akpk in materialized} == set(partition_names)
    assert instance.get_runs_count() == 1


class _CapturingIntHandler(DbTypeHandler[int]):
    def __init__(self) -> None:
        self.output_slices: list[TableSlice] = []

    def handle_output(self, context, table_slice: TableSlice, obj: int, connection):
        self.output_slices.append(table_slice)

    def load_input(self, context, table_slice: TableSlice, connection) -> int:
        return 7

    @property
    def supported_types(self):
        return [int]


def _fake_db_io_manager(handler: _CapturingIntHandler) -> DbIOManager:
    db_client = MagicMock(
        spec=DbClient,
        get_select_statement=MagicMock(return_value=""),
        connect=MagicMock(),
        get_table_name=MagicMock(return_value="table_name"),
    )
    return DbIOManager(
        type_handlers=[handler], db_client=db_client, database="database_abc", schema=None
    )


def _expected_rectangle_slice(table: str) -> TableSlice:
    return TableSlice(
        table=table,
        schema="public",
        database="database_abc",
        partition_dimensions=[
            TablePartitionDimension(
                partition_expr="ts",
                partitions=dg.TimeWindow(
                    create_datetime(2023, 12, 1, 0), create_datetime(2023, 12, 1, 3)
                ),
            ),
            TablePartitionDimension(partition_expr="src", partitions=["A", "B"]),
        ],
    )


def test_single_run_multi_partitions_rectangle_db_io_manager_end_to_end() -> None:
    partitions_def = dg.MultiPartitionsDefinition(
        {
            "partition": dg.HourlyPartitionsDefinition(create_datetime(2023, 12, 1)),
            "source": dg.StaticPartitionsDefinition(["A", "B", "C"]),
        }
    )
    partition_names = [
        f"2023-12-01-0{hour}:00|{source}" for hour in range(3) for source in ["A", "B"]
    ]
    iteration = _execute_multi_single_run_iteration(partitions_def, partition_names)
    assert len(iteration.run_requests) == 1
    run_request = iteration.run_requests[0]

    @dg.asset(
        partitions_def=partitions_def,
        metadata={"partition_expr": {"partition": "ts", "source": "src"}},
    )
    def rectangle_asset() -> int:
        return 1

    handler = _CapturingIntHandler()
    result = dg.materialize(
        [rectangle_asset],
        resources={"io_manager": _fake_db_io_manager(handler)},
        instance=DagsterInstance.ephemeral(),
        tags={
            ASSET_PARTITION_RANGE_START_TAG: run_request.tags[ASSET_PARTITION_RANGE_START_TAG],
            ASSET_PARTITION_RANGE_END_TAG: run_request.tags[ASSET_PARTITION_RANGE_END_TAG],
        },
    )
    assert result.success
    assert handler.output_slices == [_expected_rectangle_slice("rectangle_asset")]
