/** Internal type. DO NOT USE DIRECTLY. */
type Exact<T extends {[key: string]: unknown}> = {[K in keyof T]: T[K]};
/** Internal type. DO NOT USE DIRECTLY. */
export type Incremental<T> =
  | T
  | {[P in keyof T]?: P extends ' $fragmentName' | '__typename' ? T[P] : never};
// Generated GraphQL types, do not edit manually.

import * as Types from '../../graphql/types';

export type AssetKeyInput = {
  path: Array<string>;
};

export type BackfillPreviewQueryVariables = Exact<{
  partitionNames?: Array<string> | string | null | undefined;
  assetKeys: Array<Types.AssetKeyInput> | Types.AssetKeyInput;
  allPartitions?: boolean | null | undefined;
  includeMissingUpstream?: boolean | null | undefined;
}>;

export type BackfillPreviewQuery = {
  __typename: 'Query';
  assetBackfillPreview: Array<{
    __typename: 'AssetPartitions';
    assetKey: {__typename: 'AssetKey'; path: Array<string>};
    partitions: {
      __typename: 'AssetBackfillTargetPartitions';
      partitionKeys: Array<string> | null;
      ranges: Array<{__typename: 'PartitionKeyRange'; start: string; end: string}> | null;
    } | null;
  }>;
};

export const BackfillPreviewQueryVersion =
  '311123f3ba1fe6483867526bafbc345a9c87ec8a27fe5cc07e0e4eed64dea7c3';
