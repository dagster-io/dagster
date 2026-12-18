from contextlib import nullcontext
from unittest import mock

import dagster._check as check
import pytest
from dagster import (
    AssetDep,
    AssetKey,
    AssetMaterialization,
    AssetOut,
    AssetSpec,
    DagsterInvariantViolationError,
    Definitions,
    Field,
    MonthlyPartitionsDefinition,
    TimeWindowPartitionMapping,
    asset,
    define_asset_job,
    multi_asset,
    repository,
    resource,
    static_partitioned_config,
    with_resources,
)
from dagster._core.definitions.assets.graph.asset_graph_subset import AssetGraphSubset
from dagster._core.definitions.partitions.definition import (
    DailyPartitionsDefinition,
    DynamicPartitionsDefinition,
    HourlyPartitionsDefinition,
    StaticPartitionsDefinition,
)
from dagster._core.definitions.repository_definition.repository_definition import (
    RepositoryDefinition,
)
from dagster._core.definitions.selector import JobSubsetSelector
from dagster._core.execution.asset_backfill import AssetBackfillData
from dagster._core.instance import DagsterInstance
from dagster._core.test_utils import ensure_dagster_tests_import, instance_for_test
from dagster._daemon import get_default_daemon_logger
from dagster._daemon.backfill import execute_backfill_iteration
from dagster_graphql.client.query import LAUNCH_PARTITION_BACKFILL_MUTATION
from dagster_graphql.test.utils import (
    GqlResult,
    define_out_of_process_context,
    execute_dagster_graphql,
    main_repo_location_name,
    temp_workspace_file,
)

ensure_dagster_tests_import()
from dagster_tests.declarative_automation_tests.legacy_tests.scenarios.asset_graphs import (
    root_assets_different_partitions_same_downstream,
)

GET_PARTITION_BACKFILLS_QUERY = """
  query InstanceBackfillsQuery($cursor: String, $limit: Int) {
    partitionBackfillsOrError(cursor: $cursor, limit: $limit) {
      ... on PartitionBackfills {
        results {
          id
          status
          numPartitions
          timestamp
          partitionNames
          partitionSetName
          partitionSet {
            id
            name
            mode
            pipelineName
            repositoryOrigin {
              id
              repositoryName
              repositoryLocationName
            }
          }
        }
      }
    }
  }
"""

SINGLE_BACKFILL_QUERY = """
  query SingleBackfillQuery($backfillId: String!) {
    partitionBackfillOrError(backfillId: $backfillId) {
      ... on PartitionBackfill {
        hasCancelPermission
        hasResumePermission
        partitionStatuses {
          results {
            id
            partitionName
            runId
            runStatus
          }
        }
      }
    }
  }
"""

ASSET_BACKFILL_DATA_QUERY = """
  query BackfillStatusesByAsset($backfillId: String!) {
    partitionBackfillOrError(backfillId: $backfillId) {
      ... on PartitionBackfill {
        assetBackfillData {
            rootTargetedPartitions {
                partitionKeys
                ranges {
                    start
                    end
                }
            }
        }
        isAssetBackfill
      }
    }
  }
"""

ASSET_BACKFILL_LOGS_QUERY = """
  query BackfillLogsByAsset($backfillId: String!) {
    partitionBackfillOrError(backfillId: $backfillId) {
      ... on PartitionBackfill {
        logEvents {
            events {
                message
                timestamp
                level
            }
            cursor
        }
      }
    }
  }
"""

ASSET_BACKFILL_PREVIEW_QUERY = """
query assetBackfillPreview($params: AssetBackfillPreviewParams!) {
  assetBackfillPreview(params: $params) {
    assetKey {
      path
    }
    partitions {
      partitionKeys
      ranges {
        start
        end
      }
    }
  }
}
"""

BACKFILLS_WITH_FILTERS_QUERY = """
  query BackfillsWithFiltersQuery($filters: BulkActionsFilter) {
    partitionBackfillsOrError(filters: $filters) {
      ... on PartitionBackfills {
        results {
          id
          timestamp
          status
        }
      }
    }
  }
"""


def get_repo() -> RepositoryDefinition:
    partitions_def = StaticPartitionsDefinition(["a", "b", "c", "d", "e", "f", "g"])

    @asset(partitions_def=partitions_def)
    def asset1(): ...

    @asset(partitions_def=partitions_def)
    def asset2(): ...

    @asset()
    def asset3():
        """Non-partitioned asset."""
        ...

    return Definitions(assets=[asset1, asset2, asset3]).get_repository_def()


def get_repo_with_non_partitioned_asset() -> RepositoryDefinition:
    partitions_def = StaticPartitionsDefinition(["a", "b", "c"])

    @asset(partitions_def=partitions_def)
    def asset1(): ...

    @asset
    def asset2(asset1): ...

    return Definitions(assets=[asset1, asset2]).get_repository_def()


def get_repo_with_non_subsettable_multi_asset() -> RepositoryDefinition:
    partitions_def = StaticPartitionsDefinition(["x", "y", "z"])

    @multi_asset(outs={"a": AssetOut(), "b": AssetOut()}, partitions_def=partitions_def)
    def non_subsettable_multi_asset(): ...

    return Definitions(assets=[non_subsettable_multi_asset]).get_repository_def()


def get_repo_with_missing_upstream_partition() -> RepositoryDefinition:
    upstream_partitions_def = StaticPartitionsDefinition(["a", "b"])
    downstream_partitions_def = StaticPartitionsDefinition(["a", "b", "c"])

    @asset(partitions_def=downstream_partitions_def)
    def child(parent): ...

    @asset(partitions_def=upstream_partitions_def)
    def parent(): ...

    return Definitions(assets=[child, parent]).get_repository_def()


def get_repo_with_dynamic_partition() -> RepositoryDefinition:
    dynamic_partitions_def = DynamicPartitionsDefinition(name="dynamic")

    @asset(partitions_def=dynamic_partitions_def)
    def the_asset(): ...

    return Definitions(assets=[the_asset]).get_repository_def()


def get_repo_with_root_assets_different_partitions() -> RepositoryDefinition:
    return Definitions(assets=root_assets_different_partitions_same_downstream).get_repository_def()


