import {createContext, useContext, useLayoutEffect, useMemo, useState} from 'react';

import {ApolloClient, ApolloQueryResult, gql, useApolloClient} from '../apollo-client';
import {WorkspaceAssetNode} from './WorkspaceAssetNode';
import {PYTHON_ERROR_FRAGMENT} from '../app/PythonErrorFragment';
import {PythonErrorFragment} from '../app/types/PythonErrorFragment.types';
import {tokenForAssetKey} from '../asset-graph/Utils';
import {AssetNodeKeyFragment} from '../asset-graph/types/AssetNode.types';
import {AssetGroupSelector} from '../graphql/types';
import {CacheData} from '../search/useIndexedDBCachedQuery';
import {hashObject} from '../util/hashObject';
import {cache} from '../util/idb-lru-cache';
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

const POLL_INTERVAL = 60000 * 5; // 5 minutes
const RETRY_INTERVAL = 1000; // 1 second

const DEFAULT_BATCH_LIMIT = 1000;

// The catalog fetches records as they become visible. Other callers retain the complete
// asset list, which is needed by graph and asset-detail views.
export const PaginatedAssetRecordsContext = createContext(false);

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
  const paginated = useContext(PaginatedAssetRecordsContext);
  const manager = paginated ? getPaginatedFetchManager(client) : getFetchManager(client);
  const [materializedAssets, setMaterializedAssets] = useState<AssetRecord[]>(() => {
    const assetsOrError = manager.getAssetsOrError();
    if (assetsOrError instanceof Array) {
      return assetsOrError;
    }
    return [];
  });

  const [loading, setLoading] = useState(true);
  const [hasMore, setHasMore] = useState(() => manager.hasMore());
  const [paginationError, setPaginationError] = useState(() => manager.getPaginationError());
  const [error, setError] = useState<PythonErrorFragment | null>(null);
  useLayoutEffect(() => {
    if (skip) {
      return;
    }
    let didCleanup = false;
    manager.setBatchLimit(batchLimit);
    const unsubscribe = manager.subscribe((assetsOrError) => {
      if (didCleanup) {
        return;
      }
      if (assetsOrError instanceof Array) {
        setMaterializedAssets(assetsOrError);
      } else {
        setError(assetsOrError);
      }
      setHasMore(manager.hasMore());
      setPaginationError(manager.getPaginationError());
      setLoading(false);
    });
    return () => {
      didCleanup = true;
      unsubscribe();
    };
  }, [manager, batchLimit, skip]);

  const {assets: allAssetNodes, loading: allAssetNodesLoading} = useAllAssetsNodes();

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
    loading: loading || allAssetNodesLoading,
    query: manager.fetchAssets,
    ...(paginated
      ? {loadMore: manager.loadMore, loadAll: manager.loadAll, hasMore, paginationError}
      : {}),
    assetsByAssetKey,
    error,
  };
}

export type Asset = ReturnType<typeof useAllAssets>['assets'][number];

const getFetchManager = weakMapMemoize((client: ApolloClient<any>) => new FetchManager(client));
const getPaginatedFetchManager = weakMapMemoize(
  (client: ApolloClient<any>) => new FetchManager(client, true),
);

class FetchManager {
  private _assetsOrError: AssetRecord[] | PythonErrorFragment | null = null;
  private _subscribers = new Set<(assetsOrError: AssetRecord[] | PythonErrorFragment) => void>();
  private _fetchTimeout: NodeJS.Timeout | null = null;
  private _fetchPromise: Promise<AssetRecord[] | PythonErrorFragment> | null = null;
  private _batchLimit = DEFAULT_BATCH_LIMIT;
  private _cache: ReturnType<typeof cache<CacheData<AssetRecord[]>>>;
  private _cursor: string | null | undefined;
  private _hasMore = true;
  private _loadAllPromise: Promise<void> | null = null;
  private _refreshPromise: Promise<void> | null = null;
  private _loadedPages = 0;
  private _lastRefreshAt = 0;
  private _paginationError: Error | null = null;

