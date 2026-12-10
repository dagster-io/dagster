import {useCallback, useContext, useLayoutEffect, useMemo, useState} from 'react';

import {ApolloClient, ApolloQueryResult, gql, useApolloClient} from '../apollo-client';
import {WorkspaceAssetNode} from './WorkspaceAssetNode';
import {PYTHON_ERROR_FRAGMENT} from '../app/PythonErrorFragment';
import {PythonErrorFragment} from '../app/types/PythonErrorFragment.types';
import {usePrefixedCacheKey} from '../app/usePrefixedCacheKey';
import {tokenForAssetKey} from '../asset-graph/Utils';
import {AssetNodeKeyFragment} from '../asset-graph/types/AssetNode.types';
import {AssetGroupSelector} from '../graphql/types';
import {CacheData} from '../search/useIndexedDBCachedQuery';
import {hashObject} from '../util/hashObject';
import {cache, deleteCache} from '../util/idb-lru-cache';
import {weakMapMemoize} from '../util/weakMapMemoize';
import {
  AssetRecordsQuery,
  AssetRecordsQueryVariables,
  AssetRecordsQueryVersion,
} from './types/useAllAssets.types';
import {WorkspaceContext} from '../workspace/WorkspaceContext/WorkspaceContext';
import {
  LocationWorkspaceAssetsQuery,
  RepositoryAssetFragment,
} from '../workspace/WorkspaceContext/types/WorkspaceQueries.types';

export type {WorkspaceAssetNode};

export type AssetRecord = Extract<
  AssetRecordsQuery['assetRecordsOrError'],
  {__typename: 'AssetRecordConnection'}
>['assets'][0];

// Retries back off and then stay at the last delay while anything is subscribed.
const RETRY_DELAYS_MS = [1000, 10_000, 60_000, 5 * 60_000];
// Records only add or drop keys that have no definition, so a subscriber refetches them only
// once they're this old. There's no poll.
const STALE_AFTER_MS = 10 * 60_000;

const DEFAULT_BATCH_LIMIT = 1000;

const NO_RECORDS: AssetRecord[] = [];

// Frozen since it's shared by every skipped caller. Cast because the hook's return type is mutable.
const NO_ASSETS = Object.freeze([]) as unknown as ReturnType<
  typeof combineSDAsAndExternalAssetsAndFilterByGroup
>;

// Note: This hook is a bit odd - we use weakMapMemoize instead of useMemo! We do this
// so that many instances of `useAllAssetsNodes` (eg: in a scrolling list of assets
// each using useAssetHealthData) all share the SAME cache of allAssetNodes / allAssetKeys.
// Otherwise there's one-computation-per-hook, even with correct use of useMemo.
//
export const nodesAndKeysForEntries = weakMapMemoize(
  (assetEntries: Record<string, LocationWorkspaceAssetsQuery>) => {
    const allAssetNodes = getAllAssetNodes(assetEntries);
    const allAssetKeys = new Set(allAssetNodes.map((node) => tokenForAssetKey(node.key)));
    return {allAssetKeys, allAssetNodes};
  },
);

export function useAllAssetsNodes() {
  const {assetEntries, loadingAssets: loading} = useContext(WorkspaceContext);
  const {allAssetNodes, allAssetKeys} = nodesAndKeysForEntries(assetEntries);
  return {assets: allAssetNodes, allAssetKeys, loading};
}

