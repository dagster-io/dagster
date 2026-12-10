/** Internal type. DO NOT USE DIRECTLY. */
type Exact<T extends {[key: string]: unknown}> = {[K in keyof T]: T[K]};
/** Internal type. DO NOT USE DIRECTLY. */
export type Incremental<T> =
  | T
  | {[P in keyof T]?: P extends ' $fragmentName' | '__typename' ? T[P] : never};
// Generated GraphQL types, do not edit manually.

import * as Types from '../../graphql/types';

export type AssetLiveRunLogsSubscriptionVariables = Exact<{
  runId: string;
}>;

export type AssetLiveRunLogsSubscription = {
  __typename: 'Subscription';
  pipelineRunLogs:
    | {__typename: 'PipelineRunLogsSubscriptionFailure'}
    | {
        __typename: 'PipelineRunLogsSubscriptionSuccess';
        messages: Array<
          | {__typename: 'AlertFailureEvent'}
          | {__typename: 'AlertStartEvent'}
          | {__typename: 'AlertSuccessEvent'}
          | {
              __typename: 'AssetCheckEvaluationEvent';
              evaluation: {
                __typename: 'AssetCheckEvaluation';
                assetKey: {__typename: 'AssetKey'; path: Array<string>};
              };
            }
          | {__typename: 'AssetCheckEvaluationPlannedEvent'}
          | {
              __typename: 'AssetMaterializationPlannedEvent';
              assetKey: {__typename: 'AssetKey'; path: Array<string>} | null;
            }
          | {__typename: 'EngineEvent'}
          | {__typename: 'ExecutionStepFailureEvent'; stepKey: string | null}
          | {__typename: 'ExecutionStepInputEvent'}
          | {__typename: 'ExecutionStepOutputEvent'}
          | {__typename: 'ExecutionStepRestartEvent'}
          | {__typename: 'ExecutionStepResumedEvent'}
          | {__typename: 'ExecutionStepSkippedEvent'}
          | {__typename: 'ExecutionStepStartEvent'; stepKey: string | null}
          | {__typename: 'ExecutionStepSuccessEvent'}
          | {__typename: 'ExecutionStepSuspendedEvent'}
          | {__typename: 'ExecutionStepUpForRetryEvent'}
          | {__typename: 'ExternalRunLaunchedEvent'}
          | {__typename: 'ExternalRunResultFetchedEvent'}
          | {
              __typename: 'FailedToMaterializeEvent';
              assetKey: {__typename: 'AssetKey'; path: Array<string>} | null;
            }
          | {__typename: 'HandledOutputEvent'}
          | {__typename: 'HealthChangedEvent'}
          | {__typename: 'HookCompletedEvent'}
          | {__typename: 'HookErroredEvent'}
          | {__typename: 'HookSkippedEvent'}
          | {__typename: 'LoadedInputEvent'}
          | {__typename: 'LogMessageEvent'}
          | {__typename: 'LogsCapturedEvent'}
          | {
              __typename: 'MaterializationEvent';
              assetKey: {__typename: 'AssetKey'; path: Array<string>} | null;
            }
          | {__typename: 'ObjectStoreOperationEvent'}
          | {
              __typename: 'ObservationEvent';
              assetKey: {__typename: 'AssetKey'; path: Array<string>} | null;
            }
          | {__typename: 'ResourceInitFailureEvent'}
          | {__typename: 'ResourceInitStartedEvent'}
          | {__typename: 'ResourceInitSuccessEvent'}
          | {__typename: 'RunCanceledEvent'}
          | {__typename: 'RunCancelingEvent'}
          | {__typename: 'RunDequeuedEvent'}
          | {__typename: 'RunEnqueuedEvent'}
          | {__typename: 'RunFailureEvent'}
          | {__typename: 'RunResumedEvent'}
          | {__typename: 'RunStartEvent'}
          | {__typename: 'RunStartingEvent'}
          | {__typename: 'RunSuccessEvent'}
          | {__typename: 'RunSuspendedEvent'}
          | {__typename: 'StepExpectationResultEvent'}
          | {__typename: 'StepWorkerStartedEvent'}
          | {__typename: 'StepWorkerStartingEvent'}
        >;
      };
};

export const AssetLiveRunLogsSubscriptionVersion = 'd3ae8fb8b8500d37715da27d84b0840e19a175f27f6e62cc859473345a20f64d';
