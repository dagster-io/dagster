import datetime
import json
import os
import time
from collections.abc import Sequence
from unittest import mock

import pytest
from dagster import (
    AssetKey,
    AssetMaterialization,
    AssetSelection,
    DagsterEvent,
    DagsterEventType,
    Output,
    asset,
    define_asset_job,
    repository,
)
from dagster._core.definitions.asset_checks.asset_check_spec import (
    AssetCheckKey,
    AssetCheckSeverity,
)
from dagster._core.definitions.assets.graph.asset_graph import AssetGraph
from dagster._core.definitions.events import (
    AssetMaterializationFailure,
    AssetMaterializationFailureReason,
    AssetMaterializationFailureType,
    AssetObservation,
)
from dagster._core.definitions.partitions.definition import (
    DailyPartitionsDefinition,
    MultiPartitionsDefinition,
    StaticPartitionsDefinition,
)
from dagster._core.definitions.partitions.utils import MultiPartitionKey
from dagster._core.errors import DagsterRequestLimitExceededError
from dagster._core.event_api import EventRecordsFilter
from dagster._core.events import (
    AssetFailedToMaterializeData,
    AssetMaterializationPlannedData,
    AssetObservationData,
    StepMaterializationData,
)
from dagster._core.events.log import EventLogEntry
from dagster._core.storage.dagster_run import DagsterRunStatus
from dagster._core.test_utils import instance_for_test, poll_for_finished_run
from dagster._core.utils import make_new_run_id
from dagster._core.workspace.context import WorkspaceRequestContext
from dagster._time import get_current_timestamp
from dagster._utils import Counter, safe_tempfile_path, traced_counter
from dagster_graphql.client.query import (
    LAUNCH_PIPELINE_EXECUTION_MUTATION,
    LAUNCH_PIPELINE_REEXECUTION_MUTATION,
)
from dagster_graphql.implementation.execution.run_lifecycle import create_valid_pipeline_run
from dagster_graphql.implementation.utils import ExecutionParams, pipeline_selector_from_graphql
from dagster_graphql.schema.roots.mutation import create_execution_metadata
from dagster_graphql.test.utils import (
    GqlAssetKey,
    GqlTag,
    define_out_of_process_context,
    execute_dagster_graphql,
    infer_job_selector,
    infer_repository_selector,
    main_repo_location_name,
)

from dagster_graphql_tests.graphql.graphql_context_test_suite import (
    AllRepositoryGraphQLContextTestMatrix,
    ExecutingGraphQLContextTestMatrix,
    ReadonlyGraphQLContextTestMatrix,
)
from dagster_graphql_tests.graphql.repo import integers_asset

GET_ASSETS_QUERY = """
    query AssetKeyQuery($cursor: String, $limit: Int) {
        assetsOrError(cursor: $cursor, limit: $limit) {
            __typename
            ...on AssetConnection {
                nodes {
                    id
                    key {
                        path
                    }
                }
                cursor
            }
        }
    }
"""

GET_ASSETS_BY_KEYS_QUERY = """
    query AssetKeyQuery($assetKeys: [AssetKeyInput!]) {
        assetsOrError(assetKeys: $assetKeys) {
            __typename
            ...on AssetConnection {
                nodes {
                    id
                    key {
                        path
                    }
                }
                cursor
            }
        }
    }
"""

GET_ASSET_MATERIALIZATION = """
    query AssetQuery($assetKey: AssetKeyInput!) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                assetMaterializations(limit: 1) {
                    label
                    assetLineage {
                        assetKey {
                            path
                        }
                        partitions
                    }
                }
                hasDefinitionOrRecord
            }
            ... on AssetNotFoundError {
                __typename
            }
        }
    }
"""

GET_MULTIPLE_ASSET_MATERIALIZATION = """
    query AssetQuery($assetKey: AssetKeyInput!) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                assetMaterializations(limit: 2) {
                    label
                    assetLineage {
                        assetKey {
                            path
                        }
                        partitions
                    }
                }
            }
            ... on AssetNotFoundError {
                __typename
            }
        }
    }
"""

GET_ASSET_MATERIALIZATION_WITH_PARTITION = """
    query AssetQuery($assetKey: AssetKeyInput!) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                assetMaterializations(limit: 1) {
                    partition
                    label
                }
            }
        }
    }
"""

GET_ASSET_EVENT_HISTORY = """
    query AssetQuery($assetKey: AssetKeyInput!, $eventTypeSelectors: [AssetEventHistoryEventTypeSelector!]!, $limit: Int!, $cursor: String) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                id
                assetEventHistory(eventTypeSelectors: $eventTypeSelectors, limit: $limit, cursor: $cursor) {
                    results {
                        __typename
                        ... on FailedToMaterializeEvent {
                            materializationFailureReason
                            assetKey {
                                path
                            }
                            runId
                            timestamp
                        }
                        ... on MaterializationEvent {
                            assetKey {
                                path
                            }
                            runId
                            timestamp
                        }
                        ... on ObservationEvent {
                            assetKey {
                                path
                            }
                            runId
                            timestamp
                        }
                    }
                    cursor
                }
            }
            ... on AssetNotFoundError {
                __typename
            }
        }
    }
"""


WIPE_ASSETS = """
    mutation AssetKeyWipe($assetPartitionRanges: [PartitionsByAssetSelector!]!) {
        wipeAssets(assetPartitionRanges: $assetPartitionRanges) {
            __typename
            ... on UnsupportedOperationError {
              message
            }
            ... on AssetNotFoundError {
              message
            }
            ... on AssetWipeSuccess {
                assetPartitionRanges {
                    assetKey {
                        path
                    }
                    partitionRange {
                        start
                        end
                    }
                }
            }
            ... on PythonError {
                message
                stack
            }
            ... on UnauthorizedError {
                message
            }
        }
    }
"""

REPORT_RUNLESS_ASSET_EVENTS = """
mutation reportRunlessAssetEvents($eventParams: ReportRunlessAssetEventsParams!) {
	reportRunlessAssetEvents(eventParams: $eventParams) {
    __typename
    ... on PythonError {
      message
      stack
    }
    ... on ReportRunlessAssetEventsSuccess {
      assetKey {
        path
      }
    }
  }
}
"""

REPORT_ASSET_CHECK_EVALUATION = """
mutation reportAssetCheckEvaluations($eventParams: ReportAssetCheckEvaluationsParams!) {
    reportAssetCheckEvaluations(eventParams: $eventParams) {
        __typename
        ... on PythonError {
            message
            stack
        }
        ... on ReportAssetCheckEvaluationsSuccess {
            assetKey {
                path
            }
        }
    }
}
"""


GET_ASSET_MATERIALIZATION_TIMESTAMP = """
    query AssetQuery($assetKey: AssetKeyInput!, $asOf: String) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                assetMaterializations(beforeTimestampMillis: $asOf) {
                    timestamp
                }
            }
        }
    }
"""

GET_ASSET_IN_PROGRESS_RUNS = """
    query AssetGraphLiveQuery($assetKeys: [AssetKeyInput!]!) {
        assetsLatestInfo(assetKeys: $assetKeys) {
            assetKey {
                path
            }
            latestMaterialization {
                timestamp
                runId
            }
            unstartedRunIds
            inProgressRunIds
        }
    }
"""


GET_ASSET_LATEST_RUN_STATS = """
    query AssetGraphLiveQuery($assetKeys: [AssetKeyInput!]!) {
        assetsLatestInfo(assetKeys: $assetKeys) {
            assetKey {
                path
            }
            latestMaterialization {
                timestamp
                runId
            }
            latestRun {
                status
                id
            }
        }
    }
"""

ADDITIONAL_REQUIRED_KEYS_QUERY = """
  query AdditionalRequiredKeysQuery($assetKeys: [AssetKeyInput!]!) {
    assetNodeAdditionalRequiredKeys(assetKeys: $assetKeys) {
      path
    }
  }
"""

GET_ASSET_DATA_VERSIONS = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector!, $assetKeys: [AssetKeyInput!]) {
        assetNodes(pipeline: $pipelineSelector, assetKeys: $assetKeys) {
            id
            assetKey {
              path
            }
            dataVersion
            staleStatus
            staleCauses {
                key { path }
                category
                reason
                dependency { path }
            }
            assetMaterializations {
                tags {
                    key
                    value
                }
            }
        }
    }
"""

GET_ASSET_NODE_DESCRIPTION = """
    query AssetNodeDescriptionQuery($assetKey: AssetKeyInput!, $characterLimit: Int) {
        assetNodeOrError(assetKey: $assetKey) {
            ... on AssetNode {
                id
                description(characterLimit: $characterLimit)
            }
        }
    }
"""

GET_ASSET_DATA_VERSIONS_BY_PARTITION = """
    query AssetNodeQuery($assetKey: AssetKeyInput!, $partition: String, $partitions: [String!]) {
        assetNodeOrError(assetKey: $assetKey) {
            ... on AssetNode {
                id
                assetKey {
                  path
                }
                dataVersion(partition: $partition)
                dataVersionByPartition(partitions: $partitions)
                staleStatus(partition: $partition)
                staleCauses(partition: $partition) {
                    key { path }
                    partitionKey
                    category
                    reason
                    dependency { path }
                    dependencyPartitionKey
                }
                staleStatusByPartition(partitions: $partitions)
                staleCausesByPartition(partitions: $partitions) {
                    key { path }
                    partitionKey
                    category
                    reason
                    dependency { path }
                    dependencyPartitionKey
                }
                assetMaterializations {
                    tags {
                        key
                        value
                    }
                }
            }
        }
    }
"""


GET_ASSET_NODES_FROM_KEYS = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector, $assetKeys: [AssetKeyInput!]) {
        assetNodes(pipeline: $pipelineSelector, assetKeys: $assetKeys) {
            id
            hasMaterializePermission
            hasReportRunlessAssetEventPermission
        }
    }
"""

GET_ASSET_IS_EXECUTABLE = """
    query AssetNodeQuery($assetKeys: [AssetKeyInput!]) {
        assetNodes(assetKeys: $assetKeys) {
            id
            isExecutable
            configField {
                name
            }
        }
    }
"""

GET_ASSET_PARTITIONS = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector!) {
        assetNodes(pipeline: $pipelineSelector) {
            id
            partitionKeys
        }
    }
"""

GET_ASSET_PARTITIONS_CONNECTION = """
    query AssetNodeQuery($assetKeys: [AssetKeyInput!], $limit: Int!, $ascending: Boolean!, $cursor: String) {
        assetNodes(assetKeys: $assetKeys) {
            id
            partitionKeyConnection(limit: $limit, ascending: $ascending, cursor: $cursor) {
                results
                cursor
                hasMore
            }
        }
    }
"""

GET_PARTITIONS_BY_DIMENSION = """
    query AssetNodeQuery($assetKeys: [AssetKeyInput!], $startIdx: Int, $endIdx: Int) {
        assetNodes(assetKeys: $assetKeys) {
            id
            partitionKeysByDimension(startIdx: $startIdx, endIdx: $endIdx) {
                name
                partitionKeys
            }
        }
    }
"""

GET_DYNAMIC_PARTITIONS_BY_DIMENSION = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector!, $startIdx: Int, $endIdx: Int) {
        assetNodes(pipeline: $pipelineSelector) {
            id
            partitionKeysByDimension(startIdx: $startIdx, endIdx: $endIdx) {
                name
                partitionKeys
            }
        }
    }
"""

GET_PARTITION_DIMENSION_NAMES = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector!) {
        assetNodes(pipeline: $pipelineSelector) {
            id
            partitionKeysByDimension {
                name
            }
        }
    }
"""

GET_LATEST_MATERIALIZATION_PER_PARTITION = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector!, $partitions: [String!]) {
        assetNodes(pipeline: $pipelineSelector) {
            id
            partitionKeys
            latestMaterializationByPartition(partitions: $partitions) {
                partition
                runOrError {
                    ... on Run {
                        status
                    }
                }
                stepStats {
                    startTime
                }
            }
        }
    }
"""

GET_LATEST_RUN_FOR_PARTITION = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector!, $partition: String!) {
        assetNodes(pipeline: $pipelineSelector) {
            id
            latestRunForPartition(partition: $partition) {
                runId
            }
        }
    }
"""


GET_MATERIALIZATION_USED_DATA = """
    query AssetNodeQuery($assetKey: AssetKeyInput!, $timestamp: String!) {
        assetNodeOrError(assetKey: $assetKey) {
            ...on AssetNode {
                id
                assetMaterializationUsedData(timestampMillis: $timestamp) {
                    __typename
                    timestamp
                    assetKey {
                        path
                    }
                    downstreamAssetKey {
                        path
                    }
                }
            }
        }
    }
"""

GET_FRESHNESS_INFO = """
    query AssetNodeQuery {
        assetNodes {
            id
            freshnessInfo {
                currentMinutesLate
                latestMaterializationMinutesLate
            }
            freshnessPolicy {
                cronSchedule
                maximumLagMinutes
            }
        }
    }
"""

GET_AUTO_MATERIALIZE_POLICY = """
    query AssetNodeQuery {
        assetNodes {
            id
            autoMaterializePolicy {
                policyType
            }
        }
    }
"""

GET_AUTOMATION_CONDITION = """
    query AssetNodeQuery {
        assetNodes {
            id
            automationCondition {
                label
                expandedLabel
            }
        }
    }
"""

GET_ASSET_OBSERVATIONS = """
    query AssetGraphQuery($assetKey: AssetKeyInput!) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                assetObservations {
                    label
                    description
                    runOrError {
                        ... on Run {
                            jobName
                        }
                    }
                    assetKey {
                        path
                    }
                    metadataEntries {
                        label
                        description
                        ... on TextMetadataEntry {
                            text
                        }
                    }
                }
            }
        }
    }
"""


GET_LAST_ASSET_OBSERVATIONS = """
    query AssetGraphQuery($assetKey: AssetKeyInput!) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                assetObservations(limit: 1) {
                    label
                    description
                    runOrError {
                        ... on Run {
                            jobName
                        }
                    }
                    assetKey {
                        path
                    }
                    metadataEntries {
                        label
                        description
                        ... on TextMetadataEntry {
                            text
                        }
                    }
                }
            }
        }
    }
"""


HAS_ASSET_CHECKS = """
    query AssetNodeQuery {
        assetNodes {
            assetKey {
                path
            }
            hasAssetChecks
        }
    }
"""


GET_1D_ASSET_PARTITIONS = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector!) {
        assetNodes(pipeline: $pipelineSelector) {
            id
            assetPartitionStatuses {
                ... on TimePartitionStatuses {
                    ranges {
                        startTime
                        endTime
                        startKey
                        endKey
                        status
                    }
                }
                ... on DefaultPartitionStatuses {
                    materializedPartitions
                    failedPartitions
                    unmaterializedPartitions
                    materializingPartitions
                }
            }
            partitionKeysByDimension {
                partitionKeys
            }
            partitionDefinition {
                name
            }
        }
    }
"""

GET_2D_ASSET_PARTITIONS = """
    query MaterializationStatusByDimension($pipelineSelector: PipelineSelector!) {
        assetNodes(pipeline: $pipelineSelector) {
            id
            assetPartitionStatuses {
                ... on MultiPartitionStatuses {
                    ranges {
                        primaryDimStartKey
                        primaryDimEndKey
                        primaryDimStartTime
                        primaryDimEndTime
                        secondaryDim {
                            ... on TimePartitionStatuses {
                                ranges {
                                    startTime
                                    endTime
                                    startKey
                                    endKey
                                    status
                                }
                            }
                            ... on DefaultPartitionStatuses {
                                materializedPartitions
                                failedPartitions
                                unmaterializedPartitions
                                materializingPartitions
                            }
                        }
                    }
                }
            }
            partitionDefinition {
                name
                dimensionTypes {
                    dynamicPartitionsDefinitionName
                    name
                }
            }
        }
    }
"""

GET_PARTITION_STATS = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector!) {
        assetNodes(pipeline: $pipelineSelector) {
            id
            partitionStats {
                numMaterialized
                numPartitions
                numFailed
                numMaterializing
            }
        }
    }
"""

GET_ASSET_MATERIALIZATION_AFTER_TIMESTAMP = """
    query AssetQuery($assetKey: AssetKeyInput!, $afterTimestamp: String) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                assetMaterializations(afterTimestampMillis: $afterTimestamp) {
                    timestamp
                }
            }
        }
    }
"""

GET_ASSET_OP = """
    query AssetQuery($assetKey: AssetKeyInput!) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                definition {
                    op {
                        name
                        description
                        inputDefinitions {
                            name
                        }
                        outputDefinitions {
                            name
                        }
                    }
                }
            }
        }
    }
"""

GET_ASSET_IS_OBSERVABLE = """
    query AssetQuery($assetKey: AssetKeyInput!) {
        assetOrError(assetKey: $assetKey) {
            ... on Asset {
                definition {
                    assetKey {
                        path
                    }
                    isObservable
                }
            }
        }
    }
"""

GET_OP_ASSETS = """
    query OpQuery($repositorySelector: RepositorySelector!, $opName: String!) {
        repositoryOrError(repositorySelector: $repositorySelector) {
            ... on Repository {
                usedSolid(name: $opName) {
                    definition {
                        assetNodes {
                            assetKey {
                               path
                            }
                        }
                    }
                }
            }
        }
    }
"""

CROSS_REPO_ASSET_GRAPH = """
    query AssetNodeQuery {
        assetNodes {
            id
            dependencyKeys {
                path
            }
            dependedByKeys {
                path
            }
        }
    }
"""

GET_REPO_ASSET_GROUPS = """
    query($repositorySelector: RepositorySelector!) {
        repositoryOrError(repositorySelector:$repositorySelector) {
            ... on Repository {
                assetGroups {
                    groupName
                    assetKeys {
                    path
                    }
                }
            }
        }
    }
"""

GET_REPO_ASSET_NODES_CONNECTION = """
    query($repositorySelector: RepositorySelector!, $cursor: String, $limit: Int!) {
        repositoryOrError(repositorySelector: $repositorySelector) {
            ... on Repository {
                assetNodesConnection(cursor: $cursor, limit: $limit) {
                    nodes {
                        id
                        assetKey { path }
                    }
                    cursor
                    hasMore
                }
            }
        }
    }
"""

GET_ASSET_OWNERS = """
    query AssetOwnersQuery($assetKeys: [AssetKeyInput!]) {
        assetNodes(assetKeys: $assetKeys) {
            assetKey {
                path
            }
            owners {
                ... on TeamAssetOwner {
                    team
                }
                ... on UserAssetOwner {
                    email
                }
            }
        }
    }
"""


GET_RUN_MATERIALIZATIONS = """
    query RunAssetsQuery {
        runsOrError {
            ... on Runs {
                results {
                    assetMaterializations {
                        assetKey {
                            path
                        }
                    }
                }
            }
        }
    }
"""

GET_ASSET_TYPE = """
    query AssetNodeQuery($pipelineSelector: PipelineSelector!) {
        assetNodes(pipeline: $pipelineSelector) {
            id
            assetKey {
                path
            }
            type {
                ..._DagsterTypeFragment
                innerTypes {
                ..._DagsterTypeFragment
                }
            }
        }
    }
    fragment _DagsterTypeFragment on DagsterType {
        key
        name
        displayName
    }
"""

GET_ASSET_JOB_NAMES = """
    query($selector: RepositorySelector!) {
        repositoryOrError(repositorySelector: $selector) {
            ... on Repository {
                 assetNodes {
                      assetKey {path}
                      jobNames
                 }
            }
        }
    }
"""

BATCH_LOAD_ASSETS = """
    query BatchLoadQuery($assetKeys: [AssetKeyInput!]) {
        assetNodes(assetKeys: $assetKeys, loadMaterializations: true) {
            assetMaterializations(limit: 1) {
                timestamp
                runId
            }
        }
    }
"""

GET_ASSET_BACKFILL_POLICY = """
    query AssetNodeQuery($assetKey: AssetKeyInput!) {
        assetNodeOrError(assetKey: $assetKey) {
            ...on AssetNode {
                assetKey {
                    path
                }
                backfillPolicy {
                    maxPartitionsPerRun
                    policyType
                    description
                }
            }
        }
    }
"""


GET_ASSET_OP_TAGS = """
    query AssetNodeQuery($assetKey: AssetKeyInput!) {
        assetNodeOrError(assetKey: $assetKey) {
            ...on AssetNode {
                assetKey {
                    path
                }
                opTags {
                    key
                    value
                }
            }
        }
    }
"""


GET_TAGS = """
    query AssetNodeQuery($assetKey: AssetKeyInput!) {
        assetNodeOrError(assetKey: $assetKey) {
            ...on AssetNode {
                assetKey {
                    path
                }
                tags {
                    key
                    value
                }
            }
        }
    }