export function useAllAssets({
  groupSelector,
  batchLimit = DEFAULT_BATCH_LIMIT,
  skip = false,
}: {
  groupSelector?: AssetGroupSelector;
  batchLimit?: number;
  // Don't subscribe, which avoids starting the asset records fetch / poll loop.
  skip?: boolean;
} = {}) {
  const client = useApolloClient();
  const manager = getFetchManager(client, usePrefixedCacheKey('MaterializedAssets'));
  const [materializedAssets, setMaterializedAssets] = useState<AssetRecord[]>(() => {
    const assetsOrError = manager.getAssetsOrError();
    if (assetsOrError instanceof Array) {
      return assetsOrError;
    }
    return NO_RECORDS;
  });

  const [recordsLoading, setRecordsLoading] = useState(() => manager.getAssetsOrError() === null);
  const [error, setError] = useState<PythonErrorFragment | null>(null);
  useLayoutEffect(() => {
    if (skip) {
      return;
    }
    let didCleanup = false;
    // Start from this manager's state; another deployment's manager may hold an error or nothing.
    const current = manager.getAssetsOrError();
    setMaterializedAssets(current instanceof Array ? current : NO_RECORDS);
    setRecordsLoading(current === null);
    setError(null);
    manager.setBatchLimit(batchLimit);
    const unsubscribe = manager.subscribe({
      onData: (assetsOrError) => {
        if (didCleanup) {
          return;
        }
        if (assetsOrError instanceof Array) {
          setMaterializedAssets(assetsOrError);
          setError(null);
        } else {
          setError(assetsOrError);
        }
        setRecordsLoading(false);
      },
      // The manager keeps retrying; show the definitions alone rather than loading forever.
      onRequestFailed: () => {
        if (!didCleanup) {
          setRecordsLoading(false);
        }
      },
    });
    return () => {
      didCleanup = true;
      unsubscribe();
    };
  }, [manager, batchLimit, skip]);

  const {assets: allAssetNodes, loading: allAssetNodesLoading} = useAllAssetsNodes();
  const {refetch: refetchWorkspace} = useContext(WorkspaceContext);

  // Refetches the asset definitions along with the records.
  const refresh = useCallback(async () => {
    await Promise.all([
      // The default context rejects when there's no WorkspaceProvider, which shouldn't fail
      // the records refresh.
      refetchWorkspace().catch(() => {}),
      manager.fetchAssets(),
    ]);
  }, [refetchWorkspace, manager]);

  const allAssetNodesByKey = useMemo(() => getAllAssetNodesByKey(allAssetNodes), [allAssetNodes]);

  const assets = useMemo(
    () =>
      skip
        ? NO_ASSETS
        : combineSDAsAndExternalAssetsAndFilterByGroup(
            allAssetNodesByKey,
            materializedAssets,
            allAssetNodes,
            groupSelector,
          ),
    [skip, allAssetNodesByKey, materializedAssets, allAssetNodes, groupSelector],
  );

  const assetsByAssetKey = useMemo(() => getAssetsByAssetKey(assets), [assets]);

  return {
    assets,
    // Asset definitions. Records for assets without definitions can take dozens of sequential
    // pages; check `assetRecordsLoading` too before treating a missing key or a count as final.
    assetsLoading: skip || allAssetNodesLoading,
    assetRecordsLoading: !skip && recordsLoading,
    query: manager.fetchAssets,
    refresh,
    assetsByAssetKey,
    error,
  };
}

export type Asset = ReturnType<typeof useAllAssets>['assets'][number];

// One-time migration: delete the database that every deployment used to share. Safe to remove
// once old clients have cleaned it up.
let didDeleteUnscopedCache = false;
function deleteUnscopedCache() {
  if (didDeleteUnscopedCache) {
    return;
  }
  didDeleteUnscopedCache = true;
  deleteCache('MaterializedAssets');
}

const getFetchManager = weakMapMemoize(
  (client: ApolloClient<any>, dbName: string) => new FetchManager(client, dbName),
);

type FetchSubscriber = {
  onData: (assetsOrError: AssetRecord[] | PythonErrorFragment) => void;
  // A request threw (eg: a network error), so no data arrived.
  onRequestFailed: () => void;
};

class FetchManager {
  private _assetsOrError: AssetRecord[] | PythonErrorFragment | null = null;
  private _subscribers = new Set<FetchSubscriber>();
  private _fetchPromise: Promise<AssetRecord[] | PythonErrorFragment> | null = null;
  private _fetchedAt: number | null = null;
  private _retryTimeout: ReturnType<typeof setTimeout> | null = null;
  private _retryCount = 0;
  private _batchLimit = DEFAULT_BATCH_LIMIT;
  private _cache: ReturnType<typeof cache<CacheData<AssetRecord[]>>>;

