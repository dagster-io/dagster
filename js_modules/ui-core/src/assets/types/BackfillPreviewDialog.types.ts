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
  partitionNames: Array<string> | string;
  assetKeys: Array<Types.AssetKeyInput> | Types.AssetKeyInput;
  includeUpstream?: Types.InputMaybe<Types.Scalars['Boolean']['input']>;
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

export const BackfillPreviewQueryVersion = '524c16c4b03a2b37459239e5307b56e51ab81246ad6b3d19a0c056094c32a3bd';
