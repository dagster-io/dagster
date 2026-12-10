import {MockedProvider, MockedResponse} from '@apollo/client/testing';
import {waitFor} from '@testing-library/dom';
import {act, renderHook} from '@testing-library/react-hooks';
import {ReactNode, useMemo} from 'react';

import {ASSET_CATALOG_TABLE_QUERY} from '../../assets/AssetsCatalogTable';
import {AssetCatalogTableMockAssets} from '../../assets/__fixtures__/AssetTables.fixtures';
import {
  AssetCatalogTableQuery,
  AssetCatalogTableQueryVariables,
} from '../../assets/types/AssetsCatalogTable.types';
import {buildAssetConnection} from '../../graphql/builders';
import {buildQueryMock, getMockResultFn} from '../../testing/mocking';
import {cache as _cache} from '../../util/idb-lru-cache';
import {
  __resetForJest,
  clearCachedData,
  getCachedData,
  setCachedData,
  useIndexedDBCachedQuery,
} from '../useIndexedDBCachedQuery';

const mockCache = _cache as unknown as jest.Mock<{
  has: jest.Mock;
  get: jest.Mock;
  set: jest.Mock;
  delete: jest.Mock;
}>;

jest.useFakeTimers();

let mockShouldThrowError = false;

jest.mock('../../util/idb-lru-cache', () => {
  const mockedCache = {
    has: jest.fn(),
    get: jest.fn(),
    set: jest.fn(),
    delete: jest.fn(),
  };
  return {
    cache: jest.fn(() => {
      if (mockShouldThrowError) {
        throw new Error('Internal error opening backing store for indexedDB.open.');
      }
      return mockedCache;
    }),
  };
});

afterEach(() => {
  jest.resetModules();
});

let mockedApolloClient = false;
jest.mock('@apollo/client', () => {
  const actual = jest.requireActual('@apollo/client');
  const query = jest.fn().mockReturnValue({
    data: {},
  });
  const client = {query};
  return {
    ...actual,
    useApolloClient: () => {
      if (mockedApolloClient) {
        return client;
      }
      return actual.useApolloClient();
    },
  };
});

const mock = ({delay}: {delay?: number} = {delay: 10}) =>
  buildQueryMock<AssetCatalogTableQuery, AssetCatalogTableQueryVariables>({
    query: ASSET_CATALOG_TABLE_QUERY,
    variableMatcher: () => true,
    data: {
      assetsOrError: buildAssetConnection({
        nodes: AssetCatalogTableMockAssets,
      }),
    },
    delay,
  });

describe('useIndexedDBCachedQuery', () => {
  const Wrapper = ({children, mocks}: {children: ReactNode; mocks: MockedResponse[]}) => (
    <MockedProvider mocks={mocks}>{children}</MockedProvider>
  );

  beforeEach(() => {
    mockedApolloClient = false;
    jest.clearAllMocks();
  });

  [true, false].forEach((shouldThrowError) => {
    const throwingError = shouldThrowError;
    describe(
      // eslint-disable-next-line jest/valid-title
      throwingError ? 'with crashing indexeddb cache' : 'with working indexeddb cache',
      () => {
        beforeEach(() => {
          __resetForJest();
          mockShouldThrowError = throwingError;
        });

        it('should use cached data if available and version matches', async () => {
          mockedApolloClient = true;
          if (!throwingError) {
            mockCache().has.mockResolvedValue(true);
            mockCache().get.mockResolvedValue({value: {data: 'test', version: 1}});
          }

          const {result, waitForNextUpdate} = renderHook(
            () =>
              useIndexedDBCachedQuery({
                key: 'testKey',
                query: ASSET_CATALOG_TABLE_QUERY,
                version: 1,
              }),
            {
              wrapper: ({children}: {children: ReactNode}) => (
                <Wrapper mocks={[mock({delay: Infinity})]}>{children}</Wrapper>
              ),
            },
          );
          expect(result.current.data).toBeUndefined();

          await act(async () => {
            await waitForNextUpdate();
          });

          expect(result.current.data).toBe(throwingError ? undefined : 'test');
        });

        it('should not return cached data if version does not match', async () => {
          if (!throwingError) {
            mockCache().has.mockResolvedValue(true);
            mockCache().get.mockResolvedValue({value: {data: 'test', version: 1}});
          }

          const {result} = renderHook(
            () =>
              useIndexedDBCachedQuery({
                key: 'testKey',
                query: ASSET_CATALOG_TABLE_QUERY,
                version: 2,
              }),
            {
              wrapper: ({children}: {children: ReactNode}) => (
                <Wrapper mocks={[]}>{children}</Wrapper>
              ),
            },
          );
          expect(result.current.data).toBeUndefined();
          jest.runAllTimers();
          expect(result.current.data).toBeUndefined();
        });

        it('Ensures that concurrent fetch requests consolidate correctly, not triggering multiple network requests for the same key', async () => {
          if (!throwingError) {
            mockCache().has.mockResolvedValue(false);
          }
          const mock1 = mock();
          const mock2 = mock();
          const mockFn1 = getMockResultFn(mock1);
          const mockFn2 = getMockResultFn(mock2);
          let result1;
          let result2;
          renderHook(
            () => {
              result1 = useIndexedDBCachedQuery({
                key: 'testKey',
                query: ASSET_CATALOG_TABLE_QUERY,
                version: 2,
              });
              const {fetch} = result1;
              useMemo(() => fetch(), [fetch]);
              result2 = useIndexedDBCachedQuery({
                key: 'testKey',
                query: ASSET_CATALOG_TABLE_QUERY,
                version: 2,
              });
              const {fetch: fetch2} = result2;
              useMemo(() => fetch2(), [fetch2]);
              return result2;
            },
            {
              wrapper: ({children}: {children: ReactNode}) => (
                <Wrapper mocks={[mock1, mock2]}>{children}</Wrapper>
              ),
            },
          );
          await waitFor(() => {
            expect(mockFn1).toHaveBeenCalledTimes(1);
            expect(mockFn2).not.toHaveBeenCalled();

            // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
            expect(result1!.data).toEqual(result2!.data);
            // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
            expect(result1!.loading).toEqual(result2!.loading);
          });
        });

        it('fetches data when variables or version change', async () => {
          const mock1 = mock({});
          const mock2 = mock({});
          const mockFn1 = getMockResultFn(mock1);
          const mockFn2 = getMockResultFn(mock2);
          const {rerender} = renderHook(
            ({variables, version}: {variables: AssetCatalogTableQueryVariables; version: number}) =>
              useIndexedDBCachedQuery({
                key: 'testKey',
                query: ASSET_CATALOG_TABLE_QUERY,
                version,
                variables,
              }),
            {
              initialProps: {variables: {limit: 10}, version: 1},
              wrapper: ({
                children,
              }: {children?: ReactNode} & {
                variables: AssetCatalogTableQueryVariables;
                version: number;
              }) => <Wrapper mocks={[mock1, mock2]}>{children}</Wrapper>,
            },
          );

          await waitFor(() => {
            expect(mockFn1).toHaveBeenCalledTimes(1);
            expect(mockFn2).not.toHaveBeenCalled();
          });
          act(async () => {
            rerender({variables: {limit: 1}, version: 2});
          });
          await waitFor(() => {
            expect(mockFn1).toHaveBeenCalledTimes(1);
            expect(mockFn2).toHaveBeenCalledTimes(1);
          });
        });
      },
    );
  });
});