def test_launch_asset_backfill_read_only_context():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        # read-only context fails
        with define_out_of_process_context(
            __file__, "get_repo", instance, read_only=True
        ) as read_only_context:
            assert read_only_context.read_only
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                read_only_context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            assert launch_backfill_result
            assert launch_backfill_result.data

            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "UnauthorizedError"
            )

            launch_backfill_result = execute_dagster_graphql(
                read_only_context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionsByAssets": [
                            {
                                "assetKey": key.to_graphql_input(),
                                "partitions": {"range": {"start": "a", "end": "b"}},
                            }
                            for key in all_asset_keys
                        ]
                    }
                },
            )

            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "UnauthorizedError"
            )

        location_name = main_repo_location_name()

        # context with per-location permissions on the specific location succeeds
        with define_out_of_process_context(
            __file__,
            "get_repo",
            instance,
            read_only=True,
            read_only_locations={location_name: False},  # not read-only in this specific location
        ) as read_only_context:
            assert read_only_context.read_only
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                read_only_context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            assert launch_backfill_result
            assert launch_backfill_result.data

            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "LaunchBackfillSuccess"
            )

            backfill_id = launch_backfill_result.data["launchPartitionBackfill"]["backfillId"]

            single_backfill_result = execute_dagster_graphql(
                read_only_context, SINGLE_BACKFILL_QUERY, variables={"backfillId": backfill_id}
            )

            assert single_backfill_result.data
            assert single_backfill_result.data["partitionBackfillOrError"]["hasCancelPermission"]
            assert single_backfill_result.data["partitionBackfillOrError"]["hasResumePermission"]

            launch_backfill_result = execute_dagster_graphql(
                read_only_context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionsByAssets": [
                            {
                                "assetKey": key.to_graphql_input(),
                                "partitions": {"range": {"start": "a", "end": "b"}},
                            }
                            for key in all_asset_keys
                        ]
                    }
                },
            )

            assert launch_backfill_result
            assert launch_backfill_result.data

            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "LaunchBackfillSuccess"
            )

            # assets that aren't in the asset graph at all fail permissions check
            # because they can't be mapped to a particular code location
            launch_backfill_result = execute_dagster_graphql(
                read_only_context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [{"path": ["doesnot", "exist"]}],
                    }
                },
            )
            assert launch_backfill_result
            assert launch_backfill_result.data

            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "UnauthorizedError"
            )

            launch_backfill_result = execute_dagster_graphql(
                read_only_context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionsByAssets": [
                            {
                                "assetKey": {"path": ["doesnot", "exist"]},
                                "partitions": {"range": {"start": "a", "end": "b"}},
                            }
                        ]
                    }
                },
            )

            assert launch_backfill_result
            assert launch_backfill_result.data

            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "UnauthorizedError"
            )


def test_launch_asset_backfill_all_partitions():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                        "allPartitions": True,
                    }
                },
            )

            _backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset
            assert target_subset.asset_keys == all_asset_keys
            all_partition_keys = {"a", "b", "c", "d", "e", "f", "g"}
            assert (
                target_subset.get_partitions_subset(AssetKey("asset1")).get_partition_keys()
                == all_partition_keys
            )
            assert (
                target_subset.get_partitions_subset(AssetKey("asset2")).get_partition_keys()
                == all_partition_keys
            )


def test_launch_asset_backfill_all_partitions_asset_selection():
    repo = get_repo()

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "assetSelection": [AssetKey("asset2").to_graphql_input()],
                        "allPartitions": True,
                    }
                },
            )

            _backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset
            assert target_subset.asset_keys == {AssetKey("asset2")}
            all_partition_keys = {"a", "b", "c", "d", "e", "f", "g"}
            assert (
                target_subset.get_partitions_subset(AssetKey("asset2")).get_partition_keys()
                == all_partition_keys
            )
            assert AssetKey("asset1") not in target_subset.asset_keys


def test_launch_asset_backfill_partitions_by_asset():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionsByAssets": [
                            {
                                "assetKey": AssetKey("asset1").to_graphql_input(),
                                "partitions": {
                                    "range": {
                                        "start": "b",
                                        "end": "c",
                                    }
                                },
                            },
                            {
                                "assetKey": AssetKey("asset2").to_graphql_input(),
                            },
                            {
                                "assetKey": AssetKey("asset3").to_graphql_input(),
                            },
                        ],
                    }
                },
            )

            _backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset
            assert target_subset.asset_keys == all_asset_keys
            all_partition_keys = {"a", "b", "c", "d", "e", "f", "g"}
            assert target_subset.get_partitions_subset(AssetKey("asset1")).get_partition_keys() == {
                "b",
                "c",
            }
            assert (
                target_subset.get_partitions_subset(AssetKey("asset2")).get_partition_keys()
                == all_partition_keys
            )
            assert target_subset.non_partitioned_asset_keys == {AssetKey("asset3")}


def test_launch_asset_backfill_partitions_by_asset_multiple_ranges():
    repo = get_repo()

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionsByAssets": [
                            {
                                "assetKey": AssetKey("asset1").to_graphql_input(),
                                "partitions": {
                                    "ranges": [
                                        {"start": "b", "end": "d"},
                                        {"start": "f", "end": "g"},
                                    ]
                                },
                            },
                            {"assetKey": AssetKey("asset2").to_graphql_input()},
                        ],
                    }
                },
            )

            _backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset
            all_partition_keys = {"a", "b", "c", "d", "e", "f", "g"}
            target_partition_keys = {"b", "c", "d", "f", "g"}

            assert (
                target_subset.get_partitions_subset(AssetKey("asset1")).get_partition_keys()
                == target_partition_keys
            )
            assert (
                target_subset.get_partitions_subset(AssetKey("asset2")).get_partition_keys()
                == all_partition_keys
            )


def test_launch_asset_backfill_all_partitions_root_assets_different_partitions():
    repo = get_repo_with_root_assets_different_partitions()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_repo_with_root_assets_different_partitions", instance
        ) as context:
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                        "allPartitions": True,
                    }
                },
            )

            _backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset
            assert target_subset.get_partitions_subset(AssetKey("root1")).get_partition_keys() == {
                "a",
                "b",
            }
            assert target_subset.get_partitions_subset(AssetKey("root2")).get_partition_keys() == {
                "1",
                "2",
            }
            assert target_subset.get_partitions_subset(
                AssetKey("downstream")
            ).get_partition_keys() == {"a", "b"}


def test_launch_asset_backfill():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            assert asset_backfill_data.target_subset.asset_keys == all_asset_keys

            # on PartitionBackfills
            get_backfills_result = execute_dagster_graphql(
                context, GET_PARTITION_BACKFILLS_QUERY, variables={}
            )
            assert not get_backfills_result.errors
            assert get_backfills_result.data
            backfill_results = get_backfills_result.data["partitionBackfillsOrError"]["results"]
            assert len(backfill_results) == 1
            assert backfill_results[0]["numPartitions"] == 2
            assert backfill_results[0]["id"] == backfill_id
            assert backfill_results[0]["partitionSet"] is None
            assert backfill_results[0]["partitionSetName"] is None
            assert set(backfill_results[0]["partitionNames"]) == {"a", "b"}

            # on PartitionBackfill
            single_backfill_result = execute_dagster_graphql(
                context, SINGLE_BACKFILL_QUERY, variables={"backfillId": backfill_id}
            )
            assert not single_backfill_result.errors
            assert single_backfill_result.data
            assert (
                single_backfill_result.data["partitionBackfillOrError"]["partitionStatuses"] is None
            )