  constructor(
    private readonly client: ApolloClient<any>,
    dbName: string,
  ) {
    this._cache = cache<CacheData<AssetRecord[]>>({dbName, maxCount: 1});
    this.loadFromIndexedDB(); // Load from IndexedDB on construction, intentionally not awaited.
    deleteUnscopedCache();
  }

  subscribe(subscriber: FetchSubscriber) {
    this._subscribers.add(subscriber);
    this.fetchIfStale();

    if (this._assetsOrError) {
      subscriber.onData(this._assetsOrError);
    } else if (this._retryTimeout && !this._fetchPromise) {
      // With no data and nothing in flight, a pending retry means the last request threw.
      subscriber.onRequestFailed();
    }

    return () => {
      this._subscribers.delete(subscriber);
      if (!this._subscribers.size) {
        this.cancelRetry();
      }
    };
  }

  private async loadFromIndexedDB() {
    const result = await this._cache.get('data');
    if (!result) {
      return;
    }
    const {data, version} = result.value;
    if (version !== AssetRecordsQueryVersion) {
      // Once a fetch has succeeded, its own save replaces this entry.
      if (this._fetchedAt === null) {
        this._cache.delete('data');
      }
    } else if (data && !this._assetsOrError) {
      this._assetsOrError = data;
      this._subscribers.forEach((subscriber) => subscriber.onData(data));
    }
  }

  private saveToIndexedDB(data: AssetRecord[]) {
    this._cache.set('data', {data, version: AssetRecordsQueryVersion});
  }

  // A pending retry also stands in for the fetch, so mounting more subscribers while the
  // records are failing doesn't send more requests.
  private fetchIfStale() {
    if (this._fetchPromise || this._retryTimeout) {
      return;
    }
    const isFresh =
      this._assetsOrError instanceof Array &&
      this._fetchedAt !== null &&
      Date.now() - this._fetchedAt < STALE_AFTER_MS;
    if (!isFresh) {
      // fetchAssets schedules the retry, and the Apollo error link already reports request errors.
      this.fetchAssets().catch(() => {});
    }
  }

  private scheduleRetry() {
    if (this._retryTimeout || !this._subscribers.size) {
      return;
    }
    const delay = RETRY_DELAYS_MS[Math.min(this._retryCount, RETRY_DELAYS_MS.length - 1)];
    this._retryCount++;
    this._retryTimeout = setTimeout(() => {
      this._retryTimeout = null;
      this.fetchAssets().catch(() => {});
    }, delay);
  }

  private cancelRetry() {
    if (this._retryTimeout) {
      clearTimeout(this._retryTimeout);
      this._retryTimeout = null;
    }
    this._retryCount = 0;
  }

  public fetchAssets = async () => {
    if (this._fetchPromise) {
      return this._fetchPromise;
    }
    if (!this._subscribers.size) {
      return;
    }
    let nextAssetsOrError: AssetRecord[] | PythonErrorFragment;
    try {
      this._fetchPromise = fetchAssets(this.client, this._batchLimit);
      nextAssetsOrError = await this._fetchPromise;
    } catch (error) {
      // Cleared before notifying (not in a `finally`) so a handler can subscribe or start a
      // new request without it being dropped.
      this._fetchPromise = null;
      this.scheduleRetry();
      [...this._subscribers].forEach((subscriber) => subscriber.onRequestFailed());
      throw error;
    }
    this._fetchPromise = null;
    const didChange = hashObject(nextAssetsOrError) !== hashObject(this._assetsOrError);
    this._assetsOrError = nextAssetsOrError;

    if (nextAssetsOrError instanceof Array) {
      this._fetchedAt = Date.now();
      this.cancelRetry();
      if (didChange) {
        setTimeout(() => {
          this.saveToIndexedDB(nextAssetsOrError);
        }, 32);
      }
    } else {
      this.scheduleRetry();
    }
    if (didChange) {
      this._subscribers.forEach((subscriber) => subscriber.onData(nextAssetsOrError));
    }
    return nextAssetsOrError;
  };

  setBatchLimit(batchLimit: number) {
    this._batchLimit = batchLimit;
  }

  getAssetsOrError() {
    return this._assetsOrError;
  }
}