"""

GET_KINDS = """
    query AssetNodeQuery($assetKey: AssetKeyInput!) {
        assetNodeOrError(assetKey: $assetKey) {
            ...on AssetNode {
                assetKey {
                    path
                }
                kinds
            }
        }
    }
"""

GET_TARGETING_INSTIGATORS = """
    query AssetNodeQuery($assetKey: AssetKeyInput!) {
        assetNodeOrError(assetKey: $assetKey) {
            ...on AssetNode {
                targetingInstigators {
                    ... on Schedule {
                        id
                        name
                    }
                    ... on Sensor {
                        id
                        name
                    }
                }
            }
        }
    }
"""

GET_ASSET_DEPENDENCIES_PARTITION_MAPPING = """
    query AssetNodeQuery($assetKey: AssetKeyInput!) {
        assetNodeOrError(assetKey: $assetKey) {
            ...on AssetNode {
                assetKey {
                    path
                }
                dependencies {
                    asset {
                        assetKey {
                            path
                        }
                    }
                    partitionMapping {
                        className
                        description
                    }
                }
            }
        }
    }
"""

GET_MATERIALIZATIONS_FROM_STEP_STATS = """
query MaterializationsFromStepStatsQuery($runId: ID!) {
  runOrError(runId: $runId) {
    ... on PythonError {
      className
      message
      stack
    }
    ... on Run {
      stepStats {
        materializations {
          eventType
          message
          assetLineage {
            partitions
          }
        }
      }
    }
  }
}
"""

GET_ASSET_CONCURRENCY_GROUP = """
    query AssetNodeQuery($assetKey: AssetKeyInput!) {
        assetNodeOrError(assetKey: $assetKey) {
            ...on AssetNode {
                id
                pools
            }
        }
    }
"""

GET_ASSET_SORT_KEY = """
    query AssetSortKeyQuery($prefix: [String!]!) {
        assetsOrError(prefix: $prefix) {
            ... on AssetConnection {
                nodes {
                    key {
                        path
                    }
                    latestEventSortKey
                }
            }
            ... on PythonError {
                message
            }
        }
    }
