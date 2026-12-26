import time
from unittest import mock

import dagster as dg
from dagster import AssetKey, DagsterEvent, DagsterEventType
from dagster._core.definitions.asset_checks.asset_check_evaluation import (
    AssetCheckEvaluation,
    AssetCheckEvaluationPlanned,
    AssetCheckEvaluationTargetMaterializationData,
)
from dagster._core.definitions.asset_checks.asset_check_spec import AssetCheckSeverity
from dagster._core.definitions.events import AssetMaterialization
from dagster._core.definitions.metadata import MetadataValue
from dagster._core.definitions.partitions.subset.default import DefaultPartitionsSubset
from dagster._core.event_api import EventLogRecord
from dagster._core.events import StepMaterializationData
from dagster._core.events.log import EventLogEntry
from dagster._core.execution.api import create_execution_plan
from dagster._core.snap import snapshot_from_execution_plan
from dagster._core.storage.asset_check_execution_record import AssetCheckInstanceSupport
from dagster._core.test_utils import create_run_for_test, poll_for_finished_run
from dagster._core.utils import make_new_run_id
from dagster._core.workspace.context import WorkspaceRequestContext
from dagster_graphql.client.query import ERROR_FRAGMENT
from dagster_graphql.test.utils import execute_dagster_graphql, infer_job_selector

from dagster_graphql_tests.graphql.graphql_context_test_suite import (
    ExecutingGraphQLContextTestMatrix,
)

GET_ASSET_CHECK_DETAILS_QUERY = """
query AssetNodeChecksLimitQuery($assetKeys: [AssetKeyInput!], $limit: Int) {
    assetNodes(assetKeys: $assetKeys) {
        assetKey {
            path
        }
        assetChecksOrError(limit: $limit) {
            ... on AssetChecks {
                checks {
                    name
                    description
                    canExecuteIndividually
                    blocking
                    additionalAssetKeys {
                        path
                    }
                }
            }
        }
    }
}
"""

GET_ASSET_CHECK_NAMES_QUERY = """
query AssetNodeChecksLimitQuery($assetKeys: [AssetKeyInput!], $limit: Int, $pipelineSelector: PipelineSelector) {
    assetNodes(assetKeys: $assetKeys, pipeline: $pipelineSelector) {
        assetKey {
            path
        }
        assetChecksOrError(limit: $limit, pipeline: $pipelineSelector) {
            ... on AssetChecks {
                checks {
                    name
                }
            }
        }
    }
}
"""

GET_ASSET_CHECK_PARTITION_KEYS_QUERY = """
query AssetCheckPartitionKeysQuery($assetKeys: [AssetKeyInput!], $startIdx: Int, $endIdx: Int) {
    assetNodes(assetKeys: $assetKeys) {
        assetChecksOrError {
            ... on AssetChecks {
                checks {
                    name
                    partitionKeysByDimension(startIdx: $startIdx, endIdx: $endIdx) {
                        name
                        partitionKeys
                    }
                }
            }
        }
    }
}
"""

GET_ASSET_CHECK_HISTORY_WITH_ID = """
query GetAssetChecksQuery($assetKey: AssetKeyInput!, $checkName: String!, $limit: Int!, $cursor: String) {
    assetCheckExecutions(assetKey: $assetKey, checkName: $checkName, limit: $limit, cursor: $cursor) {
        id
        status
        runId
    }
}
"""


GET_ASSET_CHECK_HISTORY = """
query GetAssetChecksQuery($assetKey: AssetKeyInput!, $checkName: String!) {
    assetCheckExecutions(assetKey: $assetKey, checkName: $checkName, limit: 10) {
        runId
        status
        evaluation {
            severity
            timestamp
            targetMaterialization {
                storageId
                runId
                timestamp
            }
            metadataEntries {
                label
            }
            description
        }
    }
}
"""

GET_LATEST_EXECUTION = """
query GetLatestExecution($assetKey: AssetKeyInput!) {
    assetNodes(assetKeys: [$assetKey]) {
        assetChecksOrError {
            ... on AssetChecks {
                checks {
                    name
                    executionForLatestMaterialization {
                        runId
                        status
                    }
                }
            }
        }
    }
}
"""

GET_ASSET_CHECK_HISTORY_WITH_STEP_KEY = """
query GetAssetChecksQuery($assetKey: AssetKeyInput!, $checkName: String!) {
    assetCheckExecutions(assetKey: $assetKey, checkName: $checkName, limit: 10) {
        runId
        status
        stepKey
    }
}
"""

GET_LOGS_FOR_RUN = """
query GetLogsForRun($runId: ID!) {
  logsForRun(runId: $runId) {
    __typename
    ... on EventConnection {
      events {
        __typename
      }
    }
  }
}
"""


LAUNCH_PIPELINE_EXECUTION_MUTATION = (
    ERROR_FRAGMENT
    + """
mutation($executionParams: ExecutionParams!) {
  launchPipelineExecution(executionParams: $executionParams) {
    __typename

    ... on InvalidStepError {
      invalidStepKey
    }
    ... on InvalidOutputError {
      stepKey
      invalidOutputName
    }
    ... on LaunchRunSuccess {
      run {
        runId
        pipeline {
          name
        }
        tags {
          key
          value
        }
        status
        runConfigYaml
        mode
        resolvedOpSelection
      }
    }
    ... on ConflictingExecutionParamsError {
      message
    }
    ... on PresetNotFoundError {
      preset
      message
    }
    ... on RunConfigValidationInvalid {
      pipelineName
      errors {
        __typename
        message
        path
        reason
      }
    }
    ... on PipelineNotFoundError {
      message
      pipelineName
    }
    ... on PythonError {
      ...errorFragment
    }
    ... on InvalidSubsetError {
        message
    }
  }
}
"""
)

RUN_QUERY = """
query RunQuery($runId: ID!) {
  runOrError(runId: $runId) {
    __typename
    ... on Run {
        assetSelection {
            path
        }
        assetCheckSelection {
            assetKey {
                path
            }
            name
        }
      }
    }
  }
"""

RUN_SELECTION_LIMIT_QUERY = """
query RunSelectionLimitQuery($runId: ID!, $limit: Int) {
  runOrError(runId: $runId) {
    __typename
    ... on Run {
        assetSelection(limit: $limit) {
            path
        }
        assetSelectionCount
        assetCheckSelection(limit: $limit) {
            assetKey {
                path
            }
            name
        }
        assetCheckSelectionCount
      }
    }
  }
"""

RUN_ASSET_CHECKS_QUERY = """
query RunAssetChecksQuery($runId: ID!) {
    pipelineRunOrError(runId: $runId) {
        ... on Run {
            id
            assetChecks {
                name
                assetKey {
                    path
                }
            }
        }
    }
}
"""