async function fetchAssets(client: ApolloClient<any>, batchLimit: number) {
  let cursor = undefined;
  let hasMore = true;
  const assets: AssetRecord[] = [];
  while (hasMore) {
    const result: ApolloQueryResult<AssetRecordsQuery> = await client.query<
      AssetRecordsQuery,
      AssetRecordsQueryVariables
    >({
      query: ASSET_RECORDS_QUERY,
      variables: {cursor, limit: batchLimit},
      // Nothing else reads these records, and normalizing every page blocks the main thread.
      fetchPolicy: 'no-cache',
    });
    if (!result || result.error) {
      throw new Error(result.error?.message ?? 'Unknown error');
    }
    if (result.data.assetRecordsOrError.__typename === 'AssetRecordConnection') {
      hasMore = result.data.assetRecordsOrError.assets.length === batchLimit;
      cursor = result.data.assetRecordsOrError.cursor;
      assets.push(...result.data.assetRecordsOrError.assets);
    }
    if (result.data.assetRecordsOrError.__typename === 'PythonError') {
      return result.data.assetRecordsOrError;
    }
  }
  return assets;
}

// Single pass over every loaded asset entry that produces:
//   - `repoScopedNodes`: each per-repo `RepositoryAssetFragment` paired with
//     the repo stamp from its parent location/repo. The stamp is shared by
//     every node from the same repo. These are still per-repo nodes — the
//     merge into `WorkspaceAssetNode` happens in `getAssets`, which picks one
//     repo as the primary representative when an asset is defined in multiple
//     repos.
//   - `childrenByAssetKey`: workspace-wide reverse index over `dependencyKeys`,
//     keyed by `tokenForAssetKey(parent)`. Used in the next pass to stamp
//     workspace-scoped `dependedByKeys` on the merged node.
type FlatAssetEntries = {
  repoScopedNodes: Array<{
    node: RepositoryAssetFragment;
    repository: WorkspaceAssetNode['repository'];
  }>;
  childrenByAssetKey: Map<string, AssetNodeKeyFragment[]>;
};

const flatMapAssetEntries = weakMapMemoize(
  (assetEntries: Record<string, LocationWorkspaceAssetsQuery>): FlatAssetEntries => {
    const repoScopedNodes: FlatAssetEntries['repoScopedNodes'] = [];
    const childrenByAssetKey = new Map<string, AssetNodeKeyFragment[]>();

    for (const entry of Object.values(assetEntries)) {
      if (
        entry.workspaceLocationEntryOrError?.__typename !== 'WorkspaceLocationEntry' ||
        entry.workspaceLocationEntryOrError.locationOrLoadError?.__typename !== 'RepositoryLocation'
      ) {
        continue;
      }
      const location = entry.workspaceLocationEntryOrError.locationOrLoadError;
      const locationStamp = {
        __typename: 'RepositoryLocation' as const,
        id: location.id,
        name: location.name,
      };
      for (const repo of location.repositories) {
        const repoStamp = {
          __typename: 'Repository' as const,
          id: repo.id,
          name: repo.name,
          location: locationStamp,
        };
        for (const node of repo.assetNodes) {
          repoScopedNodes.push({node, repository: repoStamp});
          for (const dep of node.dependencyKeys ?? []) {
            const token = tokenForAssetKey(dep);
            const existing = childrenByAssetKey.get(token);
            if (existing) {
              existing.push(node.assetKey);
            } else {
              childrenByAssetKey.set(token, [node.assetKey]);
            }
          }
        }
      }
    }

    return {repoScopedNodes, childrenByAssetKey};
  },
);

const getAllAssetNodes = weakMapMemoize(
  (assetEntries: Record<string, LocationWorkspaceAssetsQuery>) => {
    const {repoScopedNodes, childrenByAssetKey} = flatMapAssetEntries(assetEntries);
    return getAssets(repoScopedNodes, childrenByAssetKey);
  },
);