"""


def _create_run(
    graphql_context: WorkspaceRequestContext,
    pipeline_name: str,
    mode: str = "default",
    step_keys: Sequence[str] | None = None,
    asset_selection: Sequence[GqlAssetKey] | None = None,
    tags: Sequence[GqlTag] | None = None,
) -> str:
    if asset_selection:
        selector = infer_job_selector(
            graphql_context, pipeline_name, asset_selection=asset_selection
        )
    else:
        selector = infer_job_selector(
            graphql_context,
            pipeline_name,
        )
    result = execute_dagster_graphql(
        graphql_context,
        LAUNCH_PIPELINE_EXECUTION_MUTATION,
        variables={
            "executionParams": {
                "selector": selector,
                "mode": mode,
                "stepKeys": step_keys,
                "executionMetadata": {
                    "tags": tags if tags else [],
                },
            }
        },
    )
    assert result.data["launchPipelineExecution"]["__typename"] == "LaunchRunSuccess"
    run_id = result.data["launchPipelineExecution"]["run"]["runId"]
    poll_for_finished_run(graphql_context.instance, run_id)
    return run_id


def _create_partitioned_run(
    graphql_context: WorkspaceRequestContext,
    job_name: str,
    partition_key: str,
    asset_selection: list[AssetKey] | None = None,
    tags: dict[str, str] | None = None,
) -> str:
    base_partition_tags: Sequence[GqlTag] = [
        {"key": "dagster/partition", "value": partition_key},
        {"key": "dagster/partition_set", "value": f"{job_name}_partition_set"},
    ]
    multi_partition_tags: Sequence[GqlTag] = (
        [
            {"key": f"dagster/partition/{dimension_name}", "value": key}
            for dimension_name, key in partition_key.keys_by_dimension.items()
        ]
        if isinstance(partition_key, MultiPartitionKey)
        else []
    )
    asset_selection_tags: Sequence[GqlTag] = (
        [
            {
                "key": "dagster/step_selection",
                "value": ",".join([asset.path[-1] for asset in asset_selection]),
            }
        ]
        if asset_selection
        else []
    )
    custom_tags: Sequence[GqlTag] = [{"key": k, "value": v} for k, v in (tags or {}).items()]
    all_tags: Sequence[GqlTag] = [
        *base_partition_tags,
        *asset_selection_tags,
        *multi_partition_tags,
        *custom_tags,
    ]

    return _create_run(
        graphql_context,
        job_name,
        asset_selection=(
            [{"path": asset_key.path} for asset_key in asset_selection] if asset_selection else None
        ),
        tags=all_tags,
    )


def _get_sorted_materialization_events(
    graphql_context: WorkspaceRequestContext, run_id: str
) -> Sequence[EventLogEntry]:
    return sorted(
        [
            event
            for event in graphql_context.instance.all_logs(run_id=run_id)
            if event.dagster_event_type == DagsterEventType.ASSET_MATERIALIZATION
        ],
        key=lambda event: event.get_dagster_event().asset_key,  # (possible none)
    )


class TestAssetAwareEventLog(ExecutingGraphQLContextTestMatrix):
    def test_all_asset_keys(self, graphql_context: WorkspaceRequestContext, snapshot):
        _create_run(graphql_context, "multi_asset_job")
        result = execute_dagster_graphql(graphql_context, GET_ASSETS_QUERY)
        assert result.data
        assert result.data["assetsOrError"]
        assert result.data["assetsOrError"]["nodes"]

        # sort by materialization asset key to keep list order is consistent for snapshot
        result.data["assetsOrError"]["nodes"].sort(key=lambda e: e["key"]["path"][0])

        snapshot.assert_match(result.data)

    def test_assets_by_keys(self, graphql_context: WorkspaceRequestContext, snapshot):
        _create_run(graphql_context, "multi_asset_job")
        result = execute_dagster_graphql(graphql_context, GET_ASSETS_BY_KEYS_QUERY)
        assert result.data
        assert result.data["assetsOrError"]
        assert len(result.data["assetsOrError"]["nodes"]) > 1

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSETS_BY_KEYS_QUERY,
            variables={"assetKeys": None},
        )
        assert result.data
        assert result.data["assetsOrError"]
        assert len(result.data["assetsOrError"]["nodes"]) > 1

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSETS_BY_KEYS_QUERY,
            variables={"assetKeys": []},
        )
        assert result.data
        assert result.data["assetsOrError"]
        assert len(result.data["assetsOrError"]["nodes"]) == 0

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSETS_BY_KEYS_QUERY,
            variables={"assetKeys": [{"path": ["a"]}]},
        )
        assert result.data
        assert result.data["assetsOrError"]
        assert len(result.data["assetsOrError"]["nodes"]) == 1
        assert result.data["assetsOrError"]["nodes"][0]["key"]["path"] == ["a"]

    def test_asset_key_pagination(self, graphql_context: WorkspaceRequestContext):
        _create_run(graphql_context, "multi_asset_job")

        result = execute_dagster_graphql(graphql_context, GET_ASSETS_QUERY)
        assert result.data
        assert result.data["assetsOrError"]

        nodes = result.data["assetsOrError"]["nodes"]
        assert len(nodes) > 0

        assert (
            result.data["assetsOrError"]["cursor"]
            == AssetKey(result.data["assetsOrError"]["nodes"][-1]["key"]["path"]).to_string()
        )

        all_asset_keys = [
            json.dumps(node["key"]["path"]) for node in result.data["assetsOrError"]["nodes"]
        ]

        limit = 5

        # Paginate after asset not in graph
        asset_b_index = all_asset_keys.index(AssetKey("b").to_string())

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSETS_QUERY,
            variables={"limit": 5, "cursor": AssetKey("b").to_string()},
        )

        assert (
            result.data["assetsOrError"]["nodes"]
            == nodes[asset_b_index + 1 : asset_b_index + 1 + limit]
        )

        cursor = result.data["assetsOrError"]["cursor"]
        assert (
            cursor
            == AssetKey(result.data["assetsOrError"]["nodes"][limit - 1]["key"]["path"]).to_string()
        )

        # Paginate after asset in graph

        cursor = AssetKey("asset_2").to_string()

        asset_2_index = all_asset_keys.index(cursor)
        assert asset_2_index > 0

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSETS_QUERY,
            variables={"limit": 5, "cursor": cursor},
        )

        assert (
            result.data["assetsOrError"]["nodes"]
            == nodes[asset_2_index + 1 : asset_2_index + 1 + limit]
        )

        cursor = result.data["assetsOrError"]["cursor"]
        assert (
            cursor
            == AssetKey(result.data["assetsOrError"]["nodes"][limit - 1]["key"]["path"]).to_string()
        )

    def test_asset_nodes_connection(self, graphql_context: WorkspaceRequestContext):
        repository_selector = infer_repository_selector(graphql_context)

        # Single big page returns everything and reports hasMore=false.
        result = execute_dagster_graphql(
            graphql_context,
            GET_REPO_ASSET_NODES_CONNECTION,
            variables={"repositorySelector": repository_selector, "limit": 10_000},
        )
        assert result.data
        connection = result.data["repositoryOrError"]["assetNodesConnection"]
        all_nodes = connection["nodes"]
        assert len(all_nodes) > 1
        assert connection["hasMore"] is False

        all_keys = [AssetKey(n["assetKey"]["path"]).to_string() for n in all_nodes]
        # Deterministic sort by stringified asset key.
        assert all_keys == sorted(all_keys)
        assert connection["cursor"] == all_keys[-1]

        # Multi-page round-trip via cursor: no overlap, union equals the single-call result.
        page_size = max(1, len(all_nodes) // 3)
        collected: list[dict] = []
        cursor: str | None = None
        seen_cursors: set[str | None] = set()
        while True:
            assert cursor not in seen_cursors, "cursor must advance each page"
            seen_cursors.add(cursor)
            page_result = execute_dagster_graphql(
                graphql_context,
                GET_REPO_ASSET_NODES_CONNECTION,
                variables={
                    "repositorySelector": repository_selector,
                    "cursor": cursor,
                    "limit": page_size,
                },
            )
            page = page_result.data["repositoryOrError"]["assetNodesConnection"]
            assert len(page["nodes"]) <= page_size
            collected.extend(page["nodes"])
            if not page["hasMore"]:
                break
            cursor = page["cursor"]
            assert cursor is not None

        assert collected == all_nodes

    def test_asset_nodes_connection_invalid_limit(self, graphql_context: WorkspaceRequestContext):
        # limit <= 0 and limit > max must be rejected. The upper bound is configurable
        # via DAGSTER_ASSET_NODES_CONNECTION_MAX_LIMIT.
        repository_selector = infer_repository_selector(graphql_context)

        for bad_limit in (0, -1):
            with pytest.raises(DagsterRequestLimitExceededError, match="limit must be between"):
                execute_dagster_graphql(
                    graphql_context,
                    GET_REPO_ASSET_NODES_CONNECTION,
                    variables={
                        "repositorySelector": repository_selector,
                        "limit": bad_limit,
                    },
                )

        with mock.patch.dict(os.environ, {"DAGSTER_ASSET_NODES_CONNECTION_MAX_LIMIT": "3"}):
            # Within the lowered max — OK.
            ok_result = execute_dagster_graphql(
                graphql_context,
                GET_REPO_ASSET_NODES_CONNECTION,
                variables={"repositorySelector": repository_selector, "limit": 3},
            )
            assert len(ok_result.data["repositoryOrError"]["assetNodesConnection"]["nodes"]) <= 3

            # Above the lowered max — rejected.
            with pytest.raises(
                DagsterRequestLimitExceededError, match="limit must be between 1 and 3"
            ):
                execute_dagster_graphql(
                    graphql_context,
                    GET_REPO_ASSET_NODES_CONNECTION,
                    variables={"repositorySelector": repository_selector, "limit": 4},
                )

    def test_get_asset_key_materialization(
        self, graphql_context: WorkspaceRequestContext, snapshot
    ):
        _create_run(graphql_context, "single_asset_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION,
            variables={"assetKey": {"path": ["a"]}},
        )
        assert result.data["assetOrError"]["hasDefinitionOrRecord"]

        assert result.data
        snapshot.assert_match(result.data)

    def test_get_multiple_asset_key_materializations(
        self, graphql_context: WorkspaceRequestContext, snapshot
    ):
        for i in range(3):
            _create_run(graphql_context, "single_asset_job")

        result = execute_dagster_graphql(
            graphql_context,
            GET_MULTIPLE_ASSET_MATERIALIZATION,
            variables={"assetKey": {"path": ["a"]}},
        )
        assert result.data
        snapshot.assert_match(result.data)

    def test_get_asset_key_not_found(self, graphql_context: WorkspaceRequestContext, snapshot):
        _create_run(graphql_context, "single_asset_job")

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION,
            variables={"assetKey": {"path": ["bogus", "asset"]}},
        )
        assert result.data
        assert not result.data["assetOrError"]["hasDefinitionOrRecord"]
        snapshot.assert_match(result.data)

        graphql_context.instance.report_runless_asset_event(
            AssetMaterialization(AssetKey(["bogus", "asset"]))
        )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION,
            variables={"assetKey": {"path": ["bogus", "asset"]}},
        )
        assert result.data
        assert result.data["assetOrError"]["hasDefinitionOrRecord"]

    def test_additional_required_keys_query(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            ADDITIONAL_REQUIRED_KEYS_QUERY,
            variables={
                "assetKeys": [{"path": ["int_asset"]}],
            },
        )
        required_keys = result.data["assetNodeAdditionalRequiredKeys"]
        assert len(required_keys) == 1
        assert required_keys == [{"path": ["str_asset"]}]

    def test_get_partitioned_asset_key_materialization(
        self, graphql_context: WorkspaceRequestContext, snapshot
    ):
        _create_run(graphql_context, "partitioned_asset_job")

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION_WITH_PARTITION,
            variables={"assetKey": {"path": ["a"]}},
        )
        assert result.data
        snapshot.assert_match(result.data)

    @pytest.mark.parametrize(
        "event_type,asset_key,partitions,description",
        [
            (
                DagsterEventType.ASSET_MATERIALIZATION,
                AssetKey("asset1"),
                None,
                None,
            ),
            (
                DagsterEventType.ASSET_MATERIALIZATION,
                AssetKey("asset1"),
                None,
                "runless materialization",
            ),
            (
                DagsterEventType.ASSET_MATERIALIZATION,
                AssetKey("asset1"),
                ["partition1", "partition2"],
                None,
            ),
            (
                DagsterEventType.ASSET_OBSERVATION,
                AssetKey("asset1"),
                ["partition1", "partition2"],
                "runless observation",
            ),
        ],
    )
    def test_report_runless_asset_events(
        self,
        graphql_context: WorkspaceRequestContext,
        event_type: DagsterEventType,
        asset_key: AssetKey,
        partitions: Sequence[str] | None,
        description: str | None,
    ):
        assert graphql_context.instance.all_asset_keys() == []

        result = execute_dagster_graphql(
            graphql_context,
            REPORT_RUNLESS_ASSET_EVENTS,
            variables={
                "eventParams": {
                    "eventType": event_type.value,
                    "assetKey": {"path": asset_key.path},
                    "partitionKeys": partitions,
                    "description": description,
                }
            },
        )

        assert result.data
        assert result.data["reportRunlessAssetEvents"]
        assert (
            result.data["reportRunlessAssetEvents"]["__typename"]
            == "ReportRunlessAssetEventsSuccess"
        )

        # just make sure we have a limit more than the number of partitions
        limit = len(partitions) + 1 if partitions else 2
        if event_type == DagsterEventType.ASSET_MATERIALIZATION:
            event_records = graphql_context.instance.fetch_materializations(
                asset_key, ascending=True, limit=limit
            ).records
        else:
            assert event_type == DagsterEventType.ASSET_OBSERVATION
            event_records = graphql_context.instance.fetch_observations(
                asset_key, ascending=True, limit=limit
            ).records

        if partitions:
            assert len(event_records) == len(partitions)
        else:
            assert len(event_records) == 1

        for i in range(len(event_records)):
            assert event_records[i].event_log_entry.dagster_event_type == event_type
            assert event_records[i].partition_key == (partitions[i] if partitions else None)
            if event_type == DagsterEventType.ASSET_MATERIALIZATION:
                materialization = event_records[i].asset_materialization
                assert materialization
                assert materialization.description == description
            else:
                observation = event_records[i].asset_observation
                assert observation
                assert observation.description == description

    def test_report_asset_check_evaluation(self, graphql_context: WorkspaceRequestContext):
        asset_key = AssetKey("asset1")
        check_name = "my_check"

        result = execute_dagster_graphql(
            graphql_context,
            REPORT_ASSET_CHECK_EVALUATION,
            variables={
                "eventParams": {
                    "assetKey": {"path": asset_key.path},
                    "checkName": check_name,
                    "passed": True,
                    "severity": "WARN",
                }
            },
        )

        assert result.data
        assert result.data["reportAssetCheckEvaluations"]
        assert (
            result.data["reportAssetCheckEvaluations"]["__typename"]
            == "ReportAssetCheckEvaluationsSuccess"
        )
        assert result.data["reportAssetCheckEvaluations"]["assetKey"]["path"] == list(
            asset_key.path
        )

        check_key = AssetCheckKey(asset_key=asset_key, name=check_name)
        record = graphql_context.instance.event_log_storage.get_latest_asset_check_execution_by_key(
            [check_key]
        ).get(check_key)
        assert record is not None
        assert record.event is not None
        evaluation = record.event.asset_check_evaluation
        assert evaluation is not None
        assert evaluation.check_name == check_name
        assert evaluation.passed is True
        assert evaluation.severity == AssetCheckSeverity.WARN

    def test_report_asset_check_evaluation_failed(self, graphql_context: WorkspaceRequestContext):
        """Test reporting a failed check; severity defaults to ERROR when omitted."""
        asset_key = AssetKey("asset1")
        check_name = "my_failed_check"

        result = execute_dagster_graphql(
            graphql_context,
            REPORT_ASSET_CHECK_EVALUATION,
            variables={
                "eventParams": {
                    "assetKey": {"path": asset_key.path},
                    "checkName": check_name,
                    "passed": False,
                }
            },
        )

        assert result.data
        assert (
            result.data["reportAssetCheckEvaluations"]["__typename"]
            == "ReportAssetCheckEvaluationsSuccess"
        )

        check_key = AssetCheckKey(asset_key=asset_key, name=check_name)
        record = graphql_context.instance.event_log_storage.get_latest_asset_check_execution_by_key(
            [check_key]
        ).get(check_key)
        assert record is not None
        assert record.event is not None
        evaluation = record.event.asset_check_evaluation
        assert evaluation is not None
        assert evaluation.passed is False
        assert evaluation.severity == AssetCheckSeverity.ERROR

    def test_report_asset_check_evaluation_with_metadata(
        self, graphql_context: WorkspaceRequestContext
    ):
        asset_key = AssetKey("asset1")
        check_name = "my_metadata_check"

        result = execute_dagster_graphql(
            graphql_context,
            REPORT_ASSET_CHECK_EVALUATION,
            variables={
                "eventParams": {
                    "assetKey": {"path": asset_key.path},
                    "checkName": check_name,
                    "passed": True,
                    "severity": "WARN",
                    "serializedMetadata": json.dumps({"row_count": 100, "status": "healthy"}),
                }
            },
        )

        assert result.data
        assert (
            result.data["reportAssetCheckEvaluations"]["__typename"]
            == "ReportAssetCheckEvaluationsSuccess"
        )

        check_key = AssetCheckKey(asset_key=asset_key, name=check_name)
        record = graphql_context.instance.event_log_storage.get_latest_asset_check_execution_by_key(
            [check_key]
        ).get(check_key)
        assert record is not None
        assert record.event is not None
        evaluation = record.event.asset_check_evaluation
        assert evaluation is not None
        assert evaluation.metadata is not None
        assert len(evaluation.metadata) == 2

    def test_report_asset_check_evaluation_with_partition(
        self, graphql_context: WorkspaceRequestContext
    ):
        asset_key = AssetKey("asset1")
        check_name = "my_partition_check"

        result = execute_dagster_graphql(
            graphql_context,
            REPORT_ASSET_CHECK_EVALUATION,
            variables={
                "eventParams": {
                    "assetKey": {"path": asset_key.path},
                    "checkName": check_name,
                    "passed": True,
                    "severity": "WARN",
                    "partitionKeys": ["2024-01-01"],
                }
            },
        )

        assert result.data
        assert (
            result.data["reportAssetCheckEvaluations"]["__typename"]
            == "ReportAssetCheckEvaluationsSuccess"
        )

        check_key = AssetCheckKey(asset_key=asset_key, name=check_name)
        record = graphql_context.instance.event_log_storage.get_latest_asset_check_execution_by_key(
            [check_key]
        ).get(check_key)
        assert record is not None
        assert record.event is not None
        evaluation = record.event.asset_check_evaluation
        assert evaluation is not None
        assert evaluation.passed is True
        assert evaluation.severity == AssetCheckSeverity.WARN
        assert evaluation.partition == "2024-01-01"

    def test_asset_asof_timestamp(self, graphql_context: WorkspaceRequestContext):
        _create_run(graphql_context, "asset_tag_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION_TIMESTAMP,
            variables={"assetKey": {"path": ["a"]}},
        )
        assert result.data
        assert result.data["assetOrError"]
        materializations = result.data["assetOrError"]["assetMaterializations"]
        assert len(materializations) == 1
        first_timestamp = int(materializations[0]["timestamp"])

        # Use +2 instead of +1 to account for a potential 1ms discrepancy between
        # int() truncation in the GraphQL timestamp and datetime.fromtimestamp() rounding
        # in the DB timestamp column.
        as_of_timestamp = first_timestamp + 2

        time.sleep(1.1)
        _create_run(graphql_context, "asset_tag_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION_TIMESTAMP,
            variables={"assetKey": {"path": ["a"]}},
        )
        assert result.data
        assert result.data["assetOrError"]
        materializations = result.data["assetOrError"]["assetMaterializations"]
        assert len(materializations) == 2
        second_timestamp = int(materializations[0]["timestamp"])

        assert second_timestamp > as_of_timestamp

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION_TIMESTAMP,
            variables={"assetKey": {"path": ["a"]}, "asOf": str(as_of_timestamp)},
        )
        assert result.data
        assert result.data["assetOrError"]
        materializations = result.data["assetOrError"]["assetMaterializations"]
        assert len(materializations) == 1
        assert first_timestamp == int(materializations[0]["timestamp"])

        # Test afterTimestamp before the first timestamp, which should return both results
        after_timestamp = first_timestamp - 1

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION_AFTER_TIMESTAMP,
            variables={
                "assetKey": {"path": ["a"]},
                "afterTimestamp": str(after_timestamp),
            },
        )
        assert result.data
        assert result.data["assetOrError"]
        materializations = result.data["assetOrError"]["assetMaterializations"]
        assert len(materializations) == 2

        # Test afterTimestamp between the two timestamps, which should only return the first result
        after_timestamp = first_timestamp + 1

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION_AFTER_TIMESTAMP,
            variables={
                "assetKey": {"path": ["a"]},
                "afterTimestamp": str(after_timestamp),
            },
        )
        assert result.data
        assert result.data["assetOrError"]
        materializations = result.data["assetOrError"]["assetMaterializations"]
        assert len(materializations) == 1
        assert second_timestamp == int(materializations[0]["timestamp"])

    def test_asset_node_in_pipeline_that_does_not_exist(
        self, graphql_context: WorkspaceRequestContext
    ):
        selector = infer_job_selector(graphql_context, "two_assets_job")
        selector["repositoryLocationName"] = "does_not_exist"

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_NODES_FROM_KEYS,
            variables={
                "pipelineSelector": selector,
                "assetKeys": [{"path": ["asset_one"]}],
            },
        )
        assert result.data
        assert len(result.data["assetNodes"]) == 0

    def test_asset_node_does_not_exist(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_NODES_FROM_KEYS,
            variables={
                "assetKeys": [{"path": ["does_not_exist"]}],
            },
        )
        assert result.data
        assert len(result.data["assetNodes"]) == 0

    def test_asset_node_in_pipeline(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(graphql_context, "two_assets_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_NODES_FROM_KEYS,
            variables={
                "pipelineSelector": selector,
                "assetKeys": [{"path": ["asset_one"]}],
            },
        )

        assert result.data
        assert result.data["assetNodes"]

        assert len(result.data["assetNodes"]) == 1
        asset_node = result.data["assetNodes"][0]
        assert asset_node["id"] == f"r.{main_repo_location_name()}.test_repo.asset_one"
        assert asset_node["hasMaterializePermission"]
        assert asset_node["hasReportRunlessAssetEventPermission"]

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_NODES_FROM_KEYS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]

        assert len(result.data["assetNodes"]) == 2
        asset_node = result.data["assetNodes"][0]
        assert asset_node["id"] == f"r.{main_repo_location_name()}.test_repo.asset_one"

    def test_asset_node_is_executable(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_IS_EXECUTABLE,
            variables={
                "assetKeys": [
                    {"path": ["executable_asset"]},
                    {"path": ["unexecutable_asset"]},
                ],
            },
        )
        assert result.data
        assert result.data["assetNodes"]

        assert len(result.data["assetNodes"]) == 2
        exec_asset_node = result.data["assetNodes"][0]
        assert exec_asset_node["isExecutable"] is True
        unexec_asset_node = result.data["assetNodes"][1]
        assert unexec_asset_node["isExecutable"] is False

    def test_asset_node_description_character_limit(self, graphql_context: WorkspaceRequestContext):
        full_description = "A" * 100

        # No characterLimit -> full description.
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_NODE_DESCRIPTION,
            variables={"assetKey": {"path": ["asset_with_long_description"]}},
        )
        assert result.data
        assert result.data["assetNodeOrError"]["description"] == full_description

        # characterLimit smaller than description -> truncated.
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_NODE_DESCRIPTION,
            variables={
                "assetKey": {"path": ["asset_with_long_description"]},
                "characterLimit": 10,
            },
        )
        assert result.data
        assert result.data["assetNodeOrError"]["description"] == full_description[:10]

        # characterLimit >= description length -> full description unchanged.
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_NODE_DESCRIPTION,
            variables={
                "assetKey": {"path": ["asset_with_long_description"]},
                "characterLimit": 1000,
            },
        )
        assert result.data
        assert result.data["assetNodeOrError"]["description"] == full_description

        # Asset without a description -> None regardless of characterLimit.
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_NODE_DESCRIPTION,
            variables={
                "assetKey": {"path": ["asset_without_description"]},
                "characterLimit": 10,
            },
        )
        assert result.data
        assert result.data["assetNodeOrError"]["description"] is None

    def test_asset_partitions_in_pipeline(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(graphql_context, "two_assets_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 2
        asset_node = result.data["assetNodes"][0]
        assert asset_node["partitionKeys"] == []

        selector = infer_job_selector(graphql_context, "static_partitioned_assets_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 4
        asset_node = result.data["assetNodes"][0]
        assert asset_node["partitionKeys"] and asset_node["partitionKeys"] == [
            "a",
            "b",
            "c",
            "d",
            "e",
            "f",
        ]
        asset_node = result.data["assetNodes"][1]
        assert asset_node["partitionKeys"] and asset_node["partitionKeys"] == [
            "a",
            "b",
            "c",
            "d",
            "e",
            "f",
        ]

        selector = infer_job_selector(graphql_context, "time_partitioned_assets_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 2
        asset_node = result.data["assetNodes"][0]

        # test partition starts at "2021-05-05-01:00". Should be > 100 partition keys
        # since partition is hourly
        assert asset_node["partitionKeys"] and len(asset_node["partitionKeys"]) > 100
        assert asset_node["partitionKeys"][0] == "2021-05-05-01:00"
        assert asset_node["partitionKeys"][1] == "2021-05-05-02:00"

    def test_asset_partition_key_connection(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_PARTITIONS_CONNECTION,
            variables={
                "assetKeys": [
                    {"path": ["not_included_asset"]},
                    {"path": ["upstream_static_partitioned_asset"]},
                ],
                "limit": 2,
                "ascending": True,
            },
        )

        assert result.data and result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 2
        unpartitioned_asset_node = result.data["assetNodes"][0]
        assert unpartitioned_asset_node["partitionKeyConnection"] is None
        partitioned_asset_node = result.data["assetNodes"][1]
        partition_key_conn = partitioned_asset_node["partitionKeyConnection"]
        assert partition_key_conn["hasMore"]
        assert len(partition_key_conn["results"]) == 2
        assert partition_key_conn["results"] == ["a", "b"]
        cursor = partition_key_conn["cursor"]

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_PARTITIONS_CONNECTION,
            variables={
                "assetKeys": [
                    {"path": ["upstream_static_partitioned_asset"]},
                ],
                "limit": 10,
                "ascending": True,
                "cursor": cursor,
            },
        )
        assert result.data and result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 1
        partitioned_asset_node = result.data["assetNodes"][0]
        partition_key_conn = partitioned_asset_node["partitionKeyConnection"]
        assert not partition_key_conn["hasMore"]
        assert len(partition_key_conn["results"]) == 4
        assert partition_key_conn["results"] == ["c", "d", "e", "f"]

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_PARTITIONS_CONNECTION,
            variables={
                "assetKeys": [
                    {"path": ["upstream_static_partitioned_asset"]},
                ],
                "limit": 10,
                "ascending": False,
            },
        )
        assert result.data and result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 1
        partitioned_asset_node = result.data["assetNodes"][0]
        partition_key_conn = partitioned_asset_node["partitionKeyConnection"]
        assert not partition_key_conn["hasMore"]
        assert len(partition_key_conn["results"]) == 6
        assert partition_key_conn["results"] == ["f", "e", "d", "c", "b", "a"]

    def test_latest_materialization_per_partition(self, graphql_context: WorkspaceRequestContext):
        _create_partitioned_run(graphql_context, "partition_materialization_job", partition_key="c")
        _create_partitioned_run(graphql_context, "partition_materialization_job", partition_key="d")
        counter = Counter()
        traced_counter.set(counter)

        selector = infer_job_selector(graphql_context, "partition_materialization_job")

        result = execute_dagster_graphql(
            graphql_context,
            GET_LATEST_MATERIALIZATION_PER_PARTITION,
            variables={"pipelineSelector": selector, "partitions": ["c", "d"]},
        )

        counts = counter.counts()
        assert counts.get("DagsterInstance.get_run_records") == 1

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        assert len(asset_node["latestMaterializationByPartition"]) == 2
        materialization = asset_node["latestMaterializationByPartition"][0]
        run_status = materialization["runOrError"]["status"]
        assert run_status == "SUCCESS"

        result = execute_dagster_graphql(
            graphql_context,
            GET_LATEST_MATERIALIZATION_PER_PARTITION,
            variables={"pipelineSelector": selector, "partitions": ["a"]},
        )

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        assert len(asset_node["latestMaterializationByPartition"]) == 1
        assert asset_node["latestMaterializationByPartition"][0] is None

        result = execute_dagster_graphql(
            graphql_context,
            GET_LATEST_MATERIALIZATION_PER_PARTITION,
            variables={"pipelineSelector": selector, "partitions": ["c"]},
        )

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        assert len(asset_node["latestMaterializationByPartition"]) == 1
        materialization = asset_node["latestMaterializationByPartition"][0]
        run_status = materialization["runOrError"]["status"]
        assert run_status == "SUCCESS"

        start_time = materialization["stepStats"]["startTime"]
        assert materialization["partition"] == "c"

        _create_partitioned_run(graphql_context, "partition_materialization_job", partition_key="c")
        result = execute_dagster_graphql(
            graphql_context,
            GET_LATEST_MATERIALIZATION_PER_PARTITION,
            variables={"pipelineSelector": selector, "partitions": ["c", "a"]},
        )
        assert result.data and result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        assert len(asset_node["latestMaterializationByPartition"]) == 2
        materialization = asset_node["latestMaterializationByPartition"][0]
        new_start_time = materialization["stepStats"]["startTime"]
        assert new_start_time > start_time

        assert asset_node["latestMaterializationByPartition"][1] is None

    def test_latest_materialization_per_partition_no_materializations(
        self, graphql_context: WorkspaceRequestContext
    ):
        """Test that latestMaterializationByPartition returns early with all Nones when
        no materializations exist (i.e. latest_storage_ids is empty).
        """
        selector = infer_job_selector(graphql_context, "partition_materialization_job")

        result = execute_dagster_graphql(
            graphql_context,
            GET_LATEST_MATERIALIZATION_PER_PARTITION,
            variables={"pipelineSelector": selector, "partitions": ["a", "b"]},
        )

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        assert len(asset_node["latestMaterializationByPartition"]) == 2
        assert asset_node["latestMaterializationByPartition"][0] is None
        assert asset_node["latestMaterializationByPartition"][1] is None

    def test_latest_materialization_per_partition_limit(
        self, graphql_context: WorkspaceRequestContext
    ):
        _create_partitioned_run(graphql_context, "partition_materialization_job", partition_key="c")
        selector = infer_job_selector(graphql_context, "partition_materialization_job")

        def _query(partitions):
            # The limit is per request, and these queries share one context.
            graphql_context.usage_counters.clear()
            result = execute_dagster_graphql(
                graphql_context,
                GET_LATEST_MATERIALIZATION_PER_PARTITION,
                variables={"pipelineSelector": selector, "partitions": partitions},
            )
            assert result.data
            return result.data["assetNodes"][0]["latestMaterializationByPartition"]

        # A materialization for a key that isn't in the definition (e.g. a deleted partition).
        graphql_context.instance.report_runless_asset_event(
            AssetMaterialization(asset_key="yield_partition_materialization", partition="z")
        )

        # The asset has 4 partitions, a-d. With `partitions` omitted, storage is only queried
        # for those keys, not every partition ever materialized.
        storage = graphql_context.instance.event_log_storage
        with mock.patch.object(
            storage,
            "get_latest_storage_id_by_partition",
            wraps=storage.get_latest_storage_id_by_partition,
        ) as storage_spy:
            all_partitions = _query(None)
        assert [m["partition"] if m else None for m in all_partitions] == [None, None, "c", None]
        assert storage_spy.call_args.args[2] == {"a", "b", "c", "d"}
        assert _query([]) == []

        with mock.patch.dict(
            os.environ, {"DAGSTER_LATEST_MATERIALIZATION_BY_PARTITION_MAX_PARTITIONS": "3"}
        ):
            # Duplicates count once against the limit and are preserved in the output.
            within_limit = _query(["a", "b", "c", "c"])
            assert [m["partition"] if m else None for m in within_limit] == [None, None, "c", "c"]

            # Over the limit, the request fails before reading storage.
            with mock.patch.object(
                storage,
                "get_latest_storage_id_by_partition",
                wraps=storage.get_latest_storage_id_by_partition,
            ) as storage_spy:
                with pytest.raises(
                    DagsterRequestLimitExceededError,
                    match=r"called without `partitions` on asset .* which has 4 partitions \(limit: 3 per",
                ):
                    _query(None)

                with pytest.raises(
                    DagsterRequestLimitExceededError,
                    match=r"was passed 4 partitions .* \(limit: 3 per",
                ):
                    _query(["a", "b", "c", "d"])
            storage_spy.assert_not_called()

    def test_latest_materialization_per_partition_limit_dynamic(
        self, graphql_context: WorkspaceRequestContext
    ):
        graphql_context.instance.add_dynamic_partitions("foo", ["k1", "k2", "k3", "k4"])
        graphql_context.instance.add_dynamic_partitions("dynamic", ["1", "2"])
        graphql_context.clear_loaders()

        def _query(job_name):
            graphql_context.usage_counters.clear()
            result = execute_dagster_graphql(
                graphql_context,
                GET_LATEST_MATERIALIZATION_PER_PARTITION,
                variables={"pipelineSelector": infer_job_selector(graphql_context, job_name)},
            )
            assert result.data
            return [node["latestMaterializationByPartition"] for node in result.data["assetNodes"]]

        # Dynamic: 4 keys. Multi-partitioned with a dynamic dimension: 2 dynamic x 3 static.
        assert [len(m) for m in _query("dynamic_partitioned_assets_job")] == [4, 4]
        assert [len(m) for m in _query("dynamic_in_multipartitions_success_job")] == [6, 6]

        with mock.patch.dict(
            os.environ, {"DAGSTER_LATEST_MATERIALIZATION_BY_PARTITION_MAX_PARTITIONS": "5"}
        ):
            with pytest.raises(
                DagsterRequestLimitExceededError, match=r"which has 6 partitions \("
            ):
                _query("dynamic_in_multipartitions_success_job")

        # The limit is summed across assets: each asset's 6 partitions fit, but the
        # request's 12 don't. Only the first asset reads storage.
        storage = graphql_context.instance.event_log_storage
        with (
            mock.patch.dict(
                os.environ, {"DAGSTER_LATEST_MATERIALIZATION_BY_PARTITION_MAX_PARTITIONS": "11"}
            ),
            mock.patch.object(
                storage,
                "get_latest_storage_id_by_partition",
                wraps=storage.get_latest_storage_id_by_partition,
            ) as storage_spy,
        ):
            with pytest.raises(
                DagsterRequestLimitExceededError,
                match=r"which has 6 partitions, bringing the total for this request to 12",
            ):
                _query("dynamic_in_multipartitions_success_job")
        assert storage_spy.call_count == 1

        with mock.patch.dict(
            os.environ, {"DAGSTER_LATEST_MATERIALIZATION_BY_PARTITION_MAX_PARTITIONS": "3"}
        ):
            with pytest.raises(DagsterRequestLimitExceededError, match=r"which has 4 partitions"):
                _query("dynamic_partitioned_assets_job")

    def test_latest_run_for_partition(self, graphql_context: WorkspaceRequestContext):
        run_id = _create_partitioned_run(
            graphql_context, "partition_materialization_job", partition_key="a"
        )

        selector = infer_job_selector(graphql_context, "partition_materialization_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_LATEST_RUN_FOR_PARTITION,
            variables={"pipelineSelector": selector, "partition": "a"},
        )
        assert result.data
        assert result.data["assetNodes"][0]["latestRunForPartition"]["runId"] == run_id

        result = execute_dagster_graphql(
            graphql_context,
            GET_LATEST_RUN_FOR_PARTITION,
            variables={"pipelineSelector": selector, "partition": "b"},
        )
        assert result.data
        assert result.data["assetNodes"][0]["latestRunForPartition"] is None

    def test_materialization_used_data(self, graphql_context: WorkspaceRequestContext):
        def get_response_by_asset(response):
            return {stat["assetKey"]["path"][0]: stat for stat in response}

        _create_run(graphql_context, "two_assets_job")

        # Obtain the timestamp of the asset_one, asset_two materializations
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_LATEST_RUN_STATS,
            variables={"assetKeys": [{"path": ["asset_one"]}, {"path": ["asset_two"]}]},
        )

        assert result.data["assetsLatestInfo"]
        info = get_response_by_asset(result.data["assetsLatestInfo"])
        timestamp_a1 = info["asset_one"]["latestMaterialization"]["timestamp"]
        timestamp_a2 = info["asset_two"]["latestMaterialization"]["timestamp"]

        # Verify that the "used data" for asset_two matches the asset_one timestamp
        result = execute_dagster_graphql(
            graphql_context,
            GET_MATERIALIZATION_USED_DATA,
            variables={"assetKey": {"path": ["asset_two"]}, "timestamp": timestamp_a2},
        )

        used_data = result.data["assetNodeOrError"]["assetMaterializationUsedData"]
        assert len(used_data) == 1
        assert used_data[0]["assetKey"]["path"] == ["asset_one"]
        assert used_data[0]["timestamp"] == timestamp_a1

    def test_default_partitions(self, graphql_context: WorkspaceRequestContext) -> None:
        # test for unpartitioned asset
        selector = infer_job_selector(graphql_context, "two_assets_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_1D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]

        materialized_partitions = result.data["assetNodes"][0]["assetPartitionStatuses"][
            "materializedPartitions"
        ]
        assert len(materialized_partitions) == 0
        assert (
            len(result.data["assetNodes"][0]["assetPartitionStatuses"]["unmaterializedPartitions"])
            == 0
        )

        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITION_STATS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 2
        assert result.data["assetNodes"][0]["partitionStats"] is None
        assert result.data["assetNodes"][1]["partitionStats"] is None

        # Test for static partitioned asset with partitions [a, b, c, d]
        # First test that no partitions are materialized
        selector = infer_job_selector(graphql_context, "partition_materialization_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_1D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]

        materialized_partitions = result.data["assetNodes"][0]["assetPartitionStatuses"][
            "materializedPartitions"
        ]
        assert len(materialized_partitions) == 0
        failed_partitions = result.data["assetNodes"][0]["assetPartitionStatuses"][
            "failedPartitions"
        ]
        assert len(failed_partitions) == 0
        assert (
            len(result.data["assetNodes"][0]["assetPartitionStatuses"]["unmaterializedPartitions"])
            == 4
        )
        assert (
            len(result.data["assetNodes"][0]["assetPartitionStatuses"]["materializingPartitions"])
            == 0
        )
        assert result.data["assetNodes"][0]["partitionDefinition"]["name"] is None

        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITION_STATS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 1
        assert result.data["assetNodes"][0]["partitionStats"]["numMaterialized"] == 0
        assert result.data["assetNodes"][0]["partitionStats"]["numPartitions"] == 4

        # Test that when partition a is materialized that the materialized partitions are a
        _create_partitioned_run(graphql_context, "partition_materialization_job", partition_key="a")

        graphql_context.clear_loaders()

        selector = infer_job_selector(graphql_context, "partition_materialization_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_1D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        materialized_partitions = asset_node["assetPartitionStatuses"]["materializedPartitions"]
        assert len(materialized_partitions) == 1
        assert materialized_partitions[0] == "a"
        unmaterialized_partitions = asset_node["assetPartitionStatuses"]["unmaterializedPartitions"]
        assert len(unmaterialized_partitions) == 3
        assert set(unmaterialized_partitions) == {"b", "c", "d"}

        # Test that when partition c is materialized that the materialized partitions are a, c
        _create_partitioned_run(graphql_context, "partition_materialization_job", partition_key="c")

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_1D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        materialized_partitions = asset_node["assetPartitionStatuses"]["materializedPartitions"]
        assert len(materialized_partitions) == 2
        assert set(materialized_partitions) == {"a", "c"}
        unmaterialized_partitions = asset_node["assetPartitionStatuses"]["unmaterializedPartitions"]
        assert len(unmaterialized_partitions) == 2
        assert set(unmaterialized_partitions) == {"b", "d"}

    def test_partition_stats(self, graphql_context: WorkspaceRequestContext):
        _create_partitioned_run(
            graphql_context, "fail_partition_materialization_job", partition_key="b"
        )
        selector = infer_job_selector(graphql_context, "fail_partition_materialization_job")

        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITION_STATS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 1
        assert result.data["assetNodes"][0]["partitionStats"]["numPartitions"] == 4
        assert result.data["assetNodes"][0]["partitionStats"]["numMaterialized"] == 1
        assert result.data["assetNodes"][0]["partitionStats"]["numFailed"] == 0
        assert result.data["assetNodes"][0]["partitionStats"]["numMaterializing"] == 0

        _create_partitioned_run(
            graphql_context,
            "fail_partition_materialization_job",
            partition_key="a",
            tags={"fail": "true"},
        )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITION_STATS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 1
        assert result.data["assetNodes"][0]["partitionStats"]["numPartitions"] == 4
        assert result.data["assetNodes"][0]["partitionStats"]["numMaterialized"] == 1
        assert result.data["assetNodes"][0]["partitionStats"]["numFailed"] == 1
        assert result.data["assetNodes"][0]["partitionStats"]["numMaterializing"] == 0

        # failing a partition that already materialized removes it from the numMaterialized count
        _create_partitioned_run(
            graphql_context,
            "fail_partition_materialization_job",
            partition_key="b",
            tags={"fail": "true"},
        )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITION_STATS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 1
        assert result.data["assetNodes"][0]["partitionStats"]["numPartitions"] == 4
        assert result.data["assetNodes"][0]["partitionStats"]["numMaterialized"] == 0
        assert result.data["assetNodes"][0]["partitionStats"]["numFailed"] == 2
        assert result.data["assetNodes"][0]["partitionStats"]["numMaterializing"] == 0

        # in progress partitions that have both materialized and failed before don't screw up materialized counts

        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_EXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "executionMetadata": {"tags": [{"key": "dagster/partition", "value": "b"}]},
                }
            },
        )
        run_id = result.data["launchPipelineExecution"]["run"]["runId"]

        assert not result.errors
        assert result.data

        graphql_context.clear_loaders()

        stats_result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITION_STATS,
            variables={"pipelineSelector": selector},
        )

        graphql_context.instance.run_launcher.terminate(run_id)

        assert stats_result.data
        assert stats_result.data["assetNodes"]
        assert len(stats_result.data["assetNodes"]) == 1
        assert stats_result.data["assetNodes"][0]["partitionStats"]["numPartitions"] == 4
        assert stats_result.data["assetNodes"][0]["partitionStats"]["numMaterialized"] == 0
        assert stats_result.data["assetNodes"][0]["partitionStats"]["numFailed"] == 1
        assert stats_result.data["assetNodes"][0]["partitionStats"]["numMaterializing"] == 1

    def test_dynamic_partitions(self, graphql_context: WorkspaceRequestContext):
        counter = Counter()
        traced_counter.set(counter)
        selector = infer_job_selector(graphql_context, "dynamic_partitioned_assets_job")

        def _get_materialized_partitions():
            return execute_dagster_graphql(
                graphql_context,
                GET_1D_ASSET_PARTITIONS,
                variables={"pipelineSelector": selector},
            )

        # No existing partitions
        result = _get_materialized_partitions()
        for i in range(2):
            materialized_partitions = result.data["assetNodes"][i]["assetPartitionStatuses"][
                "materializedPartitions"
            ]
            assert len(materialized_partitions) == 0
            assert (
                len(
                    result.data["assetNodes"][i]["assetPartitionStatuses"][
                        "unmaterializedPartitions"
                    ]
                )
                == 0
            )
            assert (
                result.data["assetNodes"][i]["partitionKeysByDimension"][0]["partitionKeys"] == []
            )

        counts = counter.counts()
        assert counts.get("DagsterInstance.get_dynamic_partitions") == 1

    def test_dynamic_partition_keys_are_loaded_lazily_and_bounded(
        self, graphql_context: WorkspaceRequestContext
    ):
        graphql_context.instance.add_dynamic_partitions("foo", [f"key_{i}" for i in range(10)])
        all_keys = list(graphql_context.instance.get_dynamic_partitions("foo"))
        selector = infer_job_selector(graphql_context, "dynamic_partitioned_assets_job")

        # Selecting only the dimension name must not read any partition keys.
        counter = Counter()
        traced_counter.set(counter)
        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITION_DIMENSION_NAMES,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert [
            dimension["name"]
            for dimension in result.data["assetNodes"][0]["partitionKeysByDimension"]
        ] == ["default"]
        counts = counter.counts()
        assert counts.get("DagsterInstance.get_dynamic_partitions") is None
        assert counts.get("StorageMethods.get_paginated_dynamic_partitions") is None

        # A bounded request reads a single page rather than the whole set. A zero or omitted
        # startIdx still bounds the read -- both are falsy, so a truthiness guard would drop
        # the first page back onto the unbounded path.
        # Each case uses a distinct endIdx so the loader's per-(limit, cursor) cache does not
        # answer a later one from an earlier one's page.
        for start_idx, end_idx in [(2, 5), (0, 4), (None, 3), (-3, 2)]:
            expected = all_keys[max(start_idx or 0, 0) : end_idx]
            graphql_context.clear_loaders()
            counter = Counter()
            traced_counter.set(counter)
            variables = {"pipelineSelector": selector, "endIdx": end_idx}
            if start_idx is not None:
                variables["startIdx"] = start_idx
            result = execute_dagster_graphql(
                graphql_context, GET_DYNAMIC_PARTITIONS_BY_DIMENSION, variables=variables
            )
            assert result.data
            assert (
                result.data["assetNodes"][0]["partitionKeysByDimension"][0]["partitionKeys"]
                == expected
            )
            counts = counter.counts()
            assert counts.get("DagsterInstance.get_dynamic_partitions") is None
            assert counts.get("StorageMethods.get_paginated_dynamic_partitions") == 1

        # A degenerate window is answered without touching storage at all. A negative endIdx
        # matters most: it would otherwise reach the store as a negative SQL LIMIT, which
        # Postgres rejects and SQLite reads as "no limit" -- the full scan this all exists to stop.
        for start_idx, end_idx in [(0, 0), (5, 5), (10, 5), (0, -5), (-3, 0)]:
            graphql_context.clear_loaders()
            counter = Counter()
            traced_counter.set(counter)
            result = execute_dagster_graphql(
                graphql_context,
                GET_DYNAMIC_PARTITIONS_BY_DIMENSION,
                variables={
                    "pipelineSelector": selector,
                    "startIdx": start_idx,
                    "endIdx": end_idx,
                },
            )
            assert result.data
            assert (
                result.data["assetNodes"][0]["partitionKeysByDimension"][0]["partitionKeys"] == []
            )
            counts = counter.counts()
            assert counts.get("DagsterInstance.get_dynamic_partitions") is None
            assert counts.get("StorageMethods.get_paginated_dynamic_partitions") is None

        # An unbounded request still returns every key.
        graphql_context.clear_loaders()
        result = execute_dagster_graphql(
            graphql_context,
            GET_DYNAMIC_PARTITIONS_BY_DIMENSION,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert (
            result.data["assetNodes"][0]["partitionKeysByDimension"][0]["partitionKeys"] == all_keys
        )

    def test_dynamic_partitions_exists(self, graphql_context: WorkspaceRequestContext):
        partitions = ["foo", "bar", "baz"]
        graphql_context.instance.add_dynamic_partitions("foo", partitions)
        selector = infer_job_selector(graphql_context, "dynamic_partitioned_assets_job")

        def _get_materialized_partitions():
            return execute_dagster_graphql(
                graphql_context,
                GET_1D_ASSET_PARTITIONS,
                variables={"pipelineSelector": selector},
            )

        result = _get_materialized_partitions()
        assert set(
            result.data["assetNodes"][0]["partitionKeysByDimension"][0]["partitionKeys"]
        ) == set(partitions)
        materialized_partitions = result.data["assetNodes"][0]["assetPartitionStatuses"][
            "materializedPartitions"
        ]
        assert result.data["assetNodes"][0]["partitionDefinition"]["name"] == "foo"
        assert result.data["assetNodes"][1]["partitionDefinition"]["name"] == "foo"
        assert len(materialized_partitions) == 0
        assert (
            len(result.data["assetNodes"][0]["assetPartitionStatuses"]["unmaterializedPartitions"])
            == 3
        )
        assert set(
            result.data["assetNodes"][0]["assetPartitionStatuses"]["unmaterializedPartitions"]
        ) == set(partitions)

        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITION_STATS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"][0]["partitionStats"]["numMaterialized"] == 0
        assert result.data["assetNodes"][0]["partitionStats"]["numPartitions"] == 3

    def test_time_partitions(self, graphql_context: WorkspaceRequestContext):
        def _get_datetime_float(dt_str):
            return (
                datetime.datetime.strptime(dt_str, "%Y-%m-%d-%H:%M")
                .replace(tzinfo=datetime.timezone.utc)
                .timestamp()
            )

        # Test for hourly partitioned asset
        # First test that no partitions are materialized
        selector = infer_job_selector(graphql_context, "time_partitioned_assets_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_1D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]

        materialized_ranges = result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"]
        assert len(materialized_ranges) == 0

        time_0 = "2021-07-05-00:00"
        time_1 = "2021-07-05-01:00"
        time_2 = "2021-07-05-02:00"
        time_3 = "2021-07-05-03:00"

        # Test that when partition a is materialized that the materialized partitions are a
        _create_partitioned_run(
            graphql_context, "time_partitioned_assets_job", partition_key=time_0
        )

        graphql_context.clear_loaders()

        selector = infer_job_selector(graphql_context, "time_partitioned_assets_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_1D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        materialized_ranges = asset_node["assetPartitionStatuses"]["ranges"]

        assert len(materialized_ranges) == 1
        assert materialized_ranges[0]["startKey"] == time_0
        assert materialized_ranges[0]["endKey"] == time_0
        assert materialized_ranges[0]["startTime"] == _get_datetime_float(time_0)
        assert materialized_ranges[0]["endTime"] == _get_datetime_float(time_1)

        # Test that when partition 2021-07-05-02:00 is materialized that there are two materialized ranges
        time_2 = "2021-07-05-02:00"
        _create_partitioned_run(
            graphql_context, "time_partitioned_assets_job", partition_key=time_2
        )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_1D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        materialized_ranges = asset_node["assetPartitionStatuses"]["ranges"]

        assert len(materialized_ranges) == 2
        assert materialized_ranges[0]["startKey"] == time_0
        assert materialized_ranges[0]["endKey"] == time_0
        assert materialized_ranges[0]["startTime"] == _get_datetime_float(time_0)
        assert materialized_ranges[0]["endTime"] == _get_datetime_float(time_1)
        assert materialized_ranges[1]["startKey"] == time_2
        assert materialized_ranges[1]["endKey"] == time_2
        assert materialized_ranges[1]["startTime"] == _get_datetime_float(time_2)
        assert materialized_ranges[1]["endTime"] == _get_datetime_float(time_3)

        # Test that when partition 2021-07-05-01:00 is materialized that we have one range
        _create_partitioned_run(
            graphql_context, "time_partitioned_assets_job", partition_key=time_1
        )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_1D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]
        materialized_ranges = asset_node["assetPartitionStatuses"]["ranges"]

        assert len(materialized_ranges) == 1
        assert materialized_ranges[0]["startKey"] == time_0
        assert materialized_ranges[0]["endKey"] == time_2
        assert materialized_ranges[0]["startTime"] == _get_datetime_float(time_0)
        assert materialized_ranges[0]["endTime"] == _get_datetime_float(time_3)

    def test_time_partitions_overlapping_statuses(self, graphql_context: WorkspaceRequestContext):
        """Test that overlapping partition statuses (e.g., both MATERIALIZED and FAILED) are properly flattened.

        This test verifies that when a partition is both materialized and failed, the flattening
        logic correctly applies priority (MATERIALIZING > FAILED > MATERIALIZED) to return
        non-overlapping ranges.

        Without the flattening logic (the old build_time_partition_ranges_generic), this
        test would fail because overlapping ranges would be returned instead of properly
        prioritized non-overlapping ranges.
        """
        # First materialize partition "b", then fail it
        _create_partitioned_run(
            graphql_context, "fail_partition_materialization_job", partition_key="b"
        )

        # Now fail the same partition - it should now show as FAILED (higher priority)
        _create_partitioned_run(
            graphql_context,
            "fail_partition_materialization_job",
            partition_key="b",
            tags={"fail": "true"},
        )

        graphql_context.clear_loaders()

        # Query partition statuses
        selector = infer_job_selector(graphql_context, "fail_partition_materialization_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_1D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        asset_node = result.data["assetNodes"][0]

        # Should show as FAILED (higher priority than MATERIALIZED), not both
        # The old code without flattening logic would potentially show overlapping ranges
        failed_partitions = asset_node["assetPartitionStatuses"]["failedPartitions"]
        materialized_partitions = asset_node["assetPartitionStatuses"]["materializedPartitions"]

        assert "b" in failed_partitions
        assert "b" not in materialized_partitions  # Should not be in materialized since it failed

    def test_asset_observations(self, graphql_context: WorkspaceRequestContext):
        _create_run(graphql_context, "observation_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_OBSERVATIONS,
            variables={"assetKey": {"path": ["asset_yields_observation"]}},
        )

        assert result.data
        assert result.data["assetOrError"]
        observations = result.data["assetOrError"]["assetObservations"]

        assert observations
        assert len(observations) == 2
        assert observations[0]["runOrError"]["jobName"] == "observation_job"

        asset_key_path = observations[0]["assetKey"]["path"]
        assert asset_key_path
        assert asset_key_path == ["asset_yields_observation"]

        metadata = observations[0]["metadataEntries"]
        assert metadata
        assert metadata[0]["text"] == "BAR"

        assert observations[0]["label"] == "asset_yields_observation"

        assert observations[1]["metadataEntries"][0]["text"] == "FOO"

        result = execute_dagster_graphql(
            graphql_context,
            GET_LAST_ASSET_OBSERVATIONS,
            variables={"assetKey": {"path": ["asset_yields_observation"]}},
        )

        assert result.data
        assert result.data["assetOrError"]
        observations = result.data["assetOrError"]["assetObservations"]

        assert observations
        assert len(observations) == 1
        assert observations[0]["runOrError"]["jobName"] == "observation_job"

        asset_key_path = observations[0]["assetKey"]["path"]
        assert asset_key_path
        assert asset_key_path == ["asset_yields_observation"]

        metadata = observations[0]["metadataEntries"]
        assert metadata
        assert metadata[0]["text"] == "BAR"

        assert observations[0]["label"] == "asset_yields_observation"

    def test_asset_op(self, graphql_context: WorkspaceRequestContext, snapshot):
        _create_run(graphql_context, "two_assets_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_OP,
            variables={"assetKey": {"path": ["asset_two"]}},
        )

        assert result.data
        snapshot.assert_match(result.data)

    def test_op_assets(self, graphql_context: WorkspaceRequestContext, snapshot):
        _create_run(graphql_context, "two_assets_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_OP_ASSETS,
            variables={
                "repositorySelector": infer_repository_selector(graphql_context),
                "opName": "asset_two",
            },
        )

        assert result.data
        snapshot.assert_match(result.data)

    def test_latest_run_by_asset(self, graphql_context: WorkspaceRequestContext):
        def get_response_by_asset(response):
            return {stat["assetKey"]["path"][0]: stat for stat in response}

        # Confirm that when no runs are present, run returned is None
        FAKE_KEY = "<key does not exist>"
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_LATEST_RUN_STATS,
            variables={
                "assetKeys": [
                    {"path": "asset_1"},
                    {"path": "asset_2"},
                    {"path": "asset_3"},
                    # fake key should not cause error
                    {"path": FAKE_KEY},
                ]
            },
        )

        assert result.data
        assert result.data["assetsLatestInfo"]
        result = get_response_by_asset(result.data["assetsLatestInfo"])

        assert result["asset_1"]["latestRun"] is None
        assert result["asset_1"]["latestMaterialization"] is None
        assert result[FAKE_KEY]["latestRun"] is None

        # Test with 1 run on all assets
        first_run_id = _create_run(graphql_context, "failure_assets_job")

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_LATEST_RUN_STATS,
            variables={
                "assetKeys": [
                    {"path": "asset_1"},
                    {"path": "asset_2"},
                    {"path": "asset_3"},
                ]
            },
        )

        assert result.data
        assert result.data["assetsLatestInfo"]

        result = get_response_by_asset(result.data["assetsLatestInfo"])

        assert result["asset_1"]["latestRun"]["id"] == first_run_id
        assert result["asset_1"]["latestMaterialization"]["runId"] == first_run_id
        assert result["asset_2"]["latestRun"]["id"] == first_run_id
        assert result["asset_2"]["latestMaterialization"] is None
        assert result["asset_3"]["latestRun"]["id"] == first_run_id
        assert result["asset_3"]["latestMaterialization"] is None

        # Confirm that asset selection is respected
        run_id = _create_run(
            graphql_context,
            "failure_assets_job",
            asset_selection=[{"path": ["asset_3"]}],
        )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_LATEST_RUN_STATS,
            variables={
                "assetKeys": [
                    {"path": "asset_1"},
                    {"path": "asset_2"},
                    {"path": "asset_3"},
                ]
            },
        )

        assert result.data
        assert result.data["assetsLatestInfo"]
        result = get_response_by_asset(result.data["assetsLatestInfo"])
        assert result["asset_1"]["latestRun"]["id"] == first_run_id
        assert result["asset_2"]["latestRun"]["id"] == first_run_id
        assert result["asset_3"]["latestRun"]["id"] == run_id

    def test_get_run_materialization(self, graphql_context: WorkspaceRequestContext, snapshot):
        _create_run(graphql_context, "single_asset_job")
        result = execute_dagster_graphql(graphql_context, GET_RUN_MATERIALIZATIONS)
        assert result.data
        assert result.data["runsOrError"]
        assert result.data["runsOrError"]["results"]
        assert len(result.data["runsOrError"]["results"]) == 1
        assert len(result.data["runsOrError"]["results"][0]["assetMaterializations"]) == 1
        snapshot.assert_match(result.data)

    def test_get_materializations_from_step_stats(self, graphql_context: WorkspaceRequestContext):
        run_id = _create_run(graphql_context, "single_asset_job")
        result = execute_dagster_graphql(
            graphql_context, GET_MATERIALIZATIONS_FROM_STEP_STATS, {"runId": run_id}
        )
        assert result.data
        assert len(result.data["runOrError"]["stepStats"][0]["materializations"]) == 1

    def test_asset_selection_in_run(self, graphql_context: WorkspaceRequestContext):
        # Generate materializations for bar asset
        run_id = _create_run(graphql_context, "foo_job", asset_selection=[{"path": ["bar"]}])
        run = graphql_context.instance.get_run_by_id(run_id)
        assert run and run.is_finished
        assert run.status == DagsterRunStatus.SUCCESS
        assert run.asset_selection == {AssetKey("bar")}

    def test_execute_job_subset(self, graphql_context: WorkspaceRequestContext):
        # Assets foo and bar are upstream dependencies of asset foo_bar

        # Execute subselection with asset bar
        run_id = _create_run(graphql_context, "foo_job", asset_selection=[{"path": ["bar"]}])
        run = graphql_context.instance.get_run_by_id(run_id)
        assert run and run.is_finished
        events = _get_sorted_materialization_events(graphql_context, run_id)
        assert len(events) == 1
        assert events[0].get_dagster_event().asset_key == AssetKey("bar")

        # Execute subselection with assets foo and foo_bar
        run_id = _create_run(
            graphql_context,
            "foo_job",
            asset_selection=[{"path": ["foo"]}, {"path": ["foo_bar"]}],
        )
        run = graphql_context.instance.get_run_by_id(run_id)
        assert run and run.is_finished
        events = _get_sorted_materialization_events(graphql_context, run_id)
        assert len(events) == 2
        assert events[0].get_dagster_event().asset_key == AssetKey("foo")
        assert events[1].get_dagster_event().asset_key == AssetKey("foo_bar")

    def test_execute_dependent_subset(self, graphql_context: WorkspaceRequestContext):
        # Asset foo is upstream of baz but not directly connected

        # Generate materializations for all assets upstream of baz
        run_id = _create_run(
            graphql_context,
            "foo_job",
            asset_selection=[
                {"path": ["foo"]},
                {"path": ["bar"]},
                {"path": ["foo_bar"]},
            ],
        )
        run = graphql_context.instance.get_run_by_id(run_id)
        assert run and run.is_success

        # Generate materializations with subselection of foo and baz
        run_id = _create_run(
            graphql_context,
            "foo_job",
            asset_selection=[{"path": ["foo"]}, {"path": ["baz"]}],
        )
        run = graphql_context.instance.get_run_by_id(run_id)
        assert run and run.is_finished
        events = _get_sorted_materialization_events(graphql_context, run_id)
        assert len(events) == 2
        assert events[0].get_dagster_event().asset_key == AssetKey("baz")
        assert events[1].get_dagster_event().asset_key == AssetKey("foo")

    def test_execute_unconnected_subset(self, graphql_context: WorkspaceRequestContext):
        # Assets "foo" and "unconnected" are disconnected assets
        run_id = _create_run(
            graphql_context,
            "foo_job",
            asset_selection=[{"path": ["foo"]}, {"path": ["unconnected"]}],
        )
        run = graphql_context.instance.get_run_by_id(run_id)
        assert run and run.is_finished
        events = _get_sorted_materialization_events(graphql_context, run_id)
        assert len(events) == 2
        assert events[0].get_dagster_event().asset_key == AssetKey("foo")
        assert events[1].get_dagster_event().asset_key == AssetKey("unconnected")

    def test_reexecute_subset(self, graphql_context: WorkspaceRequestContext):
        run_id = _create_run(graphql_context, "foo_job", asset_selection=[{"path": ["bar"]}])
        run = graphql_context.instance.get_run_by_id(run_id)
        assert run and run.is_finished
        events = _get_sorted_materialization_events(graphql_context, run_id)
        assert len(events) == 1
        assert events[0].get_dagster_event().asset_key == AssetKey("bar")
        assert run.asset_selection == {AssetKey("bar")}

        selector = infer_job_selector(
            graphql_context, "foo_job", asset_selection=[{"path": ["bar"]}]
        )
        result = execute_dagster_graphql(
            graphql_context,
            LAUNCH_PIPELINE_REEXECUTION_MUTATION,
            variables={
                "executionParams": {
                    "selector": selector,
                    "mode": "default",
                    "executionMetadata": {"parentRunId": run_id, "rootRunId": run_id},
                },
            },
        )
        run_id = result.data["launchPipelineReexecution"]["run"]["runId"]
        poll_for_finished_run(graphql_context.instance, run_id)

        run = graphql_context.instance.get_run_by_id(run_id)
        assert run and run.is_finished
        events = _get_sorted_materialization_events(graphql_context, run_id)
        assert len(events) == 1
        assert events[0].get_dagster_event().asset_key == AssetKey("bar")
        assert run.asset_selection == {AssetKey("bar")}

    def test_named_groups(self, graphql_context: WorkspaceRequestContext):
        _create_run(graphql_context, "named_groups_job")
        selector = {
            "repositoryLocationName": main_repo_location_name(),
            "repositoryName": "test_repo",
        }

        result = execute_dagster_graphql(
            graphql_context,
            GET_REPO_ASSET_GROUPS,
            variables={
                "repositorySelector": selector,
            },
        )

        asset_groups_list = result.data["repositoryOrError"]["assetGroups"]
        # normalize for easy comparison
        asset_groups_dict = {
            group["groupName"]: sorted(".".join(key["path"]) for key in group["assetKeys"])
            for group in asset_groups_list
        }
        # The default group accumulates a lot of asset keys from other test data so we
        # compare it separately
        default_group_members = set(asset_groups_dict.pop("default"))

        expected_asset_groups = [
            ("group_1", ["grouped_asset_1", "grouped_asset_2"]),
            ("group_2", ["grouped_asset_4"]),
        ]
        assert sorted(asset_groups_dict.items()) == expected_asset_groups

        expected_default_group_members = {"ungrouped_asset_3", "ungrouped_asset_5"}
        assert (
            expected_default_group_members & default_group_members
        ) == expected_default_group_members

    def test_asset_owners(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_OWNERS,
            variables={"assetKeys": [{"path": ["asset_1"]}]},
        )

        assert result.data
        assert result.data["assetNodes"]
        assert len(result.data["assetNodes"]) == 1
        assert result.data["assetNodes"][0]["assetKey"] == {"path": ["asset_1"]}
        owners = result.data["assetNodes"][0]["owners"]
        assert len(owners) == 2
        assert owners[0]["email"] == "user@dagsterlabs.com"
        assert owners[1]["team"] == "team1"

    def test_typed_assets(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(graphql_context, "typed_assets")
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_TYPE,
            variables={
                "pipelineSelector": selector,
            },
        )
        sorted_asset_nodes = sorted(result.data["assetNodes"], key=lambda x: x["assetKey"]["path"])
        assert sorted_asset_nodes[0]["assetKey"] == {"path": ["int_asset"]}
        assert sorted_asset_nodes[0]["type"]["displayName"] == "Int"
        assert sorted_asset_nodes[1]["assetKey"] == {"path": ["str_asset"]}
        assert sorted_asset_nodes[1]["type"]["displayName"] == "String"
        assert sorted_asset_nodes[2]["assetKey"] == {"path": ["typed_asset"]}
        assert sorted_asset_nodes[2]["type"]["displayName"] == "Int"
        assert sorted_asset_nodes[3]["assetKey"] == {"path": ["untyped_asset"]}
        assert sorted_asset_nodes[3]["type"]["displayName"] == "Any"

    def test_batch_fetch_only_once(self, graphql_context: WorkspaceRequestContext):
        counter = Counter()
        traced_counter.set(counter)
        result = execute_dagster_graphql(
            graphql_context,
            BATCH_LOAD_ASSETS,
            variables={
                "assetKeys": [{"path": ["int_asset"]}, {"path": ["str_asset"]}],
            },
        )
        assert result.data
        counts = counter.counts()
        assert len(counts) == 1
        assert counts.get("DagsterInstance.get_asset_records") == 1

    def test_batch_empty_list(self, graphql_context: WorkspaceRequestContext):
        traced_counter.set(Counter())
        result = execute_dagster_graphql(
            graphql_context,
            BATCH_LOAD_ASSETS,
            variables={
                "assetKeys": [],
            },
        )
        assert result.data
        assert len(result.data["assetNodes"]) == 0

    def test_batch_null_keys(self, graphql_context: WorkspaceRequestContext):
        traced_counter.set(Counter())
        result = execute_dagster_graphql(
            graphql_context,
            BATCH_LOAD_ASSETS,
            variables={
                "assetKeys": None,
            },
        )
        assert result.data
        assert len(result.data["assetNodes"]) > 0

    def test_get_partitions_by_dimension(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITIONS_BY_DIMENSION,
            variables={
                "assetKeys": [{"path": ["multipartitions_1"]}],
            },
        )
        assert result.data
        dimensions = result.data["assetNodes"][0]["partitionKeysByDimension"]
        assert len(dimensions) == 2
        assert dimensions[0]["name"] == "ab"
        assert dimensions[0]["partitionKeys"] == ["a", "b", "c"]
        assert dimensions[1]["name"] == "date"
        assert dimensions[1]["partitionKeys"][0] == "2022-01-01"

        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITIONS_BY_DIMENSION,
            variables={
                "assetKeys": [{"path": ["multipartitions_1"]}],
                "startIdx": 2,
                "endIdx": 3,
            },
        )
        assert result.data
        dimensions = result.data["assetNodes"][0]["partitionKeysByDimension"]
        assert len(dimensions) == 2
        assert dimensions[0]["name"] == "ab"
        assert dimensions[0]["partitionKeys"] == ["a", "b", "c"]
        assert dimensions[1]["name"] == "date"
        assert len(dimensions[1]["partitionKeys"]) == 1
        assert dimensions[1]["partitionKeys"][0] == "2022-01-03"

        result = execute_dagster_graphql(
            graphql_context,
            GET_PARTITIONS_BY_DIMENSION,
            variables={
                "assetKeys": [{"path": ["upstream_time_partitioned_asset"]}],
                "startIdx": 2,
                "endIdx": 3,
            },
        )
        assert result.data
        dimensions = result.data["assetNodes"][0]["partitionKeysByDimension"]
        assert len(dimensions) == 1
        assert dimensions[0]["name"] == "default"
        assert len(dimensions[0]["partitionKeys"]) == 1
        assert dimensions[0]["partitionKeys"][0] == "2021-05-05-03:00"

    def test_multipartitions_get_materialization_status(
        self, graphql_context: WorkspaceRequestContext
    ):
        selector = infer_job_selector(graphql_context, "no_multipartitions_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        assert result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"] == []

    def test_multipartitions_get_status(self, graphql_context: WorkspaceRequestContext):
        def _get_date_float(dt_str):
            return (
                datetime.datetime.strptime(dt_str, "%Y-%m-%d")
                .replace(tzinfo=datetime.timezone.utc)
                .timestamp()
            )

        # Test that when unmaterialized, no materialized partitions are returned
        selector = infer_job_selector(graphql_context, "multipartitions_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        assert result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"] == []
        assert result.data["assetNodes"][1]["assetPartitionStatuses"]["ranges"] == []

        # Should generate three ranges:
        # 2022-01-01 has a and c materialized
        # 2022-01-03 has a and c materialized
        # 2022-01-04 has a materialized
        for partition_field in [
            ("2022-01-01", "a"),
            ("2022-01-01", "c"),
            ("2022-01-03", "a"),
            ("2022-01-03", "c"),
            ("2022-01-04", "a"),
        ]:
            _create_partitioned_run(
                graphql_context,
                "multipartitions_job",
                MultiPartitionKey({"date": partition_field[0], "ab": partition_field[1]}),
                asset_selection=[AssetKey("multipartitions_1")],
            )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        ranges = result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"]
        assert len(ranges) == 3
        # Both 2022-01-01 and 2022-01-03 should have a and c materialized
        for range_idx, date, end_date in [
            (0, "2022-01-01", "2022-01-02"),
            (1, "2022-01-03", "2022-01-04"),
        ]:
            assert ranges[range_idx]["primaryDimStartKey"] == date
            assert ranges[range_idx]["primaryDimEndKey"] == date
            assert ranges[range_idx]["primaryDimStartTime"] == _get_date_float(date)
            assert ranges[range_idx]["primaryDimEndTime"] == _get_date_float(end_date)
            assert len(ranges[range_idx]["secondaryDim"]["materializedPartitions"]) == 2
            assert set(ranges[range_idx]["secondaryDim"]["materializedPartitions"]) == set(
                ["a", "c"]
            )
            assert len(ranges[range_idx]["secondaryDim"]["failedPartitions"]) == 0
            assert len(ranges[range_idx]["secondaryDim"]["materializingPartitions"]) == 0

        # 2022-01-04 should only have a materialized
        assert ranges[2]["primaryDimStartKey"] == "2022-01-04"
        assert ranges[2]["primaryDimEndKey"] == "2022-01-04"
        assert len(ranges[2]["secondaryDim"]["materializedPartitions"]) == 1
        assert ranges[2]["secondaryDim"]["materializedPartitions"][0] == "a"
        # multipartitions_2 should have no materialized partitions
        assert result.data["assetNodes"][1]["assetPartitionStatuses"]["ranges"] == []

        # After materializing the below partitions, multipartitions_1 should have 2 ranges:
        # 2022-01-01...2022-01-03 has a...c materialized
        # 2022-01-04 has a...b materialized
        for partition_field in [
            ("2022-01-01", "b"),
            ("2022-01-03", "b"),
            ("2022-01-02", "a"),
            ("2022-01-02", "b"),
            ("2022-01-02", "c"),
            ("2022-01-04", "b"),
        ]:
            _create_partitioned_run(
                graphql_context,
                "multipartitions_job",
                MultiPartitionKey({"date": partition_field[0], "ab": partition_field[1]}),
                asset_selection=[AssetKey("multipartitions_1")],
            )
        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        ranges = result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"]
        assert len(ranges) == 2
        # 2022-01-01...2022-01-03 should have a...c materialized
        assert ranges[0]["primaryDimStartKey"] == "2022-01-01"
        assert ranges[0]["primaryDimEndKey"] == "2022-01-03"
        assert ranges[0]["primaryDimStartTime"] == _get_date_float("2022-01-01")
        assert ranges[0]["primaryDimEndTime"] == _get_date_float("2022-01-04")
        assert len(ranges[0]["secondaryDim"]["materializedPartitions"]) == 3
        assert set(ranges[0]["secondaryDim"]["materializedPartitions"]) == set(["a", "b", "c"])
        assert len(ranges[0]["secondaryDim"]["failedPartitions"]) == 0
        assert len(ranges[0]["secondaryDim"]["materializingPartitions"]) == 0
        # 2022-01-04 should have a...b materialized
        assert ranges[1]["primaryDimStartKey"] == "2022-01-04"
        assert ranges[1]["primaryDimEndKey"] == "2022-01-04"
        assert ranges[1]["primaryDimStartTime"] == _get_date_float("2022-01-04")
        assert ranges[1]["primaryDimEndTime"] == _get_date_float("2022-01-05")
        assert len(ranges[1]["secondaryDim"]["materializedPartitions"]) == 2
        assert set(ranges[1]["secondaryDim"]["materializedPartitions"]) == set(["a", "b"])
        assert len(ranges[1]["secondaryDim"]["failedPartitions"]) == 0
        assert len(ranges[1]["secondaryDim"]["materializingPartitions"]) == 0
        # multipartitions_2 should have no materialized partitions
        assert result.data["assetNodes"][1]["assetPartitionStatuses"]["ranges"] == []

    def test_multipartitions_get_failed_status(self, graphql_context: WorkspaceRequestContext):
        def _get_date_float(dt_str):
            return (
                datetime.datetime.strptime(dt_str, "%Y-%m-%d")
                .replace(tzinfo=datetime.timezone.utc)
                .timestamp()
            )

        # Test that when unmaterialized, no materialized partitions are returned
        selector = infer_job_selector(graphql_context, "multipartitions_fail_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        assert result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"] == []

        # Should generate three ranges:
        # 2022-01-01 has a and c failed
        # 2022-01-03 has a and c failed
        # 2022-01-04 has a failed
        for partition_field in [
            ("2022-01-01", "a"),
            ("2022-01-01", "c"),
            ("2022-01-03", "a"),
            ("2022-01-03", "c"),
            ("2022-01-04", "a"),
        ]:
            _create_partitioned_run(
                graphql_context,
                "multipartitions_fail_job",
                MultiPartitionKey({"date": partition_field[0], "ab": partition_field[1]}),
                tags={"fail": "true"},
            )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )

        assert result.data
        assert result.data["assetNodes"]
        ranges = result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"]
        assert len(ranges) == 3
        # Both 2022-01-01 and 2022-01-03 should have a and c failed
        for range_idx, date, end_date in [
            (0, "2022-01-01", "2022-01-02"),
            (1, "2022-01-03", "2022-01-04"),
        ]:
            assert ranges[range_idx]["primaryDimStartKey"] == date
            assert ranges[range_idx]["primaryDimEndKey"] == date
            assert ranges[range_idx]["primaryDimStartTime"] == _get_date_float(date)
            assert ranges[range_idx]["primaryDimEndTime"] == _get_date_float(end_date)
            assert len(ranges[range_idx]["secondaryDim"]["failedPartitions"]) == 2
            assert set(ranges[range_idx]["secondaryDim"]["failedPartitions"]) == set(["a", "c"])
            assert len(ranges[range_idx]["secondaryDim"]["materializingPartitions"]) == 0
            assert len(ranges[range_idx]["secondaryDim"]["materializedPartitions"]) == 0
        # 2022-01-04 should only have a failed
        assert ranges[2]["primaryDimStartKey"] == "2022-01-04"
        assert ranges[2]["primaryDimEndKey"] == "2022-01-04"
        assert len(ranges[2]["secondaryDim"]["failedPartitions"]) == 1
        assert ranges[2]["secondaryDim"]["failedPartitions"][0] == "a"

        # After failing the below partitions, should have 2 ranges:
        # 2022-01-01...2022-01-03 has a...c failed
        # 2022-01-04 has a...b failed
        for partition_field in [
            ("2022-01-01", "b"),
            ("2022-01-03", "b"),
            ("2022-01-02", "a"),
            ("2022-01-02", "b"),
            ("2022-01-02", "c"),
            ("2022-01-04", "b"),
        ]:
            _create_partitioned_run(
                graphql_context,
                "multipartitions_fail_job",
                MultiPartitionKey({"date": partition_field[0], "ab": partition_field[1]}),
                tags={"fail": "true"},
            )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        ranges = result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"]
        assert len(ranges) == 2
        # 2022-01-01...2022-01-03 should have a...c failed
        assert ranges[0]["primaryDimStartKey"] == "2022-01-01"
        assert ranges[0]["primaryDimEndKey"] == "2022-01-03"
        assert ranges[0]["primaryDimStartTime"] == _get_date_float("2022-01-01")
        assert ranges[0]["primaryDimEndTime"] == _get_date_float("2022-01-04")
        assert len(ranges[0]["secondaryDim"]["failedPartitions"]) == 3
        assert set(ranges[0]["secondaryDim"]["failedPartitions"]) == set(["a", "b", "c"])
        assert len(ranges[0]["secondaryDim"]["materializedPartitions"]) == 0

        # Materialize some failed partitions
        for partition_field in [
            ("2022-01-01", "b"),
            ("2022-01-02", "b"),
            ("2022-01-03", "b"),
        ]:
            _create_partitioned_run(
                graphql_context,
                "multipartitions_fail_job",
                MultiPartitionKey({"date": partition_field[0], "ab": partition_field[1]}),
            )

        graphql_context.clear_loaders()

        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        ranges = result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"]
        assert len(ranges) == 2
        assert ranges[0]["primaryDimStartKey"] == "2022-01-01"
        assert ranges[0]["primaryDimEndKey"] == "2022-01-03"
        assert ranges[0]["primaryDimStartTime"] == _get_date_float("2022-01-01")
        assert ranges[0]["primaryDimEndTime"] == _get_date_float("2022-01-04")
        assert set(ranges[0]["secondaryDim"]["failedPartitions"]) == set(["a", "c"])
        assert set(ranges[0]["secondaryDim"]["materializedPartitions"]) == set(["b"])

    def test_dynamic_dim_in_multipartitions_def_unmaterialized(
        self, graphql_context: WorkspaceRequestContext
    ):
        # Test that when unmaterialized, no materialized partitions are returned
        selector = infer_job_selector(graphql_context, "dynamic_in_multipartitions_success_job")
        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        assert result.data
        assert result.data["assetNodes"]
        assert result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"] == []

    def test_dynamic_dim_in_multipartitions_def_materialized(
        self, graphql_context: WorkspaceRequestContext
    ):
        selector = infer_job_selector(graphql_context, "dynamic_in_multipartitions_success_job")
        graphql_context.instance.add_dynamic_partitions("dynamic", ["1", "2", "3"])

        # static = a, dynamic = 1
        # succeeded in dynamic_in_multipartitions_success asset,
        # failed in dynamic_in_multipartitions_fail asset
        _create_partitioned_run(
            graphql_context,
            "dynamic_in_multipartitions_success_job",
            MultiPartitionKey({"dynamic": "1", "static": "a"}),
        )

        graphql_context.clear_loaders()

        counter = Counter()
        traced_counter.set(counter)
        result = execute_dagster_graphql(
            graphql_context,
            GET_2D_ASSET_PARTITIONS,
            variables={"pipelineSelector": selector},
        )
        counts = counter.counts()
        assert counts.get("DagsterInstance.get_dynamic_partitions") == 1

        assert result.data
        assert result.data["assetNodes"]

        assert result.data["assetNodes"][0]["partitionDefinition"] == {
            "dimensionTypes": [
                {"dynamicPartitionsDefinitionName": "dynamic", "name": "dynamic"},
                {"dynamicPartitionsDefinitionName": None, "name": "static"},
            ],
            "name": None,
        }

        # success asset contains 1 materialized range
        success_asset_result = result.data["assetNodes"][1]
        assert "dynamic_in_multipartitions_success" in success_asset_result["id"]
        ranges = success_asset_result["assetPartitionStatuses"]["ranges"]
        ranges = result.data["assetNodes"][1]["assetPartitionStatuses"]["ranges"]
        assert len(ranges) == 1
        assert ranges[0]["primaryDimStartKey"] == "1"
        assert ranges[0]["primaryDimEndKey"] == "1"
        assert len(ranges[0]["secondaryDim"]["failedPartitions"]) == 0
        assert len(ranges[0]["secondaryDim"]["materializedPartitions"]) == 1
        assert ranges[0]["secondaryDim"]["materializedPartitions"] == ["a"]

        # failed asset contains 1 failed range
        fail_asset_result = result.data["assetNodes"][0]
        assert "dynamic_in_multipartitions_fail" in fail_asset_result["id"]
        ranges = fail_asset_result["assetPartitionStatuses"]["ranges"]
        assert len(ranges) == 1
        assert ranges[0]["primaryDimStartKey"] == "1"
        assert ranges[0]["primaryDimEndKey"] == "1"
        assert len(ranges[0]["secondaryDim"]["failedPartitions"]) == 1
        assert ranges[0]["secondaryDim"]["failedPartitions"] == ["a"]
        assert len(ranges[0]["secondaryDim"]["materializedPartitions"]) == 0

    def test_freshness_info(self, graphql_context: WorkspaceRequestContext, snapshot):
        _create_run(graphql_context, "fresh_diamond_assets_job")
        result = execute_dagster_graphql(graphql_context, GET_FRESHNESS_INFO)

        assert result.data
        assert result.data["assetNodes"]

        snapshot.assert_match(result.data)

    def test_auto_materialize_policy(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(graphql_context, GET_AUTO_MATERIALIZE_POLICY)

        assert result.data
        assert result.data["assetNodes"]

        fresh_diamond_bottom = [
            a for a in result.data["assetNodes"] if a["id"] == "w.fresh_diamond_bottom"
        ]
        assert len(fresh_diamond_bottom) == 1
        assert fresh_diamond_bottom[0]["autoMaterializePolicy"]["policyType"] == "LAZY"

    def test_automation_condition(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(graphql_context, GET_AUTOMATION_CONDITION)

        assert result.data
        assert result.data["assetNodes"]

        automation_condition_asset = [
            a for a in result.data["assetNodes"] if a["id"] == "w.asset_with_automation_condition"
        ]
        assert len(automation_condition_asset) == 1
        condition = automation_condition_asset[0]["automationCondition"]
        assert condition["label"] == "eager"
        assert "(in_latest_time_window)" in condition["expandedLabel"]

        custom_automation_condition_asset = [
            a
            for a in result.data["assetNodes"]
            if a["id"] == "w.asset_with_custom_automation_condition"
        ]
        assert len(custom_automation_condition_asset) == 1
        condition = custom_automation_condition_asset[0]["automationCondition"]
        assert condition["label"] is None
        assert condition["expandedLabel"] == [
            "(some_custom_name)",
            "SINCE",
            "(handled)",
        ]

    def test_automation_condition_presence_only_is_lazy(
        self, graphql_context: WorkspaceRequestContext
    ):
        """A `{ __typename }`-only query must not build a snapshot or expanded label."""
        query = """
            query AssetNodeQuery {
                assetNodes {
                    id
                    automationCondition {
                        __typename
                    }
                }
            }
        """
        with (
            # patch where it's bound: asset_graph imports get_ac_snapshot by name
            mock.patch(
                "dagster_graphql.schema.asset_graph.get_ac_snapshot"
            ) as get_ac_snapshot_mock,
            mock.patch(
                "dagster_graphql.schema.automation_condition.get_expanded_label"
            ) as get_expanded_label_mock,
        ):
            result = execute_dagster_graphql(graphql_context, query)

        assert result.data
        automation_condition_asset = [
            a for a in result.data["assetNodes"] if a["id"] == "w.asset_with_automation_condition"
        ]
        assert len(automation_condition_asset) == 1
        assert automation_condition_asset[0]["automationCondition"]["__typename"] == (
            "AutomationCondition"
        )
        get_ac_snapshot_mock.assert_not_called()
        get_expanded_label_mock.assert_not_called()

    def test_tags(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_TAGS,
            variables={
                "assetKey": {"path": ["second_kinds_key"]},
            },
        )

        second_kinds_key = result.data["assetNodeOrError"]
        assert second_kinds_key["tags"] == [{"key": "dagster/kind/python", "value": ""}]

    def test_kinds(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_KINDS,
            variables={
                "assetKey": {"path": ["first_kinds_key"]},
            },
        )

        first_kinds_key = result.data["assetNodeOrError"]
        assert set(first_kinds_key["kinds"]) == {"python", "airflow"}

        result = execute_dagster_graphql(
            graphql_context,
            GET_KINDS,
            variables={
                "assetKey": {"path": ["second_kinds_key"]},
            },
        )

        second_kinds_key = result.data["assetNodeOrError"]
        assert set(second_kinds_key["kinds"]) == {"python"}

        result = execute_dagster_graphql(
            graphql_context,
            GET_KINDS,
            variables={
                "assetKey": {"path": ["third_kinds_key"]},
            },
        )

        third_kinds_key = result.data["assetNodeOrError"]
        assert set(third_kinds_key["kinds"]) == {"python"}

        result = execute_dagster_graphql(
            graphql_context,
            GET_KINDS,
            variables={
                "assetKey": {"path": ["fourth_kinds_key"]},
            },
        )

        fourth_kinds_key = result.data["assetNodeOrError"]
        assert set(fourth_kinds_key["kinds"]) == {"python"}

    def test_has_asset_checks(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(graphql_context, HAS_ASSET_CHECKS)

        assert result.data
        assert result.data["assetNodes"]

        for a in result.data["assetNodes"]:
            if a["assetKey"]["path"] in [
                ["asset_1"],
                ["one"],
                ["check_in_op_asset"],
                ["asset_3"],
                ["owned_asset"],
                ["partitioned_asset_for_checks"],
                ["unowned_asset"],
            ]:
                assert a["hasAssetChecks"] is True
            else:
                assert a["hasAssetChecks"] is False, f"Asset {a['assetKey']} has asset checks"

    def test_get_targeting_instigators(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_TARGETING_INSTIGATORS,
            variables={
                "assetKey": {"path": ["fresh_diamond_bottom"]},
            },
        )

        targeting_instigators = result.data["assetNodeOrError"]["targetingInstigators"]
        assert len(targeting_instigators) == 2
        assert set(
            targeting_instigator["name"] for targeting_instigator in targeting_instigators
        ) == {"my_auto_materialize_sensor", "every_asset_sensor"}

        result = execute_dagster_graphql(
            graphql_context,
            GET_TARGETING_INSTIGATORS,
            variables={
                "assetKey": {"path": ["upstream_dynamic_partitioned_asset"]},
            },
        )
        targeting_instigators = result.data["assetNodeOrError"]["targetingInstigators"]
        assert len(targeting_instigators) == 2

        assert set(
            targeting_instigator["name"] for targeting_instigator in targeting_instigators
        ) == {"dynamic_partition_requesting_sensor", "every_asset_sensor"}

        result = execute_dagster_graphql(
            graphql_context,
            GET_TARGETING_INSTIGATORS,
            variables={
                "assetKey": {"path": ["typed_asset"]},
            },
        )
        targeting_instigators = result.data["assetNodeOrError"]["targetingInstigators"]
        assert len(targeting_instigators) == 2

        assert set(
            targeting_instigator["name"] for targeting_instigator in targeting_instigators
        ) == {"asset_job_schedule", "every_asset_sensor"}

    def test_get_backfill_policy(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_BACKFILL_POLICY,
            variables={
                "assetKey": {"path": ["single_run_backfill_policy_asset"]},
            },
        )

        assert result.data["assetNodeOrError"]["assetKey"]["path"] == [
            "single_run_backfill_policy_asset"
        ]
        assert result.data["assetNodeOrError"]["backfillPolicy"]["policyType"] == "SINGLE_RUN"
        assert result.data["assetNodeOrError"]["backfillPolicy"]["maxPartitionsPerRun"] is None
        assert (
            result.data["assetNodeOrError"]["backfillPolicy"]["description"]
            == "Backfills all partitions in a single run"
        )

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_BACKFILL_POLICY,
            variables={
                "assetKey": {"path": ["multi_run_backfill_policy_asset"]},
            },
        )

        assert result.data["assetNodeOrError"]["assetKey"]["path"] == [
            "multi_run_backfill_policy_asset"
        ]
        assert result.data["assetNodeOrError"]["backfillPolicy"]["policyType"] == "MULTI_RUN"
        assert result.data["assetNodeOrError"]["backfillPolicy"]["maxPartitionsPerRun"] == 10
        assert (
            result.data["assetNodeOrError"]["backfillPolicy"]["description"]
            == "Backfills in multiple runs, with a maximum of 10 partitions per run"
        )

    def test_get_op_tags(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_OP_TAGS,
            variables={"assetKey": {"path": ["asset_with_op_tags"]}},
        )

        assert not result.errors
        assert result.data
        assert result.data["assetNodeOrError"]["assetKey"]["path"] == ["asset_with_op_tags"]
        op_tags = {tag["key"]: tag["value"] for tag in result.data["assetNodeOrError"]["opTags"]}
        assert op_tags == {"foo": "bar", "baz": "qux", "dagster/kind/python": ""}

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_OP_TAGS,
            variables={"assetKey": {"path": ["single_run_backfill_policy_asset"]}},
        )
        assert not result.errors
        assert result.data["assetNodeOrError"]["opTags"] == []

    def test_get_partition_mapping(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_DEPENDENCIES_PARTITION_MAPPING,
            variables={
                "assetKey": {"path": ["downstream_time_partitioned_asset"]},
            },
        )

        assert result.data["assetNodeOrError"]["assetKey"]["path"] == [
            "downstream_time_partitioned_asset"
        ]
        dependencies = result.data["assetNodeOrError"]["dependencies"]
        assert len(dependencies) == 1
        assert dependencies[0]["asset"]["assetKey"]["path"] == ["upstream_time_partitioned_asset"]
        assert dependencies[0]["partitionMapping"]["className"] == "TimeWindowPartitionMapping"
        assert (
            dependencies[0]["partitionMapping"]["description"]
            == "Maps a downstream partition to any upstream partition with an overlapping time window."
        )

    def test_asset_event_sort_key(self, graphql_context: WorkspaceRequestContext):
        """Tests that the asset event sort key is correct, and based on the latest event for an asset."""
        storage = graphql_context.instance.event_log_storage

        event_type_to_event_specific_data_mapping = {
            DagsterEventType.ASSET_MATERIALIZATION.value: lambda asset_key: StepMaterializationData(
                AssetMaterialization(asset_key=asset_key)
            ),
            DagsterEventType.ASSET_MATERIALIZATION_PLANNED.value: lambda asset_key: (
                AssetMaterializationPlannedData(asset_key=asset_key)
            ),
            DagsterEventType.ASSET_OBSERVATION.value: lambda asset_key: AssetObservationData(
                AssetObservation(asset_key=asset_key)
            ),
            DagsterEventType.ASSET_FAILED_TO_MATERIALIZE.value: lambda asset_key: (
                AssetFailedToMaterializeData(
                    AssetMaterializationFailure(
                        asset_key=asset_key,
                        failure_type=AssetMaterializationFailureType.FAILED,
                        reason=AssetMaterializationFailureReason.FAILED_TO_MATERIALIZE,
                    )
                )
            ),
        }

        asset_prefix = "grouping_prefix"
        asset_keys_to_event_type = {
            AssetKey([asset_prefix, "asset_with_prefix_1"]): DagsterEventType.ASSET_MATERIALIZATION,
            AssetKey(
                [asset_prefix, "asset_with_prefix_2"]
            ): DagsterEventType.ASSET_MATERIALIZATION_PLANNED,
            AssetKey([asset_prefix, "asset_with_prefix_3"]): DagsterEventType.ASSET_OBSERVATION,
            AssetKey([asset_prefix, "asset_with_prefix_4"]): DagsterEventType.ASSET_MATERIALIZATION,
            AssetKey(
                [asset_prefix, "asset_with_prefix_5"]
            ): DagsterEventType.ASSET_FAILED_TO_MATERIALIZE,
        }

        test_run_id = make_new_run_id()

        for i, (asset_key, event_type) in enumerate(asset_keys_to_event_type.items()):
            storage.store_event(
                EventLogEntry(
                    error_info=None,
                    user_message="",
                    level="debug",
                    run_id=test_run_id,
                    timestamp=float(i),
                    dagster_event=DagsterEvent(
                        event_type.value,
                        "nonce",
                        event_specific_data=event_type_to_event_specific_data_mapping[
                            event_type.value
                        ](asset_key),
                    ),
                )
            )

        expected_order: dict[AssetKey, str | None] = {}

        for asset_key, event_type in asset_keys_to_event_type.items():
            event_records = storage.get_event_records(
                event_records_filter=EventRecordsFilter(event_type=event_type, asset_key=asset_key),
                limit=1,
            )
            if len(event_records) > 0:
                expected_order[asset_key] = str(event_records[0].storage_id)
            else:
                expected_order[asset_key] = None

        if not storage.asset_records_have_last_planned_and_failed_materializations:
            for asset_key, event_type in asset_keys_to_event_type.items():
                if event_type != DagsterEventType.ASSET_MATERIALIZATION:
                    expected_order[asset_key] = None

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_SORT_KEY,
            variables={
                "prefix": [asset_prefix],
            },
        )
        assert result

        for list_item in result.data["assetsOrError"]["nodes"]:
            asset_key = AssetKey.from_graphql_input(list_item["key"])
            assert asset_key in expected_order.keys()
            assert list_item["latestEventSortKey"] == expected_order[asset_key]


# This is factored out of TestAssetAwareEventLog because there is a separate implementation for plus
# graphql tests.
class TestAssetWipe(ExecutingGraphQLContextTestMatrix):
    def test_asset_wipe(self, graphql_context: WorkspaceRequestContext):
        # run to create materialization
        _create_partitioned_run(graphql_context, "integers_asset_job", "0")

        asset_keys = graphql_context.instance.all_asset_keys()
        assert AssetKey("integers_asset") in asset_keys

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION_WITH_PARTITION,
            variables={"assetKey": {"path": ["integers_asset"]}},
        )

        mat = result.data["assetOrError"]["assetMaterializations"][0]
        assert mat["partition"] == "0"

        # wipe
        result = execute_dagster_graphql(
            graphql_context,
            WIPE_ASSETS,
            variables={"assetPartitionRanges": [{"assetKey": {"path": ["integers_asset"]}}]},
        )

        assert result.data
        assert result.data["wipeAssets"]
        assert result.data["wipeAssets"]["__typename"] == "AssetWipeSuccess"
        assert result.data["wipeAssets"]["assetPartitionRanges"][0]["assetKey"]["path"] == [
            "integers_asset"
        ]
        assert result.data["wipeAssets"]["assetPartitionRanges"][0]["partitionRange"] is None

        asset_keys = graphql_context.instance.all_asset_keys()
        assert AssetKey("integers_asset") not in asset_keys

        # run again to create another materialization
        _create_partitioned_run(graphql_context, "integers_asset_job", "0")

        asset_keys = graphql_context.instance.all_asset_keys()
        assert AssetKey("integers_asset") in asset_keys

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_MATERIALIZATION_WITH_PARTITION,
            variables={"assetKey": {"path": ["integers_asset"]}},
        )

        mat = result.data["assetOrError"]["assetMaterializations"][0]
        assert mat["partition"] == "0"

        # wipe with range
        result = execute_dagster_graphql(
            graphql_context,
            WIPE_ASSETS,
            variables={
                "assetPartitionRanges": [
                    {
                        "assetKey": {"path": ["integers_asset"]},
                        "partitions": {"range": {"start": "0", "end": "0"}},
                    }
                ]
            },
        )

        assert result.data
        assert result.data["wipeAssets"]
        assert result.data["wipeAssets"]["__typename"] == "UnsupportedOperationError"
        assert "Partitioned asset wipe is not supported yet" in result.data["wipeAssets"]["message"]

        # wipe for non-existant asset
        result = execute_dagster_graphql(
            graphql_context,
            WIPE_ASSETS,
            variables={
                "assetPartitionRanges": [
                    {
                        "assetKey": {"path": ["does_not_exist"]},
                        "partitions": {"range": {"start": "0", "end": "0"}},
                    }
                ]
            },
        )

        assert result.data
        assert result.data["wipeAssets"]
        assert result.data["wipeAssets"]["__typename"] == "AssetNotFoundError"
        assert 'Asset key ["does_not_exist"] not found' in result.data["wipeAssets"]["message"]


class TestAssetWipeReadOnly(ReadonlyGraphQLContextTestMatrix):
    def test_asset_wipe_read_only(self, graphql_context: WorkspaceRequestContext):
        """Test that asset wipe fails in read-only context."""
        # First create a materialization
        define_asset_job("integers_asset_job", [integers_asset]).resolve(
            asset_graph=AssetGraph.from_assets([integers_asset])
        ).execute_in_process(
            partition_key="0",
            instance=graphql_context.instance,
        )

        asset_keys = graphql_context.instance.all_asset_keys()
        assert AssetKey("integers_asset") in asset_keys

        # Attempt to wipe should fail
        result = execute_dagster_graphql(
            graphql_context,
            WIPE_ASSETS,
            variables={"assetPartitionRanges": [{"assetKey": {"path": ["integers_asset"]}}]},
        )

        assert result.data
        assert result.data["wipeAssets"]
        assert result.data["wipeAssets"]["__typename"] == "UnauthorizedError"

    def test_asset_wipe_per_code_location_permissions(
        self, graphql_context: WorkspaceRequestContext
    ):
        """Test that asset wipe works when there are permissions in one code location but not others."""
        location_name = main_repo_location_name()

        # Create a context with permissions in one location
        with define_out_of_process_context(
            os.path.join(os.path.dirname(__file__), "repo.py"),
            "test_repo",
            graphql_context.instance,
            read_only=True,
            read_only_locations={location_name: False},  # not read-only in this specific location
        ) as read_only_context:
            assert read_only_context.read_only

            # Should succeed for assets in the location with permissions
            result = execute_dagster_graphql(
                read_only_context,
                WIPE_ASSETS,
                variables={"assetPartitionRanges": [{"assetKey": {"path": ["integers_asset"]}}]},
            )

            assert result.data
            assert result.data["wipeAssets"]
            assert result.data["wipeAssets"]["__typename"] == "AssetWipeSuccess"

            # Should fail for assets not in any location
            result = execute_dagster_graphql(
                read_only_context,
                WIPE_ASSETS,
                variables={"assetPartitionRanges": [{"assetKey": {"path": ["doesnotexist"]}}]},
            )

            assert result.data
            assert result.data["wipeAssets"]
            assert result.data["wipeAssets"]["__typename"] == "UnauthorizedError"

        # unauthorized for assets in a different location
        with define_out_of_process_context(
            os.path.join(os.path.dirname(__file__), "repo.py"),
            "test_repo",
            graphql_context.instance,
            read_only=True,
            read_only_locations={"other_location_name": False},
        ) as read_only_context:
            assert read_only_context.read_only
            result = execute_dagster_graphql(
                read_only_context,
                WIPE_ASSETS,
                variables={"assetPartitionRanges": [{"assetKey": {"path": ["integers_asset"]}}]},
            )
            assert result.data
            assert result.data["wipeAssets"]
            assert result.data["wipeAssets"]["__typename"] == "UnauthorizedError"


class TestAssetEventsReadOnly(ReadonlyGraphQLContextTestMatrix):
    def test_report_runless_asset_events_permissions(
        self,
        graphql_context: WorkspaceRequestContext,
    ):
        assert graphql_context.instance.all_asset_keys() == []

        result = execute_dagster_graphql(
            graphql_context,
            REPORT_RUNLESS_ASSET_EVENTS,
            variables={
                "eventParams": {
                    "eventType": DagsterEventType.ASSET_MATERIALIZATION,
                    "assetKey": {"path": ["asset_one"]},
                }
            },
        )

        assert result.data
        assert result.data["reportRunlessAssetEvents"]
        assert result.data["reportRunlessAssetEvents"]["__typename"] == "UnauthorizedError"

        event_records = graphql_context.instance.fetch_materializations(
            AssetKey("asset_one"), limit=1
        ).records
        assert len(event_records) == 0

    def test_report_runless_asset_events_per_code_location_permissions(
        self,
        graphql_context: WorkspaceRequestContext,
    ):
        """Test that asset events can be reported when there are permissions in one code location but not others."""
        location_name = main_repo_location_name()

        # First verify that with no permissions, the operation fails
        assert graphql_context.instance.all_asset_keys() == []

        result = execute_dagster_graphql(
            graphql_context,
            REPORT_RUNLESS_ASSET_EVENTS,
            variables={
                "eventParams": {
                    "eventType": DagsterEventType.ASSET_MATERIALIZATION,
                    "assetKey": {"path": ["asset_one"]},
                }
            },
        )

        assert result.data
        assert result.data["reportRunlessAssetEvents"]
        assert result.data["reportRunlessAssetEvents"]["__typename"] == "UnauthorizedError"

        # Now test with permissions in one location
        with define_out_of_process_context(
            os.path.join(os.path.dirname(__file__), "repo.py"),
            "test_repo",
            graphql_context.instance,
            read_only=True,
            read_only_locations={location_name: False},  # not read-only in this specific location
        ) as read_only_context:
            assert read_only_context.read_only

            # Should succeed for assets in the location with permissions
            result = execute_dagster_graphql(
                read_only_context,
                REPORT_RUNLESS_ASSET_EVENTS,
                variables={
                    "eventParams": {
                        "eventType": DagsterEventType.ASSET_MATERIALIZATION,
                        "assetKey": {"path": ["asset_one"]},
                    }
                },
            )

            assert result.data
            assert result.data["reportRunlessAssetEvents"]
            assert (
                result.data["reportRunlessAssetEvents"]["__typename"]
                == "ReportRunlessAssetEventsSuccess"
            )

            # Should fail for assets not in any location
            result = execute_dagster_graphql(
                read_only_context,
                REPORT_RUNLESS_ASSET_EVENTS,
                variables={
                    "eventParams": {
                        "eventType": DagsterEventType.ASSET_MATERIALIZATION,
                        "assetKey": {"path": ["doesnot", "exist"]},
                    }
                },
            )

            assert result.data
            assert result.data["reportRunlessAssetEvents"]
            assert result.data["reportRunlessAssetEvents"]["__typename"] == "UnauthorizedError"

            # Verify the materialization was created for the allowed asset
            event_records = read_only_context.instance.fetch_materializations(
                AssetKey("asset_one"), limit=1
            ).records
            assert len(event_records) == 1

        # unauthorized for assets in a different location
        with define_out_of_process_context(
            os.path.join(os.path.dirname(__file__), "repo.py"),
            "test_repo",
            graphql_context.instance,
            read_only=True,
            read_only_locations={"other_location_name": False},
        ) as read_only_context:
            assert read_only_context.read_only
            result = execute_dagster_graphql(
                read_only_context,
                REPORT_RUNLESS_ASSET_EVENTS,
                variables={
                    "eventParams": {
                        "eventType": DagsterEventType.ASSET_MATERIALIZATION,
                        "assetKey": {"path": ["asset_one"]},
                    }
                },
            )
            assert result.data
            assert result.data["reportRunlessAssetEvents"]
            assert result.data["reportRunlessAssetEvents"]["__typename"] == "UnauthorizedError"


class TestPersistentInstanceAssetInProgress(ExecutingGraphQLContextTestMatrix):
    def test_asset_in_progress_before_materialization(
        self, graphql_context: WorkspaceRequestContext
    ):
        """While a run has started, assets that haven't been materialized yet by that run
        return that run as in-progress.
        """
        selector = infer_job_selector(graphql_context, "hanging_job")
        with safe_tempfile_path() as path:
            result = execute_dagster_graphql(
                graphql_context,
                LAUNCH_PIPELINE_EXECUTION_MUTATION,
                variables={
                    "executionParams": {
                        "selector": selector,
                        "mode": "default",
                        "runConfigData": {
                            "resources": {"hanging_asset_resource": {"config": {"file": path}}}
                        },
                    }
                },
            )
            assert not result.errors
            assert result.data
            run_id = result.data["launchPipelineExecution"]["run"]["runId"]

            # ensure the execution has happened
            while not os.path.exists(path):
                time.sleep(0.1)
            result = execute_dagster_graphql(
                graphql_context,
                GET_ASSET_IN_PROGRESS_RUNS,
                variables={
                    "assetKeys": [
                        {"path": "first_asset"},
                        {"path": "hanging_asset"},
                        {"path": "never_runs_asset"},
                    ]
                },
            )
            graphql_context.instance.run_launcher.terminate(run_id)
            assert result.data
            assert result.data["assetsLatestInfo"]
            assets_live_info = result.data["assetsLatestInfo"]
            assets_live_info = sorted(assets_live_info, key=lambda res: res["assetKey"]["path"])
            assert len(assets_live_info) == 3
            assert assets_live_info[0]["assetKey"]["path"] == ["first_asset"]
            assert assets_live_info[0]["latestMaterialization"]["runId"] == run_id
            assert assets_live_info[0]["unstartedRunIds"] == []
            assert assets_live_info[0]["inProgressRunIds"] == []
            assert assets_live_info[1]["assetKey"]["path"] == ["hanging_asset"]
            assert assets_live_info[1]["latestMaterialization"] is None
            assert assets_live_info[1]["unstartedRunIds"] == []
            assert assets_live_info[1]["inProgressRunIds"] == [run_id]

            assert assets_live_info[2]["assetKey"]["path"] == ["never_runs_asset"]
            assert assets_live_info[2]["latestMaterialization"] is None
            assert assets_live_info[2]["unstartedRunIds"] == []
            assert assets_live_info[2]["inProgressRunIds"] == [run_id]

    def test_asset_in_progress_already_materialized(self, graphql_context: WorkspaceRequestContext):
        """Once a run has materialized the asset, even though the run is in progress, it is not
        returned as an in-progress run for that asset.
        """
        selector = infer_job_selector(graphql_context, "output_then_hang_job")

        with safe_tempfile_path() as path:
            result = execute_dagster_graphql(
                graphql_context,
                LAUNCH_PIPELINE_EXECUTION_MUTATION,
                variables={
                    "executionParams": {
                        "selector": selector,
                        "mode": "default",
                        "runConfigData": {
                            "resources": {"hanging_asset_resource": {"config": {"file": path}}}
                        },
                    }
                },
            )

            assert not result.errors
            assert result.data

            run_id = result.data["launchPipelineExecution"]["run"]["runId"]

            # ensure the execution has happened
            while not os.path.exists(path):
                time.sleep(0.1)

            result = execute_dagster_graphql(
                graphql_context,
                GET_ASSET_IN_PROGRESS_RUNS,
                variables={
                    "assetKeys": [
                        {"path": "output_then_hang_asset"},
                    ]
                },
            )
            graphql_context.instance.run_launcher.terminate(run_id)

            assert result.data
            assert result.data["assetsLatestInfo"]

            assets_live_info = result.data["assetsLatestInfo"]

            assets_live_info = sorted(assets_live_info, key=lambda res: res["assetKey"]["path"])
            assert len(assets_live_info) == 1

            assert assets_live_info[0]["assetKey"]["path"] == ["output_then_hang_asset"]
            assert assets_live_info[0]["latestMaterialization"] is not None
            assert assets_live_info[0]["unstartedRunIds"] == []
            assert assets_live_info[0]["inProgressRunIds"] == []

    def test_asset_unstarted_after_materialization(self, graphql_context: WorkspaceRequestContext):
        """If two runs are both queued and the first one is materialized, the second one is
        still considered 'unstarted' since it was the most recently created one.
        """
        selector = pipeline_selector_from_graphql(
            infer_job_selector(graphql_context, "hanging_job")
        )

        # Create two enqueued runs
        code_location = graphql_context.get_code_location(main_repo_location_name())
        repository = code_location.get_repository("test_repo")
        job = repository.get_full_job("hanging_job")

        queued_runs = []

        with safe_tempfile_path() as path:
            run_config = {"resources": {"hanging_asset_resource": {"config": {"file": path}}}}

            execution_params: ExecutionParams = ExecutionParams(
                selector=selector,
                run_config=run_config,
                mode="default",
                execution_metadata=create_execution_metadata(
                    {},
                ),
                step_keys=None,
            )

            queued_runs.extend(
                create_valid_pipeline_run(graphql_context, job, execution_params) for i in range(2)
            )

            in_progress_run_id = queued_runs[0].run_id
            unstarted_run_id = queued_runs[1].run_id

            # Launch the first run, second run is still unstarted
            graphql_context.instance.submit_run(
                in_progress_run_id,
                workspace=graphql_context,
            )

            # ensure the execution has happened
            while not os.path.exists(path):
                time.sleep(0.1)

            result = execute_dagster_graphql(
                graphql_context,
                GET_ASSET_IN_PROGRESS_RUNS,
                variables={
                    "assetKeys": [
                        {"path": "first_asset"},
                        {"path": "hanging_asset"},
                        {"path": "never_runs_asset"},
                    ]
                },
            )
            graphql_context.instance.run_launcher.terminate(in_progress_run_id)

            assert result.data
            assert result.data["assetsLatestInfo"]

            assets_live_info = result.data["assetsLatestInfo"]

            assets_live_info = sorted(assets_live_info, key=lambda res: res["assetKey"]["path"])
            assert len(assets_live_info) == 3

            # Second run is shown as unstarted since it is the most recently creatd run (the
            # in progress run is not returned in inProgressRunIds since it is not the most
            # recently created run)
            assert assets_live_info[0]["assetKey"]["path"] == ["first_asset"]
            assert assets_live_info[0]["latestMaterialization"]["runId"] == in_progress_run_id
            assert assets_live_info[0]["unstartedRunIds"] == [unstarted_run_id]
            assert assets_live_info[0]["inProgressRunIds"] == []

            assert assets_live_info[1]["assetKey"]["path"] == ["hanging_asset"]
            assert assets_live_info[1]["latestMaterialization"] is None
            assert assets_live_info[1]["unstartedRunIds"] == [unstarted_run_id]
            assert assets_live_info[1]["inProgressRunIds"] == []

            assert assets_live_info[2]["assetKey"]["path"] == ["never_runs_asset"]
            assert assets_live_info[2]["latestMaterialization"] is None
            assert assets_live_info[2]["unstartedRunIds"] == [unstarted_run_id]
            assert assets_live_info[2]["inProgressRunIds"] == []

    def test_graph_asset_in_progress(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(graphql_context, "hanging_graph_asset_job")

        with safe_tempfile_path() as path:
            result = execute_dagster_graphql(
                graphql_context,
                LAUNCH_PIPELINE_EXECUTION_MUTATION,
                variables={
                    "executionParams": {
                        "selector": selector,
                        "mode": "default",
                        "runConfigData": {
                            "resources": {"hanging_asset_resource": {"config": {"file": path}}}
                        },
                    }
                },
            )

            assert not result.errors
            assert result.data

            run_id = result.data["launchPipelineExecution"]["run"]["runId"]

            # ensure the execution has happened
            while not os.path.exists(path):
                time.sleep(0.1)

            result = execute_dagster_graphql(
                graphql_context,
                GET_ASSET_IN_PROGRESS_RUNS,
                variables={
                    "assetKeys": [
                        {"path": "hanging_graph"},
                        {"path": "downstream_asset"},
                    ]
                },
            )
            graphql_context.instance.run_launcher.terminate(run_id)

            assert result.data
            assert result.data["assetsLatestInfo"]

            assets_live_info = result.data["assetsLatestInfo"]

            assets_live_info = sorted(assets_live_info, key=lambda res: res["assetKey"]["path"])
            assert len(assets_live_info) == 2

            assert assets_live_info[1]["assetKey"]["path"] == ["hanging_graph"]
            assert assets_live_info[1]["latestMaterialization"] is None
            assert assets_live_info[1]["unstartedRunIds"] == []
            assert assets_live_info[1]["inProgressRunIds"] == [run_id]

            assert assets_live_info[0]["assetKey"]["path"] == ["downstream_asset"]
            assert assets_live_info[0]["latestMaterialization"] is None
            assert assets_live_info[0]["unstartedRunIds"] == []
            assert assets_live_info[0]["inProgressRunIds"] == [run_id]

    def test_partitioned_asset_in_progress(self, graphql_context: WorkspaceRequestContext):
        selector = infer_job_selector(graphql_context, "hanging_partition_asset_job")

        with safe_tempfile_path() as path:
            result = execute_dagster_graphql(
                graphql_context,
                LAUNCH_PIPELINE_EXECUTION_MUTATION,
                variables={
                    "executionParams": {
                        "selector": selector,
                        "mode": "default",
                        "runConfigData": {
                            "resources": {"hanging_asset_resource": {"config": {"file": path}}}
                        },
                        "executionMetadata": {"tags": [{"key": "dagster/partition", "value": "a"}]},
                    }
                },
            )

            assert not result.errors
            assert result.data

            run_id = result.data["launchPipelineExecution"]["run"]["runId"]

            # ensure the execution has happened
            while not os.path.exists(path):
                time.sleep(0.1)

            stats_result = execute_dagster_graphql(
                graphql_context,
                GET_PARTITION_STATS,
                variables={"pipelineSelector": selector},
            )

            partitions_result = execute_dagster_graphql(
                graphql_context,
                GET_1D_ASSET_PARTITIONS,
                variables={"pipelineSelector": selector},
            )

            graphql_context.instance.run_launcher.terminate(run_id)

            assert stats_result.data
            assert stats_result.data["assetNodes"]
            assert len(stats_result.data["assetNodes"]) == 1
            assert stats_result.data["assetNodes"][0]["partitionStats"]["numPartitions"] == 4
            assert stats_result.data["assetNodes"][0]["partitionStats"]["numMaterialized"] == 0
            assert stats_result.data["assetNodes"][0]["partitionStats"]["numFailed"] == 0
            assert stats_result.data["assetNodes"][0]["partitionStats"]["numMaterializing"] == 1

            assert partitions_result.data
            assert partitions_result.data["assetNodes"]

            assert (
                len(
                    partitions_result.data["assetNodes"][0]["assetPartitionStatuses"][
                        "materializedPartitions"
                    ]
                )
                == 0
            )
            assert (
                len(
                    partitions_result.data["assetNodes"][0]["assetPartitionStatuses"][
                        "failedPartitions"
                    ]
                )
                == 0
            )
            assert (
                len(
                    partitions_result.data["assetNodes"][0]["assetPartitionStatuses"][
                        "unmaterializedPartitions"
                    ]
                )
                == 4
            )
            assert (
                len(
                    partitions_result.data["assetNodes"][0]["assetPartitionStatuses"][
                        "materializingPartitions"
                    ]
                )
                == 1
            )


class TestCrossRepoAssetDependedBy(AllRepositoryGraphQLContextTestMatrix):
    def test_cross_repo_derived_asset_dependencies(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            CROSS_REPO_ASSET_GRAPH,
        )
        asset_nodes = result.data["assetNodes"]
        derived_asset = next(node for node in asset_nodes if node["id"] == "w.derived_asset")
        dependent_asset_keys = [
            {"path": ["downstream_asset1"]},
            {"path": ["downstream_asset2"]},
        ]

        result_dependent_keys = sorted(
            derived_asset["dependedByKeys"], key=lambda node: node.get("path")[0]
        )
        assert result_dependent_keys == dependent_asset_keys

    def test_cross_repo_source_asset_dependencies(self, graphql_context: WorkspaceRequestContext):
        result = execute_dagster_graphql(
            graphql_context,
            CROSS_REPO_ASSET_GRAPH,
        )
        asset_nodes = result.data["assetNodes"]
        always_source_asset = next(
            node for node in asset_nodes if "always_source_asset" in node["id"]
        )
        dependent_asset_keys = [
            {"path": ["downstream_asset1"]},
            {"path": ["downstream_asset2"]},
        ]

        result_dependent_keys = sorted(
            always_source_asset["dependedByKeys"], key=lambda node: node.get("path")[0]
        )
        assert result_dependent_keys == dependent_asset_keys

    def test_cross_repo_observable_source_asset(self, graphql_context: WorkspaceRequestContext):
        """Ensure that when retrieving an asset that is observable in one repo and not in another,
        we correctly represent it as observable when retrieving information about the asset key in
        general.
        """
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_IS_OBSERVABLE,
            variables={"assetKey": {"path": ["sometimes_observable_source_asset"]}},
        )
        asset = result.data["assetOrError"]
        assert asset["definition"]["assetKey"]["path"] == ["sometimes_observable_source_asset"]
        assert asset["definition"]["isObservable"] is True


def get_partitioned_asset_repo():
    static_partitions_def = StaticPartitionsDefinition(["a", "b", "c", "d"])

    @asset(partitions_def=static_partitions_def)
    def abc_asset(_):
        yield AssetMaterialization(asset_key="abc_asset", partition="invalid_partition_key")
        yield Output(5)

    daily_partitions_def = DailyPartitionsDefinition(start_date="2022-01-01")

    @asset(partitions_def=daily_partitions_def)
    def daily_asset(_):
        # invalid partition key
        yield AssetMaterialization(asset_key="daily_asset", partition="2021-01-01")
        yield Output(5)

    multipartitions_def = MultiPartitionsDefinition(
        {
            "abcd": static_partitions_def,
            "date": daily_partitions_def,
        }
    )

    @asset(partitions_def=multipartitions_def)
    def multipartitions_asset(_):
        return 1

    @repository
    def partitioned_asset_repo():
        return [
            abc_asset,
            define_asset_job("abc_asset_job", AssetSelection.assets("abc_asset")),
            daily_asset,
            define_asset_job("daily_asset_job", AssetSelection.assets("daily_asset")),
            multipartitions_asset,
            define_asset_job(
                "multipartitions_job",
                AssetSelection.assets("multipartitions_asset"),
                partitions_def=multipartitions_def,
            ),
        ]

    return partitioned_asset_repo


def test_1d_subset_backcompat():
    with instance_for_test(synchronous_run_coordinator=True) as instance:
        instance.can_read_asset_status_cache = lambda: False  # ty: ignore[invalid-assignment]
        assert instance.can_read_asset_status_cache() is False

        with define_out_of_process_context(
            __file__, "get_partitioned_asset_repo", instance
        ) as graphql_context:
            abc_selector = infer_job_selector(graphql_context, "abc_asset_job")
            result = execute_dagster_graphql(
                graphql_context,
                GET_1D_ASSET_PARTITIONS,
                variables={"pipelineSelector": abc_selector},
            )
            assert result.data
            assert len(result.data["assetNodes"]) == 1
            assert (
                result.data["assetNodes"][0]["assetPartitionStatuses"]["materializedPartitions"]
                == []
            )
            assert set(
                result.data["assetNodes"][0]["assetPartitionStatuses"]["unmaterializedPartitions"]
            ) == {"a", "b", "c", "d"}

            for partition in ["a", "c", "d"]:
                _create_partitioned_run(graphql_context, "abc_asset_job", partition)

            result = execute_dagster_graphql(
                graphql_context,
                GET_1D_ASSET_PARTITIONS,
                variables={"pipelineSelector": abc_selector},
            )
            assert result.data
            assert set(
                result.data["assetNodes"][0]["assetPartitionStatuses"]["materializedPartitions"]
            ) == {
                "a",
                "c",
                "d",
            }
            assert set(
                result.data["assetNodes"][0]["assetPartitionStatuses"]["unmaterializedPartitions"]
            ) == {
                "b",
            }

            daily_job_selector = infer_job_selector(graphql_context, "daily_asset_job")
            result = execute_dagster_graphql(
                graphql_context,
                GET_1D_ASSET_PARTITIONS,
                variables={"pipelineSelector": daily_job_selector},
            )
            assert result.data
            assert len(result.data["assetNodes"]) == 1
            assert result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"] == []

            for partition in ["2022-03-03", "2022-03-05", "2022-03-06"]:
                _create_partitioned_run(graphql_context, "daily_asset_job", partition)

            result = execute_dagster_graphql(
                graphql_context,
                GET_1D_ASSET_PARTITIONS,
                variables={"pipelineSelector": daily_job_selector},
            )
            assert result.data
            ranges = result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"]
            assert len(ranges) == 2
            assert ranges[0]["startKey"] == "2022-03-03"
            assert ranges[0]["endKey"] == "2022-03-03"
            assert ranges[1]["startKey"] == "2022-03-05"
            assert ranges[1]["endKey"] == "2022-03-06"

            result = execute_dagster_graphql(
                graphql_context,
                GET_PARTITION_STATS,
                variables={"pipelineSelector": daily_job_selector},
            )
            assert result.data
            assert result.data["assetNodes"]
            assert len(result.data["assetNodes"]) == 1
            assert result.data["assetNodes"][0]["partitionStats"]["numMaterialized"] == 3


def test_2d_subset_backcompat():
    with instance_for_test(synchronous_run_coordinator=True) as instance:
        instance.can_read_asset_status_cache = lambda: False  # ty: ignore[invalid-assignment]
        assert instance.can_read_asset_status_cache() is False

        with define_out_of_process_context(
            __file__, "get_partitioned_asset_repo", instance
        ) as graphql_context:
            multipartitions_selector = infer_job_selector(graphql_context, "multipartitions_job")
            result = execute_dagster_graphql(
                graphql_context,
                GET_2D_ASSET_PARTITIONS,
                variables={"pipelineSelector": multipartitions_selector},
            )
            assert result.data
            assert len(result.data["assetNodes"]) == 1
            assert result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"] == []

            for partition_fields in [
                ("2022-03-03", "a"),
                ("2022-03-03", "c"),
                ("2022-03-04", "a"),
                ("2022-03-04", "c"),
                ("2022-03-06", "a"),
                ("2022-03-06", "c"),
            ]:
                partition_key = MultiPartitionKey(
                    {"date": partition_fields[0], "abcd": partition_fields[1]}
                )
                _create_partitioned_run(graphql_context, "multipartitions_job", partition_key)

            result = execute_dagster_graphql(
                graphql_context,
                GET_2D_ASSET_PARTITIONS,
                variables={"pipelineSelector": multipartitions_selector},
            )

            ranges = result.data["assetNodes"][0]["assetPartitionStatuses"]["ranges"]
            assert len(ranges) == 2

            assert ranges[0]["primaryDimStartKey"] == "2022-03-03"
            assert ranges[0]["primaryDimEndKey"] == "2022-03-04"
            assert set(ranges[0]["secondaryDim"]["materializedPartitions"]) == {
                "a",
                "c",
            }
            assert set(ranges[0]["secondaryDim"]["unmaterializedPartitions"]) == {
                "b",
                "d",
            }

            assert ranges[1]["primaryDimStartKey"] == "2022-03-06"
            assert ranges[1]["primaryDimEndKey"] == "2022-03-06"
            assert len(ranges[1]["secondaryDim"]["materializedPartitions"]) == 2
            assert set(ranges[1]["secondaryDim"]["materializedPartitions"]) == {
                "a",
                "c",
            }
            assert set(ranges[1]["secondaryDim"]["unmaterializedPartitions"]) == {
                "b",
                "d",
            }


def test_concurrency_assets(graphql_context: WorkspaceRequestContext):
    def _graphql_pool(asset_key):
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_CONCURRENCY_GROUP,
            variables={"assetKey": {"path": asset_key.path}},
        )
        return set(result.data["assetNodeOrError"]["pools"])

    assert _graphql_pool(AssetKey(["concurrency_asset"])) == {"foo"}
    assert _graphql_pool(AssetKey(["concurrency_graph_asset"])) == {"bar", "baz"}
    assert _graphql_pool(AssetKey(["concurrency_multi_asset_1"])) == {"buzz"}


def test_legacy_freshness_policy_killswitch(graphql_context: WorkspaceRequestContext, monkeypatch):
    monkeypatch.setenv("DAGSTER_LEGACY_FRESHNESS_POLICY_KILLSWITCH", "true")
    result = execute_dagster_graphql(graphql_context, GET_FRESHNESS_INFO)

    assert result.data
    assert result.data["assetNodes"]

    fresh_diamond_bottom = next(
        a for a in result.data["assetNodes"] if a["id"] == "w.fresh_diamond_bottom"
    )
    assert fresh_diamond_bottom["freshnessInfo"] is None
    assert fresh_diamond_bottom["freshnessPolicy"] is None


class TestAssetEventHistory(ExecutingGraphQLContextTestMatrix):
    def test_asset_event_history_no_observation_events(
        self, graphql_context: WorkspaceRequestContext
    ):
        """Documents current behavior of the asset event history query for OSS. It
        currently does not include asset failed to materialize events.
        """
        asset_key = AssetKey("asset_1")
        num_events = 5
        for i in range(num_events):
            run_id_1 = make_new_run_id()
            failure_event = EventLogEntry(
                error_info=None,
                level="debug",
                user_message="",
                run_id=run_id_1,
                timestamp=get_current_timestamp(),
                dagster_event=DagsterEvent.build_asset_failed_to_materialize_event(
                    job_name="the_job",
                    step_key="the_step",
                    asset_materialization_failure=AssetMaterializationFailure(
                        asset_key=asset_key,
                        partition=None,
                        failure_type=AssetMaterializationFailureType.FAILED,
                        reason=AssetMaterializationFailureReason.FAILED_TO_MATERIALIZE,
                    ),
                ),
            )
            graphql_context.instance.store_event(failure_event)
            run_id_2 = make_new_run_id()
            materialize_event = EventLogEntry(
                error_info=None,
                level="debug",
                user_message="",
                run_id=run_id_2,
                timestamp=get_current_timestamp(),
                dagster_event=DagsterEvent(
                    DagsterEventType.ASSET_MATERIALIZATION.value,
                    "the_job",
                    event_specific_data=StepMaterializationData(
                        AssetMaterialization(
                            asset_key=asset_key,
                            partition=None,
                        )
                    ),
                ),
            )
            graphql_context.instance.store_event(materialize_event)
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_EVENT_HISTORY,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "eventTypeSelectors": ["MATERIALIZATION", "FAILED_TO_MATERIALIZE"],
                "limit": 100,
            },
        )

        assert result.data
        assert result.data["assetOrError"]
        assert len(result.data["assetOrError"]["assetEventHistory"]["results"]) == 5
        min_timestamp_seen = None
        for event in result.data["assetOrError"]["assetEventHistory"]["results"]:
            assert event["__typename"] == "MaterializationEvent"
            assert event["assetKey"]["path"] == ["asset_1"]
            # events should be sorted by storage id with the newest event first. Use timestamp
            # as a proxy
            if min_timestamp_seen:
                assert int(event["timestamp"]) <= min_timestamp_seen
            min_timestamp_seen = int(event["timestamp"])

        # test cursoring
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_EVENT_HISTORY,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "eventTypeSelector": "ALL",
                "limit": 2,
                "eventTypeSelectors": ["MATERIALIZATION", "FAILED_TO_MATERIALIZE"],
            },
        )

        assert result.data
        assert result.data["assetOrError"]
        assert len(result.data["assetOrError"]["assetEventHistory"]["results"]) == 2
        assert result.data["assetOrError"]["assetEventHistory"]["cursor"] is not None
        cursor = result.data["assetOrError"]["assetEventHistory"]["cursor"]

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_EVENT_HISTORY,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "eventTypeSelector": "ALL",
                "cursor": cursor,
                "eventTypeSelectors": ["MATERIALIZATION", "FAILED_TO_MATERIALIZE"],
                "limit": 100,
            },
        )

        assert result.data
        assert result.data["assetOrError"]
        assert len(result.data["assetOrError"]["assetEventHistory"]["results"]) == 3
        assert result.data["assetOrError"]["assetEventHistory"]["cursor"] != cursor

    def test_asset_event_history_with_observation_events(
        self, graphql_context: WorkspaceRequestContext
    ):
        """Documents current behavior of the asset event history query for OSS. It
        currently does not include asset failed to materialize events.
        """
        asset_key = AssetKey("asset_1")
        num_events = 5
        for i in range(num_events):
            run_id_1 = make_new_run_id()
            failure_event = EventLogEntry(
                error_info=None,
                level="debug",
                user_message="",
                run_id=run_id_1,
                timestamp=get_current_timestamp(),
                dagster_event=DagsterEvent.build_asset_failed_to_materialize_event(
                    job_name="the_job",
                    step_key="the_step",
                    asset_materialization_failure=AssetMaterializationFailure(
                        asset_key=asset_key,
                        partition=None,
                        failure_type=AssetMaterializationFailureType.FAILED,
                        reason=AssetMaterializationFailureReason.FAILED_TO_MATERIALIZE,
                    ),
                ),
            )
            graphql_context.instance.store_event(failure_event)
            run_id_2 = make_new_run_id()
            materialize_event = EventLogEntry(
                error_info=None,
                level="debug",
                user_message="",
                run_id=run_id_2,
                timestamp=get_current_timestamp(),
                dagster_event=DagsterEvent(
                    DagsterEventType.ASSET_MATERIALIZATION.value,
                    "the_job",
                    event_specific_data=StepMaterializationData(
                        AssetMaterialization(
                            asset_key=asset_key,
                            partition=None,
                        )
                    ),
                ),
            )
            graphql_context.instance.store_event(materialize_event)
            run_id_3 = make_new_run_id()
            observation_event = EventLogEntry(
                error_info=None,
                level="debug",
                user_message="",
                run_id=run_id_3,
                timestamp=get_current_timestamp(),
                dagster_event=DagsterEvent(
                    DagsterEventType.ASSET_OBSERVATION.value,
                    "the_job",
                    event_specific_data=AssetObservationData(
                        AssetObservation(
                            asset_key=asset_key,
                        )
                    ),
                ),
            )
            graphql_context.instance.store_event(observation_event)
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_EVENT_HISTORY,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "eventTypeSelectors": ["MATERIALIZATION", "FAILED_TO_MATERIALIZE", "OBSERVATION"],
                "limit": 100,
            },
        )

        assert result.data
        assert result.data["assetOrError"]
        assert len(result.data["assetOrError"]["assetEventHistory"]["results"]) == 10
        min_timestamp_seen = None
        for event in result.data["assetOrError"]["assetEventHistory"]["results"]:
            assert (
                event["__typename"] == "MaterializationEvent"
                or event["__typename"] == "ObservationEvent"
            )
            assert event["assetKey"]["path"] == ["asset_1"]
            # events should be sorted by storage id with the newest event first. Use timestamp
            # as a proxy
            if min_timestamp_seen:
                assert int(event["timestamp"]) <= min_timestamp_seen
            min_timestamp_seen = int(event["timestamp"])

        # test cursoring
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_EVENT_HISTORY,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "eventTypeSelector": "ALL",
                "limit": 2,
                "eventTypeSelectors": ["MATERIALIZATION", "FAILED_TO_MATERIALIZE", "OBSERVATION"],
            },
        )

        assert result.data
        assert result.data["assetOrError"]
        assert len(result.data["assetOrError"]["assetEventHistory"]["results"]) == 2
        assert result.data["assetOrError"]["assetEventHistory"]["cursor"] is not None
        cursor = result.data["assetOrError"]["assetEventHistory"]["cursor"]

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_EVENT_HISTORY,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "eventTypeSelector": "ALL",
                "cursor": cursor,
                "eventTypeSelectors": ["MATERIALIZATION", "FAILED_TO_MATERIALIZE", "OBSERVATION"],
                "limit": 100,
            },
        )

        assert result.data
        assert result.data["assetOrError"]
        assert len(result.data["assetOrError"]["assetEventHistory"]["results"]) == 8
        assert result.data["assetOrError"]["assetEventHistory"]["cursor"] != cursor

    def test_asset_event_history_filtering(self, graphql_context: WorkspaceRequestContext):
        """Documents current behavior of the asset event history query for OSS. It
        currently does not include asset failed to materialize events.
        """
        asset_key = AssetKey("asset_1")
        num_events = 5
        for i in range(num_events):
            run_id_1 = make_new_run_id()
            failure_event = EventLogEntry(
                error_info=None,
                level="debug",
                user_message="",
                run_id=run_id_1,
                timestamp=get_current_timestamp(),
                dagster_event=DagsterEvent.build_asset_failed_to_materialize_event(
                    job_name="the_job",
                    step_key="the_step",
                    asset_materialization_failure=AssetMaterializationFailure(
                        asset_key=asset_key,
                        partition=None,
                        failure_type=AssetMaterializationFailureType.FAILED,
                        reason=AssetMaterializationFailureReason.FAILED_TO_MATERIALIZE,
                    ),
                ),
            )
            graphql_context.instance.store_event(failure_event)
            run_id_2 = make_new_run_id()
            materialize_event = EventLogEntry(
                error_info=None,
                level="debug",
                user_message="",
                run_id=run_id_2,
                timestamp=get_current_timestamp(),
                dagster_event=DagsterEvent(
                    DagsterEventType.ASSET_MATERIALIZATION.value,
                    "the_job",
                    event_specific_data=StepMaterializationData(
                        AssetMaterialization(
                            asset_key=asset_key,
                            partition=None,
                        )
                    ),
                ),
            )
            graphql_context.instance.store_event(materialize_event)
            run_id_3 = make_new_run_id()
            observation_event = EventLogEntry(
                error_info=None,
                level="debug",
                user_message="",
                run_id=run_id_3,
                timestamp=get_current_timestamp(),
                dagster_event=DagsterEvent(
                    DagsterEventType.ASSET_OBSERVATION.value,
                    "the_job",
                    event_specific_data=AssetObservationData(
                        AssetObservation(
                            asset_key=asset_key,
                        )
                    ),
                ),
            )
            graphql_context.instance.store_event(observation_event)
        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_EVENT_HISTORY,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "eventTypeSelectors": ["MATERIALIZATION"],
                "limit": 100,
            },
        )

        assert result.data
        assert result.data["assetOrError"]
        assert len(result.data["assetOrError"]["assetEventHistory"]["results"]) == 5
        min_timestamp_seen = None
        for event in result.data["assetOrError"]["assetEventHistory"]["results"]:
            assert event["__typename"] == "MaterializationEvent"
            assert event["assetKey"]["path"] == ["asset_1"]
            # events should be sorted by storage id with the newest event first. Use timestamp
            # as a proxy
            if min_timestamp_seen:
                assert int(event["timestamp"]) <= min_timestamp_seen
            min_timestamp_seen = int(event["timestamp"])

        result = execute_dagster_graphql(
            graphql_context,
            GET_ASSET_EVENT_HISTORY,
            variables={
                "assetKey": {"path": ["asset_1"]},
                "eventTypeSelectors": ["OBSERVATION"],
                "limit": 100,
            },
        )

        assert result.data
        assert result.data["assetOrError"]
        assert len(result.data["assetOrError"]["assetEventHistory"]["results"]) == 5
        min_timestamp_seen = None
        for event in result.data["assetOrError"]["assetEventHistory"]["results"]:
            assert event["__typename"] == "ObservationEvent"
            assert event["assetKey"]["path"] == ["asset_1"]
            # events should be sorted by storage id with the newest event first. Use timestamp
            # as a proxy
            if min_timestamp_seen:
                assert int(event["timestamp"]) <= min_timestamp_seen
            min_timestamp_seen = int(event["timestamp"])


ASSETS_FOR_SAME_STORAGE_ADDRESS_QUERY = """
    query AssetsForSameStorageAddressQuery($assetKey: AssetKeyInput!) {
        assetNodeOrError(assetKey: $assetKey) {
            __typename
            ... on AssetNode {
                assetKey {
                    path
                }
                assetsForSameStorageAddress {
                    assetKey {
                        path
                    }
                }
            }
        }
    }
