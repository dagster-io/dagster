import os
from collections.abc import Mapping, Sequence
from functools import partial
from typing import TYPE_CHECKING, Any, Union, cast

import graphene
from dagster import (
    AssetKey,
    _check as check,
)
from dagster._core.definitions.asset_health.asset_freshness_health import (
    get_freshness_status_and_metadata,
)
from dagster._core.definitions.assets.definition.asset_spec import (
    SYSTEM_METADATA_KEY_AUTO_CREATED_STUB_ASSET,
)
from dagster._core.definitions.assets.graph.asset_graph_differ import (
    AssetDefinitionChangeType,
    AssetGraphDiffer,
)
from dagster._core.definitions.assets.graph.remote_asset_graph import (
    RemoteAssetNode,
    RemoteRepositoryAssetNode,
    RemoteWorkspaceAssetNode,
)
from dagster._core.definitions.data_version import (
    NULL_DATA_VERSION,
    StaleCauseCategory,
    StaleStatus,
)
from dagster._core.definitions.metadata.metadata_set import TableMetadataSet
from dagster._core.definitions.partitions.context import (
    PartitionLoadingContext,
    partition_loading_context,
)
from dagster._core.definitions.partitions.definition import PartitionsDefinition
from dagster._core.definitions.partitions.mapping import PartitionMapping
from dagster._core.definitions.partitions.snap import MultiPartitionsSnap, PartitionsSnap
from dagster._core.definitions.selector import JobSelector
from dagster._core.definitions.sensor_definition import SensorType
from dagster._core.definitions.temporal_context import TemporalContext
from dagster._core.errors import DagsterRequestLimitExceededError
from dagster._core.event_api import AssetRecordsFilter
from dagster._core.events import DagsterEventType
from dagster._core.remote_representation.external import RemoteJob, RemoteRepository, RemoteSensor
from dagster._core.remote_representation.external_data import AssetNodeSnap
from dagster._core.remote_representation.handle import RepositoryHandle
from dagster._core.snap.node import GraphDefSnap, OpDefSnap
from dagster._core.storage.asset_check_execution_record import AssetCheckInstanceSupport
from dagster._core.storage.event_log.base import AssetRecord
from dagster._core.storage.tags import KIND_PREFIX
from dagster._core.utils import is_valid_email
from dagster._core.workspace.context import BaseWorkspaceRequestContext
from dagster._core.workspace.permissions import Permissions
from dagster._time import get_current_datetime
from packaging import version

from dagster_graphql.implementation.events import iterate_metadata_entries
from dagster_graphql.implementation.fetch_asset_checks import check_asset_checks_support
from dagster_graphql.implementation.fetch_assets import (
    build_partition_statuses,
    get_asset_materializations,
    get_asset_observations,
    get_freshness_info,
)
from dagster_graphql.implementation.fetch_partition_subsets import (
    regenerate_and_check_partition_subsets,
)
from dagster_graphql.implementation.utils import has_permission_for_definition
from dagster_graphql.schema import external
from dagster_graphql.schema.asset_checks import (
    AssetChecksOrErrorUnion,
    GrapheneAssetCheck,
    GrapheneAssetCheckNeedsAgentUpgradeError,
    GrapheneAssetCheckNeedsMigrationError,
    GrapheneAssetCheckNeedsUserCodeUpgrade,
    GrapheneAssetCheckNotFoundError,
    GrapheneAssetCheckOrError,
    GrapheneAssetChecks,
    GrapheneAssetChecksOrError,
)
from dagster_graphql.schema.auto_materialize_asset_evaluations import (
    GrapheneAutoMaterializeAssetEvaluationRecord,
)
from dagster_graphql.schema.auto_materialize_policy import GrapheneAutoMaterializePolicy
from dagster_graphql.schema.automation_condition import GrapheneAutomationCondition, get_ac_snapshot
from dagster_graphql.schema.backfill import GrapheneBackfillPolicy
from dagster_graphql.schema.config_types import GrapheneConfigTypeField
from dagster_graphql.schema.dagster_types import (
    GrapheneDagsterType,
    GrapheneListDagsterType,
    GrapheneNullableDagsterType,
    GrapheneRegularDagsterType,
    to_dagster_type,
)
from dagster_graphql.schema.entity_key import GrapheneAssetKey
from dagster_graphql.schema.errors import GrapheneAssetNotFoundError
from dagster_graphql.schema.freshness import (
    GrapheneFreshnessStatusInfo,
    GrapheneInternalFreshnessPolicy,
)
from dagster_graphql.schema.freshness_policy import (
    GrapheneAssetFreshnessInfo,
    GrapheneFreshnessPolicy,
)
from dagster_graphql.schema.inputs import GraphenePipelineSelector
from dagster_graphql.schema.instigators import GrapheneInstigator
from dagster_graphql.schema.logs.events import (
    GrapheneMaterializationEvent,
    GrapheneObservationEvent,
)
from dagster_graphql.schema.metadata import GrapheneMetadataEntry
from dagster_graphql.schema.owners import (
    GrapheneAssetOwner,
    GrapheneTeamAssetOwner,
    GrapheneUserAssetOwner,
)
from dagster_graphql.schema.partition_keys import GraphenePartitionKeyConnection
from dagster_graphql.schema.partition_mappings import GraphenePartitionMapping
from dagster_graphql.schema.partition_sets import (
    GrapheneDimensionPartitionKeys,
    GraphenePartitionDefinition,
    GraphenePartitionDefinitionType,
    get_partition_keys_from_snap,
)
from dagster_graphql.schema.pipelines.pipeline import (
    GrapheneAssetPartitionStatuses,
    GrapheneDefaultPartitionStatuses,
    GrapheneMultiPartitionStatuses,
    GraphenePartitionStats,
    GraphenePipeline,
    GrapheneRun,
    GrapheneTimePartitionStatuses,
)
from dagster_graphql.schema.schedules import GrapheneSchedule
from dagster_graphql.schema.sensors import GrapheneSensor
from dagster_graphql.schema.solids import (
    GrapheneCompositeSolidDefinition,
    GrapheneResourceRequirement,
    GrapheneSolidDefinition,
)
from dagster_graphql.schema.tags import GrapheneDefinitionTag
from dagster_graphql.schema.util import ResolveInfo, non_null_list

if TYPE_CHECKING:
    from dagster_graphql.schema.external import GrapheneRepository

GrapheneAssetStaleStatus = graphene.Enum.from_enum(StaleStatus, name="StaleStatus")
GrapheneAssetStaleCauseCategory = graphene.Enum.from_enum(
    StaleCauseCategory, name="StaleCauseCategory"
)

GrapheneAssetChangedReason = graphene.Enum.from_enum(AssetDefinitionChangeType, name="ChangeReason")

# Cap on the per-asset description size in the workspace asset manifest.
# The two surfaces that read this off the workspace path (the asset graph
# node card and the legacy catalog row caption) both ellipsis at well
# under 100 characters of one-line text, so anything past this cap is
# never visible without navigating to the per-asset detail view, which
# uses its own resolver and gets the full description.
DEFAULT_MANIFEST_DESCRIPTION_MAX_CHARS = 240


def get_manifest_description_max_chars() -> int:
    return int(
        os.getenv(
            "DAGSTER_MANIFEST_DESCRIPTION_MAX_CHARS",
            str(DEFAULT_MANIFEST_DESCRIPTION_MAX_CHARS),
        )
    )


# Each partition loads a full materialization event, so an asset with tens of thousands of
# partitions can OOM the webserver in a single request. The limit is shared by all
# latestMaterializationByPartition fields in a request, so multi-asset pages can't multiply it.
DEFAULT_LATEST_MATERIALIZATION_BY_PARTITION_MAX_PARTITIONS = 10000
_LATEST_MATERIALIZATION_BY_PARTITION_USAGE_KEY = "latest_materialization_by_partition"


def get_latest_materialization_by_partition_max_partitions() -> int:
    return int(
        os.getenv(
            "DAGSTER_LATEST_MATERIALIZATION_BY_PARTITION_MAX_PARTITIONS",
            str(DEFAULT_LATEST_MATERIALIZATION_BY_PARTITION_MAX_PARTITIONS),
        )
    )


