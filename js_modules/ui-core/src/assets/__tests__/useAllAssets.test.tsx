import {MockedProvider} from '@apollo/client/testing';
import {act, fireEvent, render, renderHook, screen, waitFor} from '@testing-library/react';
import {ComponentProps} from 'react';

import {AppContext} from '../../app/AppContext';
import {useAssetSelectionFiltering} from '../../asset-selection/useAssetSelectionFiltering';
import {
  buildAssetKey,
  buildAssetNode,
  buildAssetRecord,
  buildAssetRecordConnection,
  buildDefinitionTag,
  buildPythonError,
  buildRepository,
  buildRepositoryLocation,
  buildTeamAssetOwner,
  buildTimeWindowFreshnessPolicy,
  buildUserAssetOwner,
  buildWorkspaceLocationEntry,
} from '../../graphql/builders';
import {buildQueryMock, getMockResultFn} from '../../testing/mocking';
import {cache as mockedCache} from '../../util/idb-lru-cache';
import {WorkspaceProvider} from '../../workspace/WorkspaceContext/WorkspaceContext';
import {buildWorkspaceMocks} from '../../workspace/WorkspaceContext/__fixtures__/Workspace.fixtures';
import {useAllAssets} from '../AssetsCatalogTable';
import {AssetCatalogTableSidebar} from '../catalog/AssetCatalogTableSidebar';
import {AssetCatalogTableQueryVersion} from '../types/AssetsCatalogTable.types';
import {
  AssetRecordsQuery,
  AssetRecordsQueryVariables,
  AssetRecordsQueryVersion,
} from '../types/useAllAssets.types';
import {ASSET_RECORDS_QUERY, AssetRecord, PaginatedAssetRecordsContext} from '../useAllAssets';

// Render the computed folders without relying on virtual row measurements in jsdom.
jest.mock('../../ui/Sidebar/HierarchicalSidebar', () => ({
  HierarchicalSidebar: ({
    hierarchyData,
  }: ComponentProps<typeof import('../../ui/Sidebar/HierarchicalSidebar').HierarchicalSidebar>) => (
    <ul>
      {hierarchyData.flatMap((node) =>
        node.type === 'folder'
          ? node.children.map((child) => <li key={child.path}>{child.name}</li>)
          : [],
      )}
    </ul>
  ),
}));

interface MockCacheInstance {
  has: jest.Mock;
  get: jest.Mock;
  set: jest.Mock;
  delete: jest.Mock;
  constructorArgs: unknown;
}

jest.mock('../../util/idb-lru-cache', () => {
  const mockedCacheInstance = {
    has: jest.fn(),
    get: jest.fn(),
    set: jest.fn(),
    delete: jest.fn(),
    constructorArgs: {},
  };

  return {
    cache: (...args: unknown[]) => {
      mockedCacheInstance.constructorArgs = args;
      return mockedCacheInstance;
    },
    deleteCache: jest.fn(),
  };
});

const getMockCacheInstance = (): MockCacheInstance =>
  (mockedCache as unknown as (...args: unknown[]) => MockCacheInstance)();

const createMock = ({
  nodes,
  returnedCursor,
  cursor,
  limit = 2,
}: {
  limit?: number;
  returnedCursor: string | null;
  cursor?: string;
  nodes: AssetRecord[];
}) =>
  buildQueryMock<AssetRecordsQuery, AssetRecordsQueryVariables>({
    query: ASSET_RECORDS_QUERY,
    variables: {
      limit,
      cursor,
    },
    data: {
      assetRecordsOrError: buildAssetRecordConnection({
        assets: nodes,
        cursor: returnedCursor,
      }),
    },
    delay: 100,
  });