describe('cached data', () => {
  const key = 'testKey';
  const version = 1;

  const factoryImplementation = mockCache.getMockImplementation();

  beforeEach(() => {
    jest.clearAllMocks();
    __resetForJest();
    mockShouldThrowError = false;
    const store = new Map();
    const storeCache = {
      has: jest.fn(async (k) => store.has(k)),
      get: jest.fn(async (k) => (store.has(k) ? {value: store.get(k)} : undefined)),
      set: jest.fn(async (k, v) => {
        store.set(k, v);
      }),
      delete: jest.fn(async (k) => {
        store.delete(k);
      }),
    };
    mockCache.mockImplementation(() => storeCache);
  });

  afterEach(() => {
    mockCache.mockImplementation(factoryImplementation);
  });

  it('writes only data that differs from the last write', async () => {
    await setCachedData({key, version, data: {value: 1}});
    await setCachedData({key, version, data: {value: 1}});
    expect(mockCache().set).toHaveBeenCalledTimes(1);
    await setCachedData({key, version, data: {value: 2}});
    await setCachedData({key, version, data: {value: 2}});
    expect(mockCache().set).toHaveBeenCalledTimes(2);
    await setCachedData({key, version, data: {value: 1}});
    expect(mockCache().set).toHaveBeenCalledTimes(3);
  });

  it('writes the same data again under a new version', async () => {
    const data = {value: 1};
    await setCachedData({key, version, data});
    await setCachedData({key, version: 2, data});
    expect(mockCache().set).toHaveBeenCalledTimes(2);
    expect(await getCachedData({key, version: 2})).toEqual({value: 1});
  });

  it('does not write data that matches what was loaded', async () => {
    await mockCache().set('cache', {data: {value: 1}, version});
    mockCache().set.mockClear();
    await getCachedData({key, version});
    await setCachedData({key, version, data: {value: 1}});
    expect(mockCache().set).not.toHaveBeenCalled();
  });

  it('reads back the last write', async () => {
    expect(await getCachedData({key, version})).toBeUndefined();
    await setCachedData({key, version, data: {value: 1}});
    expect(await getCachedData({key, version})).toEqual({value: 1});
    await setCachedData({key, version, data: {value: 2}});
    expect(await getCachedData({key, version})).toEqual({value: 2});
  });

  it('does not read back a write from another version', async () => {
    expect(await getCachedData({key, version: 2})).toBeUndefined();
    await setCachedData({key, version, data: {value: 1}});
    expect(await getCachedData({key, version: 2})).toBeUndefined();
  });

  it('is not replaced by a load that began before the write', async () => {
    mockCache().has.mockResolvedValueOnce(true);
    mockCache().get.mockResolvedValueOnce({value: {data: {value: 1}, version}});
    const load = getCachedData({key, version});
    await setCachedData({key, version, data: {value: 2}});
    await load;
    expect(await getCachedData({key, version})).toEqual({value: 2});
  });

  it('forgets cleared data, so the same data can be written again', async () => {
    await setCachedData({key, version, data: {value: 1}});
    await clearCachedData({key});
    expect(await getCachedData({key, version})).toBeUndefined();
    await setCachedData({key, version, data: {value: 1}});
    expect(mockCache().set).toHaveBeenCalledTimes(2);
    expect(await getCachedData({key, version})).toEqual({value: 1});
  });

  it('forgets data it loaded before a clear', async () => {
    await mockCache().set('cache', {data: {value: 1}, version});
    expect(await getCachedData({key, version})).toEqual({value: 1});
    await clearCachedData({key});
    expect(await getCachedData({key, version})).toBeUndefined();
  });
});