const getAllAssetNodesByKey = weakMapMemoize(
  (allAssetNodes: ReturnType<typeof getAllAssetNodes>) => {
    return allAssetNodes.reduce(
      (acc, assetNode) => {
        acc[tokenForAssetKey(assetNode.key)] = true;
        return acc;
      },
      {} as Record<string, boolean>,
    );
  },
);

const getAssets = weakMapMemoize(
  (
    repoScopedNodes: FlatAssetEntries['repoScopedNodes'],
    childrenByAssetKey: ReadonlyMap<string, AssetNodeKeyFragment[]>,
  ) => {
    const softwareDefinedAssetsWithDuplicates = repoScopedNodes.map(({node, repository}) => {
      const definition: WorkspaceAssetNode = {
        ...node,
        repository,
        dependedByKeys: childrenByAssetKey.get(tokenForAssetKey(node.assetKey)) ?? [],
      };
      return {
        __typename: 'Asset' as const,
        id: node.id,
        key: node.assetKey,
        definition,
      };
    });

    const softwareDefinedAssetsByAssetKey: Record<
      string,
      (typeof softwareDefinedAssetsWithDuplicates)[number][]
    > = {};
    const keysWithMultipleDefinitions: Set<string> = new Set();
    for (const asset of softwareDefinedAssetsWithDuplicates) {
      const key = tokenForAssetKey(asset.key);
      softwareDefinedAssetsByAssetKey[key] = softwareDefinedAssetsByAssetKey[key] || [];
      softwareDefinedAssetsByAssetKey[key].push(asset);
      if (softwareDefinedAssetsByAssetKey[key].length > 1) {
        keysWithMultipleDefinitions.add(key);
      }
    }

    const softwareDefinedAssets: (typeof softwareDefinedAssetsWithDuplicates)[number][] = [];

    const addedKeys = new Set();

    softwareDefinedAssetsWithDuplicates.forEach((asset) => {
      /**
       * Return a materialization node if it exists, otherwise return an observable node if it
       * exists, otherwise return any non-stub node, otherwise return any node.
       * This exists to preserve implicit behavior, where the
       * materialization node was previously preferred over the observable node. This is a
       * temporary measure until we can appropriately scope the accessors that could apply to
       * either a materialization or observation node.
       * This property supports existing behavior but it should be phased out, because it relies on
       * materialization nodes shadowing observation nodes that would otherwise be exposed.
       */
      const key = tokenForAssetKey(asset.key);
      const duplicate = addedKeys.has(key);
      addedKeys.add(key);
      if (duplicate) {
        return;
      }
      if (!keysWithMultipleDefinitions.has(key)) {
        softwareDefinedAssets.push(asset);
        return;
      }
      const materializableAsset = softwareDefinedAssetsByAssetKey[key]?.find(
        (a) => a.definition?.isMaterializable,
      );
      const observableAsset = softwareDefinedAssetsByAssetKey[key]?.find(
        (a) => a.definition?.isObservable,
      );
      const nonGeneratedAsset = softwareDefinedAssetsByAssetKey[key]?.find(
        (a) => !a.definition?.isAutoCreatedStub && a.definition,
      );
      const assetWithRepo = softwareDefinedAssetsByAssetKey[key]?.find((a) => !!a.definition);
      const anyAsset = softwareDefinedAssetsByAssetKey[key]?.[0];

      const assetToReturn =
        materializableAsset || observableAsset || nonGeneratedAsset || assetWithRepo || anyAsset;

      softwareDefinedAssets.push(
        // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
        combineAssetDefinitions(assetToReturn!, softwareDefinedAssetsByAssetKey[key]!),
      );
    });

    return softwareDefinedAssets;
  },
);

const filteredSDAs = weakMapMemoize(
  (sdaAssets: ReturnType<typeof getAssets>, groupSelector?: AssetGroupSelector) => {
    if (!groupSelector) {
      return sdaAssets;
    }
    return sdaAssets.filter(
      (asset) =>
        asset.definition?.groupName === groupSelector.groupName &&
        asset.definition?.repository.name === groupSelector.repositoryName &&
        asset.definition?.repository.location.name === groupSelector.repositoryLocationName,
    );
  },
);