describe('useAllAssets', () => {
  it('Paginates correctly', async () => {
    const mock = createMock({
      nodes: [buildAssetRecord({id: 'asset-id-1'}), buildAssetRecord({id: 'asset-id-2'})],
      returnedCursor: 'asset-key-2',
    });
    const mock2 = createMock({
      cursor: 'asset-key-2',
      nodes: [buildAssetRecord({id: 'asset-id-3'}), buildAssetRecord({id: 'asset-id-4'})],
      returnedCursor: 'asset-key-4',
    });
    const mock3 = createMock({
      cursor: 'asset-key-4',
      nodes: [buildAssetRecord({id: 'asset-id-5'})],
      returnedCursor: null,
    });

    const {result} = renderHook(() => useAllAssets({batchLimit: 2}), {
      wrapper(props) {
        return (
          <MockedProvider mocks={[mock, mock2, mock3, ...buildWorkspaceMocks([], {delay: 10})]}>
            <WorkspaceProvider>{props.children}</WorkspaceProvider>
          </MockedProvider>
        );
      },
    });

    expect(result.current.assetRecordsLoading).toBe(true);
    await waitFor(() => {
      expect(result.current.assetRecordsLoading).toBe(false);
    });
    expect(result.current.assets?.length).toBe(5);
  });

  describe('incremental catalog records', () => {
    const firstPage = () =>
      createMock({
        nodes: [
          buildAssetRecord({id: 'first', key: buildAssetKey({path: ['first']})}),
          buildAssetRecord({id: 'second', key: buildAssetKey({path: ['second']})}),
        ],
        returnedCursor: 'second',
      });
    const laterPage = () =>
      createMock({
        cursor: 'second',
        nodes: [buildAssetRecord({id: 'later', key: buildAssetKey({path: ['later']})})],
        returnedCursor: 'later',
      });
    const pythonError = (cursor?: string) =>
      buildQueryMock<AssetRecordsQuery, AssetRecordsQueryVariables>({
        query: ASSET_RECORDS_QUERY,
        variables: {limit: 2, cursor},
        data: {assetRecordsOrError: buildPythonError({message: 'Records unavailable'})},
      });

    const setup = (mocks: ComponentProps<typeof MockedProvider>['mocks']) =>
      renderHook(
        () => {
          const records = useAllAssets({batchLimit: 2});
          const {filtered} = useAssetSelectionFiltering({
            assets: records.assets,
            assetSelection: 'key:"later"',
            loading: records.assetsLoading || records.assetRecordsLoading || records.hasMore,
          });
          return {...records, filtered};
        },
        {
          wrapper: ({children}) => (
            <MockedProvider mocks={[...(mocks ?? []), ...buildWorkspaceMocks([], {delay: 10})]}>
              <WorkspaceProvider>
                <PaginatedAssetRecordsContext.Provider value={2}>
                  {children}
                </PaginatedAssetRecordsContext.Provider>
              </WorkspaceProvider>
            </MockedProvider>
          ),
        },
      );

    it('publishes the first page without fetching the next cursor until needed', async () => {
      const later = laterPage();
      const laterResult = getMockResultFn(later);
      const {result} = setup([firstPage(), later]);
      await waitFor(() => expect(result.current.assetRecordsLoading).toBe(false));
      expect(result.current.assets.map((asset) => asset.key.path)).toEqual([['first'], ['second']]);
      expect(result.current.hasMore).toBe(true);
      expect(laterResult).not.toHaveBeenCalled();
      expect(result.current.filtered).toEqual([]);

      await act(async () => {
        await result.current.loadAll?.();
      });
      expect(laterResult).toHaveBeenCalledTimes(1);
      expect(result.current.filtered.map((asset) => asset.key.path)).toEqual([['later']]);
      expect(result.current.hasMore).toBe(false);
    });

    it('keeps the first page and retries a failed later page', async () => {
      const {result} = setup([
        firstPage(),
        {
          request: {query: ASSET_RECORDS_QUERY, variables: {cursor: 'second', limit: 2}},
          error: new Error('Network down'),
        },
        laterPage(),
      ]);
      await waitFor(() => expect(result.current.hasMore).toBe(true));
      await act(async () => {
        await result.current.loadAll?.();
      });
      expect(result.current.assets).toHaveLength(2);
      expect(result.current.hasMore).toBe(true);
      expect(result.current.paginationError).toBe(true);

      await act(async () => {
        await result.current.loadAll?.();
      });
      expect(result.current.assets).toHaveLength(3);
      expect(result.current.hasMore).toBe(false);
      expect(result.current.paginationError).toBe(false);
    });

    it('shows a retry when a shared refresh fails during full loading', async () => {
      const {result} = setup([
        firstPage(),
        {request: {query: ASSET_RECORDS_QUERY, variables: {limit: 2}}, error: new Error('Offline')},
        laterPage(),
      ]);
      await waitFor(() => expect(result.current.hasMore).toBe(true));

      await act(async () => {
        await Promise.all([result.current.query().catch(() => {}), result.current.loadAll?.()]);
      });
      expect(result.current.assets).toHaveLength(2);
      expect(result.current.paginationError).toBe(true);

      await act(async () => {
        await result.current.loadAll?.();
      });
      expect(result.current.assets).toHaveLength(3);
      expect(result.current.hasMore).toBe(false);
    });

    it('keeps earlier records and stops full loading when a shared refresh returns PythonError', async () => {
      const later = laterPage();
      const laterResult = getMockResultFn(later);
      const {result} = setup([firstPage(), pythonError(), later]);
      await waitFor(() => expect(result.current.hasMore).toBe(true));

      await act(async () => {
        await Promise.all([result.current.query().catch(() => {}), result.current.loadAll?.()]);
      });
      expect(laterResult).not.toHaveBeenCalled();
      expect(result.current.assets.map((asset) => asset.key.path)).toEqual([['first'], ['second']]);
      expect(result.current.hasMore).toBe(true);
      expect(result.current.paginationError).toBe(true);

      await act(async () => {
        await result.current.loadAll?.();
      });
      expect(laterResult).toHaveBeenCalledTimes(1);
      expect(result.current.assets.map((asset) => asset.key.path)).toEqual([
        ['first'],
        ['second'],
        ['later'],
      ]);
      expect(result.current.paginationError).toBe(false);
      expect(result.current.hasMore).toBe(false);
    });

    it('shows the sidebar is incomplete and can retry loading folders from later pages', async () => {
      const first = createMock({
        nodes: [
          buildAssetRecord({key: buildAssetKey({path: ['early', 'first']})}),
          buildAssetRecord({key: buildAssetKey({path: ['early', 'second']})}),
        ],
        returnedCursor: 'early/second',
      });
      const failed = pythonError('early/second');
      const failedResult = getMockResultFn(failed);
      const later = createMock({
        cursor: 'early/second',
        nodes: [buildAssetRecord({key: buildAssetKey({path: ['later', 'third']})})],
        returnedCursor: null,
      });
      const laterResult = getMockResultFn(later);
      render(
        <MockedProvider mocks={[first, failed, later, ...buildWorkspaceMocks([], {delay: 10})]}>
          <WorkspaceProvider>
            <PaginatedAssetRecordsContext.Provider value={2}>
              <AssetCatalogTableSidebar selection="" onChangeSelection={jest.fn()} />
            </PaginatedAssetRecordsContext.Provider>
          </WorkspaceProvider>
        </MockedProvider>,
      );

      expect(await screen.findByText('early')).toBeInTheDocument();
      expect(screen.getByRole('status')).toHaveTextContent('More folders may be available.');
      expect(screen.queryByText('later')).not.toBeInTheDocument();
      expect(failedResult).not.toHaveBeenCalled();
      expect(laterResult).not.toHaveBeenCalled();

      fireEvent.click(screen.getByRole('button', {name: 'Load more assets'}));
      const retry = await screen.findByRole('button', {name: 'Retry loading assets'});
      expect(screen.getByText('early')).toBeInTheDocument();
      fireEvent.click(retry);

      expect(await screen.findByText('later')).toBeInTheDocument();
      expect(screen.getByText('early')).toBeInTheDocument();
      expect(screen.queryByRole('status')).not.toBeInTheDocument();
      expect(laterResult).toHaveBeenCalledTimes(1);
    });

    it('shares the next request and refreshes only already visited pages', async () => {
      const later = laterPage();
      const laterResult = getMockResultFn(later);
      const {result} = setup([firstPage(), firstPage(), later]);
      await waitFor(() => expect(result.current.hasMore).toBe(true));
      await act(async () => {
        await result.current.query();
      });
      expect(result.current.assets).toHaveLength(2);
      expect(laterResult).not.toHaveBeenCalled();

      await act(async () => {
        await Promise.all([result.current.loadMore?.(), result.current.loadMore?.()]);
      });
      expect(laterResult).toHaveBeenCalledTimes(1);
      expect(result.current.assets).toHaveLength(3);
    });
  });

  it('clears assetsLoading once the workspace loads, before the records arrive', async () => {
    const mock = createMock({nodes: [buildAssetRecord({id: 'asset-id-1'})], returnedCursor: null});

    const {result} = renderHook(() => useAllAssets({batchLimit: 2}), {
      wrapper(props) {
        return (
          <MockedProvider mocks={[mock, ...buildWorkspaceMocks([], {delay: 10})]}>
            <WorkspaceProvider>{props.children}</WorkspaceProvider>
          </MockedProvider>
        );
      },
    });

    expect(result.current.assetsLoading).toBe(true);
    await waitFor(() => {
      expect(result.current.assetsLoading).toBe(false);
    });
    expect(result.current.assetRecordsLoading).toBe(true);
    expect(result.current.assets).toEqual([]);

    await waitFor(() => {
      expect(result.current.assetRecordsLoading).toBe(false);
    });
    expect(result.current.assets?.length).toBe(1);
  });

  it('Loads from Indexeddb cache and also requests latest data', async () => {
    getMockCacheInstance().has.mockResolvedValue(true);
    getMockCacheInstance().get.mockResolvedValueOnce({
      value: {
        data: [buildAssetRecord()],
        version: AssetCatalogTableQueryVersion,
      },
    });
    const mock = createMock({
      nodes: [buildAssetRecord({id: 'asset-id-1'}), buildAssetRecord({id: 'asset-id-2'})],
      returnedCursor: 'asset-key-2',
    });
    const mock2 = createMock({
      cursor: 'asset-key-2',
      nodes: [buildAssetRecord({id: 'asset-id-3'}), buildAssetRecord({id: 'asset-id-4'})],
      returnedCursor: 'asset-key-4',
    });
    const mock3 = createMock({
      cursor: 'asset-key-4',
      nodes: [buildAssetRecord({id: 'asset-id-5'})],
      returnedCursor: null,
    });

    const {result} = renderHook(() => useAllAssets({batchLimit: 2}), {
      wrapper(props) {
        return <MockedProvider mocks={[mock, mock2, mock3]}>{props.children}</MockedProvider>;
      },
    });

    await waitFor(() => {
      expect(result.current.assets?.length).toBe(5);
    });
  });

  it('does not request asset records until skip is turned off', async () => {
    const mock = createMock({nodes: [buildAssetRecord({id: 'asset-id-1'})], returnedCursor: null});
    const mockResult = getMockResultFn(mock);

    const {result, rerender} = renderHook(
      ({skip}: {skip: boolean}) => useAllAssets({batchLimit: 2, skip}),
      {
        initialProps: {skip: true},
        wrapper(props) {
          return <MockedProvider mocks={[mock]}>{props.children}</MockedProvider>;
        },
      },
    );

    // Wait past the mock's delay so a request, if made, would have resolved.
    await new Promise((resolve) => setTimeout(resolve, 250));
    expect(mockResult).not.toHaveBeenCalled();
    expect(result.current.assets).toEqual([]);

    rerender({skip: false});

    await waitFor(() => {
      expect(result.current.assets?.length).toBe(1);
    });
    expect(mockResult).toHaveBeenCalledTimes(1);
  });

  it('reuses fresh records for a new subscriber and refetches when asked', async () => {
    const firstMock = createMock({
      limit: 10,
      nodes: [buildAssetRecord({id: 'asset-id-1'})],
      returnedCursor: null,
    });
    const secondMock = createMock({
      limit: 10,
      nodes: [buildAssetRecord({id: 'asset-id-1'}), buildAssetRecord({id: 'asset-id-2'})],
      returnedCursor: null,
    });
    const firstResult = getMockResultFn(firstMock);
    const secondResult = getMockResultFn(secondMock);

    const {result, rerender} = renderHook(
      ({skip}: {skip: boolean}) => useAllAssets({batchLimit: 10, skip}),
      {
        initialProps: {skip: false},
        wrapper(props) {
          return <MockedProvider mocks={[firstMock, secondMock]}>{props.children}</MockedProvider>;
        },
      },
    );

    // Unsubscribe while the first fetch is in flight; its records are kept for the next subscriber.
    rerender({skip: true});
    await new Promise((resolve) => setTimeout(resolve, 250));
    rerender({skip: false});

    await waitFor(() => {
      expect(result.current.assets?.length).toBe(1);
    });
    await new Promise((resolve) => setTimeout(resolve, 250));
    expect(firstResult).toHaveBeenCalledTimes(1);
    expect(secondResult).not.toHaveBeenCalled();

    await act(async () => {
      await result.current.query();
    });
    expect(result.current.assets?.length).toBe(2);
    expect(secondResult).toHaveBeenCalledTimes(1);
  });

  it('only writes to IndexedDB when the records change', async () => {
    const cacheInstance = getMockCacheInstance();
    // The mock is shared, so ignore delayed writes left over from other tests.
    const saved = () =>
      cacheInstance.set.mock.calls
        .map(([_key, {data}]) => data)
        .filter((data) => data[0]?.id === 'written-asset-1')
        .map((data) => data.length);
    const before = [buildAssetRecord({id: 'written-asset-1'})];
    const after = [...before, buildAssetRecord({id: 'written-asset-2'})];
    const mocks = [before, before, after].map((nodes) =>
      createMock({limit: 10, nodes, returnedCursor: null}),
    );

    const {result} = renderHook(() => useAllAssets({batchLimit: 10}), {
      wrapper(props) {
        return <MockedProvider mocks={mocks}>{props.children}</MockedProvider>;
      },
    });
    const refresh = async () => {
      await act(async () => {
        await result.current.query();
        // Wait past the delay before the IndexedDB write.
        await new Promise((resolve) => setTimeout(resolve, 50));
      });
    };

    // The first refresh joins the fetch that subscribing started.
    await refresh();
    expect(saved()).toEqual([1]);

    await refresh();
    expect(saved()).toEqual([1]);

    await refresh();
    expect(saved()).toEqual([1, 2]);
  });

  it('keeps the fetched records when IndexedDB loads after the first fetch', async () => {
    const cacheInstance = getMockCacheInstance();
    let resolveGet: (entry: unknown) => void = () => {};
    cacheInstance.get.mockReturnValueOnce(new Promise((resolve) => (resolveGet = resolve)));
    cacheInstance.delete.mockClear();

    const mock = createMock({
      limit: 10,
      nodes: [buildAssetRecord({id: 'asset-id-1'}), buildAssetRecord({id: 'asset-id-2'})],
      returnedCursor: null,
    });
    const {result} = renderHook(() => useAllAssets({batchLimit: 10}), {
      wrapper(props) {
        return <MockedProvider mocks={[mock]}>{props.children}</MockedProvider>;
      },
    });
    await waitFor(() => {
      expect(result.current.assets?.length).toBe(2);
    });

    await act(async () => {
      resolveGet({value: {data: [buildAssetRecord()], version: AssetRecordsQueryVersion}});
    });
    expect(result.current.assets?.length).toBe(2);
    expect(cacheInstance.delete).not.toHaveBeenCalled();
  });

  it('keeps separate IndexedDB data for each deployment', async () => {
    const cacheInstance = getMockCacheInstance();

    renderHook(() => useAllAssets({skip: true}), {
      wrapper(props) {
        return (
          <AppContext.Provider
            value={{
              basePath: '',
              rootServerURI: '',
              telemetryEnabled: false,
              localCacheIdPrefix: '/staging',
            }}
          >
            <MockedProvider>{props.children}</MockedProvider>
          </AppContext.Provider>
        );
      },
    });

    expect(cacheInstance.constructorArgs).toEqual([
      {dbName: '/staging/MaterializedAssets', maxCount: 1},
    ]);
  });

  describe('with fake timers', () => {
    beforeEach(() => {
      jest.useFakeTimers();
    });
    afterEach(() => {
      jest.useRealTimers();
    });

    const advance = (ms: number) => act(() => jest.advanceTimersByTimeAsync(ms));

    const pythonErrorMock = (maxUsageCount: number) =>
      buildQueryMock<AssetRecordsQuery, AssetRecordsQueryVariables>({
        query: ASSET_RECORDS_QUERY,
        variables: {limit: 10},
        data: {assetRecordsOrError: buildPythonError()},
        maxUsageCount,
      });

    const successMock = () =>
      createMock({limit: 10, nodes: [buildAssetRecord({id: 'asset-id-1'})], returnedCursor: null});

    it('backs off retries of a Python error until a fetch succeeds', async () => {
      const errorMock = pythonErrorMock(3);
      const errorResult = getMockResultFn(errorMock);
      const success = successMock();
      const successResult = getMockResultFn(success);

      const {result, unmount} = renderHook(() => useAllAssets({batchLimit: 10}), {
        wrapper(props) {
          return <MockedProvider mocks={[errorMock, success]}>{props.children}</MockedProvider>;
        },
      });

      await advance(500);
      expect(result.current.error).not.toBeNull();
      expect(errorResult).toHaveBeenCalledTimes(1);

      await advance(1000);
      expect(errorResult).toHaveBeenCalledTimes(2);

      await advance(5000);
      expect(errorResult).toHaveBeenCalledTimes(2);
      await advance(5000);
      expect(errorResult).toHaveBeenCalledTimes(3);

      await advance(60_000);
      expect(successResult).toHaveBeenCalledTimes(1);
      expect(result.current.assets?.length).toBe(1);
      expect(result.current.error).toBeNull();

      await advance(10 * 60_000);
      expect(successResult).toHaveBeenCalledTimes(1);
      unmount();
    });

    it('retries a network error', async () => {
      const networkErrorMock = {
        request: {query: ASSET_RECORDS_QUERY, variables: {limit: 10}},
        error: new Error('Network down'),
      };
      const success = successMock();

      const {result, unmount} = renderHook(() => useAllAssets({batchLimit: 10}), {
        wrapper(props) {
          return (
            <MockedProvider mocks={[networkErrorMock, success]}>{props.children}</MockedProvider>
          );
        },
      });

      expect(result.current.assetRecordsLoading).toBe(true);
      await advance(500);
      expect(result.current.assets?.length).toBe(0);
      expect(result.current.assetRecordsLoading).toBe(false);

      await advance(1000);
      expect(result.current.assets?.length).toBe(1);
      unmount();
    });

    it('does not report records loading for a hook that mounts during a retry backoff', async () => {
      const networkErrorMock = {
        request: {query: ASSET_RECORDS_QUERY, variables: {limit: 10}},
        error: new Error('Network down'),
      };

      const {result, rerender, unmount} = renderHook(
        ({mountSecond}: {mountSecond: boolean}) => ({
          first: useAllAssets({batchLimit: 10}),
          second: useAllAssets({batchLimit: 10, skip: !mountSecond}),
        }),
        {
          initialProps: {mountSecond: false},
          wrapper(props) {
            return (
              <MockedProvider mocks={[networkErrorMock, successMock()]}>
                {props.children}
              </MockedProvider>
            );
          },
        },
      );

      await advance(500);
      expect(result.current.first.assetRecordsLoading).toBe(false);

      rerender({mountSecond: true});
      await advance(0);
      expect(result.current.second.assetRecordsLoading).toBe(false);

      await advance(1000);
      expect(result.current.second.assets?.length).toBe(1);
      unmount();
    });

    it('clears the previous deployment error when switching to a deployment without records', async () => {
      let localCacheIdPrefix = '/deployment-a';
      const {result, rerender, unmount} = renderHook(() => useAllAssets({batchLimit: 10}), {
        wrapper(props) {
          return (
            <MockedProvider mocks={[pythonErrorMock(1), successMock()]}>
              <AppContext.Provider
                value={{
                  basePath: '',
                  rootServerURI: '',
                  telemetryEnabled: false,
                  localCacheIdPrefix,
                }}
              >
                {props.children}
              </AppContext.Provider>
            </MockedProvider>
          );
        },
      });

      await advance(500);
      expect(result.current.error).not.toBeNull();

      localCacheIdPrefix = '/deployment-b';
      rerender();
      expect(result.current.error).toBeNull();
      expect(result.current.assetRecordsLoading).toBe(true);
      unmount();
    });

    it('sends no extra requests when subscribers mount during a pending retry', async () => {
      const errorMock = pythonErrorMock(10);
      const errorResult = getMockResultFn(errorMock);

      const {rerender, unmount} = renderHook(
        ({skipSecond}: {skipSecond: boolean}) => {
          useAllAssets({batchLimit: 10, skip: skipSecond});
          return useAllAssets({batchLimit: 10});
        },
        {
          initialProps: {skipSecond: true},
          wrapper(props) {
            return <MockedProvider mocks={[errorMock]}>{props.children}</MockedProvider>;
          },
        },
      );

      await advance(500);
      expect(errorResult).toHaveBeenCalledTimes(1);

      rerender({skipSecond: false});
      await advance(500);
      expect(errorResult).toHaveBeenCalledTimes(1);

      await advance(1000);
      expect(errorResult).toHaveBeenCalledTimes(2);
      unmount();
    });

    it('retries when a manual refetch fails after the records loaded', async () => {
      const first = successMock();
      const errorMock = pythonErrorMock(1);
      const second = successMock();
      const secondResult = getMockResultFn(second);

      const {result, unmount} = renderHook(() => useAllAssets({batchLimit: 10}), {
        wrapper(props) {
          return (
            <MockedProvider mocks={[first, errorMock, second]}>{props.children}</MockedProvider>
          );
        },
      });
      await advance(500);
      expect(result.current.assets?.length).toBe(1);

      act(() => {
        void result.current.query();
      });
      await advance(500);
      expect(result.current.error).not.toBeNull();

      await advance(1000);
      expect(secondResult).toHaveBeenCalledTimes(1);
      expect(result.current.error).toBeNull();
      unmount();
    });

    it('restarts the backoff once every subscriber unmounts', async () => {
      const errorMock = pythonErrorMock(10);
      const errorResult = getMockResultFn(errorMock);

      const {rerender, unmount} = renderHook(
        ({skip}: {skip: boolean}) => useAllAssets({batchLimit: 10, skip}),
        {
          initialProps: {skip: false},
          wrapper(props) {
            return <MockedProvider mocks={[errorMock]}>{props.children}</MockedProvider>;
          },
        },
      );
      await advance(500);
      await advance(1000);
      await advance(10_000);
      expect(errorResult).toHaveBeenCalledTimes(3);

      rerender({skip: true});
      await advance(60_000);
      expect(errorResult).toHaveBeenCalledTimes(3);

      rerender({skip: false});
      await advance(500);
      expect(errorResult).toHaveBeenCalledTimes(4);
      await advance(1000);
      expect(errorResult).toHaveBeenCalledTimes(5);
      unmount();
    });

    it('refetches for a new subscriber once the records are 10 minutes old', async () => {
      const first = successMock();
      const second = successMock();
      const secondResult = getMockResultFn(second);

      const {rerender, unmount} = renderHook(
        ({skip}: {skip: boolean}) => useAllAssets({batchLimit: 10, skip}),
        {
          initialProps: {skip: false},
          wrapper(props) {
            return <MockedProvider mocks={[first, second]}>{props.children}</MockedProvider>;
          },
        },
      );
      await advance(500);

      rerender({skip: true});
      await advance(9 * 60_000);
      rerender({skip: false});
      await advance(500);
      expect(secondResult).not.toHaveBeenCalled();

      rerender({skip: true});
      await advance(60_000);
      rerender({skip: false});
      await advance(500);
      expect(secondResult).toHaveBeenCalledTimes(1);
      unmount();
    });
  });

  it('refresh refetches the workspace and the records', async () => {
    const first = createMock({
      limit: 10,
      nodes: [buildAssetRecord({id: 'asset-id-1'})],
      returnedCursor: null,
    });
    const second = createMock({
      limit: 10,
      nodes: [buildAssetRecord({id: 'asset-id-1'}), buildAssetRecord({id: 'asset-id-2'})],
      returnedCursor: null,
    });
    const [statusMock, ...locationMocks] = buildWorkspaceMocks([], {maxUsageCount: 2});
    if (!statusMock) {
      throw new Error('Expected a code location status mock');
    }
    const statusResult = getMockResultFn(statusMock);

    const {result} = renderHook(() => useAllAssets({batchLimit: 10}), {
      wrapper(props) {
        return (
          <MockedProvider mocks={[first, second, statusMock, ...locationMocks]}>
            <WorkspaceProvider>{props.children}</WorkspaceProvider>
          </MockedProvider>
        );
      },
    });
    await waitFor(() => {
      expect(result.current.assets?.length).toBe(1);
    });
    await waitFor(() => {
      expect(statusResult).toHaveBeenCalledTimes(1);
    });

    await act(async () => {
      await result.current.refresh();
    });
    expect(result.current.assets?.length).toBe(2);
    expect(statusResult).toHaveBeenCalledTimes(2);
  });

  it('dedupes SDAs that are defined in multiple locations and combines their definitions', async () => {
    const assetNode1 = buildAssetNode({
      assetKey: buildAssetKey({path: ['asset_key']}),
      kinds: ['dbt'],
      groupName: 'default',
      owners: [
        buildTeamAssetOwner({team: 'my-team'}),
        buildUserAssetOwner({email: 'fake-email@gmail.com'}),
      ],
      tags: [buildDefinitionTag({key: 'tag', value: 'value'})],
      repository: buildRepository({
        name: 'repoName',
        location: buildRepositoryLocation({name: 'locationName'}),
      }),
      isMaterializable: true,
      isObservable: false,
      internalFreshnessPolicy: null,
    });

    const assetNode2 = buildAssetNode({
      assetKey: buildAssetKey({path: ['asset_key']}), // Same asset key
      kinds: ['python'],
      groupName: 'default',
      owners: [buildTeamAssetOwner({team: 'another-team'})],
      tags: [buildDefinitionTag({key: 'tag2', value: 'value2'})],
      repository: buildRepository({
        name: 'anotherRepoName',
        location: buildRepositoryLocation({name: 'anotherLocationName'}),
      }),
      isMaterializable: false,
      isObservable: true,
      internalFreshnessPolicy: buildTimeWindowFreshnessPolicy({failWindowSeconds: 3600}),
    });

    const workspaceWithDuplicateAssets = buildWorkspaceMocks([
      buildWorkspaceLocationEntry({
        id: 'location1',
        name: 'location1',
        locationOrLoadError: buildRepositoryLocation({
          id: 'location1',
          name: 'location1',
          repositories: [
            buildRepository({
              id: 'repo1',
              name: 'repoName',
              assetNodes: [assetNode1],
            }),
          ],
        }),
      }),
      buildWorkspaceLocationEntry({
        id: 'location2',
        name: 'location2',
        locationOrLoadError: buildRepositoryLocation({
          id: 'location2',
          name: 'location2',
          repositories: [
            buildRepository({
              id: 'repo2',
              name: 'anotherRepoName',
              assetNodes: [assetNode2],
            }),
          ],
        }),
      }),
    ]);

    // Mock the ASSET_RECORDS_QUERY to return empty data
    const assetRecordsMock = createMock({
      nodes: [],
      returnedCursor: null,
      limit: 1000,
    });

    const {result} = renderHook(() => useAllAssets({}), {
      wrapper(props) {
        return (
          <MockedProvider mocks={[...workspaceWithDuplicateAssets, assetRecordsMock]}>
            <WorkspaceProvider>{props.children}</WorkspaceProvider>
          </MockedProvider>
        );
      },
    });

    await waitFor(() => {
      expect(result.current.assetsLoading).toBe(false);
    });

    // Should have exactly 1 asset (deduplicated)
    expect(result.current.assets?.length).toBe(1);

    const asset = result.current.assets?.[0];
    expect(asset).toBeDefined();
    expect(asset?.key.path).toEqual(['asset_key']);

    // Should prefer materializable asset (assetNode1) as the base
    expect(asset?.definition?.isMaterializable).toBe(true);

    // Should merge boolean fields (OR of both values)
    expect(asset?.definition?.isObservable).toBe(true);

    // Should merge array fields (union of all values)
    expect(asset?.definition?.kinds).toEqual(expect.arrayContaining(['dbt', 'python']));
    expect(asset?.definition?.owners).toEqual(
      expect.arrayContaining([
        expect.objectContaining({team: 'my-team'}),
        expect.objectContaining({email: 'fake-email@gmail.com'}),
        expect.objectContaining({team: 'another-team'}),
      ]),
    );
    expect(asset?.definition?.tags).toEqual(
      expect.arrayContaining([
        expect.objectContaining({key: 'tag', value: 'value'}),
        expect.objectContaining({key: 'tag2', value: 'value2'}),
      ]),
    );

    // A freshness policy declared on only the non-representative definition still surfaces
    expect(asset?.definition?.internalFreshnessPolicy).toEqual(
      expect.objectContaining({failWindowSeconds: 3600}),
    );
  });
});