def test_launch_asset_backfill_with_nonexistent_partition_key():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "nonexistent1", "nonexistent2"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "PartitionKeysNotFoundError"
            )
            assert (
                "Partition keys `['nonexistent1', 'nonexistent2']` could not be found"
                in launch_backfill_result.data["launchPartitionBackfill"]["message"]
            )


def test_launch_asset_backfill_with_nonexistent_dynamic_partition_key():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        instance.add_dynamic_partitions("dynamic_partition", ["a", "b", "c"])
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["b", "nonexistent1", "nonexistent2"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "PartitionKeysNotFoundError"
            )
            assert (
                "Partition keys `['nonexistent1', 'nonexistent2']` could not be found"
                in launch_backfill_result.data["launchPartitionBackfill"]["message"]
            )


def test_launch_asset_backfill_with_nonexistent_upstream_partition_key():
    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_repo_with_missing_upstream_partition", instance
        ) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b", "c"],
                        "assetSelection": [{"path": ["child"]}],
                    }
                },
            )
            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "PythonError"
            )
            assert (
                "depends on non-existent partitions: EntitySubset<AssetKey(['parent'])>(DefaultPartitionsSubset(subset={'c'}"
                in launch_backfill_result.data["launchPartitionBackfill"]["message"]
            )


def test_launch_asset_backfill_with_non_subsettable_multi_asset():
    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_repo_with_non_subsettable_multi_asset", instance
        ) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["x", "y"],
                        "assetSelection": [{"path": ["a"]}],
                    }
                },
            )
            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "PythonError"
            )
            assert (
                "Backfill must include every key in a non-subsettable multi-asset, included a but not b"
                in launch_backfill_result.data["launchPartitionBackfill"]["message"]
            )

            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionsByAssets": [
                            {
                                "assetKey": {"path": ["a"]},
                                "partitions": {
                                    "range": {
                                        "start": "x",
                                        "end": "x",
                                    }
                                },
                            },
                            {
                                "assetKey": {"path": ["b"]},
                                "partitions": {
                                    "range": {
                                        "start": "x",
                                        "end": "y",
                                    }
                                },
                            },
                        ],
                    }
                },
            )
            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "PythonError"
            )
            assert (
                "Targeted subset must match between every key in a non-subsettable multi-asset, but does not match between"
                in launch_backfill_result.data["launchPartitionBackfill"]["message"]
            )

            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["x", "y"],
                        "assetSelection": [{"path": ["a"]}, {"path": ["b"]}],
                    }
                },
            )
            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "LaunchBackfillSuccess"
            )


def test_remove_partitions_defs_after_backfill_backcompat():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            assert asset_backfill_data.target_subset.asset_keys == all_asset_keys

        # Replace the asset backfill data with the backcompat serialization
        backfill = instance.get_backfills()[0]
        backcompat_backfill = backfill._replace(
            asset_backfill_data=None,
            serialized_asset_backfill_data=backfill.asset_backfill_data.serialize(  # ty: ignore[missing-attribute, missing-union-attribute]
                instance, asset_graph=repo.asset_graph
            ),
        )

        with mock.patch(
            "dagster._core.instance.DagsterInstance.get_backfills",
            return_value=[backcompat_backfill],
        ):
            # When the partitions defs are unchanged, the backfill data can be fetched
            with define_out_of_process_context(__file__, "get_repo", instance) as context:
                get_backfills_result = execute_dagster_graphql(
                    context, GET_PARTITION_BACKFILLS_QUERY, variables={}
                )
                assert not get_backfills_result.errors
                assert get_backfills_result.data

                backfill_results = get_backfills_result.data["partitionBackfillsOrError"]["results"]
                assert len(backfill_results) == 1
                assert backfill_results[0]["numPartitions"] == 2
                assert backfill_results[0]["id"] == backfill_id
                assert set(backfill_results[0]["partitionNames"]) == {"a", "b"}

            # When the partitions defs are changed, the backfill data cannot be fetched
            with define_out_of_process_context(
                __file__, "get_repo_with_non_partitioned_asset", instance
            ) as context:
                get_backfills_result = execute_dagster_graphql(
                    context, GET_PARTITION_BACKFILLS_QUERY, variables={}
                )
                assert not get_backfills_result.errors
                assert get_backfills_result.data

                backfill_results = get_backfills_result.data["partitionBackfillsOrError"]["results"]
                assert len(backfill_results) == 1
                assert backfill_results[0]["numPartitions"] == 0
                assert backfill_results[0]["id"] == backfill_id
                assert set(backfill_results[0]["partitionNames"]) == set()


def test_remove_partitions_defs_after_backfill():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            assert asset_backfill_data.target_subset.asset_keys == all_asset_keys

        with define_out_of_process_context(
            __file__, "get_repo_with_non_partitioned_asset", instance
        ) as context:
            # on PartitionBackfills
            get_backfills_result = execute_dagster_graphql(
                context, GET_PARTITION_BACKFILLS_QUERY, variables={}
            )
            assert not get_backfills_result.errors
            assert get_backfills_result.data
            backfill_results = get_backfills_result.data["partitionBackfillsOrError"]["results"]
            assert len(backfill_results) == 1
            assert backfill_results[0]["numPartitions"] == 2
            assert backfill_results[0]["id"] == backfill_id
            assert backfill_results[0]["partitionSet"] is None
            assert backfill_results[0]["partitionSetName"] is None
            assert set(backfill_results[0]["partitionNames"]) == {"a", "b"}

            # on PartitionBackfill
            single_backfill_result = execute_dagster_graphql(
                context, SINGLE_BACKFILL_QUERY, variables={"backfillId": backfill_id}
            )
            assert not single_backfill_result.errors
            assert single_backfill_result.data
            assert (
                single_backfill_result.data["partitionBackfillOrError"]["partitionStatuses"] is None
            )


def test_launch_asset_backfill_with_non_partitioned_asset():
    repo = get_repo_with_non_partitioned_asset()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_repo_with_non_partitioned_asset", instance
        ) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            _backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset
            assert target_subset.asset_keys == all_asset_keys
            assert target_subset.get_partitions_subset(AssetKey("asset1")).get_partition_keys() == {
                "a",
                "b",
            }
            assert AssetKey("asset2") in target_subset.non_partitioned_asset_keys
            assert AssetKey("asset2") not in target_subset.partitions_subsets_by_asset_key


def get_daily_hourly_repo() -> RepositoryDefinition:
    @asset(partitions_def=HourlyPartitionsDefinition(start_date="2020-01-01-00:00"))
    def hourly(): ...

    @asset(partitions_def=DailyPartitionsDefinition(start_date="2020-01-01"))
    def daily(hourly): ...

    return Definitions(assets=[hourly, daily]).get_repository_def()


