import {COMMON_COLLATOR} from '../app/Util';
import {displayNameForAssetKey, tokenForAssetKey} from '../asset-graph/Utils';
import {Check, sortedAssetChecks, sortedAssetKeys} from '../assets/AssetListUtils';
import {AssetKey} from '../assets/types';
import {DagsterTag} from '../runs/RunTag';
import {buildTagMap} from '../runs/buildTagMap';
import {getPartitionLabel} from '../runs/getPartitionLabel';
import {sortByValue} from '../util/sortByValue';

type Tags = {key: string; value: string}[];

/** The run or backfill the tick was opened from. Its group is listed first. */
export type TickOpenedFrom = {
  id: string;
  rootRunId?: string | null;
  tags: Tags;
};

type Tick = {
  requestedMaterializationsForAssets: {assetKey: AssetKey; partitionKeys: string[]}[];
  runIds?: string[];
  runs?: {
    id: string;
    tags: Tags;
    assetSelection: AssetKey[] | null;
    assetCheckSelection: Check[] | null;
  }[];
};

export type TickRequest =
  | {kind: 'asset'; assetKey: AssetKey; partitionKeys: string[]}
  | {kind: 'check'; assetKey: AssetKey; check: Check};

export type TickRequestGroup = {requests: TickRequest[]} & (
  | {kind: 'run'; id: string; isOpenedFrom: boolean; partitionLabel: string | null}
  | {kind: 'backfill'; id: string; hasDeletedRuns: boolean}
  | {kind: 'other'}
);

// A tick records its backfill's ID alongside its run IDs, which are UUIDs.
const BACKFILL_ID_PATTERN = /^[a-z]{8}$/;

// A check that runs with its asset is part of that asset's request.
const getRunRequests = (assetKeys: AssetKey[], checks: Check[]): TickRequest[] => {
  const assetTokens = new Set(assetKeys.map(tokenForAssetKey));
  return [
    ...sortedAssetKeys(assetKeys).map((assetKey) => ({
      kind: 'asset' as const,
      assetKey,
      partitionKeys: [],
    })),
    ...sortedAssetChecks(checks)
      .filter((check) => !assetTokens.has(tokenForAssetKey(check.assetKey)))
      .map((check) => ({kind: 'check' as const, assetKey: check.assetKey, check})),
  ];
};

// The API lists requested check names among an asset's partition keys, and includes assets that
// only had a check requested.
const omitRequestedChecks = (
  requested: Tick['requestedMaterializationsForAssets'],
  checks: Check[],
) => {
  const getCheckId = (assetKey: AssetKey, name: string) => JSON.stringify([assetKey.path, name]);
  const checkIds = new Set(checks.map(({assetKey, name}) => getCheckId(assetKey, name)));

  return requested.flatMap(({assetKey, partitionKeys}) => {
    const withoutChecks = partitionKeys.filter((key) => !checkIds.has(getCheckId(assetKey, key)));
    const isCheckOnly = partitionKeys.length > 0 && withoutChecks.length === 0;
    return isCheckOnly ? [] : [{assetKey, partitionKeys: withoutChecks}];
  });
};

/**
 * Groups a tick's requested assets and checks by the run or backfill that covers them. Ticks
 * without `runs` get a single `other` group.
 */
export const groupTickRequests = (tick: Tick, openedFrom?: TickOpenedFrom): TickRequestGroup[] => {
  const runs = tick.runs ?? [];
  const runIds = tick.runIds ?? [];

  const runGroups = runs.map(
    (run): TickRequestGroup => ({
      kind: 'run',
      id: run.id,
      isOpenedFrom: run.id === openedFrom?.id,
      partitionLabel: getPartitionLabel(buildTagMap(run.tags)),
      requests: getRunRequests(run.assetSelection ?? [], run.assetCheckSelection ?? []),
    }),
  );

  // A run that only checks an asset doesn't cover it. The backfill may be materializing it.
  const coveredTokens = new Set(
    runs.flatMap(({assetSelection}) => (assetSelection ?? []).map(tokenForAssetKey)),
  );
  const uncoveredRequests = sortByValue(
    omitRequestedChecks(
      tick.requestedMaterializationsForAssets,
      runs.flatMap(({assetCheckSelection}) => assetCheckSelection ?? []),
    ).filter(({assetKey}) => !coveredTokens.has(tokenForAssetKey(assetKey))),
    ({assetKey}) => displayNameForAssetKey(assetKey),
    COMMON_COLLATOR.compare,
  ).map(({assetKey, partitionKeys}) => ({kind: 'asset' as const, assetKey, partitionKeys}));

  // A tick launches at most one backfill, and never requests an asset in both a run and the
  // backfill, so the backfill covers whatever the runs don't.
  const backfillId = runIds.find((id) => BACKFILL_ID_PATTERN.test(id));
  const uncoveredGroup: TickRequestGroup = backfillId
    ? {
        kind: 'backfill',
        id: backfillId,
        hasDeletedRuns: runs.length < runIds.length - 1,
        requests: uncoveredRequests,
      }
    : {kind: 'other', requests: uncoveredRequests};

  // A retry isn't one of the tick's runs, so match the run it started from too.
  const leadingIds = new Set([
    openedFrom?.id,
    openedFrom?.rootRunId,
    openedFrom?.tags.find(({key}) => key === DagsterTag.Backfill)?.value,
  ]);
  const isLeading = (group: TickRequestGroup) => group.kind !== 'other' && leadingIds.has(group.id);
  const groups = [...runGroups, uncoveredGroup].filter(({requests}) => requests.length > 0);

  return [...groups.filter(isLeading), ...groups.filter((group) => !isLeading(group))];
};
