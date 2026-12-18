// Generated GraphQL builders, do not edit manually.

import {AssetCheckCanExecuteIndividually} from './types';
import {AssetCheckExecutionResolvedStatus} from './types';
import {AssetCheckPartitionRangeStatus} from './types';
import {AssetCheckSeverity} from './types';
import {AssetConditionEvaluationStatus} from './types';
import {AssetEventHistoryEventTypeSelector} from './types';
import {AssetEventType} from './types';
import {AssetHealthStatus} from './types';
import {AssetMaterializationFailureReason} from './types';
import {AssetMaterializationFailureType} from './types';
import {AutoMaterializeDecisionType} from './types';
import {AutoMaterializePolicyType} from './types';
import {BackfillPolicyType} from './types';
import {BulkActionStatus} from './types';
import {ChangeReason} from './types';
import {ConfiguredValueType} from './types';
import {DagsterEventType} from './types';
import {DefinitionsSource} from './types';
import {DefsStateManagementType} from './types';
import {DynamicPartitionsRequestType} from './types';
import {EnvVarConsumerType} from './types';
import {ErrorSource} from './types';
import {EvaluationErrorReason} from './types';
import {InstigationStatus} from './types';
import {InstigationTickStatus} from './types';
import {InstigationType} from './types';
import {LocationStateChangeEventType} from './types';
import {LogLevel} from './types';
import {NestedResourceType} from './types';
import {ObjectStoreOperationType} from './types';
import {PartitionDefinitionType} from './types';
import {PartitionRangeStatus} from './types';
import {ReexecutionStrategy} from './types';
import {RepositoryLocationLoadStatus} from './types';
import {RunStatus} from './types';
import {RunsFeedView} from './types';
import {ScheduleStatus} from './types';
import {SensorType} from './types';
import {StaleCauseCategory} from './types';
import {StaleStatus} from './types';
import {StepEventStatus} from './types';
import {StepKind} from './types';
import {TerminateRunPolicy} from './types';
type Maybe<T> = T | null;
type InputMaybe<T> = Maybe<T>;
/** All built-in and custom scalars, mapped to their actual values */
type Scalars = {
  ID: {input: string; output: string};
  String: {input: string; output: string};
  Boolean: {input: boolean; output: boolean};
  Int: {input: number; output: number};
  Float: {input: number; output: number};
  GenericScalar: {input: any; output: any};
  JsonSchema: {input: any; output: any};
  RunConfigData: {input: any; output: any};
};

type AddDynamicPartitionResult =
  | AddDynamicPartitionSuccess
  | DuplicateDynamicPartitionError
  | PythonError
  | UnauthorizedError;

type AddDynamicPartitionSuccess = {
  __typename: 'AddDynamicPartitionSuccess';
  partitionKey: Scalars['String']['output'];
  partitionsDefName: Scalars['String']['output'];
};

type AlertFailureEvent = MessageEvent &
  RunEvent & {
    __typename: 'AlertFailureEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type AlertStartEvent = MessageEvent &
  RunEvent & {
    __typename: 'AlertStartEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type AlertSuccessEvent = MessageEvent &
  RunEvent & {
    __typename: 'AlertSuccessEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type AppManagedComponent = {
  __typename: 'AppManagedComponent';
  attributes: Scalars['String']['output'];
  componentId: Scalars['String']['output'];
  componentType: Scalars['String']['output'];
};

type AppManagedComponentValidationError = {
  __typename: 'AppManagedComponentValidationError';
  componentId: Scalars['String']['output'];
  errors: Array<Scalars['String']['output']>;
  message: Scalars['String']['output'];
};

type AppManagedComponents = {
  __typename: 'AppManagedComponents';
  components: Array<AppManagedComponent>;
  locationName: Scalars['String']['output'];
};

type AppManagedComponentsOrError = AppManagedComponents | PythonError;

type ArrayConfigType = ConfigType &
  WrappingConfigType & {
    __typename: 'ArrayConfigType';
    description: Maybe<Scalars['String']['output']>;
    isSelector: Scalars['Boolean']['output'];
    key: Scalars['String']['output'];
    ofType:
      | ArrayConfigType
      | CompositeConfigType
      | EnumConfigType
      | MapConfigType
      | NullableConfigType
      | RegularConfigType
      | ScalarUnionConfigType;
    recursiveConfigTypes: Array<
      | ArrayConfigType
      | CompositeConfigType
      | EnumConfigType
      | MapConfigType
      | NullableConfigType
      | RegularConfigType
      | ScalarUnionConfigType
    >;
    typeParamKeys: Array<Scalars['String']['output']>;
  };

type Asset = {
  __typename: 'Asset';
  assetEventHistory: AssetResultEventHistoryConnection;
  assetHealth: Maybe<AssetHealth>;
  assetMaterializations: Array<MaterializationEvent>;
  assetObservations: Array<ObservationEvent>;
  definition: Maybe<AssetNode>;
  freshnessStatusChangedTimestamp: Maybe<Scalars['Float']['output']>;
  hasDefinitionOrRecord: Scalars['Boolean']['output'];
  id: Scalars['String']['output'];
  key: AssetKey;
  latestEventSortKey: Maybe<Scalars['ID']['output']>;
  latestFailedToMaterializeTimestamp: Maybe<Scalars['Float']['output']>;
  latestMaterializationTimestamp: Maybe<Scalars['Float']['output']>;
  latestObservationTimestamp: Maybe<Scalars['Float']['output']>;
};

type AssetAssetEventHistoryArgs = {
  afterTimestampMillis?: InputMaybe<Scalars['String']['input']>;
  beforeTimestampMillis?: InputMaybe<Scalars['String']['input']>;
  cursor?: InputMaybe<Scalars['String']['input']>;
  eventTypeSelectors: Array<AssetEventHistoryEventTypeSelector>;
  limit: Scalars['Int']['input'];
  partitions?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetAssetMaterializationsArgs = {
  afterTimestampMillis?: InputMaybe<Scalars['String']['input']>;
  beforeTimestampMillis?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  partitions?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetAssetObservationsArgs = {
  afterTimestampMillis?: InputMaybe<Scalars['String']['input']>;
  beforeTimestampMillis?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  partitions?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetBackfillData = {
  __typename: 'AssetBackfillData';
  assetBackfillStatuses: Array<AssetBackfillStatus>;
  rootTargetedPartitions: Maybe<AssetBackfillTargetPartitions>;
};

type AssetBackfillPreviewParams = {
  allPartitions?: InputMaybe<Scalars['Boolean']['input']>;
  assetSelection: Array<AssetKeyInput>;
  includeMissingUpstream?: InputMaybe<Scalars['Boolean']['input']>;
  partitionNames?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetBackfillStatus = AssetPartitionsStatusCounts | UnpartitionedAssetStatus;

type AssetBackfillTargetPartitions = {
  __typename: 'AssetBackfillTargetPartitions';
  partitionKeys: Maybe<Array<Scalars['String']['output']>>;
  ranges: Maybe<Array<PartitionKeyRange>>;
};

type AssetCheck = {
  __typename: 'AssetCheck';
  additionalAssetKeys: Array<AssetKey>;
  assetKey: AssetKey;
  automationCondition: Maybe<AutomationCondition>;
  blocking: Scalars['Boolean']['output'];
  canExecuteIndividually: AssetCheckCanExecuteIndividually;
  description: Maybe<Scalars['String']['output']>;
  executionForLatestMaterialization: Maybe<AssetCheckExecution>;
  jobNames: Array<Scalars['String']['output']>;
  name: Scalars['String']['output'];
  partitionDefinition: Maybe<PartitionDefinition>;
  partitionKeysByDimension: Array<DimensionPartitionKeys>;
  partitionStatuses: Maybe<AssetCheckPartitionStatuses>;
};

type AssetCheckPartitionKeysByDimensionArgs = {
  endIdx?: InputMaybe<Scalars['Int']['input']>;
  startIdx?: InputMaybe<Scalars['Int']['input']>;
};

export {AssetCheckCanExecuteIndividually};

type AssetCheckDefaultPartitionStatuses = {
  __typename: 'AssetCheckDefaultPartitionStatuses';
  executionFailedPartitions: Array<Scalars['String']['output']>;
  failedPartitions: Array<Scalars['String']['output']>;
  inProgressPartitions: Array<Scalars['String']['output']>;
  skippedPartitions: Array<Scalars['String']['output']>;
  succeededPartitions: Array<Scalars['String']['output']>;
};

type AssetCheckEvaluation = {
  __typename: 'AssetCheckEvaluation';
  assetKey: AssetKey;
  checkName: Scalars['String']['output'];
  description: Maybe<Scalars['String']['output']>;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  partition: Maybe<Scalars['String']['output']>;
  severity: AssetCheckSeverity;
  success: Scalars['Boolean']['output'];
  targetMaterialization: Maybe<AssetCheckEvaluationTargetMaterializationData>;
  timestamp: Scalars['Float']['output'];
};

type AssetCheckEvaluationEvent = MessageEvent &
  StepEvent & {
    __typename: 'AssetCheckEvaluationEvent';
    evaluation: AssetCheckEvaluation;
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type AssetCheckEvaluationPlannedEvent = MessageEvent &
  StepEvent & {
    __typename: 'AssetCheckEvaluationPlannedEvent';
    assetKey: AssetKey;
    checkName: Scalars['String']['output'];
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type AssetCheckEvaluationTargetMaterializationData = {
  __typename: 'AssetCheckEvaluationTargetMaterializationData';
  runId: Scalars['String']['output'];
  storageId: Scalars['ID']['output'];
  timestamp: Scalars['Float']['output'];
};

type AssetCheckExecution = {
  __typename: 'AssetCheckExecution';
  evaluation: Maybe<AssetCheckEvaluation>;
  id: Scalars['String']['output'];
  partition: Maybe<Scalars['String']['output']>;
  run: Maybe<Run>;
  runId: Scalars['String']['output'];
  status: AssetCheckExecutionResolvedStatus;
  stepKey: Maybe<Scalars['String']['output']>;
  timestamp: Scalars['Float']['output'];
};

export {AssetCheckExecutionResolvedStatus};

type AssetCheckHandleInput = {
  assetKey: AssetKeyInput;
  name: Scalars['String']['input'];
};

type AssetCheckMultiPartitionRangeStatuses = {
  __typename: 'AssetCheckMultiPartitionRangeStatuses';
  primaryDimEndKey: Scalars['String']['output'];
  primaryDimEndTime: Maybe<Scalars['Float']['output']>;
  primaryDimStartKey: Scalars['String']['output'];
  primaryDimStartTime: Maybe<Scalars['Float']['output']>;
  secondaryDim: AssetCheckPartitionStatus1D;
};

type AssetCheckMultiPartitionStatuses = {
  __typename: 'AssetCheckMultiPartitionStatuses';
  primaryDimensionName: Scalars['String']['output'];
  ranges: Array<AssetCheckMultiPartitionRangeStatuses>;
};

type AssetCheckNeedsAgentUpgradeError = Error & {
  __typename: 'AssetCheckNeedsAgentUpgradeError';
  message: Scalars['String']['output'];
};

type AssetCheckNeedsMigrationError = Error & {
  __typename: 'AssetCheckNeedsMigrationError';
  message: Scalars['String']['output'];
};

type AssetCheckNeedsUserCodeUpgrade = Error & {
  __typename: 'AssetCheckNeedsUserCodeUpgrade';
  message: Scalars['String']['output'];
};

type AssetCheckNotFoundError = Error & {
  __typename: 'AssetCheckNotFoundError';
  message: Scalars['String']['output'];
};

type AssetCheckOrError =
  | AssetCheck
  | AssetCheckNeedsAgentUpgradeError
  | AssetCheckNeedsMigrationError
  | AssetCheckNeedsUserCodeUpgrade
  | AssetCheckNotFoundError;

export {AssetCheckPartitionRangeStatus};

type AssetCheckPartitionStatus1D =
  | AssetCheckDefaultPartitionStatuses
  | AssetCheckTimePartitionStatuses;

type AssetCheckPartitionStatuses =
  | AssetCheckDefaultPartitionStatuses
  | AssetCheckMultiPartitionStatuses
  | AssetCheckTimePartitionStatuses;

export {AssetCheckSeverity};

type AssetCheckTimePartitionRangeStatus = {
  __typename: 'AssetCheckTimePartitionRangeStatus';
  endKey: Scalars['String']['output'];
  endTime: Scalars['Float']['output'];
  startKey: Scalars['String']['output'];
  startTime: Scalars['Float']['output'];
  status: AssetCheckPartitionRangeStatus;
};

type AssetCheckTimePartitionStatuses = {
  __typename: 'AssetCheckTimePartitionStatuses';
  ranges: Array<AssetCheckTimePartitionRangeStatus>;
};

type AssetCheckhandle = {
  __typename: 'AssetCheckhandle';
  assetKey: AssetKey;
  name: Scalars['String']['output'];
};

type AssetChecks = {
  __typename: 'AssetChecks';
  checks: Array<AssetCheck>;
};

type AssetChecksOrError =
  | AssetCheckNeedsAgentUpgradeError
  | AssetCheckNeedsMigrationError
  | AssetCheckNeedsUserCodeUpgrade
  | AssetChecks;

type AssetConditionEvaluation = {
  __typename: 'AssetConditionEvaluation';
  evaluationNodes: Array<AssetConditionEvaluationNode>;
  rootUniqueId: Scalars['String']['output'];
};

type AssetConditionEvaluationNode =
  | PartitionedAssetConditionEvaluationNode
  | SpecificPartitionAssetConditionEvaluationNode
  | UnpartitionedAssetConditionEvaluationNode;

type AssetConditionEvaluationRecord = {
  __typename: 'AssetConditionEvaluationRecord';
  assetKey: Maybe<AssetKey>;
  endTimestamp: Maybe<Scalars['Float']['output']>;
  entityKey: EntityKey;
  evaluation: AssetConditionEvaluation;
  evaluationId: Scalars['ID']['output'];
  evaluationNodes: Array<AutomationConditionEvaluationNode>;
  id: Scalars['ID']['output'];
  isLegacy: Scalars['Boolean']['output'];
  numRequested: Maybe<Scalars['Int']['output']>;
  rootUniqueId: Scalars['String']['output'];
  runIds: Array<Scalars['String']['output']>;
  startTimestamp: Maybe<Scalars['Float']['output']>;
  timestamp: Scalars['Float']['output'];
};

type AssetConditionEvaluationRecords = {
  __typename: 'AssetConditionEvaluationRecords';
  records: Array<AssetConditionEvaluationRecord>;
};

type AssetConditionEvaluationRecordsOrError =
  | AssetConditionEvaluationRecords
  | AutoMaterializeAssetEvaluationNeedsMigrationError;

export {AssetConditionEvaluationStatus};

type AssetConnection = {
  __typename: 'AssetConnection';
  cursor: Maybe<Scalars['String']['output']>;
  nodes: Array<Asset>;
};

type AssetDependency = {
  __typename: 'AssetDependency';
  asset: AssetNode;
  partitionMapping: Maybe<PartitionMapping>;
};

export {AssetEventHistoryEventTypeSelector};

export {AssetEventType};

type AssetFreshnessInfo = {
  __typename: 'AssetFreshnessInfo';
  currentLagMinutes: Maybe<Scalars['Float']['output']>;
  currentMinutesLate: Maybe<Scalars['Float']['output']>;
  latestMaterializationMinutesLate: Maybe<Scalars['Float']['output']>;
};

type AssetGroup = {
  __typename: 'AssetGroup';
  assetKeys: Array<AssetKey>;
  groupName: Scalars['String']['output'];
  id: Scalars['String']['output'];
};

type AssetGroupSelector = {
  groupName: Scalars['String']['input'];
  repositoryLocationName: Scalars['String']['input'];
  repositoryName: Scalars['String']['input'];
};

type AssetHealth = {
  __typename: 'AssetHealth';
  assetChecksStatus: AssetHealthStatus;
  assetChecksStatusMetadata: Maybe<AssetHealthCheckMeta>;
  assetHealth: AssetHealthStatus;
  freshnessStatus: AssetHealthStatus;
  freshnessStatusMetadata: Maybe<AssetHealthFreshnessMeta>;
  materializationStatus: AssetHealthStatus;
  materializationStatusMetadata: Maybe<AssetHealthMaterializationMeta>;
};

type AssetHealthCheckDegradedMeta = {
  __typename: 'AssetHealthCheckDegradedMeta';
  numFailedChecks: Scalars['Int']['output'];
  numWarningChecks: Scalars['Int']['output'];
  totalNumChecks: Scalars['Int']['output'];
};

type AssetHealthCheckMeta =
  | AssetHealthCheckDegradedMeta
  | AssetHealthCheckUnknownMeta
  | AssetHealthCheckWarningMeta;

type AssetHealthCheckUnknownMeta = {
  __typename: 'AssetHealthCheckUnknownMeta';
  numNotExecutedChecks: Scalars['Int']['output'];
  totalNumChecks: Scalars['Int']['output'];
};

type AssetHealthCheckWarningMeta = {
  __typename: 'AssetHealthCheckWarningMeta';
  numWarningChecks: Scalars['Int']['output'];
  totalNumChecks: Scalars['Int']['output'];
};

type AssetHealthFreshnessMeta = {
  __typename: 'AssetHealthFreshnessMeta';
  lastMaterializedTimestamp: Maybe<Scalars['Float']['output']>;
};

type AssetHealthMaterializationDegradedNotPartitionedMeta = {
  __typename: 'AssetHealthMaterializationDegradedNotPartitionedMeta';
  failedRunId: Maybe<Scalars['String']['output']>;
};

type AssetHealthMaterializationDegradedPartitionedMeta = {
  __typename: 'AssetHealthMaterializationDegradedPartitionedMeta';
  latestFailedRunId: Maybe<Scalars['String']['output']>;
  latestRunId: Maybe<Scalars['String']['output']>;
  numFailedPartitions: Scalars['Int']['output'];
  numMissingPartitions: Scalars['Int']['output'];
  totalNumPartitions: Scalars['Int']['output'];
};

type AssetHealthMaterializationHealthyPartitionedMeta = {
  __typename: 'AssetHealthMaterializationHealthyPartitionedMeta';
  latestRunId: Maybe<Scalars['String']['output']>;
  numMissingPartitions: Scalars['Int']['output'];
  totalNumPartitions: Scalars['Int']['output'];
};

type AssetHealthMaterializationMeta =
  | AssetHealthMaterializationDegradedNotPartitionedMeta
  | AssetHealthMaterializationDegradedPartitionedMeta
  | AssetHealthMaterializationHealthyPartitionedMeta
  | AssetHealthMaterializationWarningNotPartitionedMeta
  | AssetHealthMaterializationWarningPartitionedMeta;

type AssetHealthMaterializationWarningNotPartitionedMeta = {
  __typename: 'AssetHealthMaterializationWarningNotPartitionedMeta';
  failedRunId: Maybe<Scalars['String']['output']>;
};

type AssetHealthMaterializationWarningPartitionedMeta = {
  __typename: 'AssetHealthMaterializationWarningPartitionedMeta';
  latestFailedRunId: Maybe<Scalars['String']['output']>;
  latestRunId: Maybe<Scalars['String']['output']>;
  numMissingPartitions: Scalars['Int']['output'];
  numUpForRetryPartitions: Scalars['Int']['output'];
  totalNumPartitions: Scalars['Int']['output'];
};

export {AssetHealthStatus};

type AssetJobKey = {
  __typename: 'AssetJobKey';
  jobName: Scalars['String']['output'];
};

type AssetJobKeyInput = {
  jobName: Scalars['String']['input'];
};

type AssetKey = {
  __typename: 'AssetKey';
  path: Array<Scalars['String']['output']>;
};

type AssetKeyInput = {
  path: Array<Scalars['String']['input']>;
};

type AssetLatestInfo = {
  __typename: 'AssetLatestInfo';
  assetKey: AssetKey;
  id: Scalars['ID']['output'];
  inProgressRunIds: Array<Scalars['String']['output']>;
  latestMaterialization: Maybe<MaterializationEvent>;
  latestRun: Maybe<Run>;
  unstartedRunIds: Array<Scalars['String']['output']>;
};

type AssetLineageInfo = {
  __typename: 'AssetLineageInfo';
  assetKey: AssetKey;
  partitions: Array<Scalars['String']['output']>;
};

export {AssetMaterializationFailureReason};

export {AssetMaterializationFailureType};

type AssetMaterializationPlannedEvent = MessageEvent &
  RunEvent & {
    __typename: 'AssetMaterializationPlannedEvent';
    assetKey: Maybe<AssetKey>;
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    runOrError: RunOrError;
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type AssetMetadataEntry = MetadataEntry & {
  __typename: 'AssetMetadataEntry';
  assetKey: AssetKey;
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
};

type AssetNode = {
  __typename: 'AssetNode';
  assetCheckOrError: AssetCheckOrError;
  assetChecksOrError: AssetChecksOrError;
  assetKey: AssetKey;
  assetMaterializationUsedData: Array<MaterializationUpstreamDataVersion>;
  assetMaterializations: Array<MaterializationEvent>;
  assetObservations: Array<ObservationEvent>;
  assetPartitionStatuses: AssetPartitionStatuses;
  assetsForSameStorageAddress: Array<AssetNode>;
  autoMaterializePolicy: Maybe<AutoMaterializePolicy>;
  automationCondition: Maybe<AutomationCondition>;
  backfillPolicy: Maybe<BackfillPolicy>;
  changedReasons: Array<ChangeReason>;
  computeKind: Maybe<Scalars['String']['output']>;
  configField: Maybe<ConfigTypeField>;
  currentAutoMaterializeEvaluationId: Maybe<Scalars['ID']['output']>;
  dataVersion: Maybe<Scalars['String']['output']>;
  dataVersionByPartition: Array<Maybe<Scalars['String']['output']>>;
  dependedBy: Array<AssetDependency>;
  dependedByKeys: Array<AssetKey>;
  dependencies: Array<AssetDependency>;
  dependencyKeys: Array<AssetKey>;
  description: Maybe<Scalars['String']['output']>;
  freshnessInfo: Maybe<AssetFreshnessInfo>;
  freshnessPolicy: Maybe<FreshnessPolicy>;
  freshnessStatusInfo: Maybe<FreshnessStatusInfo>;
  graphName: Maybe<Scalars['String']['output']>;
  groupName: Scalars['String']['output'];
  hasAssetChecks: Scalars['Boolean']['output'];
  hasMaterializePermission: Scalars['Boolean']['output'];
  hasReportRunlessAssetEventPermission: Scalars['Boolean']['output'];
  hasWipePermission: Scalars['Boolean']['output'];
  id: Scalars['ID']['output'];
  internalFreshnessPolicy: Maybe<InternalFreshnessPolicy>;
  isAutoCreatedStub: Scalars['Boolean']['output'];
  isExecutable: Scalars['Boolean']['output'];
  isMaterializable: Scalars['Boolean']['output'];
  isObservable: Scalars['Boolean']['output'];
  isPartitioned: Scalars['Boolean']['output'];
  isVirtual: Scalars['Boolean']['output'];
  jobNames: Array<Scalars['String']['output']>;
  jobs: Array<Pipeline>;
  kinds: Array<Scalars['String']['output']>;
  lastAutoMaterializationEvaluationRecord: Maybe<AutoMaterializeAssetEvaluationRecord>;
  latestMaterializationByPartition: Array<Maybe<MaterializationEvent>>;
  latestRunForPartition: Maybe<Run>;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  op: Maybe<SolidDefinition>;
  opName: Maybe<Scalars['String']['output']>;
  opNames: Array<Scalars['String']['output']>;
  opTags: Array<DefinitionTag>;
  opVersion: Maybe<Scalars['String']['output']>;
  owners: Array<AssetOwner>;
  partitionDefinition: Maybe<PartitionDefinition>;
  partitionKeyConnection: Maybe<PartitionKeyConnection>;
  partitionKeys: Array<Scalars['String']['output']>;
  partitionKeysByDimension: Array<DimensionPartitionKeys>;
  partitionStats: Maybe<PartitionStats>;
  pools: Array<Scalars['String']['output']>;
  repository: Repository;
  requiredResources: Array<ResourceRequirement>;
  staleCauses: Array<StaleCause>;
  staleCausesByPartition: Maybe<Array<Array<StaleCause>>>;
  staleStatus: Maybe<StaleStatus>;
  staleStatusByPartition: Array<StaleStatus>;
  storageAddress: Maybe<StorageAddress>;
  tags: Array<DefinitionTag>;
  targetingInstigators: Array<Instigator>;
  type: Maybe<ListDagsterType | NullableDagsterType | RegularDagsterType>;
};

type AssetNodeAssetCheckOrErrorArgs = {
  checkName: Scalars['String']['input'];
};

type AssetNodeAssetChecksOrErrorArgs = {
  limit?: InputMaybe<Scalars['Int']['input']>;
  pipeline?: InputMaybe<PipelineSelector>;
};

type AssetNodeAssetMaterializationUsedDataArgs = {
  timestampMillis: Scalars['String']['input'];
};

type AssetNodeAssetMaterializationsArgs = {
  beforeTimestampMillis?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  partitions?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetNodeAssetObservationsArgs = {
  beforeTimestampMillis?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  partitions?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetNodeDataVersionArgs = {
  partition?: InputMaybe<Scalars['String']['input']>;
};

type AssetNodeDataVersionByPartitionArgs = {
  partitions?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetNodeDescriptionArgs = {
  characterLimit?: InputMaybe<Scalars['Int']['input']>;
};

type AssetNodeLastAutoMaterializationEvaluationRecordArgs = {
  asOfEvaluationId?: InputMaybe<Scalars['ID']['input']>;
};

type AssetNodeLatestMaterializationByPartitionArgs = {
  partitions?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetNodeLatestRunForPartitionArgs = {
  partition: Scalars['String']['input'];
};

type AssetNodePartitionKeyConnectionArgs = {
  ascending: Scalars['Boolean']['input'];
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit: Scalars['Int']['input'];
};

type AssetNodePartitionKeysByDimensionArgs = {
  endIdx?: InputMaybe<Scalars['Int']['input']>;
  startIdx?: InputMaybe<Scalars['Int']['input']>;
};

type AssetNodeStaleCausesArgs = {
  partition?: InputMaybe<Scalars['String']['input']>;
};

type AssetNodeStaleCausesByPartitionArgs = {
  partitions?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetNodeStaleStatusArgs = {
  partition?: InputMaybe<Scalars['String']['input']>;
};

type AssetNodeStaleStatusByPartitionArgs = {
  partitions?: InputMaybe<Array<Scalars['String']['input']>>;
};

type AssetNodeConnection = {
  __typename: 'AssetNodeConnection';
  cursor: Maybe<Scalars['String']['output']>;
  hasMore: Scalars['Boolean']['output'];
  nodes: Array<AssetNode>;
};

type AssetNodeDefinitionCollision = {
  __typename: 'AssetNodeDefinitionCollision';
  assetKey: AssetKey;
  repositories: Array<Repository>;
};

type AssetNodeOrError = AssetNode | AssetNotFoundError;

type AssetNotFoundError = Error & {
  __typename: 'AssetNotFoundError';
  message: Scalars['String']['output'];
};

type AssetOrError = Asset | AssetNotFoundError;

type AssetOwner = TeamAssetOwner | UserAssetOwner;

type AssetPartitionRange = {
  __typename: 'AssetPartitionRange';
  assetKey: AssetKey;
  partitionRange: Maybe<PartitionRange>;
};

type AssetPartitionStatuses =
  | DefaultPartitionStatuses
  | MultiPartitionStatuses
  | TimePartitionStatuses;

type AssetPartitions = {
  __typename: 'AssetPartitions';
  assetKey: AssetKey;
  partitions: Maybe<AssetBackfillTargetPartitions>;
};

type AssetPartitionsStatusCounts = {
  __typename: 'AssetPartitionsStatusCounts';
  assetKey: AssetKey;
  numPartitionsFailed: Scalars['Int']['output'];
  numPartitionsInProgress: Scalars['Int']['output'];
  numPartitionsMaterialized: Scalars['Int']['output'];
  numPartitionsTargeted: Scalars['Int']['output'];
};

type AssetRecord = {
  __typename: 'AssetRecord';
  id: Scalars['String']['output'];
  key: AssetKey;
};

type AssetRecordConnection = {
  __typename: 'AssetRecordConnection';
  assets: Array<AssetRecord>;
  cursor: Maybe<Scalars['String']['output']>;
};

type AssetRecordsOrError = AssetRecordConnection | PythonError;

type AssetResultEventHistoryConnection = {
  __typename: 'AssetResultEventHistoryConnection';
  cursor: Scalars['String']['output'];
  results: Array<AssetResultEventType>;
};

type AssetResultEventType = FailedToMaterializeEvent | MaterializationEvent | ObservationEvent;

type AssetSelection = {
  __typename: 'AssetSelection';
  assetChecks: Array<AssetCheckhandle>;
  assetKeys: Array<AssetKey>;
  assetSelectionString: Maybe<Scalars['String']['output']>;
  assets: Array<Asset>;
  assetsOrError: AssetsOrError;
};

type AssetWipeMutationResult =
  | AssetNotFoundError
  | AssetWipeSuccess
  | PythonError
  | UnauthorizedError
  | UnsupportedOperationError;

type AssetWipeSuccess = {
  __typename: 'AssetWipeSuccess';
  assetPartitionRanges: Array<AssetPartitionRange>;
};

type AssetsOrError = AssetConnection | PythonError;

type AutoMaterializeAssetEvaluationNeedsMigrationError = Error & {
  __typename: 'AutoMaterializeAssetEvaluationNeedsMigrationError';
  message: Scalars['String']['output'];
};

type AutoMaterializeAssetEvaluationRecord = {
  __typename: 'AutoMaterializeAssetEvaluationRecord';
  assetKey: AssetKey;
  evaluationId: Scalars['ID']['output'];
  id: Scalars['ID']['output'];
  numDiscarded: Scalars['Int']['output'];
  numRequested: Scalars['Int']['output'];
  numSkipped: Scalars['Int']['output'];
  rules: Maybe<Array<AutoMaterializeRule>>;
  rulesWithRuleEvaluations: Array<AutoMaterializeRuleWithRuleEvaluations>;
  runIds: Array<Scalars['String']['output']>;
  timestamp: Scalars['Float']['output'];
};

type AutoMaterializeAssetEvaluationRecords = {
  __typename: 'AutoMaterializeAssetEvaluationRecords';
  records: Array<AutoMaterializeAssetEvaluationRecord>;
};

type AutoMaterializeAssetEvaluationRecordsOrError =
  | AutoMaterializeAssetEvaluationNeedsMigrationError
  | AutoMaterializeAssetEvaluationRecords;

export {AutoMaterializeDecisionType};

type AutoMaterializePolicy = {
  __typename: 'AutoMaterializePolicy';
  maxMaterializationsPerMinute: Maybe<Scalars['Int']['output']>;
  policyType: AutoMaterializePolicyType;
  rules: Array<AutoMaterializeRule>;
};

export {AutoMaterializePolicyType};

type AutoMaterializeRule = {
  __typename: 'AutoMaterializeRule';
  className: Scalars['String']['output'];
  decisionType: AutoMaterializeDecisionType;
  description: Scalars['String']['output'];
};

type AutoMaterializeRuleEvaluation = {
  __typename: 'AutoMaterializeRuleEvaluation';
  evaluationData: Maybe<AutoMaterializeRuleEvaluationData>;
  partitionKeysOrError: Maybe<PartitionKeysOrError>;
};

type AutoMaterializeRuleEvaluationData =
  | ParentMaterializedRuleEvaluationData
  | TextRuleEvaluationData
  | WaitingOnKeysRuleEvaluationData;

type AutoMaterializeRuleWithRuleEvaluations = {
  __typename: 'AutoMaterializeRuleWithRuleEvaluations';
  rule: AutoMaterializeRule;
  ruleEvaluations: Array<AutoMaterializeRuleEvaluation>;
};

type AutomationCondition = {
  __typename: 'AutomationCondition';
  expandedLabel: Array<Scalars['String']['output']>;
  label: Maybe<Scalars['String']['output']>;
};

type AutomationConditionEvaluationNode = {
  __typename: 'AutomationConditionEvaluationNode';
  childUniqueIds: Array<Scalars['String']['output']>;
  endTimestamp: Maybe<Scalars['Float']['output']>;
  entityKey: EntityKey;
  expandedLabel: Array<Scalars['String']['output']>;
  isPartitioned: Scalars['Boolean']['output'];
  numCandidates: Maybe<Scalars['Int']['output']>;
  numTrue: Maybe<Scalars['Int']['output']>;
  operatorType: Scalars['String']['output'];
  sinceMetadata: Maybe<SinceConditionMetadata>;
  startTimestamp: Maybe<Scalars['Float']['output']>;
  uniqueId: Scalars['String']['output'];
  userLabel: Maybe<Scalars['String']['output']>;
};

type BackfillNotFoundError = Error & {
  __typename: 'BackfillNotFoundError';
  backfillId: Scalars['String']['output'];
  message: Scalars['String']['output'];
};

type BackfillPolicy = {
  __typename: 'BackfillPolicy';
  description: Scalars['String']['output'];
  maxPartitionsPerRun: Maybe<Scalars['Int']['output']>;
  policyType: BackfillPolicyType;
};

export {BackfillPolicyType};

type BoolMetadataEntry = MetadataEntry & {
  __typename: 'BoolMetadataEntry';
  boolValue: Maybe<Scalars['Boolean']['output']>;
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
};

export {BulkActionStatus};

type BulkActionsFilter = {
  createdAfter?: InputMaybe<Scalars['Float']['input']>;
  createdBefore?: InputMaybe<Scalars['Float']['input']>;
  selectorId?: InputMaybe<Scalars['String']['input']>;
  statuses?: InputMaybe<Array<BulkActionStatus>>;
};

type CancelBackfillResult = CancelBackfillSuccess | PythonError | UnauthorizedError;

type CancelBackfillSuccess = {
  __typename: 'CancelBackfillSuccess';
  backfillId: Scalars['String']['output'];
};

type CapturedLogs = {
  __typename: 'CapturedLogs';
  cursor: Maybe<Scalars['String']['output']>;
  logKey: Array<Scalars['String']['output']>;
  stderr: Maybe<Scalars['String']['output']>;
  stdout: Maybe<Scalars['String']['output']>;
};

type CapturedLogsMetadata = {
  __typename: 'CapturedLogsMetadata';
  stderrDownloadUrl: Maybe<Scalars['String']['output']>;
  stderrLocation: Maybe<Scalars['String']['output']>;
  stdoutDownloadUrl: Maybe<Scalars['String']['output']>;
  stdoutLocation: Maybe<Scalars['String']['output']>;
};

export {ChangeReason};

type ClaimedConcurrencySlot = {
  __typename: 'ClaimedConcurrencySlot';
  runId: Scalars['String']['output'];
  stepKey: Scalars['String']['output'];
};

type CodeReferencesMetadataEntry = MetadataEntry & {
  __typename: 'CodeReferencesMetadataEntry';
  codeReferences: Array<SourceLocation>;
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
};

type Component = {
  __typename: 'Component';
  attributes: Maybe<Scalars['String']['output']>;
  componentId: Scalars['String']['output'];
  componentType: Scalars['String']['output'];
  defsStateInfo: Maybe<DefsKeyStateInfo>;
  defsStateKey: Maybe<Scalars['String']['output']>;
  defsStateManagementType: Maybe<DefsStateManagementType>;
  isAppManaged: Scalars['Boolean']['output'];
};

type ComponentFormSchema = {
  __typename: 'ComponentFormSchema';
  dataSchema: Scalars['JsonSchema']['output'];
  uiSchema: Scalars['JsonSchema']['output'];
};

type ComponentTypeInfo = {
  __typename: 'ComponentTypeInfo';
  description: Maybe<Scalars['String']['output']>;
  example: Scalars['String']['output'];
  formSchema: Maybe<ComponentFormSchema>;
  isAppManaged: Scalars['Boolean']['output'];
  name: Scalars['String']['output'];
  namespace: Scalars['String']['output'];
  owners: Maybe<Array<Scalars['String']['output']>>;
  produces: Maybe<Array<Scalars['String']['output']>>;
  schema: Maybe<Scalars['JsonSchema']['output']>;
  tags: Maybe<Array<Scalars['String']['output']>>;
};

type ComponentTypes = {
  __typename: 'ComponentTypes';
  componentTypes: Array<ComponentTypeInfo>;
  locationName: Scalars['String']['output'];
};

type ComponentTypesOrError = ComponentTypes | PythonError | RepositoryLocationNotFound;

type Components = {
  __typename: 'Components';
  components: Array<Component>;
  locationName: Scalars['String']['output'];
};

type ComponentsOrError = Components | PythonError;

type CompositeConfigType = ConfigType & {
  __typename: 'CompositeConfigType';
  description: Maybe<Scalars['String']['output']>;
  fields: Array<ConfigTypeField>;
  isSelector: Scalars['Boolean']['output'];
  key: Scalars['String']['output'];
  recursiveConfigTypes: Array<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
  typeParamKeys: Array<Scalars['String']['output']>;
};

type CompositeSolidDefinition = ISolidDefinition &
  SolidContainer & {
    __typename: 'CompositeSolidDefinition';
    assetNodes: Array<AssetNode>;
    description: Maybe<Scalars['String']['output']>;
    id: Scalars['ID']['output'];
    inputDefinitions: Array<InputDefinition>;
    inputMappings: Array<InputMapping>;
    metadata: Array<MetadataItemDefinition>;
    modes: Array<Mode>;
    name: Scalars['String']['output'];
    outputDefinitions: Array<OutputDefinition>;
    outputMappings: Array<OutputMapping>;
    pools: Array<Scalars['String']['output']>;
    solidHandle: Maybe<SolidHandle>;
    solidHandles: Array<SolidHandle>;
    solids: Array<Solid>;
  };

type CompositeSolidDefinitionSolidHandleArgs = {
  handleID: Scalars['String']['input'];
};

type CompositeSolidDefinitionSolidHandlesArgs = {
  parentHandleID?: InputMaybe<Scalars['String']['input']>;
};

type ConcurrencyKeyInfo = {
  __typename: 'ConcurrencyKeyInfo';
  activeRunIds: Array<Scalars['String']['output']>;
  activeSlotCount: Scalars['Int']['output'];
  assignedStepCount: Scalars['Int']['output'];
  assignedStepRunIds: Array<Scalars['String']['output']>;
  claimedSlots: Array<ClaimedConcurrencySlot>;
  concurrencyKey: Scalars['String']['output'];
  limit: Maybe<Scalars['Int']['output']>;
  pendingStepCount: Scalars['Int']['output'];
  pendingStepRunIds: Array<Scalars['String']['output']>;
  pendingSteps: Array<PendingConcurrencyStep>;
  slotCount: Scalars['Int']['output'];
  usingDefaultLimit: Maybe<Scalars['Boolean']['output']>;
};

type ConfigType = {
  description: Maybe<Scalars['String']['output']>;
  isSelector: Scalars['Boolean']['output'];
  key: Scalars['String']['output'];
  recursiveConfigTypes: Array<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
  typeParamKeys: Array<Scalars['String']['output']>;
};

type ConfigTypeField = {
  __typename: 'ConfigTypeField';
  configType:
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType;
  configTypeKey: Scalars['String']['output'];
  defaultValueAsJson: Maybe<Scalars['String']['output']>;
  description: Maybe<Scalars['String']['output']>;
  isRequired: Scalars['Boolean']['output'];
  isSecret: Scalars['Boolean']['output'];
  name: Scalars['String']['output'];
};

type ConfigTypeNotFoundError = Error & {
  __typename: 'ConfigTypeNotFoundError';
  configTypeName: Scalars['String']['output'];
  message: Scalars['String']['output'];
  pipeline: Pipeline;
};

type ConfigTypeOrError =
  | CompositeConfigType
  | ConfigTypeNotFoundError
  | EnumConfigType
  | PipelineNotFoundError
  | PythonError
  | RegularConfigType;

type ConfiguredValue = {
  __typename: 'ConfiguredValue';
  key: Scalars['String']['output'];
  type: ConfiguredValueType;
  value: Scalars['String']['output'];
};

export {ConfiguredValueType};

type ConflictingExecutionParamsError = Error & {
  __typename: 'ConflictingExecutionParamsError';
  message: Scalars['String']['output'];
};

type CronFreshnessPolicy = {
  __typename: 'CronFreshnessPolicy';
  deadlineCron: Scalars['String']['output'];
  lowerBoundDeltaSeconds: Scalars['Int']['output'];
  timezone: Scalars['String']['output'];
};

type DaemonHealth = {
  __typename: 'DaemonHealth';
  allDaemonStatuses: Array<DaemonStatus>;
  daemonStatus: DaemonStatus;
  id: Scalars['String']['output'];
};

type DaemonHealthDaemonStatusArgs = {
  daemonType?: InputMaybe<Scalars['String']['input']>;
};

type DaemonStatus = {
  __typename: 'DaemonStatus';
  daemonType: Scalars['String']['output'];
  healthy: Maybe<Scalars['Boolean']['output']>;
  id: Scalars['ID']['output'];
  lastHeartbeatErrors: Array<PythonError>;
  lastHeartbeatTime: Maybe<Scalars['Float']['output']>;
  required: Scalars['Boolean']['output'];
};

export {DagsterEventType};

type DagsterLibraryVersion = {
  __typename: 'DagsterLibraryVersion';
  name: Scalars['String']['output'];
  version: Scalars['String']['output'];
};

type DagsterRunEvent =
  | AlertFailureEvent
  | AlertStartEvent
  | AlertSuccessEvent
  | AssetCheckEvaluationEvent
  | AssetCheckEvaluationPlannedEvent
  | AssetMaterializationPlannedEvent
  | EngineEvent
  | ExecutionStepFailureEvent
  | ExecutionStepInputEvent
  | ExecutionStepOutputEvent
  | ExecutionStepRestartEvent
  | ExecutionStepResumedEvent
  | ExecutionStepSkippedEvent
  | ExecutionStepStartEvent
  | ExecutionStepSuccessEvent
  | ExecutionStepSuspendedEvent
  | ExecutionStepUpForRetryEvent
  | ExternalRunLaunchedEvent
  | ExternalRunResultFetchedEvent
  | FailedToMaterializeEvent
  | HandledOutputEvent
  | HealthChangedEvent
  | HookCompletedEvent
  | HookErroredEvent
  | HookSkippedEvent
  | LoadedInputEvent
  | LogMessageEvent
  | LogsCapturedEvent
  | MaterializationEvent
  | ObjectStoreOperationEvent
  | ObservationEvent
  | ResourceInitFailureEvent
  | ResourceInitStartedEvent
  | ResourceInitSuccessEvent
  | RunCanceledEvent
  | RunCancelingEvent
  | RunDequeuedEvent
  | RunEnqueuedEvent
  | RunFailureEvent
  | RunResumedEvent
  | RunStartEvent
  | RunStartingEvent
  | RunSuccessEvent
  | RunSuspendedEvent
  | StepExpectationResultEvent
  | StepWorkerStartedEvent
  | StepWorkerStartingEvent;

type DagsterType = {
  description: Maybe<Scalars['String']['output']>;
  displayName: Scalars['String']['output'];
  innerTypes: Array<ListDagsterType | NullableDagsterType | RegularDagsterType>;
  inputSchemaType: Maybe<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
  isBuiltin: Scalars['Boolean']['output'];
  isList: Scalars['Boolean']['output'];
  isNothing: Scalars['Boolean']['output'];
  isNullable: Scalars['Boolean']['output'];
  key: Scalars['String']['output'];
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  name: Maybe<Scalars['String']['output']>;
  outputSchemaType: Maybe<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
};

type DagsterTypeNotFoundError = Error & {
  __typename: 'DagsterTypeNotFoundError';
  dagsterTypeName: Scalars['String']['output'];
  message: Scalars['String']['output'];
};

type DagsterTypeOrError =
  | DagsterTypeNotFoundError
  | PipelineNotFoundError
  | PythonError
  | RegularDagsterType;

type DefaultPartitionStatuses = {
  __typename: 'DefaultPartitionStatuses';
  failedPartitions: Array<Scalars['String']['output']>;
  materializedPartitions: Array<Scalars['String']['output']>;
  materializingPartitions: Array<Scalars['String']['output']>;
  unmaterializedPartitions: Array<Scalars['String']['output']>;
};

type DefinitionOwner = TeamDefinitionOwner | UserDefinitionOwner;

type DefinitionTag = {
  __typename: 'DefinitionTag';
  key: Scalars['String']['output'];
  value: Scalars['String']['output'];
};

export {DefinitionsSource};

type DefsKeyStateInfo = {
  __typename: 'DefsKeyStateInfo';
  createTimestamp: Scalars['Float']['output'];
  managementType: DefsStateManagementType;
  version: Scalars['String']['output'];
};

type DefsStateInfo = {
  __typename: 'DefsStateInfo';
  keyStateInfo: Array<DefsStateInfoEntry>;
};

type DefsStateInfoEntry = {
  __typename: 'DefsStateInfoEntry';
  info: Maybe<DefsKeyStateInfo>;
  name: Scalars['String']['output'];
};

export {DefsStateManagementType};

type DeleteAppManagedComponentResult =
  | DeleteAppManagedComponentSuccess
  | PythonError
  | UnauthorizedError;

type DeleteAppManagedComponentSuccess = {
  __typename: 'DeleteAppManagedComponentSuccess';
  componentId: Scalars['String']['output'];
  locationName: Scalars['String']['output'];
};

type DeleteDynamicPartitionsResult =
  | DeleteDynamicPartitionsSuccess
  | PythonError
  | UnauthorizedError
  | UnsupportedOperationError;

type DeleteDynamicPartitionsSuccess = {
  __typename: 'DeleteDynamicPartitionsSuccess';
  partitionsDefName: Scalars['String']['output'];
};

type DeletePipelineRunResult =
  | DeletePipelineRunSuccess
  | PythonError
  | RunNotFoundError
  | UnauthorizedError;

type DeletePipelineRunSuccess = {
  __typename: 'DeletePipelineRunSuccess';
  runId: Scalars['String']['output'];
};

type DeleteRunMutation = {
  __typename: 'DeleteRunMutation';
  Output: DeletePipelineRunResult;
};

type DimensionDefinitionType = {
  __typename: 'DimensionDefinitionType';
  description: Scalars['String']['output'];
  dynamicPartitionsDefinitionName: Maybe<Scalars['String']['output']>;
  isPrimaryDimension: Scalars['Boolean']['output'];
  name: Scalars['String']['output'];
  type: PartitionDefinitionType;
};

type DimensionPartitionKeys = {
  __typename: 'DimensionPartitionKeys';
  name: Scalars['String']['output'];
  partitionKeys: Array<Scalars['String']['output']>;
  type: PartitionDefinitionType;
};

type DisplayableEvent = {
  description: Maybe<Scalars['String']['output']>;
  label: Maybe<Scalars['String']['output']>;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
};

type DryRunInstigationTick = {
  __typename: 'DryRunInstigationTick';
  evaluationResult: Maybe<TickEvaluation>;
  timestamp: Maybe<Scalars['Float']['output']>;
};

type DryRunInstigationTicks = {
  __typename: 'DryRunInstigationTicks';
  cursor: Scalars['Float']['output'];
  results: Array<DryRunInstigationTick>;
};

type DuplicateDynamicPartitionError = Error & {
  __typename: 'DuplicateDynamicPartitionError';
  message: Scalars['String']['output'];
  partitionName: Scalars['String']['output'];
  partitionsDefName: Scalars['String']['output'];
};

type DynamicPartitionRequest = {
  __typename: 'DynamicPartitionRequest';
  partitionKeys: Maybe<Array<Scalars['String']['output']>>;
  partitionsDefName: Scalars['String']['output'];
  type: DynamicPartitionsRequestType;
};

type DynamicPartitionsRequestResult = {
  __typename: 'DynamicPartitionsRequestResult';
  partitionKeys: Maybe<Array<Scalars['String']['output']>>;
  partitionsDefName: Scalars['String']['output'];
  skippedPartitionKeys: Array<Scalars['String']['output']>;
  type: DynamicPartitionsRequestType;
};

export {DynamicPartitionsRequestType};

type EngineEvent = DisplayableEvent &
  ErrorEvent &
  MarkerEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'EngineEvent';
    description: Maybe<Scalars['String']['output']>;
    error: Maybe<PythonError>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    markerEnd: Maybe<Scalars['String']['output']>;
    markerStart: Maybe<Scalars['String']['output']>;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type EntityKey = AssetCheckhandle | AssetJobKey | AssetKey;

type EnumConfigType = ConfigType & {
  __typename: 'EnumConfigType';
  description: Maybe<Scalars['String']['output']>;
  givenName: Scalars['String']['output'];
  isSelector: Scalars['Boolean']['output'];
  key: Scalars['String']['output'];
  recursiveConfigTypes: Array<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
  typeParamKeys: Array<Scalars['String']['output']>;
  values: Array<EnumConfigValue>;
};

type EnumConfigValue = {
  __typename: 'EnumConfigValue';
  description: Maybe<Scalars['String']['output']>;
  value: Scalars['String']['output'];
};

type EnvVarConsumer = {
  __typename: 'EnvVarConsumer';
  name: Scalars['String']['output'];
  type: EnvVarConsumerType;
};

export {EnvVarConsumerType};

type EnvVarWithConsumers = {
  __typename: 'EnvVarWithConsumers';
  envVarConsumers: Array<EnvVarConsumer>;
  envVarName: Scalars['String']['output'];
};

type EnvVarWithConsumersList = {
  __typename: 'EnvVarWithConsumersList';
  results: Array<EnvVarWithConsumers>;
};

type EnvVarWithConsumersOrError = EnvVarWithConsumersList | PythonError;

type Error = {
  message: Scalars['String']['output'];
};

type ErrorChainLink = Error & {
  __typename: 'ErrorChainLink';
  error: PythonError;
  isExplicitLink: Scalars['Boolean']['output'];
  message: Scalars['String']['output'];
};

type ErrorEvent = {
  error: Maybe<PythonError>;
};

export {ErrorSource};

export {EvaluationErrorReason};

type EvaluationStack = {
  __typename: 'EvaluationStack';
  entries: Array<EvaluationStackEntry>;
};

type EvaluationStackEntry =
  | EvaluationStackListItemEntry
  | EvaluationStackMapKeyEntry
  | EvaluationStackMapValueEntry
  | EvaluationStackPathEntry;

type EvaluationStackListItemEntry = {
  __typename: 'EvaluationStackListItemEntry';
  listIndex: Scalars['Int']['output'];
};

type EvaluationStackMapKeyEntry = {
  __typename: 'EvaluationStackMapKeyEntry';
  mapKey: Scalars['GenericScalar']['output'];
};

type EvaluationStackMapValueEntry = {
  __typename: 'EvaluationStackMapValueEntry';
  mapKey: Scalars['GenericScalar']['output'];
};

type EvaluationStackPathEntry = {
  __typename: 'EvaluationStackPathEntry';
  fieldName: Scalars['String']['output'];
};

type EventConnection = {
  __typename: 'EventConnection';
  cursor: Scalars['String']['output'];
  events: Array<DagsterRunEvent>;
  hasMore: Scalars['Boolean']['output'];
};

type EventConnectionOrError = EventConnection | PythonError | RunNotFoundError;

type EventTag = {
  __typename: 'EventTag';
  key: Scalars['String']['output'];
  value: Scalars['String']['output'];
};

type ExecutionMetadata = {
  parentRunId?: InputMaybe<Scalars['String']['input']>;
  rootRunId?: InputMaybe<Scalars['String']['input']>;
  tags?: InputMaybe<Array<ExecutionTag>>;
};

type ExecutionParams = {
  executionMetadata?: InputMaybe<ExecutionMetadata>;
  mode?: InputMaybe<Scalars['String']['input']>;
  preset?: InputMaybe<Scalars['String']['input']>;
  runConfigData?: InputMaybe<Scalars['RunConfigData']['input']>;
  selector: JobOrPipelineSelector;
  stepKeys?: InputMaybe<Array<Scalars['String']['input']>>;
};

type ExecutionPlan = {
  __typename: 'ExecutionPlan';
  artifactsPersisted: Scalars['Boolean']['output'];
  assetCheckKeys: Array<AssetCheckhandle>;
  assetKeys: Array<AssetKey>;
  assetSelection: Array<Scalars['String']['output']>;
  steps: Array<ExecutionStep>;
};

type ExecutionPlanOrError =
  | ExecutionPlan
  | InvalidSubsetError
  | PipelineNotFoundError
  | PythonError
  | RunConfigValidationInvalid;

type ExecutionStep = {
  __typename: 'ExecutionStep';
  inputs: Array<ExecutionStepInput>;
  key: Scalars['String']['output'];
  kind: StepKind;
  metadata: Array<MetadataItemDefinition>;
  outputs: Array<ExecutionStepOutput>;
  solidHandleID: Scalars['String']['output'];
};

type ExecutionStepFailureEvent = ErrorEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepFailureEvent';
    error: Maybe<PythonError>;
    errorSource: Maybe<ErrorSource>;
    eventType: Maybe<DagsterEventType>;
    failureMetadata: Maybe<FailureMetadata>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ExecutionStepInput = {
  __typename: 'ExecutionStepInput';
  dependsOn: Array<ExecutionStep>;
  name: Scalars['String']['output'];
};

type ExecutionStepInputEvent = MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepInputEvent';
    eventType: Maybe<DagsterEventType>;
    inputName: Scalars['String']['output'];
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
    typeCheck: TypeCheck;
  };

type ExecutionStepOutput = {
  __typename: 'ExecutionStepOutput';
  name: Scalars['String']['output'];
};

type ExecutionStepOutputEvent = DisplayableEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepOutputEvent';
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    outputName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
    typeCheck: TypeCheck;
  };

type ExecutionStepRestartEvent = MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepRestartEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ExecutionStepResumedEvent = MarkerEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepResumedEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    markerEnd: Maybe<Scalars['String']['output']>;
    markerStart: Maybe<Scalars['String']['output']>;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ExecutionStepSkippedEvent = MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepSkippedEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ExecutionStepStartEvent = MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepStartEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ExecutionStepSuccessEvent = MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepSuccessEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ExecutionStepSuspendedEvent = MarkerEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepSuspendedEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    markerEnd: Maybe<Scalars['String']['output']>;
    markerStart: Maybe<Scalars['String']['output']>;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ExecutionStepUpForRetryEvent = ErrorEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ExecutionStepUpForRetryEvent';
    error: Maybe<PythonError>;
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    secondsToWait: Maybe<Scalars['Float']['output']>;
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ExecutionTag = {
  key: Scalars['String']['input'];
  value: Scalars['String']['input'];
};

type ExpectationResult = DisplayableEvent & {
  __typename: 'ExpectationResult';
  description: Maybe<Scalars['String']['output']>;
  label: Maybe<Scalars['String']['output']>;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  success: Scalars['Boolean']['output'];
};

type ExternalRunHandle = {
  __typename: 'ExternalRunHandle';
  engine: Scalars['String']['output'];
  externalId: Scalars['String']['output'];
  url: Maybe<Scalars['String']['output']>;
};

type ExternalRunLaunchedEvent = DisplayableEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ExternalRunLaunchedEvent';
    assetKeys: Array<AssetKey>;
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    handle: ExternalRunHandle;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ExternalRunResultFetchedEvent = MessageEvent &
  StepEvent & {
    __typename: 'ExternalRunResultFetchedEvent';
    eventType: Maybe<DagsterEventType>;
    handle: ExternalRunHandle;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type FailedToMaterializeEvent = DisplayableEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'FailedToMaterializeEvent';
    assetKey: Maybe<AssetKey>;
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    materializationFailureReason: AssetMaterializationFailureReason;
    materializationFailureType: AssetMaterializationFailureType;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    partition: Maybe<Scalars['String']['output']>;
    runId: Scalars['String']['output'];
    runOrError: RunOrError;
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    stepStats: RunStepStats;
    tags: Array<EventTag>;
    timestamp: Scalars['String']['output'];
  };

type FailureMetadata = DisplayableEvent & {
  __typename: 'FailureMetadata';
  description: Maybe<Scalars['String']['output']>;
  label: Maybe<Scalars['String']['output']>;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
};

type FeatureFlag = {
  __typename: 'FeatureFlag';
  enabled: Scalars['Boolean']['output'];
  name: Scalars['String']['output'];
};

type FieldNotDefinedConfigError = PipelineConfigValidationError & {
  __typename: 'FieldNotDefinedConfigError';
  fieldName: Scalars['String']['output'];
  message: Scalars['String']['output'];
  path: Array<Scalars['String']['output']>;
  reason: EvaluationErrorReason;
  stack: EvaluationStack;
};

type FieldsNotDefinedConfigError = PipelineConfigValidationError & {
  __typename: 'FieldsNotDefinedConfigError';
  fieldNames: Array<Scalars['String']['output']>;
  message: Scalars['String']['output'];
  path: Array<Scalars['String']['output']>;
  reason: EvaluationErrorReason;
  stack: EvaluationStack;
};

type FloatMetadataEntry = MetadataEntry & {
  __typename: 'FloatMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  floatRepr: Scalars['String']['output'];
  floatValue: Maybe<Scalars['Float']['output']>;
  label: Scalars['String']['output'];
};

type FreshnessPolicy = {
  __typename: 'FreshnessPolicy';
  cronSchedule: Maybe<Scalars['String']['output']>;
  cronScheduleTimezone: Maybe<Scalars['String']['output']>;
  lastEvaluationTimestamp: Maybe<Scalars['String']['output']>;
  maximumLagMinutes: Scalars['Float']['output'];
};

type FreshnessStatusInfo = {
  __typename: 'FreshnessStatusInfo';
  freshnessStatus: AssetHealthStatus;
  freshnessStatusMetadata: Maybe<AssetHealthFreshnessMeta>;
};

type Graph = SolidContainer & {
  __typename: 'Graph';
  description: Maybe<Scalars['String']['output']>;
  id: Scalars['ID']['output'];
  modes: Array<Mode>;
  name: Scalars['String']['output'];
  solidHandle: Maybe<SolidHandle>;
  solidHandles: Array<SolidHandle>;
  solids: Array<Solid>;
};

type GraphSolidHandleArgs = {
  handleID: Scalars['String']['input'];
};

type GraphSolidHandlesArgs = {
  parentHandleID?: InputMaybe<Scalars['String']['input']>;
};

type GraphNotFoundError = Error & {
  __typename: 'GraphNotFoundError';
  graphName: Scalars['String']['output'];
  message: Scalars['String']['output'];
  repositoryLocationName: Scalars['String']['output'];
  repositoryName: Scalars['String']['output'];
};

type GraphOrError = Graph | GraphNotFoundError | PythonError;

type GraphSelector = {
  graphName: Scalars['String']['input'];
  repositoryLocationName: Scalars['String']['input'];
  repositoryName: Scalars['String']['input'];
};

type HandledOutputEvent = DisplayableEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'HandledOutputEvent';
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    managerKey: Scalars['String']['output'];
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    outputName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type HealthChangedEvent = DisplayableEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'HealthChangedEvent';
    assetKey: Maybe<AssetKey>;
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    partition: Maybe<Scalars['String']['output']>;
    runId: Scalars['String']['output'];
    runOrError: RunOrError;
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    stepStats: RunStepStats;
    tags: Array<EventTag>;
    timestamp: Scalars['String']['output'];
  };

type HookCompletedEvent = MessageEvent &
  StepEvent & {
    __typename: 'HookCompletedEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type HookErroredEvent = ErrorEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'HookErroredEvent';
    error: Maybe<PythonError>;
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type HookSkippedEvent = MessageEvent &
  StepEvent & {
    __typename: 'HookSkippedEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type IPipelineSnapshot = {
  dagsterTypeOrError: DagsterTypeOrError;
  dagsterTypes: Array<ListDagsterType | NullableDagsterType | RegularDagsterType>;
  description: Maybe<Scalars['String']['output']>;
  graphName: Scalars['String']['output'];
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  modes: Array<Mode>;
  name: Scalars['String']['output'];
  owners: Array<DefinitionOwner>;
  parentSnapshotId: Maybe<Scalars['String']['output']>;
  pipelineSnapshotId: Scalars['String']['output'];
  runs: Array<Run>;
  schedules: Array<Schedule>;
  sensors: Array<Sensor>;
  solidHandle: Maybe<SolidHandle>;
  solidHandles: Array<SolidHandle>;
  solids: Array<Solid>;
  tags: Array<PipelineTag>;
};

type IPipelineSnapshotDagsterTypeOrErrorArgs = {
  dagsterTypeName: Scalars['String']['input'];
};

type IPipelineSnapshotRunsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type IPipelineSnapshotSolidHandleArgs = {
  handleID: Scalars['String']['input'];
};

type IPipelineSnapshotSolidHandlesArgs = {
  parentHandleID?: InputMaybe<Scalars['String']['input']>;
};

type ISolidDefinition = {
  assetNodes: Array<AssetNode>;
  description: Maybe<Scalars['String']['output']>;
  inputDefinitions: Array<InputDefinition>;
  metadata: Array<MetadataItemDefinition>;
  name: Scalars['String']['output'];
  outputDefinitions: Array<OutputDefinition>;
  pools: Array<Scalars['String']['output']>;
};

type Input = {
  __typename: 'Input';
  definition: InputDefinition;
  dependsOn: Array<Output>;
  isDynamicCollect: Scalars['Boolean']['output'];
  solid: Solid;
};

type InputDefinition = {
  __typename: 'InputDefinition';
  description: Maybe<Scalars['String']['output']>;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  name: Scalars['String']['output'];
  type: ListDagsterType | NullableDagsterType | RegularDagsterType;
};

type InputMapping = {
  __typename: 'InputMapping';
  definition: InputDefinition;
  mappedInput: Input;
};

type Instance = {
  __typename: 'Instance';
  autoMaterializePaused: Scalars['Boolean']['output'];
  concurrencyLimit: ConcurrencyKeyInfo;
  concurrencyLimits: Array<ConcurrencyKeyInfo>;
  daemonHealth: DaemonHealth;
  executablePath: Scalars['String']['output'];
  freshnessEvaluationEnabled: Scalars['Boolean']['output'];
  hasInfo: Scalars['Boolean']['output'];
  id: Scalars['String']['output'];
  info: Maybe<Scalars['String']['output']>;
  maxConcurrencyLimitValue: Scalars['Int']['output'];
  minConcurrencyLimitValue: Scalars['Int']['output'];
  poolConfig: Maybe<PoolConfig>;
  runLauncher: Maybe<RunLauncher>;
  runQueueConfig: Maybe<RunQueueConfig>;
  runQueuingSupported: Scalars['Boolean']['output'];
  supportsConcurrencyLimits: Scalars['Boolean']['output'];
  useAutoMaterializeSensors: Scalars['Boolean']['output'];
};

type InstanceConcurrencyLimitArgs = {
  concurrencyKey?: InputMaybe<Scalars['String']['input']>;
};

type InstigationEvent = {
  __typename: 'InstigationEvent';
  level: LogLevel;
  message: Scalars['String']['output'];
  timestamp: Scalars['String']['output'];
};

type InstigationEventConnection = {
  __typename: 'InstigationEventConnection';
  cursor: Scalars['String']['output'];
  events: Array<InstigationEvent>;
  hasMore: Scalars['Boolean']['output'];
};

type InstigationSelector = {
  name: Scalars['String']['input'];
  repositoryLocationName: Scalars['String']['input'];
  repositoryName: Scalars['String']['input'];
};

type InstigationState = {
  __typename: 'InstigationState';
  hasStartPermission: Scalars['Boolean']['output'];
  hasStopPermission: Scalars['Boolean']['output'];
  id: Scalars['ID']['output'];
  instigationType: InstigationType;
  name: Scalars['String']['output'];
  nextTick: Maybe<DryRunInstigationTick>;
  repositoryLocationName: Scalars['String']['output'];
  repositoryName: Scalars['String']['output'];
  repositoryOrigin: RepositoryOrigin;
  runningCount: Scalars['Int']['output'];
  runs: Array<Run>;
  runsCount: Scalars['Int']['output'];
  selectorId: Scalars['String']['output'];
  status: InstigationStatus;
  tick: InstigationTick;
  ticks: Array<InstigationTick>;
  typeSpecificData: Maybe<InstigationTypeSpecificData>;
};

type InstigationStateRunsArgs = {
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type InstigationStateTickArgs = {
  tickId: Scalars['ID']['input'];
};

type InstigationStateTicksArgs = {
  afterTimestamp?: InputMaybe<Scalars['Float']['input']>;
  beforeTimestamp?: InputMaybe<Scalars['Float']['input']>;
  cursor?: InputMaybe<Scalars['String']['input']>;
  dayOffset?: InputMaybe<Scalars['Int']['input']>;
  dayRange?: InputMaybe<Scalars['Int']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  statuses?: InputMaybe<Array<InstigationTickStatus>>;
};

type InstigationStateNotFoundError = Error & {
  __typename: 'InstigationStateNotFoundError';
  message: Scalars['String']['output'];
  name: Scalars['String']['output'];
};

type InstigationStateOrError = InstigationState | InstigationStateNotFoundError | PythonError;

type InstigationStates = {
  __typename: 'InstigationStates';
  results: Array<InstigationState>;
};

type InstigationStatesOrError = InstigationStates | PythonError;

export {InstigationStatus};

type InstigationTick = {
  __typename: 'InstigationTick';
  autoMaterializeAssetEvaluationId: Maybe<Scalars['ID']['output']>;
  cursor: Maybe<Scalars['String']['output']>;
  dynamicPartitionsRequestResults: Array<DynamicPartitionsRequestResult>;
  endTimestamp: Maybe<Scalars['Float']['output']>;
  error: Maybe<PythonError>;
  id: Scalars['ID']['output'];
  instigationType: InstigationType;
  logEvents: InstigationEventConnection;
  logKey: Maybe<Array<Scalars['String']['output']>>;
  originRunIds: Array<Scalars['String']['output']>;
  requestedAssetKeys: Array<AssetKey>;
  requestedAssetMaterializationCount: Scalars['Int']['output'];
  requestedJobRunCount: Scalars['Int']['output'];
  requestedMaterializationsForAssets: Array<RequestedMaterializationsForAsset>;
  requestedRunsForJobs: Array<RequestedRunsForJob>;
  runIds: Array<Scalars['String']['output']>;
  runKeys: Array<Scalars['String']['output']>;
  runs: Array<Run>;
  skipReason: Maybe<Scalars['String']['output']>;
  status: InstigationTickStatus;
  tickId: Scalars['ID']['output'];
  timestamp: Scalars['Float']['output'];
};

export {InstigationTickStatus};

export {InstigationType};

type InstigationTypeSpecificData = ScheduleData | SensorData;

type Instigator = Schedule | Sensor;

type IntMetadataEntry = MetadataEntry & {
  __typename: 'IntMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  intRepr: Scalars['String']['output'];
  intValue: Maybe<Scalars['Int']['output']>;
  label: Scalars['String']['output'];
};

type InternalFreshnessPolicy = CronFreshnessPolicy | TimeWindowFreshnessPolicy;

type InvalidOutputError = {
  __typename: 'InvalidOutputError';
  invalidOutputName: Scalars['String']['output'];
  stepKey: Scalars['String']['output'];
};

type InvalidPipelineRunsFilterError = Error & {
  __typename: 'InvalidPipelineRunsFilterError';
  message: Scalars['String']['output'];
};

type InvalidStepError = {
  __typename: 'InvalidStepError';
  invalidStepKey: Scalars['String']['output'];
};

type InvalidSubsetError = Error & {
  __typename: 'InvalidSubsetError';
  message: Scalars['String']['output'];
  pipeline: Pipeline;
};

type Job = IPipelineSnapshot &
  SolidContainer & {
    __typename: 'Job';
    automationCondition: Maybe<AutomationCondition>;
    dagsterTypeOrError: DagsterTypeOrError;
    dagsterTypes: Array<ListDagsterType | NullableDagsterType | RegularDagsterType>;
    description: Maybe<Scalars['String']['output']>;
    externalJobSource: Maybe<Scalars['String']['output']>;
    graphName: Scalars['String']['output'];
    hasLaunchExecutionPermission: Scalars['Boolean']['output'];
    hasLaunchReexecutionPermission: Scalars['Boolean']['output'];
    id: Scalars['ID']['output'];
    isAssetJob: Scalars['Boolean']['output'];
    isJob: Scalars['Boolean']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    modes: Array<Mode>;
    name: Scalars['String']['output'];
    nodeNames: Array<Scalars['String']['output']>;
    owners: Array<DefinitionOwner>;
    parentSnapshotId: Maybe<Scalars['String']['output']>;
    partition: Maybe<PartitionTagsAndConfig>;
    partitionKeysOrError: PartitionKeys;
    pipelineSnapshotId: Scalars['String']['output'];
    presets: Array<PipelinePreset>;
    repository: Repository;
    runTags: Array<PipelineTag>;
    runs: Array<Run>;
    schedules: Array<Schedule>;
    sensors: Array<Sensor>;
    solidHandle: Maybe<SolidHandle>;
    solidHandles: Array<SolidHandle>;
    solids: Array<Solid>;
    tags: Array<PipelineTag>;
  };

type JobDagsterTypeOrErrorArgs = {
  dagsterTypeName: Scalars['String']['input'];
};

type JobPartitionArgs = {
  partitionName: Scalars['String']['input'];
  selectedAssetKeys?: InputMaybe<Array<AssetKeyInput>>;
};

type JobPartitionKeysOrErrorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  reverse?: InputMaybe<Scalars['Boolean']['input']>;
  selectedAssetKeys?: InputMaybe<Array<AssetKeyInput>>;
};

type JobRunsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type JobSolidHandleArgs = {
  handleID: Scalars['String']['input'];
};

type JobSolidHandlesArgs = {
  parentHandleID?: InputMaybe<Scalars['String']['input']>;
};

type JobMetadataEntry = MetadataEntry & {
  __typename: 'JobMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  jobName: Scalars['String']['output'];
  label: Scalars['String']['output'];
  locationName: Scalars['String']['output'];
  repositoryName: Maybe<Scalars['String']['output']>;
};

type JobOrPipelineSelector = {
  assetCheckSelection?: InputMaybe<Array<AssetCheckHandleInput>>;
  assetSelection?: InputMaybe<Array<AssetKeyInput>>;
  jobName?: InputMaybe<Scalars['String']['input']>;
  pipelineName?: InputMaybe<Scalars['String']['input']>;
  repositoryLocationName: Scalars['String']['input'];
  repositoryName: Scalars['String']['input'];
  solidSelection?: InputMaybe<Array<Scalars['String']['input']>>;
};

type JobWithOps = {
  __typename: 'JobWithOps';
  jobName: Scalars['String']['output'];
  opHandleIDs: Array<Scalars['String']['output']>;
};

type JsonMetadataEntry = MetadataEntry & {
  __typename: 'JsonMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  jsonString: Scalars['String']['output'];
  label: Scalars['String']['output'];
};

type LaunchBackfillMutation = {
  __typename: 'LaunchBackfillMutation';
  Output: LaunchBackfillResult;
};

type LaunchBackfillParams = {
  allPartitions?: InputMaybe<Scalars['Boolean']['input']>;
  assetSelection?: InputMaybe<Array<AssetKeyInput>>;
  description?: InputMaybe<Scalars['String']['input']>;
  forceSynchronousSubmission?: InputMaybe<Scalars['Boolean']['input']>;
  fromFailure?: InputMaybe<Scalars['Boolean']['input']>;
  includeMissingUpstream?: InputMaybe<Scalars['Boolean']['input']>;
  partitionNames?: InputMaybe<Array<Scalars['String']['input']>>;
  partitionsByAssets?: InputMaybe<Array<InputMaybe<PartitionsByAssetSelector>>>;
  reexecutionSteps?: InputMaybe<Array<Scalars['String']['input']>>;
  runConfigData?: InputMaybe<Scalars['RunConfigData']['input']>;
  selector?: InputMaybe<PartitionSetSelector>;
  tags?: InputMaybe<Array<ExecutionTag>>;
  title?: InputMaybe<Scalars['String']['input']>;
};

type LaunchBackfillResult =
  | ConflictingExecutionParamsError
  | InvalidOutputError
  | InvalidStepError
  | InvalidSubsetError
  | LaunchBackfillSuccess
  | NoModeProvidedError
  | PartitionKeysNotFoundError
  | PartitionSetNotFoundError
  | PipelineNotFoundError
  | PresetNotFoundError
  | PythonError
  | RunConfigValidationInvalid
  | RunConflict
  | UnauthorizedError;

type LaunchBackfillSuccess = {
  __typename: 'LaunchBackfillSuccess';
  backfillId: Scalars['String']['output'];
  launchedRunIds: Maybe<Array<Maybe<Scalars['String']['output']>>>;
};

type LaunchMultipleRunsMutation = {
  __typename: 'LaunchMultipleRunsMutation';
  Output: LaunchMultipleRunsResultOrError;
};

type LaunchMultipleRunsResult = {
  __typename: 'LaunchMultipleRunsResult';
  launchMultipleRunsResult: Array<LaunchRunResult>;
};

type LaunchMultipleRunsResultOrError = LaunchMultipleRunsResult | PythonError;

type LaunchPipelineRunSuccess = {
  run: Run;
};

type LaunchRunMutation = {
  __typename: 'LaunchRunMutation';
  Output: LaunchRunResult;
};

type LaunchRunReexecutionMutation = {
  __typename: 'LaunchRunReexecutionMutation';
  Output: LaunchRunReexecutionResult;
};

type LaunchRunReexecutionResult =
  | ConflictingExecutionParamsError
  | InvalidOutputError
  | InvalidStepError
  | InvalidSubsetError
  | LaunchRunSuccess
  | NoModeProvidedError
  | PipelineNotFoundError
  | PresetNotFoundError
  | PythonError
  | RunConfigValidationInvalid
  | RunConflict
  | UnauthorizedError;

type LaunchRunResult =
  | ConflictingExecutionParamsError
  | InvalidOutputError
  | InvalidStepError
  | InvalidSubsetError
  | LaunchRunSuccess
  | NoModeProvidedError
  | PipelineNotFoundError
  | PresetNotFoundError
  | PythonError
  | RunConfigValidationInvalid
  | RunConflict
  | UnauthorizedError;

type LaunchRunSuccess = LaunchPipelineRunSuccess & {
  __typename: 'LaunchRunSuccess';
  run: Run;
};

type ListDagsterType = DagsterType &
  WrappingDagsterType & {
    __typename: 'ListDagsterType';
    description: Maybe<Scalars['String']['output']>;
    displayName: Scalars['String']['output'];
    innerTypes: Array<ListDagsterType | NullableDagsterType | RegularDagsterType>;
    inputSchemaType: Maybe<
      | ArrayConfigType
      | CompositeConfigType
      | EnumConfigType
      | MapConfigType
      | NullableConfigType
      | RegularConfigType
      | ScalarUnionConfigType
    >;
    isBuiltin: Scalars['Boolean']['output'];
    isList: Scalars['Boolean']['output'];
    isNothing: Scalars['Boolean']['output'];
    isNullable: Scalars['Boolean']['output'];
    key: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    name: Maybe<Scalars['String']['output']>;
    ofType: ListDagsterType | NullableDagsterType | RegularDagsterType;
    outputSchemaType: Maybe<
      | ArrayConfigType
      | CompositeConfigType
      | EnumConfigType
      | MapConfigType
      | NullableConfigType
      | RegularConfigType
      | ScalarUnionConfigType
    >;
  };

type LoadedInputEvent = DisplayableEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'LoadedInputEvent';
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    inputName: Scalars['String']['output'];
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    managerKey: Scalars['String']['output'];
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
    upstreamOutputName: Maybe<Scalars['String']['output']>;
    upstreamStepKey: Maybe<Scalars['String']['output']>;
  };

type LocalFileCodeReference = {
  __typename: 'LocalFileCodeReference';
  filePath: Scalars['String']['output'];
  label: Maybe<Scalars['String']['output']>;
  lineNumber: Maybe<Scalars['Int']['output']>;
};

type LocationStateChangeEvent = {
  __typename: 'LocationStateChangeEvent';
  eventType: LocationStateChangeEventType;
  locationName: Scalars['String']['output'];
  message: Scalars['String']['output'];
  serverId: Maybe<Scalars['String']['output']>;
};

export {LocationStateChangeEventType};

type LocationStateChangeSubscription = {
  __typename: 'LocationStateChangeSubscription';
  event: LocationStateChangeEvent;
};

export {LogLevel};

type LogMessageEvent = MessageEvent & {
  __typename: 'LogMessageEvent';
  eventType: Maybe<DagsterEventType>;
  level: LogLevel;
  message: Scalars['String']['output'];
  runId: Scalars['String']['output'];
  solidHandleID: Maybe<Scalars['String']['output']>;
  stepKey: Maybe<Scalars['String']['output']>;
  timestamp: Scalars['String']['output'];
};

type LogRetrievalShellCommand = {
  __typename: 'LogRetrievalShellCommand';
  stderr: Maybe<Scalars['String']['output']>;
  stdout: Maybe<Scalars['String']['output']>;
};

type LogTelemetryMutationResult = LogTelemetrySuccess | PythonError;

type LogTelemetrySuccess = {
  __typename: 'LogTelemetrySuccess';
  action: Scalars['String']['output'];
};

type Logger = {
  __typename: 'Logger';
  configField: Maybe<ConfigTypeField>;
  description: Maybe<Scalars['String']['output']>;
  name: Scalars['String']['output'];
};

type LogsCapturedEvent = MessageEvent & {
  __typename: 'LogsCapturedEvent';
  eventType: Maybe<DagsterEventType>;
  externalStderrUrl: Maybe<Scalars['String']['output']>;
  externalStdoutUrl: Maybe<Scalars['String']['output']>;
  externalUrl: Maybe<Scalars['String']['output']>;
  fileKey: Scalars['String']['output'];
  level: LogLevel;
  logKey: Scalars['String']['output'];
  message: Scalars['String']['output'];
  pid: Maybe<Scalars['Int']['output']>;
  runId: Scalars['String']['output'];
  shellCmd: Maybe<LogRetrievalShellCommand>;
  solidHandleID: Maybe<Scalars['String']['output']>;
  stepKey: Maybe<Scalars['String']['output']>;
  stepKeys: Maybe<Array<Scalars['String']['output']>>;
  timestamp: Scalars['String']['output'];
};

type MapConfigType = ConfigType & {
  __typename: 'MapConfigType';
  description: Maybe<Scalars['String']['output']>;
  isSelector: Scalars['Boolean']['output'];
  key: Scalars['String']['output'];
  keyLabelName: Maybe<Scalars['String']['output']>;
  keyType:
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType;
  recursiveConfigTypes: Array<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
  typeParamKeys: Array<Scalars['String']['output']>;
  valueType:
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType;
};

type MarkdownMetadataEntry = MetadataEntry & {
  __typename: 'MarkdownMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  mdStr: Scalars['String']['output'];
};

type MarkerEvent = {
  markerEnd: Maybe<Scalars['String']['output']>;
  markerStart: Maybe<Scalars['String']['output']>;
};

type MarshalledInput = {
  inputName: Scalars['String']['input'];
  key: Scalars['String']['input'];
};

type MarshalledOutput = {
  key: Scalars['String']['input'];
  outputName: Scalars['String']['input'];
};

type MaterializationEvent = DisplayableEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'MaterializationEvent';
    assetKey: Maybe<AssetKey>;
    assetLineage: Array<AssetLineageInfo>;
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    partition: Maybe<Scalars['String']['output']>;
    runId: Scalars['String']['output'];
    runOrError: RunOrError;
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    stepStats: RunStepStats;
    tags: Array<EventTag>;
    timestamp: Scalars['String']['output'];
  };

type MaterializationUpstreamDataVersion = {
  __typename: 'MaterializationUpstreamDataVersion';
  assetKey: AssetKey;
  downstreamAssetKey: AssetKey;
  timestamp: Scalars['String']['output'];
};

type MaterializedPartitionRangeStatuses2D = {
  __typename: 'MaterializedPartitionRangeStatuses2D';
  primaryDimEndKey: Scalars['String']['output'];
  primaryDimEndTime: Maybe<Scalars['Float']['output']>;
  primaryDimStartKey: Scalars['String']['output'];
  primaryDimStartTime: Maybe<Scalars['Float']['output']>;
  secondaryDim: PartitionStatus1D;
};

type MessageEvent = {
  eventType: Maybe<DagsterEventType>;
  level: LogLevel;
  message: Scalars['String']['output'];
  runId: Scalars['String']['output'];
  solidHandleID: Maybe<Scalars['String']['output']>;
  stepKey: Maybe<Scalars['String']['output']>;
  timestamp: Scalars['String']['output'];
};

type MetadataEntry = {
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
};

type MetadataItemDefinition = {
  __typename: 'MetadataItemDefinition';
  key: Scalars['String']['output'];
  value: Scalars['String']['output'];
};

type MissingFieldConfigError = PipelineConfigValidationError & {
  __typename: 'MissingFieldConfigError';
  field: ConfigTypeField;
  message: Scalars['String']['output'];
  path: Array<Scalars['String']['output']>;
  reason: EvaluationErrorReason;
  stack: EvaluationStack;
};

type MissingFieldsConfigError = PipelineConfigValidationError & {
  __typename: 'MissingFieldsConfigError';
  fields: Array<ConfigTypeField>;
  message: Scalars['String']['output'];
  path: Array<Scalars['String']['output']>;
  reason: EvaluationErrorReason;
  stack: EvaluationStack;
};

type MissingRunIdErrorEvent = {
  __typename: 'MissingRunIdErrorEvent';
  invalidRunId: Scalars['String']['output'];
};

type Mode = {
  __typename: 'Mode';
  description: Maybe<Scalars['String']['output']>;
  id: Scalars['String']['output'];
  loggers: Array<Logger>;
  name: Scalars['String']['output'];
  resources: Array<Resource>;
};

type ModeNotFoundError = Error & {
  __typename: 'ModeNotFoundError';
  message: Scalars['String']['output'];
  mode: Scalars['String']['output'];
};

type MultiPartitionStatuses = {
  __typename: 'MultiPartitionStatuses';
  primaryDimensionName: Scalars['String']['output'];
  ranges: Array<MaterializedPartitionRangeStatuses2D>;
};

type Mutation = {
  __typename: 'Mutation';
  addDynamicPartition: AddDynamicPartitionResult;
  cancelPartitionBackfill: CancelBackfillResult;
  deleteAppManagedComponent: DeleteAppManagedComponentResult;
  deleteConcurrencyLimit: Scalars['Boolean']['output'];
  deleteDynamicPartitions: DeleteDynamicPartitionsResult;
  deletePipelineRun: DeletePipelineRunResult;
  deleteRun: DeletePipelineRunResult;
  freeConcurrencySlots: Scalars['Boolean']['output'];
  freeConcurrencySlotsForRun: Scalars['Boolean']['output'];
  launchMultipleRuns: LaunchMultipleRunsResultOrError;
  launchPartitionBackfill: LaunchBackfillResult;
  launchPipelineExecution: LaunchRunResult;
  launchPipelineReexecution: LaunchRunReexecutionResult;
  launchRun: LaunchRunResult;
  launchRunReexecution: LaunchRunReexecutionResult;
  logTelemetry: LogTelemetryMutationResult;
  reexecutePartitionBackfill: LaunchBackfillResult;
  refreshComponentState: RefreshComponentStateResult;
  reloadRepositoryLocation: ReloadRepositoryLocationMutationResult;
  reloadWorkspace: ReloadWorkspaceMutationResult;
  reportAssetCheckEvaluations: ReportAssetCheckEvaluationResult;
  reportRunlessAssetEvents: ReportRunlessAssetEventsResult;
  resetSchedule: ScheduleMutationResult;
  resetSensor: SensorOrError;
  resumePartitionBackfill: ResumeBackfillResult;
  scheduleDryRun: ScheduleDryRunResult;
  sensorDryRun: SensorDryRunResult;
  setAppManagedComponent: SetAppManagedComponentResult;
  setAutoMaterializePaused: Scalars['Boolean']['output'];
  setConcurrencyLimit: Scalars['Boolean']['output'];
  setNuxSeen: Scalars['Boolean']['output'];
  setSensorCursor: SensorOrError;
  shutdownRepositoryLocation: ShutdownRepositoryLocationMutationResult;
  startSchedule: ScheduleMutationResult;
  startSensor: SensorOrError;
  stopRunningSchedule: ScheduleMutationResult;
  stopSensor: StopSensorMutationResultOrError;
  terminatePipelineExecution: TerminateRunResult;
  terminateRun: TerminateRunResult;
  terminateRuns: TerminateRunsResultOrError;
  wipeAssets: AssetWipeMutationResult;
};

type MutationAddDynamicPartitionArgs = {
  partitionKey: Scalars['String']['input'];
  partitionsDefName: Scalars['String']['input'];
  repositorySelector: RepositorySelector;
};

type MutationCancelPartitionBackfillArgs = {
  backfillId: Scalars['String']['input'];
};

type MutationDeleteAppManagedComponentArgs = {
  componentId: Scalars['String']['input'];
  locationName: Scalars['String']['input'];
};

type MutationDeleteConcurrencyLimitArgs = {
  concurrencyKey: Scalars['String']['input'];
};

type MutationDeleteDynamicPartitionsArgs = {
  partitionKeys: Array<Scalars['String']['input']>;
  partitionsDefName: Scalars['String']['input'];
  repositorySelector: RepositorySelector;
  wipeMaterializations?: InputMaybe<Scalars['Boolean']['input']>;
};

type MutationDeletePipelineRunArgs = {
  runId: Scalars['String']['input'];
};

type MutationDeleteRunArgs = {
  runId: Scalars['String']['input'];
};

type MutationFreeConcurrencySlotsArgs = {
  runId: Scalars['String']['input'];
  stepKey?: InputMaybe<Scalars['String']['input']>;
};

type MutationFreeConcurrencySlotsForRunArgs = {
  runId: Scalars['String']['input'];
};

type MutationLaunchMultipleRunsArgs = {
  executionParamsList: Array<ExecutionParams>;
};

type MutationLaunchPartitionBackfillArgs = {
  backfillParams: LaunchBackfillParams;
};

type MutationLaunchPipelineExecutionArgs = {
  executionParams: ExecutionParams;
};

type MutationLaunchPipelineReexecutionArgs = {
  executionParams?: InputMaybe<ExecutionParams>;
  reexecutionParams?: InputMaybe<ReexecutionParams>;
};

type MutationLaunchRunArgs = {
  executionParams: ExecutionParams;
};

type MutationLaunchRunReexecutionArgs = {
  executionParams?: InputMaybe<ExecutionParams>;
  reexecutionParams?: InputMaybe<ReexecutionParams>;
};

type MutationLogTelemetryArgs = {
  action: Scalars['String']['input'];
  clientId: Scalars['String']['input'];
  clientTime: Scalars['String']['input'];
  metadata: Scalars['String']['input'];
};

type MutationReexecutePartitionBackfillArgs = {
  reexecutionParams?: InputMaybe<ReexecutionParams>;
};

type MutationRefreshComponentStateArgs = {
  defsStateKey: Scalars['String']['input'];
  locationName: Scalars['String']['input'];
};

type MutationReloadRepositoryLocationArgs = {
  repositoryLocationName: Scalars['String']['input'];
};

type MutationReportAssetCheckEvaluationsArgs = {
  eventParams: ReportAssetCheckEvaluationsParams;
};

type MutationReportRunlessAssetEventsArgs = {
  eventParams: ReportRunlessAssetEventsParams;
};

type MutationResetScheduleArgs = {
  scheduleSelector: ScheduleSelector;
};

type MutationResetSensorArgs = {
  sensorSelector: SensorSelector;
};

type MutationResumePartitionBackfillArgs = {
  backfillId: Scalars['String']['input'];
};

type MutationScheduleDryRunArgs = {
  selectorData: ScheduleSelector;
  timestamp?: InputMaybe<Scalars['Float']['input']>;
};

type MutationSensorDryRunArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  selectorData: SensorSelector;
};

type MutationSetAppManagedComponentArgs = {
  attributes: Scalars['String']['input'];
  componentId: Scalars['String']['input'];
  componentType: Scalars['String']['input'];
  locationName: Scalars['String']['input'];
};

type MutationSetAutoMaterializePausedArgs = {
  paused: Scalars['Boolean']['input'];
};

type MutationSetConcurrencyLimitArgs = {
  concurrencyKey: Scalars['String']['input'];
  limit: Scalars['Int']['input'];
};

type MutationSetSensorCursorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  sensorSelector: SensorSelector;
};

type MutationShutdownRepositoryLocationArgs = {
  repositoryLocationName: Scalars['String']['input'];
};

type MutationStartScheduleArgs = {
  scheduleSelector: ScheduleSelector;
};

type MutationStartSensorArgs = {
  sensorSelector: SensorSelector;
};

type MutationStopRunningScheduleArgs = {
  id?: InputMaybe<Scalars['String']['input']>;
  scheduleOriginId?: InputMaybe<Scalars['String']['input']>;
  scheduleSelectorId?: InputMaybe<Scalars['String']['input']>;
};

type MutationStopSensorArgs = {
  id?: InputMaybe<Scalars['String']['input']>;
  jobOriginId?: InputMaybe<Scalars['String']['input']>;
  jobSelectorId?: InputMaybe<Scalars['String']['input']>;
};

type MutationTerminatePipelineExecutionArgs = {
  runId: Scalars['String']['input'];
  terminatePolicy?: InputMaybe<TerminateRunPolicy>;
};

type MutationTerminateRunArgs = {
  runId: Scalars['String']['input'];
  terminatePolicy?: InputMaybe<TerminateRunPolicy>;
};

type MutationTerminateRunsArgs = {
  runIds: Array<Scalars['String']['input']>;
  terminatePolicy?: InputMaybe<TerminateRunPolicy>;
};

type MutationWipeAssetsArgs = {
  assetPartitionRanges: Array<PartitionsByAssetSelector>;
};

type NestedResourceEntry = {
  __typename: 'NestedResourceEntry';
  name: Scalars['String']['output'];
  resource: Maybe<ResourceDetails>;
  type: NestedResourceType;
};

export {NestedResourceType};

type NoModeProvidedError = Error & {
  __typename: 'NoModeProvidedError';
  message: Scalars['String']['output'];
  pipelineName: Scalars['String']['output'];
};

type NodeInvocationSite = {
  __typename: 'NodeInvocationSite';
  pipeline: Pipeline;
  solidHandle: SolidHandle;
};

type NotebookMetadataEntry = MetadataEntry & {
  __typename: 'NotebookMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  path: Scalars['String']['output'];
};

type NullMetadataEntry = MetadataEntry & {
  __typename: 'NullMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
};

type NullableConfigType = ConfigType &
  WrappingConfigType & {
    __typename: 'NullableConfigType';
    description: Maybe<Scalars['String']['output']>;
    isSelector: Scalars['Boolean']['output'];
    key: Scalars['String']['output'];
    ofType:
      | ArrayConfigType
      | CompositeConfigType
      | EnumConfigType
      | MapConfigType
      | NullableConfigType
      | RegularConfigType
      | ScalarUnionConfigType;
    recursiveConfigTypes: Array<
      | ArrayConfigType
      | CompositeConfigType
      | EnumConfigType
      | MapConfigType
      | NullableConfigType
      | RegularConfigType
      | ScalarUnionConfigType
    >;
    typeParamKeys: Array<Scalars['String']['output']>;
  };

type NullableDagsterType = DagsterType &
  WrappingDagsterType & {
    __typename: 'NullableDagsterType';
    description: Maybe<Scalars['String']['output']>;
    displayName: Scalars['String']['output'];
    innerTypes: Array<ListDagsterType | NullableDagsterType | RegularDagsterType>;
    inputSchemaType: Maybe<
      | ArrayConfigType
      | CompositeConfigType
      | EnumConfigType
      | MapConfigType
      | NullableConfigType
      | RegularConfigType
      | ScalarUnionConfigType
    >;
    isBuiltin: Scalars['Boolean']['output'];
    isList: Scalars['Boolean']['output'];
    isNothing: Scalars['Boolean']['output'];
    isNullable: Scalars['Boolean']['output'];
    key: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    name: Maybe<Scalars['String']['output']>;
    ofType: ListDagsterType | NullableDagsterType | RegularDagsterType;
    outputSchemaType: Maybe<
      | ArrayConfigType
      | CompositeConfigType
      | EnumConfigType
      | MapConfigType
      | NullableConfigType
      | RegularConfigType
      | ScalarUnionConfigType
    >;
  };

type ObjectStoreOperationEvent = MessageEvent &
  StepEvent & {
    __typename: 'ObjectStoreOperationEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    operationResult: ObjectStoreOperationResult;
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ObjectStoreOperationResult = DisplayableEvent & {
  __typename: 'ObjectStoreOperationResult';
  description: Maybe<Scalars['String']['output']>;
  label: Maybe<Scalars['String']['output']>;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  op: ObjectStoreOperationType;
};

export {ObjectStoreOperationType};

type ObservationEvent = DisplayableEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ObservationEvent';
    assetKey: Maybe<AssetKey>;
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    partition: Maybe<Scalars['String']['output']>;
    runId: Scalars['String']['output'];
    runOrError: RunOrError;
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    stepStats: RunStepStats;
    tags: Array<EventTag>;
    timestamp: Scalars['String']['output'];
  };

type Output = {
  __typename: 'Output';
  definition: OutputDefinition;
  dependedBy: Array<Input>;
  solid: Solid;
};

type OutputDefinition = {
  __typename: 'OutputDefinition';
  description: Maybe<Scalars['String']['output']>;
  isDynamic: Maybe<Scalars['Boolean']['output']>;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  name: Scalars['String']['output'];
  type: ListDagsterType | NullableDagsterType | RegularDagsterType;
};

type OutputMapping = {
  __typename: 'OutputMapping';
  definition: OutputDefinition;
  mappedOutput: Output;
};

type ParentMaterializedRuleEvaluationData = {
  __typename: 'ParentMaterializedRuleEvaluationData';
  updatedAssetKeys: Maybe<Array<AssetKey>>;
  willUpdateAssetKeys: Maybe<Array<AssetKey>>;
};

type Partition = {
  __typename: 'Partition';
  mode: Scalars['String']['output'];
  name: Scalars['String']['output'];
  partitionSetName: Scalars['String']['output'];
  runConfigOrError: PartitionRunConfigOrError;
  runs: Array<Run>;
  solidSelection: Maybe<Array<Scalars['String']['output']>>;
  status: Maybe<RunStatus>;
  tagsOrError: PartitionTagsOrError;
};

type PartitionRunsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  filter?: InputMaybe<RunsFilter>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type PartitionBackfill = RunsFeedEntry & {
  __typename: 'PartitionBackfill';
  assetBackfillData: Maybe<AssetBackfillData>;
  assetCheckSelection: Maybe<Array<AssetCheckhandle>>;
  assetSelection: Maybe<Array<AssetKey>>;
  cancelableRuns: Array<Run>;
  creationTime: Scalars['Float']['output'];
  description: Maybe<Scalars['String']['output']>;
  endTime: Maybe<Scalars['Float']['output']>;
  endTimestamp: Maybe<Scalars['Float']['output']>;
  error: Maybe<PythonError>;
  fromFailure: Scalars['Boolean']['output'];
  hasCancelPermission: Scalars['Boolean']['output'];
  hasResumePermission: Scalars['Boolean']['output'];
  id: Scalars['ID']['output'];
  isAssetBackfill: Scalars['Boolean']['output'];
  isValidSerialization: Scalars['Boolean']['output'];
  jobName: Maybe<Scalars['String']['output']>;
  logEvents: InstigationEventConnection;
  numCancelable: Scalars['Int']['output'];
  numPartitions: Maybe<Scalars['Int']['output']>;
  partitionNames: Maybe<Array<Scalars['String']['output']>>;
  partitionSet: Maybe<PartitionSet>;
  partitionSetName: Maybe<Scalars['String']['output']>;
  partitionStatusCounts: Array<PartitionStatusCounts>;
  partitionStatuses: Maybe<PartitionStatuses>;
  partitionsTargetedForAssetKey: Maybe<AssetBackfillTargetPartitions>;
  reexecutionSteps: Maybe<Array<Scalars['String']['output']>>;
  runStatus: RunStatus;
  runs: Array<Run>;
  startTime: Maybe<Scalars['Float']['output']>;
  status: BulkActionStatus;
  tags: Array<PipelineTag>;
  timestamp: Scalars['Float']['output'];
  title: Maybe<Scalars['String']['output']>;
  unfinishedRuns: Array<Run>;
  user: Maybe<Scalars['String']['output']>;
};

type PartitionBackfillCancelableRunsArgs = {
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type PartitionBackfillLogEventsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
};

type PartitionBackfillPartitionsTargetedForAssetKeyArgs = {
  assetKey?: InputMaybe<AssetKeyInput>;
};

type PartitionBackfillRunsArgs = {
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type PartitionBackfillUnfinishedRunsArgs = {
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type PartitionBackfillOrError = BackfillNotFoundError | PartitionBackfill | PythonError;

type PartitionBackfills = {
  __typename: 'PartitionBackfills';
  results: Array<PartitionBackfill>;
};

type PartitionBackfillsOrError = PartitionBackfills | PythonError;

type PartitionDefinition = {
  __typename: 'PartitionDefinition';
  description: Scalars['String']['output'];
  dimensionTypes: Array<DimensionDefinitionType>;
  fmt: Maybe<Scalars['String']['output']>;
  name: Maybe<Scalars['String']['output']>;
  type: PartitionDefinitionType;
};

export {PartitionDefinitionType};

type PartitionKeyConnection = {
  __typename: 'PartitionKeyConnection';
  cursor: Scalars['String']['output'];
  hasMore: Scalars['Boolean']['output'];
  results: Array<Scalars['String']['output']>;
};

type PartitionKeyRange = {
  __typename: 'PartitionKeyRange';
  end: Scalars['String']['output'];
  start: Scalars['String']['output'];
};

type PartitionKeys = {
  __typename: 'PartitionKeys';
  partitionKeys: Array<Scalars['String']['output']>;
};

type PartitionKeysNotFoundError = Error & {
  __typename: 'PartitionKeysNotFoundError';
  message: Scalars['String']['output'];
  partitionKeys: Array<Scalars['String']['output']>;
};

type PartitionKeysOrError = PartitionKeys | PartitionSubsetDeserializationError;

type PartitionMapping = {
  __typename: 'PartitionMapping';
  className: Scalars['String']['output'];
  description: Scalars['String']['output'];
};

type PartitionRange = {
  __typename: 'PartitionRange';
  end: Scalars['String']['output'];
  start: Scalars['String']['output'];
};

type PartitionRangeSelector = {
  end: Scalars['String']['input'];
  start: Scalars['String']['input'];
};

export {PartitionRangeStatus};

type PartitionRun = {
  __typename: 'PartitionRun';
  id: Scalars['String']['output'];
  partitionName: Scalars['String']['output'];
  run: Maybe<Run>;
};

type PartitionRunConfig = {
  __typename: 'PartitionRunConfig';
  yaml: Scalars['String']['output'];
};

type PartitionRunConfigOrError = PartitionRunConfig | PythonError;

type PartitionSet = {
  __typename: 'PartitionSet';
  backfills: Array<PartitionBackfill>;
  hasCancelBackfillPermission: Scalars['Boolean']['output'];
  hasLaunchBackfillPermission: Scalars['Boolean']['output'];
  id: Scalars['ID']['output'];
  mode: Scalars['String']['output'];
  name: Scalars['String']['output'];
  partition: Maybe<Partition>;
  partitionRuns: Array<PartitionRun>;
  partitionStatusesOrError: PartitionStatusesOrError;
  partitionsOrError: PartitionsOrError;
  pipelineName: Scalars['String']['output'];
  repositoryOrigin: RepositoryOrigin;
  solidSelection: Maybe<Array<Scalars['String']['output']>>;
};

type PartitionSetBackfillsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type PartitionSetPartitionArgs = {
  partitionName: Scalars['String']['input'];
};

type PartitionSetPartitionsOrErrorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  reverse?: InputMaybe<Scalars['Boolean']['input']>;
};

type PartitionSetNotFoundError = Error & {
  __typename: 'PartitionSetNotFoundError';
  message: Scalars['String']['output'];
  partitionSetName: Scalars['String']['output'];
};

type PartitionSetOrError = PartitionSet | PartitionSetNotFoundError | PythonError;

type PartitionSetSelector = {
  partitionSetName: Scalars['String']['input'];
  repositorySelector: RepositorySelector;
};

type PartitionSets = {
  __typename: 'PartitionSets';
  results: Array<PartitionSet>;
};

type PartitionSetsOrError = PartitionSets | PipelineNotFoundError | PythonError;

type PartitionStats = {
  __typename: 'PartitionStats';
  numFailed: Scalars['Int']['output'];
  numMaterialized: Scalars['Int']['output'];
  numMaterializing: Scalars['Int']['output'];
  numPartitions: Scalars['Int']['output'];
};

type PartitionStatus = {
  __typename: 'PartitionStatus';
  id: Scalars['String']['output'];
  partitionName: Scalars['String']['output'];
  runDuration: Maybe<Scalars['Float']['output']>;
  runId: Maybe<Scalars['String']['output']>;
  runStatus: Maybe<RunStatus>;
};

type PartitionStatus1D = DefaultPartitionStatuses | TimePartitionStatuses;

type PartitionStatusCounts = {
  __typename: 'PartitionStatusCounts';
  count: Scalars['Int']['output'];
  runStatus: RunStatus;
};

type PartitionStatuses = {
  __typename: 'PartitionStatuses';
  results: Array<PartitionStatus>;
};

type PartitionStatusesOrError = PartitionStatuses | PythonError;

type PartitionSubsetDeserializationError = Error & {
  __typename: 'PartitionSubsetDeserializationError';
  message: Scalars['String']['output'];
};

type PartitionTags = {
  __typename: 'PartitionTags';
  results: Array<PipelineTag>;
};

type PartitionTagsAndConfig = {
  __typename: 'PartitionTagsAndConfig';
  jobName: Scalars['String']['output'];
  name: Scalars['String']['output'];
  runConfigOrError: PartitionRunConfigOrError;
  tagsOrError: PartitionTagsOrError;
};

type PartitionTagsOrError = PartitionTags | PythonError;

type PartitionedAssetConditionEvaluationNode = {
  __typename: 'PartitionedAssetConditionEvaluationNode';
  childUniqueIds: Array<Scalars['String']['output']>;
  description: Scalars['String']['output'];
  endTimestamp: Maybe<Scalars['Float']['output']>;
  entityKey: EntityKey;
  numCandidates: Maybe<Scalars['Int']['output']>;
  numTrue: Maybe<Scalars['Int']['output']>;
  startTimestamp: Maybe<Scalars['Float']['output']>;
  uniqueId: Scalars['String']['output'];
};

type Partitions = {
  __typename: 'Partitions';
  results: Array<Partition>;
};

type PartitionsByAssetSelector = {
  assetKey: AssetKeyInput;
  partitions?: InputMaybe<PartitionsSelector>;
};

type PartitionsOrError = Partitions | PythonError;

type PartitionsSelector = {
  range?: InputMaybe<PartitionRangeSelector>;
  ranges?: InputMaybe<Array<PartitionRangeSelector>>;
};

type PathMetadataEntry = MetadataEntry & {
  __typename: 'PathMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  path: Scalars['String']['output'];
};

type PendingConcurrencyStep = {
  __typename: 'PendingConcurrencyStep';
  assignedTimestamp: Maybe<Scalars['Float']['output']>;
  enqueuedTimestamp: Scalars['Float']['output'];
  priority: Maybe<Scalars['Int']['output']>;
  runId: Scalars['String']['output'];
  stepKey: Scalars['String']['output'];
};

type Permission = {
  __typename: 'Permission';
  disabledReason: Maybe<Scalars['String']['output']>;
  permission: Scalars['String']['output'];
  value: Scalars['Boolean']['output'];
};

type Pipeline = IPipelineSnapshot &
  SolidContainer & {
    __typename: 'Pipeline';
    automationCondition: Maybe<AutomationCondition>;
    dagsterTypeOrError: DagsterTypeOrError;
    dagsterTypes: Array<ListDagsterType | NullableDagsterType | RegularDagsterType>;
    description: Maybe<Scalars['String']['output']>;
    externalJobSource: Maybe<Scalars['String']['output']>;
    graphName: Scalars['String']['output'];
    hasLaunchExecutionPermission: Scalars['Boolean']['output'];
    hasLaunchReexecutionPermission: Scalars['Boolean']['output'];
    id: Scalars['ID']['output'];
    isAssetJob: Scalars['Boolean']['output'];
    isJob: Scalars['Boolean']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    modes: Array<Mode>;
    name: Scalars['String']['output'];
    nodeNames: Array<Scalars['String']['output']>;
    owners: Array<DefinitionOwner>;
    parentSnapshotId: Maybe<Scalars['String']['output']>;
    partition: Maybe<PartitionTagsAndConfig>;
    partitionKeysOrError: PartitionKeys;
    pipelineSnapshotId: Scalars['String']['output'];
    presets: Array<PipelinePreset>;
    repository: Repository;
    runTags: Array<PipelineTag>;
    runs: Array<Run>;
    schedules: Array<Schedule>;
    sensors: Array<Sensor>;
    solidHandle: Maybe<SolidHandle>;
    solidHandles: Array<SolidHandle>;
    solids: Array<Solid>;
    tags: Array<PipelineTag>;
  };

type PipelineDagsterTypeOrErrorArgs = {
  dagsterTypeName: Scalars['String']['input'];
};

type PipelinePartitionArgs = {
  partitionName: Scalars['String']['input'];
  selectedAssetKeys?: InputMaybe<Array<AssetKeyInput>>;
};

type PipelinePartitionKeysOrErrorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  reverse?: InputMaybe<Scalars['Boolean']['input']>;
  selectedAssetKeys?: InputMaybe<Array<AssetKeyInput>>;
};

type PipelineRunsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type PipelineSolidHandleArgs = {
  handleID: Scalars['String']['input'];
};

type PipelineSolidHandlesArgs = {
  parentHandleID?: InputMaybe<Scalars['String']['input']>;
};

type PipelineConfigValidationError = {
  message: Scalars['String']['output'];
  path: Array<Scalars['String']['output']>;
  reason: EvaluationErrorReason;
  stack: EvaluationStack;
};

type PipelineConfigValidationInvalid = {
  errors: Array<
    | FieldNotDefinedConfigError
    | FieldsNotDefinedConfigError
    | MissingFieldConfigError
    | MissingFieldsConfigError
    | RuntimeMismatchConfigError
    | SelectorTypeConfigError
  >;
  pipelineName: Scalars['String']['output'];
};

type PipelineConfigValidationResult =
  | InvalidSubsetError
  | PipelineConfigValidationValid
  | PipelineNotFoundError
  | PythonError
  | RunConfigValidationInvalid;

type PipelineConfigValidationValid = {
  __typename: 'PipelineConfigValidationValid';
  pipelineName: Scalars['String']['output'];
};

type PipelineNotFoundError = Error & {
  __typename: 'PipelineNotFoundError';
  message: Scalars['String']['output'];
  pipelineName: Scalars['String']['output'];
  repositoryLocationName: Scalars['String']['output'];
  repositoryName: Scalars['String']['output'];
};

type PipelineOrError = InvalidSubsetError | Pipeline | PipelineNotFoundError | PythonError;

type PipelinePreset = {
  __typename: 'PipelinePreset';
  mode: Scalars['String']['output'];
  name: Scalars['String']['output'];
  runConfigYaml: Scalars['String']['output'];
  solidSelection: Maybe<Array<Scalars['String']['output']>>;
  tags: Array<PipelineTag>;
};

type PipelineReference = {
  name: Scalars['String']['output'];
  solidSelection: Maybe<Array<Scalars['String']['output']>>;
};

type PipelineRun = {
  assets: Array<Asset>;
  canTerminate: Scalars['Boolean']['output'];
  capturedLogs: CapturedLogs;
  eventConnection: EventConnection;
  executionPlan: Maybe<ExecutionPlan>;
  id: Scalars['ID']['output'];
  jobName: Scalars['String']['output'];
  mode: Scalars['String']['output'];
  parentRunId: Maybe<Scalars['String']['output']>;
  pipeline: PipelineSnapshot | UnknownPipeline;
  pipelineName: Scalars['String']['output'];
  pipelineSnapshotId: Maybe<Scalars['String']['output']>;
  repositoryOrigin: Maybe<RepositoryOrigin>;
  rootRunId: Maybe<Scalars['String']['output']>;
  runConfig: Scalars['RunConfigData']['output'];
  runConfigYaml: Scalars['String']['output'];
  runId: Scalars['String']['output'];
  solidSelection: Maybe<Array<Scalars['String']['output']>>;
  stats: RunStatsSnapshotOrError;
  status: RunStatus;
  stepKeysToExecute: Maybe<Array<Scalars['String']['output']>>;
  stepStats: Array<RunStepStats>;
  tags: Array<PipelineTag>;
};

type PipelineRunCapturedLogsArgs = {
  fileKey: Scalars['String']['input'];
};

type PipelineRunEventConnectionArgs = {
  afterCursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type PipelineRunConflict = {
  message: Scalars['String']['output'];
};

type PipelineRunLogsSubscriptionFailure = {
  __typename: 'PipelineRunLogsSubscriptionFailure';
  message: Scalars['String']['output'];
  missingRunId: Maybe<Scalars['String']['output']>;
};

type PipelineRunLogsSubscriptionPayload =
  | PipelineRunLogsSubscriptionFailure
  | PipelineRunLogsSubscriptionSuccess;

type PipelineRunLogsSubscriptionSuccess = {
  __typename: 'PipelineRunLogsSubscriptionSuccess';
  cursor: Scalars['String']['output'];
  hasMorePastEvents: Scalars['Boolean']['output'];
  messages: Array<DagsterRunEvent>;
  run: Run;
};

type PipelineRunMetadataEntry = MetadataEntry & {
  __typename: 'PipelineRunMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  runId: Scalars['String']['output'];
};

type PipelineRunNotFoundError = {
  message: Scalars['String']['output'];
  runId: Scalars['String']['output'];
};

type PipelineRunStatsSnapshot = {
  endTime: Maybe<Scalars['Float']['output']>;
  enqueuedTime: Maybe<Scalars['Float']['output']>;
  expectations: Scalars['Int']['output'];
  id: Scalars['String']['output'];
  launchTime: Maybe<Scalars['Float']['output']>;
  materializations: Scalars['Int']['output'];
  runId: Scalars['String']['output'];
  startTime: Maybe<Scalars['Float']['output']>;
  stepsFailed: Scalars['Int']['output'];
  stepsSucceeded: Scalars['Int']['output'];
};

type PipelineRunStepStats = {
  endTime: Maybe<Scalars['Float']['output']>;
  expectationResults: Array<ExpectationResult>;
  materializations: Array<MaterializationEvent>;
  runId: Scalars['String']['output'];
  startTime: Maybe<Scalars['Float']['output']>;
  status: Maybe<StepEventStatus>;
  stepKey: Scalars['String']['output'];
};

type PipelineRuns = {
  count: Maybe<Scalars['Int']['output']>;
  results: Array<Run>;
};

type PipelineSelector = {
  assetCheckSelection?: InputMaybe<Array<AssetCheckHandleInput>>;
  assetSelection?: InputMaybe<Array<AssetKeyInput>>;
  pipelineName: Scalars['String']['input'];
  repositoryLocationName: Scalars['String']['input'];
  repositoryName: Scalars['String']['input'];
  solidSelection?: InputMaybe<Array<Scalars['String']['input']>>;
};

type PipelineSnapshot = IPipelineSnapshot &
  PipelineReference &
  SolidContainer & {
    __typename: 'PipelineSnapshot';
    dagsterTypeOrError: DagsterTypeOrError;
    dagsterTypes: Array<ListDagsterType | NullableDagsterType | RegularDagsterType>;
    description: Maybe<Scalars['String']['output']>;
    externalJobSource: Maybe<Scalars['String']['output']>;
    graphName: Scalars['String']['output'];
    id: Scalars['ID']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    modes: Array<Mode>;
    name: Scalars['String']['output'];
    owners: Array<DefinitionOwner>;
    parentSnapshotId: Maybe<Scalars['String']['output']>;
    pipelineSnapshotId: Scalars['String']['output'];
    runTags: Array<PipelineTag>;
    runs: Array<Run>;
    schedules: Array<Schedule>;
    sensors: Array<Sensor>;
    solidHandle: Maybe<SolidHandle>;
    solidHandles: Array<SolidHandle>;
    solidSelection: Maybe<Array<Scalars['String']['output']>>;
    solids: Array<Solid>;
    tags: Array<PipelineTag>;
  };

type PipelineSnapshotDagsterTypeOrErrorArgs = {
  dagsterTypeName: Scalars['String']['input'];
};

type PipelineSnapshotRunsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type PipelineSnapshotSolidHandleArgs = {
  handleID: Scalars['String']['input'];
};

type PipelineSnapshotSolidHandlesArgs = {
  parentHandleID?: InputMaybe<Scalars['String']['input']>;
};

type PipelineSnapshotNotFoundError = Error & {
  __typename: 'PipelineSnapshotNotFoundError';
  message: Scalars['String']['output'];
  snapshotId: Scalars['String']['output'];
};

type PipelineSnapshotOrError =
  | PipelineNotFoundError
  | PipelineSnapshot
  | PipelineSnapshotNotFoundError
  | PythonError;

type PipelineTag = {
  __typename: 'PipelineTag';
  key: Scalars['String']['output'];
  value: Scalars['String']['output'];
};

type PipelineTagAndValues = {
  __typename: 'PipelineTagAndValues';
  key: Scalars['String']['output'];
  values: Array<Scalars['String']['output']>;
};

type PoolConfig = {
  __typename: 'PoolConfig';
  defaultPoolLimit: Maybe<Scalars['Int']['output']>;
  opGranularityRunBuffer: Maybe<Scalars['Int']['output']>;
  poolGranularity: Maybe<Scalars['String']['output']>;
};

type PoolMetadataEntry = MetadataEntry & {
  __typename: 'PoolMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  pool: Scalars['String']['output'];
};

type PresetNotFoundError = Error & {
  __typename: 'PresetNotFoundError';
  message: Scalars['String']['output'];
  preset: Scalars['String']['output'];
};

type PythonArtifactMetadataEntry = MetadataEntry & {
  __typename: 'PythonArtifactMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  module: Scalars['String']['output'];
  name: Scalars['String']['output'];
};

type PythonError = Error & {
  __typename: 'PythonError';
  cause: Maybe<PythonError>;
  causes: Array<PythonError>;
  className: Maybe<Scalars['String']['output']>;
  errorChain: Array<ErrorChainLink>;
  message: Scalars['String']['output'];
  stack: Array<Scalars['String']['output']>;
};

type Query = {
  __typename: 'Query';
  allTopLevelResourceDetailsOrError: ResourceDetailsListOrError;
  appManagedComponentsForLocationOrError: AppManagedComponentsOrError;
  assetBackfillPreview: Array<AssetPartitions>;
  assetCheckExecutions: Array<AssetCheckExecution>;
  assetConditionEvaluationForPartition: Maybe<AssetConditionEvaluation>;
  assetConditionEvaluationRecordsOrError: Maybe<AssetConditionEvaluationRecordsOrError>;
  assetConditionEvaluationsForEvaluationId: Maybe<AssetConditionEvaluationRecordsOrError>;
  assetNodeAdditionalRequiredKeys: Array<AssetKey>;
  assetNodeDefinitionCollisions: Array<AssetNodeDefinitionCollision>;
  assetNodeOrError: AssetNodeOrError;
  assetNodes: Array<AssetNode>;
  assetOrError: AssetOrError;
  assetRecordsOrError: AssetRecordsOrError;
  assetsLatestInfo: Array<AssetLatestInfo>;
  assetsOrError: AssetsOrError;
  autoMaterializeAssetEvaluationsOrError: Maybe<AutoMaterializeAssetEvaluationRecordsOrError>;
  autoMaterializeEvaluationsForEvaluationId: Maybe<AutoMaterializeAssetEvaluationRecordsOrError>;
  autoMaterializeTicks: Array<InstigationTick>;
  canBulkTerminate: Scalars['Boolean']['output'];
  capturedLogs: CapturedLogs;
  capturedLogsMetadata: CapturedLogsMetadata;
  componentTypesForLocationOrError: ComponentTypesOrError;
  componentsForLocationOrError: ComponentsOrError;
  executionPlanOrError: ExecutionPlanOrError;
  graphOrError: GraphOrError;
  instance: Instance;
  instigationStateOrError: InstigationStateOrError;
  instigationStatesOrError: InstigationStatesOrError;
  isPipelineConfigValid: PipelineConfigValidationResult;
  latestDefsStateInfo: Maybe<DefsStateInfo>;
  locationStatusesOrError: WorkspaceLocationStatusEntriesOrError;
  logsForRun: EventConnectionOrError;
  partitionBackfillOrError: PartitionBackfillOrError;
  partitionBackfillsOrError: PartitionBackfillsOrError;
  partitionSetOrError: PartitionSetOrError;
  partitionSetsOrError: PartitionSetsOrError;
  permissions: Array<Permission>;
  pipelineOrError: PipelineOrError;
  pipelineRunOrError: RunOrError;
  pipelineRunsOrError: RunsOrError;
  pipelineSnapshotOrError: PipelineSnapshotOrError;
  repositoriesOrError: RepositoriesOrError;
  repositoryOrError: RepositoryOrError;
  resourcesOrError: ResourcesOrError;
  runConfigSchemaOrError: RunConfigSchemaOrError;
  runGroupOrError: RunGroupOrError;
  runIdsOrError: RunIdsOrError;
  runOrError: RunOrError;
  runTagKeysOrError: Maybe<RunTagKeysOrError>;
  runTagsOrError: Maybe<RunTagsOrError>;
  runsFeedCountOrError: RunsFeedCountOrError;
  runsFeedOrError: RunsFeedConnectionOrError;
  runsOrError: RunsOrError;
  scheduleOrError: ScheduleOrError;
  scheduler: SchedulerOrError;
  schedulesOrError: SchedulesOrError;
  sensorOrError: SensorOrError;
  sensorsOrError: SensorsOrError;
  shouldShowNux: Scalars['Boolean']['output'];
  test: Maybe<TestFields>;
  topLevelResourceDetailsOrError: ResourceDetailsOrError;
  truePartitionsForAutomationConditionEvaluationNode: Array<Scalars['String']['output']>;
  utilizedEnvVarsOrError: EnvVarWithConsumersOrError;
  version: Scalars['String']['output'];
  workspaceLocationEntryOrError: Maybe<WorkspaceLocationEntryOrError>;
  workspaceOrError: WorkspaceOrError;
};

type QueryAllTopLevelResourceDetailsOrErrorArgs = {
  repositorySelector: RepositorySelector;
};

type QueryAppManagedComponentsForLocationOrErrorArgs = {
  locationName: Scalars['String']['input'];
};

type QueryAssetBackfillPreviewArgs = {
  params: AssetBackfillPreviewParams;
};

type QueryAssetCheckExecutionsArgs = {
  assetKey: AssetKeyInput;
  checkName: Scalars['String']['input'];
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit: Scalars['Int']['input'];
  partition?: InputMaybe<Scalars['String']['input']>;
};

type QueryAssetConditionEvaluationForPartitionArgs = {
  assetKey?: InputMaybe<AssetKeyInput>;
  evaluationId: Scalars['ID']['input'];
  partition: Scalars['String']['input'];
};

type QueryAssetConditionEvaluationRecordsOrErrorArgs = {
  assetCheckKey?: InputMaybe<AssetCheckHandleInput>;
  assetJobKey?: InputMaybe<AssetJobKeyInput>;
  assetKey?: InputMaybe<AssetKeyInput>;
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit: Scalars['Int']['input'];
};

type QueryAssetConditionEvaluationsForEvaluationIdArgs = {
  evaluationId: Scalars['ID']['input'];
};

type QueryAssetNodeAdditionalRequiredKeysArgs = {
  assetKeys: Array<AssetKeyInput>;
};

type QueryAssetNodeDefinitionCollisionsArgs = {
  assetKeys: Array<AssetKeyInput>;
};

type QueryAssetNodeOrErrorArgs = {
  assetKey: AssetKeyInput;
};

type QueryAssetNodesArgs = {
  assetKeys?: InputMaybe<Array<AssetKeyInput>>;
  group?: InputMaybe<AssetGroupSelector>;
  loadMaterializations?: InputMaybe<Scalars['Boolean']['input']>;
  pipeline?: InputMaybe<PipelineSelector>;
};

type QueryAssetOrErrorArgs = {
  assetKey: AssetKeyInput;
};

type QueryAssetRecordsOrErrorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  prefix?: InputMaybe<Array<Scalars['String']['input']>>;
};

type QueryAssetsLatestInfoArgs = {
  assetKeys: Array<AssetKeyInput>;
};

type QueryAssetsOrErrorArgs = {
  assetKeys?: InputMaybe<Array<AssetKeyInput>>;
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  prefix?: InputMaybe<Array<Scalars['String']['input']>>;
};

type QueryAutoMaterializeAssetEvaluationsOrErrorArgs = {
  assetKey: AssetKeyInput;
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit: Scalars['Int']['input'];
};

type QueryAutoMaterializeEvaluationsForEvaluationIdArgs = {
  evaluationId: Scalars['ID']['input'];
};

type QueryAutoMaterializeTicksArgs = {
  afterTimestamp?: InputMaybe<Scalars['Float']['input']>;
  beforeTimestamp?: InputMaybe<Scalars['Float']['input']>;
  cursor?: InputMaybe<Scalars['String']['input']>;
  dayOffset?: InputMaybe<Scalars['Int']['input']>;
  dayRange?: InputMaybe<Scalars['Int']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  statuses?: InputMaybe<Array<InstigationTickStatus>>;
};

type QueryCapturedLogsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  logKey: Array<Scalars['String']['input']>;
};

type QueryCapturedLogsMetadataArgs = {
  logKey: Array<Scalars['String']['input']>;
};

type QueryComponentTypesForLocationOrErrorArgs = {
  locationName: Scalars['String']['input'];
};

type QueryComponentsForLocationOrErrorArgs = {
  locationName: Scalars['String']['input'];
};

type QueryExecutionPlanOrErrorArgs = {
  mode: Scalars['String']['input'];
  pipeline: PipelineSelector;
  runConfigData?: InputMaybe<Scalars['RunConfigData']['input']>;
};

type QueryGraphOrErrorArgs = {
  selector?: InputMaybe<GraphSelector>;
};

type QueryInstigationStateOrErrorArgs = {
  id?: InputMaybe<Scalars['String']['input']>;
  instigationSelector: InstigationSelector;
};

type QueryInstigationStatesOrErrorArgs = {
  repositoryID: Scalars['String']['input'];
};

type QueryIsPipelineConfigValidArgs = {
  mode: Scalars['String']['input'];
  pipeline: PipelineSelector;
  runConfigData?: InputMaybe<Scalars['RunConfigData']['input']>;
};

type QueryLogsForRunArgs = {
  afterCursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  runId: Scalars['ID']['input'];
};

type QueryPartitionBackfillOrErrorArgs = {
  backfillId: Scalars['String']['input'];
};

type QueryPartitionBackfillsOrErrorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  filters?: InputMaybe<BulkActionsFilter>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  status?: InputMaybe<BulkActionStatus>;
};

type QueryPartitionSetOrErrorArgs = {
  partitionSetName?: InputMaybe<Scalars['String']['input']>;
  repositorySelector: RepositorySelector;
};

type QueryPartitionSetsOrErrorArgs = {
  pipelineName: Scalars['String']['input'];
  repositorySelector: RepositorySelector;
};

type QueryPipelineOrErrorArgs = {
  params: PipelineSelector;
};

type QueryPipelineRunOrErrorArgs = {
  runId: Scalars['ID']['input'];
};

type QueryPipelineRunsOrErrorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  filter?: InputMaybe<RunsFilter>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type QueryPipelineSnapshotOrErrorArgs = {
  activePipelineSelector?: InputMaybe<PipelineSelector>;
  snapshotId?: InputMaybe<Scalars['String']['input']>;
};

type QueryRepositoriesOrErrorArgs = {
  repositorySelector?: InputMaybe<RepositorySelector>;
};

type QueryRepositoryOrErrorArgs = {
  repositorySelector: RepositorySelector;
};

type QueryResourcesOrErrorArgs = {
  pipelineSelector: PipelineSelector;
};

type QueryRunConfigSchemaOrErrorArgs = {
  mode?: InputMaybe<Scalars['String']['input']>;
  selector: PipelineSelector;
};

type QueryRunGroupOrErrorArgs = {
  runId: Scalars['ID']['input'];
};

type QueryRunIdsOrErrorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  filter?: InputMaybe<RunsFilter>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type QueryRunOrErrorArgs = {
  runId: Scalars['ID']['input'];
};

type QueryRunTagsOrErrorArgs = {
  limit?: InputMaybe<Scalars['Int']['input']>;
  tagKeys?: InputMaybe<Array<Scalars['String']['input']>>;
  valuePrefix?: InputMaybe<Scalars['String']['input']>;
};

type QueryRunsFeedCountOrErrorArgs = {
  filter?: InputMaybe<RunsFilter>;
  view: RunsFeedView;
};

type QueryRunsFeedOrErrorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  filter?: InputMaybe<RunsFilter>;
  limit: Scalars['Int']['input'];
  view: RunsFeedView;
};

type QueryRunsOrErrorArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  filter?: InputMaybe<RunsFilter>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type QueryScheduleOrErrorArgs = {
  scheduleSelector: ScheduleSelector;
};

type QuerySchedulesOrErrorArgs = {
  repositorySelector: RepositorySelector;
  scheduleStatus?: InputMaybe<InstigationStatus>;
};

type QuerySensorOrErrorArgs = {
  sensorSelector: SensorSelector;
};

type QuerySensorsOrErrorArgs = {
  repositorySelector: RepositorySelector;
  sensorStatus?: InputMaybe<InstigationStatus>;
};

type QueryTopLevelResourceDetailsOrErrorArgs = {
  resourceSelector: ResourceSelector;
};

type QueryTruePartitionsForAutomationConditionEvaluationNodeArgs = {
  assetJobKey?: InputMaybe<AssetJobKeyInput>;
  assetKey?: InputMaybe<AssetKeyInput>;
  evaluationId: Scalars['ID']['input'];
  nodeUniqueId?: InputMaybe<Scalars['String']['input']>;
};

type QueryUtilizedEnvVarsOrErrorArgs = {
  repositorySelector: RepositorySelector;
};

type QueryWorkspaceLocationEntryOrErrorArgs = {
  name: Scalars['String']['input'];
};

type ReexecutionParams = {
  extraTags?: InputMaybe<Array<ExecutionTag>>;
  parentRunId: Scalars['String']['input'];
  strategy: ReexecutionStrategy;
  useParentRunTags?: InputMaybe<Scalars['Boolean']['input']>;
};

export {ReexecutionStrategy};

type RefreshComponentStateAccepted = {
  __typename: 'RefreshComponentStateAccepted';
  defsStateKey: Scalars['String']['output'];
  locationName: Scalars['String']['output'];
};

type RefreshComponentStateError = {
  __typename: 'RefreshComponentStateError';
  defsStateKey: Scalars['String']['output'];
  locationName: Scalars['String']['output'];
  message: Scalars['String']['output'];
};

type RefreshComponentStateResult =
  | PythonError
  | RefreshComponentStateAccepted
  | RefreshComponentStateError
  | RefreshComponentStateSuccess
  | UnauthorizedError;

type RefreshComponentStateSuccess = {
  __typename: 'RefreshComponentStateSuccess';
  component: Component;
};

type RegularConfigType = ConfigType & {
  __typename: 'RegularConfigType';
  description: Maybe<Scalars['String']['output']>;
  givenName: Scalars['String']['output'];
  isSelector: Scalars['Boolean']['output'];
  key: Scalars['String']['output'];
  recursiveConfigTypes: Array<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
  typeParamKeys: Array<Scalars['String']['output']>;
};

type RegularDagsterType = DagsterType & {
  __typename: 'RegularDagsterType';
  description: Maybe<Scalars['String']['output']>;
  displayName: Scalars['String']['output'];
  innerTypes: Array<ListDagsterType | NullableDagsterType | RegularDagsterType>;
  inputSchemaType: Maybe<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
  isBuiltin: Scalars['Boolean']['output'];
  isList: Scalars['Boolean']['output'];
  isNothing: Scalars['Boolean']['output'];
  isNullable: Scalars['Boolean']['output'];
  key: Scalars['String']['output'];
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  name: Maybe<Scalars['String']['output']>;
  outputSchemaType: Maybe<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
};

type ReloadNotSupported = Error & {
  __typename: 'ReloadNotSupported';
  message: Scalars['String']['output'];
};

type ReloadRepositoryLocationMutation = {
  __typename: 'ReloadRepositoryLocationMutation';
  Output: ReloadRepositoryLocationMutationResult;
};

type ReloadRepositoryLocationMutationResult =
  | PythonError
  | ReloadNotSupported
  | RepositoryLocationNotFound
  | UnauthorizedError
  | WorkspaceLocationEntry;

type ReloadWorkspaceMutation = {
  __typename: 'ReloadWorkspaceMutation';
  Output: ReloadWorkspaceMutationResult;
};

type ReloadWorkspaceMutationResult = PythonError | UnauthorizedError | Workspace;

type ReportAssetCheckEvaluationResult =
  | PythonError
  | ReportAssetCheckEvaluationsSuccess
  | UnauthorizedError;

type ReportAssetCheckEvaluationsParams = {
  assetKey: AssetKeyInput;
  checkName: Scalars['String']['input'];
  description?: InputMaybe<Scalars['String']['input']>;
  partitionKeys?: InputMaybe<Array<InputMaybe<Scalars['String']['input']>>>;
  passed: Scalars['Boolean']['input'];
  serializedMetadata?: InputMaybe<Scalars['String']['input']>;
  severity?: InputMaybe<AssetCheckSeverity>;
};

type ReportAssetCheckEvaluationsSuccess = {
  __typename: 'ReportAssetCheckEvaluationsSuccess';
  assetKey: AssetKey;
  checkName: Scalars['String']['output'];
};

type ReportRunlessAssetEventsParams = {
  assetKey: AssetKeyInput;
  description?: InputMaybe<Scalars['String']['input']>;
  eventType: AssetEventType;
  partitionKeys?: InputMaybe<Array<InputMaybe<Scalars['String']['input']>>>;
};

type ReportRunlessAssetEventsResult =
  | PythonError
  | ReportRunlessAssetEventsSuccess
  | UnauthorizedError;

type ReportRunlessAssetEventsSuccess = {
  __typename: 'ReportRunlessAssetEventsSuccess';
  assetKey: AssetKey;
};

type RepositoriesOrError = PythonError | RepositoryConnection | RepositoryNotFoundError;

type Repository = {
  __typename: 'Repository';
  allTopLevelResourceDetails: Array<ResourceDetails>;
  assetGroups: Array<AssetGroup>;
  assetManifest: Maybe<Scalars['GenericScalar']['output']>;
  assetNodes: Array<AssetNode>;
  assetNodesConnection: AssetNodeConnection;
  displayMetadata: Array<RepositoryMetadata>;
  id: Scalars['ID']['output'];
  jobs: Array<Job>;
  location: RepositoryLocation;
  name: Scalars['String']['output'];
  origin: RepositoryOrigin;
  partitionSets: Array<PartitionSet>;
  pipelines: Array<Pipeline>;
  schedules: Array<Schedule>;
  sensors: Array<Sensor>;
  usedSolid: Maybe<UsedSolid>;
  usedSolids: Array<UsedSolid>;
};

type RepositoryAssetNodesConnectionArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  limit: Scalars['Int']['input'];
};

type RepositorySensorsArgs = {
  sensorType?: InputMaybe<SensorType>;
};

type RepositoryUsedSolidArgs = {
  name: Scalars['String']['input'];
};

type RepositoryConnection = {
  __typename: 'RepositoryConnection';
  nodes: Array<Repository>;
};

type RepositoryLocation = {
  __typename: 'RepositoryLocation';
  dagsterLibraryVersions: Maybe<Array<DagsterLibraryVersion>>;
  environmentPath: Maybe<Scalars['String']['output']>;
  id: Scalars['ID']['output'];
  isReloadSupported: Scalars['Boolean']['output'];
  name: Scalars['String']['output'];
  repositories: Array<Repository>;
  serverId: Maybe<Scalars['String']['output']>;
};

export {RepositoryLocationLoadStatus};

type RepositoryLocationNotFound = Error & {
  __typename: 'RepositoryLocationNotFound';
  message: Scalars['String']['output'];
};

type RepositoryLocationOrLoadError = PythonError | RepositoryLocation;

type RepositoryMetadata = {
  __typename: 'RepositoryMetadata';
  key: Scalars['String']['output'];
  value: Scalars['String']['output'];
};

type RepositoryNotFoundError = Error & {
  __typename: 'RepositoryNotFoundError';
  message: Scalars['String']['output'];
  repositoryLocationName: Scalars['String']['output'];
  repositoryName: Scalars['String']['output'];
};

type RepositoryOrError = PythonError | Repository | RepositoryNotFoundError;

type RepositoryOrigin = {
  __typename: 'RepositoryOrigin';
  id: Scalars['String']['output'];
  repositoryLocationMetadata: Array<RepositoryMetadata>;
  repositoryLocationName: Scalars['String']['output'];
  repositoryName: Scalars['String']['output'];
};

type RepositorySelector = {
  repositoryLocationName: Scalars['String']['input'];
  repositoryName: Scalars['String']['input'];
};

type RequestedMaterializationsForAsset = {
  __typename: 'RequestedMaterializationsForAsset';
  assetKey: AssetKey;
  partitionKeys: Array<Scalars['String']['output']>;
};

type RequestedRunsForJob = {
  __typename: 'RequestedRunsForJob';
  jobName: Scalars['String']['output'];
  partitionKeys: Array<Scalars['String']['output']>;
};

type ResetScheduleMutation = {
  __typename: 'ResetScheduleMutation';
  Output: ScheduleMutationResult;
};

type ResetSensorMutation = {
  __typename: 'ResetSensorMutation';
  Output: SensorOrError;
};

type Resource = {
  __typename: 'Resource';
  configField: Maybe<ConfigTypeField>;
  description: Maybe<Scalars['String']['output']>;
  name: Scalars['String']['output'];
};

type ResourceConnection = {
  __typename: 'ResourceConnection';
  resources: Array<Resource>;
};

type ResourceDetails = {
  __typename: 'ResourceDetails';
  assetKeysUsing: Array<AssetKey>;
  configFields: Array<ConfigTypeField>;
  configuredValues: Array<ConfiguredValue>;
  description: Maybe<Scalars['String']['output']>;
  id: Scalars['String']['output'];
  isTopLevel: Scalars['Boolean']['output'];
  jobsOpsUsing: Array<JobWithOps>;
  name: Scalars['String']['output'];
  nestedResources: Array<NestedResourceEntry>;
  parentResources: Array<NestedResourceEntry>;
  resourceType: Scalars['String']['output'];
  schedulesUsing: Array<Scalars['String']['output']>;
  sensorsUsing: Array<Scalars['String']['output']>;
};

type ResourceDetailsList = {
  __typename: 'ResourceDetailsList';
  results: Array<ResourceDetails>;
};

type ResourceDetailsListOrError = PythonError | RepositoryNotFoundError | ResourceDetailsList;

type ResourceDetailsOrError = PythonError | ResourceDetails | ResourceNotFoundError;

type ResourceInitFailureEvent = DisplayableEvent &
  ErrorEvent &
  MarkerEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ResourceInitFailureEvent';
    description: Maybe<Scalars['String']['output']>;
    error: Maybe<PythonError>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    markerEnd: Maybe<Scalars['String']['output']>;
    markerStart: Maybe<Scalars['String']['output']>;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ResourceInitStartedEvent = DisplayableEvent &
  MarkerEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ResourceInitStartedEvent';
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    markerEnd: Maybe<Scalars['String']['output']>;
    markerStart: Maybe<Scalars['String']['output']>;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ResourceInitSuccessEvent = DisplayableEvent &
  MarkerEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'ResourceInitSuccessEvent';
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    markerEnd: Maybe<Scalars['String']['output']>;
    markerStart: Maybe<Scalars['String']['output']>;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type ResourceNotFoundError = Error & {
  __typename: 'ResourceNotFoundError';
  message: Scalars['String']['output'];
  resourceName: Scalars['String']['output'];
};

type ResourceRequirement = {
  __typename: 'ResourceRequirement';
  resourceKey: Scalars['String']['output'];
};

type ResourceSelector = {
  repositoryLocationName: Scalars['String']['input'];
  repositoryName: Scalars['String']['input'];
  resourceName: Scalars['String']['input'];
};

type ResourcesOrError =
  | InvalidSubsetError
  | PipelineNotFoundError
  | PythonError
  | ResourceConnection;

type ResumeBackfillResult = PythonError | ResumeBackfillSuccess | UnauthorizedError;

type ResumeBackfillSuccess = {
  __typename: 'ResumeBackfillSuccess';
  backfillId: Scalars['String']['output'];
};

type Run = PipelineRun &
  RunsFeedEntry & {
    __typename: 'Run';
    allPools: Maybe<Array<Scalars['String']['output']>>;
    assetCheckSelection: Maybe<Array<AssetCheckhandle>>;
    assetCheckSelectionCount: Scalars['Int']['output'];
    assetChecks: Maybe<Array<AssetCheckhandle>>;
    assetMaterializations: Array<MaterializationEvent>;
    assetSelection: Maybe<Array<AssetKey>>;
    assetSelectionCount: Scalars['Int']['output'];
    assets: Array<Asset>;
    canTerminate: Scalars['Boolean']['output'];
    capturedLogs: CapturedLogs;
    creationTime: Scalars['Float']['output'];
    endTime: Maybe<Scalars['Float']['output']>;
    eventConnection: EventConnection;
    executionPlan: Maybe<ExecutionPlan>;
    externalJobSource: Maybe<Scalars['String']['output']>;
    hasConcurrencyKeySlots: Scalars['Boolean']['output'];
    hasDeletePermission: Scalars['Boolean']['output'];
    hasReExecutePermission: Scalars['Boolean']['output'];
    hasRunMetricsEnabled: Scalars['Boolean']['output'];
    hasTerminatePermission: Scalars['Boolean']['output'];
    hasUnconstrainedRootNodes: Scalars['Boolean']['output'];
    id: Scalars['ID']['output'];
    jobName: Scalars['String']['output'];
    mode: Scalars['String']['output'];
    parentPipelineSnapshotId: Maybe<Scalars['String']['output']>;
    parentRunId: Maybe<Scalars['String']['output']>;
    pipeline: PipelineSnapshot | UnknownPipeline;
    pipelineName: Scalars['String']['output'];
    pipelineSnapshotId: Maybe<Scalars['String']['output']>;
    repositoryOrigin: Maybe<RepositoryOrigin>;
    resolvedOpSelection: Maybe<Array<Scalars['String']['output']>>;
    rootConcurrencyKeys: Maybe<Array<Scalars['String']['output']>>;
    rootRunId: Maybe<Scalars['String']['output']>;
    runConfig: Scalars['RunConfigData']['output'];
    runConfigYaml: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    runStatus: RunStatus;
    solidSelection: Maybe<Array<Scalars['String']['output']>>;
    startTime: Maybe<Scalars['Float']['output']>;
    stats: RunStatsSnapshotOrError;
    status: RunStatus;
    stepKeysToExecute: Maybe<Array<Scalars['String']['output']>>;
    stepStats: Array<RunStepStats>;
    tags: Array<PipelineTag>;
    updateTime: Maybe<Scalars['Float']['output']>;
  };

type RunAssetCheckSelectionArgs = {
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type RunAssetSelectionArgs = {
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type RunCapturedLogsArgs = {
  fileKey: Scalars['String']['input'];
};

type RunEventConnectionArgs = {
  afterCursor?: InputMaybe<Scalars['String']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type RunCanceledEvent = ErrorEvent &
  MessageEvent &
  RunEvent & {
    __typename: 'RunCanceledEvent';
    error: Maybe<PythonError>;
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunCancelingEvent = MessageEvent &
  RunEvent & {
    __typename: 'RunCancelingEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunConfigSchema = {
  __typename: 'RunConfigSchema';
  allConfigTypes: Array<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
  isRunConfigValid: PipelineConfigValidationResult;
  rootConfigType:
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType;
  rootDefaultYaml: Scalars['String']['output'];
};

type RunConfigSchemaIsRunConfigValidArgs = {
  runConfigData?: InputMaybe<Scalars['RunConfigData']['input']>;
};

type RunConfigSchemaOrError =
  | InvalidSubsetError
  | ModeNotFoundError
  | PipelineNotFoundError
  | PythonError
  | RunConfigSchema;

type RunConfigValidationInvalid = PipelineConfigValidationInvalid & {
  __typename: 'RunConfigValidationInvalid';
  errors: Array<
    | FieldNotDefinedConfigError
    | FieldsNotDefinedConfigError
    | MissingFieldConfigError
    | MissingFieldsConfigError
    | RuntimeMismatchConfigError
    | SelectorTypeConfigError
  >;
  pipelineName: Scalars['String']['output'];
};

type RunConflict = Error &
  PipelineRunConflict & {
    __typename: 'RunConflict';
    message: Scalars['String']['output'];
  };

type RunDequeuedEvent = MessageEvent &
  RunEvent & {
    __typename: 'RunDequeuedEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunEnqueuedEvent = MessageEvent &
  RunEvent & {
    __typename: 'RunEnqueuedEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunEvent = {
  pipelineName: Scalars['String']['output'];
};

type RunFailureEvent = ErrorEvent &
  MessageEvent &
  RunEvent & {
    __typename: 'RunFailureEvent';
    error: Maybe<PythonError>;
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunGroup = {
  __typename: 'RunGroup';
  rootRunId: Scalars['String']['output'];
  runs: Maybe<Array<Maybe<Run>>>;
};

type RunGroupNotFoundError = Error & {
  __typename: 'RunGroupNotFoundError';
  message: Scalars['String']['output'];
  runId: Scalars['String']['output'];
};

type RunGroupOrError = PythonError | RunGroup | RunGroupNotFoundError;

type RunGroups = {
  __typename: 'RunGroups';
  results: Array<RunGroup>;
};

type RunIds = {
  __typename: 'RunIds';
  results: Array<Scalars['String']['output']>;
};

type RunIdsOrError = InvalidPipelineRunsFilterError | PythonError | RunIds;

type RunLauncher = {
  __typename: 'RunLauncher';
  name: Scalars['String']['output'];
};

type RunMarker = {
  __typename: 'RunMarker';
  endTime: Maybe<Scalars['Float']['output']>;
  key: Maybe<Scalars['String']['output']>;
  startTime: Maybe<Scalars['Float']['output']>;
};

type RunNotFoundError = Error &
  PipelineRunNotFoundError & {
    __typename: 'RunNotFoundError';
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
  };

type RunOrError = PythonError | Run | RunNotFoundError;

type RunQueueConfig = {
  __typename: 'RunQueueConfig';
  isOpConcurrencyAware: Maybe<Scalars['Boolean']['output']>;
  maxConcurrentRuns: Scalars['Int']['output'];
  maxConcurrentRunsAllBranchDeployments: Maybe<Scalars['Int']['output']>;
  tagConcurrencyLimitsYaml: Maybe<Scalars['String']['output']>;
};

type RunRequest = {
  __typename: 'RunRequest';
  assetChecks: Maybe<Array<AssetCheckhandle>>;
  assetSelection: Maybe<Array<AssetKey>>;
  jobName: Maybe<Scalars['String']['output']>;
  runConfigYaml: Scalars['String']['output'];
  runKey: Maybe<Scalars['String']['output']>;
  tags: Array<PipelineTag>;
};

type RunResumedEvent = MessageEvent &
  RunEvent & {
    __typename: 'RunResumedEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunStartEvent = MessageEvent &
  RunEvent & {
    __typename: 'RunStartEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunStartingEvent = MessageEvent &
  RunEvent & {
    __typename: 'RunStartingEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunStatsSnapshot = PipelineRunStatsSnapshot & {
  __typename: 'RunStatsSnapshot';
  endTime: Maybe<Scalars['Float']['output']>;
  enqueuedTime: Maybe<Scalars['Float']['output']>;
  expectations: Scalars['Int']['output'];
  id: Scalars['String']['output'];
  launchTime: Maybe<Scalars['Float']['output']>;
  materializations: Scalars['Int']['output'];
  runId: Scalars['String']['output'];
  startTime: Maybe<Scalars['Float']['output']>;
  stepsFailed: Scalars['Int']['output'];
  stepsSucceeded: Scalars['Int']['output'];
};

type RunStatsSnapshotOrError = PythonError | RunStatsSnapshot;

export {RunStatus};

type RunStepStats = PipelineRunStepStats & {
  __typename: 'RunStepStats';
  attempts: Array<RunMarker>;
  endTime: Maybe<Scalars['Float']['output']>;
  expectationResults: Array<ExpectationResult>;
  markers: Array<RunMarker>;
  materializations: Array<MaterializationEvent>;
  runId: Scalars['String']['output'];
  startTime: Maybe<Scalars['Float']['output']>;
  status: Maybe<StepEventStatus>;
  stepKey: Scalars['String']['output'];
};

type RunSuccessEvent = MessageEvent &
  RunEvent & {
    __typename: 'RunSuccessEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunSuspendedEvent = MessageEvent &
  RunEvent & {
    __typename: 'RunSuspendedEvent';
    eventType: Maybe<DagsterEventType>;
    level: LogLevel;
    message: Scalars['String']['output'];
    pipelineName: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type RunTagKeys = {
  __typename: 'RunTagKeys';
  keys: Array<Scalars['String']['output']>;
};

type RunTagKeysOrError = PythonError | RunTagKeys;

type RunTags = {
  __typename: 'RunTags';
  tags: Array<PipelineTagAndValues>;
};

type RunTagsOrError = PythonError | RunTags;

type Runs = PipelineRuns & {
  __typename: 'Runs';
  count: Scalars['Int']['output'];
  results: Array<Run>;
};

type RunsFeedConnection = {
  __typename: 'RunsFeedConnection';
  cursor: Scalars['String']['output'];
  hasMore: Scalars['Boolean']['output'];
  results: Array<PartitionBackfill | Run>;
};

type RunsFeedConnectionOrError = PythonError | RunsFeedConnection;

type RunsFeedCount = {
  __typename: 'RunsFeedCount';
  count: Scalars['Int']['output'];
};

type RunsFeedCountOrError = PythonError | RunsFeedCount;

type RunsFeedEntry = {
  assetCheckSelection: Maybe<Array<AssetCheckhandle>>;
  assetSelection: Maybe<Array<AssetKey>>;
  creationTime: Scalars['Float']['output'];
  endTime: Maybe<Scalars['Float']['output']>;
  id: Scalars['ID']['output'];
  jobName: Maybe<Scalars['String']['output']>;
  runStatus: Maybe<RunStatus>;
  startTime: Maybe<Scalars['Float']['output']>;
  tags: Array<PipelineTag>;
};

export {RunsFeedView};

type RunsFilter = {
  createdAfter?: InputMaybe<Scalars['Float']['input']>;
  createdBefore?: InputMaybe<Scalars['Float']['input']>;
  mode?: InputMaybe<Scalars['String']['input']>;
  pipelineName?: InputMaybe<Scalars['String']['input']>;
  runIds?: InputMaybe<Array<InputMaybe<Scalars['String']['input']>>>;
  snapshotId?: InputMaybe<Scalars['String']['input']>;
  statuses?: InputMaybe<Array<RunStatus>>;
  tags?: InputMaybe<Array<ExecutionTag>>;
  updatedAfter?: InputMaybe<Scalars['Float']['input']>;
  updatedBefore?: InputMaybe<Scalars['Float']['input']>;
};

type RunsOrError = InvalidPipelineRunsFilterError | PythonError | Runs;

type RuntimeMismatchConfigError = PipelineConfigValidationError & {
  __typename: 'RuntimeMismatchConfigError';
  message: Scalars['String']['output'];
  path: Array<Scalars['String']['output']>;
  reason: EvaluationErrorReason;
  stack: EvaluationStack;
  valueRep: Maybe<Scalars['String']['output']>;
};

type ScalarUnionConfigType = ConfigType & {
  __typename: 'ScalarUnionConfigType';
  description: Maybe<Scalars['String']['output']>;
  isSelector: Scalars['Boolean']['output'];
  key: Scalars['String']['output'];
  nonScalarType:
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType;
  nonScalarTypeKey: Scalars['String']['output'];
  recursiveConfigTypes: Array<
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType
  >;
  scalarType:
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType;
  scalarTypeKey: Scalars['String']['output'];
  typeParamKeys: Array<Scalars['String']['output']>;
};

type Schedule = {
  __typename: 'Schedule';
  assetSelection: Maybe<AssetSelection>;
  canReset: Scalars['Boolean']['output'];
  cronSchedule: Scalars['String']['output'];
  defaultStatus: InstigationStatus;
  description: Maybe<Scalars['String']['output']>;
  executionTimezone: Maybe<Scalars['String']['output']>;
  futureTick: DryRunInstigationTick;
  futureTicks: DryRunInstigationTicks;
  id: Scalars['ID']['output'];
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  mode: Scalars['String']['output'];
  name: Scalars['String']['output'];
  owners: Array<DefinitionOwner>;
  partitionSet: Maybe<PartitionSet>;
  pipelineName: Scalars['String']['output'];
  potentialTickTimestamps: Array<Scalars['Float']['output']>;
  scheduleState: InstigationState;
  solidSelection: Maybe<Array<Maybe<Scalars['String']['output']>>>;
  tags: Array<DefinitionTag>;
};

type ScheduleFutureTickArgs = {
  tickTimestamp: Scalars['Int']['input'];
};

type ScheduleFutureTicksArgs = {
  cursor?: InputMaybe<Scalars['Float']['input']>;
  limit?: InputMaybe<Scalars['Int']['input']>;
  until?: InputMaybe<Scalars['Float']['input']>;
};

type SchedulePotentialTickTimestampsArgs = {
  lowerLimit?: InputMaybe<Scalars['Int']['input']>;
  startTimestamp?: InputMaybe<Scalars['Float']['input']>;
  upperLimit?: InputMaybe<Scalars['Int']['input']>;
};

type ScheduleData = {
  __typename: 'ScheduleData';
  cronSchedule: Scalars['String']['output'];
  startTimestamp: Maybe<Scalars['Float']['output']>;
};

type ScheduleDryRunResult =
  | DryRunInstigationTick
  | PythonError
  | ScheduleNotFoundError
  | UnauthorizedError;

type ScheduleMutationResult =
  | PythonError
  | ScheduleNotFoundError
  | ScheduleStateResult
  | UnauthorizedError;

type ScheduleNotFoundError = Error & {
  __typename: 'ScheduleNotFoundError';
  message: Scalars['String']['output'];
  scheduleName: Scalars['String']['output'];
};

type ScheduleOrError = PythonError | Schedule | ScheduleNotFoundError;

type ScheduleSelector = {
  repositoryLocationName: Scalars['String']['input'];
  repositoryName: Scalars['String']['input'];
  scheduleName: Scalars['String']['input'];
};

type ScheduleStateResult = {
  __typename: 'ScheduleStateResult';
  scheduleState: InstigationState;
};

export {ScheduleStatus};

type ScheduleTick = {
  __typename: 'ScheduleTick';
  status: InstigationTickStatus;
  tickId: Scalars['String']['output'];
  tickSpecificData: Maybe<ScheduleTickSpecificData>;
  timestamp: Scalars['Float']['output'];
};

type ScheduleTickFailureData = {
  __typename: 'ScheduleTickFailureData';
  error: PythonError;
};

type ScheduleTickSpecificData = ScheduleTickFailureData | ScheduleTickSuccessData;

type ScheduleTickSuccessData = {
  __typename: 'ScheduleTickSuccessData';
  run: Maybe<Run>;
};

type Scheduler = {
  __typename: 'Scheduler';
  schedulerClass: Maybe<Scalars['String']['output']>;
};

type SchedulerNotDefinedError = Error & {
  __typename: 'SchedulerNotDefinedError';
  message: Scalars['String']['output'];
};

type SchedulerOrError = PythonError | Scheduler | SchedulerNotDefinedError;

type Schedules = {
  __typename: 'Schedules';
  results: Array<Schedule>;
};

type SchedulesOrError = PythonError | RepositoryNotFoundError | Schedules;

type SelectorTypeConfigError = PipelineConfigValidationError & {
  __typename: 'SelectorTypeConfigError';
  incomingFields: Array<Scalars['String']['output']>;
  message: Scalars['String']['output'];
  path: Array<Scalars['String']['output']>;
  reason: EvaluationErrorReason;
  stack: EvaluationStack;
};

type Sensor = {
  __typename: 'Sensor';
  assetSelection: Maybe<AssetSelection>;
  canReset: Scalars['Boolean']['output'];
  defaultStatus: InstigationStatus;
  description: Maybe<Scalars['String']['output']>;
  hasCursorUpdatePermissions: Scalars['Boolean']['output'];
  id: Scalars['ID']['output'];
  jobOriginId: Scalars['String']['output'];
  metadata: SensorMetadata;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  minIntervalSeconds: Scalars['Int']['output'];
  name: Scalars['String']['output'];
  nextTick: Maybe<DryRunInstigationTick>;
  owners: Array<DefinitionOwner>;
  sensorState: InstigationState;
  sensorType: SensorType;
  tags: Array<DefinitionTag>;
  targets: Maybe<Array<Target>>;
};

type SensorData = {
  __typename: 'SensorData';
  lastCursor: Maybe<Scalars['String']['output']>;
  lastRunKey: Maybe<Scalars['String']['output']>;
  lastTickTimestamp: Maybe<Scalars['Float']['output']>;
};

type SensorDryRunResult =
  | DryRunInstigationTick
  | PythonError
  | SensorNotFoundError
  | UnauthorizedError;

type SensorMetadata = {
  __typename: 'SensorMetadata';
  assetKeys: Maybe<Array<AssetKey>>;
};

type SensorNotFoundError = Error & {
  __typename: 'SensorNotFoundError';
  message: Scalars['String']['output'];
  sensorName: Scalars['String']['output'];
};

type SensorOrError = PythonError | Sensor | SensorNotFoundError | UnauthorizedError;

type SensorSelector = {
  repositoryLocationName: Scalars['String']['input'];
  repositoryName: Scalars['String']['input'];
  sensorName: Scalars['String']['input'];
};

export {SensorType};

type Sensors = {
  __typename: 'Sensors';
  results: Array<Sensor>;
};

type SensorsOrError = PythonError | RepositoryNotFoundError | Sensors;

type SetAppManagedComponentResult =
  | AppManagedComponentValidationError
  | PythonError
  | SetAppManagedComponentSuccess
  | UnauthorizedError;

type SetAppManagedComponentSuccess = {
  __typename: 'SetAppManagedComponentSuccess';
  component: AppManagedComponent;
};

type SetSensorCursorMutation = {
  __typename: 'SetSensorCursorMutation';
  Output: SensorOrError;
};

type ShutdownRepositoryLocationMutation = {
  __typename: 'ShutdownRepositoryLocationMutation';
  Output: ShutdownRepositoryLocationMutationResult;
};

type ShutdownRepositoryLocationMutationResult =
  | PythonError
  | RepositoryLocationNotFound
  | ShutdownRepositoryLocationSuccess
  | UnauthorizedError;

type ShutdownRepositoryLocationSuccess = {
  __typename: 'ShutdownRepositoryLocationSuccess';
  repositoryLocationName: Scalars['String']['output'];
};

type SinceConditionMetadata = {
  __typename: 'SinceConditionMetadata';
  resetEvaluationId: Maybe<Scalars['ID']['output']>;
  resetTimestamp: Maybe<Scalars['Float']['output']>;
  triggerEvaluationId: Maybe<Scalars['ID']['output']>;
  triggerTimestamp: Maybe<Scalars['Float']['output']>;
};

type Solid = {
  __typename: 'Solid';
  definition: CompositeSolidDefinition | SolidDefinition;
  inputs: Array<Input>;
  isDynamicMapped: Scalars['Boolean']['output'];
  name: Scalars['String']['output'];
  outputs: Array<Output>;
};

type SolidContainer = {
  description: Maybe<Scalars['String']['output']>;
  id: Scalars['ID']['output'];
  modes: Array<Mode>;
  name: Scalars['String']['output'];
  solidHandle: Maybe<SolidHandle>;
  solidHandles: Array<SolidHandle>;
  solids: Array<Solid>;
};

type SolidContainerSolidHandleArgs = {
  handleID: Scalars['String']['input'];
};

type SolidContainerSolidHandlesArgs = {
  parentHandleID?: InputMaybe<Scalars['String']['input']>;
};

type SolidDefinition = ISolidDefinition & {
  __typename: 'SolidDefinition';
  assetNodes: Array<AssetNode>;
  configField: Maybe<ConfigTypeField>;
  description: Maybe<Scalars['String']['output']>;
  inputDefinitions: Array<InputDefinition>;
  metadata: Array<MetadataItemDefinition>;
  name: Scalars['String']['output'];
  outputDefinitions: Array<OutputDefinition>;
  pool: Maybe<Scalars['String']['output']>;
  pools: Array<Scalars['String']['output']>;
  requiredResources: Array<ResourceRequirement>;
};

type SolidHandle = {
  __typename: 'SolidHandle';
  handleID: Scalars['String']['output'];
  parent: Maybe<SolidHandle>;
  solid: Solid;
  stepStats: Maybe<SolidStepStatsOrError>;
};

type SolidHandleStepStatsArgs = {
  limit?: InputMaybe<Scalars['Int']['input']>;
};

type SolidStepStatsConnection = {
  __typename: 'SolidStepStatsConnection';
  nodes: Array<RunStepStats>;
};

type SolidStepStatsOrError = SolidStepStatsConnection | SolidStepStatusUnavailableError;

type SolidStepStatusUnavailableError = Error & {
  __typename: 'SolidStepStatusUnavailableError';
  message: Scalars['String']['output'];
};

type SourceLocation = LocalFileCodeReference | UrlCodeReference;

type SpecificPartitionAssetConditionEvaluationNode = {
  __typename: 'SpecificPartitionAssetConditionEvaluationNode';
  childUniqueIds: Array<Scalars['String']['output']>;
  description: Scalars['String']['output'];
  entityKey: EntityKey;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  status: AssetConditionEvaluationStatus;
  uniqueId: Scalars['String']['output'];
};

type StaleCause = {
  __typename: 'StaleCause';
  category: StaleCauseCategory;
  dependency: Maybe<AssetKey>;
  dependencyPartitionKey: Maybe<Scalars['String']['output']>;
  key: AssetKey;
  partitionKey: Maybe<Scalars['String']['output']>;
  reason: Scalars['String']['output'];
};

export {StaleCauseCategory};

export {StaleStatus};

type StartScheduleMutation = {
  __typename: 'StartScheduleMutation';
  Output: ScheduleMutationResult;
};

type StepEvent = {
  solidHandleID: Maybe<Scalars['String']['output']>;
  stepKey: Maybe<Scalars['String']['output']>;
};

export {StepEventStatus};

type StepExecution = {
  marshalledInputs?: InputMaybe<Array<MarshalledInput>>;
  marshalledOutputs?: InputMaybe<Array<MarshalledOutput>>;
  stepKey: Scalars['String']['input'];
};

type StepExpectationResultEvent = MessageEvent &
  StepEvent & {
    __typename: 'StepExpectationResultEvent';
    eventType: Maybe<DagsterEventType>;
    expectationResult: ExpectationResult;
    level: LogLevel;
    message: Scalars['String']['output'];
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

export {StepKind};

type StepOutputHandle = {
  outputName: Scalars['String']['input'];
  stepKey: Scalars['String']['input'];
};

type StepWorkerStartedEvent = DisplayableEvent &
  MarkerEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'StepWorkerStartedEvent';
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    markerEnd: Maybe<Scalars['String']['output']>;
    markerStart: Maybe<Scalars['String']['output']>;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type StepWorkerStartingEvent = DisplayableEvent &
  MarkerEvent &
  MessageEvent &
  StepEvent & {
    __typename: 'StepWorkerStartingEvent';
    description: Maybe<Scalars['String']['output']>;
    eventType: Maybe<DagsterEventType>;
    label: Maybe<Scalars['String']['output']>;
    level: LogLevel;
    markerEnd: Maybe<Scalars['String']['output']>;
    markerStart: Maybe<Scalars['String']['output']>;
    message: Scalars['String']['output'];
    metadataEntries: Array<
      | AssetMetadataEntry
      | BoolMetadataEntry
      | CodeReferencesMetadataEntry
      | FloatMetadataEntry
      | IntMetadataEntry
      | JobMetadataEntry
      | JsonMetadataEntry
      | MarkdownMetadataEntry
      | NotebookMetadataEntry
      | NullMetadataEntry
      | PathMetadataEntry
      | PipelineRunMetadataEntry
      | PoolMetadataEntry
      | PythonArtifactMetadataEntry
      | TableColumnLineageMetadataEntry
      | TableMetadataEntry
      | TableSchemaMetadataEntry
      | TextMetadataEntry
      | TimestampMetadataEntry
      | UrlMetadataEntry
    >;
    runId: Scalars['String']['output'];
    solidHandleID: Maybe<Scalars['String']['output']>;
    stepKey: Maybe<Scalars['String']['output']>;
    timestamp: Scalars['String']['output'];
  };

type StopRunningScheduleMutation = {
  __typename: 'StopRunningScheduleMutation';
  Output: ScheduleMutationResult;
};

type StopSensorMutation = {
  __typename: 'StopSensorMutation';
  Output: StopSensorMutationResultOrError;
};

type StopSensorMutationResult = {
  __typename: 'StopSensorMutationResult';
  instigationState: Maybe<InstigationState>;
};

type StopSensorMutationResultOrError = PythonError | StopSensorMutationResult | UnauthorizedError;

type StorageAddress = {
  __typename: 'StorageAddress';
  storageKind: Maybe<Scalars['String']['output']>;
  tableName: Scalars['String']['output'];
};

type Subscription = {
  __typename: 'Subscription';
  capturedLogs: CapturedLogs;
  locationStateChangeEvents: LocationStateChangeSubscription;
  pipelineRunLogs: PipelineRunLogsSubscriptionPayload;
};

type SubscriptionCapturedLogsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  logKey: Array<Scalars['String']['input']>;
};

type SubscriptionPipelineRunLogsArgs = {
  cursor?: InputMaybe<Scalars['String']['input']>;
  runId: Scalars['ID']['input'];
};

type Table = {
  __typename: 'Table';
  records: Array<Scalars['String']['output']>;
  schema: TableSchema;
};

type TableColumn = {
  __typename: 'TableColumn';
  constraints: TableColumnConstraints;
  description: Maybe<Scalars['String']['output']>;
  name: Scalars['String']['output'];
  tags: Array<DefinitionTag>;
  type: Scalars['String']['output'];
};

type TableColumnConstraints = {
  __typename: 'TableColumnConstraints';
  nullable: Scalars['Boolean']['output'];
  other: Array<Scalars['String']['output']>;
  unique: Scalars['Boolean']['output'];
};

type TableColumnDep = {
  __typename: 'TableColumnDep';
  assetKey: AssetKey;
  columnName: Scalars['String']['output'];
};

type TableColumnLineageEntry = {
  __typename: 'TableColumnLineageEntry';
  columnDeps: Array<TableColumnDep>;
  columnName: Scalars['String']['output'];
};

type TableColumnLineageMetadataEntry = MetadataEntry & {
  __typename: 'TableColumnLineageMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  lineage: Array<TableColumnLineageEntry>;
};

type TableConstraints = {
  __typename: 'TableConstraints';
  other: Array<Scalars['String']['output']>;
};

type TableMetadataEntry = MetadataEntry & {
  __typename: 'TableMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  table: Table;
};

type TableSchema = {
  __typename: 'TableSchema';
  columns: Array<TableColumn>;
  constraints: Maybe<TableConstraints>;
};

type TableSchemaMetadataEntry = MetadataEntry & {
  __typename: 'TableSchemaMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  schema: TableSchema;
};

type TagInput = {
  key: Scalars['String']['input'];
  value: Scalars['String']['input'];
};

type Target = {
  __typename: 'Target';
  mode: Scalars['String']['output'];
  pipelineName: Scalars['String']['output'];
  solidSelection: Maybe<Array<Scalars['String']['output']>>;
};

type TeamAssetOwner = {
  __typename: 'TeamAssetOwner';
  team: Scalars['String']['output'];
};

type TeamDefinitionOwner = {
  __typename: 'TeamDefinitionOwner';
  team: Scalars['String']['output'];
};

type TerminatePipelineExecutionFailure = {
  message: Scalars['String']['output'];
  run: Run;
};

type TerminatePipelineExecutionSuccess = {
  run: Run;
};

type TerminateRunFailure = TerminatePipelineExecutionFailure & {
  __typename: 'TerminateRunFailure';
  message: Scalars['String']['output'];
  run: Run;
};

type TerminateRunMutation = {
  __typename: 'TerminateRunMutation';
  Output: TerminateRunResult;
};

export {TerminateRunPolicy};

type TerminateRunResult =
  | PythonError
  | RunNotFoundError
  | TerminateRunFailure
  | TerminateRunSuccess
  | UnauthorizedError;

type TerminateRunSuccess = TerminatePipelineExecutionSuccess & {
  __typename: 'TerminateRunSuccess';
  run: Run;
};

type TerminateRunsResult = {
  __typename: 'TerminateRunsResult';
  terminateRunResults: Array<TerminateRunResult>;
};

type TerminateRunsResultOrError = PythonError | TerminateRunsResult;

type TestFields = {
  __typename: 'TestFields';
  alwaysException: Maybe<Scalars['String']['output']>;
  asyncString: Maybe<Scalars['String']['output']>;
};

type TextMetadataEntry = MetadataEntry & {
  __typename: 'TextMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  text: Scalars['String']['output'];
};

type TextRuleEvaluationData = {
  __typename: 'TextRuleEvaluationData';
  text: Maybe<Scalars['String']['output']>;
};

type TickEvaluation = {
  __typename: 'TickEvaluation';
  cursor: Maybe<Scalars['String']['output']>;
  dynamicPartitionsRequests: Maybe<Array<DynamicPartitionRequest>>;
  error: Maybe<PythonError>;
  runRequests: Maybe<Array<RunRequest>>;
  skipReason: Maybe<Scalars['String']['output']>;
};

type TimePartitionRangeStatus = {
  __typename: 'TimePartitionRangeStatus';
  endKey: Scalars['String']['output'];
  endTime: Scalars['Float']['output'];
  startKey: Scalars['String']['output'];
  startTime: Scalars['Float']['output'];
  status: PartitionRangeStatus;
};

type TimePartitionStatuses = {
  __typename: 'TimePartitionStatuses';
  ranges: Array<TimePartitionRangeStatus>;
};

type TimeWindowFreshnessPolicy = {
  __typename: 'TimeWindowFreshnessPolicy';
  failWindowSeconds: Scalars['Int']['output'];
  warnWindowSeconds: Maybe<Scalars['Int']['output']>;
};

type TimestampMetadataEntry = MetadataEntry & {
  __typename: 'TimestampMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  timestamp: Scalars['Float']['output'];
};

type TypeCheck = DisplayableEvent & {
  __typename: 'TypeCheck';
  description: Maybe<Scalars['String']['output']>;
  label: Maybe<Scalars['String']['output']>;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  success: Scalars['Boolean']['output'];
};

type UnauthorizedError = Error & {
  __typename: 'UnauthorizedError';
  message: Scalars['String']['output'];
};

type UnknownPipeline = PipelineReference & {
  __typename: 'UnknownPipeline';
  name: Scalars['String']['output'];
  solidSelection: Maybe<Array<Scalars['String']['output']>>;
};

type UnpartitionedAssetConditionEvaluationNode = {
  __typename: 'UnpartitionedAssetConditionEvaluationNode';
  childUniqueIds: Array<Scalars['String']['output']>;
  description: Scalars['String']['output'];
  endTimestamp: Maybe<Scalars['Float']['output']>;
  entityKey: EntityKey;
  metadataEntries: Array<
    | AssetMetadataEntry
    | BoolMetadataEntry
    | CodeReferencesMetadataEntry
    | FloatMetadataEntry
    | IntMetadataEntry
    | JobMetadataEntry
    | JsonMetadataEntry
    | MarkdownMetadataEntry
    | NotebookMetadataEntry
    | NullMetadataEntry
    | PathMetadataEntry
    | PipelineRunMetadataEntry
    | PoolMetadataEntry
    | PythonArtifactMetadataEntry
    | TableColumnLineageMetadataEntry
    | TableMetadataEntry
    | TableSchemaMetadataEntry
    | TextMetadataEntry
    | TimestampMetadataEntry
    | UrlMetadataEntry
  >;
  startTimestamp: Maybe<Scalars['Float']['output']>;
  status: AssetConditionEvaluationStatus;
  uniqueId: Scalars['String']['output'];
};

type UnpartitionedAssetStatus = {
  __typename: 'UnpartitionedAssetStatus';
  assetKey: AssetKey;
  failed: Scalars['Boolean']['output'];
  inProgress: Scalars['Boolean']['output'];
  materialized: Scalars['Boolean']['output'];
};

type UnsupportedOperationError = Error & {
  __typename: 'UnsupportedOperationError';
  message: Scalars['String']['output'];
};

type UrlCodeReference = {
  __typename: 'UrlCodeReference';
  label: Maybe<Scalars['String']['output']>;
  url: Scalars['String']['output'];
};

type UrlMetadataEntry = MetadataEntry & {
  __typename: 'UrlMetadataEntry';
  description: Maybe<Scalars['String']['output']>;
  label: Scalars['String']['output'];
  url: Scalars['String']['output'];
};

type UsedSolid = {
  __typename: 'UsedSolid';
  definition: CompositeSolidDefinition | SolidDefinition;
  invocations: Array<NodeInvocationSite>;
};

type UserAssetOwner = {
  __typename: 'UserAssetOwner';
  email: Scalars['String']['output'];
};

type UserDefinitionOwner = {
  __typename: 'UserDefinitionOwner';
  email: Scalars['String']['output'];
};

type WaitingOnKeysRuleEvaluationData = {
  __typename: 'WaitingOnKeysRuleEvaluationData';
  waitingOnAssetKeys: Maybe<Array<AssetKey>>;
};

type Workspace = {
  __typename: 'Workspace';
  id: Scalars['String']['output'];
  locationEntries: Array<WorkspaceLocationEntry>;
};

type WorkspaceLocationEntry = {
  __typename: 'WorkspaceLocationEntry';
  definitionsSource: DefinitionsSource;
  defsStateInfo: Maybe<DefsStateInfo>;
  displayMetadata: Array<RepositoryMetadata>;
  featureFlags: Array<FeatureFlag>;
  id: Scalars['ID']['output'];
  loadStatus: RepositoryLocationLoadStatus;
  locationOrLoadError: Maybe<RepositoryLocationOrLoadError>;
  name: Scalars['String']['output'];
  permissions: Array<Permission>;
  updatedTimestamp: Scalars['Float']['output'];
  versionKey: Scalars['String']['output'];
};

type WorkspaceLocationEntryOrError = PythonError | WorkspaceLocationEntry;

type WorkspaceLocationStatusEntries = {
  __typename: 'WorkspaceLocationStatusEntries';
  entries: Array<WorkspaceLocationStatusEntry>;
};

type WorkspaceLocationStatusEntriesOrError = PythonError | WorkspaceLocationStatusEntries;

type WorkspaceLocationStatusEntry = {
  __typename: 'WorkspaceLocationStatusEntry';
  id: Scalars['ID']['output'];
  loadStatus: RepositoryLocationLoadStatus;
  name: Scalars['String']['output'];
  permissions: Array<Permission>;
  updateTimestamp: Scalars['Float']['output'];
  versionKey: Scalars['String']['output'];
};

type WorkspaceOrError = PythonError | Workspace;

type WrappingConfigType = {
  ofType:
    | ArrayConfigType
    | CompositeConfigType
    | EnumConfigType
    | MapConfigType
    | NullableConfigType
    | RegularConfigType
    | ScalarUnionConfigType;
};

type WrappingDagsterType = {
  ofType: ListDagsterType | NullableDagsterType | RegularDagsterType;
};

export const buildAddDynamicPartitionSuccess = (
  overrides?: Partial<AddDynamicPartitionSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AddDynamicPartitionSuccess'} & AddDynamicPartitionSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AddDynamicPartitionSuccess');
  return {
    __typename: 'AddDynamicPartitionSuccess',
    partitionKey:
      overrides && overrides.hasOwnProperty('partitionKey') ? overrides.partitionKey! : 'demum',
    partitionsDefName:
      overrides && overrides.hasOwnProperty('partitionsDefName')
        ? overrides.partitionsDefName!
        : 'verecundia',
  };
};

export const buildAlertFailureEvent = (
  overrides?: Partial<AlertFailureEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AlertFailureEvent'} & AlertFailureEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AlertFailureEvent');
  return {
    __typename: 'AlertFailureEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'commodo',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'decens',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'doloremque',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'curvo',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'conduco',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'appositus',
  };
};

export const buildAlertStartEvent = (
  overrides?: Partial<AlertStartEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AlertStartEvent'} & AlertStartEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AlertStartEvent');
  return {
    __typename: 'AlertStartEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'cubo',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'tersus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'adinventitias',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'cernuus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'optio',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'totus',
  };
};

export const buildAlertSuccessEvent = (
  overrides?: Partial<AlertSuccessEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AlertSuccessEvent'} & AlertSuccessEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AlertSuccessEvent');
  return {
    __typename: 'AlertSuccessEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'at',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'capitulus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'demitto',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'umerus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'advenio',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'commodo',
  };
};

export const buildAppManagedComponent = (
  overrides?: Partial<AppManagedComponent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AppManagedComponent'} & AppManagedComponent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AppManagedComponent');
  return {
    __typename: 'AppManagedComponent',
    attributes:
      overrides && overrides.hasOwnProperty('attributes') ? overrides.attributes! : 'teres',
    componentId:
      overrides && overrides.hasOwnProperty('componentId') ? overrides.componentId! : 'fugiat',
    componentType:
      overrides && overrides.hasOwnProperty('componentType') ? overrides.componentType! : 'totus',
  };
};

export const buildAppManagedComponentValidationError = (
  overrides?: Partial<AppManagedComponentValidationError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AppManagedComponentValidationError'} & AppManagedComponentValidationError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AppManagedComponentValidationError');
  return {
    __typename: 'AppManagedComponentValidationError',
    componentId:
      overrides && overrides.hasOwnProperty('componentId') ? overrides.componentId! : 'vado',
    errors: overrides && overrides.hasOwnProperty('errors') ? overrides.errors! : [],
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'dicta',
  };
};

export const buildAppManagedComponents = (
  overrides?: Partial<AppManagedComponents>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AppManagedComponents'} & AppManagedComponents => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AppManagedComponents');
  return {
    __typename: 'AppManagedComponents',
    components: overrides && overrides.hasOwnProperty('components') ? overrides.components! : [],
    locationName:
      overrides && overrides.hasOwnProperty('locationName') ? overrides.locationName! : 'vulgo',
  };
};

export const buildArrayConfigType = (
  overrides?: Partial<ArrayConfigType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ArrayConfigType'} & ArrayConfigType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ArrayConfigType');
  return {
    __typename: 'ArrayConfigType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'catena',
    isSelector: overrides && overrides.hasOwnProperty('isSelector') ? overrides.isSelector! : true,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'iste',
    ofType:
      overrides && overrides.hasOwnProperty('ofType')
        ? overrides.ofType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    recursiveConfigTypes:
      overrides && overrides.hasOwnProperty('recursiveConfigTypes')
        ? overrides.recursiveConfigTypes!
        : [],
    typeParamKeys:
      overrides && overrides.hasOwnProperty('typeParamKeys') ? overrides.typeParamKeys! : [],
  };
};

export const buildAsset = (
  overrides?: Partial<Asset>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Asset'} & Asset => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Asset');
  return {
    __typename: 'Asset',
    assetEventHistory:
      overrides && overrides.hasOwnProperty('assetEventHistory')
        ? overrides.assetEventHistory!
        : relationshipsToOmit.has('AssetResultEventHistoryConnection')
          ? ({} as AssetResultEventHistoryConnection)
          : buildAssetResultEventHistoryConnection({}, relationshipsToOmit),
    assetHealth:
      overrides && overrides.hasOwnProperty('assetHealth')
        ? overrides.assetHealth!
        : relationshipsToOmit.has('AssetHealth')
          ? ({} as AssetHealth)
          : buildAssetHealth({}, relationshipsToOmit),
    assetMaterializations:
      overrides && overrides.hasOwnProperty('assetMaterializations')
        ? overrides.assetMaterializations!
        : [],
    assetObservations:
      overrides && overrides.hasOwnProperty('assetObservations')
        ? overrides.assetObservations!
        : [],
    definition:
      overrides && overrides.hasOwnProperty('definition')
        ? overrides.definition!
        : relationshipsToOmit.has('AssetNode')
          ? ({} as AssetNode)
          : buildAssetNode({}, relationshipsToOmit),
    freshnessStatusChangedTimestamp:
      overrides && overrides.hasOwnProperty('freshnessStatusChangedTimestamp')
        ? overrides.freshnessStatusChangedTimestamp!
        : 5.6,
    hasDefinitionOrRecord:
      overrides && overrides.hasOwnProperty('hasDefinitionOrRecord')
        ? overrides.hasDefinitionOrRecord!
        : true,
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'tergo',
    key:
      overrides && overrides.hasOwnProperty('key')
        ? overrides.key!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    latestEventSortKey:
      overrides && overrides.hasOwnProperty('latestEventSortKey')
        ? overrides.latestEventSortKey!
        : 'aeee5189-bfdd-4777-9b28-9ba8a27f7188',
    latestFailedToMaterializeTimestamp:
      overrides && overrides.hasOwnProperty('latestFailedToMaterializeTimestamp')
        ? overrides.latestFailedToMaterializeTimestamp!
        : 3.3,
    latestMaterializationTimestamp:
      overrides && overrides.hasOwnProperty('latestMaterializationTimestamp')
        ? overrides.latestMaterializationTimestamp!
        : 1,
    latestObservationTimestamp:
      overrides && overrides.hasOwnProperty('latestObservationTimestamp')
        ? overrides.latestObservationTimestamp!
        : 1.7,
  };
};

export const buildAssetBackfillData = (
  overrides?: Partial<AssetBackfillData>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetBackfillData'} & AssetBackfillData => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetBackfillData');
  return {
    __typename: 'AssetBackfillData',
    assetBackfillStatuses:
      overrides && overrides.hasOwnProperty('assetBackfillStatuses')
        ? overrides.assetBackfillStatuses!
        : [],
    rootTargetedPartitions:
      overrides && overrides.hasOwnProperty('rootTargetedPartitions')
        ? overrides.rootTargetedPartitions!
        : relationshipsToOmit.has('AssetBackfillTargetPartitions')
          ? ({} as AssetBackfillTargetPartitions)
          : buildAssetBackfillTargetPartitions({}, relationshipsToOmit),
  };
};

export const buildAssetBackfillPreviewParams = (
  overrides?: Partial<AssetBackfillPreviewParams>,
  _relationshipsToOmit: Set<string> = new Set(),
): AssetBackfillPreviewParams => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetBackfillPreviewParams');
  return {
    allPartitions:
      overrides && overrides.hasOwnProperty('allPartitions') ? overrides.allPartitions! : false,
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection') ? overrides.assetSelection! : [],
    includeMissingUpstream:
      overrides && overrides.hasOwnProperty('includeMissingUpstream')
        ? overrides.includeMissingUpstream!
        : true,
    partitionNames:
      overrides && overrides.hasOwnProperty('partitionNames') ? overrides.partitionNames! : [],
  };
};

export const buildAssetBackfillTargetPartitions = (
  overrides?: Partial<AssetBackfillTargetPartitions>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetBackfillTargetPartitions'} & AssetBackfillTargetPartitions => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetBackfillTargetPartitions');
  return {
    __typename: 'AssetBackfillTargetPartitions',
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
    ranges: overrides && overrides.hasOwnProperty('ranges') ? overrides.ranges! : [],
  };
};

export const buildAssetCheck = (
  overrides?: Partial<AssetCheck>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheck'} & AssetCheck => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheck');
  return {
    __typename: 'AssetCheck',
    additionalAssetKeys:
      overrides && overrides.hasOwnProperty('additionalAssetKeys')
        ? overrides.additionalAssetKeys!
        : [],
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    automationCondition:
      overrides && overrides.hasOwnProperty('automationCondition')
        ? overrides.automationCondition!
        : relationshipsToOmit.has('AutomationCondition')
          ? ({} as AutomationCondition)
          : buildAutomationCondition({}, relationshipsToOmit),
    blocking: overrides && overrides.hasOwnProperty('blocking') ? overrides.blocking! : true,
    canExecuteIndividually:
      overrides && overrides.hasOwnProperty('canExecuteIndividually')
        ? overrides.canExecuteIndividually!
        : AssetCheckCanExecuteIndividually.CAN_EXECUTE,
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'ipsam',
    executionForLatestMaterialization:
      overrides && overrides.hasOwnProperty('executionForLatestMaterialization')
        ? overrides.executionForLatestMaterialization!
        : relationshipsToOmit.has('AssetCheckExecution')
          ? ({} as AssetCheckExecution)
          : buildAssetCheckExecution({}, relationshipsToOmit),
    jobNames: overrides && overrides.hasOwnProperty('jobNames') ? overrides.jobNames! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'decipio',
    partitionDefinition:
      overrides && overrides.hasOwnProperty('partitionDefinition')
        ? overrides.partitionDefinition!
        : relationshipsToOmit.has('PartitionDefinition')
          ? ({} as PartitionDefinition)
          : buildPartitionDefinition({}, relationshipsToOmit),
    partitionKeysByDimension:
      overrides && overrides.hasOwnProperty('partitionKeysByDimension')
        ? overrides.partitionKeysByDimension!
        : [],
    partitionStatuses:
      overrides && overrides.hasOwnProperty('partitionStatuses')
        ? overrides.partitionStatuses!
        : relationshipsToOmit.has('AssetCheckDefaultPartitionStatuses')
          ? ({} as AssetCheckDefaultPartitionStatuses)
          : buildAssetCheckDefaultPartitionStatuses({}, relationshipsToOmit),
  };
};

export const buildAssetCheckDefaultPartitionStatuses = (
  overrides?: Partial<AssetCheckDefaultPartitionStatuses>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckDefaultPartitionStatuses'} & AssetCheckDefaultPartitionStatuses => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckDefaultPartitionStatuses');
  return {
    __typename: 'AssetCheckDefaultPartitionStatuses',
    executionFailedPartitions:
      overrides && overrides.hasOwnProperty('executionFailedPartitions')
        ? overrides.executionFailedPartitions!
        : [],
    failedPartitions:
      overrides && overrides.hasOwnProperty('failedPartitions') ? overrides.failedPartitions! : [],
    inProgressPartitions:
      overrides && overrides.hasOwnProperty('inProgressPartitions')
        ? overrides.inProgressPartitions!
        : [],
    skippedPartitions:
      overrides && overrides.hasOwnProperty('skippedPartitions')
        ? overrides.skippedPartitions!
        : [],
    succeededPartitions:
      overrides && overrides.hasOwnProperty('succeededPartitions')
        ? overrides.succeededPartitions!
        : [],
  };
};

export const buildAssetCheckEvaluation = (
  overrides?: Partial<AssetCheckEvaluation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckEvaluation'} & AssetCheckEvaluation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckEvaluation');
  return {
    __typename: 'AssetCheckEvaluation',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    checkName:
      overrides && overrides.hasOwnProperty('checkName') ? overrides.checkName! : 'facilis',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'beatus',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    partition:
      overrides && overrides.hasOwnProperty('partition') ? overrides.partition! : 'bellicus',
    severity:
      overrides && overrides.hasOwnProperty('severity')
        ? overrides.severity!
        : AssetCheckSeverity.ERROR,
    success: overrides && overrides.hasOwnProperty('success') ? overrides.success! : true,
    targetMaterialization:
      overrides && overrides.hasOwnProperty('targetMaterialization')
        ? overrides.targetMaterialization!
        : relationshipsToOmit.has('AssetCheckEvaluationTargetMaterializationData')
          ? ({} as AssetCheckEvaluationTargetMaterializationData)
          : buildAssetCheckEvaluationTargetMaterializationData({}, relationshipsToOmit),
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 3,
  };
};

export const buildAssetCheckEvaluationEvent = (
  overrides?: Partial<AssetCheckEvaluationEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckEvaluationEvent'} & AssetCheckEvaluationEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckEvaluationEvent');
  return {
    __typename: 'AssetCheckEvaluationEvent',
    evaluation:
      overrides && overrides.hasOwnProperty('evaluation')
        ? overrides.evaluation!
        : relationshipsToOmit.has('AssetCheckEvaluation')
          ? ({} as AssetCheckEvaluation)
          : buildAssetCheckEvaluation({}, relationshipsToOmit),
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'voluptate',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'addo',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'nisi',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'talis',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'celebrer',
  };
};

export const buildAssetCheckEvaluationPlannedEvent = (
  overrides?: Partial<AssetCheckEvaluationPlannedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckEvaluationPlannedEvent'} & AssetCheckEvaluationPlannedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckEvaluationPlannedEvent');
  return {
    __typename: 'AssetCheckEvaluationPlannedEvent',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    checkName:
      overrides && overrides.hasOwnProperty('checkName') ? overrides.checkName! : 'aggredior',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'atavus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'eligendi',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'totidem',
    stepKey:
      overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'exercitationem',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'venustas',
  };
};

export const buildAssetCheckEvaluationTargetMaterializationData = (
  overrides?: Partial<AssetCheckEvaluationTargetMaterializationData>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AssetCheckEvaluationTargetMaterializationData';
} & AssetCheckEvaluationTargetMaterializationData => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckEvaluationTargetMaterializationData');
  return {
    __typename: 'AssetCheckEvaluationTargetMaterializationData',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'claustrum',
    storageId:
      overrides && overrides.hasOwnProperty('storageId')
        ? overrides.storageId!
        : '5353988c-98a5-4b28-bdf2-93916dcd32fc',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 3.9,
  };
};

export const buildAssetCheckExecution = (
  overrides?: Partial<AssetCheckExecution>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckExecution'} & AssetCheckExecution => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckExecution');
  return {
    __typename: 'AssetCheckExecution',
    evaluation:
      overrides && overrides.hasOwnProperty('evaluation')
        ? overrides.evaluation!
        : relationshipsToOmit.has('AssetCheckEvaluation')
          ? ({} as AssetCheckEvaluation)
          : buildAssetCheckEvaluation({}, relationshipsToOmit),
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'cenaculum',
    partition:
      overrides && overrides.hasOwnProperty('partition') ? overrides.partition! : 'censura',
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'adsum',
    status:
      overrides && overrides.hasOwnProperty('status')
        ? overrides.status!
        : AssetCheckExecutionResolvedStatus.EXECUTION_FAILED,
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'alter',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 2.5,
  };
};

export const buildAssetCheckHandleInput = (
  overrides?: Partial<AssetCheckHandleInput>,
  _relationshipsToOmit: Set<string> = new Set(),
): AssetCheckHandleInput => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckHandleInput');
  return {
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKeyInput')
          ? ({} as AssetKeyInput)
          : buildAssetKeyInput({}, relationshipsToOmit),
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'cattus',
  };
};

export const buildAssetCheckMultiPartitionRangeStatuses = (
  overrides?: Partial<AssetCheckMultiPartitionRangeStatuses>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AssetCheckMultiPartitionRangeStatuses';
} & AssetCheckMultiPartitionRangeStatuses => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckMultiPartitionRangeStatuses');
  return {
    __typename: 'AssetCheckMultiPartitionRangeStatuses',
    primaryDimEndKey:
      overrides && overrides.hasOwnProperty('primaryDimEndKey')
        ? overrides.primaryDimEndKey!
        : 'ademptio',
    primaryDimEndTime:
      overrides && overrides.hasOwnProperty('primaryDimEndTime')
        ? overrides.primaryDimEndTime!
        : 1.2,
    primaryDimStartKey:
      overrides && overrides.hasOwnProperty('primaryDimStartKey')
        ? overrides.primaryDimStartKey!
        : 'debitis',
    primaryDimStartTime:
      overrides && overrides.hasOwnProperty('primaryDimStartTime')
        ? overrides.primaryDimStartTime!
        : 0.5,
    secondaryDim:
      overrides && overrides.hasOwnProperty('secondaryDim')
        ? overrides.secondaryDim!
        : relationshipsToOmit.has('AssetCheckDefaultPartitionStatuses')
          ? ({} as AssetCheckDefaultPartitionStatuses)
          : buildAssetCheckDefaultPartitionStatuses({}, relationshipsToOmit),
  };
};

export const buildAssetCheckMultiPartitionStatuses = (
  overrides?: Partial<AssetCheckMultiPartitionStatuses>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckMultiPartitionStatuses'} & AssetCheckMultiPartitionStatuses => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckMultiPartitionStatuses');
  return {
    __typename: 'AssetCheckMultiPartitionStatuses',
    primaryDimensionName:
      overrides && overrides.hasOwnProperty('primaryDimensionName')
        ? overrides.primaryDimensionName!
        : 'cursus',
    ranges: overrides && overrides.hasOwnProperty('ranges') ? overrides.ranges! : [],
  };
};

export const buildAssetCheckNeedsAgentUpgradeError = (
  overrides?: Partial<AssetCheckNeedsAgentUpgradeError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckNeedsAgentUpgradeError'} & AssetCheckNeedsAgentUpgradeError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckNeedsAgentUpgradeError');
  return {
    __typename: 'AssetCheckNeedsAgentUpgradeError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'animadverto',
  };
};

export const buildAssetCheckNeedsMigrationError = (
  overrides?: Partial<AssetCheckNeedsMigrationError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckNeedsMigrationError'} & AssetCheckNeedsMigrationError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckNeedsMigrationError');
  return {
    __typename: 'AssetCheckNeedsMigrationError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'colo',
  };
};

export const buildAssetCheckNeedsUserCodeUpgrade = (
  overrides?: Partial<AssetCheckNeedsUserCodeUpgrade>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckNeedsUserCodeUpgrade'} & AssetCheckNeedsUserCodeUpgrade => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckNeedsUserCodeUpgrade');
  return {
    __typename: 'AssetCheckNeedsUserCodeUpgrade',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'calcar',
  };
};

export const buildAssetCheckNotFoundError = (
  overrides?: Partial<AssetCheckNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckNotFoundError'} & AssetCheckNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckNotFoundError');
  return {
    __typename: 'AssetCheckNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'curto',
  };
};

export const buildAssetCheckTimePartitionRangeStatus = (
  overrides?: Partial<AssetCheckTimePartitionRangeStatus>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckTimePartitionRangeStatus'} & AssetCheckTimePartitionRangeStatus => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckTimePartitionRangeStatus');
  return {
    __typename: 'AssetCheckTimePartitionRangeStatus',
    endKey: overrides && overrides.hasOwnProperty('endKey') ? overrides.endKey! : 'ars',
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 4.1,
    startKey: overrides && overrides.hasOwnProperty('startKey') ? overrides.startKey! : 'pariatur',
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 4.6,
    status:
      overrides && overrides.hasOwnProperty('status')
        ? overrides.status!
        : AssetCheckPartitionRangeStatus.EXECUTION_FAILED,
  };
};

export const buildAssetCheckTimePartitionStatuses = (
  overrides?: Partial<AssetCheckTimePartitionStatuses>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckTimePartitionStatuses'} & AssetCheckTimePartitionStatuses => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckTimePartitionStatuses');
  return {
    __typename: 'AssetCheckTimePartitionStatuses',
    ranges: overrides && overrides.hasOwnProperty('ranges') ? overrides.ranges! : [],
  };
};

export const buildAssetCheckhandle = (
  overrides?: Partial<AssetCheckhandle>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetCheckhandle'} & AssetCheckhandle => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetCheckhandle');
  return {
    __typename: 'AssetCheckhandle',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'sursum',
  };
};

export const buildAssetChecks = (
  overrides?: Partial<AssetChecks>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetChecks'} & AssetChecks => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetChecks');
  return {
    __typename: 'AssetChecks',
    checks: overrides && overrides.hasOwnProperty('checks') ? overrides.checks! : [],
  };
};

export const buildAssetConditionEvaluation = (
  overrides?: Partial<AssetConditionEvaluation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetConditionEvaluation'} & AssetConditionEvaluation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetConditionEvaluation');
  return {
    __typename: 'AssetConditionEvaluation',
    evaluationNodes:
      overrides && overrides.hasOwnProperty('evaluationNodes') ? overrides.evaluationNodes! : [],
    rootUniqueId:
      overrides && overrides.hasOwnProperty('rootUniqueId') ? overrides.rootUniqueId! : 'approbo',
  };
};

export const buildAssetConditionEvaluationRecord = (
  overrides?: Partial<AssetConditionEvaluationRecord>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetConditionEvaluationRecord'} & AssetConditionEvaluationRecord => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetConditionEvaluationRecord');
  return {
    __typename: 'AssetConditionEvaluationRecord',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    endTimestamp:
      overrides && overrides.hasOwnProperty('endTimestamp') ? overrides.endTimestamp! : 4.3,
    entityKey:
      overrides && overrides.hasOwnProperty('entityKey')
        ? overrides.entityKey!
        : relationshipsToOmit.has('AssetCheckhandle')
          ? ({} as AssetCheckhandle)
          : buildAssetCheckhandle({}, relationshipsToOmit),
    evaluation:
      overrides && overrides.hasOwnProperty('evaluation')
        ? overrides.evaluation!
        : relationshipsToOmit.has('AssetConditionEvaluation')
          ? ({} as AssetConditionEvaluation)
          : buildAssetConditionEvaluation({}, relationshipsToOmit),
    evaluationId:
      overrides && overrides.hasOwnProperty('evaluationId')
        ? overrides.evaluationId!
        : '83f5a061-63da-41e8-a2d7-70d12dccb0fc',
    evaluationNodes:
      overrides && overrides.hasOwnProperty('evaluationNodes') ? overrides.evaluationNodes! : [],
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '0185dc32-f4e6-4591-94ea-0f63b335be5c',
    isLegacy: overrides && overrides.hasOwnProperty('isLegacy') ? overrides.isLegacy! : true,
    numRequested:
      overrides && overrides.hasOwnProperty('numRequested') ? overrides.numRequested! : 2364,
    rootUniqueId:
      overrides && overrides.hasOwnProperty('rootUniqueId') ? overrides.rootUniqueId! : 'voro',
    runIds: overrides && overrides.hasOwnProperty('runIds') ? overrides.runIds! : [],
    startTimestamp:
      overrides && overrides.hasOwnProperty('startTimestamp') ? overrides.startTimestamp! : 6.7,
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 6.9,
  };
};

export const buildAssetConditionEvaluationRecords = (
  overrides?: Partial<AssetConditionEvaluationRecords>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetConditionEvaluationRecords'} & AssetConditionEvaluationRecords => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetConditionEvaluationRecords');
  return {
    __typename: 'AssetConditionEvaluationRecords',
    records: overrides && overrides.hasOwnProperty('records') ? overrides.records! : [],
  };
};

export const buildAssetConnection = (
  overrides?: Partial<AssetConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetConnection'} & AssetConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetConnection');
  return {
    __typename: 'AssetConnection',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'sumo',
    nodes: overrides && overrides.hasOwnProperty('nodes') ? overrides.nodes! : [],
  };
};

export const buildAssetDependency = (
  overrides?: Partial<AssetDependency>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetDependency'} & AssetDependency => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetDependency');
  return {
    __typename: 'AssetDependency',
    asset:
      overrides && overrides.hasOwnProperty('asset')
        ? overrides.asset!
        : relationshipsToOmit.has('AssetNode')
          ? ({} as AssetNode)
          : buildAssetNode({}, relationshipsToOmit),
    partitionMapping:
      overrides && overrides.hasOwnProperty('partitionMapping')
        ? overrides.partitionMapping!
        : relationshipsToOmit.has('PartitionMapping')
          ? ({} as PartitionMapping)
          : buildPartitionMapping({}, relationshipsToOmit),
  };
};

export const buildAssetFreshnessInfo = (
  overrides?: Partial<AssetFreshnessInfo>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetFreshnessInfo'} & AssetFreshnessInfo => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetFreshnessInfo');
  return {
    __typename: 'AssetFreshnessInfo',
    currentLagMinutes:
      overrides && overrides.hasOwnProperty('currentLagMinutes')
        ? overrides.currentLagMinutes!
        : 5.2,
    currentMinutesLate:
      overrides && overrides.hasOwnProperty('currentMinutesLate')
        ? overrides.currentMinutesLate!
        : 0.2,
    latestMaterializationMinutesLate:
      overrides && overrides.hasOwnProperty('latestMaterializationMinutesLate')
        ? overrides.latestMaterializationMinutesLate!
        : 7.3,
  };
};

export const buildAssetGroup = (
  overrides?: Partial<AssetGroup>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetGroup'} & AssetGroup => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetGroup');
  return {
    __typename: 'AssetGroup',
    assetKeys: overrides && overrides.hasOwnProperty('assetKeys') ? overrides.assetKeys! : [],
    groupName: overrides && overrides.hasOwnProperty('groupName') ? overrides.groupName! : 'alveus',
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'sub',
  };
};

export const buildAssetGroupSelector = (
  overrides?: Partial<AssetGroupSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): AssetGroupSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetGroupSelector');
  return {
    groupName:
      overrides && overrides.hasOwnProperty('groupName') ? overrides.groupName! : 'aliquid',
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'quia',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'cotidie',
  };
};

export const buildAssetHealth = (
  overrides?: Partial<AssetHealth>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetHealth'} & AssetHealth => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealth');
  return {
    __typename: 'AssetHealth',
    assetChecksStatus:
      overrides && overrides.hasOwnProperty('assetChecksStatus')
        ? overrides.assetChecksStatus!
        : AssetHealthStatus.DEGRADED,
    assetChecksStatusMetadata:
      overrides && overrides.hasOwnProperty('assetChecksStatusMetadata')
        ? overrides.assetChecksStatusMetadata!
        : relationshipsToOmit.has('AssetHealthCheckDegradedMeta')
          ? ({} as AssetHealthCheckDegradedMeta)
          : buildAssetHealthCheckDegradedMeta({}, relationshipsToOmit),
    assetHealth:
      overrides && overrides.hasOwnProperty('assetHealth')
        ? overrides.assetHealth!
        : AssetHealthStatus.DEGRADED,
    freshnessStatus:
      overrides && overrides.hasOwnProperty('freshnessStatus')
        ? overrides.freshnessStatus!
        : AssetHealthStatus.DEGRADED,
    freshnessStatusMetadata:
      overrides && overrides.hasOwnProperty('freshnessStatusMetadata')
        ? overrides.freshnessStatusMetadata!
        : relationshipsToOmit.has('AssetHealthFreshnessMeta')
          ? ({} as AssetHealthFreshnessMeta)
          : buildAssetHealthFreshnessMeta({}, relationshipsToOmit),
    materializationStatus:
      overrides && overrides.hasOwnProperty('materializationStatus')
        ? overrides.materializationStatus!
        : AssetHealthStatus.DEGRADED,
    materializationStatusMetadata:
      overrides && overrides.hasOwnProperty('materializationStatusMetadata')
        ? overrides.materializationStatusMetadata!
        : relationshipsToOmit.has('AssetHealthMaterializationDegradedNotPartitionedMeta')
          ? ({} as AssetHealthMaterializationDegradedNotPartitionedMeta)
          : buildAssetHealthMaterializationDegradedNotPartitionedMeta({}, relationshipsToOmit),
  };
};

export const buildAssetHealthCheckDegradedMeta = (
  overrides?: Partial<AssetHealthCheckDegradedMeta>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetHealthCheckDegradedMeta'} & AssetHealthCheckDegradedMeta => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealthCheckDegradedMeta');
  return {
    __typename: 'AssetHealthCheckDegradedMeta',
    numFailedChecks:
      overrides && overrides.hasOwnProperty('numFailedChecks') ? overrides.numFailedChecks! : 5187,
    numWarningChecks:
      overrides && overrides.hasOwnProperty('numWarningChecks')
        ? overrides.numWarningChecks!
        : 5678,
    totalNumChecks:
      overrides && overrides.hasOwnProperty('totalNumChecks') ? overrides.totalNumChecks! : 6689,
  };
};

export const buildAssetHealthCheckUnknownMeta = (
  overrides?: Partial<AssetHealthCheckUnknownMeta>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetHealthCheckUnknownMeta'} & AssetHealthCheckUnknownMeta => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealthCheckUnknownMeta');
  return {
    __typename: 'AssetHealthCheckUnknownMeta',
    numNotExecutedChecks:
      overrides && overrides.hasOwnProperty('numNotExecutedChecks')
        ? overrides.numNotExecutedChecks!
        : 9395,
    totalNumChecks:
      overrides && overrides.hasOwnProperty('totalNumChecks') ? overrides.totalNumChecks! : 7236,
  };
};

export const buildAssetHealthCheckWarningMeta = (
  overrides?: Partial<AssetHealthCheckWarningMeta>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetHealthCheckWarningMeta'} & AssetHealthCheckWarningMeta => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealthCheckWarningMeta');
  return {
    __typename: 'AssetHealthCheckWarningMeta',
    numWarningChecks:
      overrides && overrides.hasOwnProperty('numWarningChecks')
        ? overrides.numWarningChecks!
        : 4025,
    totalNumChecks:
      overrides && overrides.hasOwnProperty('totalNumChecks') ? overrides.totalNumChecks! : 9768,
  };
};

export const buildAssetHealthFreshnessMeta = (
  overrides?: Partial<AssetHealthFreshnessMeta>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetHealthFreshnessMeta'} & AssetHealthFreshnessMeta => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealthFreshnessMeta');
  return {
    __typename: 'AssetHealthFreshnessMeta',
    lastMaterializedTimestamp:
      overrides && overrides.hasOwnProperty('lastMaterializedTimestamp')
        ? overrides.lastMaterializedTimestamp!
        : 5.7,
  };
};

export const buildAssetHealthMaterializationDegradedNotPartitionedMeta = (
  overrides?: Partial<AssetHealthMaterializationDegradedNotPartitionedMeta>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AssetHealthMaterializationDegradedNotPartitionedMeta';
} & AssetHealthMaterializationDegradedNotPartitionedMeta => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealthMaterializationDegradedNotPartitionedMeta');
  return {
    __typename: 'AssetHealthMaterializationDegradedNotPartitionedMeta',
    failedRunId:
      overrides && overrides.hasOwnProperty('failedRunId') ? overrides.failedRunId! : 'carmen',
  };
};

export const buildAssetHealthMaterializationDegradedPartitionedMeta = (
  overrides?: Partial<AssetHealthMaterializationDegradedPartitionedMeta>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AssetHealthMaterializationDegradedPartitionedMeta';
} & AssetHealthMaterializationDegradedPartitionedMeta => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealthMaterializationDegradedPartitionedMeta');
  return {
    __typename: 'AssetHealthMaterializationDegradedPartitionedMeta',
    latestFailedRunId:
      overrides && overrides.hasOwnProperty('latestFailedRunId')
        ? overrides.latestFailedRunId!
        : 'aliquid',
    latestRunId:
      overrides && overrides.hasOwnProperty('latestRunId') ? overrides.latestRunId! : 'in',
    numFailedPartitions:
      overrides && overrides.hasOwnProperty('numFailedPartitions')
        ? overrides.numFailedPartitions!
        : 2011,
    numMissingPartitions:
      overrides && overrides.hasOwnProperty('numMissingPartitions')
        ? overrides.numMissingPartitions!
        : 4090,
    totalNumPartitions:
      overrides && overrides.hasOwnProperty('totalNumPartitions')
        ? overrides.totalNumPartitions!
        : 5405,
  };
};

export const buildAssetHealthMaterializationHealthyPartitionedMeta = (
  overrides?: Partial<AssetHealthMaterializationHealthyPartitionedMeta>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AssetHealthMaterializationHealthyPartitionedMeta';
} & AssetHealthMaterializationHealthyPartitionedMeta => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealthMaterializationHealthyPartitionedMeta');
  return {
    __typename: 'AssetHealthMaterializationHealthyPartitionedMeta',
    latestRunId:
      overrides && overrides.hasOwnProperty('latestRunId') ? overrides.latestRunId! : 'velit',
    numMissingPartitions:
      overrides && overrides.hasOwnProperty('numMissingPartitions')
        ? overrides.numMissingPartitions!
        : 9751,
    totalNumPartitions:
      overrides && overrides.hasOwnProperty('totalNumPartitions')
        ? overrides.totalNumPartitions!
        : 4019,
  };
};

export const buildAssetHealthMaterializationWarningNotPartitionedMeta = (
  overrides?: Partial<AssetHealthMaterializationWarningNotPartitionedMeta>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AssetHealthMaterializationWarningNotPartitionedMeta';
} & AssetHealthMaterializationWarningNotPartitionedMeta => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealthMaterializationWarningNotPartitionedMeta');
  return {
    __typename: 'AssetHealthMaterializationWarningNotPartitionedMeta',
    failedRunId:
      overrides && overrides.hasOwnProperty('failedRunId') ? overrides.failedRunId! : 'tumultus',
  };
};

export const buildAssetHealthMaterializationWarningPartitionedMeta = (
  overrides?: Partial<AssetHealthMaterializationWarningPartitionedMeta>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AssetHealthMaterializationWarningPartitionedMeta';
} & AssetHealthMaterializationWarningPartitionedMeta => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetHealthMaterializationWarningPartitionedMeta');
  return {
    __typename: 'AssetHealthMaterializationWarningPartitionedMeta',
    latestFailedRunId:
      overrides && overrides.hasOwnProperty('latestFailedRunId')
        ? overrides.latestFailedRunId!
        : 'vulariter',
    latestRunId:
      overrides && overrides.hasOwnProperty('latestRunId') ? overrides.latestRunId! : 'supra',
    numMissingPartitions:
      overrides && overrides.hasOwnProperty('numMissingPartitions')
        ? overrides.numMissingPartitions!
        : 1285,
    numUpForRetryPartitions:
      overrides && overrides.hasOwnProperty('numUpForRetryPartitions')
        ? overrides.numUpForRetryPartitions!
        : 7818,
    totalNumPartitions:
      overrides && overrides.hasOwnProperty('totalNumPartitions')
        ? overrides.totalNumPartitions!
        : 8637,
  };
};

export const buildAssetJobKey = (
  overrides?: Partial<AssetJobKey>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetJobKey'} & AssetJobKey => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetJobKey');
  return {
    __typename: 'AssetJobKey',
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'saepe',
  };
};

export const buildAssetJobKeyInput = (
  overrides?: Partial<AssetJobKeyInput>,
  _relationshipsToOmit: Set<string> = new Set(),
): AssetJobKeyInput => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetJobKeyInput');
  return {
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'harum',
  };
};

export const buildAssetKey = (
  overrides?: Partial<AssetKey>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetKey'} & AssetKey => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetKey');
  return {
    __typename: 'AssetKey',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : [],
  };
};

export const buildAssetKeyInput = (
  overrides?: Partial<AssetKeyInput>,
  _relationshipsToOmit: Set<string> = new Set(),
): AssetKeyInput => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetKeyInput');
  return {
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : [],
  };
};

export const buildAssetLatestInfo = (
  overrides?: Partial<AssetLatestInfo>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetLatestInfo'} & AssetLatestInfo => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetLatestInfo');
  return {
    __typename: 'AssetLatestInfo',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'aa095501-99eb-41f1-a38d-5b6d94efbcac',
    inProgressRunIds:
      overrides && overrides.hasOwnProperty('inProgressRunIds') ? overrides.inProgressRunIds! : [],
    latestMaterialization:
      overrides && overrides.hasOwnProperty('latestMaterialization')
        ? overrides.latestMaterialization!
        : relationshipsToOmit.has('MaterializationEvent')
          ? ({} as MaterializationEvent)
          : buildMaterializationEvent({}, relationshipsToOmit),
    latestRun:
      overrides && overrides.hasOwnProperty('latestRun')
        ? overrides.latestRun!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
    unstartedRunIds:
      overrides && overrides.hasOwnProperty('unstartedRunIds') ? overrides.unstartedRunIds! : [],
  };
};

export const buildAssetLineageInfo = (
  overrides?: Partial<AssetLineageInfo>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetLineageInfo'} & AssetLineageInfo => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetLineageInfo');
  return {
    __typename: 'AssetLineageInfo',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    partitions: overrides && overrides.hasOwnProperty('partitions') ? overrides.partitions! : [],
  };
};

export const buildAssetMaterializationPlannedEvent = (
  overrides?: Partial<AssetMaterializationPlannedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetMaterializationPlannedEvent'} & AssetMaterializationPlannedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetMaterializationPlannedEvent');
  return {
    __typename: 'AssetMaterializationPlannedEvent',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'audacia',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'aro',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'turba',
    runOrError:
      overrides && overrides.hasOwnProperty('runOrError')
        ? overrides.runOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'terra',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'uberrime',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'teres',
  };
};

export const buildAssetMetadataEntry = (
  overrides?: Partial<AssetMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetMetadataEntry'} & AssetMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetMetadataEntry');
  return {
    __typename: 'AssetMetadataEntry',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'aegrotatio',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'itaque',
  };
};

export const buildAssetNode = (
  overrides?: Partial<AssetNode>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetNode'} & AssetNode => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetNode');
  return {
    __typename: 'AssetNode',
    assetCheckOrError:
      overrides && overrides.hasOwnProperty('assetCheckOrError')
        ? overrides.assetCheckOrError!
        : relationshipsToOmit.has('AssetCheck')
          ? ({} as AssetCheck)
          : buildAssetCheck({}, relationshipsToOmit),
    assetChecksOrError:
      overrides && overrides.hasOwnProperty('assetChecksOrError')
        ? overrides.assetChecksOrError!
        : relationshipsToOmit.has('AssetCheckNeedsAgentUpgradeError')
          ? ({} as AssetCheckNeedsAgentUpgradeError)
          : buildAssetCheckNeedsAgentUpgradeError({}, relationshipsToOmit),
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    assetMaterializationUsedData:
      overrides && overrides.hasOwnProperty('assetMaterializationUsedData')
        ? overrides.assetMaterializationUsedData!
        : [],
    assetMaterializations:
      overrides && overrides.hasOwnProperty('assetMaterializations')
        ? overrides.assetMaterializations!
        : [],
    assetObservations:
      overrides && overrides.hasOwnProperty('assetObservations')
        ? overrides.assetObservations!
        : [],
    assetPartitionStatuses:
      overrides && overrides.hasOwnProperty('assetPartitionStatuses')
        ? overrides.assetPartitionStatuses!
        : relationshipsToOmit.has('DefaultPartitionStatuses')
          ? ({} as DefaultPartitionStatuses)
          : buildDefaultPartitionStatuses({}, relationshipsToOmit),
    assetsForSameStorageAddress:
      overrides && overrides.hasOwnProperty('assetsForSameStorageAddress')
        ? overrides.assetsForSameStorageAddress!
        : [],
    autoMaterializePolicy:
      overrides && overrides.hasOwnProperty('autoMaterializePolicy')
        ? overrides.autoMaterializePolicy!
        : relationshipsToOmit.has('AutoMaterializePolicy')
          ? ({} as AutoMaterializePolicy)
          : buildAutoMaterializePolicy({}, relationshipsToOmit),
    automationCondition:
      overrides && overrides.hasOwnProperty('automationCondition')
        ? overrides.automationCondition!
        : relationshipsToOmit.has('AutomationCondition')
          ? ({} as AutomationCondition)
          : buildAutomationCondition({}, relationshipsToOmit),
    backfillPolicy:
      overrides && overrides.hasOwnProperty('backfillPolicy')
        ? overrides.backfillPolicy!
        : relationshipsToOmit.has('BackfillPolicy')
          ? ({} as BackfillPolicy)
          : buildBackfillPolicy({}, relationshipsToOmit),
    changedReasons:
      overrides && overrides.hasOwnProperty('changedReasons') ? overrides.changedReasons! : [],
    computeKind:
      overrides && overrides.hasOwnProperty('computeKind') ? overrides.computeKind! : 'aeneus',
    configField:
      overrides && overrides.hasOwnProperty('configField')
        ? overrides.configField!
        : relationshipsToOmit.has('ConfigTypeField')
          ? ({} as ConfigTypeField)
          : buildConfigTypeField({}, relationshipsToOmit),
    currentAutoMaterializeEvaluationId:
      overrides && overrides.hasOwnProperty('currentAutoMaterializeEvaluationId')
        ? overrides.currentAutoMaterializeEvaluationId!
        : 'abbb0b46-0e15-4156-a169-86500b326f62',
    dataVersion:
      overrides && overrides.hasOwnProperty('dataVersion') ? overrides.dataVersion! : 'vitae',
    dataVersionByPartition:
      overrides && overrides.hasOwnProperty('dataVersionByPartition')
        ? overrides.dataVersionByPartition!
        : [],
    dependedBy: overrides && overrides.hasOwnProperty('dependedBy') ? overrides.dependedBy! : [],
    dependedByKeys:
      overrides && overrides.hasOwnProperty('dependedByKeys') ? overrides.dependedByKeys! : [],
    dependencies:
      overrides && overrides.hasOwnProperty('dependencies') ? overrides.dependencies! : [],
    dependencyKeys:
      overrides && overrides.hasOwnProperty('dependencyKeys') ? overrides.dependencyKeys! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'aggero',
    freshnessInfo:
      overrides && overrides.hasOwnProperty('freshnessInfo')
        ? overrides.freshnessInfo!
        : relationshipsToOmit.has('AssetFreshnessInfo')
          ? ({} as AssetFreshnessInfo)
          : buildAssetFreshnessInfo({}, relationshipsToOmit),
    freshnessPolicy:
      overrides && overrides.hasOwnProperty('freshnessPolicy')
        ? overrides.freshnessPolicy!
        : relationshipsToOmit.has('FreshnessPolicy')
          ? ({} as FreshnessPolicy)
          : buildFreshnessPolicy({}, relationshipsToOmit),
    freshnessStatusInfo:
      overrides && overrides.hasOwnProperty('freshnessStatusInfo')
        ? overrides.freshnessStatusInfo!
        : relationshipsToOmit.has('FreshnessStatusInfo')
          ? ({} as FreshnessStatusInfo)
          : buildFreshnessStatusInfo({}, relationshipsToOmit),
    graphName: overrides && overrides.hasOwnProperty('graphName') ? overrides.graphName! : 'ustilo',
    groupName: overrides && overrides.hasOwnProperty('groupName') ? overrides.groupName! : 'vulgus',
    hasAssetChecks:
      overrides && overrides.hasOwnProperty('hasAssetChecks') ? overrides.hasAssetChecks! : true,
    hasMaterializePermission:
      overrides && overrides.hasOwnProperty('hasMaterializePermission')
        ? overrides.hasMaterializePermission!
        : false,
    hasReportRunlessAssetEventPermission:
      overrides && overrides.hasOwnProperty('hasReportRunlessAssetEventPermission')
        ? overrides.hasReportRunlessAssetEventPermission!
        : false,
    hasWipePermission:
      overrides && overrides.hasOwnProperty('hasWipePermission')
        ? overrides.hasWipePermission!
        : true,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '16cb263d-ca11-4cc5-9914-cd9efd30c4fc',
    internalFreshnessPolicy:
      overrides && overrides.hasOwnProperty('internalFreshnessPolicy')
        ? overrides.internalFreshnessPolicy!
        : relationshipsToOmit.has('CronFreshnessPolicy')
          ? ({} as CronFreshnessPolicy)
          : buildCronFreshnessPolicy({}, relationshipsToOmit),
    isAutoCreatedStub:
      overrides && overrides.hasOwnProperty('isAutoCreatedStub')
        ? overrides.isAutoCreatedStub!
        : false,
    isExecutable:
      overrides && overrides.hasOwnProperty('isExecutable') ? overrides.isExecutable! : false,
    isMaterializable:
      overrides && overrides.hasOwnProperty('isMaterializable')
        ? overrides.isMaterializable!
        : true,
    isObservable:
      overrides && overrides.hasOwnProperty('isObservable') ? overrides.isObservable! : false,
    isPartitioned:
      overrides && overrides.hasOwnProperty('isPartitioned') ? overrides.isPartitioned! : true,
    isVirtual: overrides && overrides.hasOwnProperty('isVirtual') ? overrides.isVirtual! : true,
    jobNames: overrides && overrides.hasOwnProperty('jobNames') ? overrides.jobNames! : [],
    jobs: overrides && overrides.hasOwnProperty('jobs') ? overrides.jobs! : [],
    kinds: overrides && overrides.hasOwnProperty('kinds') ? overrides.kinds! : [],
    lastAutoMaterializationEvaluationRecord:
      overrides && overrides.hasOwnProperty('lastAutoMaterializationEvaluationRecord')
        ? overrides.lastAutoMaterializationEvaluationRecord!
        : relationshipsToOmit.has('AutoMaterializeAssetEvaluationRecord')
          ? ({} as AutoMaterializeAssetEvaluationRecord)
          : buildAutoMaterializeAssetEvaluationRecord({}, relationshipsToOmit),
    latestMaterializationByPartition:
      overrides && overrides.hasOwnProperty('latestMaterializationByPartition')
        ? overrides.latestMaterializationByPartition!
        : [],
    latestRunForPartition:
      overrides && overrides.hasOwnProperty('latestRunForPartition')
        ? overrides.latestRunForPartition!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    op:
      overrides && overrides.hasOwnProperty('op')
        ? overrides.op!
        : relationshipsToOmit.has('SolidDefinition')
          ? ({} as SolidDefinition)
          : buildSolidDefinition({}, relationshipsToOmit),
    opName: overrides && overrides.hasOwnProperty('opName') ? overrides.opName! : 'aduro',
    opNames: overrides && overrides.hasOwnProperty('opNames') ? overrides.opNames! : [],
    opTags: overrides && overrides.hasOwnProperty('opTags') ? overrides.opTags! : [],
    opVersion: overrides && overrides.hasOwnProperty('opVersion') ? overrides.opVersion! : 'est',
    owners: overrides && overrides.hasOwnProperty('owners') ? overrides.owners! : [],
    partitionDefinition:
      overrides && overrides.hasOwnProperty('partitionDefinition')
        ? overrides.partitionDefinition!
        : relationshipsToOmit.has('PartitionDefinition')
          ? ({} as PartitionDefinition)
          : buildPartitionDefinition({}, relationshipsToOmit),
    partitionKeyConnection:
      overrides && overrides.hasOwnProperty('partitionKeyConnection')
        ? overrides.partitionKeyConnection!
        : relationshipsToOmit.has('PartitionKeyConnection')
          ? ({} as PartitionKeyConnection)
          : buildPartitionKeyConnection({}, relationshipsToOmit),
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
    partitionKeysByDimension:
      overrides && overrides.hasOwnProperty('partitionKeysByDimension')
        ? overrides.partitionKeysByDimension!
        : [],
    partitionStats:
      overrides && overrides.hasOwnProperty('partitionStats')
        ? overrides.partitionStats!
        : relationshipsToOmit.has('PartitionStats')
          ? ({} as PartitionStats)
          : buildPartitionStats({}, relationshipsToOmit),
    pools: overrides && overrides.hasOwnProperty('pools') ? overrides.pools! : [],
    repository:
      overrides && overrides.hasOwnProperty('repository')
        ? overrides.repository!
        : relationshipsToOmit.has('Repository')
          ? ({} as Repository)
          : buildRepository({}, relationshipsToOmit),
    requiredResources:
      overrides && overrides.hasOwnProperty('requiredResources')
        ? overrides.requiredResources!
        : [],
    staleCauses: overrides && overrides.hasOwnProperty('staleCauses') ? overrides.staleCauses! : [],
    staleCausesByPartition:
      overrides && overrides.hasOwnProperty('staleCausesByPartition')
        ? overrides.staleCausesByPartition!
        : [],
    staleStatus:
      overrides && overrides.hasOwnProperty('staleStatus')
        ? overrides.staleStatus!
        : StaleStatus.FRESH,
    staleStatusByPartition:
      overrides && overrides.hasOwnProperty('staleStatusByPartition')
        ? overrides.staleStatusByPartition!
        : [],
    storageAddress:
      overrides && overrides.hasOwnProperty('storageAddress')
        ? overrides.storageAddress!
        : relationshipsToOmit.has('StorageAddress')
          ? ({} as StorageAddress)
          : buildStorageAddress({}, relationshipsToOmit),
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    targetingInstigators:
      overrides && overrides.hasOwnProperty('targetingInstigators')
        ? overrides.targetingInstigators!
        : [],
    type:
      overrides && overrides.hasOwnProperty('type')
        ? overrides.type!
        : (relationshipsToOmit.has('ListDagsterType')
            ? ({} as ListDagsterType)
            : buildListDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableDagsterType')
            ? ({} as NullableDagsterType)
            : buildNullableDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularDagsterType')
            ? ({} as RegularDagsterType)
            : buildRegularDagsterType({}, relationshipsToOmit)),
  };
};

export const buildAssetNodeConnection = (
  overrides?: Partial<AssetNodeConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetNodeConnection'} & AssetNodeConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetNodeConnection');
  return {
    __typename: 'AssetNodeConnection',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'depromo',
    hasMore: overrides && overrides.hasOwnProperty('hasMore') ? overrides.hasMore! : false,
    nodes: overrides && overrides.hasOwnProperty('nodes') ? overrides.nodes! : [],
  };
};

export const buildAssetNodeDefinitionCollision = (
  overrides?: Partial<AssetNodeDefinitionCollision>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetNodeDefinitionCollision'} & AssetNodeDefinitionCollision => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetNodeDefinitionCollision');
  return {
    __typename: 'AssetNodeDefinitionCollision',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    repositories:
      overrides && overrides.hasOwnProperty('repositories') ? overrides.repositories! : [],
  };
};

export const buildAssetNotFoundError = (
  overrides?: Partial<AssetNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetNotFoundError'} & AssetNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetNotFoundError');
  return {
    __typename: 'AssetNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'aestus',
  };
};

export const buildAssetPartitionRange = (
  overrides?: Partial<AssetPartitionRange>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetPartitionRange'} & AssetPartitionRange => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetPartitionRange');
  return {
    __typename: 'AssetPartitionRange',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    partitionRange:
      overrides && overrides.hasOwnProperty('partitionRange')
        ? overrides.partitionRange!
        : relationshipsToOmit.has('PartitionRange')
          ? ({} as PartitionRange)
          : buildPartitionRange({}, relationshipsToOmit),
  };
};

export const buildAssetPartitions = (
  overrides?: Partial<AssetPartitions>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetPartitions'} & AssetPartitions => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetPartitions');
  return {
    __typename: 'AssetPartitions',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    partitions:
      overrides && overrides.hasOwnProperty('partitions')
        ? overrides.partitions!
        : relationshipsToOmit.has('AssetBackfillTargetPartitions')
          ? ({} as AssetBackfillTargetPartitions)
          : buildAssetBackfillTargetPartitions({}, relationshipsToOmit),
  };
};

export const buildAssetPartitionsStatusCounts = (
  overrides?: Partial<AssetPartitionsStatusCounts>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetPartitionsStatusCounts'} & AssetPartitionsStatusCounts => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetPartitionsStatusCounts');
  return {
    __typename: 'AssetPartitionsStatusCounts',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    numPartitionsFailed:
      overrides && overrides.hasOwnProperty('numPartitionsFailed')
        ? overrides.numPartitionsFailed!
        : 6432,
    numPartitionsInProgress:
      overrides && overrides.hasOwnProperty('numPartitionsInProgress')
        ? overrides.numPartitionsInProgress!
        : 6637,
    numPartitionsMaterialized:
      overrides && overrides.hasOwnProperty('numPartitionsMaterialized')
        ? overrides.numPartitionsMaterialized!
        : 7556,
    numPartitionsTargeted:
      overrides && overrides.hasOwnProperty('numPartitionsTargeted')
        ? overrides.numPartitionsTargeted!
        : 5211,
  };
};

export const buildAssetRecord = (
  overrides?: Partial<AssetRecord>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetRecord'} & AssetRecord => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetRecord');
  return {
    __typename: 'AssetRecord',
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'cogo',
    key:
      overrides && overrides.hasOwnProperty('key')
        ? overrides.key!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
  };
};

export const buildAssetRecordConnection = (
  overrides?: Partial<AssetRecordConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetRecordConnection'} & AssetRecordConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetRecordConnection');
  return {
    __typename: 'AssetRecordConnection',
    assets: overrides && overrides.hasOwnProperty('assets') ? overrides.assets! : [],
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'accusator',
  };
};

export const buildAssetResultEventHistoryConnection = (
  overrides?: Partial<AssetResultEventHistoryConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetResultEventHistoryConnection'} & AssetResultEventHistoryConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetResultEventHistoryConnection');
  return {
    __typename: 'AssetResultEventHistoryConnection',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'unde',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildAssetSelection = (
  overrides?: Partial<AssetSelection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetSelection'} & AssetSelection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetSelection');
  return {
    __typename: 'AssetSelection',
    assetChecks: overrides && overrides.hasOwnProperty('assetChecks') ? overrides.assetChecks! : [],
    assetKeys: overrides && overrides.hasOwnProperty('assetKeys') ? overrides.assetKeys! : [],
    assetSelectionString:
      overrides && overrides.hasOwnProperty('assetSelectionString')
        ? overrides.assetSelectionString!
        : 'appono',
    assets: overrides && overrides.hasOwnProperty('assets') ? overrides.assets! : [],
    assetsOrError:
      overrides && overrides.hasOwnProperty('assetsOrError')
        ? overrides.assetsOrError!
        : relationshipsToOmit.has('AssetConnection')
          ? ({} as AssetConnection)
          : buildAssetConnection({}, relationshipsToOmit),
  };
};

export const buildAssetWipeSuccess = (
  overrides?: Partial<AssetWipeSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AssetWipeSuccess'} & AssetWipeSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AssetWipeSuccess');
  return {
    __typename: 'AssetWipeSuccess',
    assetPartitionRanges:
      overrides && overrides.hasOwnProperty('assetPartitionRanges')
        ? overrides.assetPartitionRanges!
        : [],
  };
};

export const buildAutoMaterializeAssetEvaluationNeedsMigrationError = (
  overrides?: Partial<AutoMaterializeAssetEvaluationNeedsMigrationError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AutoMaterializeAssetEvaluationNeedsMigrationError';
} & AutoMaterializeAssetEvaluationNeedsMigrationError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AutoMaterializeAssetEvaluationNeedsMigrationError');
  return {
    __typename: 'AutoMaterializeAssetEvaluationNeedsMigrationError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'solium',
  };
};

export const buildAutoMaterializeAssetEvaluationRecord = (
  overrides?: Partial<AutoMaterializeAssetEvaluationRecord>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AutoMaterializeAssetEvaluationRecord'} & AutoMaterializeAssetEvaluationRecord => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AutoMaterializeAssetEvaluationRecord');
  return {
    __typename: 'AutoMaterializeAssetEvaluationRecord',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    evaluationId:
      overrides && overrides.hasOwnProperty('evaluationId')
        ? overrides.evaluationId!
        : 'ea0c238c-5957-4c51-9f6c-310a78279931',
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'e9c06121-5a9d-4788-8593-198ada63c81b',
    numDiscarded:
      overrides && overrides.hasOwnProperty('numDiscarded') ? overrides.numDiscarded! : 8281,
    numRequested:
      overrides && overrides.hasOwnProperty('numRequested') ? overrides.numRequested! : 2522,
    numSkipped: overrides && overrides.hasOwnProperty('numSkipped') ? overrides.numSkipped! : 6444,
    rules: overrides && overrides.hasOwnProperty('rules') ? overrides.rules! : [],
    rulesWithRuleEvaluations:
      overrides && overrides.hasOwnProperty('rulesWithRuleEvaluations')
        ? overrides.rulesWithRuleEvaluations!
        : [],
    runIds: overrides && overrides.hasOwnProperty('runIds') ? overrides.runIds! : [],
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 0.1,
  };
};

export const buildAutoMaterializeAssetEvaluationRecords = (
  overrides?: Partial<AutoMaterializeAssetEvaluationRecords>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AutoMaterializeAssetEvaluationRecords';
} & AutoMaterializeAssetEvaluationRecords => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AutoMaterializeAssetEvaluationRecords');
  return {
    __typename: 'AutoMaterializeAssetEvaluationRecords',
    records: overrides && overrides.hasOwnProperty('records') ? overrides.records! : [],
  };
};

export const buildAutoMaterializePolicy = (
  overrides?: Partial<AutoMaterializePolicy>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AutoMaterializePolicy'} & AutoMaterializePolicy => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AutoMaterializePolicy');
  return {
    __typename: 'AutoMaterializePolicy',
    maxMaterializationsPerMinute:
      overrides && overrides.hasOwnProperty('maxMaterializationsPerMinute')
        ? overrides.maxMaterializationsPerMinute!
        : 9783,
    policyType:
      overrides && overrides.hasOwnProperty('policyType')
        ? overrides.policyType!
        : AutoMaterializePolicyType.EAGER,
    rules: overrides && overrides.hasOwnProperty('rules') ? overrides.rules! : [],
  };
};

export const buildAutoMaterializeRule = (
  overrides?: Partial<AutoMaterializeRule>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AutoMaterializeRule'} & AutoMaterializeRule => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AutoMaterializeRule');
  return {
    __typename: 'AutoMaterializeRule',
    className: overrides && overrides.hasOwnProperty('className') ? overrides.className! : 'voro',
    decisionType:
      overrides && overrides.hasOwnProperty('decisionType')
        ? overrides.decisionType!
        : AutoMaterializeDecisionType.DISCARD,
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'ver',
  };
};

export const buildAutoMaterializeRuleEvaluation = (
  overrides?: Partial<AutoMaterializeRuleEvaluation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AutoMaterializeRuleEvaluation'} & AutoMaterializeRuleEvaluation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AutoMaterializeRuleEvaluation');
  return {
    __typename: 'AutoMaterializeRuleEvaluation',
    evaluationData:
      overrides && overrides.hasOwnProperty('evaluationData')
        ? overrides.evaluationData!
        : relationshipsToOmit.has('ParentMaterializedRuleEvaluationData')
          ? ({} as ParentMaterializedRuleEvaluationData)
          : buildParentMaterializedRuleEvaluationData({}, relationshipsToOmit),
    partitionKeysOrError:
      overrides && overrides.hasOwnProperty('partitionKeysOrError')
        ? overrides.partitionKeysOrError!
        : relationshipsToOmit.has('PartitionKeys')
          ? ({} as PartitionKeys)
          : buildPartitionKeys({}, relationshipsToOmit),
  };
};

export const buildAutoMaterializeRuleWithRuleEvaluations = (
  overrides?: Partial<AutoMaterializeRuleWithRuleEvaluations>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'AutoMaterializeRuleWithRuleEvaluations';
} & AutoMaterializeRuleWithRuleEvaluations => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AutoMaterializeRuleWithRuleEvaluations');
  return {
    __typename: 'AutoMaterializeRuleWithRuleEvaluations',
    rule:
      overrides && overrides.hasOwnProperty('rule')
        ? overrides.rule!
        : relationshipsToOmit.has('AutoMaterializeRule')
          ? ({} as AutoMaterializeRule)
          : buildAutoMaterializeRule({}, relationshipsToOmit),
    ruleEvaluations:
      overrides && overrides.hasOwnProperty('ruleEvaluations') ? overrides.ruleEvaluations! : [],
  };
};

export const buildAutomationCondition = (
  overrides?: Partial<AutomationCondition>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AutomationCondition'} & AutomationCondition => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AutomationCondition');
  return {
    __typename: 'AutomationCondition',
    expandedLabel:
      overrides && overrides.hasOwnProperty('expandedLabel') ? overrides.expandedLabel! : [],
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'suasoria',
  };
};

export const buildAutomationConditionEvaluationNode = (
  overrides?: Partial<AutomationConditionEvaluationNode>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'AutomationConditionEvaluationNode'} & AutomationConditionEvaluationNode => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('AutomationConditionEvaluationNode');
  return {
    __typename: 'AutomationConditionEvaluationNode',
    childUniqueIds:
      overrides && overrides.hasOwnProperty('childUniqueIds') ? overrides.childUniqueIds! : [],
    endTimestamp:
      overrides && overrides.hasOwnProperty('endTimestamp') ? overrides.endTimestamp! : 4.5,
    entityKey:
      overrides && overrides.hasOwnProperty('entityKey')
        ? overrides.entityKey!
        : relationshipsToOmit.has('AssetCheckhandle')
          ? ({} as AssetCheckhandle)
          : buildAssetCheckhandle({}, relationshipsToOmit),
    expandedLabel:
      overrides && overrides.hasOwnProperty('expandedLabel') ? overrides.expandedLabel! : [],
    isPartitioned:
      overrides && overrides.hasOwnProperty('isPartitioned') ? overrides.isPartitioned! : true,
    numCandidates:
      overrides && overrides.hasOwnProperty('numCandidates') ? overrides.numCandidates! : 6123,
    numTrue: overrides && overrides.hasOwnProperty('numTrue') ? overrides.numTrue! : 5212,
    operatorType:
      overrides && overrides.hasOwnProperty('operatorType') ? overrides.operatorType! : 'cado',
    sinceMetadata:
      overrides && overrides.hasOwnProperty('sinceMetadata')
        ? overrides.sinceMetadata!
        : relationshipsToOmit.has('SinceConditionMetadata')
          ? ({} as SinceConditionMetadata)
          : buildSinceConditionMetadata({}, relationshipsToOmit),
    startTimestamp:
      overrides && overrides.hasOwnProperty('startTimestamp') ? overrides.startTimestamp! : 5.4,
    uniqueId:
      overrides && overrides.hasOwnProperty('uniqueId') ? overrides.uniqueId! : 'attonbitus',
    userLabel: overrides && overrides.hasOwnProperty('userLabel') ? overrides.userLabel! : 'ascit',
  };
};

export const buildBackfillNotFoundError = (
  overrides?: Partial<BackfillNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'BackfillNotFoundError'} & BackfillNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('BackfillNotFoundError');
  return {
    __typename: 'BackfillNotFoundError',
    backfillId:
      overrides && overrides.hasOwnProperty('backfillId') ? overrides.backfillId! : 'stipes',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'sto',
  };
};

export const buildBackfillPolicy = (
  overrides?: Partial<BackfillPolicy>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'BackfillPolicy'} & BackfillPolicy => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('BackfillPolicy');
  return {
    __typename: 'BackfillPolicy',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'vester',
    maxPartitionsPerRun:
      overrides && overrides.hasOwnProperty('maxPartitionsPerRun')
        ? overrides.maxPartitionsPerRun!
        : 9025,
    policyType:
      overrides && overrides.hasOwnProperty('policyType')
        ? overrides.policyType!
        : BackfillPolicyType.MULTI_RUN,
  };
};

export const buildBoolMetadataEntry = (
  overrides?: Partial<BoolMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'BoolMetadataEntry'} & BoolMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('BoolMetadataEntry');
  return {
    __typename: 'BoolMetadataEntry',
    boolValue: overrides && overrides.hasOwnProperty('boolValue') ? overrides.boolValue! : true,
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'totidem',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'quaerat',
  };
};

export const buildBulkActionsFilter = (
  overrides?: Partial<BulkActionsFilter>,
  _relationshipsToOmit: Set<string> = new Set(),
): BulkActionsFilter => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('BulkActionsFilter');
  return {
    createdAfter:
      overrides && overrides.hasOwnProperty('createdAfter') ? overrides.createdAfter! : 6.1,
    createdBefore:
      overrides && overrides.hasOwnProperty('createdBefore') ? overrides.createdBefore! : 1.5,
    selectorId:
      overrides && overrides.hasOwnProperty('selectorId') ? overrides.selectorId! : 'bestia',
    statuses: overrides && overrides.hasOwnProperty('statuses') ? overrides.statuses! : [],
  };
};

export const buildCancelBackfillSuccess = (
  overrides?: Partial<CancelBackfillSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'CancelBackfillSuccess'} & CancelBackfillSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('CancelBackfillSuccess');
  return {
    __typename: 'CancelBackfillSuccess',
    backfillId:
      overrides && overrides.hasOwnProperty('backfillId') ? overrides.backfillId! : 'patruus',
  };
};

export const buildCapturedLogs = (
  overrides?: Partial<CapturedLogs>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'CapturedLogs'} & CapturedLogs => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('CapturedLogs');
  return {
    __typename: 'CapturedLogs',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'viduo',
    logKey: overrides && overrides.hasOwnProperty('logKey') ? overrides.logKey! : [],
    stderr: overrides && overrides.hasOwnProperty('stderr') ? overrides.stderr! : 'celer',
    stdout: overrides && overrides.hasOwnProperty('stdout') ? overrides.stdout! : 'articulus',
  };
};

export const buildCapturedLogsMetadata = (
  overrides?: Partial<CapturedLogsMetadata>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'CapturedLogsMetadata'} & CapturedLogsMetadata => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('CapturedLogsMetadata');
  return {
    __typename: 'CapturedLogsMetadata',
    stderrDownloadUrl:
      overrides && overrides.hasOwnProperty('stderrDownloadUrl')
        ? overrides.stderrDownloadUrl!
        : 'caveo',
    stderrLocation:
      overrides && overrides.hasOwnProperty('stderrLocation')
        ? overrides.stderrLocation!
        : 'vulticulus',
    stdoutDownloadUrl:
      overrides && overrides.hasOwnProperty('stdoutDownloadUrl')
        ? overrides.stdoutDownloadUrl!
        : 'spoliatio',
    stdoutLocation:
      overrides && overrides.hasOwnProperty('stdoutLocation')
        ? overrides.stdoutLocation!
        : 'dolorem',
  };
};

export const buildClaimedConcurrencySlot = (
  overrides?: Partial<ClaimedConcurrencySlot>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ClaimedConcurrencySlot'} & ClaimedConcurrencySlot => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ClaimedConcurrencySlot');
  return {
    __typename: 'ClaimedConcurrencySlot',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'coadunatio',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'canonicus',
  };
};

export const buildCodeReferencesMetadataEntry = (
  overrides?: Partial<CodeReferencesMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'CodeReferencesMetadataEntry'} & CodeReferencesMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('CodeReferencesMetadataEntry');
  return {
    __typename: 'CodeReferencesMetadataEntry',
    codeReferences:
      overrides && overrides.hasOwnProperty('codeReferences') ? overrides.codeReferences! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'aestas',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'velociter',
  };
};

export const buildComponent = (
  overrides?: Partial<Component>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Component'} & Component => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Component');
  return {
    __typename: 'Component',
    attributes: overrides && overrides.hasOwnProperty('attributes') ? overrides.attributes! : 'ago',
    componentId:
      overrides && overrides.hasOwnProperty('componentId') ? overrides.componentId! : 'attollo',
    componentType:
      overrides && overrides.hasOwnProperty('componentType')
        ? overrides.componentType!
        : 'reprehenderit',
    defsStateInfo:
      overrides && overrides.hasOwnProperty('defsStateInfo')
        ? overrides.defsStateInfo!
        : relationshipsToOmit.has('DefsKeyStateInfo')
          ? ({} as DefsKeyStateInfo)
          : buildDefsKeyStateInfo({}, relationshipsToOmit),
    defsStateKey:
      overrides && overrides.hasOwnProperty('defsStateKey') ? overrides.defsStateKey! : 'defleo',
    defsStateManagementType:
      overrides && overrides.hasOwnProperty('defsStateManagementType')
        ? overrides.defsStateManagementType!
        : DefsStateManagementType.LEGACY_CODE_SERVER_SNAPSHOTS,
    isAppManaged:
      overrides && overrides.hasOwnProperty('isAppManaged') ? overrides.isAppManaged! : true,
  };
};

export const buildComponentFormSchema = (
  overrides?: Partial<ComponentFormSchema>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ComponentFormSchema'} & ComponentFormSchema => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ComponentFormSchema');
  return {
    __typename: 'ComponentFormSchema',
    dataSchema:
      overrides && overrides.hasOwnProperty('dataSchema')
        ? overrides.dataSchema!
        : JSON.stringify({}),
    uiSchema:
      overrides && overrides.hasOwnProperty('uiSchema') ? overrides.uiSchema! : JSON.stringify({}),
  };
};

export const buildComponentTypeInfo = (
  overrides?: Partial<ComponentTypeInfo>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ComponentTypeInfo'} & ComponentTypeInfo => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ComponentTypeInfo');
  return {
    __typename: 'ComponentTypeInfo',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'quibusdam',
    example: overrides && overrides.hasOwnProperty('example') ? overrides.example! : 'velit',
    formSchema:
      overrides && overrides.hasOwnProperty('formSchema')
        ? overrides.formSchema!
        : relationshipsToOmit.has('ComponentFormSchema')
          ? ({} as ComponentFormSchema)
          : buildComponentFormSchema({}, relationshipsToOmit),
    isAppManaged:
      overrides && overrides.hasOwnProperty('isAppManaged') ? overrides.isAppManaged! : false,
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'adinventitias',
    namespace: overrides && overrides.hasOwnProperty('namespace') ? overrides.namespace! : 'minima',
    owners: overrides && overrides.hasOwnProperty('owners') ? overrides.owners! : [],
    produces: overrides && overrides.hasOwnProperty('produces') ? overrides.produces! : [],
    schema:
      overrides && overrides.hasOwnProperty('schema') ? overrides.schema! : JSON.stringify({}),
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildComponentTypes = (
  overrides?: Partial<ComponentTypes>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ComponentTypes'} & ComponentTypes => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ComponentTypes');
  return {
    __typename: 'ComponentTypes',
    componentTypes:
      overrides && overrides.hasOwnProperty('componentTypes') ? overrides.componentTypes! : [],
    locationName:
      overrides && overrides.hasOwnProperty('locationName') ? overrides.locationName! : 'cursim',
  };
};

export const buildComponents = (
  overrides?: Partial<Components>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Components'} & Components => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Components');
  return {
    __typename: 'Components',
    components: overrides && overrides.hasOwnProperty('components') ? overrides.components! : [],
    locationName:
      overrides && overrides.hasOwnProperty('locationName') ? overrides.locationName! : 'viriliter',
  };
};

export const buildCompositeConfigType = (
  overrides?: Partial<CompositeConfigType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'CompositeConfigType'} & CompositeConfigType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('CompositeConfigType');
  return {
    __typename: 'CompositeConfigType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'denego',
    fields: overrides && overrides.hasOwnProperty('fields') ? overrides.fields! : [],
    isSelector: overrides && overrides.hasOwnProperty('isSelector') ? overrides.isSelector! : false,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'tutis',
    recursiveConfigTypes:
      overrides && overrides.hasOwnProperty('recursiveConfigTypes')
        ? overrides.recursiveConfigTypes!
        : [],
    typeParamKeys:
      overrides && overrides.hasOwnProperty('typeParamKeys') ? overrides.typeParamKeys! : [],
  };
};

export const buildCompositeSolidDefinition = (
  overrides?: Partial<CompositeSolidDefinition>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'CompositeSolidDefinition'} & CompositeSolidDefinition => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('CompositeSolidDefinition');
  return {
    __typename: 'CompositeSolidDefinition',
    assetNodes: overrides && overrides.hasOwnProperty('assetNodes') ? overrides.assetNodes! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'umbra',
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '3c97a103-c2ec-4490-9999-e0cba3a41b69',
    inputDefinitions:
      overrides && overrides.hasOwnProperty('inputDefinitions') ? overrides.inputDefinitions! : [],
    inputMappings:
      overrides && overrides.hasOwnProperty('inputMappings') ? overrides.inputMappings! : [],
    metadata: overrides && overrides.hasOwnProperty('metadata') ? overrides.metadata! : [],
    modes: overrides && overrides.hasOwnProperty('modes') ? overrides.modes! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'abduco',
    outputDefinitions:
      overrides && overrides.hasOwnProperty('outputDefinitions')
        ? overrides.outputDefinitions!
        : [],
    outputMappings:
      overrides && overrides.hasOwnProperty('outputMappings') ? overrides.outputMappings! : [],
    pools: overrides && overrides.hasOwnProperty('pools') ? overrides.pools! : [],
    solidHandle:
      overrides && overrides.hasOwnProperty('solidHandle')
        ? overrides.solidHandle!
        : relationshipsToOmit.has('SolidHandle')
          ? ({} as SolidHandle)
          : buildSolidHandle({}, relationshipsToOmit),
    solidHandles:
      overrides && overrides.hasOwnProperty('solidHandles') ? overrides.solidHandles! : [],
    solids: overrides && overrides.hasOwnProperty('solids') ? overrides.solids! : [],
  };
};

export const buildConcurrencyKeyInfo = (
  overrides?: Partial<ConcurrencyKeyInfo>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ConcurrencyKeyInfo'} & ConcurrencyKeyInfo => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ConcurrencyKeyInfo');
  return {
    __typename: 'ConcurrencyKeyInfo',
    activeRunIds:
      overrides && overrides.hasOwnProperty('activeRunIds') ? overrides.activeRunIds! : [],
    activeSlotCount:
      overrides && overrides.hasOwnProperty('activeSlotCount') ? overrides.activeSlotCount! : 1206,
    assignedStepCount:
      overrides && overrides.hasOwnProperty('assignedStepCount')
        ? overrides.assignedStepCount!
        : 3480,
    assignedStepRunIds:
      overrides && overrides.hasOwnProperty('assignedStepRunIds')
        ? overrides.assignedStepRunIds!
        : [],
    claimedSlots:
      overrides && overrides.hasOwnProperty('claimedSlots') ? overrides.claimedSlots! : [],
    concurrencyKey:
      overrides && overrides.hasOwnProperty('concurrencyKey') ? overrides.concurrencyKey! : 'aeger',
    limit: overrides && overrides.hasOwnProperty('limit') ? overrides.limit! : 702,
    pendingStepCount:
      overrides && overrides.hasOwnProperty('pendingStepCount') ? overrides.pendingStepCount! : 369,
    pendingStepRunIds:
      overrides && overrides.hasOwnProperty('pendingStepRunIds')
        ? overrides.pendingStepRunIds!
        : [],
    pendingSteps:
      overrides && overrides.hasOwnProperty('pendingSteps') ? overrides.pendingSteps! : [],
    slotCount: overrides && overrides.hasOwnProperty('slotCount') ? overrides.slotCount! : 455,
    usingDefaultLimit:
      overrides && overrides.hasOwnProperty('usingDefaultLimit')
        ? overrides.usingDefaultLimit!
        : true,
  };
};

export const buildConfigType = (
  overrides?: Partial<ConfigType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ConfigType'} & ConfigType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ConfigType');
  return {
    __typename: 'ConfigType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'clamo',
    isSelector: overrides && overrides.hasOwnProperty('isSelector') ? overrides.isSelector! : false,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'vinco',
    recursiveConfigTypes:
      overrides && overrides.hasOwnProperty('recursiveConfigTypes')
        ? overrides.recursiveConfigTypes!
        : [],
    typeParamKeys:
      overrides && overrides.hasOwnProperty('typeParamKeys') ? overrides.typeParamKeys! : [],
  };
};

export const buildConfigTypeField = (
  overrides?: Partial<ConfigTypeField>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ConfigTypeField'} & ConfigTypeField => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ConfigTypeField');
  return {
    __typename: 'ConfigTypeField',
    configType:
      overrides && overrides.hasOwnProperty('configType')
        ? overrides.configType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    configTypeKey:
      overrides && overrides.hasOwnProperty('configTypeKey') ? overrides.configTypeKey! : 'illo',
    defaultValueAsJson:
      overrides && overrides.hasOwnProperty('defaultValueAsJson')
        ? overrides.defaultValueAsJson!
        : 'quam',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'cupressus',
    isRequired: overrides && overrides.hasOwnProperty('isRequired') ? overrides.isRequired! : true,
    isSecret: overrides && overrides.hasOwnProperty('isSecret') ? overrides.isSecret! : false,
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'amet',
  };
};

export const buildConfigTypeNotFoundError = (
  overrides?: Partial<ConfigTypeNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ConfigTypeNotFoundError'} & ConfigTypeNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ConfigTypeNotFoundError');
  return {
    __typename: 'ConfigTypeNotFoundError',
    configTypeName:
      overrides && overrides.hasOwnProperty('configTypeName') ? overrides.configTypeName! : 'coepi',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'conculco',
    pipeline:
      overrides && overrides.hasOwnProperty('pipeline')
        ? overrides.pipeline!
        : relationshipsToOmit.has('Pipeline')
          ? ({} as Pipeline)
          : buildPipeline({}, relationshipsToOmit),
  };
};

export const buildConfiguredValue = (
  overrides?: Partial<ConfiguredValue>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ConfiguredValue'} & ConfiguredValue => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ConfiguredValue');
  return {
    __typename: 'ConfiguredValue',
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'comedo',
    type:
      overrides && overrides.hasOwnProperty('type') ? overrides.type! : ConfiguredValueType.ENV_VAR,
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : 'solutio',
  };
};

export const buildConflictingExecutionParamsError = (
  overrides?: Partial<ConflictingExecutionParamsError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ConflictingExecutionParamsError'} & ConflictingExecutionParamsError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ConflictingExecutionParamsError');
  return {
    __typename: 'ConflictingExecutionParamsError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'ulterius',
  };
};

export const buildCronFreshnessPolicy = (
  overrides?: Partial<CronFreshnessPolicy>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'CronFreshnessPolicy'} & CronFreshnessPolicy => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('CronFreshnessPolicy');
  return {
    __typename: 'CronFreshnessPolicy',
    deadlineCron:
      overrides && overrides.hasOwnProperty('deadlineCron') ? overrides.deadlineCron! : 'pariatur',
    lowerBoundDeltaSeconds:
      overrides && overrides.hasOwnProperty('lowerBoundDeltaSeconds')
        ? overrides.lowerBoundDeltaSeconds!
        : 1083,
    timezone: overrides && overrides.hasOwnProperty('timezone') ? overrides.timezone! : 'undique',
  };
};

export const buildDaemonHealth = (
  overrides?: Partial<DaemonHealth>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DaemonHealth'} & DaemonHealth => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DaemonHealth');
  return {
    __typename: 'DaemonHealth',
    allDaemonStatuses:
      overrides && overrides.hasOwnProperty('allDaemonStatuses')
        ? overrides.allDaemonStatuses!
        : [],
    daemonStatus:
      overrides && overrides.hasOwnProperty('daemonStatus')
        ? overrides.daemonStatus!
        : relationshipsToOmit.has('DaemonStatus')
          ? ({} as DaemonStatus)
          : buildDaemonStatus({}, relationshipsToOmit),
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'iste',
  };
};

export const buildDaemonStatus = (
  overrides?: Partial<DaemonStatus>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DaemonStatus'} & DaemonStatus => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DaemonStatus');
  return {
    __typename: 'DaemonStatus',
    daemonType:
      overrides && overrides.hasOwnProperty('daemonType') ? overrides.daemonType! : 'denego',
    healthy: overrides && overrides.hasOwnProperty('healthy') ? overrides.healthy! : true,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'b6501fc8-8952-4062-8598-62a5a2095b8e',
    lastHeartbeatErrors:
      overrides && overrides.hasOwnProperty('lastHeartbeatErrors')
        ? overrides.lastHeartbeatErrors!
        : [],
    lastHeartbeatTime:
      overrides && overrides.hasOwnProperty('lastHeartbeatTime')
        ? overrides.lastHeartbeatTime!
        : 8.7,
    required: overrides && overrides.hasOwnProperty('required') ? overrides.required! : false,
  };
};

export const buildDagsterLibraryVersion = (
  overrides?: Partial<DagsterLibraryVersion>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DagsterLibraryVersion'} & DagsterLibraryVersion => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DagsterLibraryVersion');
  return {
    __typename: 'DagsterLibraryVersion',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'ustilo',
    version: overrides && overrides.hasOwnProperty('version') ? overrides.version! : 'sustineo',
  };
};

export const buildDagsterType = (
  overrides?: Partial<DagsterType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DagsterType'} & DagsterType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DagsterType');
  return {
    __typename: 'DagsterType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'facere',
    displayName:
      overrides && overrides.hasOwnProperty('displayName') ? overrides.displayName! : 'cornu',
    innerTypes: overrides && overrides.hasOwnProperty('innerTypes') ? overrides.innerTypes! : [],
    inputSchemaType:
      overrides && overrides.hasOwnProperty('inputSchemaType')
        ? overrides.inputSchemaType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    isBuiltin: overrides && overrides.hasOwnProperty('isBuiltin') ? overrides.isBuiltin! : true,
    isList: overrides && overrides.hasOwnProperty('isList') ? overrides.isList! : true,
    isNothing: overrides && overrides.hasOwnProperty('isNothing') ? overrides.isNothing! : true,
    isNullable: overrides && overrides.hasOwnProperty('isNullable') ? overrides.isNullable! : true,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'fuga',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'crebro',
    outputSchemaType:
      overrides && overrides.hasOwnProperty('outputSchemaType')
        ? overrides.outputSchemaType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
  };
};

export const buildDagsterTypeNotFoundError = (
  overrides?: Partial<DagsterTypeNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DagsterTypeNotFoundError'} & DagsterTypeNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DagsterTypeNotFoundError');
  return {
    __typename: 'DagsterTypeNotFoundError',
    dagsterTypeName:
      overrides && overrides.hasOwnProperty('dagsterTypeName')
        ? overrides.dagsterTypeName!
        : 'astrum',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'cariosus',
  };
};

export const buildDefaultPartitionStatuses = (
  overrides?: Partial<DefaultPartitionStatuses>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DefaultPartitionStatuses'} & DefaultPartitionStatuses => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DefaultPartitionStatuses');
  return {
    __typename: 'DefaultPartitionStatuses',
    failedPartitions:
      overrides && overrides.hasOwnProperty('failedPartitions') ? overrides.failedPartitions! : [],
    materializedPartitions:
      overrides && overrides.hasOwnProperty('materializedPartitions')
        ? overrides.materializedPartitions!
        : [],
    materializingPartitions:
      overrides && overrides.hasOwnProperty('materializingPartitions')
        ? overrides.materializingPartitions!
        : [],
    unmaterializedPartitions:
      overrides && overrides.hasOwnProperty('unmaterializedPartitions')
        ? overrides.unmaterializedPartitions!
        : [],
  };
};

export const buildDefinitionTag = (
  overrides?: Partial<DefinitionTag>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DefinitionTag'} & DefinitionTag => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DefinitionTag');
  return {
    __typename: 'DefinitionTag',
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'vigilo',
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : 'tondeo',
  };
};

export const buildDefsKeyStateInfo = (
  overrides?: Partial<DefsKeyStateInfo>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DefsKeyStateInfo'} & DefsKeyStateInfo => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DefsKeyStateInfo');
  return {
    __typename: 'DefsKeyStateInfo',
    createTimestamp:
      overrides && overrides.hasOwnProperty('createTimestamp') ? overrides.createTimestamp! : 2,
    managementType:
      overrides && overrides.hasOwnProperty('managementType')
        ? overrides.managementType!
        : DefsStateManagementType.LEGACY_CODE_SERVER_SNAPSHOTS,
    version: overrides && overrides.hasOwnProperty('version') ? overrides.version! : 'apparatus',
  };
};

export const buildDefsStateInfo = (
  overrides?: Partial<DefsStateInfo>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DefsStateInfo'} & DefsStateInfo => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DefsStateInfo');
  return {
    __typename: 'DefsStateInfo',
    keyStateInfo:
      overrides && overrides.hasOwnProperty('keyStateInfo') ? overrides.keyStateInfo! : [],
  };
};

export const buildDefsStateInfoEntry = (
  overrides?: Partial<DefsStateInfoEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DefsStateInfoEntry'} & DefsStateInfoEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DefsStateInfoEntry');
  return {
    __typename: 'DefsStateInfoEntry',
    info:
      overrides && overrides.hasOwnProperty('info')
        ? overrides.info!
        : relationshipsToOmit.has('DefsKeyStateInfo')
          ? ({} as DefsKeyStateInfo)
          : buildDefsKeyStateInfo({}, relationshipsToOmit),
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'complectus',
  };
};

export const buildDeleteAppManagedComponentSuccess = (
  overrides?: Partial<DeleteAppManagedComponentSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DeleteAppManagedComponentSuccess'} & DeleteAppManagedComponentSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DeleteAppManagedComponentSuccess');
  return {
    __typename: 'DeleteAppManagedComponentSuccess',
    componentId:
      overrides && overrides.hasOwnProperty('componentId') ? overrides.componentId! : 'sub',
    locationName:
      overrides && overrides.hasOwnProperty('locationName') ? overrides.locationName! : 'aestas',
  };
};

export const buildDeleteDynamicPartitionsSuccess = (
  overrides?: Partial<DeleteDynamicPartitionsSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DeleteDynamicPartitionsSuccess'} & DeleteDynamicPartitionsSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DeleteDynamicPartitionsSuccess');
  return {
    __typename: 'DeleteDynamicPartitionsSuccess',
    partitionsDefName:
      overrides && overrides.hasOwnProperty('partitionsDefName')
        ? overrides.partitionsDefName!
        : 'vis',
  };
};

export const buildDeletePipelineRunSuccess = (
  overrides?: Partial<DeletePipelineRunSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DeletePipelineRunSuccess'} & DeletePipelineRunSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DeletePipelineRunSuccess');
  return {
    __typename: 'DeletePipelineRunSuccess',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'assumenda',
  };
};

export const buildDeleteRunMutation = (
  overrides?: Partial<DeleteRunMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DeleteRunMutation'} & DeleteRunMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DeleteRunMutation');
  return {
    __typename: 'DeleteRunMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('DeletePipelineRunSuccess')
          ? ({} as DeletePipelineRunSuccess)
          : buildDeletePipelineRunSuccess({}, relationshipsToOmit),
  };
};

export const buildDimensionDefinitionType = (
  overrides?: Partial<DimensionDefinitionType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DimensionDefinitionType'} & DimensionDefinitionType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DimensionDefinitionType');
  return {
    __typename: 'DimensionDefinitionType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'thymum',
    dynamicPartitionsDefinitionName:
      overrides && overrides.hasOwnProperty('dynamicPartitionsDefinitionName')
        ? overrides.dynamicPartitionsDefinitionName!
        : 'trans',
    isPrimaryDimension:
      overrides && overrides.hasOwnProperty('isPrimaryDimension')
        ? overrides.isPrimaryDimension!
        : true,
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'cotidie',
    type:
      overrides && overrides.hasOwnProperty('type')
        ? overrides.type!
        : PartitionDefinitionType.DYNAMIC,
  };
};

export const buildDimensionPartitionKeys = (
  overrides?: Partial<DimensionPartitionKeys>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DimensionPartitionKeys'} & DimensionPartitionKeys => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DimensionPartitionKeys');
  return {
    __typename: 'DimensionPartitionKeys',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'pectus',
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
    type:
      overrides && overrides.hasOwnProperty('type')
        ? overrides.type!
        : PartitionDefinitionType.DYNAMIC,
  };
};

export const buildDisplayableEvent = (
  overrides?: Partial<DisplayableEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DisplayableEvent'} & DisplayableEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DisplayableEvent');
  return {
    __typename: 'DisplayableEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'ullus',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'adflicto',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
  };
};

export const buildDryRunInstigationTick = (
  overrides?: Partial<DryRunInstigationTick>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DryRunInstigationTick'} & DryRunInstigationTick => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DryRunInstigationTick');
  return {
    __typename: 'DryRunInstigationTick',
    evaluationResult:
      overrides && overrides.hasOwnProperty('evaluationResult')
        ? overrides.evaluationResult!
        : relationshipsToOmit.has('TickEvaluation')
          ? ({} as TickEvaluation)
          : buildTickEvaluation({}, relationshipsToOmit),
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 7.6,
  };
};

export const buildDryRunInstigationTicks = (
  overrides?: Partial<DryRunInstigationTicks>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DryRunInstigationTicks'} & DryRunInstigationTicks => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DryRunInstigationTicks');
  return {
    __typename: 'DryRunInstigationTicks',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 0.8,
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildDuplicateDynamicPartitionError = (
  overrides?: Partial<DuplicateDynamicPartitionError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DuplicateDynamicPartitionError'} & DuplicateDynamicPartitionError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DuplicateDynamicPartitionError');
  return {
    __typename: 'DuplicateDynamicPartitionError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'adimpleo',
    partitionName:
      overrides && overrides.hasOwnProperty('partitionName') ? overrides.partitionName! : 'tam',
    partitionsDefName:
      overrides && overrides.hasOwnProperty('partitionsDefName')
        ? overrides.partitionsDefName!
        : 'laboriosam',
  };
};

export const buildDynamicPartitionRequest = (
  overrides?: Partial<DynamicPartitionRequest>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DynamicPartitionRequest'} & DynamicPartitionRequest => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DynamicPartitionRequest');
  return {
    __typename: 'DynamicPartitionRequest',
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
    partitionsDefName:
      overrides && overrides.hasOwnProperty('partitionsDefName')
        ? overrides.partitionsDefName!
        : 'voluptas',
    type:
      overrides && overrides.hasOwnProperty('type')
        ? overrides.type!
        : DynamicPartitionsRequestType.ADD_PARTITIONS,
  };
};

export const buildDynamicPartitionsRequestResult = (
  overrides?: Partial<DynamicPartitionsRequestResult>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'DynamicPartitionsRequestResult'} & DynamicPartitionsRequestResult => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('DynamicPartitionsRequestResult');
  return {
    __typename: 'DynamicPartitionsRequestResult',
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
    partitionsDefName:
      overrides && overrides.hasOwnProperty('partitionsDefName')
        ? overrides.partitionsDefName!
        : 'validus',
    skippedPartitionKeys:
      overrides && overrides.hasOwnProperty('skippedPartitionKeys')
        ? overrides.skippedPartitionKeys!
        : [],
    type:
      overrides && overrides.hasOwnProperty('type')
        ? overrides.type!
        : DynamicPartitionsRequestType.ADD_PARTITIONS,
  };
};

export const buildEngineEvent = (
  overrides?: Partial<EngineEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EngineEvent'} & EngineEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EngineEvent');
  return {
    __typename: 'EngineEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'vitiosus',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'alveus',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    markerEnd: overrides && overrides.hasOwnProperty('markerEnd') ? overrides.markerEnd! : 'vel',
    markerStart:
      overrides && overrides.hasOwnProperty('markerStart') ? overrides.markerStart! : 'inflammatio',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'vulariter',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'amo',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'summa',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'aestas',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'cibus',
  };
};

export const buildEnumConfigType = (
  overrides?: Partial<EnumConfigType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EnumConfigType'} & EnumConfigType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EnumConfigType');
  return {
    __typename: 'EnumConfigType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'civitas',
    givenName: overrides && overrides.hasOwnProperty('givenName') ? overrides.givenName! : 'crinis',
    isSelector: overrides && overrides.hasOwnProperty('isSelector') ? overrides.isSelector! : false,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'veritatis',
    recursiveConfigTypes:
      overrides && overrides.hasOwnProperty('recursiveConfigTypes')
        ? overrides.recursiveConfigTypes!
        : [],
    typeParamKeys:
      overrides && overrides.hasOwnProperty('typeParamKeys') ? overrides.typeParamKeys! : [],
    values: overrides && overrides.hasOwnProperty('values') ? overrides.values! : [],
  };
};

export const buildEnumConfigValue = (
  overrides?: Partial<EnumConfigValue>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EnumConfigValue'} & EnumConfigValue => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EnumConfigValue');
  return {
    __typename: 'EnumConfigValue',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'decretum',
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : 'vallum',
  };
};

export const buildEnvVarConsumer = (
  overrides?: Partial<EnvVarConsumer>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EnvVarConsumer'} & EnvVarConsumer => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EnvVarConsumer');
  return {
    __typename: 'EnvVarConsumer',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'sol',
    type:
      overrides && overrides.hasOwnProperty('type') ? overrides.type! : EnvVarConsumerType.RESOURCE,
  };
};

export const buildEnvVarWithConsumers = (
  overrides?: Partial<EnvVarWithConsumers>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EnvVarWithConsumers'} & EnvVarWithConsumers => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EnvVarWithConsumers');
  return {
    __typename: 'EnvVarWithConsumers',
    envVarConsumers:
      overrides && overrides.hasOwnProperty('envVarConsumers') ? overrides.envVarConsumers! : [],
    envVarName:
      overrides && overrides.hasOwnProperty('envVarName') ? overrides.envVarName! : 'circumvenio',
  };
};

export const buildEnvVarWithConsumersList = (
  overrides?: Partial<EnvVarWithConsumersList>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EnvVarWithConsumersList'} & EnvVarWithConsumersList => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EnvVarWithConsumersList');
  return {
    __typename: 'EnvVarWithConsumersList',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildError = (
  overrides?: Partial<Error>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Error'} & Error => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Error');
  return {
    __typename: 'Error',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'solio',
  };
};

export const buildErrorChainLink = (
  overrides?: Partial<ErrorChainLink>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ErrorChainLink'} & ErrorChainLink => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ErrorChainLink');
  return {
    __typename: 'ErrorChainLink',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    isExplicitLink:
      overrides && overrides.hasOwnProperty('isExplicitLink') ? overrides.isExplicitLink! : true,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'cena',
  };
};

export const buildErrorEvent = (
  overrides?: Partial<ErrorEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ErrorEvent'} & ErrorEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ErrorEvent');
  return {
    __typename: 'ErrorEvent',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildEvaluationStack = (
  overrides?: Partial<EvaluationStack>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EvaluationStack'} & EvaluationStack => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EvaluationStack');
  return {
    __typename: 'EvaluationStack',
    entries: overrides && overrides.hasOwnProperty('entries') ? overrides.entries! : [],
  };
};

export const buildEvaluationStackListItemEntry = (
  overrides?: Partial<EvaluationStackListItemEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EvaluationStackListItemEntry'} & EvaluationStackListItemEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EvaluationStackListItemEntry');
  return {
    __typename: 'EvaluationStackListItemEntry',
    listIndex: overrides && overrides.hasOwnProperty('listIndex') ? overrides.listIndex! : 8595,
  };
};

export const buildEvaluationStackMapKeyEntry = (
  overrides?: Partial<EvaluationStackMapKeyEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EvaluationStackMapKeyEntry'} & EvaluationStackMapKeyEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EvaluationStackMapKeyEntry');
  return {
    __typename: 'EvaluationStackMapKeyEntry',
    mapKey:
      overrides && overrides.hasOwnProperty('mapKey') ? overrides.mapKey! : JSON.stringify({}),
  };
};

export const buildEvaluationStackMapValueEntry = (
  overrides?: Partial<EvaluationStackMapValueEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EvaluationStackMapValueEntry'} & EvaluationStackMapValueEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EvaluationStackMapValueEntry');
  return {
    __typename: 'EvaluationStackMapValueEntry',
    mapKey:
      overrides && overrides.hasOwnProperty('mapKey') ? overrides.mapKey! : JSON.stringify({}),
  };
};

export const buildEvaluationStackPathEntry = (
  overrides?: Partial<EvaluationStackPathEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EvaluationStackPathEntry'} & EvaluationStackPathEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EvaluationStackPathEntry');
  return {
    __typename: 'EvaluationStackPathEntry',
    fieldName:
      overrides && overrides.hasOwnProperty('fieldName') ? overrides.fieldName! : 'adhaero',
  };
};

export const buildEventConnection = (
  overrides?: Partial<EventConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EventConnection'} & EventConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EventConnection');
  return {
    __typename: 'EventConnection',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'atrocitas',
    events: overrides && overrides.hasOwnProperty('events') ? overrides.events! : [],
    hasMore: overrides && overrides.hasOwnProperty('hasMore') ? overrides.hasMore! : true,
  };
};

export const buildEventTag = (
  overrides?: Partial<EventTag>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'EventTag'} & EventTag => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('EventTag');
  return {
    __typename: 'EventTag',
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'vehemens',
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : 'conforto',
  };
};

export const buildExecutionMetadata = (
  overrides?: Partial<ExecutionMetadata>,
  _relationshipsToOmit: Set<string> = new Set(),
): ExecutionMetadata => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionMetadata');
  return {
    parentRunId:
      overrides && overrides.hasOwnProperty('parentRunId') ? overrides.parentRunId! : 'theatrum',
    rootRunId:
      overrides && overrides.hasOwnProperty('rootRunId') ? overrides.rootRunId! : 'voluptas',
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildExecutionParams = (
  overrides?: Partial<ExecutionParams>,
  _relationshipsToOmit: Set<string> = new Set(),
): ExecutionParams => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionParams');
  return {
    executionMetadata:
      overrides && overrides.hasOwnProperty('executionMetadata')
        ? overrides.executionMetadata!
        : relationshipsToOmit.has('ExecutionMetadata')
          ? ({} as ExecutionMetadata)
          : buildExecutionMetadata({}, relationshipsToOmit),
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'supellex',
    preset: overrides && overrides.hasOwnProperty('preset') ? overrides.preset! : 'vere',
    runConfigData:
      overrides && overrides.hasOwnProperty('runConfigData')
        ? overrides.runConfigData!
        : JSON.stringify({}),
    selector:
      overrides && overrides.hasOwnProperty('selector')
        ? overrides.selector!
        : relationshipsToOmit.has('JobOrPipelineSelector')
          ? ({} as JobOrPipelineSelector)
          : buildJobOrPipelineSelector({}, relationshipsToOmit),
    stepKeys: overrides && overrides.hasOwnProperty('stepKeys') ? overrides.stepKeys! : [],
  };
};

export const buildExecutionPlan = (
  overrides?: Partial<ExecutionPlan>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionPlan'} & ExecutionPlan => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionPlan');
  return {
    __typename: 'ExecutionPlan',
    artifactsPersisted:
      overrides && overrides.hasOwnProperty('artifactsPersisted')
        ? overrides.artifactsPersisted!
        : true,
    assetCheckKeys:
      overrides && overrides.hasOwnProperty('assetCheckKeys') ? overrides.assetCheckKeys! : [],
    assetKeys: overrides && overrides.hasOwnProperty('assetKeys') ? overrides.assetKeys! : [],
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection') ? overrides.assetSelection! : [],
    steps: overrides && overrides.hasOwnProperty('steps') ? overrides.steps! : [],
  };
};

export const buildExecutionStep = (
  overrides?: Partial<ExecutionStep>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStep'} & ExecutionStep => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStep');
  return {
    __typename: 'ExecutionStep',
    inputs: overrides && overrides.hasOwnProperty('inputs') ? overrides.inputs! : [],
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'harum',
    kind: overrides && overrides.hasOwnProperty('kind') ? overrides.kind! : StepKind.COMPUTE,
    metadata: overrides && overrides.hasOwnProperty('metadata') ? overrides.metadata! : [],
    outputs: overrides && overrides.hasOwnProperty('outputs') ? overrides.outputs! : [],
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'allatus',
  };
};

export const buildExecutionStepFailureEvent = (
  overrides?: Partial<ExecutionStepFailureEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepFailureEvent'} & ExecutionStepFailureEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepFailureEvent');
  return {
    __typename: 'ExecutionStepFailureEvent',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    errorSource:
      overrides && overrides.hasOwnProperty('errorSource')
        ? overrides.errorSource!
        : ErrorSource.FRAMEWORK_ERROR,
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    failureMetadata:
      overrides && overrides.hasOwnProperty('failureMetadata')
        ? overrides.failureMetadata!
        : relationshipsToOmit.has('FailureMetadata')
          ? ({} as FailureMetadata)
          : buildFailureMetadata({}, relationshipsToOmit),
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'suadeo',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'vigor',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'solum',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'deprecator',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'vulgus',
  };
};

export const buildExecutionStepInput = (
  overrides?: Partial<ExecutionStepInput>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepInput'} & ExecutionStepInput => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepInput');
  return {
    __typename: 'ExecutionStepInput',
    dependsOn: overrides && overrides.hasOwnProperty('dependsOn') ? overrides.dependsOn! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'spectaculum',
  };
};

export const buildExecutionStepInputEvent = (
  overrides?: Partial<ExecutionStepInputEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepInputEvent'} & ExecutionStepInputEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepInputEvent');
  return {
    __typename: 'ExecutionStepInputEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    inputName:
      overrides && overrides.hasOwnProperty('inputName') ? overrides.inputName! : 'adsuesco',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'caries',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'acceptus',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'pax',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'apostolus',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'terminatio',
    typeCheck:
      overrides && overrides.hasOwnProperty('typeCheck')
        ? overrides.typeCheck!
        : relationshipsToOmit.has('TypeCheck')
          ? ({} as TypeCheck)
          : buildTypeCheck({}, relationshipsToOmit),
  };
};

export const buildExecutionStepOutput = (
  overrides?: Partial<ExecutionStepOutput>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepOutput'} & ExecutionStepOutput => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepOutput');
  return {
    __typename: 'ExecutionStepOutput',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'valeo',
  };
};

export const buildExecutionStepOutputEvent = (
  overrides?: Partial<ExecutionStepOutputEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepOutputEvent'} & ExecutionStepOutputEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepOutputEvent');
  return {
    __typename: 'ExecutionStepOutputEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'tot',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'adipisci',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'summa',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    outputName:
      overrides && overrides.hasOwnProperty('outputName') ? overrides.outputName! : 'pauci',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'xiphias',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'angulus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'barba',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'dedico',
    typeCheck:
      overrides && overrides.hasOwnProperty('typeCheck')
        ? overrides.typeCheck!
        : relationshipsToOmit.has('TypeCheck')
          ? ({} as TypeCheck)
          : buildTypeCheck({}, relationshipsToOmit),
  };
};

export const buildExecutionStepRestartEvent = (
  overrides?: Partial<ExecutionStepRestartEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepRestartEvent'} & ExecutionStepRestartEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepRestartEvent');
  return {
    __typename: 'ExecutionStepRestartEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'possimus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'cognomen',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'depono',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'summopere',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'creo',
  };
};

export const buildExecutionStepResumedEvent = (
  overrides?: Partial<ExecutionStepResumedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepResumedEvent'} & ExecutionStepResumedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepResumedEvent');
  return {
    __typename: 'ExecutionStepResumedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    markerEnd: overrides && overrides.hasOwnProperty('markerEnd') ? overrides.markerEnd! : 'usitas',
    markerStart:
      overrides && overrides.hasOwnProperty('markerStart') ? overrides.markerStart! : 'comitatus',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'adhaero',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'rerum',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'calco',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'crinis',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'decens',
  };
};

export const buildExecutionStepSkippedEvent = (
  overrides?: Partial<ExecutionStepSkippedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepSkippedEvent'} & ExecutionStepSkippedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepSkippedEvent');
  return {
    __typename: 'ExecutionStepSkippedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'pectus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'consequuntur',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'depulso',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'unde',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'verbum',
  };
};

export const buildExecutionStepStartEvent = (
  overrides?: Partial<ExecutionStepStartEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepStartEvent'} & ExecutionStepStartEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepStartEvent');
  return {
    __typename: 'ExecutionStepStartEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'consequuntur',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'clamo',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'accusamus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'temptatio',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'utpote',
  };
};

export const buildExecutionStepSuccessEvent = (
  overrides?: Partial<ExecutionStepSuccessEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepSuccessEvent'} & ExecutionStepSuccessEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepSuccessEvent');
  return {
    __typename: 'ExecutionStepSuccessEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'curia',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'bellum',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'cattus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'quia',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'condico',
  };
};

export const buildExecutionStepSuspendedEvent = (
  overrides?: Partial<ExecutionStepSuspendedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepSuspendedEvent'} & ExecutionStepSuspendedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepSuspendedEvent');
  return {
    __typename: 'ExecutionStepSuspendedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    markerEnd:
      overrides && overrides.hasOwnProperty('markerEnd') ? overrides.markerEnd! : 'coerceo',
    markerStart:
      overrides && overrides.hasOwnProperty('markerStart') ? overrides.markerStart! : 'sufficio',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'id',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'sub',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'tactus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'circumvenio',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'turpis',
  };
};

export const buildExecutionStepUpForRetryEvent = (
  overrides?: Partial<ExecutionStepUpForRetryEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExecutionStepUpForRetryEvent'} & ExecutionStepUpForRetryEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionStepUpForRetryEvent');
  return {
    __typename: 'ExecutionStepUpForRetryEvent',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'turbo',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'votum',
    secondsToWait:
      overrides && overrides.hasOwnProperty('secondsToWait') ? overrides.secondsToWait! : 9.4,
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'clamo',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'ancilla',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'conqueror',
  };
};

export const buildExecutionTag = (
  overrides?: Partial<ExecutionTag>,
  _relationshipsToOmit: Set<string> = new Set(),
): ExecutionTag => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExecutionTag');
  return {
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'cinis',
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : 'thymum',
  };
};

export const buildExpectationResult = (
  overrides?: Partial<ExpectationResult>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExpectationResult'} & ExpectationResult => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExpectationResult');
  return {
    __typename: 'ExpectationResult',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'decipio',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'curto',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    success: overrides && overrides.hasOwnProperty('success') ? overrides.success! : false,
  };
};

export const buildExternalRunHandle = (
  overrides?: Partial<ExternalRunHandle>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExternalRunHandle'} & ExternalRunHandle => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExternalRunHandle');
  return {
    __typename: 'ExternalRunHandle',
    engine: overrides && overrides.hasOwnProperty('engine') ? overrides.engine! : 'reiciendis',
    externalId:
      overrides && overrides.hasOwnProperty('externalId') ? overrides.externalId! : 'omnis',
    url: overrides && overrides.hasOwnProperty('url') ? overrides.url! : 'cohaero',
  };
};

export const buildExternalRunLaunchedEvent = (
  overrides?: Partial<ExternalRunLaunchedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExternalRunLaunchedEvent'} & ExternalRunLaunchedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExternalRunLaunchedEvent');
  return {
    __typename: 'ExternalRunLaunchedEvent',
    assetKeys: overrides && overrides.hasOwnProperty('assetKeys') ? overrides.assetKeys! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'copia',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    handle:
      overrides && overrides.hasOwnProperty('handle')
        ? overrides.handle!
        : relationshipsToOmit.has('ExternalRunHandle')
          ? ({} as ExternalRunHandle)
          : buildExternalRunHandle({}, relationshipsToOmit),
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'totus',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'combibo',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'stipes',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'arca',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'angustus',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'velociter',
  };
};

export const buildExternalRunResultFetchedEvent = (
  overrides?: Partial<ExternalRunResultFetchedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ExternalRunResultFetchedEvent'} & ExternalRunResultFetchedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ExternalRunResultFetchedEvent');
  return {
    __typename: 'ExternalRunResultFetchedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    handle:
      overrides && overrides.hasOwnProperty('handle')
        ? overrides.handle!
        : relationshipsToOmit.has('ExternalRunHandle')
          ? ({} as ExternalRunHandle)
          : buildExternalRunHandle({}, relationshipsToOmit),
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'traho',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'vergo',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'vallum',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'tenuis',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'qui',
  };
};

export const buildFailedToMaterializeEvent = (
  overrides?: Partial<FailedToMaterializeEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'FailedToMaterializeEvent'} & FailedToMaterializeEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('FailedToMaterializeEvent');
  return {
    __typename: 'FailedToMaterializeEvent',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'carbo',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'cattus',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    materializationFailureReason:
      overrides && overrides.hasOwnProperty('materializationFailureReason')
        ? overrides.materializationFailureReason!
        : AssetMaterializationFailureReason.FAILED_TO_MATERIALIZE,
    materializationFailureType:
      overrides && overrides.hasOwnProperty('materializationFailureType')
        ? overrides.materializationFailureType!
        : AssetMaterializationFailureType.FAILED,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'sordeo',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    partition: overrides && overrides.hasOwnProperty('partition') ? overrides.partition! : 'vomito',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'curvo',
    runOrError:
      overrides && overrides.hasOwnProperty('runOrError')
        ? overrides.runOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'cometes',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'cribro',
    stepStats:
      overrides && overrides.hasOwnProperty('stepStats')
        ? overrides.stepStats!
        : relationshipsToOmit.has('RunStepStats')
          ? ({} as RunStepStats)
          : buildRunStepStats({}, relationshipsToOmit),
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'centum',
  };
};

export const buildFailureMetadata = (
  overrides?: Partial<FailureMetadata>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'FailureMetadata'} & FailureMetadata => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('FailureMetadata');
  return {
    __typename: 'FailureMetadata',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'considero',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'incidunt',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
  };
};

export const buildFeatureFlag = (
  overrides?: Partial<FeatureFlag>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'FeatureFlag'} & FeatureFlag => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('FeatureFlag');
  return {
    __typename: 'FeatureFlag',
    enabled: overrides && overrides.hasOwnProperty('enabled') ? overrides.enabled! : true,
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'vesper',
  };
};

export const buildFieldNotDefinedConfigError = (
  overrides?: Partial<FieldNotDefinedConfigError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'FieldNotDefinedConfigError'} & FieldNotDefinedConfigError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('FieldNotDefinedConfigError');
  return {
    __typename: 'FieldNotDefinedConfigError',
    fieldName: overrides && overrides.hasOwnProperty('fieldName') ? overrides.fieldName! : 'cavus',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'canonicus',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : [],
    reason:
      overrides && overrides.hasOwnProperty('reason')
        ? overrides.reason!
        : EvaluationErrorReason.FIELDS_NOT_DEFINED,
    stack:
      overrides && overrides.hasOwnProperty('stack')
        ? overrides.stack!
        : relationshipsToOmit.has('EvaluationStack')
          ? ({} as EvaluationStack)
          : buildEvaluationStack({}, relationshipsToOmit),
  };
};

export const buildFieldsNotDefinedConfigError = (
  overrides?: Partial<FieldsNotDefinedConfigError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'FieldsNotDefinedConfigError'} & FieldsNotDefinedConfigError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('FieldsNotDefinedConfigError');
  return {
    __typename: 'FieldsNotDefinedConfigError',
    fieldNames: overrides && overrides.hasOwnProperty('fieldNames') ? overrides.fieldNames! : [],
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'carmen',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : [],
    reason:
      overrides && overrides.hasOwnProperty('reason')
        ? overrides.reason!
        : EvaluationErrorReason.FIELDS_NOT_DEFINED,
    stack:
      overrides && overrides.hasOwnProperty('stack')
        ? overrides.stack!
        : relationshipsToOmit.has('EvaluationStack')
          ? ({} as EvaluationStack)
          : buildEvaluationStack({}, relationshipsToOmit),
  };
};

export const buildFloatMetadataEntry = (
  overrides?: Partial<FloatMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'FloatMetadataEntry'} & FloatMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('FloatMetadataEntry');
  return {
    __typename: 'FloatMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'damno',
    floatRepr: overrides && overrides.hasOwnProperty('floatRepr') ? overrides.floatRepr! : 'iste',
    floatValue: overrides && overrides.hasOwnProperty('floatValue') ? overrides.floatValue! : 5.7,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'avaritia',
  };
};

export const buildFreshnessPolicy = (
  overrides?: Partial<FreshnessPolicy>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'FreshnessPolicy'} & FreshnessPolicy => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('FreshnessPolicy');
  return {
    __typename: 'FreshnessPolicy',
    cronSchedule:
      overrides && overrides.hasOwnProperty('cronSchedule') ? overrides.cronSchedule! : 'admoneo',
    cronScheduleTimezone:
      overrides && overrides.hasOwnProperty('cronScheduleTimezone')
        ? overrides.cronScheduleTimezone!
        : 'videlicet',
    lastEvaluationTimestamp:
      overrides && overrides.hasOwnProperty('lastEvaluationTimestamp')
        ? overrides.lastEvaluationTimestamp!
        : 'arx',
    maximumLagMinutes:
      overrides && overrides.hasOwnProperty('maximumLagMinutes')
        ? overrides.maximumLagMinutes!
        : 6.2,
  };
};

export const buildFreshnessStatusInfo = (
  overrides?: Partial<FreshnessStatusInfo>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'FreshnessStatusInfo'} & FreshnessStatusInfo => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('FreshnessStatusInfo');
  return {
    __typename: 'FreshnessStatusInfo',
    freshnessStatus:
      overrides && overrides.hasOwnProperty('freshnessStatus')
        ? overrides.freshnessStatus!
        : AssetHealthStatus.DEGRADED,
    freshnessStatusMetadata:
      overrides && overrides.hasOwnProperty('freshnessStatusMetadata')
        ? overrides.freshnessStatusMetadata!
        : relationshipsToOmit.has('AssetHealthFreshnessMeta')
          ? ({} as AssetHealthFreshnessMeta)
          : buildAssetHealthFreshnessMeta({}, relationshipsToOmit),
  };
};

export const buildGraph = (
  overrides?: Partial<Graph>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Graph'} & Graph => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Graph');
  return {
    __typename: 'Graph',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'alo',
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '106dc1d4-77a6-4d9c-86f1-538ecde9a778',
    modes: overrides && overrides.hasOwnProperty('modes') ? overrides.modes! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'repellat',
    solidHandle:
      overrides && overrides.hasOwnProperty('solidHandle')
        ? overrides.solidHandle!
        : relationshipsToOmit.has('SolidHandle')
          ? ({} as SolidHandle)
          : buildSolidHandle({}, relationshipsToOmit),
    solidHandles:
      overrides && overrides.hasOwnProperty('solidHandles') ? overrides.solidHandles! : [],
    solids: overrides && overrides.hasOwnProperty('solids') ? overrides.solids! : [],
  };
};

export const buildGraphNotFoundError = (
  overrides?: Partial<GraphNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'GraphNotFoundError'} & GraphNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('GraphNotFoundError');
  return {
    __typename: 'GraphNotFoundError',
    graphName:
      overrides && overrides.hasOwnProperty('graphName') ? overrides.graphName! : 'decerno',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'corrupti',
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'dolorem',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName') ? overrides.repositoryName! : 'adhuc',
  };
};

export const buildGraphSelector = (
  overrides?: Partial<GraphSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): GraphSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('GraphSelector');
  return {
    graphName: overrides && overrides.hasOwnProperty('graphName') ? overrides.graphName! : 'alias',
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'cohibeo',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'abutor',
  };
};

export const buildHandledOutputEvent = (
  overrides?: Partial<HandledOutputEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'HandledOutputEvent'} & HandledOutputEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('HandledOutputEvent');
  return {
    __typename: 'HandledOutputEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'theologus',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'deduco',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    managerKey:
      overrides && overrides.hasOwnProperty('managerKey') ? overrides.managerKey! : 'adhaero',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'pecco',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    outputName:
      overrides && overrides.hasOwnProperty('outputName') ? overrides.outputName! : 'tonsor',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'accedo',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'termes',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'quam',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'congregatio',
  };
};

export const buildHealthChangedEvent = (
  overrides?: Partial<HealthChangedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'HealthChangedEvent'} & HealthChangedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('HealthChangedEvent');
  return {
    __typename: 'HealthChangedEvent',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'curatio',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'ante',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'caelestis',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    partition:
      overrides && overrides.hasOwnProperty('partition') ? overrides.partition! : 'crudelis',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'uredo',
    runOrError:
      overrides && overrides.hasOwnProperty('runOrError')
        ? overrides.runOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'territo',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'patrocinor',
    stepStats:
      overrides && overrides.hasOwnProperty('stepStats')
        ? overrides.stepStats!
        : relationshipsToOmit.has('RunStepStats')
          ? ({} as RunStepStats)
          : buildRunStepStats({}, relationshipsToOmit),
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'arx',
  };
};

export const buildHookCompletedEvent = (
  overrides?: Partial<HookCompletedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'HookCompletedEvent'} & HookCompletedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('HookCompletedEvent');
  return {
    __typename: 'HookCompletedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'alo',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'damno',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'capitulus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'denuo',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'cruentus',
  };
};

export const buildHookErroredEvent = (
  overrides?: Partial<HookErroredEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'HookErroredEvent'} & HookErroredEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('HookErroredEvent');
  return {
    __typename: 'HookErroredEvent',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'dolore',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'cunabula',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'capillus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'tempora',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'trans',
  };
};

export const buildHookSkippedEvent = (
  overrides?: Partial<HookSkippedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'HookSkippedEvent'} & HookSkippedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('HookSkippedEvent');
  return {
    __typename: 'HookSkippedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'peccatus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'iure',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'at',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'addo',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'adeptio',
  };
};

export const buildIPipelineSnapshot = (
  overrides?: Partial<IPipelineSnapshot>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'IPipelineSnapshot'} & IPipelineSnapshot => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('IPipelineSnapshot');
  return {
    __typename: 'IPipelineSnapshot',
    dagsterTypeOrError:
      overrides && overrides.hasOwnProperty('dagsterTypeOrError')
        ? overrides.dagsterTypeOrError!
        : relationshipsToOmit.has('DagsterTypeNotFoundError')
          ? ({} as DagsterTypeNotFoundError)
          : buildDagsterTypeNotFoundError({}, relationshipsToOmit),
    dagsterTypes:
      overrides && overrides.hasOwnProperty('dagsterTypes') ? overrides.dagsterTypes! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'aveho',
    graphName:
      overrides && overrides.hasOwnProperty('graphName') ? overrides.graphName! : 'ademptio',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    modes: overrides && overrides.hasOwnProperty('modes') ? overrides.modes! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'textus',
    owners: overrides && overrides.hasOwnProperty('owners') ? overrides.owners! : [],
    parentSnapshotId:
      overrides && overrides.hasOwnProperty('parentSnapshotId')
        ? overrides.parentSnapshotId!
        : 'officiis',
    pipelineSnapshotId:
      overrides && overrides.hasOwnProperty('pipelineSnapshotId')
        ? overrides.pipelineSnapshotId!
        : 'tui',
    runs: overrides && overrides.hasOwnProperty('runs') ? overrides.runs! : [],
    schedules: overrides && overrides.hasOwnProperty('schedules') ? overrides.schedules! : [],
    sensors: overrides && overrides.hasOwnProperty('sensors') ? overrides.sensors! : [],
    solidHandle:
      overrides && overrides.hasOwnProperty('solidHandle')
        ? overrides.solidHandle!
        : relationshipsToOmit.has('SolidHandle')
          ? ({} as SolidHandle)
          : buildSolidHandle({}, relationshipsToOmit),
    solidHandles:
      overrides && overrides.hasOwnProperty('solidHandles') ? overrides.solidHandles! : [],
    solids: overrides && overrides.hasOwnProperty('solids') ? overrides.solids! : [],
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildISolidDefinition = (
  overrides?: Partial<ISolidDefinition>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ISolidDefinition'} & ISolidDefinition => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ISolidDefinition');
  return {
    __typename: 'ISolidDefinition',
    assetNodes: overrides && overrides.hasOwnProperty('assetNodes') ? overrides.assetNodes! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'praesentium',
    inputDefinitions:
      overrides && overrides.hasOwnProperty('inputDefinitions') ? overrides.inputDefinitions! : [],
    metadata: overrides && overrides.hasOwnProperty('metadata') ? overrides.metadata! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'creptio',
    outputDefinitions:
      overrides && overrides.hasOwnProperty('outputDefinitions')
        ? overrides.outputDefinitions!
        : [],
    pools: overrides && overrides.hasOwnProperty('pools') ? overrides.pools! : [],
  };
};

export const buildInput = (
  overrides?: Partial<Input>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Input'} & Input => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Input');
  return {
    __typename: 'Input',
    definition:
      overrides && overrides.hasOwnProperty('definition')
        ? overrides.definition!
        : relationshipsToOmit.has('InputDefinition')
          ? ({} as InputDefinition)
          : buildInputDefinition({}, relationshipsToOmit),
    dependsOn: overrides && overrides.hasOwnProperty('dependsOn') ? overrides.dependsOn! : [],
    isDynamicCollect:
      overrides && overrides.hasOwnProperty('isDynamicCollect')
        ? overrides.isDynamicCollect!
        : false,
    solid:
      overrides && overrides.hasOwnProperty('solid')
        ? overrides.solid!
        : relationshipsToOmit.has('Solid')
          ? ({} as Solid)
          : buildSolid({}, relationshipsToOmit),
  };
};

export const buildInputDefinition = (
  overrides?: Partial<InputDefinition>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InputDefinition'} & InputDefinition => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InputDefinition');
  return {
    __typename: 'InputDefinition',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'debilito',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'via',
    type:
      overrides && overrides.hasOwnProperty('type')
        ? overrides.type!
        : (relationshipsToOmit.has('ListDagsterType')
            ? ({} as ListDagsterType)
            : buildListDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableDagsterType')
            ? ({} as NullableDagsterType)
            : buildNullableDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularDagsterType')
            ? ({} as RegularDagsterType)
            : buildRegularDagsterType({}, relationshipsToOmit)),
  };
};

export const buildInputMapping = (
  overrides?: Partial<InputMapping>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InputMapping'} & InputMapping => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InputMapping');
  return {
    __typename: 'InputMapping',
    definition:
      overrides && overrides.hasOwnProperty('definition')
        ? overrides.definition!
        : relationshipsToOmit.has('InputDefinition')
          ? ({} as InputDefinition)
          : buildInputDefinition({}, relationshipsToOmit),
    mappedInput:
      overrides && overrides.hasOwnProperty('mappedInput')
        ? overrides.mappedInput!
        : relationshipsToOmit.has('Input')
          ? ({} as Input)
          : buildInput({}, relationshipsToOmit),
  };
};

export const buildInstance = (
  overrides?: Partial<Instance>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Instance'} & Instance => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Instance');
  return {
    __typename: 'Instance',
    autoMaterializePaused:
      overrides && overrides.hasOwnProperty('autoMaterializePaused')
        ? overrides.autoMaterializePaused!
        : true,
    concurrencyLimit:
      overrides && overrides.hasOwnProperty('concurrencyLimit')
        ? overrides.concurrencyLimit!
        : relationshipsToOmit.has('ConcurrencyKeyInfo')
          ? ({} as ConcurrencyKeyInfo)
          : buildConcurrencyKeyInfo({}, relationshipsToOmit),
    concurrencyLimits:
      overrides && overrides.hasOwnProperty('concurrencyLimits')
        ? overrides.concurrencyLimits!
        : [],
    daemonHealth:
      overrides && overrides.hasOwnProperty('daemonHealth')
        ? overrides.daemonHealth!
        : relationshipsToOmit.has('DaemonHealth')
          ? ({} as DaemonHealth)
          : buildDaemonHealth({}, relationshipsToOmit),
    executablePath:
      overrides && overrides.hasOwnProperty('executablePath')
        ? overrides.executablePath!
        : 'quibusdam',
    freshnessEvaluationEnabled:
      overrides && overrides.hasOwnProperty('freshnessEvaluationEnabled')
        ? overrides.freshnessEvaluationEnabled!
        : true,
    hasInfo: overrides && overrides.hasOwnProperty('hasInfo') ? overrides.hasInfo! : true,
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'denego',
    info: overrides && overrides.hasOwnProperty('info') ? overrides.info! : 'numquam',
    maxConcurrencyLimitValue:
      overrides && overrides.hasOwnProperty('maxConcurrencyLimitValue')
        ? overrides.maxConcurrencyLimitValue!
        : 8999,
    minConcurrencyLimitValue:
      overrides && overrides.hasOwnProperty('minConcurrencyLimitValue')
        ? overrides.minConcurrencyLimitValue!
        : 4538,
    poolConfig:
      overrides && overrides.hasOwnProperty('poolConfig')
        ? overrides.poolConfig!
        : relationshipsToOmit.has('PoolConfig')
          ? ({} as PoolConfig)
          : buildPoolConfig({}, relationshipsToOmit),
    runLauncher:
      overrides && overrides.hasOwnProperty('runLauncher')
        ? overrides.runLauncher!
        : relationshipsToOmit.has('RunLauncher')
          ? ({} as RunLauncher)
          : buildRunLauncher({}, relationshipsToOmit),
    runQueueConfig:
      overrides && overrides.hasOwnProperty('runQueueConfig')
        ? overrides.runQueueConfig!
        : relationshipsToOmit.has('RunQueueConfig')
          ? ({} as RunQueueConfig)
          : buildRunQueueConfig({}, relationshipsToOmit),
    runQueuingSupported:
      overrides && overrides.hasOwnProperty('runQueuingSupported')
        ? overrides.runQueuingSupported!
        : true,
    supportsConcurrencyLimits:
      overrides && overrides.hasOwnProperty('supportsConcurrencyLimits')
        ? overrides.supportsConcurrencyLimits!
        : false,
    useAutoMaterializeSensors:
      overrides && overrides.hasOwnProperty('useAutoMaterializeSensors')
        ? overrides.useAutoMaterializeSensors!
        : false,
  };
};

export const buildInstigationEvent = (
  overrides?: Partial<InstigationEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InstigationEvent'} & InstigationEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InstigationEvent');
  return {
    __typename: 'InstigationEvent',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'culpo',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'aestas',
  };
};

export const buildInstigationEventConnection = (
  overrides?: Partial<InstigationEventConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InstigationEventConnection'} & InstigationEventConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InstigationEventConnection');
  return {
    __typename: 'InstigationEventConnection',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'ratione',
    events: overrides && overrides.hasOwnProperty('events') ? overrides.events! : [],
    hasMore: overrides && overrides.hasOwnProperty('hasMore') ? overrides.hasMore! : true,
  };
};

export const buildInstigationSelector = (
  overrides?: Partial<InstigationSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): InstigationSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InstigationSelector');
  return {
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'careo',
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'infit',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'tantum',
  };
};

export const buildInstigationState = (
  overrides?: Partial<InstigationState>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InstigationState'} & InstigationState => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InstigationState');
  return {
    __typename: 'InstigationState',
    hasStartPermission:
      overrides && overrides.hasOwnProperty('hasStartPermission')
        ? overrides.hasStartPermission!
        : false,
    hasStopPermission:
      overrides && overrides.hasOwnProperty('hasStopPermission')
        ? overrides.hasStopPermission!
        : false,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'c92fbcf2-6e56-4315-bbba-6640929e6c38',
    instigationType:
      overrides && overrides.hasOwnProperty('instigationType')
        ? overrides.instigationType!
        : InstigationType.AUTO_MATERIALIZE,
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'degusto',
    nextTick:
      overrides && overrides.hasOwnProperty('nextTick')
        ? overrides.nextTick!
        : relationshipsToOmit.has('DryRunInstigationTick')
          ? ({} as DryRunInstigationTick)
          : buildDryRunInstigationTick({}, relationshipsToOmit),
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'ipsam',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName') ? overrides.repositoryName! : 'vetus',
    repositoryOrigin:
      overrides && overrides.hasOwnProperty('repositoryOrigin')
        ? overrides.repositoryOrigin!
        : relationshipsToOmit.has('RepositoryOrigin')
          ? ({} as RepositoryOrigin)
          : buildRepositoryOrigin({}, relationshipsToOmit),
    runningCount:
      overrides && overrides.hasOwnProperty('runningCount') ? overrides.runningCount! : 6523,
    runs: overrides && overrides.hasOwnProperty('runs') ? overrides.runs! : [],
    runsCount: overrides && overrides.hasOwnProperty('runsCount') ? overrides.runsCount! : 6663,
    selectorId:
      overrides && overrides.hasOwnProperty('selectorId') ? overrides.selectorId! : 'timor',
    status:
      overrides && overrides.hasOwnProperty('status')
        ? overrides.status!
        : InstigationStatus.RUNNING,
    tick:
      overrides && overrides.hasOwnProperty('tick')
        ? overrides.tick!
        : relationshipsToOmit.has('InstigationTick')
          ? ({} as InstigationTick)
          : buildInstigationTick({}, relationshipsToOmit),
    ticks: overrides && overrides.hasOwnProperty('ticks') ? overrides.ticks! : [],
    typeSpecificData:
      overrides && overrides.hasOwnProperty('typeSpecificData')
        ? overrides.typeSpecificData!
        : relationshipsToOmit.has('ScheduleData')
          ? ({} as ScheduleData)
          : buildScheduleData({}, relationshipsToOmit),
  };
};

export const buildInstigationStateNotFoundError = (
  overrides?: Partial<InstigationStateNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InstigationStateNotFoundError'} & InstigationStateNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InstigationStateNotFoundError');
  return {
    __typename: 'InstigationStateNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'suffragium',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'quis',
  };
};

export const buildInstigationStates = (
  overrides?: Partial<InstigationStates>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InstigationStates'} & InstigationStates => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InstigationStates');
  return {
    __typename: 'InstigationStates',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildInstigationTick = (
  overrides?: Partial<InstigationTick>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InstigationTick'} & InstigationTick => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InstigationTick');
  return {
    __typename: 'InstigationTick',
    autoMaterializeAssetEvaluationId:
      overrides && overrides.hasOwnProperty('autoMaterializeAssetEvaluationId')
        ? overrides.autoMaterializeAssetEvaluationId!
        : '8e912785-b8f0-4cb7-98b2-84e8d6d5c4b4',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'celer',
    dynamicPartitionsRequestResults:
      overrides && overrides.hasOwnProperty('dynamicPartitionsRequestResults')
        ? overrides.dynamicPartitionsRequestResults!
        : [],
    endTimestamp:
      overrides && overrides.hasOwnProperty('endTimestamp') ? overrides.endTimestamp! : 8.9,
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'cb0e249b-8ccb-4f47-837c-b5f502ab0f6d',
    instigationType:
      overrides && overrides.hasOwnProperty('instigationType')
        ? overrides.instigationType!
        : InstigationType.AUTO_MATERIALIZE,
    logEvents:
      overrides && overrides.hasOwnProperty('logEvents')
        ? overrides.logEvents!
        : relationshipsToOmit.has('InstigationEventConnection')
          ? ({} as InstigationEventConnection)
          : buildInstigationEventConnection({}, relationshipsToOmit),
    logKey: overrides && overrides.hasOwnProperty('logKey') ? overrides.logKey! : [],
    originRunIds:
      overrides && overrides.hasOwnProperty('originRunIds') ? overrides.originRunIds! : [],
    requestedAssetKeys:
      overrides && overrides.hasOwnProperty('requestedAssetKeys')
        ? overrides.requestedAssetKeys!
        : [],
    requestedAssetMaterializationCount:
      overrides && overrides.hasOwnProperty('requestedAssetMaterializationCount')
        ? overrides.requestedAssetMaterializationCount!
        : 412,
    requestedJobRunCount:
      overrides && overrides.hasOwnProperty('requestedJobRunCount')
        ? overrides.requestedJobRunCount!
        : 1259,
    requestedMaterializationsForAssets:
      overrides && overrides.hasOwnProperty('requestedMaterializationsForAssets')
        ? overrides.requestedMaterializationsForAssets!
        : [],
    requestedRunsForJobs:
      overrides && overrides.hasOwnProperty('requestedRunsForJobs')
        ? overrides.requestedRunsForJobs!
        : [],
    runIds: overrides && overrides.hasOwnProperty('runIds') ? overrides.runIds! : [],
    runKeys: overrides && overrides.hasOwnProperty('runKeys') ? overrides.runKeys! : [],
    runs: overrides && overrides.hasOwnProperty('runs') ? overrides.runs! : [],
    skipReason:
      overrides && overrides.hasOwnProperty('skipReason') ? overrides.skipReason! : 'tametsi',
    status:
      overrides && overrides.hasOwnProperty('status')
        ? overrides.status!
        : InstigationTickStatus.FAILURE,
    tickId:
      overrides && overrides.hasOwnProperty('tickId')
        ? overrides.tickId!
        : '74f48da8-f010-4548-b130-e3399a100e81',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 6.1,
  };
};

export const buildIntMetadataEntry = (
  overrides?: Partial<IntMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'IntMetadataEntry'} & IntMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('IntMetadataEntry');
  return {
    __typename: 'IntMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'advenio',
    intRepr: overrides && overrides.hasOwnProperty('intRepr') ? overrides.intRepr! : 'tenax',
    intValue: overrides && overrides.hasOwnProperty('intValue') ? overrides.intValue! : 9039,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'color',
  };
};

export const buildInvalidOutputError = (
  overrides?: Partial<InvalidOutputError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InvalidOutputError'} & InvalidOutputError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InvalidOutputError');
  return {
    __typename: 'InvalidOutputError',
    invalidOutputName:
      overrides && overrides.hasOwnProperty('invalidOutputName')
        ? overrides.invalidOutputName!
        : 'conturbo',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'damnatio',
  };
};

export const buildInvalidPipelineRunsFilterError = (
  overrides?: Partial<InvalidPipelineRunsFilterError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InvalidPipelineRunsFilterError'} & InvalidPipelineRunsFilterError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InvalidPipelineRunsFilterError');
  return {
    __typename: 'InvalidPipelineRunsFilterError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'quo',
  };
};

export const buildInvalidStepError = (
  overrides?: Partial<InvalidStepError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InvalidStepError'} & InvalidStepError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InvalidStepError');
  return {
    __typename: 'InvalidStepError',
    invalidStepKey:
      overrides && overrides.hasOwnProperty('invalidStepKey')
        ? overrides.invalidStepKey!
        : 'vulgaris',
  };
};

export const buildInvalidSubsetError = (
  overrides?: Partial<InvalidSubsetError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'InvalidSubsetError'} & InvalidSubsetError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('InvalidSubsetError');
  return {
    __typename: 'InvalidSubsetError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'vado',
    pipeline:
      overrides && overrides.hasOwnProperty('pipeline')
        ? overrides.pipeline!
        : relationshipsToOmit.has('Pipeline')
          ? ({} as Pipeline)
          : buildPipeline({}, relationshipsToOmit),
  };
};

export const buildJob = (
  overrides?: Partial<Job>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Job'} & Job => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Job');
  return {
    __typename: 'Job',
    automationCondition:
      overrides && overrides.hasOwnProperty('automationCondition')
        ? overrides.automationCondition!
        : relationshipsToOmit.has('AutomationCondition')
          ? ({} as AutomationCondition)
          : buildAutomationCondition({}, relationshipsToOmit),
    dagsterTypeOrError:
      overrides && overrides.hasOwnProperty('dagsterTypeOrError')
        ? overrides.dagsterTypeOrError!
        : relationshipsToOmit.has('DagsterTypeNotFoundError')
          ? ({} as DagsterTypeNotFoundError)
          : buildDagsterTypeNotFoundError({}, relationshipsToOmit),
    dagsterTypes:
      overrides && overrides.hasOwnProperty('dagsterTypes') ? overrides.dagsterTypes! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'eius',
    externalJobSource:
      overrides && overrides.hasOwnProperty('externalJobSource')
        ? overrides.externalJobSource!
        : 'conculco',
    graphName: overrides && overrides.hasOwnProperty('graphName') ? overrides.graphName! : 'velum',
    hasLaunchExecutionPermission:
      overrides && overrides.hasOwnProperty('hasLaunchExecutionPermission')
        ? overrides.hasLaunchExecutionPermission!
        : true,
    hasLaunchReexecutionPermission:
      overrides && overrides.hasOwnProperty('hasLaunchReexecutionPermission')
        ? overrides.hasLaunchReexecutionPermission!
        : true,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'ecd03b0b-3407-4d0d-a82b-295634b1ecb3',
    isAssetJob: overrides && overrides.hasOwnProperty('isAssetJob') ? overrides.isAssetJob! : false,
    isJob: overrides && overrides.hasOwnProperty('isJob') ? overrides.isJob! : true,
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    modes: overrides && overrides.hasOwnProperty('modes') ? overrides.modes! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'valens',
    nodeNames: overrides && overrides.hasOwnProperty('nodeNames') ? overrides.nodeNames! : [],
    owners: overrides && overrides.hasOwnProperty('owners') ? overrides.owners! : [],
    parentSnapshotId:
      overrides && overrides.hasOwnProperty('parentSnapshotId')
        ? overrides.parentSnapshotId!
        : 'spectaculum',
    partition:
      overrides && overrides.hasOwnProperty('partition')
        ? overrides.partition!
        : relationshipsToOmit.has('PartitionTagsAndConfig')
          ? ({} as PartitionTagsAndConfig)
          : buildPartitionTagsAndConfig({}, relationshipsToOmit),
    partitionKeysOrError:
      overrides && overrides.hasOwnProperty('partitionKeysOrError')
        ? overrides.partitionKeysOrError!
        : relationshipsToOmit.has('PartitionKeys')
          ? ({} as PartitionKeys)
          : buildPartitionKeys({}, relationshipsToOmit),
    pipelineSnapshotId:
      overrides && overrides.hasOwnProperty('pipelineSnapshotId')
        ? overrides.pipelineSnapshotId!
        : 'tamisium',
    presets: overrides && overrides.hasOwnProperty('presets') ? overrides.presets! : [],
    repository:
      overrides && overrides.hasOwnProperty('repository')
        ? overrides.repository!
        : relationshipsToOmit.has('Repository')
          ? ({} as Repository)
          : buildRepository({}, relationshipsToOmit),
    runTags: overrides && overrides.hasOwnProperty('runTags') ? overrides.runTags! : [],
    runs: overrides && overrides.hasOwnProperty('runs') ? overrides.runs! : [],
    schedules: overrides && overrides.hasOwnProperty('schedules') ? overrides.schedules! : [],
    sensors: overrides && overrides.hasOwnProperty('sensors') ? overrides.sensors! : [],
    solidHandle:
      overrides && overrides.hasOwnProperty('solidHandle')
        ? overrides.solidHandle!
        : relationshipsToOmit.has('SolidHandle')
          ? ({} as SolidHandle)
          : buildSolidHandle({}, relationshipsToOmit),
    solidHandles:
      overrides && overrides.hasOwnProperty('solidHandles') ? overrides.solidHandles! : [],
    solids: overrides && overrides.hasOwnProperty('solids') ? overrides.solids! : [],
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildJobMetadataEntry = (
  overrides?: Partial<JobMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'JobMetadataEntry'} & JobMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('JobMetadataEntry');
  return {
    __typename: 'JobMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'taceo',
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'triduana',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'admoneo',
    locationName:
      overrides && overrides.hasOwnProperty('locationName') ? overrides.locationName! : 'repellat',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'appositus',
  };
};

export const buildJobOrPipelineSelector = (
  overrides?: Partial<JobOrPipelineSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): JobOrPipelineSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('JobOrPipelineSelector');
  return {
    assetCheckSelection:
      overrides && overrides.hasOwnProperty('assetCheckSelection')
        ? overrides.assetCheckSelection!
        : [],
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection') ? overrides.assetSelection! : [],
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'annus',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'acies',
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'vaco',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'avarus',
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
  };
};

export const buildJobWithOps = (
  overrides?: Partial<JobWithOps>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'JobWithOps'} & JobWithOps => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('JobWithOps');
  return {
    __typename: 'JobWithOps',
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'currus',
    opHandleIDs: overrides && overrides.hasOwnProperty('opHandleIDs') ? overrides.opHandleIDs! : [],
  };
};

export const buildJsonMetadataEntry = (
  overrides?: Partial<JsonMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'JsonMetadataEntry'} & JsonMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('JsonMetadataEntry');
  return {
    __typename: 'JsonMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'thymum',
    jsonString:
      overrides && overrides.hasOwnProperty('jsonString') ? overrides.jsonString! : 'crur',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'fugit',
  };
};

export const buildLaunchBackfillMutation = (
  overrides?: Partial<LaunchBackfillMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LaunchBackfillMutation'} & LaunchBackfillMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LaunchBackfillMutation');
  return {
    __typename: 'LaunchBackfillMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('ConflictingExecutionParamsError')
          ? ({} as ConflictingExecutionParamsError)
          : buildConflictingExecutionParamsError({}, relationshipsToOmit),
  };
};

export const buildLaunchBackfillParams = (
  overrides?: Partial<LaunchBackfillParams>,
  _relationshipsToOmit: Set<string> = new Set(),
): LaunchBackfillParams => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LaunchBackfillParams');
  return {
    allPartitions:
      overrides && overrides.hasOwnProperty('allPartitions') ? overrides.allPartitions! : false,
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection') ? overrides.assetSelection! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'solus',
    forceSynchronousSubmission:
      overrides && overrides.hasOwnProperty('forceSynchronousSubmission')
        ? overrides.forceSynchronousSubmission!
        : true,
    fromFailure:
      overrides && overrides.hasOwnProperty('fromFailure') ? overrides.fromFailure! : true,
    includeMissingUpstream:
      overrides && overrides.hasOwnProperty('includeMissingUpstream')
        ? overrides.includeMissingUpstream!
        : true,
    partitionNames:
      overrides && overrides.hasOwnProperty('partitionNames') ? overrides.partitionNames! : [],
    partitionsByAssets:
      overrides && overrides.hasOwnProperty('partitionsByAssets')
        ? overrides.partitionsByAssets!
        : [],
    reexecutionSteps:
      overrides && overrides.hasOwnProperty('reexecutionSteps') ? overrides.reexecutionSteps! : [],
    runConfigData:
      overrides && overrides.hasOwnProperty('runConfigData')
        ? overrides.runConfigData!
        : JSON.stringify({}),
    selector:
      overrides && overrides.hasOwnProperty('selector')
        ? overrides.selector!
        : relationshipsToOmit.has('PartitionSetSelector')
          ? ({} as PartitionSetSelector)
          : buildPartitionSetSelector({}, relationshipsToOmit),
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    title: overrides && overrides.hasOwnProperty('title') ? overrides.title! : 'stabilis',
  };
};

export const buildLaunchBackfillSuccess = (
  overrides?: Partial<LaunchBackfillSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LaunchBackfillSuccess'} & LaunchBackfillSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LaunchBackfillSuccess');
  return {
    __typename: 'LaunchBackfillSuccess',
    backfillId:
      overrides && overrides.hasOwnProperty('backfillId') ? overrides.backfillId! : 'acceptus',
    launchedRunIds:
      overrides && overrides.hasOwnProperty('launchedRunIds') ? overrides.launchedRunIds! : [],
  };
};

export const buildLaunchMultipleRunsMutation = (
  overrides?: Partial<LaunchMultipleRunsMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LaunchMultipleRunsMutation'} & LaunchMultipleRunsMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LaunchMultipleRunsMutation');
  return {
    __typename: 'LaunchMultipleRunsMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('LaunchMultipleRunsResult')
          ? ({} as LaunchMultipleRunsResult)
          : buildLaunchMultipleRunsResult({}, relationshipsToOmit),
  };
};

export const buildLaunchMultipleRunsResult = (
  overrides?: Partial<LaunchMultipleRunsResult>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LaunchMultipleRunsResult'} & LaunchMultipleRunsResult => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LaunchMultipleRunsResult');
  return {
    __typename: 'LaunchMultipleRunsResult',
    launchMultipleRunsResult:
      overrides && overrides.hasOwnProperty('launchMultipleRunsResult')
        ? overrides.launchMultipleRunsResult!
        : [],
  };
};

export const buildLaunchPipelineRunSuccess = (
  overrides?: Partial<LaunchPipelineRunSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LaunchPipelineRunSuccess'} & LaunchPipelineRunSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LaunchPipelineRunSuccess');
  return {
    __typename: 'LaunchPipelineRunSuccess',
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
  };
};

export const buildLaunchRunMutation = (
  overrides?: Partial<LaunchRunMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LaunchRunMutation'} & LaunchRunMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LaunchRunMutation');
  return {
    __typename: 'LaunchRunMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('ConflictingExecutionParamsError')
          ? ({} as ConflictingExecutionParamsError)
          : buildConflictingExecutionParamsError({}, relationshipsToOmit),
  };
};

export const buildLaunchRunReexecutionMutation = (
  overrides?: Partial<LaunchRunReexecutionMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LaunchRunReexecutionMutation'} & LaunchRunReexecutionMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LaunchRunReexecutionMutation');
  return {
    __typename: 'LaunchRunReexecutionMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('ConflictingExecutionParamsError')
          ? ({} as ConflictingExecutionParamsError)
          : buildConflictingExecutionParamsError({}, relationshipsToOmit),
  };
};

export const buildLaunchRunSuccess = (
  overrides?: Partial<LaunchRunSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LaunchRunSuccess'} & LaunchRunSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LaunchRunSuccess');
  return {
    __typename: 'LaunchRunSuccess',
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
  };
};

export const buildListDagsterType = (
  overrides?: Partial<ListDagsterType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ListDagsterType'} & ListDagsterType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ListDagsterType');
  return {
    __typename: 'ListDagsterType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'cernuus',
    displayName:
      overrides && overrides.hasOwnProperty('displayName') ? overrides.displayName! : 'stabilis',
    innerTypes: overrides && overrides.hasOwnProperty('innerTypes') ? overrides.innerTypes! : [],
    inputSchemaType:
      overrides && overrides.hasOwnProperty('inputSchemaType')
        ? overrides.inputSchemaType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    isBuiltin: overrides && overrides.hasOwnProperty('isBuiltin') ? overrides.isBuiltin! : true,
    isList: overrides && overrides.hasOwnProperty('isList') ? overrides.isList! : true,
    isNothing: overrides && overrides.hasOwnProperty('isNothing') ? overrides.isNothing! : true,
    isNullable: overrides && overrides.hasOwnProperty('isNullable') ? overrides.isNullable! : false,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'vado',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'nobis',
    ofType:
      overrides && overrides.hasOwnProperty('ofType')
        ? overrides.ofType!
        : (relationshipsToOmit.has('ListDagsterType')
            ? ({} as ListDagsterType)
            : buildListDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableDagsterType')
            ? ({} as NullableDagsterType)
            : buildNullableDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularDagsterType')
            ? ({} as RegularDagsterType)
            : buildRegularDagsterType({}, relationshipsToOmit)),
    outputSchemaType:
      overrides && overrides.hasOwnProperty('outputSchemaType')
        ? overrides.outputSchemaType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
  };
};

export const buildLoadedInputEvent = (
  overrides?: Partial<LoadedInputEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LoadedInputEvent'} & LoadedInputEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LoadedInputEvent');
  return {
    __typename: 'LoadedInputEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'sum',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    inputName:
      overrides && overrides.hasOwnProperty('inputName') ? overrides.inputName! : 'animadverto',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'tego',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    managerKey:
      overrides && overrides.hasOwnProperty('managerKey') ? overrides.managerKey! : 'adimpleo',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'velut',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'supellex',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'cruentus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'curvo',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'canonicus',
    upstreamOutputName:
      overrides && overrides.hasOwnProperty('upstreamOutputName')
        ? overrides.upstreamOutputName!
        : 'fuga',
    upstreamStepKey:
      overrides && overrides.hasOwnProperty('upstreamStepKey')
        ? overrides.upstreamStepKey!
        : 'utroque',
  };
};

export const buildLocalFileCodeReference = (
  overrides?: Partial<LocalFileCodeReference>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LocalFileCodeReference'} & LocalFileCodeReference => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LocalFileCodeReference');
  return {
    __typename: 'LocalFileCodeReference',
    filePath: overrides && overrides.hasOwnProperty('filePath') ? overrides.filePath! : 'acies',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'vorago',
    lineNumber: overrides && overrides.hasOwnProperty('lineNumber') ? overrides.lineNumber! : 1573,
  };
};

export const buildLocationStateChangeEvent = (
  overrides?: Partial<LocationStateChangeEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LocationStateChangeEvent'} & LocationStateChangeEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LocationStateChangeEvent');
  return {
    __typename: 'LocationStateChangeEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : LocationStateChangeEventType.LOCATION_DISCONNECTED,
    locationName:
      overrides && overrides.hasOwnProperty('locationName') ? overrides.locationName! : 'caelestis',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'umbra',
    serverId: overrides && overrides.hasOwnProperty('serverId') ? overrides.serverId! : 'aureus',
  };
};

export const buildLocationStateChangeSubscription = (
  overrides?: Partial<LocationStateChangeSubscription>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LocationStateChangeSubscription'} & LocationStateChangeSubscription => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LocationStateChangeSubscription');
  return {
    __typename: 'LocationStateChangeSubscription',
    event:
      overrides && overrides.hasOwnProperty('event')
        ? overrides.event!
        : relationshipsToOmit.has('LocationStateChangeEvent')
          ? ({} as LocationStateChangeEvent)
          : buildLocationStateChangeEvent({}, relationshipsToOmit),
  };
};

export const buildLogMessageEvent = (
  overrides?: Partial<LogMessageEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LogMessageEvent'} & LogMessageEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LogMessageEvent');
  return {
    __typename: 'LogMessageEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'curtus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'utpote',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'confido',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'maiores',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'vomica',
  };
};

export const buildLogRetrievalShellCommand = (
  overrides?: Partial<LogRetrievalShellCommand>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LogRetrievalShellCommand'} & LogRetrievalShellCommand => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LogRetrievalShellCommand');
  return {
    __typename: 'LogRetrievalShellCommand',
    stderr: overrides && overrides.hasOwnProperty('stderr') ? overrides.stderr! : 'autem',
    stdout: overrides && overrides.hasOwnProperty('stdout') ? overrides.stdout! : 'tunc',
  };
};

export const buildLogTelemetrySuccess = (
  overrides?: Partial<LogTelemetrySuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LogTelemetrySuccess'} & LogTelemetrySuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LogTelemetrySuccess');
  return {
    __typename: 'LogTelemetrySuccess',
    action: overrides && overrides.hasOwnProperty('action') ? overrides.action! : 'tenuis',
  };
};

export const buildLogger = (
  overrides?: Partial<Logger>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Logger'} & Logger => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Logger');
  return {
    __typename: 'Logger',
    configField:
      overrides && overrides.hasOwnProperty('configField')
        ? overrides.configField!
        : relationshipsToOmit.has('ConfigTypeField')
          ? ({} as ConfigTypeField)
          : buildConfigTypeField({}, relationshipsToOmit),
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'eveniet',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'despecto',
  };
};

export const buildLogsCapturedEvent = (
  overrides?: Partial<LogsCapturedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'LogsCapturedEvent'} & LogsCapturedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('LogsCapturedEvent');
  return {
    __typename: 'LogsCapturedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    externalStderrUrl:
      overrides && overrides.hasOwnProperty('externalStderrUrl')
        ? overrides.externalStderrUrl!
        : 'avaritia',
    externalStdoutUrl:
      overrides && overrides.hasOwnProperty('externalStdoutUrl')
        ? overrides.externalStdoutUrl!
        : 'abbas',
    externalUrl:
      overrides && overrides.hasOwnProperty('externalUrl') ? overrides.externalUrl! : 'cruentus',
    fileKey: overrides && overrides.hasOwnProperty('fileKey') ? overrides.fileKey! : 'quis',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    logKey: overrides && overrides.hasOwnProperty('logKey') ? overrides.logKey! : 'qui',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'conspergo',
    pid: overrides && overrides.hasOwnProperty('pid') ? overrides.pid! : 7623,
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'bos',
    shellCmd:
      overrides && overrides.hasOwnProperty('shellCmd')
        ? overrides.shellCmd!
        : relationshipsToOmit.has('LogRetrievalShellCommand')
          ? ({} as LogRetrievalShellCommand)
          : buildLogRetrievalShellCommand({}, relationshipsToOmit),
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'tepesco',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'commodi',
    stepKeys: overrides && overrides.hasOwnProperty('stepKeys') ? overrides.stepKeys! : [],
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'quos',
  };
};

export const buildMapConfigType = (
  overrides?: Partial<MapConfigType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MapConfigType'} & MapConfigType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MapConfigType');
  return {
    __typename: 'MapConfigType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'circumvenio',
    isSelector: overrides && overrides.hasOwnProperty('isSelector') ? overrides.isSelector! : true,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'testimonium',
    keyLabelName:
      overrides && overrides.hasOwnProperty('keyLabelName') ? overrides.keyLabelName! : 'civitas',
    keyType:
      overrides && overrides.hasOwnProperty('keyType')
        ? overrides.keyType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    recursiveConfigTypes:
      overrides && overrides.hasOwnProperty('recursiveConfigTypes')
        ? overrides.recursiveConfigTypes!
        : [],
    typeParamKeys:
      overrides && overrides.hasOwnProperty('typeParamKeys') ? overrides.typeParamKeys! : [],
    valueType:
      overrides && overrides.hasOwnProperty('valueType')
        ? overrides.valueType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
  };
};

export const buildMarkdownMetadataEntry = (
  overrides?: Partial<MarkdownMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MarkdownMetadataEntry'} & MarkdownMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MarkdownMetadataEntry');
  return {
    __typename: 'MarkdownMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'creo',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'sono',
    mdStr: overrides && overrides.hasOwnProperty('mdStr') ? overrides.mdStr! : 'commemoro',
  };
};

export const buildMarkerEvent = (
  overrides?: Partial<MarkerEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MarkerEvent'} & MarkerEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MarkerEvent');
  return {
    __typename: 'MarkerEvent',
    markerEnd: overrides && overrides.hasOwnProperty('markerEnd') ? overrides.markerEnd! : 'turba',
    markerStart:
      overrides && overrides.hasOwnProperty('markerStart') ? overrides.markerStart! : 'volup',
  };
};

export const buildMarshalledInput = (
  overrides?: Partial<MarshalledInput>,
  _relationshipsToOmit: Set<string> = new Set(),
): MarshalledInput => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MarshalledInput');
  return {
    inputName: overrides && overrides.hasOwnProperty('inputName') ? overrides.inputName! : 'stips',
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'sono',
  };
};

export const buildMarshalledOutput = (
  overrides?: Partial<MarshalledOutput>,
  _relationshipsToOmit: Set<string> = new Set(),
): MarshalledOutput => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MarshalledOutput');
  return {
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'ancilla',
    outputName:
      overrides && overrides.hasOwnProperty('outputName') ? overrides.outputName! : 'adstringo',
  };
};

export const buildMaterializationEvent = (
  overrides?: Partial<MaterializationEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MaterializationEvent'} & MaterializationEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MaterializationEvent');
  return {
    __typename: 'MaterializationEvent',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    assetLineage:
      overrides && overrides.hasOwnProperty('assetLineage') ? overrides.assetLineage! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'adfectus',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'temperantia',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'arcus',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    partition:
      overrides && overrides.hasOwnProperty('partition') ? overrides.partition! : 'cupiditas',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'cunctatio',
    runOrError:
      overrides && overrides.hasOwnProperty('runOrError')
        ? overrides.runOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'trans',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'arca',
    stepStats:
      overrides && overrides.hasOwnProperty('stepStats')
        ? overrides.stepStats!
        : relationshipsToOmit.has('RunStepStats')
          ? ({} as RunStepStats)
          : buildRunStepStats({}, relationshipsToOmit),
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'pectus',
  };
};

export const buildMaterializationUpstreamDataVersion = (
  overrides?: Partial<MaterializationUpstreamDataVersion>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MaterializationUpstreamDataVersion'} & MaterializationUpstreamDataVersion => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MaterializationUpstreamDataVersion');
  return {
    __typename: 'MaterializationUpstreamDataVersion',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    downstreamAssetKey:
      overrides && overrides.hasOwnProperty('downstreamAssetKey')
        ? overrides.downstreamAssetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'voluptatibus',
  };
};

export const buildMaterializedPartitionRangeStatuses2D = (
  overrides?: Partial<MaterializedPartitionRangeStatuses2D>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MaterializedPartitionRangeStatuses2D'} & MaterializedPartitionRangeStatuses2D => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MaterializedPartitionRangeStatuses2D');
  return {
    __typename: 'MaterializedPartitionRangeStatuses2D',
    primaryDimEndKey:
      overrides && overrides.hasOwnProperty('primaryDimEndKey')
        ? overrides.primaryDimEndKey!
        : 'admoneo',
    primaryDimEndTime:
      overrides && overrides.hasOwnProperty('primaryDimEndTime')
        ? overrides.primaryDimEndTime!
        : 5.8,
    primaryDimStartKey:
      overrides && overrides.hasOwnProperty('primaryDimStartKey')
        ? overrides.primaryDimStartKey!
        : 'celer',
    primaryDimStartTime:
      overrides && overrides.hasOwnProperty('primaryDimStartTime')
        ? overrides.primaryDimStartTime!
        : 3.2,
    secondaryDim:
      overrides && overrides.hasOwnProperty('secondaryDim')
        ? overrides.secondaryDim!
        : relationshipsToOmit.has('DefaultPartitionStatuses')
          ? ({} as DefaultPartitionStatuses)
          : buildDefaultPartitionStatuses({}, relationshipsToOmit),
  };
};

export const buildMessageEvent = (
  overrides?: Partial<MessageEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MessageEvent'} & MessageEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MessageEvent');
  return {
    __typename: 'MessageEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'vis',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'bestia',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'vulgo',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'cariosus',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'nostrum',
  };
};

export const buildMetadataEntry = (
  overrides?: Partial<MetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MetadataEntry'} & MetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MetadataEntry');
  return {
    __typename: 'MetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description')
        ? overrides.description!
        : 'perspiciatis',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'absens',
  };
};

export const buildMetadataItemDefinition = (
  overrides?: Partial<MetadataItemDefinition>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MetadataItemDefinition'} & MetadataItemDefinition => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MetadataItemDefinition');
  return {
    __typename: 'MetadataItemDefinition',
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'constans',
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : 'aegrotatio',
  };
};

export const buildMissingFieldConfigError = (
  overrides?: Partial<MissingFieldConfigError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MissingFieldConfigError'} & MissingFieldConfigError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MissingFieldConfigError');
  return {
    __typename: 'MissingFieldConfigError',
    field:
      overrides && overrides.hasOwnProperty('field')
        ? overrides.field!
        : relationshipsToOmit.has('ConfigTypeField')
          ? ({} as ConfigTypeField)
          : buildConfigTypeField({}, relationshipsToOmit),
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'corrumpo',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : [],
    reason:
      overrides && overrides.hasOwnProperty('reason')
        ? overrides.reason!
        : EvaluationErrorReason.FIELDS_NOT_DEFINED,
    stack:
      overrides && overrides.hasOwnProperty('stack')
        ? overrides.stack!
        : relationshipsToOmit.has('EvaluationStack')
          ? ({} as EvaluationStack)
          : buildEvaluationStack({}, relationshipsToOmit),
  };
};

export const buildMissingFieldsConfigError = (
  overrides?: Partial<MissingFieldsConfigError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MissingFieldsConfigError'} & MissingFieldsConfigError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MissingFieldsConfigError');
  return {
    __typename: 'MissingFieldsConfigError',
    fields: overrides && overrides.hasOwnProperty('fields') ? overrides.fields! : [],
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'vorago',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : [],
    reason:
      overrides && overrides.hasOwnProperty('reason')
        ? overrides.reason!
        : EvaluationErrorReason.FIELDS_NOT_DEFINED,
    stack:
      overrides && overrides.hasOwnProperty('stack')
        ? overrides.stack!
        : relationshipsToOmit.has('EvaluationStack')
          ? ({} as EvaluationStack)
          : buildEvaluationStack({}, relationshipsToOmit),
  };
};

export const buildMissingRunIdErrorEvent = (
  overrides?: Partial<MissingRunIdErrorEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MissingRunIdErrorEvent'} & MissingRunIdErrorEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MissingRunIdErrorEvent');
  return {
    __typename: 'MissingRunIdErrorEvent',
    invalidRunId:
      overrides && overrides.hasOwnProperty('invalidRunId') ? overrides.invalidRunId! : 'cinis',
  };
};

export const buildMode = (
  overrides?: Partial<Mode>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Mode'} & Mode => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Mode');
  return {
    __typename: 'Mode',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'terminatio',
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'ater',
    loggers: overrides && overrides.hasOwnProperty('loggers') ? overrides.loggers! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'caste',
    resources: overrides && overrides.hasOwnProperty('resources') ? overrides.resources! : [],
  };
};

export const buildModeNotFoundError = (
  overrides?: Partial<ModeNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ModeNotFoundError'} & ModeNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ModeNotFoundError');
  return {
    __typename: 'ModeNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'bibo',
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'aspernatur',
  };
};

export const buildMultiPartitionStatuses = (
  overrides?: Partial<MultiPartitionStatuses>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'MultiPartitionStatuses'} & MultiPartitionStatuses => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('MultiPartitionStatuses');
  return {
    __typename: 'MultiPartitionStatuses',
    primaryDimensionName:
      overrides && overrides.hasOwnProperty('primaryDimensionName')
        ? overrides.primaryDimensionName!
        : 'contabesco',
    ranges: overrides && overrides.hasOwnProperty('ranges') ? overrides.ranges! : [],
  };
};

export const buildMutation = (
  overrides?: Partial<Mutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Mutation'} & Mutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Mutation');
  return {
    __typename: 'Mutation',
    addDynamicPartition:
      overrides && overrides.hasOwnProperty('addDynamicPartition')
        ? overrides.addDynamicPartition!
        : relationshipsToOmit.has('AddDynamicPartitionSuccess')
          ? ({} as AddDynamicPartitionSuccess)
          : buildAddDynamicPartitionSuccess({}, relationshipsToOmit),
    cancelPartitionBackfill:
      overrides && overrides.hasOwnProperty('cancelPartitionBackfill')
        ? overrides.cancelPartitionBackfill!
        : relationshipsToOmit.has('CancelBackfillSuccess')
          ? ({} as CancelBackfillSuccess)
          : buildCancelBackfillSuccess({}, relationshipsToOmit),
    deleteAppManagedComponent:
      overrides && overrides.hasOwnProperty('deleteAppManagedComponent')
        ? overrides.deleteAppManagedComponent!
        : relationshipsToOmit.has('DeleteAppManagedComponentSuccess')
          ? ({} as DeleteAppManagedComponentSuccess)
          : buildDeleteAppManagedComponentSuccess({}, relationshipsToOmit),
    deleteConcurrencyLimit:
      overrides && overrides.hasOwnProperty('deleteConcurrencyLimit')
        ? overrides.deleteConcurrencyLimit!
        : false,
    deleteDynamicPartitions:
      overrides && overrides.hasOwnProperty('deleteDynamicPartitions')
        ? overrides.deleteDynamicPartitions!
        : relationshipsToOmit.has('DeleteDynamicPartitionsSuccess')
          ? ({} as DeleteDynamicPartitionsSuccess)
          : buildDeleteDynamicPartitionsSuccess({}, relationshipsToOmit),
    deletePipelineRun:
      overrides && overrides.hasOwnProperty('deletePipelineRun')
        ? overrides.deletePipelineRun!
        : relationshipsToOmit.has('DeletePipelineRunSuccess')
          ? ({} as DeletePipelineRunSuccess)
          : buildDeletePipelineRunSuccess({}, relationshipsToOmit),
    deleteRun:
      overrides && overrides.hasOwnProperty('deleteRun')
        ? overrides.deleteRun!
        : relationshipsToOmit.has('DeletePipelineRunSuccess')
          ? ({} as DeletePipelineRunSuccess)
          : buildDeletePipelineRunSuccess({}, relationshipsToOmit),
    freeConcurrencySlots:
      overrides && overrides.hasOwnProperty('freeConcurrencySlots')
        ? overrides.freeConcurrencySlots!
        : false,
    freeConcurrencySlotsForRun:
      overrides && overrides.hasOwnProperty('freeConcurrencySlotsForRun')
        ? overrides.freeConcurrencySlotsForRun!
        : false,
    launchMultipleRuns:
      overrides && overrides.hasOwnProperty('launchMultipleRuns')
        ? overrides.launchMultipleRuns!
        : relationshipsToOmit.has('LaunchMultipleRunsResult')
          ? ({} as LaunchMultipleRunsResult)
          : buildLaunchMultipleRunsResult({}, relationshipsToOmit),
    launchPartitionBackfill:
      overrides && overrides.hasOwnProperty('launchPartitionBackfill')
        ? overrides.launchPartitionBackfill!
        : relationshipsToOmit.has('ConflictingExecutionParamsError')
          ? ({} as ConflictingExecutionParamsError)
          : buildConflictingExecutionParamsError({}, relationshipsToOmit),
    launchPipelineExecution:
      overrides && overrides.hasOwnProperty('launchPipelineExecution')
        ? overrides.launchPipelineExecution!
        : relationshipsToOmit.has('ConflictingExecutionParamsError')
          ? ({} as ConflictingExecutionParamsError)
          : buildConflictingExecutionParamsError({}, relationshipsToOmit),
    launchPipelineReexecution:
      overrides && overrides.hasOwnProperty('launchPipelineReexecution')
        ? overrides.launchPipelineReexecution!
        : relationshipsToOmit.has('ConflictingExecutionParamsError')
          ? ({} as ConflictingExecutionParamsError)
          : buildConflictingExecutionParamsError({}, relationshipsToOmit),
    launchRun:
      overrides && overrides.hasOwnProperty('launchRun')
        ? overrides.launchRun!
        : relationshipsToOmit.has('ConflictingExecutionParamsError')
          ? ({} as ConflictingExecutionParamsError)
          : buildConflictingExecutionParamsError({}, relationshipsToOmit),
    launchRunReexecution:
      overrides && overrides.hasOwnProperty('launchRunReexecution')
        ? overrides.launchRunReexecution!
        : relationshipsToOmit.has('ConflictingExecutionParamsError')
          ? ({} as ConflictingExecutionParamsError)
          : buildConflictingExecutionParamsError({}, relationshipsToOmit),
    logTelemetry:
      overrides && overrides.hasOwnProperty('logTelemetry')
        ? overrides.logTelemetry!
        : relationshipsToOmit.has('LogTelemetrySuccess')
          ? ({} as LogTelemetrySuccess)
          : buildLogTelemetrySuccess({}, relationshipsToOmit),
    reexecutePartitionBackfill:
      overrides && overrides.hasOwnProperty('reexecutePartitionBackfill')
        ? overrides.reexecutePartitionBackfill!
        : relationshipsToOmit.has('ConflictingExecutionParamsError')
          ? ({} as ConflictingExecutionParamsError)
          : buildConflictingExecutionParamsError({}, relationshipsToOmit),
    refreshComponentState:
      overrides && overrides.hasOwnProperty('refreshComponentState')
        ? overrides.refreshComponentState!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    reloadRepositoryLocation:
      overrides && overrides.hasOwnProperty('reloadRepositoryLocation')
        ? overrides.reloadRepositoryLocation!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    reloadWorkspace:
      overrides && overrides.hasOwnProperty('reloadWorkspace')
        ? overrides.reloadWorkspace!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    reportAssetCheckEvaluations:
      overrides && overrides.hasOwnProperty('reportAssetCheckEvaluations')
        ? overrides.reportAssetCheckEvaluations!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    reportRunlessAssetEvents:
      overrides && overrides.hasOwnProperty('reportRunlessAssetEvents')
        ? overrides.reportRunlessAssetEvents!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    resetSchedule:
      overrides && overrides.hasOwnProperty('resetSchedule')
        ? overrides.resetSchedule!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    resetSensor:
      overrides && overrides.hasOwnProperty('resetSensor')
        ? overrides.resetSensor!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    resumePartitionBackfill:
      overrides && overrides.hasOwnProperty('resumePartitionBackfill')
        ? overrides.resumePartitionBackfill!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    scheduleDryRun:
      overrides && overrides.hasOwnProperty('scheduleDryRun')
        ? overrides.scheduleDryRun!
        : relationshipsToOmit.has('DryRunInstigationTick')
          ? ({} as DryRunInstigationTick)
          : buildDryRunInstigationTick({}, relationshipsToOmit),
    sensorDryRun:
      overrides && overrides.hasOwnProperty('sensorDryRun')
        ? overrides.sensorDryRun!
        : relationshipsToOmit.has('DryRunInstigationTick')
          ? ({} as DryRunInstigationTick)
          : buildDryRunInstigationTick({}, relationshipsToOmit),
    setAppManagedComponent:
      overrides && overrides.hasOwnProperty('setAppManagedComponent')
        ? overrides.setAppManagedComponent!
        : relationshipsToOmit.has('AppManagedComponentValidationError')
          ? ({} as AppManagedComponentValidationError)
          : buildAppManagedComponentValidationError({}, relationshipsToOmit),
    setAutoMaterializePaused:
      overrides && overrides.hasOwnProperty('setAutoMaterializePaused')
        ? overrides.setAutoMaterializePaused!
        : true,
    setConcurrencyLimit:
      overrides && overrides.hasOwnProperty('setConcurrencyLimit')
        ? overrides.setConcurrencyLimit!
        : false,
    setNuxSeen: overrides && overrides.hasOwnProperty('setNuxSeen') ? overrides.setNuxSeen! : true,
    setSensorCursor:
      overrides && overrides.hasOwnProperty('setSensorCursor')
        ? overrides.setSensorCursor!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    shutdownRepositoryLocation:
      overrides && overrides.hasOwnProperty('shutdownRepositoryLocation')
        ? overrides.shutdownRepositoryLocation!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    startSchedule:
      overrides && overrides.hasOwnProperty('startSchedule')
        ? overrides.startSchedule!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    startSensor:
      overrides && overrides.hasOwnProperty('startSensor')
        ? overrides.startSensor!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    stopRunningSchedule:
      overrides && overrides.hasOwnProperty('stopRunningSchedule')
        ? overrides.stopRunningSchedule!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    stopSensor:
      overrides && overrides.hasOwnProperty('stopSensor')
        ? overrides.stopSensor!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    terminatePipelineExecution:
      overrides && overrides.hasOwnProperty('terminatePipelineExecution')
        ? overrides.terminatePipelineExecution!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    terminateRun:
      overrides && overrides.hasOwnProperty('terminateRun')
        ? overrides.terminateRun!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    terminateRuns:
      overrides && overrides.hasOwnProperty('terminateRuns')
        ? overrides.terminateRuns!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    wipeAssets:
      overrides && overrides.hasOwnProperty('wipeAssets')
        ? overrides.wipeAssets!
        : relationshipsToOmit.has('AssetNotFoundError')
          ? ({} as AssetNotFoundError)
          : buildAssetNotFoundError({}, relationshipsToOmit),
  };
};

export const buildNestedResourceEntry = (
  overrides?: Partial<NestedResourceEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'NestedResourceEntry'} & NestedResourceEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('NestedResourceEntry');
  return {
    __typename: 'NestedResourceEntry',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'at',
    resource:
      overrides && overrides.hasOwnProperty('resource')
        ? overrides.resource!
        : relationshipsToOmit.has('ResourceDetails')
          ? ({} as ResourceDetails)
          : buildResourceDetails({}, relationshipsToOmit),
    type:
      overrides && overrides.hasOwnProperty('type')
        ? overrides.type!
        : NestedResourceType.ANONYMOUS,
  };
};

export const buildNoModeProvidedError = (
  overrides?: Partial<NoModeProvidedError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'NoModeProvidedError'} & NoModeProvidedError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('NoModeProvidedError');
  return {
    __typename: 'NoModeProvidedError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'arto',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName')
        ? overrides.pipelineName!
        : 'reprehenderit',
  };
};

export const buildNodeInvocationSite = (
  overrides?: Partial<NodeInvocationSite>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'NodeInvocationSite'} & NodeInvocationSite => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('NodeInvocationSite');
  return {
    __typename: 'NodeInvocationSite',
    pipeline:
      overrides && overrides.hasOwnProperty('pipeline')
        ? overrides.pipeline!
        : relationshipsToOmit.has('Pipeline')
          ? ({} as Pipeline)
          : buildPipeline({}, relationshipsToOmit),
    solidHandle:
      overrides && overrides.hasOwnProperty('solidHandle')
        ? overrides.solidHandle!
        : relationshipsToOmit.has('SolidHandle')
          ? ({} as SolidHandle)
          : buildSolidHandle({}, relationshipsToOmit),
  };
};

export const buildNotebookMetadataEntry = (
  overrides?: Partial<NotebookMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'NotebookMetadataEntry'} & NotebookMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('NotebookMetadataEntry');
  return {
    __typename: 'NotebookMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'corroboro',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'voluptates',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : 'cruciamentum',
  };
};

export const buildNullMetadataEntry = (
  overrides?: Partial<NullMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'NullMetadataEntry'} & NullMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('NullMetadataEntry');
  return {
    __typename: 'NullMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'distinctio',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'tres',
  };
};

export const buildNullableConfigType = (
  overrides?: Partial<NullableConfigType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'NullableConfigType'} & NullableConfigType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('NullableConfigType');
  return {
    __typename: 'NullableConfigType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'complectus',
    isSelector: overrides && overrides.hasOwnProperty('isSelector') ? overrides.isSelector! : true,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'antepono',
    ofType:
      overrides && overrides.hasOwnProperty('ofType')
        ? overrides.ofType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    recursiveConfigTypes:
      overrides && overrides.hasOwnProperty('recursiveConfigTypes')
        ? overrides.recursiveConfigTypes!
        : [],
    typeParamKeys:
      overrides && overrides.hasOwnProperty('typeParamKeys') ? overrides.typeParamKeys! : [],
  };
};

export const buildNullableDagsterType = (
  overrides?: Partial<NullableDagsterType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'NullableDagsterType'} & NullableDagsterType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('NullableDagsterType');
  return {
    __typename: 'NullableDagsterType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'contra',
    displayName:
      overrides && overrides.hasOwnProperty('displayName') ? overrides.displayName! : 'valetudo',
    innerTypes: overrides && overrides.hasOwnProperty('innerTypes') ? overrides.innerTypes! : [],
    inputSchemaType:
      overrides && overrides.hasOwnProperty('inputSchemaType')
        ? overrides.inputSchemaType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    isBuiltin: overrides && overrides.hasOwnProperty('isBuiltin') ? overrides.isBuiltin! : false,
    isList: overrides && overrides.hasOwnProperty('isList') ? overrides.isList! : false,
    isNothing: overrides && overrides.hasOwnProperty('isNothing') ? overrides.isNothing! : true,
    isNullable: overrides && overrides.hasOwnProperty('isNullable') ? overrides.isNullable! : false,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'absum',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'tutis',
    ofType:
      overrides && overrides.hasOwnProperty('ofType')
        ? overrides.ofType!
        : (relationshipsToOmit.has('ListDagsterType')
            ? ({} as ListDagsterType)
            : buildListDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableDagsterType')
            ? ({} as NullableDagsterType)
            : buildNullableDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularDagsterType')
            ? ({} as RegularDagsterType)
            : buildRegularDagsterType({}, relationshipsToOmit)),
    outputSchemaType:
      overrides && overrides.hasOwnProperty('outputSchemaType')
        ? overrides.outputSchemaType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
  };
};

export const buildObjectStoreOperationEvent = (
  overrides?: Partial<ObjectStoreOperationEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ObjectStoreOperationEvent'} & ObjectStoreOperationEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ObjectStoreOperationEvent');
  return {
    __typename: 'ObjectStoreOperationEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'adversus',
    operationResult:
      overrides && overrides.hasOwnProperty('operationResult')
        ? overrides.operationResult!
        : relationshipsToOmit.has('ObjectStoreOperationResult')
          ? ({} as ObjectStoreOperationResult)
          : buildObjectStoreOperationResult({}, relationshipsToOmit),
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'una',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'terror',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'praesentium',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'audentia',
  };
};

export const buildObjectStoreOperationResult = (
  overrides?: Partial<ObjectStoreOperationResult>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ObjectStoreOperationResult'} & ObjectStoreOperationResult => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ObjectStoreOperationResult');
  return {
    __typename: 'ObjectStoreOperationResult',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'sunt',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'stella',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    op:
      overrides && overrides.hasOwnProperty('op')
        ? overrides.op!
        : ObjectStoreOperationType.CP_OBJECT,
  };
};

export const buildObservationEvent = (
  overrides?: Partial<ObservationEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ObservationEvent'} & ObservationEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ObservationEvent');
  return {
    __typename: 'ObservationEvent',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'quasi',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'eum',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'arbustum',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    partition: overrides && overrides.hasOwnProperty('partition') ? overrides.partition! : 'cur',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'consequuntur',
    runOrError:
      overrides && overrides.hasOwnProperty('runOrError')
        ? overrides.runOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'templum',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'carmen',
    stepStats:
      overrides && overrides.hasOwnProperty('stepStats')
        ? overrides.stepStats!
        : relationshipsToOmit.has('RunStepStats')
          ? ({} as RunStepStats)
          : buildRunStepStats({}, relationshipsToOmit),
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'ceno',
  };
};

export const buildOutput = (
  overrides?: Partial<Output>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Output'} & Output => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Output');
  return {
    __typename: 'Output',
    definition:
      overrides && overrides.hasOwnProperty('definition')
        ? overrides.definition!
        : relationshipsToOmit.has('OutputDefinition')
          ? ({} as OutputDefinition)
          : buildOutputDefinition({}, relationshipsToOmit),
    dependedBy: overrides && overrides.hasOwnProperty('dependedBy') ? overrides.dependedBy! : [],
    solid:
      overrides && overrides.hasOwnProperty('solid')
        ? overrides.solid!
        : relationshipsToOmit.has('Solid')
          ? ({} as Solid)
          : buildSolid({}, relationshipsToOmit),
  };
};

export const buildOutputDefinition = (
  overrides?: Partial<OutputDefinition>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'OutputDefinition'} & OutputDefinition => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('OutputDefinition');
  return {
    __typename: 'OutputDefinition',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'corpus',
    isDynamic: overrides && overrides.hasOwnProperty('isDynamic') ? overrides.isDynamic! : false,
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'terreo',
    type:
      overrides && overrides.hasOwnProperty('type')
        ? overrides.type!
        : (relationshipsToOmit.has('ListDagsterType')
            ? ({} as ListDagsterType)
            : buildListDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableDagsterType')
            ? ({} as NullableDagsterType)
            : buildNullableDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularDagsterType')
            ? ({} as RegularDagsterType)
            : buildRegularDagsterType({}, relationshipsToOmit)),
  };
};

export const buildOutputMapping = (
  overrides?: Partial<OutputMapping>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'OutputMapping'} & OutputMapping => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('OutputMapping');
  return {
    __typename: 'OutputMapping',
    definition:
      overrides && overrides.hasOwnProperty('definition')
        ? overrides.definition!
        : relationshipsToOmit.has('OutputDefinition')
          ? ({} as OutputDefinition)
          : buildOutputDefinition({}, relationshipsToOmit),
    mappedOutput:
      overrides && overrides.hasOwnProperty('mappedOutput')
        ? overrides.mappedOutput!
        : relationshipsToOmit.has('Output')
          ? ({} as Output)
          : buildOutput({}, relationshipsToOmit),
  };
};

export const buildParentMaterializedRuleEvaluationData = (
  overrides?: Partial<ParentMaterializedRuleEvaluationData>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ParentMaterializedRuleEvaluationData'} & ParentMaterializedRuleEvaluationData => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ParentMaterializedRuleEvaluationData');
  return {
    __typename: 'ParentMaterializedRuleEvaluationData',
    updatedAssetKeys:
      overrides && overrides.hasOwnProperty('updatedAssetKeys') ? overrides.updatedAssetKeys! : [],
    willUpdateAssetKeys:
      overrides && overrides.hasOwnProperty('willUpdateAssetKeys')
        ? overrides.willUpdateAssetKeys!
        : [],
  };
};

export const buildPartition = (
  overrides?: Partial<Partition>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Partition'} & Partition => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Partition');
  return {
    __typename: 'Partition',
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'triduana',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'curia',
    partitionSetName:
      overrides && overrides.hasOwnProperty('partitionSetName')
        ? overrides.partitionSetName!
        : 'demo',
    runConfigOrError:
      overrides && overrides.hasOwnProperty('runConfigOrError')
        ? overrides.runConfigOrError!
        : relationshipsToOmit.has('PartitionRunConfig')
          ? ({} as PartitionRunConfig)
          : buildPartitionRunConfig({}, relationshipsToOmit),
    runs: overrides && overrides.hasOwnProperty('runs') ? overrides.runs! : [],
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
    status:
      overrides && overrides.hasOwnProperty('status') ? overrides.status! : RunStatus.CANCELED,
    tagsOrError:
      overrides && overrides.hasOwnProperty('tagsOrError')
        ? overrides.tagsOrError!
        : relationshipsToOmit.has('PartitionTags')
          ? ({} as PartitionTags)
          : buildPartitionTags({}, relationshipsToOmit),
  };
};

export const buildPartitionBackfill = (
  overrides?: Partial<PartitionBackfill>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionBackfill'} & PartitionBackfill => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionBackfill');
  return {
    __typename: 'PartitionBackfill',
    assetBackfillData:
      overrides && overrides.hasOwnProperty('assetBackfillData')
        ? overrides.assetBackfillData!
        : relationshipsToOmit.has('AssetBackfillData')
          ? ({} as AssetBackfillData)
          : buildAssetBackfillData({}, relationshipsToOmit),
    assetCheckSelection:
      overrides && overrides.hasOwnProperty('assetCheckSelection')
        ? overrides.assetCheckSelection!
        : [],
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection') ? overrides.assetSelection! : [],
    cancelableRuns:
      overrides && overrides.hasOwnProperty('cancelableRuns') ? overrides.cancelableRuns! : [],
    creationTime:
      overrides && overrides.hasOwnProperty('creationTime') ? overrides.creationTime! : 1.1,
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'crinis',
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 4.9,
    endTimestamp:
      overrides && overrides.hasOwnProperty('endTimestamp') ? overrides.endTimestamp! : 0.3,
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    fromFailure:
      overrides && overrides.hasOwnProperty('fromFailure') ? overrides.fromFailure! : true,
    hasCancelPermission:
      overrides && overrides.hasOwnProperty('hasCancelPermission')
        ? overrides.hasCancelPermission!
        : false,
    hasResumePermission:
      overrides && overrides.hasOwnProperty('hasResumePermission')
        ? overrides.hasResumePermission!
        : true,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'ea80a7e1-d61f-46d2-af39-05965a92711d',
    isAssetBackfill:
      overrides && overrides.hasOwnProperty('isAssetBackfill') ? overrides.isAssetBackfill! : false,
    isValidSerialization:
      overrides && overrides.hasOwnProperty('isValidSerialization')
        ? overrides.isValidSerialization!
        : false,
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'sto',
    logEvents:
      overrides && overrides.hasOwnProperty('logEvents')
        ? overrides.logEvents!
        : relationshipsToOmit.has('InstigationEventConnection')
          ? ({} as InstigationEventConnection)
          : buildInstigationEventConnection({}, relationshipsToOmit),
    numCancelable:
      overrides && overrides.hasOwnProperty('numCancelable') ? overrides.numCancelable! : 52,
    numPartitions:
      overrides && overrides.hasOwnProperty('numPartitions') ? overrides.numPartitions! : 4165,
    partitionNames:
      overrides && overrides.hasOwnProperty('partitionNames') ? overrides.partitionNames! : [],
    partitionSet:
      overrides && overrides.hasOwnProperty('partitionSet')
        ? overrides.partitionSet!
        : relationshipsToOmit.has('PartitionSet')
          ? ({} as PartitionSet)
          : buildPartitionSet({}, relationshipsToOmit),
    partitionSetName:
      overrides && overrides.hasOwnProperty('partitionSetName')
        ? overrides.partitionSetName!
        : 'corporis',
    partitionStatusCounts:
      overrides && overrides.hasOwnProperty('partitionStatusCounts')
        ? overrides.partitionStatusCounts!
        : [],
    partitionStatuses:
      overrides && overrides.hasOwnProperty('partitionStatuses')
        ? overrides.partitionStatuses!
        : relationshipsToOmit.has('PartitionStatuses')
          ? ({} as PartitionStatuses)
          : buildPartitionStatuses({}, relationshipsToOmit),
    partitionsTargetedForAssetKey:
      overrides && overrides.hasOwnProperty('partitionsTargetedForAssetKey')
        ? overrides.partitionsTargetedForAssetKey!
        : relationshipsToOmit.has('AssetBackfillTargetPartitions')
          ? ({} as AssetBackfillTargetPartitions)
          : buildAssetBackfillTargetPartitions({}, relationshipsToOmit),
    reexecutionSteps:
      overrides && overrides.hasOwnProperty('reexecutionSteps') ? overrides.reexecutionSteps! : [],
    runStatus:
      overrides && overrides.hasOwnProperty('runStatus')
        ? overrides.runStatus!
        : RunStatus.CANCELED,
    runs: overrides && overrides.hasOwnProperty('runs') ? overrides.runs! : [],
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 9.4,
    status:
      overrides && overrides.hasOwnProperty('status')
        ? overrides.status!
        : BulkActionStatus.CANCELED,
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 8.3,
    title: overrides && overrides.hasOwnProperty('title') ? overrides.title! : 'adsum',
    unfinishedRuns:
      overrides && overrides.hasOwnProperty('unfinishedRuns') ? overrides.unfinishedRuns! : [],
    user: overrides && overrides.hasOwnProperty('user') ? overrides.user! : 'blandior',
  };
};

export const buildPartitionBackfills = (
  overrides?: Partial<PartitionBackfills>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionBackfills'} & PartitionBackfills => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionBackfills');
  return {
    __typename: 'PartitionBackfills',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildPartitionDefinition = (
  overrides?: Partial<PartitionDefinition>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionDefinition'} & PartitionDefinition => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionDefinition');
  return {
    __typename: 'PartitionDefinition',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'adiuvo',
    dimensionTypes:
      overrides && overrides.hasOwnProperty('dimensionTypes') ? overrides.dimensionTypes! : [],
    fmt: overrides && overrides.hasOwnProperty('fmt') ? overrides.fmt! : 'vinculum',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'sequi',
    type:
      overrides && overrides.hasOwnProperty('type')
        ? overrides.type!
        : PartitionDefinitionType.DYNAMIC,
  };
};

export const buildPartitionKeyConnection = (
  overrides?: Partial<PartitionKeyConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionKeyConnection'} & PartitionKeyConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionKeyConnection');
  return {
    __typename: 'PartitionKeyConnection',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'annus',
    hasMore: overrides && overrides.hasOwnProperty('hasMore') ? overrides.hasMore! : false,
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildPartitionKeyRange = (
  overrides?: Partial<PartitionKeyRange>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionKeyRange'} & PartitionKeyRange => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionKeyRange');
  return {
    __typename: 'PartitionKeyRange',
    end: overrides && overrides.hasOwnProperty('end') ? overrides.end! : 'vergo',
    start: overrides && overrides.hasOwnProperty('start') ? overrides.start! : 'suscipit',
  };
};

export const buildPartitionKeys = (
  overrides?: Partial<PartitionKeys>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionKeys'} & PartitionKeys => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionKeys');
  return {
    __typename: 'PartitionKeys',
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
  };
};

export const buildPartitionKeysNotFoundError = (
  overrides?: Partial<PartitionKeysNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionKeysNotFoundError'} & PartitionKeysNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionKeysNotFoundError');
  return {
    __typename: 'PartitionKeysNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'cibus',
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
  };
};

export const buildPartitionMapping = (
  overrides?: Partial<PartitionMapping>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionMapping'} & PartitionMapping => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionMapping');
  return {
    __typename: 'PartitionMapping',
    className:
      overrides && overrides.hasOwnProperty('className') ? overrides.className! : 'depromo',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'vomito',
  };
};

export const buildPartitionRange = (
  overrides?: Partial<PartitionRange>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionRange'} & PartitionRange => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionRange');
  return {
    __typename: 'PartitionRange',
    end: overrides && overrides.hasOwnProperty('end') ? overrides.end! : 'bene',
    start: overrides && overrides.hasOwnProperty('start') ? overrides.start! : 'tribuo',
  };
};

export const buildPartitionRangeSelector = (
  overrides?: Partial<PartitionRangeSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): PartitionRangeSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionRangeSelector');
  return {
    end: overrides && overrides.hasOwnProperty('end') ? overrides.end! : 'bestia',
    start: overrides && overrides.hasOwnProperty('start') ? overrides.start! : 'tricesimus',
  };
};

export const buildPartitionRun = (
  overrides?: Partial<PartitionRun>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionRun'} & PartitionRun => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionRun');
  return {
    __typename: 'PartitionRun',
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'venio',
    partitionName:
      overrides && overrides.hasOwnProperty('partitionName') ? overrides.partitionName! : 'censura',
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
  };
};

export const buildPartitionRunConfig = (
  overrides?: Partial<PartitionRunConfig>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionRunConfig'} & PartitionRunConfig => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionRunConfig');
  return {
    __typename: 'PartitionRunConfig',
    yaml: overrides && overrides.hasOwnProperty('yaml') ? overrides.yaml! : 'adiuvo',
  };
};

export const buildPartitionSet = (
  overrides?: Partial<PartitionSet>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionSet'} & PartitionSet => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionSet');
  return {
    __typename: 'PartitionSet',
    backfills: overrides && overrides.hasOwnProperty('backfills') ? overrides.backfills! : [],
    hasCancelBackfillPermission:
      overrides && overrides.hasOwnProperty('hasCancelBackfillPermission')
        ? overrides.hasCancelBackfillPermission!
        : true,
    hasLaunchBackfillPermission:
      overrides && overrides.hasOwnProperty('hasLaunchBackfillPermission')
        ? overrides.hasLaunchBackfillPermission!
        : true,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'fa103994-95a1-4999-9126-c4e26ea0e34c',
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'esse',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'tantillus',
    partition:
      overrides && overrides.hasOwnProperty('partition')
        ? overrides.partition!
        : relationshipsToOmit.has('Partition')
          ? ({} as Partition)
          : buildPartition({}, relationshipsToOmit),
    partitionRuns:
      overrides && overrides.hasOwnProperty('partitionRuns') ? overrides.partitionRuns! : [],
    partitionStatusesOrError:
      overrides && overrides.hasOwnProperty('partitionStatusesOrError')
        ? overrides.partitionStatusesOrError!
        : relationshipsToOmit.has('PartitionStatuses')
          ? ({} as PartitionStatuses)
          : buildPartitionStatuses({}, relationshipsToOmit),
    partitionsOrError:
      overrides && overrides.hasOwnProperty('partitionsOrError')
        ? overrides.partitionsOrError!
        : relationshipsToOmit.has('Partitions')
          ? ({} as Partitions)
          : buildPartitions({}, relationshipsToOmit),
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'suffoco',
    repositoryOrigin:
      overrides && overrides.hasOwnProperty('repositoryOrigin')
        ? overrides.repositoryOrigin!
        : relationshipsToOmit.has('RepositoryOrigin')
          ? ({} as RepositoryOrigin)
          : buildRepositoryOrigin({}, relationshipsToOmit),
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
  };
};

export const buildPartitionSetNotFoundError = (
  overrides?: Partial<PartitionSetNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionSetNotFoundError'} & PartitionSetNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionSetNotFoundError');
  return {
    __typename: 'PartitionSetNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'depopulo',
    partitionSetName:
      overrides && overrides.hasOwnProperty('partitionSetName')
        ? overrides.partitionSetName!
        : 'demens',
  };
};

export const buildPartitionSetSelector = (
  overrides?: Partial<PartitionSetSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): PartitionSetSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionSetSelector');
  return {
    partitionSetName:
      overrides && overrides.hasOwnProperty('partitionSetName')
        ? overrides.partitionSetName!
        : 'statua',
    repositorySelector:
      overrides && overrides.hasOwnProperty('repositorySelector')
        ? overrides.repositorySelector!
        : relationshipsToOmit.has('RepositorySelector')
          ? ({} as RepositorySelector)
          : buildRepositorySelector({}, relationshipsToOmit),
  };
};

export const buildPartitionSets = (
  overrides?: Partial<PartitionSets>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionSets'} & PartitionSets => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionSets');
  return {
    __typename: 'PartitionSets',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildPartitionStats = (
  overrides?: Partial<PartitionStats>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionStats'} & PartitionStats => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionStats');
  return {
    __typename: 'PartitionStats',
    numFailed: overrides && overrides.hasOwnProperty('numFailed') ? overrides.numFailed! : 4790,
    numMaterialized:
      overrides && overrides.hasOwnProperty('numMaterialized') ? overrides.numMaterialized! : 9479,
    numMaterializing:
      overrides && overrides.hasOwnProperty('numMaterializing')
        ? overrides.numMaterializing!
        : 4213,
    numPartitions:
      overrides && overrides.hasOwnProperty('numPartitions') ? overrides.numPartitions! : 4096,
  };
};

export const buildPartitionStatus = (
  overrides?: Partial<PartitionStatus>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionStatus'} & PartitionStatus => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionStatus');
  return {
    __typename: 'PartitionStatus',
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'cena',
    partitionName:
      overrides && overrides.hasOwnProperty('partitionName') ? overrides.partitionName! : 'cometes',
    runDuration:
      overrides && overrides.hasOwnProperty('runDuration') ? overrides.runDuration! : 2.3,
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'debilito',
    runStatus:
      overrides && overrides.hasOwnProperty('runStatus')
        ? overrides.runStatus!
        : RunStatus.CANCELED,
  };
};

export const buildPartitionStatusCounts = (
  overrides?: Partial<PartitionStatusCounts>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionStatusCounts'} & PartitionStatusCounts => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionStatusCounts');
  return {
    __typename: 'PartitionStatusCounts',
    count: overrides && overrides.hasOwnProperty('count') ? overrides.count! : 5809,
    runStatus:
      overrides && overrides.hasOwnProperty('runStatus')
        ? overrides.runStatus!
        : RunStatus.CANCELED,
  };
};

export const buildPartitionStatuses = (
  overrides?: Partial<PartitionStatuses>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionStatuses'} & PartitionStatuses => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionStatuses');
  return {
    __typename: 'PartitionStatuses',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildPartitionSubsetDeserializationError = (
  overrides?: Partial<PartitionSubsetDeserializationError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionSubsetDeserializationError'} & PartitionSubsetDeserializationError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionSubsetDeserializationError');
  return {
    __typename: 'PartitionSubsetDeserializationError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'aestas',
  };
};

export const buildPartitionTags = (
  overrides?: Partial<PartitionTags>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionTags'} & PartitionTags => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionTags');
  return {
    __typename: 'PartitionTags',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildPartitionTagsAndConfig = (
  overrides?: Partial<PartitionTagsAndConfig>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PartitionTagsAndConfig'} & PartitionTagsAndConfig => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionTagsAndConfig');
  return {
    __typename: 'PartitionTagsAndConfig',
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'barba',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'adeo',
    runConfigOrError:
      overrides && overrides.hasOwnProperty('runConfigOrError')
        ? overrides.runConfigOrError!
        : relationshipsToOmit.has('PartitionRunConfig')
          ? ({} as PartitionRunConfig)
          : buildPartitionRunConfig({}, relationshipsToOmit),
    tagsOrError:
      overrides && overrides.hasOwnProperty('tagsOrError')
        ? overrides.tagsOrError!
        : relationshipsToOmit.has('PartitionTags')
          ? ({} as PartitionTags)
          : buildPartitionTags({}, relationshipsToOmit),
  };
};

export const buildPartitionedAssetConditionEvaluationNode = (
  overrides?: Partial<PartitionedAssetConditionEvaluationNode>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'PartitionedAssetConditionEvaluationNode';
} & PartitionedAssetConditionEvaluationNode => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionedAssetConditionEvaluationNode');
  return {
    __typename: 'PartitionedAssetConditionEvaluationNode',
    childUniqueIds:
      overrides && overrides.hasOwnProperty('childUniqueIds') ? overrides.childUniqueIds! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'curiositas',
    endTimestamp:
      overrides && overrides.hasOwnProperty('endTimestamp') ? overrides.endTimestamp! : 9.8,
    entityKey:
      overrides && overrides.hasOwnProperty('entityKey')
        ? overrides.entityKey!
        : relationshipsToOmit.has('AssetCheckhandle')
          ? ({} as AssetCheckhandle)
          : buildAssetCheckhandle({}, relationshipsToOmit),
    numCandidates:
      overrides && overrides.hasOwnProperty('numCandidates') ? overrides.numCandidates! : 9986,
    numTrue: overrides && overrides.hasOwnProperty('numTrue') ? overrides.numTrue! : 3015,
    startTimestamp:
      overrides && overrides.hasOwnProperty('startTimestamp') ? overrides.startTimestamp! : 6,
    uniqueId: overrides && overrides.hasOwnProperty('uniqueId') ? overrides.uniqueId! : 'angustus',
  };
};

export const buildPartitions = (
  overrides?: Partial<Partitions>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Partitions'} & Partitions => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Partitions');
  return {
    __typename: 'Partitions',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildPartitionsByAssetSelector = (
  overrides?: Partial<PartitionsByAssetSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): PartitionsByAssetSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionsByAssetSelector');
  return {
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKeyInput')
          ? ({} as AssetKeyInput)
          : buildAssetKeyInput({}, relationshipsToOmit),
    partitions:
      overrides && overrides.hasOwnProperty('partitions')
        ? overrides.partitions!
        : relationshipsToOmit.has('PartitionsSelector')
          ? ({} as PartitionsSelector)
          : buildPartitionsSelector({}, relationshipsToOmit),
  };
};

export const buildPartitionsSelector = (
  overrides?: Partial<PartitionsSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): PartitionsSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PartitionsSelector');
  return {
    range:
      overrides && overrides.hasOwnProperty('range')
        ? overrides.range!
        : relationshipsToOmit.has('PartitionRangeSelector')
          ? ({} as PartitionRangeSelector)
          : buildPartitionRangeSelector({}, relationshipsToOmit),
    ranges: overrides && overrides.hasOwnProperty('ranges') ? overrides.ranges! : [],
  };
};

export const buildPathMetadataEntry = (
  overrides?: Partial<PathMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PathMetadataEntry'} & PathMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PathMetadataEntry');
  return {
    __typename: 'PathMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'carcer',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'valens',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : 'statim',
  };
};

export const buildPendingConcurrencyStep = (
  overrides?: Partial<PendingConcurrencyStep>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PendingConcurrencyStep'} & PendingConcurrencyStep => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PendingConcurrencyStep');
  return {
    __typename: 'PendingConcurrencyStep',
    assignedTimestamp:
      overrides && overrides.hasOwnProperty('assignedTimestamp')
        ? overrides.assignedTimestamp!
        : 9.3,
    enqueuedTimestamp:
      overrides && overrides.hasOwnProperty('enqueuedTimestamp')
        ? overrides.enqueuedTimestamp!
        : 1.7,
    priority: overrides && overrides.hasOwnProperty('priority') ? overrides.priority! : 8863,
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'tardus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'quia',
  };
};

export const buildPermission = (
  overrides?: Partial<Permission>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Permission'} & Permission => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Permission');
  return {
    __typename: 'Permission',
    disabledReason:
      overrides && overrides.hasOwnProperty('disabledReason')
        ? overrides.disabledReason!
        : 'agnosco',
    permission:
      overrides && overrides.hasOwnProperty('permission') ? overrides.permission! : 'adamo',
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : true,
  };
};

export const buildPipeline = (
  overrides?: Partial<Pipeline>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Pipeline'} & Pipeline => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Pipeline');
  return {
    __typename: 'Pipeline',
    automationCondition:
      overrides && overrides.hasOwnProperty('automationCondition')
        ? overrides.automationCondition!
        : relationshipsToOmit.has('AutomationCondition')
          ? ({} as AutomationCondition)
          : buildAutomationCondition({}, relationshipsToOmit),
    dagsterTypeOrError:
      overrides && overrides.hasOwnProperty('dagsterTypeOrError')
        ? overrides.dagsterTypeOrError!
        : relationshipsToOmit.has('DagsterTypeNotFoundError')
          ? ({} as DagsterTypeNotFoundError)
          : buildDagsterTypeNotFoundError({}, relationshipsToOmit),
    dagsterTypes:
      overrides && overrides.hasOwnProperty('dagsterTypes') ? overrides.dagsterTypes! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'supra',
    externalJobSource:
      overrides && overrides.hasOwnProperty('externalJobSource')
        ? overrides.externalJobSource!
        : 'corpus',
    graphName: overrides && overrides.hasOwnProperty('graphName') ? overrides.graphName! : 'bibo',
    hasLaunchExecutionPermission:
      overrides && overrides.hasOwnProperty('hasLaunchExecutionPermission')
        ? overrides.hasLaunchExecutionPermission!
        : false,
    hasLaunchReexecutionPermission:
      overrides && overrides.hasOwnProperty('hasLaunchReexecutionPermission')
        ? overrides.hasLaunchReexecutionPermission!
        : true,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'ea82553c-59ab-4f6c-95de-24550ca6a8ab',
    isAssetJob: overrides && overrides.hasOwnProperty('isAssetJob') ? overrides.isAssetJob! : true,
    isJob: overrides && overrides.hasOwnProperty('isJob') ? overrides.isJob! : true,
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    modes: overrides && overrides.hasOwnProperty('modes') ? overrides.modes! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'adsum',
    nodeNames: overrides && overrides.hasOwnProperty('nodeNames') ? overrides.nodeNames! : [],
    owners: overrides && overrides.hasOwnProperty('owners') ? overrides.owners! : [],
    parentSnapshotId:
      overrides && overrides.hasOwnProperty('parentSnapshotId')
        ? overrides.parentSnapshotId!
        : 'ver',
    partition:
      overrides && overrides.hasOwnProperty('partition')
        ? overrides.partition!
        : relationshipsToOmit.has('PartitionTagsAndConfig')
          ? ({} as PartitionTagsAndConfig)
          : buildPartitionTagsAndConfig({}, relationshipsToOmit),
    partitionKeysOrError:
      overrides && overrides.hasOwnProperty('partitionKeysOrError')
        ? overrides.partitionKeysOrError!
        : relationshipsToOmit.has('PartitionKeys')
          ? ({} as PartitionKeys)
          : buildPartitionKeys({}, relationshipsToOmit),
    pipelineSnapshotId:
      overrides && overrides.hasOwnProperty('pipelineSnapshotId')
        ? overrides.pipelineSnapshotId!
        : 'ademptio',
    presets: overrides && overrides.hasOwnProperty('presets') ? overrides.presets! : [],
    repository:
      overrides && overrides.hasOwnProperty('repository')
        ? overrides.repository!
        : relationshipsToOmit.has('Repository')
          ? ({} as Repository)
          : buildRepository({}, relationshipsToOmit),
    runTags: overrides && overrides.hasOwnProperty('runTags') ? overrides.runTags! : [],
    runs: overrides && overrides.hasOwnProperty('runs') ? overrides.runs! : [],
    schedules: overrides && overrides.hasOwnProperty('schedules') ? overrides.schedules! : [],
    sensors: overrides && overrides.hasOwnProperty('sensors') ? overrides.sensors! : [],
    solidHandle:
      overrides && overrides.hasOwnProperty('solidHandle')
        ? overrides.solidHandle!
        : relationshipsToOmit.has('SolidHandle')
          ? ({} as SolidHandle)
          : buildSolidHandle({}, relationshipsToOmit),
    solidHandles:
      overrides && overrides.hasOwnProperty('solidHandles') ? overrides.solidHandles! : [],
    solids: overrides && overrides.hasOwnProperty('solids') ? overrides.solids! : [],
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildPipelineConfigValidationError = (
  overrides?: Partial<PipelineConfigValidationError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineConfigValidationError'} & PipelineConfigValidationError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineConfigValidationError');
  return {
    __typename: 'PipelineConfigValidationError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'tondeo',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : [],
    reason:
      overrides && overrides.hasOwnProperty('reason')
        ? overrides.reason!
        : EvaluationErrorReason.FIELDS_NOT_DEFINED,
    stack:
      overrides && overrides.hasOwnProperty('stack')
        ? overrides.stack!
        : relationshipsToOmit.has('EvaluationStack')
          ? ({} as EvaluationStack)
          : buildEvaluationStack({}, relationshipsToOmit),
  };
};

export const buildPipelineConfigValidationInvalid = (
  overrides?: Partial<PipelineConfigValidationInvalid>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineConfigValidationInvalid'} & PipelineConfigValidationInvalid => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineConfigValidationInvalid');
  return {
    __typename: 'PipelineConfigValidationInvalid',
    errors: overrides && overrides.hasOwnProperty('errors') ? overrides.errors! : [],
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'deleo',
  };
};

export const buildPipelineConfigValidationValid = (
  overrides?: Partial<PipelineConfigValidationValid>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineConfigValidationValid'} & PipelineConfigValidationValid => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineConfigValidationValid');
  return {
    __typename: 'PipelineConfigValidationValid',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'ciminatio',
  };
};

export const buildPipelineNotFoundError = (
  overrides?: Partial<PipelineNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineNotFoundError'} & PipelineNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineNotFoundError');
  return {
    __typename: 'PipelineNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'solus',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'conventus',
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'dedecor',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'tempora',
  };
};

export const buildPipelinePreset = (
  overrides?: Partial<PipelinePreset>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelinePreset'} & PipelinePreset => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelinePreset');
  return {
    __typename: 'PipelinePreset',
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'adaugeo',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'varius',
    runConfigYaml:
      overrides && overrides.hasOwnProperty('runConfigYaml') ? overrides.runConfigYaml! : 'thorax',
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildPipelineReference = (
  overrides?: Partial<PipelineReference>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineReference'} & PipelineReference => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineReference');
  return {
    __typename: 'PipelineReference',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'creptio',
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
  };
};

export const buildPipelineRun = (
  overrides?: Partial<PipelineRun>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineRun'} & PipelineRun => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineRun');
  return {
    __typename: 'PipelineRun',
    assets: overrides && overrides.hasOwnProperty('assets') ? overrides.assets! : [],
    canTerminate:
      overrides && overrides.hasOwnProperty('canTerminate') ? overrides.canTerminate! : false,
    capturedLogs:
      overrides && overrides.hasOwnProperty('capturedLogs')
        ? overrides.capturedLogs!
        : relationshipsToOmit.has('CapturedLogs')
          ? ({} as CapturedLogs)
          : buildCapturedLogs({}, relationshipsToOmit),
    eventConnection:
      overrides && overrides.hasOwnProperty('eventConnection')
        ? overrides.eventConnection!
        : relationshipsToOmit.has('EventConnection')
          ? ({} as EventConnection)
          : buildEventConnection({}, relationshipsToOmit),
    executionPlan:
      overrides && overrides.hasOwnProperty('executionPlan')
        ? overrides.executionPlan!
        : relationshipsToOmit.has('ExecutionPlan')
          ? ({} as ExecutionPlan)
          : buildExecutionPlan({}, relationshipsToOmit),
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'f87a0b4b-e649-4bc1-8fde-5beeeab68e27',
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'tollo',
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'magni',
    parentRunId:
      overrides && overrides.hasOwnProperty('parentRunId') ? overrides.parentRunId! : 'iste',
    pipeline:
      overrides && overrides.hasOwnProperty('pipeline')
        ? overrides.pipeline!
        : (relationshipsToOmit.has('PipelineSnapshot')
            ? ({} as PipelineSnapshot)
            : buildPipelineSnapshot({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('UnknownPipeline')
            ? ({} as UnknownPipeline)
            : buildUnknownPipeline({}, relationshipsToOmit)),
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'paulatim',
    pipelineSnapshotId:
      overrides && overrides.hasOwnProperty('pipelineSnapshotId')
        ? overrides.pipelineSnapshotId!
        : 'tristis',
    repositoryOrigin:
      overrides && overrides.hasOwnProperty('repositoryOrigin')
        ? overrides.repositoryOrigin!
        : relationshipsToOmit.has('RepositoryOrigin')
          ? ({} as RepositoryOrigin)
          : buildRepositoryOrigin({}, relationshipsToOmit),
    rootRunId:
      overrides && overrides.hasOwnProperty('rootRunId') ? overrides.rootRunId! : 'comminor',
    runConfig:
      overrides && overrides.hasOwnProperty('runConfig')
        ? overrides.runConfig!
        : JSON.stringify({}),
    runConfigYaml:
      overrides && overrides.hasOwnProperty('runConfigYaml') ? overrides.runConfigYaml! : 'tardus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'viriliter',
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
    stats:
      overrides && overrides.hasOwnProperty('stats')
        ? overrides.stats!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    status:
      overrides && overrides.hasOwnProperty('status') ? overrides.status! : RunStatus.CANCELED,
    stepKeysToExecute:
      overrides && overrides.hasOwnProperty('stepKeysToExecute')
        ? overrides.stepKeysToExecute!
        : [],
    stepStats: overrides && overrides.hasOwnProperty('stepStats') ? overrides.stepStats! : [],
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildPipelineRunConflict = (
  overrides?: Partial<PipelineRunConflict>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineRunConflict'} & PipelineRunConflict => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineRunConflict');
  return {
    __typename: 'PipelineRunConflict',
    message:
      overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'necessitatibus',
  };
};

export const buildPipelineRunLogsSubscriptionFailure = (
  overrides?: Partial<PipelineRunLogsSubscriptionFailure>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineRunLogsSubscriptionFailure'} & PipelineRunLogsSubscriptionFailure => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineRunLogsSubscriptionFailure');
  return {
    __typename: 'PipelineRunLogsSubscriptionFailure',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'agnitio',
    missingRunId:
      overrides && overrides.hasOwnProperty('missingRunId') ? overrides.missingRunId! : 'succedo',
  };
};

export const buildPipelineRunLogsSubscriptionSuccess = (
  overrides?: Partial<PipelineRunLogsSubscriptionSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineRunLogsSubscriptionSuccess'} & PipelineRunLogsSubscriptionSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineRunLogsSubscriptionSuccess');
  return {
    __typename: 'PipelineRunLogsSubscriptionSuccess',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'taceo',
    hasMorePastEvents:
      overrides && overrides.hasOwnProperty('hasMorePastEvents')
        ? overrides.hasMorePastEvents!
        : true,
    messages: overrides && overrides.hasOwnProperty('messages') ? overrides.messages! : [],
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
  };
};

export const buildPipelineRunMetadataEntry = (
  overrides?: Partial<PipelineRunMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineRunMetadataEntry'} & PipelineRunMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineRunMetadataEntry');
  return {
    __typename: 'PipelineRunMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'aut',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'stabilis',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'trepide',
  };
};

export const buildPipelineRunNotFoundError = (
  overrides?: Partial<PipelineRunNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineRunNotFoundError'} & PipelineRunNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineRunNotFoundError');
  return {
    __typename: 'PipelineRunNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'synagoga',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'valde',
  };
};

export const buildPipelineRunStatsSnapshot = (
  overrides?: Partial<PipelineRunStatsSnapshot>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineRunStatsSnapshot'} & PipelineRunStatsSnapshot => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineRunStatsSnapshot');
  return {
    __typename: 'PipelineRunStatsSnapshot',
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 8.1,
    enqueuedTime:
      overrides && overrides.hasOwnProperty('enqueuedTime') ? overrides.enqueuedTime! : 9.7,
    expectations:
      overrides && overrides.hasOwnProperty('expectations') ? overrides.expectations! : 7156,
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'umbra',
    launchTime: overrides && overrides.hasOwnProperty('launchTime') ? overrides.launchTime! : 0.4,
    materializations:
      overrides && overrides.hasOwnProperty('materializations')
        ? overrides.materializations!
        : 8187,
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'esse',
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 3.4,
    stepsFailed:
      overrides && overrides.hasOwnProperty('stepsFailed') ? overrides.stepsFailed! : 3219,
    stepsSucceeded:
      overrides && overrides.hasOwnProperty('stepsSucceeded') ? overrides.stepsSucceeded! : 3155,
  };
};

export const buildPipelineRunStepStats = (
  overrides?: Partial<PipelineRunStepStats>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineRunStepStats'} & PipelineRunStepStats => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineRunStepStats');
  return {
    __typename: 'PipelineRunStepStats',
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 3.3,
    expectationResults:
      overrides && overrides.hasOwnProperty('expectationResults')
        ? overrides.expectationResults!
        : [],
    materializations:
      overrides && overrides.hasOwnProperty('materializations') ? overrides.materializations! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'damnatio',
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 8.5,
    status:
      overrides && overrides.hasOwnProperty('status') ? overrides.status! : StepEventStatus.FAILURE,
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'vomica',
  };
};

export const buildPipelineRuns = (
  overrides?: Partial<PipelineRuns>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineRuns'} & PipelineRuns => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineRuns');
  return {
    __typename: 'PipelineRuns',
    count: overrides && overrides.hasOwnProperty('count') ? overrides.count! : 1846,
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildPipelineSelector = (
  overrides?: Partial<PipelineSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): PipelineSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineSelector');
  return {
    assetCheckSelection:
      overrides && overrides.hasOwnProperty('assetCheckSelection')
        ? overrides.assetCheckSelection!
        : [],
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection') ? overrides.assetSelection! : [],
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'convoco',
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'deprecator',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName') ? overrides.repositoryName! : 'carus',
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
  };
};

export const buildPipelineSnapshot = (
  overrides?: Partial<PipelineSnapshot>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineSnapshot'} & PipelineSnapshot => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineSnapshot');
  return {
    __typename: 'PipelineSnapshot',
    dagsterTypeOrError:
      overrides && overrides.hasOwnProperty('dagsterTypeOrError')
        ? overrides.dagsterTypeOrError!
        : relationshipsToOmit.has('DagsterTypeNotFoundError')
          ? ({} as DagsterTypeNotFoundError)
          : buildDagsterTypeNotFoundError({}, relationshipsToOmit),
    dagsterTypes:
      overrides && overrides.hasOwnProperty('dagsterTypes') ? overrides.dagsterTypes! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'cognomen',
    externalJobSource:
      overrides && overrides.hasOwnProperty('externalJobSource')
        ? overrides.externalJobSource!
        : 'conor',
    graphName: overrides && overrides.hasOwnProperty('graphName') ? overrides.graphName! : 'quam',
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'b5b7713c-9b29-4cbf-814c-9f6e75d0d270',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    modes: overrides && overrides.hasOwnProperty('modes') ? overrides.modes! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'aestivus',
    owners: overrides && overrides.hasOwnProperty('owners') ? overrides.owners! : [],
    parentSnapshotId:
      overrides && overrides.hasOwnProperty('parentSnapshotId')
        ? overrides.parentSnapshotId!
        : 'cenaculum',
    pipelineSnapshotId:
      overrides && overrides.hasOwnProperty('pipelineSnapshotId')
        ? overrides.pipelineSnapshotId!
        : 'capillus',
    runTags: overrides && overrides.hasOwnProperty('runTags') ? overrides.runTags! : [],
    runs: overrides && overrides.hasOwnProperty('runs') ? overrides.runs! : [],
    schedules: overrides && overrides.hasOwnProperty('schedules') ? overrides.schedules! : [],
    sensors: overrides && overrides.hasOwnProperty('sensors') ? overrides.sensors! : [],
    solidHandle:
      overrides && overrides.hasOwnProperty('solidHandle')
        ? overrides.solidHandle!
        : relationshipsToOmit.has('SolidHandle')
          ? ({} as SolidHandle)
          : buildSolidHandle({}, relationshipsToOmit),
    solidHandles:
      overrides && overrides.hasOwnProperty('solidHandles') ? overrides.solidHandles! : [],
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
    solids: overrides && overrides.hasOwnProperty('solids') ? overrides.solids! : [],
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildPipelineSnapshotNotFoundError = (
  overrides?: Partial<PipelineSnapshotNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineSnapshotNotFoundError'} & PipelineSnapshotNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineSnapshotNotFoundError');
  return {
    __typename: 'PipelineSnapshotNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'attollo',
    snapshotId:
      overrides && overrides.hasOwnProperty('snapshotId') ? overrides.snapshotId! : 'thesaurus',
  };
};

export const buildPipelineTag = (
  overrides?: Partial<PipelineTag>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineTag'} & PipelineTag => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineTag');
  return {
    __typename: 'PipelineTag',
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'ara',
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : 'vesco',
  };
};

export const buildPipelineTagAndValues = (
  overrides?: Partial<PipelineTagAndValues>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PipelineTagAndValues'} & PipelineTagAndValues => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PipelineTagAndValues');
  return {
    __typename: 'PipelineTagAndValues',
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'veritas',
    values: overrides && overrides.hasOwnProperty('values') ? overrides.values! : [],
  };
};

export const buildPoolConfig = (
  overrides?: Partial<PoolConfig>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PoolConfig'} & PoolConfig => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PoolConfig');
  return {
    __typename: 'PoolConfig',
    defaultPoolLimit:
      overrides && overrides.hasOwnProperty('defaultPoolLimit')
        ? overrides.defaultPoolLimit!
        : 2648,
    opGranularityRunBuffer:
      overrides && overrides.hasOwnProperty('opGranularityRunBuffer')
        ? overrides.opGranularityRunBuffer!
        : 3091,
    poolGranularity:
      overrides && overrides.hasOwnProperty('poolGranularity')
        ? overrides.poolGranularity!
        : 'colo',
  };
};

export const buildPoolMetadataEntry = (
  overrides?: Partial<PoolMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PoolMetadataEntry'} & PoolMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PoolMetadataEntry');
  return {
    __typename: 'PoolMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'colo',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'cras',
    pool: overrides && overrides.hasOwnProperty('pool') ? overrides.pool! : 'clementia',
  };
};

export const buildPresetNotFoundError = (
  overrides?: Partial<PresetNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PresetNotFoundError'} & PresetNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PresetNotFoundError');
  return {
    __typename: 'PresetNotFoundError',
    message:
      overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'exercitationem',
    preset: overrides && overrides.hasOwnProperty('preset') ? overrides.preset! : 'validus',
  };
};

export const buildPythonArtifactMetadataEntry = (
  overrides?: Partial<PythonArtifactMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PythonArtifactMetadataEntry'} & PythonArtifactMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PythonArtifactMetadataEntry');
  return {
    __typename: 'PythonArtifactMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'cuius',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'socius',
    module: overrides && overrides.hasOwnProperty('module') ? overrides.module! : 'quo',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'delicate',
  };
};

export const buildPythonError = (
  overrides?: Partial<PythonError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'PythonError'} & PythonError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('PythonError');
  return {
    __typename: 'PythonError',
    cause:
      overrides && overrides.hasOwnProperty('cause')
        ? overrides.cause!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    causes: overrides && overrides.hasOwnProperty('causes') ? overrides.causes! : [],
    className: overrides && overrides.hasOwnProperty('className') ? overrides.className! : 'aperte',
    errorChain: overrides && overrides.hasOwnProperty('errorChain') ? overrides.errorChain! : [],
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'adulescens',
    stack: overrides && overrides.hasOwnProperty('stack') ? overrides.stack! : [],
  };
};

export const buildQuery = (
  overrides?: Partial<Query>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Query'} & Query => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Query');
  return {
    __typename: 'Query',
    allTopLevelResourceDetailsOrError:
      overrides && overrides.hasOwnProperty('allTopLevelResourceDetailsOrError')
        ? overrides.allTopLevelResourceDetailsOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    appManagedComponentsForLocationOrError:
      overrides && overrides.hasOwnProperty('appManagedComponentsForLocationOrError')
        ? overrides.appManagedComponentsForLocationOrError!
        : relationshipsToOmit.has('AppManagedComponents')
          ? ({} as AppManagedComponents)
          : buildAppManagedComponents({}, relationshipsToOmit),
    assetBackfillPreview:
      overrides && overrides.hasOwnProperty('assetBackfillPreview')
        ? overrides.assetBackfillPreview!
        : [],
    assetCheckExecutions:
      overrides && overrides.hasOwnProperty('assetCheckExecutions')
        ? overrides.assetCheckExecutions!
        : [],
    assetConditionEvaluationForPartition:
      overrides && overrides.hasOwnProperty('assetConditionEvaluationForPartition')
        ? overrides.assetConditionEvaluationForPartition!
        : relationshipsToOmit.has('AssetConditionEvaluation')
          ? ({} as AssetConditionEvaluation)
          : buildAssetConditionEvaluation({}, relationshipsToOmit),
    assetConditionEvaluationRecordsOrError:
      overrides && overrides.hasOwnProperty('assetConditionEvaluationRecordsOrError')
        ? overrides.assetConditionEvaluationRecordsOrError!
        : relationshipsToOmit.has('AssetConditionEvaluationRecords')
          ? ({} as AssetConditionEvaluationRecords)
          : buildAssetConditionEvaluationRecords({}, relationshipsToOmit),
    assetConditionEvaluationsForEvaluationId:
      overrides && overrides.hasOwnProperty('assetConditionEvaluationsForEvaluationId')
        ? overrides.assetConditionEvaluationsForEvaluationId!
        : relationshipsToOmit.has('AssetConditionEvaluationRecords')
          ? ({} as AssetConditionEvaluationRecords)
          : buildAssetConditionEvaluationRecords({}, relationshipsToOmit),
    assetNodeAdditionalRequiredKeys:
      overrides && overrides.hasOwnProperty('assetNodeAdditionalRequiredKeys')
        ? overrides.assetNodeAdditionalRequiredKeys!
        : [],
    assetNodeDefinitionCollisions:
      overrides && overrides.hasOwnProperty('assetNodeDefinitionCollisions')
        ? overrides.assetNodeDefinitionCollisions!
        : [],
    assetNodeOrError:
      overrides && overrides.hasOwnProperty('assetNodeOrError')
        ? overrides.assetNodeOrError!
        : relationshipsToOmit.has('AssetNode')
          ? ({} as AssetNode)
          : buildAssetNode({}, relationshipsToOmit),
    assetNodes: overrides && overrides.hasOwnProperty('assetNodes') ? overrides.assetNodes! : [],
    assetOrError:
      overrides && overrides.hasOwnProperty('assetOrError')
        ? overrides.assetOrError!
        : relationshipsToOmit.has('Asset')
          ? ({} as Asset)
          : buildAsset({}, relationshipsToOmit),
    assetRecordsOrError:
      overrides && overrides.hasOwnProperty('assetRecordsOrError')
        ? overrides.assetRecordsOrError!
        : relationshipsToOmit.has('AssetRecordConnection')
          ? ({} as AssetRecordConnection)
          : buildAssetRecordConnection({}, relationshipsToOmit),
    assetsLatestInfo:
      overrides && overrides.hasOwnProperty('assetsLatestInfo') ? overrides.assetsLatestInfo! : [],
    assetsOrError:
      overrides && overrides.hasOwnProperty('assetsOrError')
        ? overrides.assetsOrError!
        : relationshipsToOmit.has('AssetConnection')
          ? ({} as AssetConnection)
          : buildAssetConnection({}, relationshipsToOmit),
    autoMaterializeAssetEvaluationsOrError:
      overrides && overrides.hasOwnProperty('autoMaterializeAssetEvaluationsOrError')
        ? overrides.autoMaterializeAssetEvaluationsOrError!
        : relationshipsToOmit.has('AutoMaterializeAssetEvaluationNeedsMigrationError')
          ? ({} as AutoMaterializeAssetEvaluationNeedsMigrationError)
          : buildAutoMaterializeAssetEvaluationNeedsMigrationError({}, relationshipsToOmit),
    autoMaterializeEvaluationsForEvaluationId:
      overrides && overrides.hasOwnProperty('autoMaterializeEvaluationsForEvaluationId')
        ? overrides.autoMaterializeEvaluationsForEvaluationId!
        : relationshipsToOmit.has('AutoMaterializeAssetEvaluationNeedsMigrationError')
          ? ({} as AutoMaterializeAssetEvaluationNeedsMigrationError)
          : buildAutoMaterializeAssetEvaluationNeedsMigrationError({}, relationshipsToOmit),
    autoMaterializeTicks:
      overrides && overrides.hasOwnProperty('autoMaterializeTicks')
        ? overrides.autoMaterializeTicks!
        : [],
    canBulkTerminate:
      overrides && overrides.hasOwnProperty('canBulkTerminate')
        ? overrides.canBulkTerminate!
        : false,
    capturedLogs:
      overrides && overrides.hasOwnProperty('capturedLogs')
        ? overrides.capturedLogs!
        : relationshipsToOmit.has('CapturedLogs')
          ? ({} as CapturedLogs)
          : buildCapturedLogs({}, relationshipsToOmit),
    capturedLogsMetadata:
      overrides && overrides.hasOwnProperty('capturedLogsMetadata')
        ? overrides.capturedLogsMetadata!
        : relationshipsToOmit.has('CapturedLogsMetadata')
          ? ({} as CapturedLogsMetadata)
          : buildCapturedLogsMetadata({}, relationshipsToOmit),
    componentTypesForLocationOrError:
      overrides && overrides.hasOwnProperty('componentTypesForLocationOrError')
        ? overrides.componentTypesForLocationOrError!
        : relationshipsToOmit.has('ComponentTypes')
          ? ({} as ComponentTypes)
          : buildComponentTypes({}, relationshipsToOmit),
    componentsForLocationOrError:
      overrides && overrides.hasOwnProperty('componentsForLocationOrError')
        ? overrides.componentsForLocationOrError!
        : relationshipsToOmit.has('Components')
          ? ({} as Components)
          : buildComponents({}, relationshipsToOmit),
    executionPlanOrError:
      overrides && overrides.hasOwnProperty('executionPlanOrError')
        ? overrides.executionPlanOrError!
        : relationshipsToOmit.has('ExecutionPlan')
          ? ({} as ExecutionPlan)
          : buildExecutionPlan({}, relationshipsToOmit),
    graphOrError:
      overrides && overrides.hasOwnProperty('graphOrError')
        ? overrides.graphOrError!
        : relationshipsToOmit.has('Graph')
          ? ({} as Graph)
          : buildGraph({}, relationshipsToOmit),
    instance:
      overrides && overrides.hasOwnProperty('instance')
        ? overrides.instance!
        : relationshipsToOmit.has('Instance')
          ? ({} as Instance)
          : buildInstance({}, relationshipsToOmit),
    instigationStateOrError:
      overrides && overrides.hasOwnProperty('instigationStateOrError')
        ? overrides.instigationStateOrError!
        : relationshipsToOmit.has('InstigationState')
          ? ({} as InstigationState)
          : buildInstigationState({}, relationshipsToOmit),
    instigationStatesOrError:
      overrides && overrides.hasOwnProperty('instigationStatesOrError')
        ? overrides.instigationStatesOrError!
        : relationshipsToOmit.has('InstigationStates')
          ? ({} as InstigationStates)
          : buildInstigationStates({}, relationshipsToOmit),
    isPipelineConfigValid:
      overrides && overrides.hasOwnProperty('isPipelineConfigValid')
        ? overrides.isPipelineConfigValid!
        : relationshipsToOmit.has('InvalidSubsetError')
          ? ({} as InvalidSubsetError)
          : buildInvalidSubsetError({}, relationshipsToOmit),
    latestDefsStateInfo:
      overrides && overrides.hasOwnProperty('latestDefsStateInfo')
        ? overrides.latestDefsStateInfo!
        : relationshipsToOmit.has('DefsStateInfo')
          ? ({} as DefsStateInfo)
          : buildDefsStateInfo({}, relationshipsToOmit),
    locationStatusesOrError:
      overrides && overrides.hasOwnProperty('locationStatusesOrError')
        ? overrides.locationStatusesOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    logsForRun:
      overrides && overrides.hasOwnProperty('logsForRun')
        ? overrides.logsForRun!
        : relationshipsToOmit.has('EventConnection')
          ? ({} as EventConnection)
          : buildEventConnection({}, relationshipsToOmit),
    partitionBackfillOrError:
      overrides && overrides.hasOwnProperty('partitionBackfillOrError')
        ? overrides.partitionBackfillOrError!
        : relationshipsToOmit.has('BackfillNotFoundError')
          ? ({} as BackfillNotFoundError)
          : buildBackfillNotFoundError({}, relationshipsToOmit),
    partitionBackfillsOrError:
      overrides && overrides.hasOwnProperty('partitionBackfillsOrError')
        ? overrides.partitionBackfillsOrError!
        : relationshipsToOmit.has('PartitionBackfills')
          ? ({} as PartitionBackfills)
          : buildPartitionBackfills({}, relationshipsToOmit),
    partitionSetOrError:
      overrides && overrides.hasOwnProperty('partitionSetOrError')
        ? overrides.partitionSetOrError!
        : relationshipsToOmit.has('PartitionSet')
          ? ({} as PartitionSet)
          : buildPartitionSet({}, relationshipsToOmit),
    partitionSetsOrError:
      overrides && overrides.hasOwnProperty('partitionSetsOrError')
        ? overrides.partitionSetsOrError!
        : relationshipsToOmit.has('PartitionSets')
          ? ({} as PartitionSets)
          : buildPartitionSets({}, relationshipsToOmit),
    permissions: overrides && overrides.hasOwnProperty('permissions') ? overrides.permissions! : [],
    pipelineOrError:
      overrides && overrides.hasOwnProperty('pipelineOrError')
        ? overrides.pipelineOrError!
        : relationshipsToOmit.has('InvalidSubsetError')
          ? ({} as InvalidSubsetError)
          : buildInvalidSubsetError({}, relationshipsToOmit),
    pipelineRunOrError:
      overrides && overrides.hasOwnProperty('pipelineRunOrError')
        ? overrides.pipelineRunOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    pipelineRunsOrError:
      overrides && overrides.hasOwnProperty('pipelineRunsOrError')
        ? overrides.pipelineRunsOrError!
        : relationshipsToOmit.has('InvalidPipelineRunsFilterError')
          ? ({} as InvalidPipelineRunsFilterError)
          : buildInvalidPipelineRunsFilterError({}, relationshipsToOmit),
    pipelineSnapshotOrError:
      overrides && overrides.hasOwnProperty('pipelineSnapshotOrError')
        ? overrides.pipelineSnapshotOrError!
        : relationshipsToOmit.has('PipelineNotFoundError')
          ? ({} as PipelineNotFoundError)
          : buildPipelineNotFoundError({}, relationshipsToOmit),
    repositoriesOrError:
      overrides && overrides.hasOwnProperty('repositoriesOrError')
        ? overrides.repositoriesOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    repositoryOrError:
      overrides && overrides.hasOwnProperty('repositoryOrError')
        ? overrides.repositoryOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    resourcesOrError:
      overrides && overrides.hasOwnProperty('resourcesOrError')
        ? overrides.resourcesOrError!
        : relationshipsToOmit.has('InvalidSubsetError')
          ? ({} as InvalidSubsetError)
          : buildInvalidSubsetError({}, relationshipsToOmit),
    runConfigSchemaOrError:
      overrides && overrides.hasOwnProperty('runConfigSchemaOrError')
        ? overrides.runConfigSchemaOrError!
        : relationshipsToOmit.has('InvalidSubsetError')
          ? ({} as InvalidSubsetError)
          : buildInvalidSubsetError({}, relationshipsToOmit),
    runGroupOrError:
      overrides && overrides.hasOwnProperty('runGroupOrError')
        ? overrides.runGroupOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    runIdsOrError:
      overrides && overrides.hasOwnProperty('runIdsOrError')
        ? overrides.runIdsOrError!
        : relationshipsToOmit.has('InvalidPipelineRunsFilterError')
          ? ({} as InvalidPipelineRunsFilterError)
          : buildInvalidPipelineRunsFilterError({}, relationshipsToOmit),
    runOrError:
      overrides && overrides.hasOwnProperty('runOrError')
        ? overrides.runOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    runTagKeysOrError:
      overrides && overrides.hasOwnProperty('runTagKeysOrError')
        ? overrides.runTagKeysOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    runTagsOrError:
      overrides && overrides.hasOwnProperty('runTagsOrError')
        ? overrides.runTagsOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    runsFeedCountOrError:
      overrides && overrides.hasOwnProperty('runsFeedCountOrError')
        ? overrides.runsFeedCountOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    runsFeedOrError:
      overrides && overrides.hasOwnProperty('runsFeedOrError')
        ? overrides.runsFeedOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    runsOrError:
      overrides && overrides.hasOwnProperty('runsOrError')
        ? overrides.runsOrError!
        : relationshipsToOmit.has('InvalidPipelineRunsFilterError')
          ? ({} as InvalidPipelineRunsFilterError)
          : buildInvalidPipelineRunsFilterError({}, relationshipsToOmit),
    scheduleOrError:
      overrides && overrides.hasOwnProperty('scheduleOrError')
        ? overrides.scheduleOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    scheduler:
      overrides && overrides.hasOwnProperty('scheduler')
        ? overrides.scheduler!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    schedulesOrError:
      overrides && overrides.hasOwnProperty('schedulesOrError')
        ? overrides.schedulesOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    sensorOrError:
      overrides && overrides.hasOwnProperty('sensorOrError')
        ? overrides.sensorOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    sensorsOrError:
      overrides && overrides.hasOwnProperty('sensorsOrError')
        ? overrides.sensorsOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    shouldShowNux:
      overrides && overrides.hasOwnProperty('shouldShowNux') ? overrides.shouldShowNux! : false,
    test:
      overrides && overrides.hasOwnProperty('test')
        ? overrides.test!
        : relationshipsToOmit.has('TestFields')
          ? ({} as TestFields)
          : buildTestFields({}, relationshipsToOmit),
    topLevelResourceDetailsOrError:
      overrides && overrides.hasOwnProperty('topLevelResourceDetailsOrError')
        ? overrides.topLevelResourceDetailsOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    truePartitionsForAutomationConditionEvaluationNode:
      overrides && overrides.hasOwnProperty('truePartitionsForAutomationConditionEvaluationNode')
        ? overrides.truePartitionsForAutomationConditionEvaluationNode!
        : [],
    utilizedEnvVarsOrError:
      overrides && overrides.hasOwnProperty('utilizedEnvVarsOrError')
        ? overrides.utilizedEnvVarsOrError!
        : relationshipsToOmit.has('EnvVarWithConsumersList')
          ? ({} as EnvVarWithConsumersList)
          : buildEnvVarWithConsumersList({}, relationshipsToOmit),
    version: overrides && overrides.hasOwnProperty('version') ? overrides.version! : 'vesper',
    workspaceLocationEntryOrError:
      overrides && overrides.hasOwnProperty('workspaceLocationEntryOrError')
        ? overrides.workspaceLocationEntryOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    workspaceOrError:
      overrides && overrides.hasOwnProperty('workspaceOrError')
        ? overrides.workspaceOrError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildReexecutionParams = (
  overrides?: Partial<ReexecutionParams>,
  _relationshipsToOmit: Set<string> = new Set(),
): ReexecutionParams => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ReexecutionParams');
  return {
    extraTags: overrides && overrides.hasOwnProperty('extraTags') ? overrides.extraTags! : [],
    parentRunId:
      overrides && overrides.hasOwnProperty('parentRunId') ? overrides.parentRunId! : 'molestias',
    strategy:
      overrides && overrides.hasOwnProperty('strategy')
        ? overrides.strategy!
        : ReexecutionStrategy.ALL_STEPS,
    useParentRunTags:
      overrides && overrides.hasOwnProperty('useParentRunTags')
        ? overrides.useParentRunTags!
        : false,
  };
};

export const buildRefreshComponentStateAccepted = (
  overrides?: Partial<RefreshComponentStateAccepted>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RefreshComponentStateAccepted'} & RefreshComponentStateAccepted => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RefreshComponentStateAccepted');
  return {
    __typename: 'RefreshComponentStateAccepted',
    defsStateKey:
      overrides && overrides.hasOwnProperty('defsStateKey') ? overrides.defsStateKey! : 'adicio',
    locationName:
      overrides && overrides.hasOwnProperty('locationName') ? overrides.locationName! : 'cultellus',
  };
};

export const buildRefreshComponentStateError = (
  overrides?: Partial<RefreshComponentStateError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RefreshComponentStateError'} & RefreshComponentStateError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RefreshComponentStateError');
  return {
    __typename: 'RefreshComponentStateError',
    defsStateKey:
      overrides && overrides.hasOwnProperty('defsStateKey') ? overrides.defsStateKey! : 'sufficio',
    locationName:
      overrides && overrides.hasOwnProperty('locationName') ? overrides.locationName! : 'delibero',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'vicinus',
  };
};

export const buildRefreshComponentStateSuccess = (
  overrides?: Partial<RefreshComponentStateSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RefreshComponentStateSuccess'} & RefreshComponentStateSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RefreshComponentStateSuccess');
  return {
    __typename: 'RefreshComponentStateSuccess',
    component:
      overrides && overrides.hasOwnProperty('component')
        ? overrides.component!
        : relationshipsToOmit.has('Component')
          ? ({} as Component)
          : buildComponent({}, relationshipsToOmit),
  };
};

export const buildRegularConfigType = (
  overrides?: Partial<RegularConfigType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RegularConfigType'} & RegularConfigType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RegularConfigType');
  return {
    __typename: 'RegularConfigType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'vallum',
    givenName:
      overrides && overrides.hasOwnProperty('givenName') ? overrides.givenName! : 'varietas',
    isSelector: overrides && overrides.hasOwnProperty('isSelector') ? overrides.isSelector! : false,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'corroboro',
    recursiveConfigTypes:
      overrides && overrides.hasOwnProperty('recursiveConfigTypes')
        ? overrides.recursiveConfigTypes!
        : [],
    typeParamKeys:
      overrides && overrides.hasOwnProperty('typeParamKeys') ? overrides.typeParamKeys! : [],
  };
};

export const buildRegularDagsterType = (
  overrides?: Partial<RegularDagsterType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RegularDagsterType'} & RegularDagsterType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RegularDagsterType');
  return {
    __typename: 'RegularDagsterType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'valetudo',
    displayName:
      overrides && overrides.hasOwnProperty('displayName') ? overrides.displayName! : 'solus',
    innerTypes: overrides && overrides.hasOwnProperty('innerTypes') ? overrides.innerTypes! : [],
    inputSchemaType:
      overrides && overrides.hasOwnProperty('inputSchemaType')
        ? overrides.inputSchemaType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    isBuiltin: overrides && overrides.hasOwnProperty('isBuiltin') ? overrides.isBuiltin! : true,
    isList: overrides && overrides.hasOwnProperty('isList') ? overrides.isList! : false,
    isNothing: overrides && overrides.hasOwnProperty('isNothing') ? overrides.isNothing! : false,
    isNullable: overrides && overrides.hasOwnProperty('isNullable') ? overrides.isNullable! : true,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'votum',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'avarus',
    outputSchemaType:
      overrides && overrides.hasOwnProperty('outputSchemaType')
        ? overrides.outputSchemaType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
  };
};

export const buildReloadNotSupported = (
  overrides?: Partial<ReloadNotSupported>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ReloadNotSupported'} & ReloadNotSupported => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ReloadNotSupported');
  return {
    __typename: 'ReloadNotSupported',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'arto',
  };
};

export const buildReloadRepositoryLocationMutation = (
  overrides?: Partial<ReloadRepositoryLocationMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ReloadRepositoryLocationMutation'} & ReloadRepositoryLocationMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ReloadRepositoryLocationMutation');
  return {
    __typename: 'ReloadRepositoryLocationMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildReloadWorkspaceMutation = (
  overrides?: Partial<ReloadWorkspaceMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ReloadWorkspaceMutation'} & ReloadWorkspaceMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ReloadWorkspaceMutation');
  return {
    __typename: 'ReloadWorkspaceMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildReportAssetCheckEvaluationsParams = (
  overrides?: Partial<ReportAssetCheckEvaluationsParams>,
  _relationshipsToOmit: Set<string> = new Set(),
): ReportAssetCheckEvaluationsParams => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ReportAssetCheckEvaluationsParams');
  return {
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKeyInput')
          ? ({} as AssetKeyInput)
          : buildAssetKeyInput({}, relationshipsToOmit),
    checkName:
      overrides && overrides.hasOwnProperty('checkName') ? overrides.checkName! : 'absconditus',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'ustilo',
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
    passed: overrides && overrides.hasOwnProperty('passed') ? overrides.passed! : true,
    serializedMetadata:
      overrides && overrides.hasOwnProperty('serializedMetadata')
        ? overrides.serializedMetadata!
        : 'auctor',
    severity:
      overrides && overrides.hasOwnProperty('severity')
        ? overrides.severity!
        : AssetCheckSeverity.ERROR,
  };
};

export const buildReportAssetCheckEvaluationsSuccess = (
  overrides?: Partial<ReportAssetCheckEvaluationsSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ReportAssetCheckEvaluationsSuccess'} & ReportAssetCheckEvaluationsSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ReportAssetCheckEvaluationsSuccess');
  return {
    __typename: 'ReportAssetCheckEvaluationsSuccess',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    checkName: overrides && overrides.hasOwnProperty('checkName') ? overrides.checkName! : 'tres',
  };
};

export const buildReportRunlessAssetEventsParams = (
  overrides?: Partial<ReportRunlessAssetEventsParams>,
  _relationshipsToOmit: Set<string> = new Set(),
): ReportRunlessAssetEventsParams => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ReportRunlessAssetEventsParams');
  return {
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKeyInput')
          ? ({} as AssetKeyInput)
          : buildAssetKeyInput({}, relationshipsToOmit),
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'deripio',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : AssetEventType.ASSET_MATERIALIZATION,
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
  };
};

export const buildReportRunlessAssetEventsSuccess = (
  overrides?: Partial<ReportRunlessAssetEventsSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ReportRunlessAssetEventsSuccess'} & ReportRunlessAssetEventsSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ReportRunlessAssetEventsSuccess');
  return {
    __typename: 'ReportRunlessAssetEventsSuccess',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
  };
};

export const buildRepository = (
  overrides?: Partial<Repository>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Repository'} & Repository => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Repository');
  return {
    __typename: 'Repository',
    allTopLevelResourceDetails:
      overrides && overrides.hasOwnProperty('allTopLevelResourceDetails')
        ? overrides.allTopLevelResourceDetails!
        : [],
    assetGroups: overrides && overrides.hasOwnProperty('assetGroups') ? overrides.assetGroups! : [],
    assetManifest:
      overrides && overrides.hasOwnProperty('assetManifest')
        ? overrides.assetManifest!
        : JSON.stringify({}),
    assetNodes: overrides && overrides.hasOwnProperty('assetNodes') ? overrides.assetNodes! : [],
    assetNodesConnection:
      overrides && overrides.hasOwnProperty('assetNodesConnection')
        ? overrides.assetNodesConnection!
        : relationshipsToOmit.has('AssetNodeConnection')
          ? ({} as AssetNodeConnection)
          : buildAssetNodeConnection({}, relationshipsToOmit),
    displayMetadata:
      overrides && overrides.hasOwnProperty('displayMetadata') ? overrides.displayMetadata! : [],
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'f784f15b-369a-4fcf-ad4e-3f3ffb988995',
    jobs: overrides && overrides.hasOwnProperty('jobs') ? overrides.jobs! : [],
    location:
      overrides && overrides.hasOwnProperty('location')
        ? overrides.location!
        : relationshipsToOmit.has('RepositoryLocation')
          ? ({} as RepositoryLocation)
          : buildRepositoryLocation({}, relationshipsToOmit),
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'atque',
    origin:
      overrides && overrides.hasOwnProperty('origin')
        ? overrides.origin!
        : relationshipsToOmit.has('RepositoryOrigin')
          ? ({} as RepositoryOrigin)
          : buildRepositoryOrigin({}, relationshipsToOmit),
    partitionSets:
      overrides && overrides.hasOwnProperty('partitionSets') ? overrides.partitionSets! : [],
    pipelines: overrides && overrides.hasOwnProperty('pipelines') ? overrides.pipelines! : [],
    schedules: overrides && overrides.hasOwnProperty('schedules') ? overrides.schedules! : [],
    sensors: overrides && overrides.hasOwnProperty('sensors') ? overrides.sensors! : [],
    usedSolid:
      overrides && overrides.hasOwnProperty('usedSolid')
        ? overrides.usedSolid!
        : relationshipsToOmit.has('UsedSolid')
          ? ({} as UsedSolid)
          : buildUsedSolid({}, relationshipsToOmit),
    usedSolids: overrides && overrides.hasOwnProperty('usedSolids') ? overrides.usedSolids! : [],
  };
};

export const buildRepositoryConnection = (
  overrides?: Partial<RepositoryConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RepositoryConnection'} & RepositoryConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RepositoryConnection');
  return {
    __typename: 'RepositoryConnection',
    nodes: overrides && overrides.hasOwnProperty('nodes') ? overrides.nodes! : [],
  };
};

export const buildRepositoryLocation = (
  overrides?: Partial<RepositoryLocation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RepositoryLocation'} & RepositoryLocation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RepositoryLocation');
  return {
    __typename: 'RepositoryLocation',
    dagsterLibraryVersions:
      overrides && overrides.hasOwnProperty('dagsterLibraryVersions')
        ? overrides.dagsterLibraryVersions!
        : [],
    environmentPath:
      overrides && overrides.hasOwnProperty('environmentPath')
        ? overrides.environmentPath!
        : 'amplus',
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'f3c0be51-c5b0-4b5a-a496-92244ab283c5',
    isReloadSupported:
      overrides && overrides.hasOwnProperty('isReloadSupported')
        ? overrides.isReloadSupported!
        : false,
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'canis',
    repositories:
      overrides && overrides.hasOwnProperty('repositories') ? overrides.repositories! : [],
    serverId: overrides && overrides.hasOwnProperty('serverId') ? overrides.serverId! : 'tristis',
  };
};

export const buildRepositoryLocationNotFound = (
  overrides?: Partial<RepositoryLocationNotFound>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RepositoryLocationNotFound'} & RepositoryLocationNotFound => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RepositoryLocationNotFound');
  return {
    __typename: 'RepositoryLocationNotFound',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'facilis',
  };
};

export const buildRepositoryMetadata = (
  overrides?: Partial<RepositoryMetadata>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RepositoryMetadata'} & RepositoryMetadata => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RepositoryMetadata');
  return {
    __typename: 'RepositoryMetadata',
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'vomica',
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : 'paens',
  };
};

export const buildRepositoryNotFoundError = (
  overrides?: Partial<RepositoryNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RepositoryNotFoundError'} & RepositoryNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RepositoryNotFoundError');
  return {
    __typename: 'RepositoryNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'voluptas',
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'comedo',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'cupiditas',
  };
};

export const buildRepositoryOrigin = (
  overrides?: Partial<RepositoryOrigin>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RepositoryOrigin'} & RepositoryOrigin => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RepositoryOrigin');
  return {
    __typename: 'RepositoryOrigin',
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'aperio',
    repositoryLocationMetadata:
      overrides && overrides.hasOwnProperty('repositoryLocationMetadata')
        ? overrides.repositoryLocationMetadata!
        : [],
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'apostolus',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'antiquus',
  };
};

export const buildRepositorySelector = (
  overrides?: Partial<RepositorySelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): RepositorySelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RepositorySelector');
  return {
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'temeritas',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'combibo',
  };
};

export const buildRequestedMaterializationsForAsset = (
  overrides?: Partial<RequestedMaterializationsForAsset>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RequestedMaterializationsForAsset'} & RequestedMaterializationsForAsset => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RequestedMaterializationsForAsset');
  return {
    __typename: 'RequestedMaterializationsForAsset',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
  };
};

export const buildRequestedRunsForJob = (
  overrides?: Partial<RequestedRunsForJob>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RequestedRunsForJob'} & RequestedRunsForJob => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RequestedRunsForJob');
  return {
    __typename: 'RequestedRunsForJob',
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'atqui',
    partitionKeys:
      overrides && overrides.hasOwnProperty('partitionKeys') ? overrides.partitionKeys! : [],
  };
};

export const buildResetScheduleMutation = (
  overrides?: Partial<ResetScheduleMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResetScheduleMutation'} & ResetScheduleMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResetScheduleMutation');
  return {
    __typename: 'ResetScheduleMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildResetSensorMutation = (
  overrides?: Partial<ResetSensorMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResetSensorMutation'} & ResetSensorMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResetSensorMutation');
  return {
    __typename: 'ResetSensorMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildResource = (
  overrides?: Partial<Resource>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Resource'} & Resource => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Resource');
  return {
    __typename: 'Resource',
    configField:
      overrides && overrides.hasOwnProperty('configField')
        ? overrides.configField!
        : relationshipsToOmit.has('ConfigTypeField')
          ? ({} as ConfigTypeField)
          : buildConfigTypeField({}, relationshipsToOmit),
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'abundans',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'qui',
  };
};

export const buildResourceConnection = (
  overrides?: Partial<ResourceConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResourceConnection'} & ResourceConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResourceConnection');
  return {
    __typename: 'ResourceConnection',
    resources: overrides && overrides.hasOwnProperty('resources') ? overrides.resources! : [],
  };
};

export const buildResourceDetails = (
  overrides?: Partial<ResourceDetails>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResourceDetails'} & ResourceDetails => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResourceDetails');
  return {
    __typename: 'ResourceDetails',
    assetKeysUsing:
      overrides && overrides.hasOwnProperty('assetKeysUsing') ? overrides.assetKeysUsing! : [],
    configFields:
      overrides && overrides.hasOwnProperty('configFields') ? overrides.configFields! : [],
    configuredValues:
      overrides && overrides.hasOwnProperty('configuredValues') ? overrides.configuredValues! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'delectatio',
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'commemoro',
    isTopLevel: overrides && overrides.hasOwnProperty('isTopLevel') ? overrides.isTopLevel! : false,
    jobsOpsUsing:
      overrides && overrides.hasOwnProperty('jobsOpsUsing') ? overrides.jobsOpsUsing! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'degusto',
    nestedResources:
      overrides && overrides.hasOwnProperty('nestedResources') ? overrides.nestedResources! : [],
    parentResources:
      overrides && overrides.hasOwnProperty('parentResources') ? overrides.parentResources! : [],
    resourceType:
      overrides && overrides.hasOwnProperty('resourceType') ? overrides.resourceType! : 'angustus',
    schedulesUsing:
      overrides && overrides.hasOwnProperty('schedulesUsing') ? overrides.schedulesUsing! : [],
    sensorsUsing:
      overrides && overrides.hasOwnProperty('sensorsUsing') ? overrides.sensorsUsing! : [],
  };
};

export const buildResourceDetailsList = (
  overrides?: Partial<ResourceDetailsList>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResourceDetailsList'} & ResourceDetailsList => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResourceDetailsList');
  return {
    __typename: 'ResourceDetailsList',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildResourceInitFailureEvent = (
  overrides?: Partial<ResourceInitFailureEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResourceInitFailureEvent'} & ResourceInitFailureEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResourceInitFailureEvent');
  return {
    __typename: 'ResourceInitFailureEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'commodi',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'pariatur',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    markerEnd:
      overrides && overrides.hasOwnProperty('markerEnd') ? overrides.markerEnd! : 'viridis',
    markerStart:
      overrides && overrides.hasOwnProperty('markerStart') ? overrides.markerStart! : 'tero',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'abstergo',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'charisma',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'rem',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'occaecati',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'quia',
  };
};

export const buildResourceInitStartedEvent = (
  overrides?: Partial<ResourceInitStartedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResourceInitStartedEvent'} & ResourceInitStartedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResourceInitStartedEvent');
  return {
    __typename: 'ResourceInitStartedEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'advoco',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'callide',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    markerEnd:
      overrides && overrides.hasOwnProperty('markerEnd') ? overrides.markerEnd! : 'benigne',
    markerStart:
      overrides && overrides.hasOwnProperty('markerStart') ? overrides.markerStart! : 'decet',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'quisquam',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'vobis',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'antiquus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'uxor',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'modi',
  };
};

export const buildResourceInitSuccessEvent = (
  overrides?: Partial<ResourceInitSuccessEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResourceInitSuccessEvent'} & ResourceInitSuccessEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResourceInitSuccessEvent');
  return {
    __typename: 'ResourceInitSuccessEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'traho',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'triumphus',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    markerEnd:
      overrides && overrides.hasOwnProperty('markerEnd') ? overrides.markerEnd! : 'tubineus',
    markerStart:
      overrides && overrides.hasOwnProperty('markerStart') ? overrides.markerStart! : 'vesper',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'fugit',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'qui',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'arcus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'optio',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'vere',
  };
};

export const buildResourceNotFoundError = (
  overrides?: Partial<ResourceNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResourceNotFoundError'} & ResourceNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResourceNotFoundError');
  return {
    __typename: 'ResourceNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'tumultus',
    resourceName:
      overrides && overrides.hasOwnProperty('resourceName') ? overrides.resourceName! : 'creptio',
  };
};

export const buildResourceRequirement = (
  overrides?: Partial<ResourceRequirement>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResourceRequirement'} & ResourceRequirement => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResourceRequirement');
  return {
    __typename: 'ResourceRequirement',
    resourceKey:
      overrides && overrides.hasOwnProperty('resourceKey') ? overrides.resourceKey! : 'ullam',
  };
};

export const buildResourceSelector = (
  overrides?: Partial<ResourceSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): ResourceSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResourceSelector');
  return {
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'corrupti',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'aegrus',
    resourceName:
      overrides && overrides.hasOwnProperty('resourceName') ? overrides.resourceName! : 'patruus',
  };
};

export const buildResumeBackfillSuccess = (
  overrides?: Partial<ResumeBackfillSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ResumeBackfillSuccess'} & ResumeBackfillSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ResumeBackfillSuccess');
  return {
    __typename: 'ResumeBackfillSuccess',
    backfillId:
      overrides && overrides.hasOwnProperty('backfillId') ? overrides.backfillId! : 'dolorum',
  };
};

export const buildRun = (
  overrides?: Partial<Run>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Run'} & Run => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Run');
  return {
    __typename: 'Run',
    allPools: overrides && overrides.hasOwnProperty('allPools') ? overrides.allPools! : [],
    assetCheckSelection:
      overrides && overrides.hasOwnProperty('assetCheckSelection')
        ? overrides.assetCheckSelection!
        : [],
    assetCheckSelectionCount:
      overrides && overrides.hasOwnProperty('assetCheckSelectionCount')
        ? overrides.assetCheckSelectionCount!
        : 565,
    assetChecks: overrides && overrides.hasOwnProperty('assetChecks') ? overrides.assetChecks! : [],
    assetMaterializations:
      overrides && overrides.hasOwnProperty('assetMaterializations')
        ? overrides.assetMaterializations!
        : [],
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection') ? overrides.assetSelection! : [],
    assetSelectionCount:
      overrides && overrides.hasOwnProperty('assetSelectionCount')
        ? overrides.assetSelectionCount!
        : 5600,
    assets: overrides && overrides.hasOwnProperty('assets') ? overrides.assets! : [],
    canTerminate:
      overrides && overrides.hasOwnProperty('canTerminate') ? overrides.canTerminate! : false,
    capturedLogs:
      overrides && overrides.hasOwnProperty('capturedLogs')
        ? overrides.capturedLogs!
        : relationshipsToOmit.has('CapturedLogs')
          ? ({} as CapturedLogs)
          : buildCapturedLogs({}, relationshipsToOmit),
    creationTime:
      overrides && overrides.hasOwnProperty('creationTime') ? overrides.creationTime! : 6,
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 7.1,
    eventConnection:
      overrides && overrides.hasOwnProperty('eventConnection')
        ? overrides.eventConnection!
        : relationshipsToOmit.has('EventConnection')
          ? ({} as EventConnection)
          : buildEventConnection({}, relationshipsToOmit),
    executionPlan:
      overrides && overrides.hasOwnProperty('executionPlan')
        ? overrides.executionPlan!
        : relationshipsToOmit.has('ExecutionPlan')
          ? ({} as ExecutionPlan)
          : buildExecutionPlan({}, relationshipsToOmit),
    externalJobSource:
      overrides && overrides.hasOwnProperty('externalJobSource')
        ? overrides.externalJobSource!
        : 'molestiae',
    hasConcurrencyKeySlots:
      overrides && overrides.hasOwnProperty('hasConcurrencyKeySlots')
        ? overrides.hasConcurrencyKeySlots!
        : true,
    hasDeletePermission:
      overrides && overrides.hasOwnProperty('hasDeletePermission')
        ? overrides.hasDeletePermission!
        : false,
    hasReExecutePermission:
      overrides && overrides.hasOwnProperty('hasReExecutePermission')
        ? overrides.hasReExecutePermission!
        : true,
    hasRunMetricsEnabled:
      overrides && overrides.hasOwnProperty('hasRunMetricsEnabled')
        ? overrides.hasRunMetricsEnabled!
        : false,
    hasTerminatePermission:
      overrides && overrides.hasOwnProperty('hasTerminatePermission')
        ? overrides.hasTerminatePermission!
        : true,
    hasUnconstrainedRootNodes:
      overrides && overrides.hasOwnProperty('hasUnconstrainedRootNodes')
        ? overrides.hasUnconstrainedRootNodes!
        : true,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '0271964f-e23e-4e9b-8544-86a81122fbb1',
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'voluntarius',
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'confido',
    parentPipelineSnapshotId:
      overrides && overrides.hasOwnProperty('parentPipelineSnapshotId')
        ? overrides.parentPipelineSnapshotId!
        : 'studio',
    parentRunId:
      overrides && overrides.hasOwnProperty('parentRunId') ? overrides.parentRunId! : 'caecus',
    pipeline:
      overrides && overrides.hasOwnProperty('pipeline')
        ? overrides.pipeline!
        : (relationshipsToOmit.has('PipelineSnapshot')
            ? ({} as PipelineSnapshot)
            : buildPipelineSnapshot({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('UnknownPipeline')
            ? ({} as UnknownPipeline)
            : buildUnknownPipeline({}, relationshipsToOmit)),
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'cerno',
    pipelineSnapshotId:
      overrides && overrides.hasOwnProperty('pipelineSnapshotId')
        ? overrides.pipelineSnapshotId!
        : 'sublime',
    repositoryOrigin:
      overrides && overrides.hasOwnProperty('repositoryOrigin')
        ? overrides.repositoryOrigin!
        : relationshipsToOmit.has('RepositoryOrigin')
          ? ({} as RepositoryOrigin)
          : buildRepositoryOrigin({}, relationshipsToOmit),
    resolvedOpSelection:
      overrides && overrides.hasOwnProperty('resolvedOpSelection')
        ? overrides.resolvedOpSelection!
        : [],
    rootConcurrencyKeys:
      overrides && overrides.hasOwnProperty('rootConcurrencyKeys')
        ? overrides.rootConcurrencyKeys!
        : [],
    rootRunId:
      overrides && overrides.hasOwnProperty('rootRunId') ? overrides.rootRunId! : 'amplitudo',
    runConfig:
      overrides && overrides.hasOwnProperty('runConfig')
        ? overrides.runConfig!
        : JSON.stringify({}),
    runConfigYaml:
      overrides && overrides.hasOwnProperty('runConfigYaml') ? overrides.runConfigYaml! : 'velut',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'quidem',
    runStatus:
      overrides && overrides.hasOwnProperty('runStatus')
        ? overrides.runStatus!
        : RunStatus.CANCELED,
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 2.5,
    stats:
      overrides && overrides.hasOwnProperty('stats')
        ? overrides.stats!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    status:
      overrides && overrides.hasOwnProperty('status') ? overrides.status! : RunStatus.CANCELED,
    stepKeysToExecute:
      overrides && overrides.hasOwnProperty('stepKeysToExecute')
        ? overrides.stepKeysToExecute!
        : [],
    stepStats: overrides && overrides.hasOwnProperty('stepStats') ? overrides.stepStats! : [],
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    updateTime: overrides && overrides.hasOwnProperty('updateTime') ? overrides.updateTime! : 0,
  };
};

export const buildRunCanceledEvent = (
  overrides?: Partial<RunCanceledEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunCanceledEvent'} & RunCanceledEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunCanceledEvent');
  return {
    __typename: 'RunCanceledEvent',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'balbus',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'caterva',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'adduco',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'super',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'vivo',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'sordeo',
  };
};

export const buildRunCancelingEvent = (
  overrides?: Partial<RunCancelingEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunCancelingEvent'} & RunCancelingEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunCancelingEvent');
  return {
    __typename: 'RunCancelingEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'labore',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'clibanus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'tabernus',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'conicio',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'tredecim',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'virtus',
  };
};

export const buildRunConfigSchema = (
  overrides?: Partial<RunConfigSchema>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunConfigSchema'} & RunConfigSchema => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunConfigSchema');
  return {
    __typename: 'RunConfigSchema',
    allConfigTypes:
      overrides && overrides.hasOwnProperty('allConfigTypes') ? overrides.allConfigTypes! : [],
    isRunConfigValid:
      overrides && overrides.hasOwnProperty('isRunConfigValid')
        ? overrides.isRunConfigValid!
        : relationshipsToOmit.has('InvalidSubsetError')
          ? ({} as InvalidSubsetError)
          : buildInvalidSubsetError({}, relationshipsToOmit),
    rootConfigType:
      overrides && overrides.hasOwnProperty('rootConfigType')
        ? overrides.rootConfigType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    rootDefaultYaml:
      overrides && overrides.hasOwnProperty('rootDefaultYaml')
        ? overrides.rootDefaultYaml!
        : 'spoliatio',
  };
};

export const buildRunConfigValidationInvalid = (
  overrides?: Partial<RunConfigValidationInvalid>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunConfigValidationInvalid'} & RunConfigValidationInvalid => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunConfigValidationInvalid');
  return {
    __typename: 'RunConfigValidationInvalid',
    errors: overrides && overrides.hasOwnProperty('errors') ? overrides.errors! : [],
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'cornu',
  };
};

export const buildRunConflict = (
  overrides?: Partial<RunConflict>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunConflict'} & RunConflict => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunConflict');
  return {
    __typename: 'RunConflict',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'labore',
  };
};

export const buildRunDequeuedEvent = (
  overrides?: Partial<RunDequeuedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunDequeuedEvent'} & RunDequeuedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunDequeuedEvent');
  return {
    __typename: 'RunDequeuedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'conduco',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName')
        ? overrides.pipelineName!
        : 'animadverto',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'solvo',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'thalassinus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'vesper',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'et',
  };
};

export const buildRunEnqueuedEvent = (
  overrides?: Partial<RunEnqueuedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunEnqueuedEvent'} & RunEnqueuedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunEnqueuedEvent');
  return {
    __typename: 'RunEnqueuedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'vel',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'ab',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'quisquam',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'circumvenio',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'at',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'adipiscor',
  };
};

export const buildRunEvent = (
  overrides?: Partial<RunEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunEvent'} & RunEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunEvent');
  return {
    __typename: 'RunEvent',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'vero',
  };
};

export const buildRunFailureEvent = (
  overrides?: Partial<RunFailureEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunFailureEvent'} & RunFailureEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunFailureEvent');
  return {
    __typename: 'RunFailureEvent',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'sumptus',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'comitatus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'adeptio',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'cursim',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'teneo',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'umbra',
  };
};

export const buildRunGroup = (
  overrides?: Partial<RunGroup>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunGroup'} & RunGroup => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunGroup');
  return {
    __typename: 'RunGroup',
    rootRunId:
      overrides && overrides.hasOwnProperty('rootRunId') ? overrides.rootRunId! : 'delinquo',
    runs: overrides && overrides.hasOwnProperty('runs') ? overrides.runs! : [],
  };
};

export const buildRunGroupNotFoundError = (
  overrides?: Partial<RunGroupNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunGroupNotFoundError'} & RunGroupNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunGroupNotFoundError');
  return {
    __typename: 'RunGroupNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'aegrus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'laborum',
  };
};

export const buildRunGroups = (
  overrides?: Partial<RunGroups>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunGroups'} & RunGroups => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunGroups');
  return {
    __typename: 'RunGroups',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildRunIds = (
  overrides?: Partial<RunIds>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunIds'} & RunIds => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunIds');
  return {
    __typename: 'RunIds',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildRunLauncher = (
  overrides?: Partial<RunLauncher>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunLauncher'} & RunLauncher => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunLauncher');
  return {
    __typename: 'RunLauncher',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'crepusculum',
  };
};

export const buildRunMarker = (
  overrides?: Partial<RunMarker>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunMarker'} & RunMarker => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunMarker');
  return {
    __typename: 'RunMarker',
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 5.6,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'tubineus',
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 3.5,
  };
};

export const buildRunNotFoundError = (
  overrides?: Partial<RunNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunNotFoundError'} & RunNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunNotFoundError');
  return {
    __typename: 'RunNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'adnuo',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'bellicus',
  };
};

export const buildRunQueueConfig = (
  overrides?: Partial<RunQueueConfig>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunQueueConfig'} & RunQueueConfig => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunQueueConfig');
  return {
    __typename: 'RunQueueConfig',
    isOpConcurrencyAware:
      overrides && overrides.hasOwnProperty('isOpConcurrencyAware')
        ? overrides.isOpConcurrencyAware!
        : false,
    maxConcurrentRuns:
      overrides && overrides.hasOwnProperty('maxConcurrentRuns')
        ? overrides.maxConcurrentRuns!
        : 9836,
    maxConcurrentRunsAllBranchDeployments:
      overrides && overrides.hasOwnProperty('maxConcurrentRunsAllBranchDeployments')
        ? overrides.maxConcurrentRunsAllBranchDeployments!
        : 8486,
    tagConcurrencyLimitsYaml:
      overrides && overrides.hasOwnProperty('tagConcurrencyLimitsYaml')
        ? overrides.tagConcurrencyLimitsYaml!
        : 'creta',
  };
};

export const buildRunRequest = (
  overrides?: Partial<RunRequest>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunRequest'} & RunRequest => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunRequest');
  return {
    __typename: 'RunRequest',
    assetChecks: overrides && overrides.hasOwnProperty('assetChecks') ? overrides.assetChecks! : [],
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection') ? overrides.assetSelection! : [],
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'vehemens',
    runConfigYaml:
      overrides && overrides.hasOwnProperty('runConfigYaml') ? overrides.runConfigYaml! : 'fugit',
    runKey: overrides && overrides.hasOwnProperty('runKey') ? overrides.runKey! : 'bibo',
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildRunResumedEvent = (
  overrides?: Partial<RunResumedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunResumedEvent'} & RunResumedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunResumedEvent');
  return {
    __typename: 'RunResumedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'sollers',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'tempora',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'tabesco',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'voco',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'concedo',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'aer',
  };
};

export const buildRunStartEvent = (
  overrides?: Partial<RunStartEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunStartEvent'} & RunStartEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunStartEvent');
  return {
    __typename: 'RunStartEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'sursum',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'defungo',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'vinco',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'defungo',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'tremo',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'sto',
  };
};

export const buildRunStartingEvent = (
  overrides?: Partial<RunStartingEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunStartingEvent'} & RunStartingEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunStartingEvent');
  return {
    __typename: 'RunStartingEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'contra',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'aiunt',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'tendo',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'tyrannus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'video',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'terebro',
  };
};

export const buildRunStatsSnapshot = (
  overrides?: Partial<RunStatsSnapshot>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunStatsSnapshot'} & RunStatsSnapshot => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunStatsSnapshot');
  return {
    __typename: 'RunStatsSnapshot',
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 5.2,
    enqueuedTime:
      overrides && overrides.hasOwnProperty('enqueuedTime') ? overrides.enqueuedTime! : 9.3,
    expectations:
      overrides && overrides.hasOwnProperty('expectations') ? overrides.expectations! : 5993,
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'vesco',
    launchTime: overrides && overrides.hasOwnProperty('launchTime') ? overrides.launchTime! : 8.2,
    materializations:
      overrides && overrides.hasOwnProperty('materializations')
        ? overrides.materializations!
        : 7077,
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'patria',
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 8.9,
    stepsFailed:
      overrides && overrides.hasOwnProperty('stepsFailed') ? overrides.stepsFailed! : 2566,
    stepsSucceeded:
      overrides && overrides.hasOwnProperty('stepsSucceeded') ? overrides.stepsSucceeded! : 1292,
  };
};

export const buildRunStepStats = (
  overrides?: Partial<RunStepStats>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunStepStats'} & RunStepStats => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunStepStats');
  return {
    __typename: 'RunStepStats',
    attempts: overrides && overrides.hasOwnProperty('attempts') ? overrides.attempts! : [],
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 0.9,
    expectationResults:
      overrides && overrides.hasOwnProperty('expectationResults')
        ? overrides.expectationResults!
        : [],
    markers: overrides && overrides.hasOwnProperty('markers') ? overrides.markers! : [],
    materializations:
      overrides && overrides.hasOwnProperty('materializations') ? overrides.materializations! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'veritatis',
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 8,
    status:
      overrides && overrides.hasOwnProperty('status') ? overrides.status! : StepEventStatus.FAILURE,
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'umerus',
  };
};

export const buildRunSuccessEvent = (
  overrides?: Partial<RunSuccessEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunSuccessEvent'} & RunSuccessEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunSuccessEvent');
  return {
    __typename: 'RunSuccessEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'terra',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'conspergo',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'uberrime',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'molestiae',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'alter',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'subiungo',
  };
};

export const buildRunSuspendedEvent = (
  overrides?: Partial<RunSuspendedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunSuspendedEvent'} & RunSuspendedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunSuspendedEvent');
  return {
    __typename: 'RunSuspendedEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'arcus',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'sonitus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'addo',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'thema',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'denuo',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'qui',
  };
};

export const buildRunTagKeys = (
  overrides?: Partial<RunTagKeys>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunTagKeys'} & RunTagKeys => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunTagKeys');
  return {
    __typename: 'RunTagKeys',
    keys: overrides && overrides.hasOwnProperty('keys') ? overrides.keys! : [],
  };
};

export const buildRunTags = (
  overrides?: Partial<RunTags>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunTags'} & RunTags => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunTags');
  return {
    __typename: 'RunTags',
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildRuns = (
  overrides?: Partial<Runs>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Runs'} & Runs => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Runs');
  return {
    __typename: 'Runs',
    count: overrides && overrides.hasOwnProperty('count') ? overrides.count! : 319,
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildRunsFeedConnection = (
  overrides?: Partial<RunsFeedConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunsFeedConnection'} & RunsFeedConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunsFeedConnection');
  return {
    __typename: 'RunsFeedConnection',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'crepusculum',
    hasMore: overrides && overrides.hasOwnProperty('hasMore') ? overrides.hasMore! : false,
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildRunsFeedCount = (
  overrides?: Partial<RunsFeedCount>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunsFeedCount'} & RunsFeedCount => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunsFeedCount');
  return {
    __typename: 'RunsFeedCount',
    count: overrides && overrides.hasOwnProperty('count') ? overrides.count! : 1273,
  };
};

export const buildRunsFeedEntry = (
  overrides?: Partial<RunsFeedEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RunsFeedEntry'} & RunsFeedEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunsFeedEntry');
  return {
    __typename: 'RunsFeedEntry',
    assetCheckSelection:
      overrides && overrides.hasOwnProperty('assetCheckSelection')
        ? overrides.assetCheckSelection!
        : [],
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection') ? overrides.assetSelection! : [],
    creationTime:
      overrides && overrides.hasOwnProperty('creationTime') ? overrides.creationTime! : 5.8,
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 9.2,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '79b9f862-2f6c-44b7-bfba-ae769335cc02',
    jobName: overrides && overrides.hasOwnProperty('jobName') ? overrides.jobName! : 'fuga',
    runStatus:
      overrides && overrides.hasOwnProperty('runStatus')
        ? overrides.runStatus!
        : RunStatus.CANCELED,
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 9,
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildRunsFilter = (
  overrides?: Partial<RunsFilter>,
  _relationshipsToOmit: Set<string> = new Set(),
): RunsFilter => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RunsFilter');
  return {
    createdAfter:
      overrides && overrides.hasOwnProperty('createdAfter') ? overrides.createdAfter! : 2.7,
    createdBefore:
      overrides && overrides.hasOwnProperty('createdBefore') ? overrides.createdBefore! : 2.2,
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'celer',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName')
        ? overrides.pipelineName!
        : 'complectus',
    runIds: overrides && overrides.hasOwnProperty('runIds') ? overrides.runIds! : [],
    snapshotId:
      overrides && overrides.hasOwnProperty('snapshotId') ? overrides.snapshotId! : 'curia',
    statuses: overrides && overrides.hasOwnProperty('statuses') ? overrides.statuses! : [],
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    updatedAfter:
      overrides && overrides.hasOwnProperty('updatedAfter') ? overrides.updatedAfter! : 6.9,
    updatedBefore:
      overrides && overrides.hasOwnProperty('updatedBefore') ? overrides.updatedBefore! : 7.6,
  };
};

export const buildRuntimeMismatchConfigError = (
  overrides?: Partial<RuntimeMismatchConfigError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'RuntimeMismatchConfigError'} & RuntimeMismatchConfigError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('RuntimeMismatchConfigError');
  return {
    __typename: 'RuntimeMismatchConfigError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'vestrum',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : [],
    reason:
      overrides && overrides.hasOwnProperty('reason')
        ? overrides.reason!
        : EvaluationErrorReason.FIELDS_NOT_DEFINED,
    stack:
      overrides && overrides.hasOwnProperty('stack')
        ? overrides.stack!
        : relationshipsToOmit.has('EvaluationStack')
          ? ({} as EvaluationStack)
          : buildEvaluationStack({}, relationshipsToOmit),
    valueRep: overrides && overrides.hasOwnProperty('valueRep') ? overrides.valueRep! : 'cubo',
  };
};

export const buildScalarUnionConfigType = (
  overrides?: Partial<ScalarUnionConfigType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ScalarUnionConfigType'} & ScalarUnionConfigType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ScalarUnionConfigType');
  return {
    __typename: 'ScalarUnionConfigType',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'aut',
    isSelector: overrides && overrides.hasOwnProperty('isSelector') ? overrides.isSelector! : false,
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'ater',
    nonScalarType:
      overrides && overrides.hasOwnProperty('nonScalarType')
        ? overrides.nonScalarType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    nonScalarTypeKey:
      overrides && overrides.hasOwnProperty('nonScalarTypeKey')
        ? overrides.nonScalarTypeKey!
        : 'terreo',
    recursiveConfigTypes:
      overrides && overrides.hasOwnProperty('recursiveConfigTypes')
        ? overrides.recursiveConfigTypes!
        : [],
    scalarType:
      overrides && overrides.hasOwnProperty('scalarType')
        ? overrides.scalarType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
    scalarTypeKey:
      overrides && overrides.hasOwnProperty('scalarTypeKey')
        ? overrides.scalarTypeKey!
        : 'cupressus',
    typeParamKeys:
      overrides && overrides.hasOwnProperty('typeParamKeys') ? overrides.typeParamKeys! : [],
  };
};

export const buildSchedule = (
  overrides?: Partial<Schedule>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Schedule'} & Schedule => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Schedule');
  return {
    __typename: 'Schedule',
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection')
        ? overrides.assetSelection!
        : relationshipsToOmit.has('AssetSelection')
          ? ({} as AssetSelection)
          : buildAssetSelection({}, relationshipsToOmit),
    canReset: overrides && overrides.hasOwnProperty('canReset') ? overrides.canReset! : false,
    cronSchedule:
      overrides && overrides.hasOwnProperty('cronSchedule') ? overrides.cronSchedule! : 'tempora',
    defaultStatus:
      overrides && overrides.hasOwnProperty('defaultStatus')
        ? overrides.defaultStatus!
        : InstigationStatus.RUNNING,
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'sunt',
    executionTimezone:
      overrides && overrides.hasOwnProperty('executionTimezone')
        ? overrides.executionTimezone!
        : 'aranea',
    futureTick:
      overrides && overrides.hasOwnProperty('futureTick')
        ? overrides.futureTick!
        : relationshipsToOmit.has('DryRunInstigationTick')
          ? ({} as DryRunInstigationTick)
          : buildDryRunInstigationTick({}, relationshipsToOmit),
    futureTicks:
      overrides && overrides.hasOwnProperty('futureTicks')
        ? overrides.futureTicks!
        : relationshipsToOmit.has('DryRunInstigationTicks')
          ? ({} as DryRunInstigationTicks)
          : buildDryRunInstigationTicks({}, relationshipsToOmit),
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '6d97d461-7fd2-4897-b9e2-a6dd7aaa53d6',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'cubo',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'conqueror',
    owners: overrides && overrides.hasOwnProperty('owners') ? overrides.owners! : [],
    partitionSet:
      overrides && overrides.hasOwnProperty('partitionSet')
        ? overrides.partitionSet!
        : relationshipsToOmit.has('PartitionSet')
          ? ({} as PartitionSet)
          : buildPartitionSet({}, relationshipsToOmit),
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName') ? overrides.pipelineName! : 'cometes',
    potentialTickTimestamps:
      overrides && overrides.hasOwnProperty('potentialTickTimestamps')
        ? overrides.potentialTickTimestamps!
        : [],
    scheduleState:
      overrides && overrides.hasOwnProperty('scheduleState')
        ? overrides.scheduleState!
        : relationshipsToOmit.has('InstigationState')
          ? ({} as InstigationState)
          : buildInstigationState({}, relationshipsToOmit),
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
  };
};

export const buildScheduleData = (
  overrides?: Partial<ScheduleData>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ScheduleData'} & ScheduleData => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ScheduleData');
  return {
    __typename: 'ScheduleData',
    cronSchedule:
      overrides && overrides.hasOwnProperty('cronSchedule') ? overrides.cronSchedule! : 'centum',
    startTimestamp:
      overrides && overrides.hasOwnProperty('startTimestamp') ? overrides.startTimestamp! : 9.5,
  };
};

export const buildScheduleNotFoundError = (
  overrides?: Partial<ScheduleNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ScheduleNotFoundError'} & ScheduleNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ScheduleNotFoundError');
  return {
    __typename: 'ScheduleNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'cunae',
    scheduleName:
      overrides && overrides.hasOwnProperty('scheduleName') ? overrides.scheduleName! : 'caelestis',
  };
};

export const buildScheduleSelector = (
  overrides?: Partial<ScheduleSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): ScheduleSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ScheduleSelector');
  return {
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'curo',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'toties',
    scheduleName:
      overrides && overrides.hasOwnProperty('scheduleName')
        ? overrides.scheduleName!
        : 'congregatio',
  };
};

export const buildScheduleStateResult = (
  overrides?: Partial<ScheduleStateResult>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ScheduleStateResult'} & ScheduleStateResult => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ScheduleStateResult');
  return {
    __typename: 'ScheduleStateResult',
    scheduleState:
      overrides && overrides.hasOwnProperty('scheduleState')
        ? overrides.scheduleState!
        : relationshipsToOmit.has('InstigationState')
          ? ({} as InstigationState)
          : buildInstigationState({}, relationshipsToOmit),
  };
};

export const buildScheduleTick = (
  overrides?: Partial<ScheduleTick>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ScheduleTick'} & ScheduleTick => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ScheduleTick');
  return {
    __typename: 'ScheduleTick',
    status:
      overrides && overrides.hasOwnProperty('status')
        ? overrides.status!
        : InstigationTickStatus.FAILURE,
    tickId: overrides && overrides.hasOwnProperty('tickId') ? overrides.tickId! : 'amplitudo',
    tickSpecificData:
      overrides && overrides.hasOwnProperty('tickSpecificData')
        ? overrides.tickSpecificData!
        : relationshipsToOmit.has('ScheduleTickFailureData')
          ? ({} as ScheduleTickFailureData)
          : buildScheduleTickFailureData({}, relationshipsToOmit),
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 2.1,
  };
};

export const buildScheduleTickFailureData = (
  overrides?: Partial<ScheduleTickFailureData>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ScheduleTickFailureData'} & ScheduleTickFailureData => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ScheduleTickFailureData');
  return {
    __typename: 'ScheduleTickFailureData',
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildScheduleTickSuccessData = (
  overrides?: Partial<ScheduleTickSuccessData>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ScheduleTickSuccessData'} & ScheduleTickSuccessData => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ScheduleTickSuccessData');
  return {
    __typename: 'ScheduleTickSuccessData',
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
  };
};

export const buildScheduler = (
  overrides?: Partial<Scheduler>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Scheduler'} & Scheduler => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Scheduler');
  return {
    __typename: 'Scheduler',
    schedulerClass:
      overrides && overrides.hasOwnProperty('schedulerClass') ? overrides.schedulerClass! : 'trado',
  };
};

export const buildSchedulerNotDefinedError = (
  overrides?: Partial<SchedulerNotDefinedError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SchedulerNotDefinedError'} & SchedulerNotDefinedError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SchedulerNotDefinedError');
  return {
    __typename: 'SchedulerNotDefinedError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'comminor',
  };
};

export const buildSchedules = (
  overrides?: Partial<Schedules>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Schedules'} & Schedules => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Schedules');
  return {
    __typename: 'Schedules',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildSelectorTypeConfigError = (
  overrides?: Partial<SelectorTypeConfigError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SelectorTypeConfigError'} & SelectorTypeConfigError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SelectorTypeConfigError');
  return {
    __typename: 'SelectorTypeConfigError',
    incomingFields:
      overrides && overrides.hasOwnProperty('incomingFields') ? overrides.incomingFields! : [],
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'chirographum',
    path: overrides && overrides.hasOwnProperty('path') ? overrides.path! : [],
    reason:
      overrides && overrides.hasOwnProperty('reason')
        ? overrides.reason!
        : EvaluationErrorReason.FIELDS_NOT_DEFINED,
    stack:
      overrides && overrides.hasOwnProperty('stack')
        ? overrides.stack!
        : relationshipsToOmit.has('EvaluationStack')
          ? ({} as EvaluationStack)
          : buildEvaluationStack({}, relationshipsToOmit),
  };
};

export const buildSensor = (
  overrides?: Partial<Sensor>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Sensor'} & Sensor => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Sensor');
  return {
    __typename: 'Sensor',
    assetSelection:
      overrides && overrides.hasOwnProperty('assetSelection')
        ? overrides.assetSelection!
        : relationshipsToOmit.has('AssetSelection')
          ? ({} as AssetSelection)
          : buildAssetSelection({}, relationshipsToOmit),
    canReset: overrides && overrides.hasOwnProperty('canReset') ? overrides.canReset! : true,
    defaultStatus:
      overrides && overrides.hasOwnProperty('defaultStatus')
        ? overrides.defaultStatus!
        : InstigationStatus.RUNNING,
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'vivo',
    hasCursorUpdatePermissions:
      overrides && overrides.hasOwnProperty('hasCursorUpdatePermissions')
        ? overrides.hasCursorUpdatePermissions!
        : false,
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '6ee4fde2-88de-4ecc-ad31-aab390fdf79f',
    jobOriginId:
      overrides && overrides.hasOwnProperty('jobOriginId') ? overrides.jobOriginId! : 'sto',
    metadata:
      overrides && overrides.hasOwnProperty('metadata')
        ? overrides.metadata!
        : relationshipsToOmit.has('SensorMetadata')
          ? ({} as SensorMetadata)
          : buildSensorMetadata({}, relationshipsToOmit),
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    minIntervalSeconds:
      overrides && overrides.hasOwnProperty('minIntervalSeconds')
        ? overrides.minIntervalSeconds!
        : 6078,
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'thermae',
    nextTick:
      overrides && overrides.hasOwnProperty('nextTick')
        ? overrides.nextTick!
        : relationshipsToOmit.has('DryRunInstigationTick')
          ? ({} as DryRunInstigationTick)
          : buildDryRunInstigationTick({}, relationshipsToOmit),
    owners: overrides && overrides.hasOwnProperty('owners') ? overrides.owners! : [],
    sensorState:
      overrides && overrides.hasOwnProperty('sensorState')
        ? overrides.sensorState!
        : relationshipsToOmit.has('InstigationState')
          ? ({} as InstigationState)
          : buildInstigationState({}, relationshipsToOmit),
    sensorType:
      overrides && overrides.hasOwnProperty('sensorType')
        ? overrides.sensorType!
        : SensorType.ASSET,
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    targets: overrides && overrides.hasOwnProperty('targets') ? overrides.targets! : [],
  };
};

export const buildSensorData = (
  overrides?: Partial<SensorData>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SensorData'} & SensorData => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SensorData');
  return {
    __typename: 'SensorData',
    lastCursor:
      overrides && overrides.hasOwnProperty('lastCursor') ? overrides.lastCursor! : 'adinventitias',
    lastRunKey:
      overrides && overrides.hasOwnProperty('lastRunKey') ? overrides.lastRunKey! : 'despecto',
    lastTickTimestamp:
      overrides && overrides.hasOwnProperty('lastTickTimestamp')
        ? overrides.lastTickTimestamp!
        : 9.7,
  };
};

export const buildSensorMetadata = (
  overrides?: Partial<SensorMetadata>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SensorMetadata'} & SensorMetadata => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SensorMetadata');
  return {
    __typename: 'SensorMetadata',
    assetKeys: overrides && overrides.hasOwnProperty('assetKeys') ? overrides.assetKeys! : [],
  };
};

export const buildSensorNotFoundError = (
  overrides?: Partial<SensorNotFoundError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SensorNotFoundError'} & SensorNotFoundError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SensorNotFoundError');
  return {
    __typename: 'SensorNotFoundError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'sapiente',
    sensorName:
      overrides && overrides.hasOwnProperty('sensorName') ? overrides.sensorName! : 'cognatus',
  };
};

export const buildSensorSelector = (
  overrides?: Partial<SensorSelector>,
  _relationshipsToOmit: Set<string> = new Set(),
): SensorSelector => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SensorSelector');
  return {
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'color',
    repositoryName:
      overrides && overrides.hasOwnProperty('repositoryName')
        ? overrides.repositoryName!
        : 'speciosus',
    sensorName:
      overrides && overrides.hasOwnProperty('sensorName') ? overrides.sensorName! : 'tantillus',
  };
};

export const buildSensors = (
  overrides?: Partial<Sensors>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Sensors'} & Sensors => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Sensors');
  return {
    __typename: 'Sensors',
    results: overrides && overrides.hasOwnProperty('results') ? overrides.results! : [],
  };
};

export const buildSetAppManagedComponentSuccess = (
  overrides?: Partial<SetAppManagedComponentSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SetAppManagedComponentSuccess'} & SetAppManagedComponentSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SetAppManagedComponentSuccess');
  return {
    __typename: 'SetAppManagedComponentSuccess',
    component:
      overrides && overrides.hasOwnProperty('component')
        ? overrides.component!
        : relationshipsToOmit.has('AppManagedComponent')
          ? ({} as AppManagedComponent)
          : buildAppManagedComponent({}, relationshipsToOmit),
  };
};

export const buildSetSensorCursorMutation = (
  overrides?: Partial<SetSensorCursorMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SetSensorCursorMutation'} & SetSensorCursorMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SetSensorCursorMutation');
  return {
    __typename: 'SetSensorCursorMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildShutdownRepositoryLocationMutation = (
  overrides?: Partial<ShutdownRepositoryLocationMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ShutdownRepositoryLocationMutation'} & ShutdownRepositoryLocationMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ShutdownRepositoryLocationMutation');
  return {
    __typename: 'ShutdownRepositoryLocationMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildShutdownRepositoryLocationSuccess = (
  overrides?: Partial<ShutdownRepositoryLocationSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'ShutdownRepositoryLocationSuccess'} & ShutdownRepositoryLocationSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('ShutdownRepositoryLocationSuccess');
  return {
    __typename: 'ShutdownRepositoryLocationSuccess',
    repositoryLocationName:
      overrides && overrides.hasOwnProperty('repositoryLocationName')
        ? overrides.repositoryLocationName!
        : 'tenus',
  };
};

export const buildSinceConditionMetadata = (
  overrides?: Partial<SinceConditionMetadata>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SinceConditionMetadata'} & SinceConditionMetadata => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SinceConditionMetadata');
  return {
    __typename: 'SinceConditionMetadata',
    resetEvaluationId:
      overrides && overrides.hasOwnProperty('resetEvaluationId')
        ? overrides.resetEvaluationId!
        : 'dea7bdc2-1456-4703-8cb5-c0a41d2dd0d5',
    resetTimestamp:
      overrides && overrides.hasOwnProperty('resetTimestamp') ? overrides.resetTimestamp! : 5.3,
    triggerEvaluationId:
      overrides && overrides.hasOwnProperty('triggerEvaluationId')
        ? overrides.triggerEvaluationId!
        : '363875c0-69e3-4414-831b-46e09996516a',
    triggerTimestamp:
      overrides && overrides.hasOwnProperty('triggerTimestamp') ? overrides.triggerTimestamp! : 6.1,
  };
};

export const buildSolid = (
  overrides?: Partial<Solid>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Solid'} & Solid => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Solid');
  return {
    __typename: 'Solid',
    definition:
      overrides && overrides.hasOwnProperty('definition')
        ? overrides.definition!
        : (relationshipsToOmit.has('CompositeSolidDefinition')
            ? ({} as CompositeSolidDefinition)
            : buildCompositeSolidDefinition({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('SolidDefinition')
            ? ({} as SolidDefinition)
            : buildSolidDefinition({}, relationshipsToOmit)),
    inputs: overrides && overrides.hasOwnProperty('inputs') ? overrides.inputs! : [],
    isDynamicMapped:
      overrides && overrides.hasOwnProperty('isDynamicMapped') ? overrides.isDynamicMapped! : true,
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'vinum',
    outputs: overrides && overrides.hasOwnProperty('outputs') ? overrides.outputs! : [],
  };
};

export const buildSolidContainer = (
  overrides?: Partial<SolidContainer>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SolidContainer'} & SolidContainer => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SolidContainer');
  return {
    __typename: 'SolidContainer',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'auxilium',
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : 'e083a631-98f5-4d1a-9364-668640053a8a',
    modes: overrides && overrides.hasOwnProperty('modes') ? overrides.modes! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'stipes',
    solidHandle:
      overrides && overrides.hasOwnProperty('solidHandle')
        ? overrides.solidHandle!
        : relationshipsToOmit.has('SolidHandle')
          ? ({} as SolidHandle)
          : buildSolidHandle({}, relationshipsToOmit),
    solidHandles:
      overrides && overrides.hasOwnProperty('solidHandles') ? overrides.solidHandles! : [],
    solids: overrides && overrides.hasOwnProperty('solids') ? overrides.solids! : [],
  };
};

export const buildSolidDefinition = (
  overrides?: Partial<SolidDefinition>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SolidDefinition'} & SolidDefinition => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SolidDefinition');
  return {
    __typename: 'SolidDefinition',
    assetNodes: overrides && overrides.hasOwnProperty('assetNodes') ? overrides.assetNodes! : [],
    configField:
      overrides && overrides.hasOwnProperty('configField')
        ? overrides.configField!
        : relationshipsToOmit.has('ConfigTypeField')
          ? ({} as ConfigTypeField)
          : buildConfigTypeField({}, relationshipsToOmit),
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'crudelis',
    inputDefinitions:
      overrides && overrides.hasOwnProperty('inputDefinitions') ? overrides.inputDefinitions! : [],
    metadata: overrides && overrides.hasOwnProperty('metadata') ? overrides.metadata! : [],
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'neque',
    outputDefinitions:
      overrides && overrides.hasOwnProperty('outputDefinitions')
        ? overrides.outputDefinitions!
        : [],
    pool: overrides && overrides.hasOwnProperty('pool') ? overrides.pool! : 'vere',
    pools: overrides && overrides.hasOwnProperty('pools') ? overrides.pools! : [],
    requiredResources:
      overrides && overrides.hasOwnProperty('requiredResources')
        ? overrides.requiredResources!
        : [],
  };
};

export const buildSolidHandle = (
  overrides?: Partial<SolidHandle>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SolidHandle'} & SolidHandle => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SolidHandle');
  return {
    __typename: 'SolidHandle',
    handleID: overrides && overrides.hasOwnProperty('handleID') ? overrides.handleID! : 'damno',
    parent:
      overrides && overrides.hasOwnProperty('parent')
        ? overrides.parent!
        : relationshipsToOmit.has('SolidHandle')
          ? ({} as SolidHandle)
          : buildSolidHandle({}, relationshipsToOmit),
    solid:
      overrides && overrides.hasOwnProperty('solid')
        ? overrides.solid!
        : relationshipsToOmit.has('Solid')
          ? ({} as Solid)
          : buildSolid({}, relationshipsToOmit),
    stepStats:
      overrides && overrides.hasOwnProperty('stepStats')
        ? overrides.stepStats!
        : relationshipsToOmit.has('SolidStepStatsConnection')
          ? ({} as SolidStepStatsConnection)
          : buildSolidStepStatsConnection({}, relationshipsToOmit),
  };
};

export const buildSolidStepStatsConnection = (
  overrides?: Partial<SolidStepStatsConnection>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SolidStepStatsConnection'} & SolidStepStatsConnection => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SolidStepStatsConnection');
  return {
    __typename: 'SolidStepStatsConnection',
    nodes: overrides && overrides.hasOwnProperty('nodes') ? overrides.nodes! : [],
  };
};

export const buildSolidStepStatusUnavailableError = (
  overrides?: Partial<SolidStepStatusUnavailableError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'SolidStepStatusUnavailableError'} & SolidStepStatusUnavailableError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SolidStepStatusUnavailableError');
  return {
    __typename: 'SolidStepStatusUnavailableError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'acervus',
  };
};

export const buildSpecificPartitionAssetConditionEvaluationNode = (
  overrides?: Partial<SpecificPartitionAssetConditionEvaluationNode>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'SpecificPartitionAssetConditionEvaluationNode';
} & SpecificPartitionAssetConditionEvaluationNode => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('SpecificPartitionAssetConditionEvaluationNode');
  return {
    __typename: 'SpecificPartitionAssetConditionEvaluationNode',
    childUniqueIds:
      overrides && overrides.hasOwnProperty('childUniqueIds') ? overrides.childUniqueIds! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'veniam',
    entityKey:
      overrides && overrides.hasOwnProperty('entityKey')
        ? overrides.entityKey!
        : relationshipsToOmit.has('AssetCheckhandle')
          ? ({} as AssetCheckhandle)
          : buildAssetCheckhandle({}, relationshipsToOmit),
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    status:
      overrides && overrides.hasOwnProperty('status')
        ? overrides.status!
        : AssetConditionEvaluationStatus.FALSE,
    uniqueId: overrides && overrides.hasOwnProperty('uniqueId') ? overrides.uniqueId! : 'vero',
  };
};

export const buildStaleCause = (
  overrides?: Partial<StaleCause>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StaleCause'} & StaleCause => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StaleCause');
  return {
    __typename: 'StaleCause',
    category:
      overrides && overrides.hasOwnProperty('category')
        ? overrides.category!
        : StaleCauseCategory.CODE,
    dependency:
      overrides && overrides.hasOwnProperty('dependency')
        ? overrides.dependency!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    dependencyPartitionKey:
      overrides && overrides.hasOwnProperty('dependencyPartitionKey')
        ? overrides.dependencyPartitionKey!
        : 'congregatio',
    key:
      overrides && overrides.hasOwnProperty('key')
        ? overrides.key!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    partitionKey:
      overrides && overrides.hasOwnProperty('partitionKey') ? overrides.partitionKey! : 'textus',
    reason: overrides && overrides.hasOwnProperty('reason') ? overrides.reason! : 'carbo',
  };
};

export const buildStartScheduleMutation = (
  overrides?: Partial<StartScheduleMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StartScheduleMutation'} & StartScheduleMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StartScheduleMutation');
  return {
    __typename: 'StartScheduleMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildStepEvent = (
  overrides?: Partial<StepEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StepEvent'} & StepEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StepEvent');
  return {
    __typename: 'StepEvent',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID') ? overrides.solidHandleID! : 'vir',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'capitulus',
  };
};

export const buildStepExecution = (
  overrides?: Partial<StepExecution>,
  _relationshipsToOmit: Set<string> = new Set(),
): StepExecution => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StepExecution');
  return {
    marshalledInputs:
      overrides && overrides.hasOwnProperty('marshalledInputs') ? overrides.marshalledInputs! : [],
    marshalledOutputs:
      overrides && overrides.hasOwnProperty('marshalledOutputs')
        ? overrides.marshalledOutputs!
        : [],
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'sufficio',
  };
};

export const buildStepExpectationResultEvent = (
  overrides?: Partial<StepExpectationResultEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StepExpectationResultEvent'} & StepExpectationResultEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StepExpectationResultEvent');
  return {
    __typename: 'StepExpectationResultEvent',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    expectationResult:
      overrides && overrides.hasOwnProperty('expectationResult')
        ? overrides.expectationResult!
        : relationshipsToOmit.has('ExpectationResult')
          ? ({} as ExpectationResult)
          : buildExpectationResult({}, relationshipsToOmit),
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'clibanus',
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'conicio',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'comitatus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'defungo',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'cubicularis',
  };
};

export const buildStepOutputHandle = (
  overrides?: Partial<StepOutputHandle>,
  _relationshipsToOmit: Set<string> = new Set(),
): StepOutputHandle => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StepOutputHandle');
  return {
    outputName: overrides && overrides.hasOwnProperty('outputName') ? overrides.outputName! : 'eum',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'curtus',
  };
};

export const buildStepWorkerStartedEvent = (
  overrides?: Partial<StepWorkerStartedEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StepWorkerStartedEvent'} & StepWorkerStartedEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StepWorkerStartedEvent');
  return {
    __typename: 'StepWorkerStartedEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'defluo',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'celer',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    markerEnd:
      overrides && overrides.hasOwnProperty('markerEnd') ? overrides.markerEnd! : 'taedium',
    markerStart:
      overrides && overrides.hasOwnProperty('markerStart') ? overrides.markerStart! : 'civis',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'aduro',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'stipes',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'tantillus',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'tabesco',
    timestamp:
      overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'advenio',
  };
};

export const buildStepWorkerStartingEvent = (
  overrides?: Partial<StepWorkerStartingEvent>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StepWorkerStartingEvent'} & StepWorkerStartingEvent => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StepWorkerStartingEvent');
  return {
    __typename: 'StepWorkerStartingEvent',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'versus',
    eventType:
      overrides && overrides.hasOwnProperty('eventType')
        ? overrides.eventType!
        : DagsterEventType.ALERT_FAILURE,
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'esse',
    level: overrides && overrides.hasOwnProperty('level') ? overrides.level! : LogLevel.CRITICAL,
    markerEnd:
      overrides && overrides.hasOwnProperty('markerEnd') ? overrides.markerEnd! : 'crustulum',
    markerStart:
      overrides && overrides.hasOwnProperty('markerStart') ? overrides.markerStart! : 'desipio',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'officiis',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    runId: overrides && overrides.hasOwnProperty('runId') ? overrides.runId! : 'autus',
    solidHandleID:
      overrides && overrides.hasOwnProperty('solidHandleID')
        ? overrides.solidHandleID!
        : 'celebrer',
    stepKey: overrides && overrides.hasOwnProperty('stepKey') ? overrides.stepKey! : 'molestias',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 'antea',
  };
};

export const buildStopRunningScheduleMutation = (
  overrides?: Partial<StopRunningScheduleMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StopRunningScheduleMutation'} & StopRunningScheduleMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StopRunningScheduleMutation');
  return {
    __typename: 'StopRunningScheduleMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildStopSensorMutation = (
  overrides?: Partial<StopSensorMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StopSensorMutation'} & StopSensorMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StopSensorMutation');
  return {
    __typename: 'StopSensorMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildStopSensorMutationResult = (
  overrides?: Partial<StopSensorMutationResult>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StopSensorMutationResult'} & StopSensorMutationResult => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StopSensorMutationResult');
  return {
    __typename: 'StopSensorMutationResult',
    instigationState:
      overrides && overrides.hasOwnProperty('instigationState')
        ? overrides.instigationState!
        : relationshipsToOmit.has('InstigationState')
          ? ({} as InstigationState)
          : buildInstigationState({}, relationshipsToOmit),
  };
};

export const buildStorageAddress = (
  overrides?: Partial<StorageAddress>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'StorageAddress'} & StorageAddress => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('StorageAddress');
  return {
    __typename: 'StorageAddress',
    storageKind:
      overrides && overrides.hasOwnProperty('storageKind') ? overrides.storageKind! : 'earum',
    tableName:
      overrides && overrides.hasOwnProperty('tableName') ? overrides.tableName! : 'aperiam',
  };
};

export const buildSubscription = (
  overrides?: Partial<Subscription>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Subscription'} & Subscription => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Subscription');
  return {
    __typename: 'Subscription',
    capturedLogs:
      overrides && overrides.hasOwnProperty('capturedLogs')
        ? overrides.capturedLogs!
        : relationshipsToOmit.has('CapturedLogs')
          ? ({} as CapturedLogs)
          : buildCapturedLogs({}, relationshipsToOmit),
    locationStateChangeEvents:
      overrides && overrides.hasOwnProperty('locationStateChangeEvents')
        ? overrides.locationStateChangeEvents!
        : relationshipsToOmit.has('LocationStateChangeSubscription')
          ? ({} as LocationStateChangeSubscription)
          : buildLocationStateChangeSubscription({}, relationshipsToOmit),
    pipelineRunLogs:
      overrides && overrides.hasOwnProperty('pipelineRunLogs')
        ? overrides.pipelineRunLogs!
        : relationshipsToOmit.has('PipelineRunLogsSubscriptionFailure')
          ? ({} as PipelineRunLogsSubscriptionFailure)
          : buildPipelineRunLogsSubscriptionFailure({}, relationshipsToOmit),
  };
};

export const buildTable = (
  overrides?: Partial<Table>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Table'} & Table => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Table');
  return {
    __typename: 'Table',
    records: overrides && overrides.hasOwnProperty('records') ? overrides.records! : [],
    schema:
      overrides && overrides.hasOwnProperty('schema')
        ? overrides.schema!
        : relationshipsToOmit.has('TableSchema')
          ? ({} as TableSchema)
          : buildTableSchema({}, relationshipsToOmit),
  };
};

export const buildTableColumn = (
  overrides?: Partial<TableColumn>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TableColumn'} & TableColumn => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TableColumn');
  return {
    __typename: 'TableColumn',
    constraints:
      overrides && overrides.hasOwnProperty('constraints')
        ? overrides.constraints!
        : relationshipsToOmit.has('TableColumnConstraints')
          ? ({} as TableColumnConstraints)
          : buildTableColumnConstraints({}, relationshipsToOmit),
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'totidem',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'aliquid',
    tags: overrides && overrides.hasOwnProperty('tags') ? overrides.tags! : [],
    type: overrides && overrides.hasOwnProperty('type') ? overrides.type! : 'vitiosus',
  };
};

export const buildTableColumnConstraints = (
  overrides?: Partial<TableColumnConstraints>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TableColumnConstraints'} & TableColumnConstraints => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TableColumnConstraints');
  return {
    __typename: 'TableColumnConstraints',
    nullable: overrides && overrides.hasOwnProperty('nullable') ? overrides.nullable! : true,
    other: overrides && overrides.hasOwnProperty('other') ? overrides.other! : [],
    unique: overrides && overrides.hasOwnProperty('unique') ? overrides.unique! : false,
  };
};

export const buildTableColumnDep = (
  overrides?: Partial<TableColumnDep>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TableColumnDep'} & TableColumnDep => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TableColumnDep');
  return {
    __typename: 'TableColumnDep',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    columnName:
      overrides && overrides.hasOwnProperty('columnName') ? overrides.columnName! : 'aggero',
  };
};

export const buildTableColumnLineageEntry = (
  overrides?: Partial<TableColumnLineageEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TableColumnLineageEntry'} & TableColumnLineageEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TableColumnLineageEntry');
  return {
    __typename: 'TableColumnLineageEntry',
    columnDeps: overrides && overrides.hasOwnProperty('columnDeps') ? overrides.columnDeps! : [],
    columnName:
      overrides && overrides.hasOwnProperty('columnName') ? overrides.columnName! : 'voluptatibus',
  };
};

export const buildTableColumnLineageMetadataEntry = (
  overrides?: Partial<TableColumnLineageMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TableColumnLineageMetadataEntry'} & TableColumnLineageMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TableColumnLineageMetadataEntry');
  return {
    __typename: 'TableColumnLineageMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'umquam',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'dapifer',
    lineage: overrides && overrides.hasOwnProperty('lineage') ? overrides.lineage! : [],
  };
};

export const buildTableConstraints = (
  overrides?: Partial<TableConstraints>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TableConstraints'} & TableConstraints => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TableConstraints');
  return {
    __typename: 'TableConstraints',
    other: overrides && overrides.hasOwnProperty('other') ? overrides.other! : [],
  };
};

export const buildTableMetadataEntry = (
  overrides?: Partial<TableMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TableMetadataEntry'} & TableMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TableMetadataEntry');
  return {
    __typename: 'TableMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'balbus',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'ater',
    table:
      overrides && overrides.hasOwnProperty('table')
        ? overrides.table!
        : relationshipsToOmit.has('Table')
          ? ({} as Table)
          : buildTable({}, relationshipsToOmit),
  };
};

export const buildTableSchema = (
  overrides?: Partial<TableSchema>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TableSchema'} & TableSchema => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TableSchema');
  return {
    __typename: 'TableSchema',
    columns: overrides && overrides.hasOwnProperty('columns') ? overrides.columns! : [],
    constraints:
      overrides && overrides.hasOwnProperty('constraints')
        ? overrides.constraints!
        : relationshipsToOmit.has('TableConstraints')
          ? ({} as TableConstraints)
          : buildTableConstraints({}, relationshipsToOmit),
  };
};

export const buildTableSchemaMetadataEntry = (
  overrides?: Partial<TableSchemaMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TableSchemaMetadataEntry'} & TableSchemaMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TableSchemaMetadataEntry');
  return {
    __typename: 'TableSchemaMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'vilicus',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'speciosus',
    schema:
      overrides && overrides.hasOwnProperty('schema')
        ? overrides.schema!
        : relationshipsToOmit.has('TableSchema')
          ? ({} as TableSchema)
          : buildTableSchema({}, relationshipsToOmit),
  };
};

export const buildTagInput = (
  overrides?: Partial<TagInput>,
  _relationshipsToOmit: Set<string> = new Set(),
): TagInput => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TagInput');
  return {
    key: overrides && overrides.hasOwnProperty('key') ? overrides.key! : 'ventito',
    value: overrides && overrides.hasOwnProperty('value') ? overrides.value! : 'clamo',
  };
};

export const buildTarget = (
  overrides?: Partial<Target>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Target'} & Target => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Target');
  return {
    __typename: 'Target',
    mode: overrides && overrides.hasOwnProperty('mode') ? overrides.mode! : 'super',
    pipelineName:
      overrides && overrides.hasOwnProperty('pipelineName')
        ? overrides.pipelineName!
        : 'voluptatem',
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
  };
};

export const buildTeamAssetOwner = (
  overrides?: Partial<TeamAssetOwner>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TeamAssetOwner'} & TeamAssetOwner => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TeamAssetOwner');
  return {
    __typename: 'TeamAssetOwner',
    team: overrides && overrides.hasOwnProperty('team') ? overrides.team! : 'surculus',
  };
};

export const buildTeamDefinitionOwner = (
  overrides?: Partial<TeamDefinitionOwner>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TeamDefinitionOwner'} & TeamDefinitionOwner => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TeamDefinitionOwner');
  return {
    __typename: 'TeamDefinitionOwner',
    team: overrides && overrides.hasOwnProperty('team') ? overrides.team! : 'desipio',
  };
};

export const buildTerminatePipelineExecutionFailure = (
  overrides?: Partial<TerminatePipelineExecutionFailure>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TerminatePipelineExecutionFailure'} & TerminatePipelineExecutionFailure => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TerminatePipelineExecutionFailure');
  return {
    __typename: 'TerminatePipelineExecutionFailure',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'undique',
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
  };
};

export const buildTerminatePipelineExecutionSuccess = (
  overrides?: Partial<TerminatePipelineExecutionSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TerminatePipelineExecutionSuccess'} & TerminatePipelineExecutionSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TerminatePipelineExecutionSuccess');
  return {
    __typename: 'TerminatePipelineExecutionSuccess',
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
  };
};

export const buildTerminateRunFailure = (
  overrides?: Partial<TerminateRunFailure>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TerminateRunFailure'} & TerminateRunFailure => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TerminateRunFailure');
  return {
    __typename: 'TerminateRunFailure',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'accedo',
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
  };
};

export const buildTerminateRunMutation = (
  overrides?: Partial<TerminateRunMutation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TerminateRunMutation'} & TerminateRunMutation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TerminateRunMutation');
  return {
    __typename: 'TerminateRunMutation',
    Output:
      overrides && overrides.hasOwnProperty('Output')
        ? overrides.Output!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
  };
};

export const buildTerminateRunSuccess = (
  overrides?: Partial<TerminateRunSuccess>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TerminateRunSuccess'} & TerminateRunSuccess => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TerminateRunSuccess');
  return {
    __typename: 'TerminateRunSuccess',
    run:
      overrides && overrides.hasOwnProperty('run')
        ? overrides.run!
        : relationshipsToOmit.has('Run')
          ? ({} as Run)
          : buildRun({}, relationshipsToOmit),
  };
};

export const buildTerminateRunsResult = (
  overrides?: Partial<TerminateRunsResult>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TerminateRunsResult'} & TerminateRunsResult => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TerminateRunsResult');
  return {
    __typename: 'TerminateRunsResult',
    terminateRunResults:
      overrides && overrides.hasOwnProperty('terminateRunResults')
        ? overrides.terminateRunResults!
        : [],
  };
};

export const buildTestFields = (
  overrides?: Partial<TestFields>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TestFields'} & TestFields => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TestFields');
  return {
    __typename: 'TestFields',
    alwaysException:
      overrides && overrides.hasOwnProperty('alwaysException')
        ? overrides.alwaysException!
        : 'theca',
    asyncString:
      overrides && overrides.hasOwnProperty('asyncString') ? overrides.asyncString! : 'bellum',
  };
};

export const buildTextMetadataEntry = (
  overrides?: Partial<TextMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TextMetadataEntry'} & TextMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TextMetadataEntry');
  return {
    __typename: 'TextMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'totam',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'adimpleo',
    text: overrides && overrides.hasOwnProperty('text') ? overrides.text! : 'decor',
  };
};

export const buildTextRuleEvaluationData = (
  overrides?: Partial<TextRuleEvaluationData>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TextRuleEvaluationData'} & TextRuleEvaluationData => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TextRuleEvaluationData');
  return {
    __typename: 'TextRuleEvaluationData',
    text: overrides && overrides.hasOwnProperty('text') ? overrides.text! : 'sursum',
  };
};

export const buildTickEvaluation = (
  overrides?: Partial<TickEvaluation>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TickEvaluation'} & TickEvaluation => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TickEvaluation');
  return {
    __typename: 'TickEvaluation',
    cursor: overrides && overrides.hasOwnProperty('cursor') ? overrides.cursor! : 'strues',
    dynamicPartitionsRequests:
      overrides && overrides.hasOwnProperty('dynamicPartitionsRequests')
        ? overrides.dynamicPartitionsRequests!
        : [],
    error:
      overrides && overrides.hasOwnProperty('error')
        ? overrides.error!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    runRequests: overrides && overrides.hasOwnProperty('runRequests') ? overrides.runRequests! : [],
    skipReason:
      overrides && overrides.hasOwnProperty('skipReason') ? overrides.skipReason! : 'agnosco',
  };
};

export const buildTimePartitionRangeStatus = (
  overrides?: Partial<TimePartitionRangeStatus>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TimePartitionRangeStatus'} & TimePartitionRangeStatus => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TimePartitionRangeStatus');
  return {
    __typename: 'TimePartitionRangeStatus',
    endKey: overrides && overrides.hasOwnProperty('endKey') ? overrides.endKey! : 'umquam',
    endTime: overrides && overrides.hasOwnProperty('endTime') ? overrides.endTime! : 9.3,
    startKey: overrides && overrides.hasOwnProperty('startKey') ? overrides.startKey! : 'delinquo',
    startTime: overrides && overrides.hasOwnProperty('startTime') ? overrides.startTime! : 0.5,
    status:
      overrides && overrides.hasOwnProperty('status')
        ? overrides.status!
        : PartitionRangeStatus.FAILED,
  };
};

export const buildTimePartitionStatuses = (
  overrides?: Partial<TimePartitionStatuses>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TimePartitionStatuses'} & TimePartitionStatuses => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TimePartitionStatuses');
  return {
    __typename: 'TimePartitionStatuses',
    ranges: overrides && overrides.hasOwnProperty('ranges') ? overrides.ranges! : [],
  };
};

export const buildTimeWindowFreshnessPolicy = (
  overrides?: Partial<TimeWindowFreshnessPolicy>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TimeWindowFreshnessPolicy'} & TimeWindowFreshnessPolicy => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TimeWindowFreshnessPolicy');
  return {
    __typename: 'TimeWindowFreshnessPolicy',
    failWindowSeconds:
      overrides && overrides.hasOwnProperty('failWindowSeconds')
        ? overrides.failWindowSeconds!
        : 7891,
    warnWindowSeconds:
      overrides && overrides.hasOwnProperty('warnWindowSeconds')
        ? overrides.warnWindowSeconds!
        : 9594,
  };
};

export const buildTimestampMetadataEntry = (
  overrides?: Partial<TimestampMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TimestampMetadataEntry'} & TimestampMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TimestampMetadataEntry');
  return {
    __typename: 'TimestampMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'deripio',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'quidem',
    timestamp: overrides && overrides.hasOwnProperty('timestamp') ? overrides.timestamp! : 9.4,
  };
};

export const buildTypeCheck = (
  overrides?: Partial<TypeCheck>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'TypeCheck'} & TypeCheck => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('TypeCheck');
  return {
    __typename: 'TypeCheck',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'decet',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'ut',
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    success: overrides && overrides.hasOwnProperty('success') ? overrides.success! : true,
  };
};

export const buildUnauthorizedError = (
  overrides?: Partial<UnauthorizedError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'UnauthorizedError'} & UnauthorizedError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UnauthorizedError');
  return {
    __typename: 'UnauthorizedError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'sumptus',
  };
};

export const buildUnknownPipeline = (
  overrides?: Partial<UnknownPipeline>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'UnknownPipeline'} & UnknownPipeline => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UnknownPipeline');
  return {
    __typename: 'UnknownPipeline',
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'agnitio',
    solidSelection:
      overrides && overrides.hasOwnProperty('solidSelection') ? overrides.solidSelection! : [],
  };
};

export const buildUnpartitionedAssetConditionEvaluationNode = (
  overrides?: Partial<UnpartitionedAssetConditionEvaluationNode>,
  _relationshipsToOmit: Set<string> = new Set(),
): {
  __typename: 'UnpartitionedAssetConditionEvaluationNode';
} & UnpartitionedAssetConditionEvaluationNode => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UnpartitionedAssetConditionEvaluationNode');
  return {
    __typename: 'UnpartitionedAssetConditionEvaluationNode',
    childUniqueIds:
      overrides && overrides.hasOwnProperty('childUniqueIds') ? overrides.childUniqueIds! : [],
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'ciminatio',
    endTimestamp:
      overrides && overrides.hasOwnProperty('endTimestamp') ? overrides.endTimestamp! : 3.2,
    entityKey:
      overrides && overrides.hasOwnProperty('entityKey')
        ? overrides.entityKey!
        : relationshipsToOmit.has('AssetCheckhandle')
          ? ({} as AssetCheckhandle)
          : buildAssetCheckhandle({}, relationshipsToOmit),
    metadataEntries:
      overrides && overrides.hasOwnProperty('metadataEntries') ? overrides.metadataEntries! : [],
    startTimestamp:
      overrides && overrides.hasOwnProperty('startTimestamp') ? overrides.startTimestamp! : 2.9,
    status:
      overrides && overrides.hasOwnProperty('status')
        ? overrides.status!
        : AssetConditionEvaluationStatus.FALSE,
    uniqueId: overrides && overrides.hasOwnProperty('uniqueId') ? overrides.uniqueId! : 'provident',
  };
};

export const buildUnpartitionedAssetStatus = (
  overrides?: Partial<UnpartitionedAssetStatus>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'UnpartitionedAssetStatus'} & UnpartitionedAssetStatus => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UnpartitionedAssetStatus');
  return {
    __typename: 'UnpartitionedAssetStatus',
    assetKey:
      overrides && overrides.hasOwnProperty('assetKey')
        ? overrides.assetKey!
        : relationshipsToOmit.has('AssetKey')
          ? ({} as AssetKey)
          : buildAssetKey({}, relationshipsToOmit),
    failed: overrides && overrides.hasOwnProperty('failed') ? overrides.failed! : true,
    inProgress: overrides && overrides.hasOwnProperty('inProgress') ? overrides.inProgress! : false,
    materialized:
      overrides && overrides.hasOwnProperty('materialized') ? overrides.materialized! : false,
  };
};

export const buildUnsupportedOperationError = (
  overrides?: Partial<UnsupportedOperationError>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'UnsupportedOperationError'} & UnsupportedOperationError => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UnsupportedOperationError');
  return {
    __typename: 'UnsupportedOperationError',
    message: overrides && overrides.hasOwnProperty('message') ? overrides.message! : 'voluptatum',
  };
};

export const buildUrlCodeReference = (
  overrides?: Partial<UrlCodeReference>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'UrlCodeReference'} & UrlCodeReference => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UrlCodeReference');
  return {
    __typename: 'UrlCodeReference',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'ab',
    url: overrides && overrides.hasOwnProperty('url') ? overrides.url! : 'atavus',
  };
};

export const buildUrlMetadataEntry = (
  overrides?: Partial<UrlMetadataEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'UrlMetadataEntry'} & UrlMetadataEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UrlMetadataEntry');
  return {
    __typename: 'UrlMetadataEntry',
    description:
      overrides && overrides.hasOwnProperty('description') ? overrides.description! : 'spero',
    label: overrides && overrides.hasOwnProperty('label') ? overrides.label! : 'venia',
    url: overrides && overrides.hasOwnProperty('url') ? overrides.url! : 'sublime',
  };
};

export const buildUsedSolid = (
  overrides?: Partial<UsedSolid>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'UsedSolid'} & UsedSolid => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UsedSolid');
  return {
    __typename: 'UsedSolid',
    definition:
      overrides && overrides.hasOwnProperty('definition')
        ? overrides.definition!
        : (relationshipsToOmit.has('CompositeSolidDefinition')
            ? ({} as CompositeSolidDefinition)
            : buildCompositeSolidDefinition({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('SolidDefinition')
            ? ({} as SolidDefinition)
            : buildSolidDefinition({}, relationshipsToOmit)),
    invocations: overrides && overrides.hasOwnProperty('invocations') ? overrides.invocations! : [],
  };
};

export const buildUserAssetOwner = (
  overrides?: Partial<UserAssetOwner>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'UserAssetOwner'} & UserAssetOwner => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UserAssetOwner');
  return {
    __typename: 'UserAssetOwner',
    email: overrides && overrides.hasOwnProperty('email') ? overrides.email! : 'avarus',
  };
};

export const buildUserDefinitionOwner = (
  overrides?: Partial<UserDefinitionOwner>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'UserDefinitionOwner'} & UserDefinitionOwner => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('UserDefinitionOwner');
  return {
    __typename: 'UserDefinitionOwner',
    email: overrides && overrides.hasOwnProperty('email') ? overrides.email! : 'calcar',
  };
};

export const buildWaitingOnKeysRuleEvaluationData = (
  overrides?: Partial<WaitingOnKeysRuleEvaluationData>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'WaitingOnKeysRuleEvaluationData'} & WaitingOnKeysRuleEvaluationData => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('WaitingOnKeysRuleEvaluationData');
  return {
    __typename: 'WaitingOnKeysRuleEvaluationData',
    waitingOnAssetKeys:
      overrides && overrides.hasOwnProperty('waitingOnAssetKeys')
        ? overrides.waitingOnAssetKeys!
        : [],
  };
};

export const buildWorkspace = (
  overrides?: Partial<Workspace>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'Workspace'} & Workspace => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('Workspace');
  return {
    __typename: 'Workspace',
    id: overrides && overrides.hasOwnProperty('id') ? overrides.id! : 'pax',
    locationEntries:
      overrides && overrides.hasOwnProperty('locationEntries') ? overrides.locationEntries! : [],
  };
};

export const buildWorkspaceLocationEntry = (
  overrides?: Partial<WorkspaceLocationEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'WorkspaceLocationEntry'} & WorkspaceLocationEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('WorkspaceLocationEntry');
  return {
    __typename: 'WorkspaceLocationEntry',
    definitionsSource:
      overrides && overrides.hasOwnProperty('definitionsSource')
        ? overrides.definitionsSource!
        : DefinitionsSource.CODE_SERVER,
    defsStateInfo:
      overrides && overrides.hasOwnProperty('defsStateInfo')
        ? overrides.defsStateInfo!
        : relationshipsToOmit.has('DefsStateInfo')
          ? ({} as DefsStateInfo)
          : buildDefsStateInfo({}, relationshipsToOmit),
    displayMetadata:
      overrides && overrides.hasOwnProperty('displayMetadata') ? overrides.displayMetadata! : [],
    featureFlags:
      overrides && overrides.hasOwnProperty('featureFlags') ? overrides.featureFlags! : [],
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '70da5a98-8bf2-4891-9a84-f3068a6c1a9a',
    loadStatus:
      overrides && overrides.hasOwnProperty('loadStatus')
        ? overrides.loadStatus!
        : RepositoryLocationLoadStatus.LOADED,
    locationOrLoadError:
      overrides && overrides.hasOwnProperty('locationOrLoadError')
        ? overrides.locationOrLoadError!
        : relationshipsToOmit.has('PythonError')
          ? ({} as PythonError)
          : buildPythonError({}, relationshipsToOmit),
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'versus',
    permissions: overrides && overrides.hasOwnProperty('permissions') ? overrides.permissions! : [],
    updatedTimestamp:
      overrides && overrides.hasOwnProperty('updatedTimestamp') ? overrides.updatedTimestamp! : 2.7,
    versionKey:
      overrides && overrides.hasOwnProperty('versionKey') ? overrides.versionKey! : 'collum',
  };
};

export const buildWorkspaceLocationStatusEntries = (
  overrides?: Partial<WorkspaceLocationStatusEntries>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'WorkspaceLocationStatusEntries'} & WorkspaceLocationStatusEntries => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('WorkspaceLocationStatusEntries');
  return {
    __typename: 'WorkspaceLocationStatusEntries',
    entries: overrides && overrides.hasOwnProperty('entries') ? overrides.entries! : [],
  };
};

export const buildWorkspaceLocationStatusEntry = (
  overrides?: Partial<WorkspaceLocationStatusEntry>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'WorkspaceLocationStatusEntry'} & WorkspaceLocationStatusEntry => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('WorkspaceLocationStatusEntry');
  return {
    __typename: 'WorkspaceLocationStatusEntry',
    id:
      overrides && overrides.hasOwnProperty('id')
        ? overrides.id!
        : '55a8a7fb-1ce3-4978-bc8d-880cba00706d',
    loadStatus:
      overrides && overrides.hasOwnProperty('loadStatus')
        ? overrides.loadStatus!
        : RepositoryLocationLoadStatus.LOADED,
    name: overrides && overrides.hasOwnProperty('name') ? overrides.name! : 'coerceo',
    permissions: overrides && overrides.hasOwnProperty('permissions') ? overrides.permissions! : [],
    updateTimestamp:
      overrides && overrides.hasOwnProperty('updateTimestamp') ? overrides.updateTimestamp! : 7.1,
    versionKey:
      overrides && overrides.hasOwnProperty('versionKey') ? overrides.versionKey! : 'sonitus',
  };
};

export const buildWrappingConfigType = (
  overrides?: Partial<WrappingConfigType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'WrappingConfigType'} & WrappingConfigType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('WrappingConfigType');
  return {
    __typename: 'WrappingConfigType',
    ofType:
      overrides && overrides.hasOwnProperty('ofType')
        ? overrides.ofType!
        : (relationshipsToOmit.has('ArrayConfigType')
            ? ({} as ArrayConfigType)
            : buildArrayConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('CompositeConfigType')
            ? ({} as CompositeConfigType)
            : buildCompositeConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('EnumConfigType')
            ? ({} as EnumConfigType)
            : buildEnumConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('MapConfigType')
            ? ({} as MapConfigType)
            : buildMapConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableConfigType')
            ? ({} as NullableConfigType)
            : buildNullableConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularConfigType')
            ? ({} as RegularConfigType)
            : buildRegularConfigType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('ScalarUnionConfigType')
            ? ({} as ScalarUnionConfigType)
            : buildScalarUnionConfigType({}, relationshipsToOmit)),
  };
};

export const buildWrappingDagsterType = (
  overrides?: Partial<WrappingDagsterType>,
  _relationshipsToOmit: Set<string> = new Set(),
): {__typename: 'WrappingDagsterType'} & WrappingDagsterType => {
  const relationshipsToOmit: Set<string> = new Set(_relationshipsToOmit);
  relationshipsToOmit.add('WrappingDagsterType');
  return {
    __typename: 'WrappingDagsterType',
    ofType:
      overrides && overrides.hasOwnProperty('ofType')
        ? overrides.ofType!
        : (relationshipsToOmit.has('ListDagsterType')
            ? ({} as ListDagsterType)
            : buildListDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('NullableDagsterType')
            ? ({} as NullableDagsterType)
            : buildNullableDagsterType({}, relationshipsToOmit)) ||
          (relationshipsToOmit.has('RegularDagsterType')
            ? ({} as RegularDagsterType)
            : buildRegularDagsterType({}, relationshipsToOmit)),
  };
};