"""


class TestAssetsForSameStorageAddress(ExecutingGraphQLContextTestMatrix):
    def test_assets_for_same_storage_address(self, graphql_context: WorkspaceRequestContext):
        # Test asset1 finds asset2 (case-insensitive)
        result = execute_dagster_graphql(
            graphql_context,
            ASSETS_FOR_SAME_STORAGE_ADDRESS_QUERY,
            variables={"assetKey": {"path": ["table_asset_1"]}},
        )
        assert result.data
        asset_node = result.data["assetNodeOrError"]
        assert asset_node["__typename"] == "AssetNode"
        same_storage_address_keys = {
            tuple(a["assetKey"]["path"]) for a in asset_node["assetsForSameStorageAddress"]
        }
        assert same_storage_address_keys == {("table_asset_2",)}

    def test_assets_for_same_storage_address_reverse(
        self, graphql_context: WorkspaceRequestContext
    ):
        # Test asset2 (uppercase) finds asset1 (lowercase)
        result = execute_dagster_graphql(
            graphql_context,
            ASSETS_FOR_SAME_STORAGE_ADDRESS_QUERY,
            variables={"assetKey": {"path": ["table_asset_2"]}},
        )
        assert result.data
        asset_node = result.data["assetNodeOrError"]
        assert asset_node["__typename"] == "AssetNode"
        same_storage_address_keys = {
            tuple(a["assetKey"]["path"]) for a in asset_node["assetsForSameStorageAddress"]
        }
        assert same_storage_address_keys == {("table_asset_1",)}

    def test_assets_for_same_storage_address_no_match(
        self, graphql_context: WorkspaceRequestContext
    ):
        # Test asset3 has unique table, returns empty
        result = execute_dagster_graphql(
            graphql_context,
            ASSETS_FOR_SAME_STORAGE_ADDRESS_QUERY,
            variables={"assetKey": {"path": ["table_asset_3"]}},
        )
        assert result.data
        asset_node = result.data["assetNodeOrError"]
        assert asset_node["assetsForSameStorageAddress"] == []

    def test_assets_for_same_storage_address_no_metadata(
        self, graphql_context: WorkspaceRequestContext
    ):
        # Test asset4 has no table_name, returns empty
        result = execute_dagster_graphql(
            graphql_context,
            ASSETS_FOR_SAME_STORAGE_ADDRESS_QUERY,
            variables={"assetKey": {"path": ["table_asset_4"]}},
        )
        assert result.data
        asset_node = result.data["assetNodeOrError"]
        assert asset_node["assetsForSameStorageAddress"] == []


STORAGE_ADDRESS_QUERY = """
    query StorageAddressQuery($assetKey: AssetKeyInput!) {
        assetNodeOrError(assetKey: $assetKey) {
            __typename
            ... on AssetNode {
                storageAddress {
                    storageKind
                    tableName
                }
            }
        }
    }