def test_launch_asset_backfill_with_upstream_anchor_asset():
    repo = get_daily_hourly_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    hourly_partitions = ["2020-01-02-23:00", "2020-01-02-22:00", "2020-01-03-00:00"]

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_daily_hourly_repo", instance) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": hourly_partitions,
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset
            asset_graph = repo.asset_graph
            assert target_subset == AssetGraphSubset(
                partitions_subsets_by_asset_key={
                    AssetKey("hourly"): asset_graph.get(
                        AssetKey("hourly")
                    ).partitions_def.subset_with_partition_keys(hourly_partitions),  # ty: ignore[missing-attribute, missing-union-attribute]
                    AssetKey("daily"): asset_graph.get(
                        AssetKey("daily")
                    ).partitions_def.subset_with_partition_keys(["2020-01-02", "2020-01-03"]),  # ty: ignore[missing-attribute, missing-union-attribute]
                },
            )

            # on PartitionBackfills
            get_backfills_result = execute_dagster_graphql(
                context, GET_PARTITION_BACKFILLS_QUERY, variables={}
            )
            assert not get_backfills_result.errors
            assert get_backfills_result.data
            backfill_results = get_backfills_result.data["partitionBackfillsOrError"]["results"]
            assert len(backfill_results) == 1
            assert backfill_results[0]["numPartitions"] is None
            assert backfill_results[0]["id"] == backfill_id
            assert backfill_results[0]["partitionSet"] is None
            assert backfill_results[0]["partitionSetName"] is None
            assert backfill_results[0]["partitionNames"] is None


def get_daily_two_hourly_repo() -> RepositoryDefinition:
    @asset(partitions_def=HourlyPartitionsDefinition(start_date="2020-01-01-00:00"))
    def hourly1(): ...

    @asset(partitions_def=HourlyPartitionsDefinition(start_date="2020-01-01-00:00"))
    def hourly2(): ...

    @asset(partitions_def=DailyPartitionsDefinition(start_date="2020-01-01"))
    def daily(hourly1, hourly2): ...

    return Definitions(assets=[hourly1, hourly2, daily]).get_repository_def()


def test_launch_asset_backfill_with_two_anchor_assets():
    repo = get_daily_two_hourly_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    hourly_partitions = ["2020-01-02-23:00", "2020-01-02-22:00", "2020-01-03-00:00"]

    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_daily_two_hourly_repo", instance
        ) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": hourly_partitions,
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            _backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset
            asset_graph = repo.asset_graph
            assert target_subset == AssetGraphSubset(
                partitions_subsets_by_asset_key={
                    AssetKey("hourly1"): asset_graph.get(
                        AssetKey("hourly1")
                    ).partitions_def.subset_with_partition_keys(hourly_partitions),  # ty: ignore[missing-attribute, missing-union-attribute]
                    AssetKey("hourly2"): asset_graph.get(
                        AssetKey("hourly2")
                    ).partitions_def.subset_with_partition_keys(hourly_partitions),  # ty: ignore[missing-attribute, missing-union-attribute]
                    AssetKey("daily"): asset_graph.get(
                        AssetKey("daily")
                    ).partitions_def.subset_with_partition_keys(["2020-01-02", "2020-01-03"]),  # ty: ignore[missing-attribute, missing-union-attribute]
                },
            )


def get_daily_hourly_non_partitioned_repo() -> RepositoryDefinition:
    @asset(partitions_def=HourlyPartitionsDefinition(start_date="2020-01-01-00:00"))
    def hourly(): ...

    @asset(partitions_def=DailyPartitionsDefinition(start_date="2020-01-01"))
    def daily(hourly): ...

    @asset
    def non_partitioned(hourly): ...

    return Definitions(assets=[hourly, daily, non_partitioned]).get_repository_def()


def test_launch_asset_backfill_with_upstream_anchor_asset_and_non_partitioned_asset():
    repo = get_daily_hourly_non_partitioned_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    hourly_partitions = ["2020-01-02-23:00", "2020-01-02-22:00", "2020-01-03-00:00"]

    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_daily_hourly_non_partitioned_repo", instance
        ) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": hourly_partitions,
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset
            asset_graph = repo.asset_graph
            assert target_subset == AssetGraphSubset(
                non_partitioned_asset_keys={AssetKey("non_partitioned")},
                partitions_subsets_by_asset_key={
                    AssetKey("hourly"): (
                        asset_graph.get(AssetKey("hourly"))
                        .partitions_def.empty_subset()  # ty: ignore[missing-attribute, missing-union-attribute]
                        .with_partition_keys(hourly_partitions)
                    ),
                    AssetKey("daily"): (
                        asset_graph.get(AssetKey("daily"))
                        .partitions_def.empty_subset()  # ty: ignore[missing-attribute, missing-union-attribute]
                        .with_partition_keys(["2020-01-02", "2020-01-03"])
                    ),
                },
            )

            asset_backfill_data_result = execute_dagster_graphql(
                context, ASSET_BACKFILL_DATA_QUERY, variables={"backfillId": backfill_id}
            )
            assert asset_backfill_data_result.data
            assert (
                asset_backfill_data_result.data["partitionBackfillOrError"]["isAssetBackfill"]
                is True
            )
            targeted_ranges = asset_backfill_data_result.data["partitionBackfillOrError"][
                "assetBackfillData"
            ]["rootTargetedPartitions"]["ranges"]
            assert len(targeted_ranges) == 1
            assert targeted_ranges[0]["start"] == "2020-01-02-22:00"
            assert targeted_ranges[0]["end"] == "2020-01-03-00:00"


def test_asset_backfill_non_existant_asset_keys():
    repo = get_daily_hourly_non_partitioned_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    hourly_partitions = ["2020-01-02-23:00", "2020-01-02-22:00", "2020-01-03-00:00"]

    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_daily_hourly_non_partitioned_repo", instance
        ) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": hourly_partitions,
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            backfill_id, _asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )

            asset_backfill_data_result = execute_dagster_graphql(
                context, ASSET_BACKFILL_DATA_QUERY, variables={"backfillId": backfill_id}
            )
            assert asset_backfill_data_result.data
            assert (
                asset_backfill_data_result.data["partitionBackfillOrError"]["isAssetBackfill"]
                is True
            )
            targeted_ranges = asset_backfill_data_result.data["partitionBackfillOrError"][
                "assetBackfillData"
            ]["rootTargetedPartitions"]["ranges"]
            assert len(targeted_ranges) == 1
            assert targeted_ranges[0]["start"] == "2020-01-02-22:00"
            assert targeted_ranges[0]["end"] == "2020-01-03-00:00"

        # Load the backfill data in a different context where the targeted asset keys no longer exist
        with define_out_of_process_context(__file__, "get_repo", instance) as other_context:
            asset_backfill_data_result = execute_dagster_graphql(
                other_context, ASSET_BACKFILL_DATA_QUERY, variables={"backfillId": backfill_id}
            )
            assert asset_backfill_data_result.data
            assert (
                asset_backfill_data_result.data["partitionBackfillOrError"]["isAssetBackfill"]
                is True
            )
            assert (
                asset_backfill_data_result.data["partitionBackfillOrError"]["assetBackfillData"][
                    "rootTargetedPartitions"
                ]
                is None
            )