const combineSDAsAndExternalAssetsAndFilterByGroup = weakMapMemoize(
  (
    allAssetNodesByKey: Record<string, boolean>,
    materializedAssets: AssetRecord[],
    sdaAssets: ReturnType<typeof getAssets>,
    groupSelector?: AssetGroupSelector,
  ) => {
    const externalAssets = materializedAssets
      .filter((asset) => !allAssetNodesByKey[tokenForAssetKey(asset.key)])
      .map((externalAsset) => ({
        __typename: 'Asset' as const,
        id: externalAsset.id,
        key: externalAsset.key,
        definition: null,
      }));

    return [...filteredSDAs(sdaAssets, groupSelector), ...externalAssets];
  },
);

const getAssetsByAssetKey = weakMapMemoize(
  (assets: ReturnType<typeof combineSDAsAndExternalAssetsAndFilterByGroup>) => {
    return new Map(assets.map((asset) => [tokenForAssetKey(asset.key), asset]));
  },
);

// The set of fields that should be merged by unioning the values from all SDA definitions across all code locations.
// Keep this in sync with the python code that merges the SDA definitions: https://github.com/dagster-io/dagster/blob/22e79ea7024bd13b197e3a2f66401197badceb75/python_modules/dagster/dagster/_core/definitions/remote_asset_graph.py#L239
const MERGE_ARRAY_KEYS = [
  'jobNames',
  'kinds',
  'opNames',
  'owners',
  'tags',
  'dependencyKeys',
] as const;

// The set of fields that should be merged by taking the union of the values from all SDA definitions across all code locations.
// Keep this in sync with the python code that merges the SDA definitions: https://github.com/dagster-io/dagster/blob/22e79ea7024bd13b197e3a2f66401197badceb75/python_modules/dagster/dagster/_core/definitions/remote_asset_graph.py#L239
const MERGE_BOOLEAN_KEYS = [
  'isPartitioned',
  'isExecutable',
  'isObservable',
  'isMaterializable',
  'hasAssetChecks', // maps to check_keys
] as const;

const combineAssetDefinitions = weakMapMemoize(
  (
    asset: ReturnType<typeof getAssets>[number],
    sdas: ReturnType<typeof getAssets>,
  ): ReturnType<typeof getAssets>[number] => {
    // A freshness policy is typically declared on only one of the definitions, so take the first
    // non-null value in the same priority order used to pick the representative definition
    // (materializable, then observable, then non-stub, then any). Keep this in sync with
    // `RemoteWorkspaceAssetNode.freshness_policy` in
    // python_modules/dagster/dagster/_core/definitions/assets/graph/remote_asset_graph.py
    const prioritizedDefinitions = [
      ...sdas.filter((sda) => sda.definition?.isMaterializable),
      ...sdas.filter((sda) => sda.definition?.isObservable),
      ...sdas.filter((sda) => sda.definition && !sda.definition.isAutoCreatedStub),
      ...sdas,
    ].map((sda) => sda.definition);
    return {
      ...asset,
      definition: {
        ...asset.definition,
        ...MERGE_ARRAY_KEYS.reduce(
          (acc, key) => {
            acc[key] = Array.from(
              new Set(sdas.map((sda) => sda.definition[key]).flat()),
            ) as string[];
            return acc;
          },
          {} as Record<string, string[]>,
        ),
        ...MERGE_BOOLEAN_KEYS.reduce(
          (acc, key) => {
            acc[key] = sdas.some((sda) => sda.definition[key]);
            return acc;
          },
          {} as Record<string, boolean>,
        ),
        internalFreshnessPolicy:
          prioritizedDefinitions.find((definition) => definition?.internalFreshnessPolicy != null)
            ?.internalFreshnessPolicy ?? null,
      },
    };
  },
);

export const ASSET_RECORDS_QUERY = gql`
  query AssetRecordsQuery($cursor: String, $limit: Int) {
    assetRecordsOrError(cursor: $cursor, limit: $limit) {
      ...PythonErrorFragment
      ... on AssetRecordConnection {
        assets {
          id
          key {
            path
          }
        }
        cursor
      }
    }
  }
  ${PYTHON_ERROR_FRAGMENT}
`;
