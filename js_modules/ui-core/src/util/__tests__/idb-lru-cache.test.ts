import {cache} from '../idb-lru-cache';

describe('IDBLRUCache', () => {
  const testCacheOptions = () => ({
    dbName: 'test-cache' + Math.random(),
    maxCount: 3,
  });

  it('should initialize without throwing', async () => {
    const cacheInstance = cache(testCacheOptions());
    expect(cacheInstance).toBeInstanceOf(Object);
    await cacheInstance.close();
  });

  it('should set and get values correctly', async () => {
    const cacheInstance = cache(testCacheOptions());
    await cacheInstance.set('key1', 'value1');
    const result = await cacheInstance.get('key1');
    expect(result?.value).toBe('value1');
    await cacheInstance.close();
  });

  it('should return undefined for non-existent keys', async () => {
    const cacheInstance = cache(testCacheOptions());
    const result = await cacheInstance.get('non-existent');
    expect(result).toBeUndefined();
    await cacheInstance.close();
  });

  it('should enforce maxCount limit', async () => {
    const cacheInstance = cache(testCacheOptions());
    await cacheInstance.set('key1', 'value1');
    await cacheInstance.set('key2', 'value2');
    await cacheInstance.set('key3', 'value3');
    await cacheInstance.set('key4', 'value4');
    const keys = await Promise.all([
      cacheInstance.get('key1'),
      cacheInstance.get('key2'),
      cacheInstance.get('key3'),
      cacheInstance.get('key4'),
    ]);
    // The oldest key (key1) should have been removed
    expect(keys).toEqual([undefined, {value: 'value2'}, {value: 'value3'}, {value: 'value4'}]);
    await cacheInstance.close();
  });

  it('should delete keys correctly', async () => {
    const cacheInstance = cache(testCacheOptions());
    await cacheInstance.set('key1', 'value1');
    await cacheInstance.delete('key1');
    const result = await cacheInstance.get('key1');
    expect(result).toBeUndefined();
    await cacheInstance.close();
  });

  it('should clear the cache', async () => {
    const cacheInstance = cache(testCacheOptions());
    await cacheInstance.set('key1', 'value1');
    await cacheInstance.set('key2', 'value2');
    await cacheInstance.clear();

    const keys = await Promise.all([cacheInstance.has('key1'), cacheInstance.has('key2')]);

    expect(keys).toEqual([false, false]);
    await cacheInstance.close();
  });

  it('should evict least recently used items', async () => {
    const cacheInstance = cache(testCacheOptions());
    await cacheInstance.set('key1', 'value1');
    await cacheInstance.set('key2', 'value2');
    await cacheInstance.set('key3', 'value3');

    // Access key1 to update lastAccessed time
    await cacheInstance.get('key1');

    // Adding a 4th entry should evict the least recently used entry (key2)
    await cacheInstance.set('key4', 'value4');

    const keys = await Promise.all([
      cacheInstance.get('key1'),
      cacheInstance.get('key2'),
      cacheInstance.get('key3'),
      cacheInstance.get('key4'),
    ]);

    // The least recently used key (key2) should have been removed
    expect(keys).toEqual([{value: 'value1'}, undefined, {value: 'value3'}, {value: 'value4'}]);
    await cacheInstance.close();
  });

  describe('lazy open', () => {
    let open: jest.SpyInstance;

    beforeEach(() => {
      open = jest.spyOn(indexedDB, 'open');
    });

    afterEach(() => {
      jest.restoreAllMocks();
    });

    it('does not open the database if the cache is never used', async () => {
      const cacheInstance = cache(testCacheOptions());
      await cacheInstance.close();
      expect(open).not.toHaveBeenCalled();
    });

    it('loads persisted values on the first read', async () => {
      const options = testCacheOptions();
      const writer = cache(options);
      await writer.set('key1', 'value1');
      await writer.close();
      open.mockClear();

      const reader = cache(options);
      expect(open).not.toHaveBeenCalled();
      expect(await reader.get('key1')).toEqual({value: 'value1'});
      expect(open).toHaveBeenCalledTimes(1);
      await reader.close();
    });

    it('opens once for concurrent first calls and keeps writes made during the load', async () => {
      const options = testCacheOptions();
      const writer = cache(options);
      await writer.set('key1', 'value1');
      await writer.close();
      open.mockClear();

      const cacheInstance = cache(options);
      const [, persisted, hasPersisted] = await Promise.all([
        cacheInstance.set('key2', 'value2'),
        cacheInstance.get('key1'),
        cacheInstance.has('key1'),
      ]);
      expect(open).toHaveBeenCalledTimes(1);
      expect(persisted).toEqual({value: 'value1'});
      expect(hasPersisted).toBe(true);
      expect(await cacheInstance.get('key2')).toEqual({value: 'value2'});
      await cacheInstance.close();
    });

    it('keeps the connection of a read that starts while an unused cache is closing', async () => {
      const options = testCacheOptions();
      const writer = cache(options);
      await writer.set('key1', 'value1');
      await writer.close();
      open.mockClear();

      const reader = cache(options);
      // No await in between, so the read opens the database while close() is suspended.
      const closing = reader.close();
      const firstRead = reader.get('key1');
      await closing;
      expect(await firstRead).toEqual({value: 'value1'});
      expect(await reader.get('key1')).toEqual({value: 'value1'});
      expect(open).toHaveBeenCalledTimes(1);
      await reader.close();
    });
  });

  describe('when IndexedDB fails', () => {
    afterEach(() => {
      jest.restoreAllMocks();
    });

    it('falls back to memory if the database cannot be opened', async () => {
      const open = jest.spyOn(indexedDB, 'open').mockImplementation(() => {
        throw new DOMException('The operation is insecure.', 'SecurityError');
      });
      const cacheInstance = cache(testCacheOptions());
      await cacheInstance.set('key1', 'value1');
      expect(await cacheInstance.get('key1')).toEqual({value: 'value1'});
      expect(await cacheInstance.has('key1')).toBe(true);
      expect(open).toHaveBeenCalledTimes(1);
      await expect(cacheInstance.close()).resolves.toBeUndefined();
    });

    it('swallows write failures and keeps values in memory', async () => {
      const put = jest.spyOn(IDBObjectStore.prototype, 'put').mockImplementation(() => {
        throw new DOMException('Quota exceeded', 'QuotaExceededError');
      });
      const cacheInstance = cache(testCacheOptions());
      await cacheInstance.set('key1', 'value1');
      // close() flushes the pending debounced write, which would reject if the failure leaked.
      await expect(cacheInstance.close()).resolves.toBeUndefined();
      expect(put).toHaveBeenCalled();
      expect(await cacheInstance.get('key1')).toEqual({value: 'value1'});
      await cacheInstance.close();
    });

    it('does not reload stale persisted values over newer unsaved ones', async () => {
      const cacheInstance = cache(testCacheOptions());
      await cacheInstance.set('key1', 'old');
      await cacheInstance.close();

      jest.spyOn(IDBObjectStore.prototype, 'put').mockImplementation(() => {
        throw new DOMException('Quota exceeded', 'QuotaExceededError');
      });
      await cacheInstance.set('key1', 'new');
      await cacheInstance.close();

      expect(await cacheInstance.get('key1')).toEqual({value: 'new'});
      await cacheInstance.close();
    });
  });
});