def test_asset_backfill_status_only_unpartitioned_assets():
    repo = get_daily_hourly_non_partitioned_repo()

    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_daily_hourly_non_partitioned_repo", instance
        ) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "allPartitions": True,
                        "assetSelection": [AssetKey("non_partitioned").to_graphql_input()],
                    }
                },
            )
            backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            target_subset = asset_backfill_data.target_subset

            assert target_subset == AssetGraphSubset(
                non_partitioned_asset_keys={AssetKey("non_partitioned")},
            )

            asset_backfill_data_result = execute_dagster_graphql(
                context, ASSET_BACKFILL_DATA_QUERY, variables={"backfillId": backfill_id}
            )
            assert asset_backfill_data_result.data
            assert (
                asset_backfill_data_result.data["partitionBackfillOrError"]["isAssetBackfill"]
                is True
            )
            assert (
                asset_backfill_data_result.data["partitionBackfillOrError"]["assetBackfillData"][
                    "rootTargetedPartitions"
                ]
                is None
            )


def test_asset_backfill_preview_time_partitioned():
    repo = get_daily_hourly_non_partitioned_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    hourly_partitions = ["2020-01-02-23:00", "2020-01-02-22:00", "2020-01-03-00:00"]

    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_daily_hourly_non_partitioned_repo", instance
        ) as context:
            backfill_preview_result = execute_dagster_graphql(
                context,
                ASSET_BACKFILL_PREVIEW_QUERY,
                variables={
                    "params": {
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                        "partitionNames": hourly_partitions,
                    }
                },
            )

            target_asset_partitions = backfill_preview_result.data["assetBackfillPreview"]
            assert len(target_asset_partitions) == 3

            # Assert toposorted
            assert target_asset_partitions[0]["assetKey"] == {"path": ["hourly"]}
            assert target_asset_partitions[0]["partitions"]["ranges"] == [
                {"start": "2020-01-02-22:00", "end": "2020-01-03-00:00"}
            ]
            assert target_asset_partitions[0]["partitions"]["partitionKeys"] is None

            assert target_asset_partitions[1]["assetKey"] == {"path": ["daily"]}
            assert target_asset_partitions[1]["partitions"]["ranges"] == [
                {"start": "2020-01-02", "end": "2020-01-03"}
            ]
            assert target_asset_partitions[1]["partitions"]["partitionKeys"] is None

            assert target_asset_partitions[2]["assetKey"] == {"path": ["non_partitioned"]}
            assert target_asset_partitions[2]["partitions"] is None


def test_asset_backfill_preview_include_upstream():
    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_daily_hourly_non_partitioned_repo", instance
        ) as context:
            backfill_preview_result = execute_dagster_graphql(
                context,
                ASSET_BACKFILL_PREVIEW_QUERY,
                variables={
                    "params": {
                        "partitionNames": ["2020-01-02"],
                        "assetSelection": [{"path": ["daily"]}],
                        "includeMissingUpstream": True,
                    }
                },
            )

            target_asset_partitions = backfill_preview_result.data["assetBackfillPreview"]
            assert len(target_asset_partitions) == 2

            assert target_asset_partitions[0]["assetKey"] == {"path": ["hourly"]}
            assert target_asset_partitions[0]["partitions"]["ranges"] == [
                {"start": "2020-01-02-00:00", "end": "2020-01-02-23:00"}
            ]

            assert target_asset_partitions[1]["assetKey"] == {"path": ["daily"]}
            assert target_asset_partitions[1]["partitions"]["ranges"] == [
                {"start": "2020-01-02", "end": "2020-01-02"}
            ]


def test_launch_asset_backfill_include_upstream():
    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_daily_hourly_non_partitioned_repo", instance
        ) as context:
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["2020-01-02"],
                        "assetSelection": [{"path": ["daily"]}],
                        "includeMissingUpstream": True,
                    }
                },
            )
            _, asset_backfill_data = _get_backfill_data(
                launch_backfill_result,
                instance,
                get_daily_hourly_non_partitioned_repo(),
            )

            assert asset_backfill_data.target_subset.asset_keys == {
                AssetKey("hourly"),
                AssetKey("daily"),
            }

            hourly_partitions = set(
                asset_backfill_data.target_subset.get_partitions_subset(
                    AssetKey("hourly")
                ).get_partition_keys()
            )
            assert len(hourly_partitions) == 24
            assert "2020-01-02-00:00" in hourly_partitions
            assert "2020-01-02-23:00" in hourly_partitions


def test_asset_backfill_preview_static_partitioned():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys
    partition_keys = ["a", "b"]

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            backfill_preview_result = execute_dagster_graphql(
                context,
                ASSET_BACKFILL_PREVIEW_QUERY,
                variables={
                    "params": {
                        "partitionNames": partition_keys,
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )

            target_asset_partitions = backfill_preview_result.data["assetBackfillPreview"]
            assert len(target_asset_partitions) == 3

            # Assert toposorted
            assert target_asset_partitions[0]["assetKey"] == {"path": ["asset1"]}
            assert target_asset_partitions[0]["partitions"]["ranges"] is None
            assert set(target_asset_partitions[0]["partitions"]["partitionKeys"]) == set(
                partition_keys
            )

            assert target_asset_partitions[1]["assetKey"] == {"path": ["asset2"]}
            assert target_asset_partitions[1]["partitions"]["ranges"] is None
            assert set(target_asset_partitions[1]["partitions"]["partitionKeys"]) == set(
                partition_keys
            )

            assert target_asset_partitions[2]["assetKey"] == {"path": ["asset3"]}
            assert target_asset_partitions[2]["partitions"] is None


def test_asset_backfill_error_raised_upon_invalid_params_provided():
    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_daily_hourly_non_partitioned_repo", instance
        ) as context:
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionsByAssets": [
                            {
                                "assetKey": {"path": ["hourly"]},
                                "partitions": {
                                    "range": {
                                        "start": "2024-01-01-00:00",
                                        "end": "2024-01-01-01:00",
                                    }
                                },
                            }
                        ],
                        "assetSelection": [{"path": ["hourly"]}],
                    }
                },
            )
            assert launch_backfill_result.data
            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "PythonError"
            )
            assert (
                "partitions_by_assets cannot be used together with asset_selection, selector, or partitionNames"
                in launch_backfill_result.data["launchPartitionBackfill"]["message"]
            )


def test_asset_backfill_error_raised_upon_conflicting_range_params_provided():
    with instance_for_test() as instance:
        with define_out_of_process_context(
            __file__, "get_daily_hourly_non_partitioned_repo", instance
        ) as context:
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionsByAssets": [
                            {
                                "assetKey": {"path": ["hourly"]},
                                "partitions": {
                                    "range": {
                                        "start": "2024-01-01-00:00",
                                        "end": "2024-01-01-01:00",
                                    },
                                    "ranges": [
                                        {
                                            "start": "2024-01-01-00:00",
                                            "end": "2024-01-01-01:00",
                                        }
                                    ],
                                },
                            }
                        ],
                    }
                },
            )
            assert launch_backfill_result.data
            assert (
                launch_backfill_result.data["launchPartitionBackfill"]["__typename"]
                == "PythonError"
            )
            assert (
                "Received partitionsSelector with values for both 'range' and 'ranges'. Only one should be provided."
                in launch_backfill_result.data["launchPartitionBackfill"]["message"]
            )