def _latest_materialization_by_partition_limit_message(
    asset_key: str,
    num_partitions: int,
    request_total: int,
    max_partitions: int,
    *,
    requested_partitions: bool,
) -> str:
    if requested_partitions:
        problem = f"was passed {num_partitions} partitions for asset {asset_key}"
    else:
        problem = (
            f"was called without `partitions` on asset {asset_key}, "
            f"which has {num_partitions} partitions"
        )
    if request_total > num_partitions:
        problem += f", bringing the total for this request to {request_total}"
    return (
        f"latestMaterializationByPartition {problem} (limit: {max_partitions} per request, "
        "summed across all assets). "
        f"Pass `partitions` with at most {max_partitions} keys per request; to fetch all of "
        "them, page through `partitionKeyConnection(limit:, ascending:, cursor:)` and request "
        "each page's keys in a separate request. "
        "On self-hosted deployments, the limit is set by the "
        "DAGSTER_LATEST_MATERIALIZATION_BY_PARTITION_MAX_PARTITIONS environment variable "
        "on the webserver."
    )


class GrapheneAssetStaleCause(graphene.ObjectType):
    key = graphene.NonNull(GrapheneAssetKey)
    partition_key = graphene.String()
    category = graphene.NonNull(GrapheneAssetStaleCauseCategory)
    reason = graphene.NonNull(graphene.String)
    dependency = graphene.Field(GrapheneAssetKey)
    dependency_partition_key = graphene.String()

    class Meta:
        name = "StaleCause"


class GrapheneStorageAddress(graphene.ObjectType):
    storageKind = graphene.String()
    tableName = graphene.NonNull(graphene.String)

    class Meta:
        name = "StorageAddress"

    @staticmethod
    def to_manifest_dict(metadata: Mapping[str, Any]) -> dict | None:
        address = TableMetadataSet.extract_storage_address(metadata)
        if address is None:
            return None
        return {
            "__typename": "StorageAddress",
            "storageKind": address.storage_kind,
            "tableName": address.table_name,
        }


class GrapheneAssetDependency(graphene.ObjectType):
    class Meta:
        name = "AssetDependency"

    asset = graphene.NonNull("dagster_graphql.schema.asset_graph.GrapheneAssetNode")
    partitionMapping = graphene.Field(GraphenePartitionMapping)

    def __init__(
        self,
        *,
        asset_key: AssetKey,
        partition_mapping: PartitionMapping | None = None,
    ):
        self._asset_key = check.inst_param(asset_key, "asset_key", AssetKey)
        self._partition_mapping = check.opt_inst_param(
            partition_mapping, "partition_mapping", PartitionMapping
        )
        super().__init__()

    def resolve_asset(self, graphene_info: ResolveInfo):
        remote_node = graphene_info.context.asset_graph.get(self._asset_key)
        return GrapheneAssetNode(
            remote_node=remote_node,
        )

    def resolve_partitionMapping(
        self, graphene_info: ResolveInfo
    ) -> GraphenePartitionMapping | None:
        if self._partition_mapping:
            return GraphenePartitionMapping(self._partition_mapping)
        return None


class GrapheneAssetLatestInfo(graphene.ObjectType):
    id = graphene.NonNull(graphene.ID)
    assetKey = graphene.NonNull(GrapheneAssetKey)
    latestMaterialization = graphene.Field(GrapheneMaterializationEvent)
    unstartedRunIds = non_null_list(graphene.String)
    inProgressRunIds = non_null_list(graphene.String)
    latestRun = graphene.Field(GrapheneRun)

    class Meta:
        name = "AssetLatestInfo"


class GrapheneAssetNodeDefinitionCollision(graphene.ObjectType):
    assetKey = graphene.NonNull(GrapheneAssetKey)
    repositories = non_null_list(lambda: external.GrapheneRepository)

    class Meta:
        name = "AssetNodeDefinitionCollision"


class GrapheneMaterializationUpstreamDataVersion(graphene.ObjectType):
    assetKey = graphene.NonNull(GrapheneAssetKey)
    downstreamAssetKey = graphene.NonNull(GrapheneAssetKey)
    timestamp = graphene.NonNull(graphene.String)

    class Meta:
        name = "MaterializationUpstreamDataVersion"