"""


class TestAssetNodeStorageAddress(ExecutingGraphQLContextTestMatrix):
    def test_storage_address_lowercase(self, graphql_context: WorkspaceRequestContext):
        # Already-lowercase table_name passes through unchanged; no kind tag -> storageKind null.
        result = execute_dagster_graphql(
            graphql_context,
            STORAGE_ADDRESS_QUERY,
            variables={"assetKey": {"path": ["table_asset_1"]}},
        )
        assert result.data
        assert result.data["assetNodeOrError"]["storageAddress"] == {
            "storageKind": None,
            "tableName": "db.schema.shared_table",
        }

    def test_storage_address_uppercase_normalized(self, graphql_context: WorkspaceRequestContext):
        # Uppercase metadata is normalized to lowercase so the frontend can compare directly.
        result = execute_dagster_graphql(
            graphql_context,
            STORAGE_ADDRESS_QUERY,
            variables={"assetKey": {"path": ["table_asset_2"]}},
        )
        assert result.data
        assert result.data["assetNodeOrError"]["storageAddress"] == {
            "storageKind": None,
            "tableName": "db.schema.shared_table",
        }

    def test_storage_address_missing_returns_null(self, graphql_context: WorkspaceRequestContext):
        # Asset with no table_name metadata returns null storageAddress.
        result = execute_dagster_graphql(
            graphql_context,
            STORAGE_ADDRESS_QUERY,
            variables={"assetKey": {"path": ["table_asset_4"]}},
        )
        assert result.data
        assert result.data["assetNodeOrError"]["storageAddress"] is None

    def test_storage_address_with_storage_kind(self, graphql_context: WorkspaceRequestContext):
        # Asset with the dagster/storage_kind metadata field exposes it on storageAddress so
        # the frontend doesn't have to dig through metadata.
        result = execute_dagster_graphql(
            graphql_context,
            STORAGE_ADDRESS_QUERY,
            variables={"assetKey": {"path": ["table_asset_with_kind"]}},
        )
        assert result.data
        assert result.data["assetNodeOrError"]["storageAddress"] == {
            "storageKind": "snowflake",
            "tableName": "db.schema.snowflake_table",
        }