  constructor(
    private readonly client: ApolloClient<any>,
    private readonly paginated = false,
  ) {
    this._cache = cache<CacheData<AssetRecord[]>>({dbName: 'MaterializedAssets', maxCount: 1});
    if (!paginated) {
      this.loadFromIndexedDB(); // Load from IndexedDB on construction, intentionally not awaited.
    }
  }

  subscribe(callback: (assetsOrError: AssetRecord[] | PythonErrorFragment) => void) {
    this._subscribers.add(callback);
    this.startFetchLoop();

    if (this._assetsOrError) {
      callback(this._assetsOrError);
    }

    return () => {
      this._subscribers.delete(callback);
    };
  }

  private async loadFromIndexedDB() {
    const result = await this._cache.get('data');
    if (!result) {
      return;
    }
    const {data, version} = result.value;
    if (data && !this._assetsOrError && version === AssetRecordsQueryVersion) {
      this._assetsOrError = data;
      this._subscribers.forEach((callback) => callback(data));
    } else {
      this._cache.delete('data');
    }
  }

  private saveToIndexedDB(data: AssetRecord[]) {
    this._cache.set('data', {data, version: AssetRecordsQueryVersion});
  }

  // The loop stops once it runs with no subscribers, so restart it whenever it isn't running.
  private startFetchLoop() {
    if (this._fetchPromise || this._fetchTimeout) {
      return;
    }
    if (this.paginated && this._assetsOrError) {
      const elapsed = Date.now() - this._lastRefreshAt;
      if (elapsed >= POLL_INTERVAL) {
        this.refreshLoadedPages();
      } else {
        this.scheduleNextFetch(POLL_INTERVAL - elapsed);
      }
      return;
    }
    const request = this.fetchAssets();
    if (this.paginated) {
      request.catch((error) => this.setPaginationError(error));
    }
  }

  private notifySubscribers() {
    const current = this._assetsOrError ?? [];
    this._subscribers.forEach((callback) => callback(current));
  }

  private setPaginationError(error: unknown) {
    this._paginationError = error instanceof Error ? error : new Error(String(error));
    this.notifySubscribers();
  }

  getPaginationError = () => this._paginationError;

  private refreshLoadedPages = () => {
    if (!this._refreshPromise) {
      this._refreshPromise = (async () => {
        if (this._fetchPromise) {
          await this._fetchPromise;
        }
        if (!this._subscribers.size) {
          return;
        }
        let cursor: string | null | undefined;
        let hasMore = true;
        const assets: AssetRecord[] = [];
        let loadedPages = 0;
        while (loadedPages < Math.max(this._loadedPages, 1) && hasMore) {
          const page = await fetchAssetPage(this.client, this._batchLimit, cursor, true);
          if (!('assets' in page)) {
            this._assetsOrError = page;
            this._hasMore = false;
            this._subscribers.forEach((callback) => callback(page));
            return;
          }
          assets.push(...page.assets);
          cursor = page.cursor;
          hasMore = page.hasMore;
          loadedPages++;
        }
        this._assetsOrError = assets;
        this._cursor = cursor;
        this._hasMore = hasMore;
        this._loadedPages = loadedPages;
        this._lastRefreshAt = Date.now();
        this._paginationError = null;
        this._subscribers.forEach((callback) => callback(assets));
      })()
        .catch(() => {
          // Keep the last loaded records if a background refresh fails.
        })
        .finally(() => {
          this._refreshPromise = null;
          this.scheduleNextFetch(POLL_INTERVAL);
        });
    }
    return this._refreshPromise;
  };

  private scheduleNextFetch(interval: number) {
    if (!this._subscribers.size || this._fetchTimeout) {
      return;
    }
    this._fetchTimeout = setTimeout(() => {
      this._fetchTimeout = null;
      if (this.paginated) {
        this.refreshLoadedPages();
      } else {
        this.fetchAssets();
      }
    }, interval);
  }