def _get_backfill_data(
    launch_backfill_result: GqlResult,
    instance: DagsterInstance,
    repo,
) -> tuple[str, AssetBackfillData]:
    assert launch_backfill_result
    assert launch_backfill_result.data
    assert "backfillId" in launch_backfill_result.data["launchPartitionBackfill"], (
        _get_error_message(launch_backfill_result)
    )

    backfill_id = launch_backfill_result.data["launchPartitionBackfill"]["backfillId"]

    backfills = instance.get_backfills()
    assert len(backfills) == 1
    backfill = backfills[0]
    assert backfill.backfill_id == backfill_id
    assert backfill.asset_backfill_data

    return backfill_id, backfill.asset_backfill_data


def _get_error_message(launch_backfill_result: GqlResult) -> str | None:
    return (
        (
            "".join(launch_backfill_result.data["launchPartitionBackfill"]["stack"])
            + launch_backfill_result.data["launchPartitionBackfill"]["message"]
        )
        if "message" in launch_backfill_result.data["launchPartitionBackfill"]
        else None
    )


def test_backfill_logs():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        # need to override this method on the instance since it defaults ot False in OSS. When we enable this
        # feature in OSS we can remove this override
        def override_backfill_storage_setting(self):
            return True

        instance.backfill_log_storage_enabled = override_backfill_storage_setting.__get__(  # ty: ignore[invalid-assignment]
            instance, DagsterInstance
        )
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            # launchPartitionBackfill
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                    }
                },
            )
            backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )
            assert asset_backfill_data.target_subset.asset_keys == all_asset_keys

            list(
                execute_backfill_iteration(
                    context.process_context, get_default_daemon_logger("BackfillDaemon")
                )
            )

            backfill_logs = execute_dagster_graphql(
                context,
                ASSET_BACKFILL_LOGS_QUERY,
                variables={
                    "backfillId": backfill_id,
                },
            )

            assert len(backfill_logs.data["partitionBackfillOrError"]["logEvents"]["events"]) > 0


def test_get_backfills_with_filters():
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            # launchPartitionBackfill
            all_backfills = []
            for _ in range(5):
                launch_backfill_result = execute_dagster_graphql(
                    context,
                    LAUNCH_PARTITION_BACKFILL_MUTATION,
                    variables={
                        "backfillParams": {
                            "partitionNames": ["a", "b"],
                            "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                        }
                    },
                )
                assert "backfillId" in launch_backfill_result.data["launchPartitionBackfill"], (
                    _get_error_message(launch_backfill_result)
                )

                backfill_id = launch_backfill_result.data["launchPartitionBackfill"]["backfillId"]
                backfill = instance.get_backfill(backfill_id)
                assert backfill is not None
                all_backfills.append(backfill)

            get_backfills_result = execute_dagster_graphql(
                context,
                BACKFILLS_WITH_FILTERS_QUERY,
                variables={"filters": {"createdBefore": all_backfills[3].backfill_timestamp}},
            )
            assert not get_backfills_result.errors
            assert get_backfills_result.data
            backfill_results = get_backfills_result.data["partitionBackfillsOrError"]["results"]

            for result in backfill_results:
                assert result["timestamp"] < all_backfills[3].backfill_timestamp

            get_backfills_result = execute_dagster_graphql(
                context,
                BACKFILLS_WITH_FILTERS_QUERY,
                variables={"filters": {"createdAfter": all_backfills[3].backfill_timestamp}},
            )
            assert not get_backfills_result.errors
            assert get_backfills_result.data
            backfill_results = get_backfills_result.data["partitionBackfillsOrError"]["results"]

            for result in backfill_results:
                assert result["timestamp"] > all_backfills[3].backfill_timestamp

            get_backfills_result = execute_dagster_graphql(
                context,
                BACKFILLS_WITH_FILTERS_QUERY,
                variables={"filters": {"statuses": ["REQUESTED"]}},
            )


def test_launch_asset_backfill_with_run_config_data():
    """Test that asset backfill can be launched with runConfigData."""
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            # Test with runConfigData containing various configuration options
            run_config_data = {
                "ops": {
                    "asset1": {"config": {"some_param": "test_value", "another_param": 42}},
                    "asset2": {"config": {"nested_config": {"key": "value"}}},
                },
                "resources": {"some_resource": {"config": {"resource_param": "resource_value"}}},
            }

            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                        "runConfigData": run_config_data,
                    }
                },
            )

            backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )

            # Verify the backfill was created successfully
            assert asset_backfill_data.target_subset.asset_keys == all_asset_keys

            # Verify the runConfigData was stored correctly
            backfill = instance.get_backfill(backfill_id)
            assert backfill is not None
            assert backfill.run_config == run_config_data

            # Test that the backfill can be queried and shows the correct configuration
            single_backfill_result = execute_dagster_graphql(
                context, SINGLE_BACKFILL_QUERY, variables={"backfillId": backfill_id}
            )
            assert not single_backfill_result.errors
            assert single_backfill_result.data


def test_launch_asset_backfill_with_empty_run_config_data():
    """Test that asset backfill can be launched with empty runConfigData."""
    repo = get_repo()
    all_asset_keys = repo.asset_graph.materializable_asset_keys

    with instance_for_test() as instance:
        with define_out_of_process_context(__file__, "get_repo", instance) as context:
            # Test with empty runConfigData
            launch_backfill_result = execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={
                    "backfillParams": {
                        "partitionNames": ["a", "b"],
                        "assetSelection": [key.to_graphql_input() for key in all_asset_keys],
                        "runConfigData": {},
                    }
                },
            )

            backfill_id, asset_backfill_data = _get_backfill_data(
                launch_backfill_result, instance, repo
            )

            # Verify the backfill was created successfully
            assert asset_backfill_data.target_subset.asset_keys == all_asset_keys

            # Verify the runConfigData was stored correctly
            backfill = instance.get_backfill(backfill_id)
            assert backfill is not None
            assert backfill.run_config == {}


def get_portfolio_checkpoint_repo():
    @asset(
        partitions_def=MonthlyPartitionsDefinition("2023-01-01"),
        deps=[
            AssetDep(
                "portfolio",
                partition_mapping=TimeWindowPartitionMapping(
                    start_offset=-1,
                    end_offset=-1,
                    allow_nonexistent_upstream_partitions=True,
                ),
            )
        ],
    )
    def portfolio(): ...

    return Definitions(assets=[portfolio]).get_repository_def()


