import {LiveDataThreadManager} from '../LiveDataThreadManager';

type Data = {value: number};

// The thread starts its fetch loop via a 50ms scheduler delay + requestAnimationFrame, and then
// re-checks for work every 5s. Advance past a tick so any eligible fetch has been issued and its
// promise settled.
const TICK_MS = 5100;

describe('LiveDataThreadManager', () => {
  let consoleError: jest.SpyInstance;

  beforeEach(() => {
    jest.useFakeTimers();
    consoleError = jest.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    consoleError.mockRestore();
    jest.useRealTimers();
  });

  it('refetches a key after a refresh fails with a non-500 error', async () => {
    const queryKeys = jest.fn<Promise<Record<string, Data>>, [string[]]>();
    const manager = new LiveDataThreadManager<Data>(queryKeys, 10, 1);
    manager.setPollRate(1000);

    const listener = jest.fn();

    // Initial fetch succeeds and populates the cache.
    queryKeys.mockResolvedValueOnce({a: {value: 1}});
    manager.subscribe('a', listener);
    await jest.advanceTimersByTimeAsync(200);
    expect(queryKeys).toHaveBeenCalledTimes(1);
    expect(listener).toHaveBeenLastCalledWith('a', {value: 1});

    // The next refresh fails the way a dropped connection does (no HTTP status in the message).
    queryKeys.mockRejectedValueOnce(new Error('Failed to fetch'));
    await jest.advanceTimersByTimeAsync(TICK_MS);
    expect(queryKeys).toHaveBeenCalledTimes(2);

    // The key must be retried, not orphaned with its stale cached value.
    queryKeys.mockResolvedValueOnce({a: {value: 2}});
    await jest.advanceTimersByTimeAsync(TICK_MS);
    expect(queryKeys).toHaveBeenCalledTimes(3);
    expect(queryKeys.mock.calls[2]?.[0]).toEqual(['a']);
    expect(listener).toHaveBeenLastCalledWith('a', {value: 2});
    expect(manager.getCacheEntry('a')).toEqual({value: 2});
  });

  it('waits a full poll interval before retrying a key after a 500 error', async () => {
    const queryKeys = jest.fn<Promise<Record<string, Data>>, [string[]]>();
    const manager = new LiveDataThreadManager<Data>(queryKeys, 10, 1);
    manager.setPollRate(60_000);

    const listener = jest.fn();

    queryKeys.mockResolvedValueOnce({a: {value: 1}});
    manager.subscribe('a', listener);
    await jest.advanceTimersByTimeAsync(200);
    expect(queryKeys).toHaveBeenCalledTimes(1);

    // Make the key eligible for a refresh, then fail it with a backend 500.
    await jest.advanceTimersByTimeAsync(60_000);
    queryKeys.mockRejectedValueOnce(new Error('Response not successful: Received status code 500'));
    await jest.advanceTimersByTimeAsync(TICK_MS);
    expect(queryKeys).toHaveBeenCalledTimes(2);

    // A 500 is treated as "too expensive, back off": no retry until the poll interval elapses...
    await jest.advanceTimersByTimeAsync(TICK_MS * 2);
    expect(queryKeys).toHaveBeenCalledTimes(2);

    // ...after which the key is fetched again.
    queryKeys.mockResolvedValueOnce({a: {value: 2}});
    await jest.advanceTimersByTimeAsync(60_000);
    expect(queryKeys).toHaveBeenCalledTimes(3);
    expect(listener).toHaveBeenLastCalledWith('a', {value: 2});
  });

  describe('notifications', () => {
    const POLL_RATE = 1000;

    function buildManager() {
      const queryKeys = jest.fn<Promise<Record<string, Data>>, [string[]]>();
      const manager = new LiveDataThreadManager<Data>(queryKeys, 10, 1);
      manager.setPollRate(POLL_RATE);
      return {queryKeys, manager};
    }

    it('does not notify for a batch equal to the cached data, and keeps polling', async () => {
      const {queryKeys, manager} = buildManager();
      const listener = jest.fn();
      const onUpdatingOrUpdated = jest.fn();
      manager.setOnUpdatingOrUpdated(onUpdatingOrUpdated);

      queryKeys.mockImplementation(async () => ({a: {value: 1}}));
      manager.subscribe('a', listener);
      await jest.advanceTimersByTimeAsync(200);
      expect(listener).toHaveBeenCalledTimes(1);
      const cached = manager.getCacheEntry('a');
      const {oldestDataTimestamp} = manager.getOldestDataTimestamp();
      onUpdatingOrUpdated.mockClear();

      await jest.advanceTimersByTimeAsync(TICK_MS * 2);
      expect(queryKeys).toHaveBeenCalledTimes(3);
      expect(listener).toHaveBeenCalledTimes(1);
      expect(manager.getCacheEntry('a')).toBe(cached);

      // The fetch status still advances: once when requested and once when fetched, per poll.
      expect(onUpdatingOrUpdated).toHaveBeenCalledTimes(4);
      expect(manager.getOldestDataTimestamp().oldestDataTimestamp).toBeGreaterThan(
        oldestDataTimestamp,
      );
    });

    it('notifies only the listeners of the key that changed', async () => {
      const {queryKeys, manager} = buildManager();
      const listenerA1 = jest.fn();
      const listenerA2 = jest.fn();
      const listenerB = jest.fn();

      queryKeys.mockResolvedValueOnce({a: {value: 1}, b: {value: 1}});
      manager.subscribe('a', listenerA1);
      manager.subscribe('a', listenerA2);
      manager.subscribe('b', listenerB);
      await jest.advanceTimersByTimeAsync(200);

      queryKeys.mockResolvedValueOnce({a: {value: 2}, b: {value: 1}});
      await jest.advanceTimersByTimeAsync(TICK_MS);
      expect(listenerA1.mock.calls).toEqual([
        ['a', {value: 1}],
        ['a', {value: 2}],
      ]);
      expect(listenerA2.mock.calls).toEqual(listenerA1.mock.calls);
      expect(listenerB.mock.calls).toEqual([['b', {value: 1}]]);
    });

    it('notifies for the first result of a key that was missing from earlier batches', async () => {
      const {queryKeys, manager} = buildManager();
      const listener = jest.fn();

      queryKeys.mockResolvedValueOnce({});
      manager.subscribe('a', listener);
      await jest.advanceTimersByTimeAsync(200);
      expect(queryKeys).toHaveBeenCalledTimes(1);
      expect(listener).not.toHaveBeenCalled();

      queryKeys.mockResolvedValueOnce({a: {value: 1}});
      await jest.advanceTimersByTimeAsync(TICK_MS);
      expect(listener.mock.calls).toEqual([['a', {value: 1}]]);
    });

    it('keeps the cached data and does not notify when a later batch omits the key', async () => {
      const {queryKeys, manager} = buildManager();
      const listener = jest.fn();

      queryKeys.mockResolvedValueOnce({a: {value: 1}});
      manager.subscribe('a', listener);
      await jest.advanceTimersByTimeAsync(200);

      queryKeys.mockResolvedValueOnce({});
      await jest.advanceTimersByTimeAsync(TICK_MS);
      expect(queryKeys).toHaveBeenCalledTimes(2);
      expect(listener.mock.calls).toEqual([['a', {value: 1}]]);
      expect(manager.getCacheEntry('a')).toEqual({value: 1});
    });

    it('gives a late subscriber the cached data even though it has not changed', async () => {
      const {queryKeys, manager} = buildManager();
      queryKeys.mockImplementation(async () => ({a: {value: 1}}));
      manager.subscribe('a', jest.fn());
      await jest.advanceTimersByTimeAsync(TICK_MS);

      const lateListener = jest.fn();
      manager.subscribe('a', lateListener);
      expect(lateListener.mock.calls).toEqual([['a', {value: 1}]]);
    });
  });
});