  hasMore = () => this._hasMore;

  loadMore = async () => {
    if (this.paginated && this._hasMore) {
      try {
        this._paginationError = null;
        await this.fetchAssets();
      } catch (error) {
        this.setPaginationError(error);
      }
    }
  };

  loadAll = () => {
    if (!this._loadAllPromise) {
      this._paginationError = null;
      this.notifySubscribers();
      this._loadAllPromise = (async () => {
        while (this.paginated && this._hasMore && this._subscribers.size) {
          await this.fetchAssets();
        }
      })()
        .catch((error) => this.setPaginationError(error))
        .finally(() => {
          this._loadAllPromise = null;
        });
    }
    return this._loadAllPromise;
  };

  public fetchAssets = async (pollInterval = POLL_INTERVAL) => {
    if (this.paginated && this._refreshPromise) {
      await this._refreshPromise;
    }
    if (this._fetchPromise) {
      return this._fetchPromise;
    }
    if (!this._subscribers.size) {
      return;
    }
    let nextAssetsOrError: AssetRecord[] | PythonErrorFragment | null = null;
    let didChange = true;
    try {
      this._fetchPromise = this.paginated
        ? fetchAssetPage(this.client, this._batchLimit, this._cursor).then((result) => {
            if ('assets' in result) {
              this._cursor = result.cursor;
              this._hasMore = result.hasMore;
              this._loadedPages++;
              this._lastRefreshAt = Date.now();
              return [
                ...(this._assetsOrError instanceof Array ? this._assetsOrError : []),
                ...result.assets,
              ];
            }
            this._hasMore = false;
            return result;
          })
        : fetchAssets(this.client, this._batchLimit);
      nextAssetsOrError = await this._fetchPromise;
      if (!this.paginated && hashObject(nextAssetsOrError) === hashObject(this._assetsOrError)) {
        didChange = false;
      }
      this._assetsOrError = nextAssetsOrError;
      if (this.paginated) {
        this._paginationError = null;
      }
    } finally {
      this._fetchPromise = null;
    }

    let nextPollInterval = POLL_INTERVAL;
    if (nextAssetsOrError instanceof Array) {
      if (!this.paginated) {
        setTimeout(() => {
          this.saveToIndexedDB(nextAssetsOrError);
        }, 32);
      }
    } else {
      if (pollInterval === RETRY_INTERVAL) {
        // if we're already polling at 1s then set the poll interval back to 1m
        // to avoid spamming the server with a failing request...
        nextPollInterval = POLL_INTERVAL;
      } else {
        nextPollInterval = RETRY_INTERVAL; // try again in 1 second if there was an error
      }
    }

    if (didChange || this.paginated) {
      // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
      this._subscribers.forEach((callback) => callback(this._assetsOrError!));
    }
    this.scheduleNextFetch(nextPollInterval);
    return this._assetsOrError;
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

async function fetchAssetPage(
  client: ApolloClient<any>,
  batchLimit: number,
  cursor?: string | null,
  refresh = false,
): Promise<{assets: AssetRecord[]; cursor: string | null; hasMore: boolean} | PythonErrorFragment> {
  const result = await client.query<AssetRecordsQuery, AssetRecordsQueryVariables>({
    query: ASSET_RECORDS_QUERY,
    variables: {cursor: cursor ?? undefined, limit: batchLimit},
    fetchPolicy: refresh ? 'network-only' : 'cache-first',
  });
  if (!result || result.error) {
    throw new Error(result.error?.message ?? 'Unknown error');
  }
  const connection = result.data.assetRecordsOrError;
  if (connection.__typename === 'PythonError') {
    return connection;
  }
  return {
    assets: connection.assets,
    cursor: connection.cursor,
    hasMore: connection.assets.length === batchLimit && !!connection.cursor,
  };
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