@pytest.mark.parametrize("already_built", [False, True])
def test_missing_upstream_checkpoint_preview_matches_launch(already_built):
    key = AssetKey("portfolio")
    with instance_for_test() as instance:
        instance.report_runless_asset_event(AssetMaterialization(key, partition="2023-04-01"))
        if already_built:
            instance.report_runless_asset_event(AssetMaterialization(key, partition="2023-06-01"))
        with define_out_of_process_context(
            __file__, "get_portfolio_checkpoint_repo", instance
        ) as context:
            params = {
                "assetSelection": [{"path": ["portfolio"]}],
                "partitionNames": ["2023-06-01"],
                "includeMissingUpstream": True,
            }
            preview = execute_dagster_graphql(
                context, ASSET_BACKFILL_PREVIEW_QUERY, variables={"params": params}
            )
            assert preview.data["assetBackfillPreview"] == [
                {
                    "assetKey": {"path": ["portfolio"]},
                    "partitions": {
                        "ranges": [{"start": "2023-05-01", "end": "2023-06-01"}],
                        "partitionKeys": None,
                    },
                }
            ]
            launch = execute_dagster_graphql(
                context, LAUNCH_PARTITION_BACKFILL_MUTATION, variables={"backfillParams": params}
            )
            _, data = _get_backfill_data(launch, instance, get_portfolio_checkpoint_repo())
            assert set(data.target_subset.get_partitions_subset(key).get_partition_keys()) == {
                "2023-05-01",
                "2023-06-01",
            }


@pytest.mark.parametrize("per_asset", [False, True])
def test_missing_upstream_launch_checks_expanded_permissions(per_asset):
    params = (
        {
            "partitionsByAssets": [
                {
                    "assetKey": {"path": ["daily"]},
                    "partitions": {"range": {"start": "2020-01-02", "end": "2020-01-02"}},
                }
            ]
        }
        if per_asset
        else {"assetSelection": [{"path": ["daily"]}], "partitionNames": ["2020-01-02"]}
    )
    with (
        instance_for_test() as instance,
        define_out_of_process_context(
            __file__, "get_daily_hourly_non_partitioned_repo", instance
        ) as context,
        mock.patch(
            "dagster_graphql.implementation.utils.has_permission_for_asset_graph",
            side_effect=lambda info, graph, keys, perm: AssetKey("hourly") not in keys,
        ),
    ):
        result = execute_dagster_graphql(
            context,
            LAUNCH_PARTITION_BACKFILL_MUTATION,
            variables={"backfillParams": {**params, "includeMissingUpstream": True}},
        )
        assert result.data["launchPartitionBackfill"]["__typename"] == "UnauthorizedError"
        assert not instance.get_backfills()


def test_missing_upstream_all_partitions_preview_matches_launch():
    key = AssetKey("asset1")
    with (
        instance_for_test() as instance,
        define_out_of_process_context(
            __file__, "get_repo_with_non_partitioned_asset", instance
        ) as context,
    ):
        instance.report_runless_asset_event(AssetMaterialization(key, partition="b"))
        params = {
            "assetSelection": [{"path": ["asset2"]}],
            "allPartitions": True,
            "includeMissingUpstream": True,
        }
        conflicting = {**params, "partitionNames": ["a"]}
        with pytest.raises(check.CheckError, match="Can't provide both"):
            execute_dagster_graphql(
                context, ASSET_BACKFILL_PREVIEW_QUERY, variables={"params": conflicting}
            )
        invalid_launch = execute_dagster_graphql(
            context, LAUNCH_PARTITION_BACKFILL_MUTATION, variables={"backfillParams": conflicting}
        )
        assert "Can't provide both" in invalid_launch.data["launchPartitionBackfill"]["message"]
        assert not instance.get_backfills()
        preview = execute_dagster_graphql(
            context,
            ASSET_BACKFILL_PREVIEW_QUERY,
            variables={"params": params},
        )
        parent, child = preview.data["assetBackfillPreview"]
        assert parent["assetKey"] == key.to_graphql_input()
        assert set(parent["partitions"]["partitionKeys"]) == {"a", "c"}
        assert child["assetKey"] == {"path": ["asset2"]} and child["partitions"] is None
        launch = execute_dagster_graphql(
            context, LAUNCH_PARTITION_BACKFILL_MUTATION, variables={"backfillParams": params}
        )
        _, data = _get_backfill_data(launch, instance, get_repo_with_non_partitioned_asset())
        assert set(data.target_subset.get_partitions_subset(key).get_partition_keys()) == {"a", "c"}
        assert data.target_subset.non_partitioned_asset_keys == {AssetKey("asset2")}


def get_named_backfill_repo():
    @static_partitioned_config(["blue"])
    def desk_config(key):
        return {"ops": {"prices": {"config": {"desk": key}}}}

    @asset(partitions_def=desk_config.partitions_def, config_schema={"desk": str})
    def prices(): ...

    job = define_asset_job("desk_job", selection=[prices], config=desk_config)
    return Definitions(assets=[prices], jobs=[job]).get_repository_def()


def test_missing_upstream_named_job_retains_partition_config():
    with (
        instance_for_test() as instance,
        define_out_of_process_context(__file__, "get_named_backfill_repo", instance) as context,
    ):
        params = {
            "selector": {
                "partitionSetName": "desk_job_partition_set",
                "repositorySelector": {
                    "repositoryLocationName": main_repo_location_name(),
                    "repositoryName": get_named_backfill_repo().name,
                },
            },
            "assetSelection": [{"path": ["prices"]}],
            "partitionNames": ["blue"],
            "forceSynchronousSubmission": True,
        }
        rejected = execute_dagster_graphql(
            context,
            LAUNCH_PARTITION_BACKFILL_MUTATION,
            variables={"backfillParams": {**params, "includeMissingUpstream": True}},
        )
        assert "without a job selector" in rejected.data["launchPartitionBackfill"]["message"]
        assert not instance.get_runs()
        assert not instance.get_backfills()
        with mock.patch.object(instance, "submit_run"):
            launched = execute_dagster_graphql(
                context, LAUNCH_PARTITION_BACKFILL_MUTATION, variables={"backfillParams": params}
            )
        assert launched.data["launchPartitionBackfill"]["__typename"] == "LaunchBackfillSuccess", (
            _get_error_message(launched)
        )
        (run,) = instance.get_runs()
        assert run.job_name == "desk_job"
        assert run.run_config["ops"]["prices"]["config"] == {"desk": "blue"}