class GrapheneAssetNode(graphene.ObjectType):
    # NOTE: properties/resolvers are listed alphabetically
    assetKey = graphene.NonNull(GrapheneAssetKey)
    assetMaterializations = graphene.Field(
        non_null_list(GrapheneMaterializationEvent),
        partitions=graphene.List(graphene.NonNull(graphene.String)),
        beforeTimestampMillis=graphene.String(),
        limit=graphene.Int(),
    )
    assetMaterializationUsedData = graphene.Field(
        non_null_list(GrapheneMaterializationUpstreamDataVersion),
        timestampMillis=graphene.NonNull(graphene.String),
    )
    assetObservations = graphene.Field(
        non_null_list(GrapheneObservationEvent),
        partitions=graphene.List(graphene.NonNull(graphene.String)),
        beforeTimestampMillis=graphene.String(),
        limit=graphene.Int(),
    )
    assetsForSameStorageAddress = non_null_list(lambda: GrapheneAssetNode)
    lastAutoMaterializationEvaluationRecord = graphene.Field(
        GrapheneAutoMaterializeAssetEvaluationRecord,
        asOfEvaluationId=graphene.ID(),
    )
    backfillPolicy = graphene.Field(GrapheneBackfillPolicy)
    changedReasons = graphene.Field(non_null_list(GrapheneAssetChangedReason))
    computeKind = graphene.String()
    configField = graphene.Field(GrapheneConfigTypeField)
    dataVersion = graphene.Field(graphene.String(), partition=graphene.String())
    dataVersionByPartition = graphene.Field(
        graphene.NonNull(graphene.List(graphene.String)),
        partitions=graphene.List(graphene.NonNull(graphene.String)),
    )
    dependedBy = non_null_list(GrapheneAssetDependency)
    dependedByKeys = non_null_list(GrapheneAssetKey)
    dependencies = non_null_list(GrapheneAssetDependency)
    dependencyKeys = non_null_list(GrapheneAssetKey)
    description = graphene.Field(graphene.String, characterLimit=graphene.Int())
    freshnessInfo = graphene.Field(GrapheneAssetFreshnessInfo)
    freshnessPolicy = graphene.Field(GrapheneFreshnessPolicy)
    freshnessStatusInfo = graphene.Field(GrapheneFreshnessStatusInfo)
    internalFreshnessPolicy = graphene.Field(GrapheneInternalFreshnessPolicy)
    autoMaterializePolicy = graphene.Field(GrapheneAutoMaterializePolicy)
    automationCondition = graphene.Field(GrapheneAutomationCondition)
    graphName = graphene.String()
    groupName = graphene.NonNull(graphene.String)
    owners = non_null_list(GrapheneAssetOwner)
    id = graphene.NonNull(graphene.ID)
    isExecutable = graphene.NonNull(graphene.Boolean)
    isObservable = graphene.NonNull(graphene.Boolean)
    isMaterializable = graphene.NonNull(graphene.Boolean)
    isPartitioned = graphene.NonNull(graphene.Boolean)
    isVirtual = graphene.NonNull(graphene.Boolean)
    isAutoCreatedStub = graphene.NonNull(graphene.Boolean)
    jobNames = non_null_list(graphene.String)
    jobs = non_null_list(GraphenePipeline)
    latestMaterializationByPartition = graphene.Field(
        graphene.NonNull(graphene.List(GrapheneMaterializationEvent)),
        partitions=graphene.List(graphene.NonNull(graphene.String)),
    )
    latestRunForPartition = graphene.Field(GrapheneRun, partition=graphene.NonNull(graphene.String))
    assetPartitionStatuses = graphene.NonNull(GrapheneAssetPartitionStatuses)
    partitionStats = graphene.Field(GraphenePartitionStats)
    metadata_entries = non_null_list(GrapheneMetadataEntry)
    storageAddress = graphene.Field(GrapheneStorageAddress)
    tags = non_null_list(GrapheneDefinitionTag)
    kinds = non_null_list(graphene.String)
    op = graphene.Field(GrapheneSolidDefinition)
    opName = graphene.String()
    opNames = non_null_list(graphene.String)
    opTags = non_null_list(GrapheneDefinitionTag)
    opVersion = graphene.String()
    partitionDefinition = graphene.Field(GraphenePartitionDefinition)
    partitionKeys = non_null_list(graphene.String)
    partitionKeyConnection = graphene.Field(
        GraphenePartitionKeyConnection,
        limit=graphene.Argument(graphene.NonNull(graphene.Int)),
        ascending=graphene.Argument(graphene.NonNull(graphene.Boolean)),
        cursor=graphene.Argument(graphene.String),
    )
    partitionKeysByDimension = graphene.Field(
        non_null_list(GrapheneDimensionPartitionKeys),
        startIdx=graphene.Int(),
        endIdx=graphene.Int(),
    )
    pools = non_null_list(graphene.String)
    repository = graphene.NonNull(lambda: external.GrapheneRepository)
    required_resources = non_null_list(GrapheneResourceRequirement)
    staleStatus = graphene.Field(GrapheneAssetStaleStatus, partition=graphene.String())
    staleStatusByPartition = graphene.Field(
        non_null_list(GrapheneAssetStaleStatus),
        partitions=graphene.List(graphene.NonNull(graphene.String)),
    )
    staleCauses = graphene.Field(
        non_null_list(GrapheneAssetStaleCause), partition=graphene.String()
    )
    staleCausesByPartition = graphene.Field(
        graphene.List(non_null_list(GrapheneAssetStaleCause)),
        partitions=graphene.List(graphene.NonNull(graphene.String)),
    )
    type = graphene.Field(GrapheneDagsterType)
    hasMaterializePermission = graphene.NonNull(graphene.Boolean)
    hasWipePermission = graphene.NonNull(graphene.Boolean)
    hasReportRunlessAssetEventPermission = graphene.NonNull(graphene.Boolean)

    # the acutal checks are listed in the assetChecksOrError resolver. We use this boolean
    # to show/hide the checks tab. We plan to remove this field once we always show the checks tab.
    hasAssetChecks = graphene.NonNull(graphene.Boolean)
    assetCheckOrError = graphene.Field(
        graphene.NonNull(GrapheneAssetCheckOrError),
        checkName=graphene.Argument(graphene.NonNull(graphene.String)),
    )
    assetChecksOrError = graphene.Field(
        graphene.NonNull(GrapheneAssetChecksOrError),
        limit=graphene.Argument(graphene.Int),
        pipeline=graphene.Argument(GraphenePipelineSelector),
    )
    currentAutoMaterializeEvaluationId = graphene.ID()
    targetingInstigators = non_null_list(GrapheneInstigator)

    class Meta:
        name = "AssetNode"

    def __init__(
        self,
        remote_node: RemoteAssetNode,
    ):
        from dagster_graphql.implementation.fetch_assets import get_unique_asset_id

        self._remote_node = check.inst_param(remote_node, "remote_node", RemoteAssetNode)

        repo_scoped_node = remote_node.resolve_to_singular_repo_scoped_node()
        self._asset_node_snap = repo_scoped_node.asset_node_snap
        self._repository_handle = repo_scoped_node.repository_handle
        self._repository_selector = self._repository_handle.to_selector()

        self._remote_job = None  # lazily loaded
        self._node_definition_snap = None  # lazily loaded
        self._asset_graph_differ = None  # lazily loaded

        # Workspace-scoped ids are prefixed with "w." and repo-scoped ids with "r." so the
        # two id-spaces are guaranteed disjoint regardless of asset key contents.
        if isinstance(self._remote_node, RemoteRepositoryAssetNode):
            asset_id = "r." + get_unique_asset_id(
                self._asset_node_snap.asset_key,
                self._remote_node.repository_handle.location_name,
                self._remote_node.repository_handle.repository_name,
            )
        elif isinstance(self._remote_node, RemoteWorkspaceAssetNode):
            asset_id = "w." + get_unique_asset_id(self._asset_node_snap.asset_key)
        else:
            check.failed(f"Unexpected asset node type {self._remote_node.__class__.__name__}")

        super().__init__(
            id=asset_id,
            assetKey=self._asset_node_snap.asset_key,
            opName=self._asset_node_snap.op_name,
            opVersion=self._asset_node_snap.code_version,
            groupName=self._asset_node_snap.group_name,
            owners=[
                self._graphene_asset_owner_from_owner_str(owner)
                for owner in (self._asset_node_snap.owners or [])
            ],
        )

    def _graphene_asset_owner_from_owner_str(
        self, owner_str: str
    ) -> GrapheneUserAssetOwner | GrapheneTeamAssetOwner:
        # TODO: (prha) switch to use definition_owner_from_owner_str once we have switched the frontend
        # typename checks
        if is_valid_email(owner_str):
            return GrapheneUserAssetOwner(email=owner_str)
        else:
            check.invariant(owner_str.startswith("team:"))
            return GrapheneTeamAssetOwner(team=owner_str[5:])

    @property
    def asset_node_snap(self) -> AssetNodeSnap:
        return self._asset_node_snap

    def _get_remote_repo_from_context(
        self, context: BaseWorkspaceRequestContext, code_location_name: str, repository_name: str
    ) -> RemoteRepository | None:
        """Returns the ExternalRepository specified by the code location name and repository name
        for the provided workspace context. If the repository doesn't exist, return None.
        """
        if context.has_code_location(code_location_name):
            cl = context.get_code_location(code_location_name)
            if cl.has_repository(repository_name):
                return cl.get_repository(repository_name)

        return None

    def _get_asset_graph_differ(self, graphene_info: ResolveInfo) -> AssetGraphDiffer | None:
        if self._asset_graph_differ is not None:
            return self._asset_graph_differ

        repo_selector = (
            self._remote_node.repository_handle.to_selector()
            if isinstance(self._remote_node, RemoteRepositoryAssetNode)
            else None
        )

        base_deployment_asset_graph = graphene_info.context.get_base_deployment_asset_graph(
            repo_selector
        )

        if base_deployment_asset_graph is None:
            return None

        if isinstance(self._remote_node, RemoteRepositoryAssetNode):
            repo_handle = self._remote_node.repository_handle
            repository = check.not_none(
                self._get_remote_repo_from_context(
                    graphene_info.context,
                    repo_handle.location_name,
                    repo_handle.repository_name,
                )
            )
            branch_asset_graph = repository.asset_graph
        else:
            branch_asset_graph = graphene_info.context.asset_graph

        self._asset_graph_differ = AssetGraphDiffer(
            branch_asset_graph=branch_asset_graph,
            base_asset_graph=base_deployment_asset_graph,
        )
        return self._asset_graph_differ

    def _job_selector(self) -> JobSelector | None:
        if len(self._asset_node_snap.job_names) < 1:
            return None

        return JobSelector(
            location_name=self._repository_selector.location_name,
            repository_name=self._repository_selector.repository_name,
            job_name=self._asset_node_snap.job_names[0],
        )

    def get_remote_job(self, graphene_info: ResolveInfo) -> RemoteJob:
        selector = self._job_selector()
        if self._remote_job is None:
            if selector is None:
                check.failed("Asset must be part of a job")
            self._remote_job = graphene_info.context.get_full_job(selector)
        return self._remote_job

    def get_node_definition_snap(
        self,
        graphene_info: ResolveInfo,
    ) -> GraphDefSnap | OpDefSnap | None:
        selector = self._job_selector()
        if selector is None:
            return None

        if self._node_definition_snap is None:
            node_key = check.not_none(
                self._asset_node_snap.node_definition_name
                # nodes serialized using an older Dagster version may not have node_definition_name
                or self._asset_node_snap.graph_name
                or self._asset_node_snap.op_name
            )
            self._node_definition_snap = graphene_info.context.get_node_def(selector, node_key)

        return self._node_definition_snap

    def _get_partition_keys(
        self,
        graphene_info: ResolveInfo,
        partitions_snap: PartitionsSnap | None = None,
        start_idx: int | None = None,
        end_idx: int | None = None,
    ) -> Sequence[str]:
        check.opt_inst_param(partitions_snap, "partitions_snap", PartitionsSnap)
        check.opt_int_param(start_idx, "start_idx")
        check.opt_int_param(end_idx, "end_idx")

        dynamic_partitions_loader = graphene_info.context.dynamic_partitions_loader

        partitions_snap = (
            self._asset_node_snap.partitions if not partitions_snap else partitions_snap
        )
        if partitions_snap:
            return get_partition_keys_from_snap(
                partitions_snap,
                dynamic_partitions_loader,
                start_idx=start_idx,
                end_idx=end_idx,
            )
        return []

    def _get_num_partitions(self, graphene_info: ResolveInfo) -> int:
        partitions_snap = self._asset_node_snap.partitions
        if not partitions_snap:
            return 0
        with partition_loading_context(
            dynamic_partitions_store=graphene_info.context.dynamic_partitions_loader
        ):
            return partitions_snap.get_partitions_definition().get_num_partitions()

    def is_multipartitioned(self) -> bool:
        partitions_snap = self._asset_node_snap.partitions

        return partitions_snap is not None and isinstance(partitions_snap, MultiPartitionsSnap)

    def get_required_resource_keys(
        self,
        graphene_info: ResolveInfo,
        node_def_snap: GraphDefSnap | OpDefSnap,
    ) -> Sequence[str]:
        all_keys = self.get_required_resource_keys_rec(graphene_info, node_def_snap)
        return list(set(all_keys))

    def get_required_resource_keys_rec(
        self,
        graphene_info: ResolveInfo,
        node_def_snap: GraphDefSnap | OpDefSnap,
    ) -> Sequence[str]:
        if isinstance(node_def_snap, GraphDefSnap):
            constituent_node_names = [
                inv.node_def_name
                for inv in node_def_snap.dep_structure_snapshot.node_invocation_snaps
            ]
            job = self.get_remote_job(graphene_info)
            constituent_resource_key_sets = [
                self.get_required_resource_keys_rec(graphene_info, job.get_node_def_snap(name))
                for name in constituent_node_names
            ]
            return [key for res_key_set in constituent_resource_key_sets for key in res_key_set]
        else:
            return node_def_snap.required_resource_keys

    def is_graph_backed_asset(self) -> bool:
        return self.graphName is not None

    @property
    def is_executable(self) -> bool:
        return self._asset_node_snap.is_executable

    def resolve_hasMaterializePermission(
        self,
        graphene_info: ResolveInfo,
    ) -> bool:
        return has_permission_for_definition(
            graphene_info, Permissions.LAUNCH_PIPELINE_EXECUTION, self._remote_node
        )

    def resolve_hasWipePermission(
        self,
        graphene_info: ResolveInfo,
    ) -> bool:
        return has_permission_for_definition(
            graphene_info, Permissions.WIPE_ASSETS, self._remote_node
        )

    def resolve_hasReportRunlessAssetEventPermission(
        self,
        graphene_info: ResolveInfo,
    ) -> bool:
        return has_permission_for_definition(
            graphene_info, Permissions.REPORT_RUNLESS_ASSET_EVENTS, self._remote_node
        )

    def resolve_assetMaterializationUsedData(
        self,
        graphene_info: ResolveInfo,
        timestampMillis: str,
    ) -> Sequence[GrapheneMaterializationUpstreamDataVersion]:
        if not timestampMillis:
            return []

        instance = graphene_info.context.instance
        asset_graph = graphene_info.context.asset_graph
        asset_key = self._asset_node_snap.asset_key
        event_records = instance.fetch_materializations(
            AssetRecordsFilter(
                asset_key=asset_key,
                before_timestamp=int(timestampMillis) / 1000.0 + 1,
                after_timestamp=int(timestampMillis) / 1000.0 - 1,
            ),
            limit=1,
        ).records

        if not event_records:
            return []

        if not asset_graph.has_materializable_parents(asset_key):
            return []

        used_data_times = graphene_info.context.data_time_resolver.get_data_time_by_key_for_record(
            record=next(iter(event_records)),
        )

        return [
            GrapheneMaterializationUpstreamDataVersion(
                assetKey=used_asset_key,
                downstreamAssetKey=asset_key,
                timestamp=int(materialization_time.timestamp() * 1000),
            )
            for used_asset_key, materialization_time in used_data_times.items()
            if materialization_time
        ]

    def resolve_assetMaterializations(
        self,
        graphene_info: ResolveInfo,
        partitions: Sequence[str] | None = None,
        beforeTimestampMillis: str | None = None,
        limit: int | None = None,
    ) -> Sequence[GrapheneMaterializationEvent]:
        try:
            before_timestamp = (
                int(beforeTimestampMillis) / 1000.0 if beforeTimestampMillis else None
            )
        except ValueError:
            before_timestamp = None

        if limit == 1 and not partitions and not before_timestamp:
            record = AssetRecord.blocking_get(
                graphene_info.context, self._asset_node_snap.asset_key
            )
            latest_materialization_event = (
                record.asset_entry.last_materialization if record else None
            )

            if not latest_materialization_event:
                return []

            return [GrapheneMaterializationEvent(event=latest_materialization_event)]

        return [
            GrapheneMaterializationEvent(event=event)
            for event in get_asset_materializations(
                graphene_info,
                self._asset_node_snap.asset_key,
                partitions,
                before_timestamp=before_timestamp,
                limit=limit,
            )
        ]

    def resolve_assetObservations(
        self,
        graphene_info: ResolveInfo,
        partitions: Sequence[str] | None = None,
        beforeTimestampMillis: str | None = None,
        limit: int | None = None,
    ) -> Sequence[GrapheneObservationEvent]:
        try:
            before_timestamp = (
                int(beforeTimestampMillis) / 1000.0 if beforeTimestampMillis else None
            )
        except ValueError:
            before_timestamp = None

        if (
            graphene_info.context.instance.event_log_storage.asset_records_have_last_observation
            and limit == 1
            and not partitions
            and not before_timestamp
        ):
            record = AssetRecord.blocking_get(
                graphene_info.context, self._asset_node_snap.asset_key
            )
            latest_observation_event = record.asset_entry.last_observation if record else None

            if not latest_observation_event:
                return []

            return [GrapheneObservationEvent(event=latest_observation_event)]

        return [
            GrapheneObservationEvent(event=event)
            for event in get_asset_observations(
                graphene_info,
                self._asset_node_snap.asset_key,
                partitions,
                before_timestamp=before_timestamp,
                limit=limit,
            )
        ]

    def resolve_assetsForSameStorageAddress(
        self, graphene_info: ResolveInfo
    ) -> Sequence["GrapheneAssetNode"]:
        matching_nodes = graphene_info.context.asset_graph.get_assets_for_same_storage_address(
            self._asset_node_snap.asset_key
        )
        return [GrapheneAssetNode(remote_node=node) for node in matching_nodes]

    def resolve_configField(self, graphene_info: ResolveInfo) -> GrapheneConfigTypeField | None:
        selector = self._job_selector()
        if selector is None:
            return None
        node_def_snap = self.get_node_definition_snap(graphene_info)
        if node_def_snap is None or node_def_snap.config_field_snap is None:
            return None

        def _get_config_type(key: str):
            return graphene_info.context.get_config_type(selector, key)

        return GrapheneConfigTypeField(
            get_config_type=_get_config_type,
            field_snap=node_def_snap.config_field_snap,
        )

    def resolve_computeKind(self, _graphene_info: ResolveInfo) -> str | None:
        return self._asset_node_snap.compute_kind

    def resolve_changedReasons(
        self, graphene_info: ResolveInfo
    ) -> Sequence[Any]:  # Sequence[GrapheneAssetChangedReason]
        asset_graph_differ = self._get_asset_graph_differ(graphene_info)
        if asset_graph_differ is None:
            # asset_graph_differ is None when not in a branch deployment
            return []
        return asset_graph_differ.get_changes_for_asset(self._asset_node_snap.asset_key)

    def resolve_staleStatus(
        self, graphene_info: ResolveInfo, partition: str | None = None
    ) -> Any:  # (GrapheneAssetStaleStatus)
        if partition:
            self._validate_partitions_existence()
        return graphene_info.context.stale_status_loader.get_status(
            self._asset_node_snap.asset_key, partition
        )

    def resolve_staleStatusByPartition(
        self,
        graphene_info: ResolveInfo,
        partitions: Sequence[str] | None = None,
    ) -> Sequence[Any]:  # (GrapheneAssetStaleStatus)
        if partitions is None:
            partitions = self._get_partitions_def().get_partition_keys(
                dynamic_partitions_store=graphene_info.context.dynamic_partitions_loader
            )
        else:
            self._validate_partitions_existence()
        return [
            graphene_info.context.stale_status_loader.get_status(
                self._asset_node_snap.asset_key, partition
            )
            for partition in partitions
        ]

    def resolve_staleCauses(
        self, graphene_info: ResolveInfo, partition: str | None = None
    ) -> Sequence[GrapheneAssetStaleCause]:
        if partition:
            self._validate_partitions_existence()
        return self._get_staleCauses(graphene_info, partition)

    def resolve_staleCausesByPartition(
        self,
        graphene_info: ResolveInfo,
        partitions: Sequence[str] | None = None,
    ) -> Sequence[Sequence[GrapheneAssetStaleCause]]:
        if partitions is None:
            partitions = self._get_partitions_def().get_partition_keys(
                dynamic_partitions_store=graphene_info.context.dynamic_partitions_loader
            )
        else:
            self._validate_partitions_existence()
        return [self._get_staleCauses(graphene_info, partition) for partition in partitions]

    def _get_staleCauses(
        self, graphene_info: ResolveInfo, partition: str | None = None
    ) -> Sequence[GrapheneAssetStaleCause]:
        causes = graphene_info.context.stale_status_loader.get_stale_root_causes(
            self._asset_node_snap.asset_key, partition
        )
        return [
            GrapheneAssetStaleCause(
                GrapheneAssetKey(path=cause.asset_key.path),  # ty: ignore[too-many-positional-arguments]
                cause.partition_key,
                cause.category,
                cause.reason,
                (
                    GrapheneAssetKey(path=cause.dependency.asset_key.path)
                    if cause.dependency
                    else None
                ),
                cause.dependency_partition_key,
            )
            for cause in causes
        ]

    def resolve_dataVersion(
        self, graphene_info: ResolveInfo, partition: str | None = None
    ) -> str | None:
        if partition:
            self._validate_partitions_existence()
        version = graphene_info.context.stale_status_loader.get_current_data_version(
            self._asset_node_snap.asset_key, partition
        )
        return None if version == NULL_DATA_VERSION else version.value

    def resolve_dataVersionByPartition(
        self, graphene_info: ResolveInfo, partitions: Sequence[str] | None = None
    ) -> Sequence[str | None]:
        if partitions is None:
            partitions = self._get_partitions_def().get_partition_keys(
                dynamic_partitions_store=graphene_info.context.dynamic_partitions_loader
            )
        else:
            self._validate_partitions_existence()
        data_versions = [
            graphene_info.context.stale_status_loader.get_current_data_version(
                self._asset_node_snap.asset_key, partition
            )
            for partition in partitions
        ]
        return [
            None if version == NULL_DATA_VERSION else version.value for version in data_versions
        ]

    def resolve_dependedBy(self, graphene_info: ResolveInfo) -> list[GrapheneAssetDependency]:
        if not self._remote_node.child_keys:
            return []

        return [
            GrapheneAssetDependency(
                asset_key=asset_key,
            )
            for asset_key in self._remote_node.child_keys
        ]

    def resolve_dependedByKeys(self, _graphene_info: ResolveInfo) -> Sequence[GrapheneAssetKey]:
        return [GrapheneAssetKey(path=key.path) for key in sorted(self._remote_node.child_keys)]

    def resolve_dependencyKeys(self, _graphene_info: ResolveInfo) -> Sequence[GrapheneAssetKey]:
        return [
            GrapheneAssetKey(path=dep.parent_asset_key.path)
            for dep in self._asset_node_snap.parent_edges
        ]

    def resolve_dependencies(self, graphene_info: ResolveInfo) -> Sequence[GrapheneAssetDependency]:
        if not self._remote_node.parent_keys:
            return []

        return [
            GrapheneAssetDependency(
                asset_key=key,
                partition_mapping=self._remote_node.partition_mappings.get(key),
            )
            for key in self._remote_node.parent_keys
        ]

    def resolve_description(
        self, _graphene_info: ResolveInfo, characterLimit: int | None = None
    ) -> str | None:
        description = self._asset_node_snap.description
        if description is None or characterLimit is None:
            return description
        return description[:characterLimit]

    def resolve_freshnessInfo(
        self, graphene_info: ResolveInfo
    ) -> GrapheneAssetFreshnessInfo | None:
        if graphene_info.context.instance.legacy_freshness_policy_killswitch_enabled():
            return None
        # Read policies through the workspace-merged node rather than the singular node's
        # snap, so a policy declared in a non-winning location is surfaced.
        if self._remote_node.legacy_freshness_policy:
            return get_freshness_info(
                asset_key=self._asset_node_snap.asset_key,
                data_time_resolver=graphene_info.context.data_time_resolver,
            )
        return None

    def resolve_freshnessPolicy(self, graphene_info: ResolveInfo) -> GrapheneFreshnessPolicy | None:
        if graphene_info.context.instance.legacy_freshness_policy_killswitch_enabled():
            return None
        legacy_freshness_policy = self._remote_node.legacy_freshness_policy
        if legacy_freshness_policy:
            return GrapheneFreshnessPolicy(legacy_freshness_policy)
        return None

    async def resolve_freshnessStatusInfo(
        self, graphene_info: ResolveInfo
    ) -> GrapheneFreshnessStatusInfo | None:
        from dagster_graphql.schema.asset_health import GrapheneAssetHealthFreshnessMeta

        if not self._remote_node.freshness_policy:
            return None

        freshness_status, freshness_status_metadata = await get_freshness_status_and_metadata(
            graphene_info.context, self._asset_node_snap.asset_key
        )
        return GrapheneFreshnessStatusInfo(
            freshnessStatus=freshness_status,
            freshnessStatusMetadata=GrapheneAssetHealthFreshnessMeta(
                lastMaterializedTimestamp=freshness_status_metadata.last_materialized_timestamp
            )
            if freshness_status_metadata
            else None,
        )

    def resolve_internalFreshnessPolicy(
        self, graphene_info: ResolveInfo
    ) -> GrapheneInternalFreshnessPolicy | None:
        freshness_policy = self._remote_node.freshness_policy
        if freshness_policy:
            return GrapheneInternalFreshnessPolicy.from_policy(freshness_policy)
        return None

    def resolve_autoMaterializePolicy(
        self, _graphene_info: ResolveInfo
    ) -> GrapheneAutoMaterializePolicy | None:
        if self._asset_node_snap.auto_materialize_policy:
            return GrapheneAutoMaterializePolicy(self._asset_node_snap.auto_materialize_policy)
        return None

    def resolve_automationCondition(
        self, _graphene_info: ResolveInfo
    ) -> GrapheneAutomationCondition | None:
        snap = self._asset_node_snap
        # Presence check only; `snap.automation_condition` would rebuild legacy rule-based
        # policies and get_ac_snapshot walks the whole tree, so both stay in the thunk.
        if snap.automation_condition_snapshot is None and snap.auto_materialize_policy is None:
            return None
        return GrapheneAutomationCondition(lambda: check.not_none(get_ac_snapshot(snap)))

    def resolve_targetingInstigators(
        self, graphene_info: ResolveInfo
    ) -> Sequence[GrapheneSensor | GrapheneSchedule]:
        if isinstance(self._remote_node, RemoteWorkspaceAssetNode):
            # global nodes have saved references to their targeting instigators
            schedules = [
                schedule
                for schedule_selector in self._remote_node.get_targeting_schedule_selectors()
                if (schedule := graphene_info.context.get_schedule(schedule_selector)) is not None
            ]
            sensors = [
                sensor
                for sensor_selector in self._remote_node.get_targeting_sensor_selectors()
                if (sensor := graphene_info.context.get_sensor(sensor_selector)) is not None
            ]

        else:
            # fallback to using the repository
            repo = graphene_info.context.get_repository(self._repository_selector)
            schedules = repo.get_schedules_targeting(self._asset_node_snap.asset_key)
            sensors = repo.get_sensors_targeting(self._asset_node_snap.asset_key)

        results = []
        for sensor in sensors:
            sensor_state = graphene_info.context.instance.get_instigator_state(
                sensor.get_remote_origin_id(),
                sensor.selector_id,
            )
            results.append(
                GrapheneSensor(
                    sensor,
                    sensor_state,
                )
            )

        for schedule in schedules:
            schedule_state = graphene_info.context.instance.get_instigator_state(
                schedule.get_remote_origin_id(),
                schedule.selector_id,
            )
            results.append(
                GrapheneSchedule(
                    schedule,
                    schedule_state,
                )
            )

        return results

    def _get_auto_materialize_remote_sensor(
        self, graphene_info: ResolveInfo
    ) -> RemoteSensor | None:
        repo = graphene_info.context.get_repository(self._repository_selector)
        asset_graph = repo.asset_graph

        asset_key = self._asset_node_snap.asset_key
        matching_sensors = [
            sensor
            for sensor in repo.get_sensors()
            if sensor.sensor_type == SensorType.AUTO_MATERIALIZE
            and asset_key in check.not_none(sensor.asset_selection).resolve(asset_graph)
        ]
        check.invariant(
            len(matching_sensors) <= 1,
            f"More than one automation policy sensor targeting asset key {asset_key}",
        )
        if not matching_sensors:
            return None

        return matching_sensors[0]

    def resolve_currentAutoMaterializeEvaluationId(self, graphene_info: ResolveInfo):
        from dagster._daemon.asset_daemon import get_current_evaluation_id

        instance = graphene_info.context.instance
        if instance.auto_materialize_use_sensors:
            sensor = self._get_auto_materialize_remote_sensor(graphene_info)
            if not sensor:
                return None

            return get_current_evaluation_id(
                graphene_info.context.instance, sensor.get_remote_origin()
            )
        else:
            return get_current_evaluation_id(graphene_info.context.instance, None)

    def resolve_lastAutoMaterializationEvaluationRecord(
        self, graphene_info: ResolveInfo, asOfEvaluationId: str | None = None
    ):
        schedule_storage = check.not_none(graphene_info.context.instance.schedule_storage)
        evaluation_records = schedule_storage.get_auto_materialize_asset_evaluations(
            key=self._asset_node_snap.asset_key,
            limit=1,
            cursor=int(asOfEvaluationId) + 1 if asOfEvaluationId else None,
        )
        if not evaluation_records:
            return None

        return GrapheneAutoMaterializeAssetEvaluationRecord(
            record=evaluation_records[0],
        )

    def resolve_backfillPolicy(self, _graphene_info: ResolveInfo) -> GrapheneBackfillPolicy | None:
        if self._asset_node_snap.backfill_policy:
            return GrapheneBackfillPolicy(self._asset_node_snap.backfill_policy)
        return None

    def resolve_jobNames(self, _graphene_info: ResolveInfo) -> Sequence[str]:
        return self._asset_node_snap.job_names

    def resolve_jobs(self, graphene_info: ResolveInfo) -> Sequence[GraphenePipeline]:
        job_names = self._asset_node_snap.job_names or []
        repo = graphene_info.context.get_repository(self._repository_selector)
        return [
            GraphenePipeline(repo.get_full_job(job_name))
            for job_name in job_names
            if repo.has_job(job_name)
        ]

    def resolve_isPartitioned(self, _graphene_info: ResolveInfo) -> bool:
        return self._asset_node_snap.partitions is not None

    def resolve_isMaterializable(self, _graphene_info: ResolveInfo) -> bool:
        return self._asset_node_snap.is_materializable

    def resolve_isObservable(self, _graphene_info: ResolveInfo) -> bool:
        return self._asset_node_snap.is_observable

    def resolve_isExecutable(self, _graphene_info: ResolveInfo) -> bool:
        return self._asset_node_snap.is_executable

    def resolve_isVirtual(self, _graphene_info: ResolveInfo) -> bool:
        return self._asset_node_snap.is_virtual

    def resolve_latestMaterializationByPartition(
        self,
        graphene_info: ResolveInfo,
        partitions: Sequence[str] | None = None,
    ) -> Sequence[GrapheneMaterializationEvent | None]:
        requested_partitions = partitions is not None
        # Count before building keys, so oversized time-window assets are rejected cheaply.
        num_partitions = (
            len(set(partitions))
            if partitions is not None
            else self._get_num_partitions(graphene_info)
        )
        max_partitions = get_latest_materialization_by_partition_max_partitions()
        usage_counters = graphene_info.context.usage_counters
        request_total = (
            usage_counters[_LATEST_MATERIALIZATION_BY_PARTITION_USAGE_KEY] + num_partitions
        )
        if request_total > max_partitions:
            raise DagsterRequestLimitExceededError(
                _latest_materialization_by_partition_limit_message(
                    self._asset_node_snap.asset_key.to_user_string(),
                    num_partitions,
                    request_total,
                    max_partitions,
                    requested_partitions=requested_partitions,
                )
            )
        usage_counters[_LATEST_MATERIALIZATION_BY_PARTITION_USAGE_KEY] = request_total

        if partitions is None:
            partitions = self._get_partition_keys(graphene_info)
        if not partitions:
            return []

        latest_storage_ids = sorted(
            (
                graphene_info.context.instance.event_log_storage.get_latest_storage_id_by_partition(
                    self._asset_node_snap.asset_key,
                    DagsterEventType.ASSET_MATERIALIZATION,
                    set(partitions),
                )
            ).values()
        )
        events_for_partitions = (
            get_asset_materializations(
                graphene_info,
                asset_key=self._asset_node_snap.asset_key,
                storage_ids=latest_storage_ids,
            )
            if latest_storage_ids
            else []
        )
        latest_materialization_by_partition = {
            event.dagster_event.step_materialization_data.materialization.partition: event
            for event in events_for_partitions
            if event.dagster_event
        }

        # return materializations in the same order as the provided partitions, None if
        # materialization does not exist
        ordered_materializations = [
            latest_materialization_by_partition.get(partition) for partition in partitions
        ]

        return [
            GrapheneMaterializationEvent(event=event) if event else None
            for event in ordered_materializations
        ]

    def resolve_latestRunForPartition(
        self,
        graphene_info: ResolveInfo,
        partition: str,
    ) -> GrapheneRun | None:
        planned_info = graphene_info.context.instance.get_latest_planned_materialization_info(
            asset_key=self._asset_node_snap.asset_key, partition=partition
        )
        if not planned_info:
            return None
        run_record = graphene_info.context.instance.get_run_record_by_id(planned_info.run_id)
        return GrapheneRun(run_record) if run_record else None

    async def resolve_assetPartitionStatuses(
        self, graphene_info: ResolveInfo
    ) -> Union[
        "GrapheneTimePartitionStatuses",
        "GrapheneDefaultPartitionStatuses",
        "GrapheneMultiPartitionStatuses",
    ]:
        partitions_def = (
            self._asset_node_snap.partitions.get_partitions_definition()
            if self._asset_node_snap.partitions
            else None
        )

        (
            materialized_partition_subset,
            failed_partition_subset,
            in_progress_subset,
        ) = await regenerate_and_check_partition_subsets(
            graphene_info.context,
            self._asset_node_snap,
            graphene_info.context.dynamic_partitions_loader,
        )

        return build_partition_statuses(
            graphene_info.context.dynamic_partitions_loader,
            materialized_partition_subset,
            failed_partition_subset,
            in_progress_subset,
            partitions_def,
        )

    async def resolve_partitionStats(
        self, graphene_info: ResolveInfo
    ) -> GraphenePartitionStats | None:
        partitions_snap = self._asset_node_snap.partitions
        if partitions_snap:
            with partition_loading_context(
                dynamic_partitions_store=graphene_info.context.dynamic_partitions_loader
            ):
                (
                    materialized_partition_subset,
                    failed_partition_subset,
                    in_progress_subset,
                ) = await regenerate_and_check_partition_subsets(
                    graphene_info.context,
                    self._asset_node_snap,
                    graphene_info.context.dynamic_partitions_loader,
                )

                if (
                    materialized_partition_subset is None
                    or failed_partition_subset is None
                    or in_progress_subset is None
                ):
                    check.failed("Expected partitions subset for a partitioned asset")

                failed_or_in_progress_subset = failed_partition_subset | in_progress_subset
                failed_and_not_in_progress_subset = failed_partition_subset - in_progress_subset

                materialized_and_not_failed_or_in_progress_subset = (
                    materialized_partition_subset - failed_or_in_progress_subset
                )

                return GraphenePartitionStats(
                    numMaterialized=len(materialized_and_not_failed_or_in_progress_subset),
                    numPartitions=partitions_snap.get_partitions_definition().get_num_partitions(),
                    numFailed=len(failed_and_not_in_progress_subset),
                    numMaterializing=len(in_progress_subset),
                )
        else:
            return None

    def resolve_metadata_entries(
        self, _graphene_info: ResolveInfo
    ) -> Sequence[GrapheneMetadataEntry]:
        return list(iterate_metadata_entries(self._asset_node_snap.metadata))

    def resolve_storageAddress(self, _graphene_info: ResolveInfo) -> GrapheneStorageAddress | None:
        address = TableMetadataSet.extract_storage_address(self._asset_node_snap.metadata)
        if address is None:
            return None
        return GrapheneStorageAddress(
            storageKind=address.storage_kind,
            tableName=address.table_name,
        )

    def resolve_isAutoCreatedStub(self, _graphene_info: ResolveInfo) -> bool:
        return (
            self._asset_node_snap.metadata.get(SYSTEM_METADATA_KEY_AUTO_CREATED_STUB_ASSET)
            is not None
        )

    def resolve_tags(self, _graphene_info: ResolveInfo) -> Sequence[GrapheneDefinitionTag]:
        return [
            GrapheneDefinitionTag(key, value)
            for key, value in (self._asset_node_snap.tags or {}).items()
        ]

    def resolve_kinds(self, _graphene_info: ResolveInfo) -> Sequence[str]:
        return GrapheneAssetNode._get_compute_kinds(self._asset_node_snap)

    @staticmethod
    def _get_compute_kinds(snap: AssetNodeSnap) -> list[str]:
        if snap.compute_kind:
            return [snap.compute_kind]
        return [
            key[len(KIND_PREFIX) :]
            for key in (snap.tags or {}).keys()
            if key.startswith(KIND_PREFIX)
        ]

    def resolve_op(
        self, graphene_info: ResolveInfo
    ) -> GrapheneSolidDefinition | GrapheneCompositeSolidDefinition | None:
        if not self.is_executable:
            return None
        job = self.get_remote_job(graphene_info)
        node_def_snap = self.get_node_definition_snap(graphene_info)
        if node_def_snap is None:
            return None

        if isinstance(node_def_snap, OpDefSnap):
            return GrapheneSolidDefinition(job, node_def_snap.name)

        if isinstance(node_def_snap, GraphDefSnap):
            return GrapheneCompositeSolidDefinition(job, node_def_snap.name)

        check.failed(f"Unknown solid definition type {type(node_def_snap)}")

    def resolve_opNames(self, _graphene_info: ResolveInfo) -> Sequence[str]:
        return self._asset_node_snap.op_names or []

    def resolve_opTags(self, graphene_info: ResolveInfo) -> Sequence[GrapheneDefinitionTag]:
        if not self.is_executable:
            return []
        node_def_snap = self.get_node_definition_snap(graphene_info)
        if node_def_snap is None:
            return []
        return [
            GrapheneDefinitionTag(key, value) for key, value in (node_def_snap.tags or {}).items()
        ]

    def resolve_graphName(self, _graphene_info: ResolveInfo) -> str | None:
        return self._asset_node_snap.graph_name

    def resolve_partitionKeysByDimension(
        self,
        graphene_info: ResolveInfo,
        startIdx: int | None = None,
        endIdx: int | None = None,
    ) -> Sequence[GrapheneDimensionPartitionKeys]:
        # startIdx is inclusive, endIdx is exclusive. Honored for time window and dynamic
        # partition definitions; static definitions ignore them and return every key.
        if not self._asset_node_snap.partitions:
            return []

        if self.is_multipartitioned():
            return [
                GrapheneDimensionPartitionKeys(
                    name=dimension.name,
                    get_partition_keys=partial(
                        self._get_partition_keys,
                        graphene_info,
                        dimension.partitions,
                        startIdx,
                        endIdx,
                    ),
                    type=GraphenePartitionDefinitionType.from_partition_def_data(
                        dimension.partitions
                    ),
                )
                for dimension in cast(
                    "MultiPartitionsSnap",
                    self._asset_node_snap.partitions,
                ).partition_dimensions
            ]

        return [
            GrapheneDimensionPartitionKeys(
                name="default",
                type=GraphenePartitionDefinitionType.from_partition_def_data(
                    self._asset_node_snap.partitions
                ),
                get_partition_keys=partial(
                    self._get_partition_keys,
                    graphene_info=graphene_info,
                    start_idx=startIdx,
                    end_idx=endIdx,
                ),
            )
        ]

    def resolve_partitionKeys(self, graphene_info: ResolveInfo) -> Sequence[str]:
        return self._get_partition_keys(graphene_info)

    def resolve_partitionKeyConnection(
        self,
        graphene_info: ResolveInfo,
        limit: int,
        ascending: bool,
        cursor: str | None = None,
    ) -> GraphenePartitionKeyConnection | None:
        if not self._remote_node.is_partitioned:
            return None

        partitions_def = self._get_partitions_def()
        context = PartitionLoadingContext(
            temporal_context=TemporalContext(
                effective_dt=get_current_datetime(),
                last_event_id=graphene_info.context.instance.event_log_storage.get_maximum_record_id(),
            ),
            dynamic_partitions_store=graphene_info.context.dynamic_partitions_loader,
        )
        results = partitions_def.get_paginated_partition_keys(
            context=context,
            limit=limit,
            ascending=ascending,
            cursor=cursor,
        )
        return GraphenePartitionKeyConnection(
            results=results.results,
            cursor=results.cursor,
            hasMore=results.has_more,
        )

    def resolve_partitionDefinition(
        self, _graphene_info: ResolveInfo
    ) -> GraphenePartitionDefinition | None:
        partitions_snap = self._asset_node_snap.partitions
        if partitions_snap:
            return GraphenePartitionDefinition(partitions_snap)
        return None

    def resolve_pools(self, _graphene_info: ResolveInfo) -> Sequence[str]:
        return sorted([pool for pool in self._asset_node_snap.pools or set()])

    def resolve_repository(self, graphene_info: ResolveInfo) -> "GrapheneRepository":
        return external.GrapheneRepository(self._repository_handle)

    def resolve_required_resources(
        self, graphene_info: ResolveInfo
    ) -> Sequence[GrapheneResourceRequirement]:
        if not self.is_executable:
            return []
        node_def_snap = self.get_node_definition_snap(graphene_info)
        if node_def_snap is None:
            return []
        all_unique_keys = self.get_required_resource_keys(graphene_info, node_def_snap)
        return [GrapheneResourceRequirement(key) for key in all_unique_keys]

    def resolve_type(
        self, graphene_info: ResolveInfo
    ) -> (
        Union[
            "GrapheneListDagsterType", "GrapheneNullableDagsterType", "GrapheneRegularDagsterType"
        ]
        | None
    ):
        selector = self._job_selector()
        node_def_snap = self.get_node_definition_snap(graphene_info)

        if selector is None or node_def_snap is None:
            return None

        def _get_dagster_type(key: str):
            return graphene_info.context.get_dagster_type(selector, key)

        def _get_config_type(key: str):
            return graphene_info.context.get_config_type(selector, key)

        output_name = self._asset_node_snap.output_name
        if output_name:
            for output_def in node_def_snap.output_def_snaps:
                if output_def.name == output_name:
                    return to_dagster_type(
                        get_dagster_type=_get_dagster_type,
                        get_config_type=_get_config_type,
                        dagster_type_key=output_def.dagster_type_key,
                    )
        return None

    def _get_partitions_def(self) -> PartitionsDefinition:
        if not self._asset_node_snap.partitions:
            check.failed("Asset node has no partitions definition")
        return self._asset_node_snap.partitions.get_partitions_definition()

    def _validate_partitions_existence(self) -> None:
        if not self._asset_node_snap.partitions:
            check.failed("Asset node has no partitions definition")

    def resolve_hasAssetChecks(self, graphene_info: ResolveInfo) -> bool:
        return bool(self._remote_node.check_keys)

    def resolve_assetCheckOrError(
        self,
        graphene_info: ResolveInfo,
        checkName: str,
    ) -> GrapheneAssetCheckOrError:
        validation_error = check_asset_checks_support(graphene_info, self._repository_handle)
        if validation_error:
            return validation_error  # ty: ignore[invalid-explicit-return]

        remote_check_nodes = graphene_info.context.asset_graph.get_checks_for_asset(
            self._asset_node_snap.asset_key
        )

        matching_node = next(
            iter(
                [
                    remote_check_node
                    for remote_check_node in remote_check_nodes
                    if remote_check_node.asset_check.name == checkName
                ]
            ),
            None,
        )
        if not matching_node:
            return GrapheneAssetCheckNotFoundError(  # ty: ignore[invalid-explicit-return]
                message=f"Asset check '{checkName}' not found for asset '{self._asset_node_snap.asset_key.to_user_string()}'"
            )
        return GrapheneAssetCheck(matching_node)  # ty: ignore[invalid-explicit-return]

    def resolve_assetChecksOrError(
        self,
        graphene_info: ResolveInfo,
        limit=None,
        pipeline: GraphenePipelineSelector | None = None,
    ) -> AssetChecksOrErrorUnion:
        remote_check_nodes = graphene_info.context.asset_graph.get_checks_for_asset(
            self._asset_node_snap.asset_key
        )
        if not remote_check_nodes:
            return GrapheneAssetChecks(checks=[])

        validation_error = check_asset_checks_support(graphene_info, self._repository_handle)
        if validation_error:
            return validation_error

        asset_check_support = graphene_info.context.instance.get_asset_check_support()
        if asset_check_support == AssetCheckInstanceSupport.NEEDS_MIGRATION:
            return GrapheneAssetCheckNeedsMigrationError(
                message="Asset checks require an instance migration. Run `dagster instance migrate`."
            )
        elif asset_check_support == AssetCheckInstanceSupport.NEEDS_AGENT_UPGRADE:
            return GrapheneAssetCheckNeedsAgentUpgradeError(
                "Asset checks require an agent upgrade to 1.5.0 or greater."  # ty: ignore[too-many-positional-arguments]
            )
        else:
            check.invariant(
                asset_check_support == AssetCheckInstanceSupport.SUPPORTED,
                f"Unexpected asset check support status {asset_check_support}",
            )

        library_versions = graphene_info.context.get_dagster_library_versions(
            self._repository_handle.location_name
        )
        code_location_version = (library_versions or {}).get("dagster")
        if code_location_version and version.parse(code_location_version) < version.parse("1.5"):
            return GrapheneAssetCheckNeedsUserCodeUpgrade(
                message=(
                    "Asset checks require dagster>=1.5. Upgrade your dagster"
                    " version for this code location."
                )
            )
        if pipeline:
            remote_check_nodes = [
                node
                for node in remote_check_nodes
                if node.handle.location_name == pipeline.repositoryLocationName
                and node.handle.repository_name == pipeline.repositoryName
                and pipeline.pipelineName in node.asset_check.job_names
            ]

        if limit:
            remote_check_nodes = remote_check_nodes[:limit]

        return GrapheneAssetChecks(
            checks=[
                GrapheneAssetCheck(remote_check_node) for remote_check_node in remote_check_nodes
            ]
        )

    @staticmethod
    def to_manifest_dict(
        snap: AssetNodeSnap,
        repository_handle: RepositoryHandle,
        graphene_info: ResolveInfo,
        asset_graph_differ: AssetGraphDiffer | None,
        *,
        has_asset_checks: bool,
    ) -> dict:
        from dagster_graphql.implementation.fetch_assets import get_unique_asset_id
        from dagster_graphql.implementation.utils import has_permission_for_location_or_owners

        location_name = repository_handle.location_name
        repo_name = repository_handle.repository_name
        owners = snap.owners or []

        partition_def = (
            GraphenePartitionDefinition.to_manifest_dict(snap.partitions)
            if snap.partitions
            else None
        )
        freshness_policy = (
            GrapheneInternalFreshnessPolicy.to_manifest_dict(snap.freshness_policy)
            if snap.freshness_policy
            else None
        )
        automation_condition = GrapheneAutomationCondition.to_manifest_dict(snap)
        changed_reasons = (
            [r.value for r in asset_graph_differ.get_changes_for_asset(snap.asset_key)]
            if asset_graph_differ is not None
            else []
        )
        storage_address_dict = GrapheneStorageAddress.to_manifest_dict(snap.metadata)

        return {
            "__typename": "AssetNode",
            "id": "r." + get_unique_asset_id(snap.asset_key, location_name, repo_name),
            "graphName": snap.graph_name,
            "dependencyKeys": [
                GrapheneAssetKey.to_manifest_dict(dep.parent_asset_key) for dep in snap.parent_edges
            ],
            "changedReasons": changed_reasons,
            "groupName": snap.group_name,
            "opNames": snap.op_names,
            "isMaterializable": snap.is_materializable,
            "isObservable": snap.is_observable,
            "isExecutable": snap.is_executable,
            "isPartitioned": snap.partitions is not None,
            "isAutoCreatedStub": snap.metadata.get(SYSTEM_METADATA_KEY_AUTO_CREATED_STUB_ASSET)
            is not None,
            "hasAssetChecks": has_asset_checks,
            "computeKind": snap.compute_kind,
            "hasMaterializePermission": has_permission_for_location_or_owners(
                graphene_info, Permissions.LAUNCH_PIPELINE_EXECUTION, owners, location_name
            ),
            "hasWipePermission": has_permission_for_location_or_owners(
                graphene_info, Permissions.WIPE_ASSETS, owners, location_name
            ),
            "hasReportRunlessAssetEventPermission": has_permission_for_location_or_owners(
                graphene_info, Permissions.REPORT_RUNLESS_ASSET_EVENTS, owners, location_name
            ),
            "assetKey": GrapheneAssetKey.to_manifest_dict(snap.asset_key),
            "internalFreshnessPolicy": freshness_policy,
            "partitionDefinition": partition_def,
            "automationCondition": automation_condition,
            "description": (
                snap.description[: get_manifest_description_max_chars()]
                if snap.description is not None
                else None
            ),
            "owners": [GrapheneAssetOwner.to_manifest_dict(o) for o in owners],
            "tags": [
                GrapheneDefinitionTag.to_manifest_dict(k, v) for k, v in (snap.tags or {}).items()
            ],
            "jobNames": snap.job_names,
            "kinds": GrapheneAssetNode._get_compute_kinds(snap),
            "storageAddress": storage_address_dict,
        }


class GrapheneAssetGroup(graphene.ObjectType):
    id = graphene.NonNull(graphene.String)
    groupName = graphene.NonNull(graphene.String)
    assetKeys = non_null_list(GrapheneAssetKey)

    class Meta:
        name = "AssetGroup"


class GrapheneCodeLocation(graphene.ObjectType):
    class Meta:
        name = "CodeLocation"

    repositoryName = graphene.NonNull(graphene.String)
    repositoryLocationName = graphene.NonNull(graphene.String)


class GrapheneDefinitionGroup(graphene.ObjectType):
    class Meta:
        name = "DefinitionGroup"

    groupName = graphene.NonNull(graphene.String)
    repositoryName = graphene.NonNull(graphene.String)
    repositoryLocationName = graphene.NonNull(graphene.String)


class GrapheneAssetNodeOrError(graphene.Union):
    class Meta:
        types = (GrapheneAssetNode, GrapheneAssetNotFoundError)
        name = "AssetNodeOrError"