RUN_EXECUTION_PLAN_QUERY = """
query RunExecutionPlanQuery($runId: ID!) {
    pipelineRunOrError(runId: $runId) {
        ... on Run {
            id
            executionPlan {
                assetKeys {
                    path
                }
                assetCheckKeys {
                    name
                    assetKey {
                        path
                    }
                }
            }
        }
    }
}
"""


def _planned_event(run_id: str, planned: AssetCheckEvaluationPlanned) -> EventLogEntry:
    return EventLogEntry(
        error_info=None,
        user_message="",
        level="debug",
        run_id=run_id,
        timestamp=time.time(),
        dagster_event=DagsterEvent(
            DagsterEventType.ASSET_CHECK_EVALUATION_PLANNED.value,
            "nonce",
            event_specific_data=planned,
        ),
    )


def _evaluation_event(
    run_id: str, evaluation: AssetCheckEvaluation, timestamp=None
) -> EventLogEntry:
    return EventLogEntry(
        error_info=None,
        user_message="",
        level="debug",
        run_id=run_id,
        timestamp=timestamp or time.time(),
        dagster_event=DagsterEvent(
            DagsterEventType.ASSET_CHECK_EVALUATION.value,
            "nonce",
            event_specific_data=evaluation,
        ),
    )


def _materialization_event(run_id: str, asset_key: AssetKey) -> EventLogEntry:
    return EventLogEntry(
        error_info=None,
        user_message="",
        level="debug",
        run_id=run_id,
        timestamp=time.time(),
        dagster_event=DagsterEvent(
            DagsterEventType.ASSET_MATERIALIZATION.value,
            "nonce",
            event_specific_data=StepMaterializationData(
                materialization=AssetMaterialization(asset_key=asset_key), asset_lineage=[]
            ),
        ),
    )