def test_missing_upstream_preview_reports_unschedulable_parent():
    with (
        instance_for_test() as instance,
        define_out_of_process_context(
            __file__, "get_repo_with_missing_upstream_partition", instance
        ) as context,
    ):
        params = {
            "assetSelection": [{"path": ["child"]}],
            "partitionNames": ["c"],
            "includeMissingUpstream": True,
        }
        with pytest.raises(
            DagsterInvariantViolationError, match=r"non-existent partitions in parent.*'c'"
        ):
            execute_dagster_graphql(
                context, ASSET_BACKFILL_PREVIEW_QUERY, variables={"params": params}
            )
        result = execute_dagster_graphql(
            context, LAUNCH_PARTITION_BACKFILL_MUTATION, variables={"backfillParams": params}
        )
        assert (
            "non-existent partitions in parent" in result.data["launchPartitionBackfill"]["message"]
        )
        assert not instance.get_backfills()


def external_parent_defs():
    external = AssetSpec("feed", partitions_def=StaticPartitionsDefinition(["a"]))

    @asset(partitions_def=StaticPartitionsDefinition(["a", "b"]), deps=[external])
    def report(): ...

    return Definitions(assets=[external, report])


def test_missing_upstream_external_parent():
    with (
        instance_for_test() as instance,
        define_out_of_process_context(__file__, "external_parent_defs", instance) as context,
    ):
        params = {
            "assetSelection": [{"path": ["report"]}],
            "partitionNames": ["b"],
            "includeMissingUpstream": True,
        }
        with pytest.raises(
            DagsterInvariantViolationError, match=r"non-existent partitions in feed.*'b'"
        ):
            execute_dagster_graphql(
                context, ASSET_BACKFILL_PREVIEW_QUERY, variables={"params": params}
            )
        result = execute_dagster_graphql(
            context, LAUNCH_PARTITION_BACKFILL_MUTATION, variables={"backfillParams": params}
        )
        assert (
            "non-existent partitions in feed" in result.data["launchPartitionBackfill"]["message"]
        )
        assert not instance.get_backfills()

        params["partitionNames"] = ["a"]
        preview = execute_dagster_graphql(
            context, ASSET_BACKFILL_PREVIEW_QUERY, variables={"params": params}
        )
        assert [row["assetKey"] for row in preview.data["assetBackfillPreview"]] == [
            {"path": ["report"]}
        ]
        launched = execute_dagster_graphql(
            context, LAUNCH_PARTITION_BACKFILL_MUTATION, variables={"backfillParams": params}
        )
        backfill = instance.get_backfill(launched.data["launchPartitionBackfill"]["backfillId"])
        assert backfill is not None
        assert backfill.asset_selection == [AssetKey("report")]


def same_repository_config_defs():
    @asset
    def prices(): ...

    @resource(config_schema={"desk": str})
    def warehouse(): ...

    @asset(
        deps=[prices],
        partitions_def=StaticPartitionsDefinition(["a"]),
        config_schema={"desk": str},
        required_resource_keys={"warehouse"},
    )
    def portfolio(): ...

    return Definitions(assets=[prices, portfolio], resources={"warehouse": warehouse})


def test_missing_upstream_same_repository_subset_run_config():
    config = {
        "ops": {"portfolio": {"config": {"desk": "ny"}}},
        "resources": {"warehouse": {"config": {"desk": "ny"}}},
    }
    with (
        instance_for_test() as instance,
        define_out_of_process_context(__file__, "same_repository_config_defs", instance) as context,
    ):
        result = execute_dagster_graphql(
            context,
            LAUNCH_PARTITION_BACKFILL_MUTATION,
            variables={
                "backfillParams": {
                    "assetSelection": [{"path": ["portfolio"]}],
                    "partitionNames": ["a"],
                    "includeMissingUpstream": True,
                    "runConfigData": config,
                }
            },
        ).data["launchPartitionBackfill"]
        backfill = instance.get_backfill(result["backfillId"])
        assert backfill and backfill.asset_selection and backfill.run_config == config
        assert set(backfill.asset_selection) == {AssetKey("prices"), AssetKey("portfolio")}
        for key in backfill.asset_selection:
            handle = context.asset_graph.get_repository_handle(key)
            location = context.get_code_location(handle.location_name)
            job = location.get_job(
                JobSubsetSelector(
                    location_name=handle.location_name,
                    repository_name=handle.repository_name,
                    job_name="__ASSET_JOB",
                    op_selection=None,
                    asset_selection={key},
                )
            )
            plan = location.get_execution_plan(
                job,
                backfill.run_config,
                step_keys_to_execute=None,
                known_state=None,
                instance=instance,
            )
            assert plan.step_keys_in_plan == [key.to_user_string()]


@repository
def feed_repo():
    @resource(config_schema={"feed": Field(str, default_value="default")})
    def warehouse(): ...

    @asset(partitions_def=StaticPartitionsDefinition(["a"]), required_resource_keys={"warehouse"})
    def prices(): ...

    return with_resources([prices], {"warehouse": warehouse})


@repository
def portfolio_repo():
    @resource(config_schema={"desk": Field(str, default_value="default")})
    def warehouse(): ...

    @asset(
        partitions_def=StaticPartitionsDefinition(["a"]),
        deps=["prices"],
        required_resource_keys={"warehouse"},
    )
    def portfolio(): ...

    return with_resources([portfolio], {"warehouse": warehouse})


@pytest.mark.parametrize("per_asset", [False, True])
@pytest.mark.parametrize("shared_location", [False, True])
def test_missing_upstream_config_cross_repository(per_asset, shared_location):
    key = {"path": ["portfolio"]}
    selection = (
        {
            "partitionsByAssets": [
                {"assetKey": key, "partitions": {"range": {"start": "a", "end": "a"}}}
            ]
        }
        if per_asset
        else {"assetSelection": [key], "partitionNames": ["a"]}
    )
    config = {"resources": {"warehouse": {"config": {"desk": "ny"}}}}
    params = {**selection, "includeMissingUpstream": True}
    with (
        instance_for_test() as instance,
        (
            nullcontext(__file__)
            if shared_location
            else temp_workspace_file(
                [("feed", __file__, "feed_repo"), ("strategy", __file__, "portfolio_repo")]
            )
        ) as workspace,
        define_out_of_process_context(workspace, None, instance) as context,
    ):

        def launch(run_config):
            return execute_dagster_graphql(
                context,
                LAUNCH_PARTITION_BACKFILL_MUTATION,
                variables={"backfillParams": {**params, "runConfigData": run_config}},
            ).data["launchPartitionBackfill"]

        rejected = launch(config)
        location = main_repo_location_name() if shared_location else "feed"
        assert f"additional repositories: feed_repo@{location}" in rejected["message"]
        assert not instance.get_backfills()
        expanded = launch({})
        expanded_backfill = instance.get_backfill(expanded["backfillId"])
        assert expanded_backfill and expanded_backfill.asset_selection
        assert set(expanded_backfill.asset_selection) == {
            AssetKey("prices"),
            AssetKey("portfolio"),
        }

        instance.report_runless_asset_event(AssetMaterialization(AssetKey("prices"), partition="a"))
        configured = launch(config)
        backfill = instance.get_backfill(configured["backfillId"])
        assert backfill is not None
        assert backfill.asset_selection == [AssetKey("portfolio")]
        assert backfill.run_config == config
