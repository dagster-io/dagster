import {act, renderHook} from '@testing-library/react';
import {StrictMode} from 'react';

import {SUBSCRIPTION_IDLE_POLL_RATE, useLiveData} from '../LiveDataProvider';
import {LiveDataThreadManager} from '../LiveDataThreadManager';

type Data = {value: number};

const KEYS = ['a', 'b'];

function buildManager() {
  const manager = new LiveDataThreadManager<Data>(jest.fn().mockResolvedValue({}), 10, 1);
  const unsubscribe = jest.fn();
  const subscribe = jest.spyOn(manager, 'subscribe').mockImplementation(() => unsubscribe);
  return {manager, subscribe, unsubscribe};
}

describe('useLiveData', () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  it('does not subscribe while skipped and subscribes when skip flips to false', () => {
    const {manager, subscribe, unsubscribe} = buildManager();

    const {rerender} = renderHook(({skip}) => useLiveData(KEYS, manager, 'default', skip), {
      initialProps: {skip: true},
    });
    expect(subscribe).not.toHaveBeenCalled();

    rerender({skip: false});
    expect(subscribe).toHaveBeenCalledTimes(KEYS.length);
    expect(subscribe.mock.calls.map(([key]) => key)).toEqual(KEYS);

    rerender({skip: true});
    expect(unsubscribe).toHaveBeenCalledTimes(KEYS.length);
    expect(subscribe).toHaveBeenCalledTimes(KEYS.length);
  });

  it('clears data when skip flips to true', () => {
    const {manager, subscribe} = buildManager();
    subscribe.mockImplementation((key, listener) => {
      listener(key, {value: 1});
      return () => {};
    });
    jest.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      cb(0);
      return 0;
    });

    const {result, rerender} = renderHook(({skip}) => useLiveData(KEYS, manager, 'default', skip), {
      initialProps: {skip: false},
    });
    expect(Object.keys(result.current.liveDataByNode)).toEqual(KEYS);

    rerender({skip: true});
    expect(result.current.liveDataByNode).toEqual({});
  });

  describe('with a live manager', () => {
    beforeEach(() => {
      jest.useFakeTimers();
    });

    afterEach(() => {
      jest.useRealTimers();
    });

    async function renderFetchedHook() {
      const values = {a: {value: 1}, b: {value: 1}};
      const queryKeys = jest.fn(async () => ({a: {...values.a}, b: {...values.b}}));
      const manager = new LiveDataThreadManager<Data>(queryKeys, 10, 1);
      const onRender = jest.fn();
      const {result, rerender} = renderHook(
        ({keys}) => {
          onRender();
          return useLiveData(keys, manager);
        },
        {initialProps: {keys: KEYS}},
      );
      await act(() => jest.advanceTimersByTimeAsync(200));
      expect(result.current.liveDataByNode).toEqual(values);
      return {values, queryKeys, onRender, result, rerender};
    }

    it('does not re-render when a poll returns unchanged data', async () => {
      const {queryKeys, onRender, result} = await renderFetchedHook();
      const {liveDataByNode} = result.current;
      onRender.mockClear();

      await act(() => jest.advanceTimersByTimeAsync(SUBSCRIPTION_IDLE_POLL_RATE + 10_000));
      expect(queryKeys).toHaveBeenCalledTimes(2);
      expect(onRender).not.toHaveBeenCalled();
      expect(result.current.liveDataByNode).toBe(liveDataByNode);
    });

    it('replaces only the data of the keys that changed after a manual refresh', async () => {
      const {values, result} = await renderFetchedHook();
      const {liveDataByNode} = result.current;

      values.a = {value: 2};
      act(() => result.current.refresh());
      await act(() => jest.advanceTimersByTimeAsync(10_000));
      expect(result.current.liveDataByNode).toEqual({a: {value: 2}, b: {value: 1}});
      expect(result.current.liveDataByNode.b).toBe(liveDataByNode.b);
    });

    it('does not reapply data for the previous keys when the keys change', async () => {
      const {result, rerender} = await renderFetchedHook();

      rerender({keys: ['b']});
      await act(() => jest.advanceTimersByTimeAsync(2000));
      expect(Object.keys(result.current.liveDataByNode)).toEqual(['b']);
    });
  });

  it('does not lose queued updates when React calls the state updater twice', () => {
    const {manager, subscribe} = buildManager();
    subscribe.mockImplementation((key, listener) => {
      listener(key, {value: 1});
      return () => {};
    });

    const {result} = renderHook(() => useLiveData(KEYS, manager), {wrapper: StrictMode});
    expect(Object.keys(result.current.liveDataByNode)).toEqual(KEYS);
  });
});
