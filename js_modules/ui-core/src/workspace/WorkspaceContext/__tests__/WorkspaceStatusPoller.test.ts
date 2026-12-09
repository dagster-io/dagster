import {CODE_LOCATION_STATUS_QUERY_KEY, WorkspaceStatusPoller} from '../WorkspaceStatusPoller';
import {
  CodeLocationStatusQueryVersion,
  LocationStatusEntryFragment,
} from '../types/WorkspaceQueries.types';
import {RepositoryLocationLoadStatus} from './../../../graphql/types';

jest.useFakeTimers();

const mockGetCachedData = jest.fn();
const mockGetData = jest.fn();
const mockSetCodeLocationStatusAtom = jest.fn();

jest.mock('../../../search/useIndexedDBCachedQuery', () => ({
  getCachedData: (...args: unknown[]) => mockGetCachedData(...args),
  useGetData: () => mockGetData,
  stringified: jest.requireActual('../../../search/useIndexedDBCachedQuery').stringified,
}));

describe('WorkspaceStatusPoller', () => {
  const localCacheIdPrefix = 'testPrefix';
  const key = `${localCacheIdPrefix}${CODE_LOCATION_STATUS_QUERY_KEY}`;
  let poller: WorkspaceStatusPoller;

  const makeStatus = (name: string, versionKey: string): LocationStatusEntryFragment => ({
    __typename: 'WorkspaceLocationStatusEntry',
    id: name,
    name,
    loadStatus: RepositoryLocationLoadStatus.LOADED,
    updateTimestamp: 1,
    versionKey,
  });

  const makeData = (...entries: LocationStatusEntryFragment[]) => ({
    locationStatusesOrError: {__typename: 'WorkspaceLocationStatusEntries', entries},
  });

  const makePoller = () =>
    new WorkspaceStatusPoller({
      localCacheIdPrefix,
      getData: mockGetData,
      setCodeLocationStatusAtom: mockSetCodeLocationStatusAtom,
    });

  const advance = (ms: number) => jest.advanceTimersByTimeAsync(ms);

  let visibilityState: DocumentVisibilityState = 'visible';
  const setVisibility = (next: DocumentVisibilityState) => {
    visibilityState = next;
    document.dispatchEvent(new Event('visibilitychange'));
  };

  beforeEach(() => {
    jest.resetAllMocks();
    mockGetData.mockResolvedValue({data: undefined, error: new Error('test error')});
    visibilityState = 'visible';
    jest.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visibilityState);
    jest.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    if (poller) {
      poller.destroy();
    }
    jest.restoreAllMocks();
  });

  it('loads from cache and notifies subscribers', async () => {
    const cached = {
      locationStatusesOrError: {
        __typename: 'WorkspaceLocationStatusEntries',
        entries: [makeStatus('loc1', 'v1')],
      },
    };
    mockGetCachedData.mockResolvedValueOnce(cached);
    mockGetData.mockResolvedValue({data: undefined, error: new Error('test error')});
    const subscriber = jest.fn();
    poller = new WorkspaceStatusPoller({
      localCacheIdPrefix,
      getData: mockGetData,
      setCodeLocationStatusAtom: mockSetCodeLocationStatusAtom,
    });
    await Promise.resolve();
    poller.subscribe(subscriber);
    expect(mockGetCachedData).toHaveBeenCalledWith({key, version: CodeLocationStatusQueryVersion});
    expect(mockSetCodeLocationStatusAtom).toHaveBeenCalledWith(cached);
    expect(subscriber).toHaveBeenCalledWith({
      added: ['loc1'],
      updated: [],
      removed: [],
      locationStatuses: {loc1: makeStatus('loc1', 'v1')},
    });
    expect(mockGetData).toHaveBeenCalled();
  });

  it('loads from server and notifies subscribers on changes', async () => {
    mockGetCachedData.mockResolvedValue(undefined);
    const serverData = {
      locationStatusesOrError: {
        __typename: 'WorkspaceLocationStatusEntries',
        entries: [makeStatus('loc2', 'v2')],
      },
    };
    mockGetData.mockResolvedValueOnce({data: serverData, error: undefined});
    const subscriber = jest.fn();
    poller = new WorkspaceStatusPoller({
      localCacheIdPrefix,
      getData: mockGetData,
      setCodeLocationStatusAtom: mockSetCodeLocationStatusAtom,
    });
    await Promise.resolve(); // allow async server load
    poller.subscribe(subscriber);
    jest.advanceTimersByTime(5000); // trigger poll interval
    await Promise.resolve();
    expect(mockGetData).toHaveBeenCalledWith({
      query: expect.anything(),
      key,
      version: CodeLocationStatusQueryVersion,
      bypassCache: true,
    });
    expect(subscriber).toHaveBeenCalledWith({
      added: ['loc2'],
      updated: [],
      removed: [],
      locationStatuses: {loc2: makeStatus('loc2', 'v2')},
    });
  });

  it('notifies on updated and removed locations', async () => {
    mockGetCachedData.mockResolvedValue(undefined);
    // First poll: loc1 v1
    const first = {
      locationStatusesOrError: {
        __typename: 'WorkspaceLocationStatusEntries',
        entries: [makeStatus('loc1', 'v1')],
      },
    };
    // Second poll: loc1 v2, loc2 v1
    const second = {
      locationStatusesOrError: {
        __typename: 'WorkspaceLocationStatusEntries',
        entries: [makeStatus('loc1', 'v2'), makeStatus('loc2', 'v1')],
      },
    };
    const third = {
      locationStatusesOrError: {
        __typename: 'WorkspaceLocationStatusEntries',
        entries: [makeStatus('loc1', 'v2')],
      },
    };
    mockGetData
      .mockResolvedValueOnce({data: first, error: undefined})
      .mockResolvedValueOnce({data: second, error: undefined})
      .mockResolvedValueOnce({data: third, error: undefined});
    const subscriber = jest.fn();
    poller = new WorkspaceStatusPoller({
      localCacheIdPrefix,
      getData: mockGetData,
      setCodeLocationStatusAtom: mockSetCodeLocationStatusAtom,
    });
    await Promise.resolve();
    poller.subscribe(subscriber);
    jest.advanceTimersByTime(10000); // trigger second and third poll
    await Promise.resolve();
    expect(subscriber).toHaveBeenCalledWith({
      added: ['loc1'],
      updated: [],
      removed: [],
      locationStatuses: {loc1: makeStatus('loc1', 'v1')},
    });
    expect(subscriber).toHaveBeenCalledWith({
      added: ['loc2'],
      updated: ['loc1'],
      removed: [],
      locationStatuses: {loc1: makeStatus('loc1', 'v2'), loc2: makeStatus('loc2', 'v1')},
    });
    expect(subscriber).toHaveBeenCalledWith({
      added: [],
      updated: [],
      removed: ['loc2'],
      locationStatuses: {loc1: makeStatus('loc1', 'v2')},
    });
  });

  it('unsubscribes correctly', async () => {
    mockGetCachedData.mockResolvedValue(undefined);
    mockGetData.mockResolvedValue({data: undefined, error: new Error('test error')});
    const subscriber = jest.fn();
    poller = new WorkspaceStatusPoller({
      localCacheIdPrefix,
      getData: mockGetData,
      setCodeLocationStatusAtom: mockSetCodeLocationStatusAtom,
    });
    const unsubscribe = poller.subscribe(subscriber);
    unsubscribe();
    poller['notifySubscribers']();
    expect(subscriber).toHaveBeenCalledTimes(0);
  });

  describe('cadence', () => {
    beforeEach(() => {
      mockGetData.mockImplementation(async () => ({data: makeData(makeStatus('loc1', 'v1'))}));
    });

    // Polls at 0s, 5s, … 60s, at which point the poller is idle.
    const goIdle = async () => {
      poller = makePoller();
      await advance(60000);
      expect(mockGetData).toHaveBeenCalledTimes(13);
      mockGetData.mockClear();
    };

    it('polls every 5s while there is input', async () => {
      poller = makePoller();
      for (let i = 0; i < 6; i++) {
        await advance(30000);
        window.dispatchEvent(new Event('wheel'));
      }
      expect(mockGetData).toHaveBeenCalledTimes(1 + 180 / 5);
    });

    it('polls every 30s after 60s without input', async () => {
      await goIdle();
      await advance(29999);
      expect(mockGetData).toHaveBeenCalledTimes(0);
      await advance(1);
      expect(mockGetData).toHaveBeenCalledTimes(1);
      await advance(60000);
      expect(mockGetData).toHaveBeenCalledTimes(3);
    });

    it('polls on input when idle, then every 5s', async () => {
      await goIdle();
      await advance(10000);
      window.dispatchEvent(new Event('keydown'));
      // Not synchronously, so that a navigation in a click handler happens first.
      expect(mockGetData).toHaveBeenCalledTimes(0);
      await advance(0);
      expect(mockGetData).toHaveBeenCalledTimes(1);
      await advance(60000);
      expect(mockGetData).toHaveBeenCalledTimes(13);
    });

    it('polls after a navigation made by the click that ends an idle period', async () => {
      await goIdle();
      await advance(10000);
      const paths: string[] = [];
      mockGetData.mockImplementation(async () => {
        paths.push(window.location.pathname);
        return {data: makeData(makeStatus('loc1', 'v1'))};
      });
      const link = document.createElement('a');
      link.addEventListener('click', () => window.history.pushState({}, '', '/after-click'));
      document.body.appendChild(link);
      link.click();
      link.remove();
      await advance(0);
      expect(paths).toEqual(['/after-click']);
      window.history.pushState({}, '', '/');
    });

    it('waits until 5s after the last poll when input ends an idle period', async () => {
      await goIdle();
      await advance(32000);
      expect(mockGetData).toHaveBeenCalledTimes(1);
      window.dispatchEvent(new Event('click'));
      await advance(2999);
      expect(mockGetData).toHaveBeenCalledTimes(1);
      await advance(1);
      expect(mockGetData).toHaveBeenCalledTimes(2);
    });

    it('does not poll more often however much input there is', async () => {
      poller = makePoller();
      for (let i = 0; i < 100; i++) {
        window.dispatchEvent(new Event('keydown'));
        await advance(100);
      }
      expect(mockGetData).toHaveBeenCalledTimes(3);
    });

    it('stays at 5s when idle until every location has loaded', async () => {
      const loading = {
        ...makeStatus('loc2', 'v1'),
        loadStatus: RepositoryLocationLoadStatus.LOADING,
      };
      mockGetData.mockImplementation(async () => ({
        data: makeData(makeStatus('loc1', 'v1'), loading),
      }));
      await goIdle();
      await advance(30000);
      expect(mockGetData).toHaveBeenCalledTimes(6);

      mockGetData.mockImplementation(async () => ({
        data: makeData(makeStatus('loc1', 'v1'), makeStatus('loc2', 'v2')),
      }));
      await advance(5000);
      mockGetData.mockClear();
      await advance(29999);
      expect(mockGetData).toHaveBeenCalledTimes(0);
      await advance(1);
      expect(mockGetData).toHaveBeenCalledTimes(1);
    });

    it('goes back to 5s when an idle poll finds a location loading', async () => {
      await goIdle();
      const loading = {
        ...makeStatus('loc1', 'v2'),
        loadStatus: RepositoryLocationLoadStatus.LOADING,
      };
      mockGetData.mockImplementation(async () => ({data: makeData(loading)}));
      await advance(30000);
      expect(mockGetData).toHaveBeenCalledTimes(1);
      await advance(10000);
      expect(mockGetData).toHaveBeenCalledTimes(3);
    });

    it('does not poll while hidden, and polls at once on becoming visible', async () => {
      poller = makePoller();
      await advance(2000);
      setVisibility('hidden');
      await advance(600000);
      expect(mockGetData).toHaveBeenCalledTimes(1);
      setVisibility('visible');
      await advance(0);
      expect(mockGetData).toHaveBeenCalledTimes(2);
      await advance(60000);
      expect(mockGetData).toHaveBeenCalledTimes(14);
    });

    it('does not poll at once on becoming visible within 5s of the last poll', async () => {
      poller = makePoller();
      await advance(2000);
      setVisibility('hidden');
      await advance(1000);
      setVisibility('visible');
      await advance(1999);
      expect(mockGetData).toHaveBeenCalledTimes(1);
      await advance(1);
      expect(mockGetData).toHaveBeenCalledTimes(2);
    });

    it('polls when a tab opened in the background is first shown', async () => {
      visibilityState = 'hidden';
      poller = makePoller();
      await advance(7000);
      expect(mockGetData).toHaveBeenCalledTimes(0);
      setVisibility('visible');
      await advance(0);
      expect(mockGetData).toHaveBeenCalledTimes(1);
    });

    it('resumes if the visibilitychange event is missed', async () => {
      visibilityState = 'hidden';
      poller = makePoller();
      await advance(7000);
      visibilityState = 'visible';
      await advance(3000);
      expect(mockGetData).toHaveBeenCalledTimes(1);
    });

    // `getData` is mocked, so this doesn't cover a real request that never returns: later polls
    // join it in `fetchData` until it settles.
    it('schedules the next poll without waiting for a response', async () => {
      mockGetData.mockResolvedValueOnce({data: undefined, error: new Error('test error')});
      mockGetData.mockReturnValue(new Promise(() => {}));
      await goIdle();
      await advance(30000);
      expect(mockGetData).toHaveBeenCalledTimes(1);
    });

    it('polls at once on input after the machine wakes', async () => {
      await goIdle();
      jest.setSystemTime(Date.now() + 8 * 60 * 60 * 1000);
      window.dispatchEvent(new Event('keydown'));
      await advance(0);
      expect(mockGetData).toHaveBeenCalledTimes(1);
    });

    it('keeps polling after the clock moves backwards', async () => {
      poller = makePoller();
      await advance(0);
      jest.setSystemTime(Date.now() - 60 * 60 * 1000);
      setVisibility('visible');
      await advance(5000);
      expect(mockGetData).toHaveBeenCalledTimes(2);
    });

    it('stops one poller on destroy without affecting another', async () => {
      const other = makePoller();
      poller = makePoller();
      poller.destroy();
      mockGetData.mockClear();
      await advance(10000);
      setVisibility('visible');
      expect(mockGetData).toHaveBeenCalledTimes(2);
      other.destroy();
      mockGetData.mockClear();
      window.dispatchEvent(new Event('click'));
      setVisibility('visible');
      await advance(120000);
      window.dispatchEvent(new Event('click'));
      await advance(120000);
      expect(mockGetData).toHaveBeenCalledTimes(0);
    });
  });

  it('ignores a response that arrives after destroy', async () => {
    let resolve: (value: unknown) => void = () => {};
    mockGetData.mockReturnValue(new Promise((res) => (resolve = res)));
    const subscriber = jest.fn();
    poller = makePoller();
    poller.subscribe(subscriber);
    poller.destroy();
    resolve({data: makeData(makeStatus('loc1', 'v1'))});
    await advance(120000);
    expect(subscriber).not.toHaveBeenCalled();
    expect(mockSetCodeLocationStatusAtom).not.toHaveBeenCalled();
    expect(mockGetData).toHaveBeenCalledTimes(1);
  });

  describe('atom updates', () => {
    it('only updates the atom when a poll differs from the last one', async () => {
      mockGetCachedData.mockResolvedValue(makeData(makeStatus('loc1', 'v1')));
      mockGetData.mockImplementation(async () => ({data: makeData(makeStatus('loc1', 'v1'))}));
      poller = makePoller();
      await advance(20000);
      expect(mockGetData).toHaveBeenCalledTimes(5);
      expect(mockSetCodeLocationStatusAtom).toHaveBeenCalledTimes(1);

      const loading = {
        ...makeStatus('loc1', 'v1'),
        loadStatus: RepositoryLocationLoadStatus.LOADING,
      };
      mockGetData.mockImplementation(async () => ({data: makeData(loading)}));
      await advance(20000);
      expect(mockSetCodeLocationStatusAtom).toHaveBeenCalledTimes(2);
      expect(mockSetCodeLocationStatusAtom).toHaveBeenLastCalledWith(makeData(loading));
    });

    it('does not replace server data with cached data that loads later', async () => {
      const server = makeData(makeStatus('loc1', 'v2'));
      mockGetCachedData.mockImplementation(async () => {
        await new Promise((res) => setTimeout(res, 1000));
        return makeData(makeStatus('loc1', 'v1'));
      });
      mockGetData.mockResolvedValue({data: server});
      poller = makePoller();
      await advance(2000);
      expect(mockSetCodeLocationStatusAtom.mock.calls).toEqual([[server]]);
    });

    it('ignores cached data that loads after a server error', async () => {
      const serverError = {locationStatusesOrError: {__typename: 'PythonError', message: 'oops'}};
      mockGetCachedData.mockImplementation(async () => {
        await new Promise((res) => setTimeout(res, 1000));
        return makeData(makeStatus('loc1', 'v1'));
      });
      mockGetData.mockResolvedValue({data: serverError});
      poller = makePoller();
      const subscriber = jest.fn();
      poller.subscribe(subscriber);
      await advance(2000);
      expect(mockSetCodeLocationStatusAtom.mock.calls).toEqual([[serverError]]);
      expect(subscriber).not.toHaveBeenCalled();
    });
  });
});