class TestAssetChecks(ExecutingGraphQLContextTestMatrix):
    def test_asset_check_definitions(self, graphql_context: WorkspaceRequestContext):
        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_DETAILS_QUERY,
            variables={"assetKeys": [{"path": ["asset_1"]}]},
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetKey": {"path": ["asset_1"]},
                    "assetChecksOrError": {
                        "checks": [
                            {
                                "name": "my_check",
                                "description": "asset_1 check",
                                "canExecuteIndividually": "CAN_EXECUTE",
                                "blocking": True,
                                "additionalAssetKeys": [
                                    {"path": ["asset_two"]},
                                ],
                            }
                        ]
                    },
                }
            ]
        }

        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_DETAILS_QUERY,
            variables={"assetKeys": {"path": ["check_in_op_asset"]}},
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetKey": {"path": ["check_in_op_asset"]},
                    "assetChecksOrError": {
                        "checks": [
                            {
                                "name": "my_check",
                                "description": None,
                                "canExecuteIndividually": "REQUIRES_MATERIALIZATION",
                                "blocking": False,
                                "additionalAssetKeys": [],
                            }
                        ]
                    },
                }
            ]
        }

    def test_asset_check_partition_keys_by_dimension(
        self, graphql_context: WorkspaceRequestContext
    ):
        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_PARTITION_KEYS_QUERY,
            variables={"assetKeys": [{"path": ["partitioned_asset_for_checks"]}]},
        )
        assert res.data
        checks = res.data["assetNodes"][0]["assetChecksOrError"]["checks"]
        assert checks == [
            {
                "name": "partitioned_asset_check",
                "partitionKeysByDimension": [
                    {"name": "default", "partitionKeys": ["a", "b", "c", "d"]}
                ],
            }
        ]

    def test_asset_check_asset_node_limit(self, graphql_context: WorkspaceRequestContext):
        res = execute_dagster_graphql(graphql_context, GET_ASSET_CHECK_NAMES_QUERY)
        with_checks = [
            node for node in res.data["assetNodes"] if node["assetChecksOrError"] != {"checks": []}
        ]
        assert with_checks == [
            {
                "assetKey": {"path": ["asset_1"]},
                "assetChecksOrError": {"checks": [{"name": "my_check"}]},
            },
            {
                "assetKey": {"path": ["asset_3"]},
                "assetChecksOrError": {
                    "checks": [{"name": "asset_3_check"}, {"name": "asset_3_other_check"}]
                },
            },
            {
                "assetKey": {"path": ["check_in_op_asset"]},
                "assetChecksOrError": {"checks": [{"name": "my_check"}]},
            },
            {
                "assetKey": {"path": ["one"]},
                "assetChecksOrError": {
                    "checks": [{"name": "my_check"}, {"name": "my_other_check"}]
                },
            },
            {
                "assetKey": {"path": ["owned_asset"]},
                "assetChecksOrError": {"checks": [{"name": "owned_asset_check"}]},
            },
            {
                "assetKey": {"path": ["partitioned_asset_for_checks"]},
                "assetChecksOrError": {"checks": [{"name": "partitioned_asset_check"}]},
            },
            {
                "assetKey": {"path": ["unowned_asset"]},
                "assetChecksOrError": {"checks": [{"name": "unowned_asset_check"}]},
            },
        ]

        res = execute_dagster_graphql(
            graphql_context, GET_ASSET_CHECK_NAMES_QUERY, variables={"limit": 1}
        )
        with_checks = [
            node for node in res.data["assetNodes"] if node["assetChecksOrError"] != {"checks": []}
        ]
        assert with_checks == [
            {
                "assetKey": {"path": ["asset_1"]},
                "assetChecksOrError": {"checks": [{"name": "my_check"}]},
            },
            {
                "assetKey": {"path": ["asset_3"]},
                "assetChecksOrError": {"checks": [{"name": "asset_3_check"}]},
            },
            {
                "assetKey": {"path": ["check_in_op_asset"]},
                "assetChecksOrError": {"checks": [{"name": "my_check"}]},
            },
            {
                "assetKey": {"path": ["one"]},
                "assetChecksOrError": {"checks": [{"name": "my_check"}]},
            },
            {
                "assetKey": {"path": ["owned_asset"]},
                "assetChecksOrError": {"checks": [{"name": "owned_asset_check"}]},
            },
            {
                "assetKey": {"path": ["partitioned_asset_for_checks"]},
                "assetChecksOrError": {"checks": [{"name": "partitioned_asset_check"}]},
            },
            {
                "assetKey": {"path": ["unowned_asset"]},
                "assetChecksOrError": {"checks": [{"name": "unowned_asset_check"}]},
            },
        ]

    def test_asset_check_asset_node_job_selection(self, graphql_context: WorkspaceRequestContext):
        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_NAMES_QUERY,
            variables={
                "pipelineSelector": infer_job_selector(
                    graphql_context, "fail_partition_materialization_job"
                )
            },
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetKey": {"path": ["fail_partition_materialization"]},
                    "assetChecksOrError": {"checks": []},
                }
            ]
        }

        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_NAMES_QUERY,
            variables={"pipelineSelector": infer_job_selector(graphql_context, "asset_check_job")},
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetChecksOrError": {"checks": [{"name": "my_check"}]},
                    "assetKey": {"path": ["asset_1"]},
                },
                {
                    "assetChecksOrError": {"checks": [{"name": "my_check"}]},
                    "assetKey": {"path": ["check_in_op_asset"]},
                },
            ]
        }

    def test_asset_checks_support_cached_per_request(
        self, graphql_context: WorkspaceRequestContext
    ):
        query = """
        query AssetChecksSupportCachingQuery {
            assetNodes {
                assetKey {
                    path
                }
                assetChecksOrError {
                    __typename
                    ... on AssetChecks {
                        checks {
                            name
                        }
                    }
                    ... on AssetCheckNeedsMigrationError {
                        message
                    }
                    ... on AssetCheckNeedsAgentUpgradeError {
                        message
                    }
                }
            }
            assetNodeOrError(assetKey: {path: ["asset_1"]}) {
                ... on AssetNode {
                    assetCheckOrError(checkName: "my_check") {
                        __typename
                    }
                }
            }
        }
        """

        with mock.patch.object(
            graphql_context.instance,
            "get_asset_check_support",
            wraps=graphql_context.instance.get_asset_check_support,
        ) as mock_get_support:
            res = execute_dagster_graphql(graphql_context, query)

        assert mock_get_support.call_count == 1
        nodes_with_checks = [
            node
            for node in res.data["assetNodes"]
            if node["assetChecksOrError"]["__typename"] != "AssetChecks"
            or node["assetChecksOrError"]["checks"]
        ]
        assert len(nodes_with_checks) > 1
        assert all(
            node["assetChecksOrError"]["__typename"] == "AssetChecks" for node in nodes_with_checks
        )
        assert res.data["assetNodeOrError"]["assetCheckOrError"]["__typename"] == "AssetCheck"

        with graphql_context.process_context.create_request_context() as needs_migration_ctx:
            with mock.patch.object(
                needs_migration_ctx.instance,
                "get_asset_check_support",
                return_value=AssetCheckInstanceSupport.NEEDS_MIGRATION,
            ) as mock_needs_migration:
                migration_res = execute_dagster_graphql(needs_migration_ctx, query)

        assert mock_needs_migration.call_count == 1
        migration_error_nodes = [
            node
            for node in migration_res.data["assetNodes"]
            if node["assetChecksOrError"]["__typename"] == "AssetCheckNeedsMigrationError"
        ]
        assert len(migration_error_nodes) == len(nodes_with_checks)
        assert (
            migration_res.data["assetNodeOrError"]["assetCheckOrError"]["__typename"]
            == "AssetCheckNeedsMigrationError"
        )

        with graphql_context.process_context.create_request_context() as needs_upgrade_ctx:
            with mock.patch.object(
                needs_upgrade_ctx.instance,
                "get_asset_check_support",
                return_value=AssetCheckInstanceSupport.NEEDS_AGENT_UPGRADE,
            ) as mock_needs_upgrade:
                upgrade_res = execute_dagster_graphql(needs_upgrade_ctx, query)

        assert mock_needs_upgrade.call_count == 1
        upgrade_error_nodes = [
            node
            for node in upgrade_res.data["assetNodes"]
            if node["assetChecksOrError"]["__typename"] == "AssetCheckNeedsAgentUpgradeError"
        ]
        assert len(upgrade_error_nodes) == len(nodes_with_checks)
        assert (
            upgrade_res.data["assetNodeOrError"]["assetCheckOrError"]["__typename"]
            == "AssetCheckNeedsAgentUpgradeError"
        )

        # A subsequent fresh request context re-queries instance support (picking up migrations).
        with graphql_context.process_context.create_request_context() as post_migration_ctx:
            with mock.patch.object(
                post_migration_ctx.instance,
                "get_asset_check_support",
                wraps=post_migration_ctx.instance.get_asset_check_support,
            ) as mock_post_migration:
                post_migration_res = execute_dagster_graphql(post_migration_ctx, query)

        assert mock_post_migration.call_count == 1
        post_migration_nodes = [
            node
            for node in post_migration_res.data["assetNodes"]
            if node["assetChecksOrError"]["__typename"] == "AssetChecks"
            and node["assetChecksOrError"]["checks"]
        ]
        assert len(post_migration_nodes) == len(nodes_with_checks)
        assert (
            post_migration_res.data["assetNodeOrError"]["assetCheckOrError"]["__typename"]
            == "AssetCheck"
        )

    def test_asset_check_execution_cursoring(self, graphql_context: WorkspaceRequestContext):
        run_ids = [create_run_for_test(graphql_context.instance).run_id for _ in range(10)]
        for run_id in run_ids:
            graphql_context.instance.event_log_storage.store_event(
                _planned_event(
                    run_id,
                    AssetCheckEvaluationPlanned(
                        asset_key=AssetKey(["asset_1"]), check_name="my_check"
                    ),
                )
            )

        expected_limit = 6
        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY_WITH_ID,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "checkName": "my_check",
                "limit": expected_limit,
            },
        )
        assert res.data
        expected_run_ids = list(reversed(run_ids))[:expected_limit]
        for expected_run_id, execution in zip(expected_run_ids, res.data["assetCheckExecutions"]):
            assert execution["runId"] == expected_run_id

        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY_WITH_ID,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "checkName": "my_check",
                "limit": expected_limit,
                "cursor": res.data["assetCheckExecutions"][-1]["id"],
            },
        )
        assert res.data
        expected_run_ids = list(reversed(run_ids))[expected_limit:]
        for expected_run_id, execution in zip(expected_run_ids, res.data["assetCheckExecutions"]):
            assert execution["runId"] == expected_run_id

    def test_asset_check_executions(self, graphql_context: WorkspaceRequestContext):
        run_id_one, run_id_two = [make_new_run_id() for _ in range(2)]
        create_run_for_test(graphql_context.instance, run_id=run_id_one)

        graphql_context.instance.event_log_storage.store_event(
            _planned_event(
                run_id_one,
                AssetCheckEvaluationPlanned(asset_key=AssetKey(["asset_1"]), check_name="my_check"),
            )
        )

        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY,
            variables={"assetKey": {"path": ["asset_1"]}, "checkName": "my_check"},
        )
        assert res.data == {
            "assetCheckExecutions": [
                {
                    "runId": run_id_one,
                    "status": "IN_PROGRESS",
                    "evaluation": None,
                }
            ],
        }

        evaluation_timestamp = time.time()

        graphql_context.instance.event_log_storage.store_event(
            _evaluation_event(
                run_id_one,
                AssetCheckEvaluation(
                    asset_key=AssetKey(["asset_1"]),
                    check_name="my_check",
                    passed=True,
                    metadata={"foo": MetadataValue.text("bar")},
                    target_materialization_data=AssetCheckEvaluationTargetMaterializationData(
                        storage_id=42, run_id=run_id_two, timestamp=3.3
                    ),
                    severity=AssetCheckSeverity.ERROR,
                    description="evaluation description",
                ),
                timestamp=evaluation_timestamp,
            )
        )

        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY,
            variables={"assetKey": {"path": ["asset_1"]}, "checkName": "my_check"},
        )
        assert res.data == {
            "assetCheckExecutions": [
                {
                    "runId": run_id_one,
                    "status": "SUCCEEDED",
                    "evaluation": {
                        "timestamp": evaluation_timestamp,
                        "severity": "ERROR",
                        "targetMaterialization": {
                            "storageId": "42",
                            "runId": run_id_two,
                            "timestamp": 3.3,
                        },
                        "metadataEntries": [
                            {"label": "foo"},
                        ],
                        "description": "evaluation description",
                    },
                }
            ],
        }

    def test_asset_check_events(self, graphql_context: WorkspaceRequestContext):
        run_id_one, run_id_two = [make_new_run_id() for _ in range(2)]
        create_run_for_test(graphql_context.instance, run_id=run_id_one)

        graphql_context.instance.event_log_storage.store_event(
            _planned_event(
                run_id_one,
                AssetCheckEvaluationPlanned(asset_key=AssetKey(["asset_1"]), check_name="my_check"),
            )
        )
        graphql_context.instance.event_log_storage.store_event(
            _evaluation_event(
                run_id_one,
                AssetCheckEvaluation(
                    asset_key=AssetKey(["asset_1"]),
                    check_name="my_check",
                    passed=True,
                    metadata={"foo": MetadataValue.text("bar")},
                    target_materialization_data=AssetCheckEvaluationTargetMaterializationData(
                        storage_id=42, run_id=run_id_two, timestamp=3.3
                    ),
                    severity=AssetCheckSeverity.ERROR,
                ),
            )
        )

        res = execute_dagster_graphql(
            graphql_context, GET_LOGS_FOR_RUN, variables={"runId": run_id_one}
        )
        assert res.data == {
            "logsForRun": {
                "__typename": "EventConnection",
                "events": [
                    {
                        "__typename": "AssetCheckEvaluationPlannedEvent",
                    },
                    {
                        "__typename": "AssetCheckEvaluationEvent",
                    },
                ],
            }
        }

    def test_asset_check_failure(self, graphql_context: WorkspaceRequestContext):
        run = create_run_for_test(graphql_context.instance)

        graphql_context.instance.event_log_storage.store_event(
            _planned_event(
                run.run_id,
                AssetCheckEvaluationPlanned(asset_key=AssetKey(["asset_1"]), check_name="my_check"),
            )
        )

        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY,
            variables={"assetKey": {"path": ["asset_1"]}, "checkName": "my_check"},
        )
        assert res.data == {
            "assetCheckExecutions": [
                {
                    "runId": run.run_id,
                    "status": "IN_PROGRESS",
                    "evaluation": None,
                }
            ],
        }

        graphql_context.instance.report_run_failed(run)

        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY,
            variables={"assetKey": {"path": ["asset_1"]}, "checkName": "my_check"},
        )
        assert res.data == {
            "assetCheckExecutions": [
                {"runId": run.run_id, "status": "EXECUTION_FAILED", "evaluation": None}
            ],
        }

    def test_latest_execution(self, graphql_context: WorkspaceRequestContext):
        instance = graphql_context.instance

        def new_materialization() -> EventLogRecord:
            """Stores a materialization in a new run, and asserts that latest execustion is null."""
            run = create_run_for_test(instance)
            instance.event_log_storage.store_event(
                _materialization_event(run.run_id, AssetKey(["asset_1"]))
            )
            res = execute_dagster_graphql(
                graphql_context, GET_LATEST_EXECUTION, variables={"assetKey": {"path": ["asset_1"]}}
            )
            assert res.data == {
                "assetNodes": [
                    {
                        "assetChecksOrError": {
                            "checks": [
                                {"name": "my_check", "executionForLatestMaterialization": None}
                            ]
                        }
                    }
                ]
            }, "new materialization should clear latest execution"
            records = instance.get_asset_records([AssetKey(["asset_1"])])
            assert records
            assert records[0].asset_entry.last_materialization_record
            return records[0].asset_entry.last_materialization_record

        # no materialization, surface latest execution
        run = create_run_for_test(instance)
        instance.event_log_storage.store_event(
            _planned_event(
                run.run_id,
                AssetCheckEvaluationPlanned(asset_key=AssetKey(["asset_1"]), check_name="my_check"),
            )
        )
        res = execute_dagster_graphql(
            graphql_context, GET_LATEST_EXECUTION, variables={"assetKey": {"path": ["asset_1"]}}
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetChecksOrError": {
                        "checks": [
                            {
                                "name": "my_check",
                                "executionForLatestMaterialization": {
                                    "runId": run.run_id,
                                    "status": "IN_PROGRESS",
                                },
                            }
                        ]
                    }
                }
            ]
        }
        instance.report_run_failed(run)
        res = execute_dagster_graphql(
            graphql_context, GET_LATEST_EXECUTION, variables={"assetKey": {"path": ["asset_1"]}}
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetChecksOrError": {
                        "checks": [
                            {
                                "name": "my_check",
                                "executionForLatestMaterialization": {
                                    "runId": run.run_id,
                                    "status": "EXECUTION_FAILED",
                                },
                            }
                        ]
                    },
                }
            ]
        }

        materialization_record = new_materialization()

        # check run targets the materialization
        run = create_run_for_test(instance)
        instance.event_log_storage.store_event(
            _planned_event(
                run.run_id,
                AssetCheckEvaluationPlanned(asset_key=AssetKey(["asset_1"]), check_name="my_check"),
            )
        )
        res = execute_dagster_graphql(
            graphql_context, GET_LATEST_EXECUTION, variables={"assetKey": {"path": ["asset_1"]}}
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetChecksOrError": {
                        "checks": [
                            {
                                "name": "my_check",
                                "executionForLatestMaterialization": {
                                    "runId": run.run_id,
                                    "status": "IN_PROGRESS",
                                },
                            }
                        ]
                    },
                }
            ]
        }
        instance.event_log_storage.store_event(
            _evaluation_event(
                run.run_id,
                AssetCheckEvaluation(
                    asset_key=AssetKey(["asset_1"]),
                    check_name="my_check",
                    passed=True,
                    metadata={},
                    target_materialization_data=AssetCheckEvaluationTargetMaterializationData(
                        storage_id=materialization_record.storage_id,
                        run_id=materialization_record.event_log_entry.run_id,
                        timestamp=materialization_record.event_log_entry.timestamp,
                    ),
                    severity=AssetCheckSeverity.ERROR,
                ),
            )
        )
        res = execute_dagster_graphql(
            graphql_context, GET_LATEST_EXECUTION, variables={"assetKey": {"path": ["asset_1"]}}
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetChecksOrError": {
                        "checks": [
                            {
                                "name": "my_check",
                                "executionForLatestMaterialization": {
                                    "runId": run.run_id,
                                    "status": "SUCCEEDED",
                                },
                            }
                        ]
                    },
                }
            ]
        }

        materialization_record = new_materialization()

        # run the checks, then materialize. The checks still apply because they're in the same run
        run = create_run_for_test(instance)
        instance.event_log_storage.store_event(
            _planned_event(
                run.run_id,
                AssetCheckEvaluationPlanned(asset_key=AssetKey(["asset_1"]), check_name="my_check"),
            )
        )
        instance.event_log_storage.store_event(
            _evaluation_event(
                run.run_id,
                AssetCheckEvaluation(
                    asset_key=AssetKey(["asset_1"]),
                    check_name="my_check",
                    passed=True,
                    metadata={},
                    target_materialization_data=AssetCheckEvaluationTargetMaterializationData(
                        storage_id=materialization_record.storage_id,
                        run_id=materialization_record.event_log_entry.run_id,
                        timestamp=materialization_record.event_log_entry.timestamp,
                    ),
                    severity=AssetCheckSeverity.ERROR,
                ),
            )
        )
        res = execute_dagster_graphql(
            graphql_context, GET_LATEST_EXECUTION, variables={"assetKey": {"path": ["asset_1"]}}
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetChecksOrError": {
                        "checks": [
                            {
                                "name": "my_check",
                                "executionForLatestMaterialization": {
                                    "runId": run.run_id,
                                    "status": "SUCCEEDED",
                                },
                            }
                        ]
                    },
                }
            ]
        }
        instance.event_log_storage.store_event(
            _materialization_event(run.run_id, AssetKey(["asset_1"]))
        )
        res = execute_dagster_graphql(
            graphql_context, GET_LATEST_EXECUTION, variables={"assetKey": {"path": ["asset_1"]}}
        )
        assert res.data == {
            "assetNodes": [
                {
                    "assetChecksOrError": {
                        "checks": [
                            {
                                "name": "my_check",
                                "executionForLatestMaterialization": {
                                    "runId": run.run_id,
                                    "status": "SUCCEEDED",
                                },
                            }
                        ]
                    },
                }
            ]
        }

        new_materialization()

    def test_launch_subset_with_only_check(self, graphql_context: WorkspaceRequestContext):
        # materialize the asset and run the check first
        selector = infer_job_selector(
            graphql_context,
            "asset_check_job",
            asset_selection=[{"path": ["asset_1"]}],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess", (
            result.data
        )

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]

        result = execute_dagster_graphql(graphql_context, RUN_QUERY, variables={"runId": run_id})
        assert result.data == {
            "runOrError": {
                "__typename": "Run",
                "assetSelection": [{"path": ["asset_1"]}],
                "assetCheckSelection": None,
            }
        }

        run = poll_for_finished_run(graphql_context.instance, run_id)

        logs = graphql_context.instance.all_logs(run_id)
        assert run.is_success

        checks = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_CHECK_EVALUATION
        ]
        assert len(checks) == 1

        materializations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_MATERIALIZATION
        ]
        assert len(materializations) == 1

        selector = infer_job_selector(
            graphql_context,
            "asset_check_job",
            asset_selection=[],
            asset_check_selection=[{"assetKey": {"path": ["asset_1"]}, "name": "my_check"}],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]

        result = execute_dagster_graphql(graphql_context, RUN_QUERY, variables={"runId": run_id})
        assert result.data == {
            "runOrError": {
                "__typename": "Run",
                "assetSelection": None,
                "assetCheckSelection": [
                    {"assetKey": {"path": ["asset_1"]}, "name": "my_check"},
                ],
            }
        }

        run = poll_for_finished_run(graphql_context.instance, run_id)

        logs = graphql_context.instance.all_logs(run_id)
        assert run.is_success

        check_evaluations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_CHECK_EVALUATION
        ]
        assert len(check_evaluations) == 1

        for log in logs:
            if log.dagster_event:
                assert log.dagster_event.event_type != DagsterEventType.ASSET_MATERIALIZATION.value

    def test_run_asset_selection_limit_and_count(self, graphql_context: WorkspaceRequestContext):
        # Launch a run that selects two assets and two checks so we can exercise the optional
        # `limit` argument (including truncation) and the *Count fields used by the runs feed.
        selector = infer_job_selector(
            graphql_context,
            "asset_check_job",
            asset_selection=[{"path": ["asset_1"]}, {"path": ["check_in_op_asset"]}],
            asset_check_selection=[
                {"assetKey": {"path": ["asset_1"]}, "name": "my_check"},
                {"assetKey": {"path": ["check_in_op_asset"]}, "name": "my_check"},
            ],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess", (
            result.data
        )
        run_id = result.data["launchPipelineExecution"]["run"]["runId"]

        # A non-zero limit truncates to a stable prefix (the resolver sorts the unordered selection
        # before truncating) while the *Count fields still report the untruncated totals.
        result = execute_dagster_graphql(
            graphql_context, RUN_SELECTION_LIMIT_QUERY, variables={"runId": run_id, "limit": 1}
        )
        assert result.data == {
            "runOrError": {
                "__typename": "Run",
                "assetSelection": [{"path": ["asset_1"]}],
                "assetSelectionCount": 2,
                "assetCheckSelection": [{"assetKey": {"path": ["asset_1"]}, "name": "my_check"}],
                "assetCheckSelectionCount": 2,
            }
        }

        # limit=0 truncates the returned lists to empty while the *Count fields are unchanged.
        result = execute_dagster_graphql(
            graphql_context, RUN_SELECTION_LIMIT_QUERY, variables={"runId": run_id, "limit": 0}
        )
        assert result.data == {
            "runOrError": {
                "__typename": "Run",
                "assetSelection": [],
                "assetSelectionCount": 2,
                "assetCheckSelection": [],
                "assetCheckSelectionCount": 2,
            }
        }

        # A null limit (the default) returns the full lists, preserving back-compat. The unlimited
        # selection is an unordered set, so compare without assuming an order.
        result = execute_dagster_graphql(
            graphql_context, RUN_SELECTION_LIMIT_QUERY, variables={"runId": run_id, "limit": None}
        )
        run_data = result.data["runOrError"]
        assert run_data["__typename"] == "Run"
        assert run_data["assetSelectionCount"] == 2
        assert run_data["assetCheckSelectionCount"] == 2
        assert sorted(run_data["assetSelection"], key=lambda key: key["path"]) == [
            {"path": ["asset_1"]},
            {"path": ["check_in_op_asset"]},
        ]
        assert sorted(
            run_data["assetCheckSelection"],
            key=lambda handle: (handle["assetKey"]["path"], handle["name"]),
        ) == [
            {"assetKey": {"path": ["asset_1"]}, "name": "my_check"},
            {"assetKey": {"path": ["check_in_op_asset"]}, "name": "my_check"},
        ]

    def test_launch_subset_asset_and_included_check(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(
            graphql_context,
            "asset_check_job",
            asset_selection=[{"path": ["asset_1"]}],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]

        result = execute_dagster_graphql(graphql_context, RUN_QUERY, variables={"runId": run_id})
        assert result.data == {
            "runOrError": {
                "__typename": "Run",
                "assetSelection": [{"path": ["asset_1"]}],
                "assetCheckSelection": None,
            }
        }

        run = poll_for_finished_run(graphql_context.instance, run_id)

        logs = graphql_context.instance.all_logs(run_id)
        assert run.is_success

        check_evaluations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_CHECK_EVALUATION
        ]
        assert len(check_evaluations) == 1

        materializations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_MATERIALIZATION
        ]
        assert len(materializations) == 1

    def test_check_subset_error(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(
            graphql_context,
            "asset_check_job",
            asset_check_selection=[
                {"assetKey": {"path": ["asset_1"]}, "name": "non-existent-check"}
            ],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "InvalidSubsetError"
        assert (
            result.data["launchPipelineExecution"]["message"]
            == "dagster._core.errors.DagsterInvalidSubsetError: AssetCheckKey(s)"
            " ['asset_1:non-existent-check'] were selected, but no definitions supply these keys."
            " Make sure all keys are spelled correctly, and all definitions are correctly added to"
            " the `Definitions`.\n"
        )

    def test_launch_subset_asset_no_check(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(
            graphql_context,
            "asset_check_job",
            asset_selection=[{"path": ["asset_1"]}],
            asset_check_selection=[],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]
        run = poll_for_finished_run(graphql_context.instance, run_id)

        logs = graphql_context.instance.all_logs(run_id)
        assert run.is_success

        for log in logs:
            if log.dagster_event:
                assert log.dagster_event.event_type != DagsterEventType.ASSET_CHECK_EVALUATION.value

        materializations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_MATERIALIZATION
        ]
        assert len(materializations) == 1

    def test_multi_asset(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(
            graphql_context,
            "checked_multi_asset_job",
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]
        run = poll_for_finished_run(graphql_context.instance, run_id)

        logs = graphql_context.instance.all_logs(run_id)
        assert run.is_success

        check_evaluations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_CHECK_EVALUATION
        ]
        assert len(check_evaluations) == 2

        materializations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_MATERIALIZATION
        ]
        assert len(materializations) == 2

    def test_multi_asset_without_check(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(
            graphql_context,
            "checked_multi_asset_job",
            asset_selection=[{"path": ["one"]}],
            asset_check_selection=[],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]
        run = poll_for_finished_run(graphql_context.instance, run_id)

        logs = graphql_context.instance.all_logs(run_id)
        assert run.is_success

        check_evaluations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_CHECK_EVALUATION
        ]
        assert len(check_evaluations) == 0

        materializations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_MATERIALIZATION
        ]
        assert len(materializations) == 1

        selector = infer_job_selector(
            graphql_context,
            "checked_multi_asset_job",
            asset_selection=[{"path": ["two"]}],
            asset_check_selection=[],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]
        run = poll_for_finished_run(graphql_context.instance, run_id)

        logs = graphql_context.instance.all_logs(run_id)
        assert run.is_success

        check_evaluations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_CHECK_EVALUATION
        ]
        assert len(check_evaluations) == 0

        materializations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_MATERIALIZATION
        ]
        assert len(materializations) == 1

        selector = infer_job_selector(
            graphql_context,
            "checked_multi_asset_job",
            asset_selection=[{"path": ["one"]}, {"path": ["two"]}],
            asset_check_selection=[],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]
        run = poll_for_finished_run(graphql_context.instance, run_id)

        logs = graphql_context.instance.all_logs(run_id)
        assert run.is_success

        check_evaluations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_CHECK_EVALUATION
        ]
        assert len(check_evaluations) == 0

        materializations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_MATERIALIZATION
        ]
        assert len(materializations) == 2

    def test_multi_asset_only_check(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(
            graphql_context,
            "checked_multi_asset_job",
            asset_selection=[],
            asset_check_selection=[
                {"assetKey": {"path": ["one"]}, "name": "my_check"},
            ],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]
        run = poll_for_finished_run(graphql_context.instance, run_id, timeout=10000000000)

        logs = graphql_context.instance.all_logs(run_id)
        assert run.is_success

        check_evaluations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_CHECK_EVALUATION
        ]
        assert len(check_evaluations) == 1

        materializations = [
            log
            for log in logs
            if log.dagster_event
            and log.dagster_event.event_type == DagsterEventType.ASSET_MATERIALIZATION
        ]
        assert len(materializations) == 0

    def test_step_key(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(
            graphql_context,
            "checked_multi_asset_job",
            asset_selection=[],
            asset_check_selection=[
                {"assetKey": {"path": ["one"]}, "name": "my_check"},
            ],
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]
        run = poll_for_finished_run(graphql_context.instance, run_id, timeout=10000000000)

        assert run.is_success

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY_WITH_STEP_KEY,
            variables={"assetKey": {"path": ["one"]}, "checkName": "my_check", "limit": 10},
        )
        assert result.data == {
            "assetCheckExecutions": [
                {
                    "runId": run_id,
                    "status": "SUCCEEDED",
                    "stepKey": "subsettable_checked_multi_asset",
                }
            ],
        }

    def test_deleted_run(self, graphql_context: WorkspaceRequestContext):
        run_id = make_new_run_id()
        run = create_run_for_test(graphql_context.instance, run_id=run_id)

        graphql_context.instance.event_log_storage.store_event(
            _planned_event(
                run_id,
                AssetCheckEvaluationPlanned(asset_key=AssetKey(["asset_1"]), check_name="my_check"),
            )
        )

        graphql_context.instance.delete_run(run.run_id)

        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY,
            variables={"assetKey": {"path": ["asset_1"]}, "checkName": "my_check"},
        )
        assert res.data == {
            "assetCheckExecutions": [
                {
                    "runId": run_id,
                    "status": "SKIPPED",
                    "evaluation": None,
                }
            ],
        }

    def test_launch_asset_job_without_subset(self, graphql_context: WorkspaceRequestContext):
        # materialize the asset and run the check first
        selector = infer_job_selector(
            graphql_context,
            "asset_check_job",
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]

        result = execute_dagster_graphql(graphql_context, RUN_QUERY, variables={"runId": run_id})
        assert result.data == {
            "runOrError": {
                "__typename": "Run",
                "assetSelection": None,
                "assetCheckSelection": None,
            }
        }

        run = poll_for_finished_run(graphql_context.instance, run_id)

        assert run.is_success

        res = execute_dagster_graphql(
            graphql_context,
            RUN_ASSET_CHECKS_QUERY,
            variables={"runId": run_id},
        )

        assert res.data["pipelineRunOrError"]["assetChecks"] == [
            {"name": "my_check", "assetKey": {"path": ["asset_1"]}},
            {"name": "my_check", "assetKey": {"path": ["check_in_op_asset"]}},
        ]

    def test_launch_multi_asset_job_without_subset(self, graphql_context: WorkspaceRequestContext):
        # materialize the asset and run the check first
        selector = infer_job_selector(
            graphql_context,
            "checked_multi_asset_job",
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "stepKeys": None,
                }
            },
        )
        assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"

        run_id = result.data["launchPipelineExecution"]["run"]["runId"]

        result = execute_dagster_graphql(graphql_context, RUN_QUERY, variables={"runId": run_id})
        assert result.data == {
            "runOrError": {
                "__typename": "Run",
                "assetSelection": None,
                "assetCheckSelection": None,
            }
        }

        run = poll_for_finished_run(graphql_context.instance, run_id)

        assert run.is_success

        res = execute_dagster_graphql(
            graphql_context,
            RUN_ASSET_CHECKS_QUERY,
            variables={"runId": run_id},
        )

        assert res.data["pipelineRunOrError"]["assetChecks"] == [
            {"name": "my_check", "assetKey": {"path": ["one"]}},
            {"name": "my_other_check", "assetKey": {"path": ["one"]}},
        ]

    def test_run_asset_checks_planned_and_unplanned(self, graphql_context: WorkspaceRequestContext):
        # A run that targets every check on its assets stores asset_check_selection=None, so the
        # planned checks must be read from the run's execution plan snapshot rather than the event
        # log. A run can also emit evaluations for checks that were not planned, which must come
        # from the event log. The resolver unions both sources.
        @dg.asset
        def my_asset():
            return 1

        @dg.asset_check(asset=my_asset)
        def my_check():
            return dg.AssetCheckResult(passed=True)

        defs = dg.Definitions(assets=[my_asset], asset_checks=[my_check])
        job_def = defs.get_implicit_global_asset_job_def()
        job_snapshot = job_def.get_job_snapshot()
        execution_plan_snapshot = snapshot_from_execution_plan(
            create_execution_plan(job_def), job_snapshot.snapshot_id
        )

        run = create_run_for_test(
            graphql_context.instance,
            job_name=job_def.name,
            job_snapshot=job_snapshot,
            execution_plan_snapshot=execution_plan_snapshot,
            asset_check_selection=None,
        )

        # With no events stored, the planned check comes solely from the execution plan snapshot.
        res = execute_dagster_graphql(
            graphql_context,
            RUN_ASSET_CHECKS_QUERY,
            variables={"runId": run.run_id},
        )
        assert res.data["pipelineRunOrError"]["assetChecks"] == [
            {"name": "my_check", "assetKey": {"path": ["my_asset"]}},
        ]

        # An evaluation for a check that was never planned must still be surfaced from the event log.
        graphql_context.instance.event_log_storage.store_event(
            _evaluation_event(
                run.run_id,
                AssetCheckEvaluation(
                    asset_key=AssetKey(["my_asset"]),
                    check_name="my_unplanned_check",
                    passed=True,
                ),
            )
        )

        res = execute_dagster_graphql(
            graphql_context,
            RUN_ASSET_CHECKS_QUERY,
            variables={"runId": run.run_id},
        )
        assert res.data["pipelineRunOrError"]["assetChecks"] == [
            {"name": "my_check", "assetKey": {"path": ["my_asset"]}},
            {"name": "my_unplanned_check", "assetKey": {"path": ["my_asset"]}},
        ]

    def test_execution_plan_asset_check_keys(self, graphql_context: WorkspaceRequestContext):
        @dg.asset
        def my_asset():
            return 1

        @dg.asset_check(asset=my_asset)
        def my_check():
            return dg.AssetCheckResult(passed=True)

        @dg.asset_check(asset=my_asset)
        def my_other_check():
            return dg.AssetCheckResult(passed=True)

        @dg.asset
        def outside_asset():
            return 1

        @dg.asset_check(asset=outside_asset)
        def outside_check():
            return dg.AssetCheckResult(passed=True)

        defs = dg.Definitions(
            assets=[my_asset, outside_asset],
            asset_checks=[my_check, my_other_check, outside_check],
            jobs=[
                dg.define_asset_job(
                    "checks_only_job", selection=dg.AssetSelection.checks(outside_check)
                )
            ],
        )

        def execution_plan_data(job_def, step_keys_to_execute=None):
            job_snapshot = job_def.get_job_snapshot()
            execution_plan_snapshot = snapshot_from_execution_plan(
                create_execution_plan(job_def, step_keys_to_execute=step_keys_to_execute),
                job_snapshot.snapshot_id,
            )
            run = create_run_for_test(
                graphql_context.instance,
                job_name=job_def.name,
                job_snapshot=job_snapshot,
                execution_plan_snapshot=execution_plan_snapshot,
                asset_check_selection=None,
            )
            res = execute_dagster_graphql(
                graphql_context,
                RUN_EXECUTION_PLAN_QUERY,
                variables={"runId": run.run_id},
            )
            plan = res.data["pipelineRunOrError"]["executionPlan"]
            return (
                sorted(key["path"] for key in plan["assetKeys"]),
                sorted((c["assetKey"]["path"], c["name"]) for c in plan["assetCheckKeys"]),
            )

        global_job_def = defs.resolve_implicit_global_asset_job_def()

        assert execution_plan_data(global_job_def) == (
            [["my_asset"], ["outside_asset"]],
            [
                (["my_asset"], "my_check"),
                (["my_asset"], "my_other_check"),
                (["outside_asset"], "outside_check"),
            ],
        )

        # Re-executing only a check step plans that check and no assets.
        assert execution_plan_data(
            global_job_def,
            step_keys_to_execute=["my_asset_my_check"],
        ) == ([], [(["my_asset"], "my_check")])

        assert execution_plan_data(defs.resolve_job_def("checks_only_job")) == (
            [],
            [(["outside_asset"], "outside_check")],
        )

    def test_partitioned_asset_check_executions(self, graphql_context: WorkspaceRequestContext):
        """Test retrieving asset check executions with partition subsets."""
        run_id_one, run_id_two, run_id_three = [make_new_run_id() for _ in range(3)]

        # Create runs for different partitions
        create_run_for_test(graphql_context.instance, run_id=run_id_one)
        create_run_for_test(graphql_context.instance, run_id=run_id_two)
        create_run_for_test(graphql_context.instance, run_id=run_id_three)

        # Store planned events for partition "a"
        graphql_context.instance.event_log_storage.store_event(
            _planned_event(
                run_id_one,
                AssetCheckEvaluationPlanned(
                    asset_key=AssetKey(["partitioned_asset_for_checks"]),
                    check_name="partitioned_asset_check",
                    partitions_subset=DefaultPartitionsSubset({"a"}),
                ),
            )
        )

        # Store planned events for partition "b"
        graphql_context.instance.event_log_storage.store_event(
            _planned_event(
                run_id_two,
                AssetCheckEvaluationPlanned(
                    asset_key=AssetKey(["partitioned_asset_for_checks"]),
                    check_name="partitioned_asset_check",
                    partitions_subset=DefaultPartitionsSubset({"b"}),
                ),
            )
        )

        # Query without partition filter - should get all executions
        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY,
            variables={
                "assetKey": {"path": ["partitioned_asset_for_checks"]},
                "checkName": "partitioned_asset_check",
            },
        )

        executions = res.data["assetCheckExecutions"]
        assert len(executions) == 2
        run_ids = {execution["runId"] for execution in executions}
        assert run_ids == {run_id_one, run_id_two}

        # All should be in progress
        for execution in executions:
            assert execution["status"] == "IN_PROGRESS"

        # Store evaluation for partition "a" - passed
        evaluation_timestamp_a = time.time()
        graphql_context.instance.event_log_storage.store_event(
            _evaluation_event(
                run_id_one,
                AssetCheckEvaluation(
                    asset_key=AssetKey(["partitioned_asset_for_checks"]),
                    check_name="partitioned_asset_check",
                    passed=True,
                    metadata={"partition": MetadataValue.text("a")},
                    severity=AssetCheckSeverity.WARN,
                    description="Check passed for partition a",
                    partition="a",
                ),
                timestamp=evaluation_timestamp_a,
            )
        )

        # Store evaluation for partition "b" - failed
        evaluation_timestamp_b = time.time()
        graphql_context.instance.event_log_storage.store_event(
            _evaluation_event(
                run_id_two,
                AssetCheckEvaluation(
                    asset_key=AssetKey(["partitioned_asset_for_checks"]),
                    check_name="partitioned_asset_check",
                    passed=False,
                    metadata={"partition": MetadataValue.text("b")},
                    severity=AssetCheckSeverity.ERROR,
                    description="Check failed for partition b",
                    partition="b",
                ),
                timestamp=evaluation_timestamp_b,
            )
        )

        # Query again - should see completed evaluations
        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY,
            variables={
                "assetKey": {"path": ["partitioned_asset_for_checks"]},
                "checkName": "partitioned_asset_check",
            },
        )

        executions = res.data["assetCheckExecutions"]
        # Should have completed executions (with evaluation)
        completed_executions = [e for e in executions if e["evaluation"] is not None]
        assert len(completed_executions) == 2

        # Find partition a execution
        exec_a = next(e for e in completed_executions if e["runId"] == run_id_one)
        assert exec_a["status"] == "SUCCEEDED"
        assert exec_a["evaluation"]["severity"] == "WARN"
        assert exec_a["evaluation"]["description"] == "Check passed for partition a"

        # Find partition b execution
        exec_b = next(e for e in completed_executions if e["runId"] == run_id_two)
        assert exec_b["status"] == "FAILED"
        assert exec_b["evaluation"]["severity"] == "ERROR"
        assert exec_b["evaluation"]["description"] == "Check failed for partition b"

    def test_partitioned_asset_check_executions_with_partition_filter(
        self, graphql_context: WorkspaceRequestContext
    ):
        """Test retrieving asset check executions with partition filter."""
        # Define query with partition filter
        GET_ASSET_CHECK_HISTORY_WITH_PARTITION = """
        query GetAssetChecksQuery($assetKey: AssetKeyInput!, $checkName: String!, $partition: String) {
            assetCheckExecutions(assetKey: $assetKey, checkName: $checkName, limit: 10, partition: $partition) {
                runId
                status
                evaluation {
                    severity
                    description
                }
            }
        }
        """

        run_id_one, run_id_two = [make_new_run_id() for _ in range(2)]

        create_run_for_test(graphql_context.instance, run_id=run_id_one)
        create_run_for_test(graphql_context.instance, run_id=run_id_two)

        # Store evaluations for multiple partitions - using partitioned_asset_for_checks and partitioned_asset_check
        graphql_context.instance.event_log_storage.store_event(
            _planned_event(
                run_id_one,
                AssetCheckEvaluationPlanned(
                    asset_key=AssetKey(["partitioned_asset_for_checks"]),
                    check_name="partitioned_asset_check",
                    partitions_subset=DefaultPartitionsSubset({"2024-01"}),
                ),
            )
        )

        graphql_context.instance.event_log_storage.store_event(
            _evaluation_event(
                run_id_one,
                AssetCheckEvaluation(
                    asset_key=AssetKey(["partitioned_asset_for_checks"]),
                    check_name="partitioned_asset_check",
                    passed=True,
                    severity=AssetCheckSeverity.WARN,
                    description="Check for January",
                    partition="2024-01",
                ),
            )
        )

        graphql_context.instance.event_log_storage.store_event(
            _planned_event(
                run_id_two,
                AssetCheckEvaluationPlanned(
                    asset_key=AssetKey(["partitioned_asset_for_checks"]),
                    check_name="partitioned_asset_check",
                    partitions_subset=DefaultPartitionsSubset({"2024-02"}),
                ),
            )
        )

        graphql_context.instance.event_log_storage.store_event(
            _evaluation_event(
                run_id_two,
                AssetCheckEvaluation(
                    asset_key=AssetKey(["partitioned_asset_for_checks"]),
                    check_name="partitioned_asset_check",
                    passed=True,
                    severity=AssetCheckSeverity.WARN,
                    description="Check for February",
                    partition="2024-02",
                ),
            )
        )

        # Query with partition filter for "2024-01"
        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY_WITH_PARTITION,
            variables={
                "assetKey": {"path": ["partitioned_asset_for_checks"]},
                "checkName": "partitioned_asset_check",
                "partition": "2024-01",
            },
        )

        executions = res.data["assetCheckExecutions"]
        assert len(executions) == 1
        assert executions[0]["runId"] == run_id_one
        assert executions[0]["evaluation"] is not None
        assert executions[0]["evaluation"]["description"] == "Check for January"

        # Query with partition filter for "2024-02"
        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY_WITH_PARTITION,
            variables={
                "assetKey": {"path": ["partitioned_asset_for_checks"]},
                "checkName": "partitioned_asset_check",
                "partition": "2024-02",
            },
        )

        executions = res.data["assetCheckExecutions"]
        assert len(executions) == 1
        assert executions[0]["runId"] == run_id_two
        assert executions[0]["evaluation"] is not None
        assert executions[0]["evaluation"]["description"] == "Check for February"

        # Query without partition filter - should get both
        res = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CHECK_HISTORY_WITH_PARTITION,
            variables={
                "assetKey": {"path": ["partitioned_asset_for_checks"]},
                "checkName": "partitioned_asset_check",
            },
        )

        executions = res.data["assetCheckExecutions"]
        assert len(executions) == 2
