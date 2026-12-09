// WorkspaceStatusPoller implementation as described above.

import {CODE_LOCATION_STATUS_QUERY} from './WorkspaceQueries';
import {
  CodeLocationStatusQuery,
  CodeLocationStatusQueryVariables,
  CodeLocationStatusQueryVersion,
  LocationStatusEntryFragment,
} from './types/WorkspaceQueries.types';
import {RepositoryLocationLoadStatus} from '../../graphql/types';
import {getCachedData, stringified, useGetData} from '../../search/useIndexedDBCachedQuery';
import {isUserIdle, subscribeToUserActivity} from '../../util/userActivity';

const POLL_INTERVAL = 5000;
const IDLE_POLL_INTERVAL = 30000;

const EMPTY_CHANGES = {added: [], updated: [], removed: []};

export const CODE_LOCATION_STATUS_QUERY_KEY = '/CodeLocationStatusQuery';

export class WorkspaceStatusPoller {
  private statuses: Record<string, LocationStatusEntryFragment> = {};
  private readonly getData: ReturnType<typeof useGetData>;
  private lastChanged: {added: string[]; updated: string[]; removed: string[]} = EMPTY_CHANGES;
  private hasNotifiedOnce = false;
  private key: string;
  private readonly subscribers: Set<
    (args: {
      added: string[];
      updated: string[];
      removed: string[];
      locationStatuses: Record<string, LocationStatusEntryFragment>;
    }) => Promise<void>
  >;
  private timeout: NodeJS.Timeout | undefined;
  private isDestroyed = false;
  private readonly unsubscribeFromUserActivity: () => void;
  private lastPollAt = 0;
  private atomJSON: string | undefined;
  private setCodeLocationStatusAtom: (status: CodeLocationStatusQuery) => void;
  constructor(args: {
    localCacheIdPrefix: string | undefined;
    getData: ReturnType<typeof useGetData>;
    setCodeLocationStatusAtom: (status: CodeLocationStatusQuery) => void;
  }) {
    this.key = `${args.localCacheIdPrefix}${CODE_LOCATION_STATUS_QUERY_KEY}`;
    this.getData = args.getData;
    this.setCodeLocationStatusAtom = args.setCodeLocationStatusAtom;
    this.subscribers = new Set();
    this.unsubscribeFromUserActivity = subscribeToUserActivity(() => this.scheduleNextPoll());
    this.loadFromCache();
    this.poll();
  }

  private isAnyLocationLoading() {
    return Object.values(this.statuses).some(
      (status) => status.loadStatus === RepositoryLocationLoadStatus.LOADING,
    );
  }

  private scheduleNextPoll() {
    clearTimeout(this.timeout);
    if (this.isDestroyed) {
      return;
    }
    const interval =
      isUserIdle() && !this.isAnyLocationLoading() ? IDLE_POLL_INTERVAL : POLL_INTERVAL;
    const remaining = this.lastPollAt + interval - Date.now();
    // Capped in case the system clock has moved backwards since the last poll.
    this.timeout = setTimeout(this.poll, Math.min(Math.max(remaining, 0), interval));
  }

  private readonly poll = () => {
    if (document.visibilityState === 'hidden') {
      this.timeout = setTimeout(this.poll, POLL_INTERVAL);
    } else {
      this.loadFromServer();
    }
  };

  private async loadFromCache() {
    const cachedData = await getCachedData<CodeLocationStatusQuery>({
      key: this.key,
      version: CodeLocationStatusQueryVersion,
    });
    if (this.isDestroyed) {
      return;
    }
    // If the server responded first, its data is newer.
    if (!cachedData || this.atomJSON !== undefined) {
      return;
    }
    this.updateAtom(cachedData);

    if (cachedData.locationStatusesOrError.__typename === 'WorkspaceLocationStatusEntries') {
      const statuses = Object.fromEntries(
        cachedData.locationStatusesOrError.entries.map((entry) => [entry.name, entry]),
      );
      this.statuses = statuses;
      this.checkForChanges({}, statuses);
    }
  }

  private updateAtom(data: CodeLocationStatusQuery) {
    // Same memoized JSON as the cache write's dedup check, so each response is serialized once.
    const json = stringified(data);
    if (json !== this.atomJSON) {
      this.atomJSON = json;
      this.setCodeLocationStatusAtom(data);
    }
  }

  private async loadFromServer() {
    if (document.visibilityState === 'hidden') {
      return;
    }
    this.lastPollAt = Date.now();
    this.scheduleNextPoll();
    const {data, error} = await this.getData<
      CodeLocationStatusQuery,
      CodeLocationStatusQueryVariables
    >({
      query: CODE_LOCATION_STATUS_QUERY,
      key: this.key,
      version: CodeLocationStatusQueryVersion,
      bypassCache: true,
    });
    if (this.isDestroyed) {
      return;
    }
    if (error) {
      console.error('Error loading code location statuses from server', error);
    } else if (data) {
      this.updateAtom(data);
      if (data.locationStatusesOrError.__typename === 'WorkspaceLocationStatusEntries') {
        const nextStatuses = Object.fromEntries(
          data.locationStatusesOrError.entries.map((entry) => [entry.name, entry]),
        );
        await this.checkForChanges(this.statuses, nextStatuses);
      } else {
        console.error('Error loading location statuses from server', data.locationStatusesOrError);
      }
    } else {
      console.error('No data or error returned from loadFromServer');
    }
  }

  private async checkForChanges(
    prevStatuses: Record<string, LocationStatusEntryFragment>,
    nextStatuses: Record<string, LocationStatusEntryFragment>,
  ) {
    const {added, updated} = Object.entries(nextStatuses).reduce(
      (acc, [key, status]) => {
        if (!prevStatuses[key]) {
          acc.added.push(key);
        } else if (status.versionKey !== prevStatuses[key].versionKey) {
          acc.updated.push(key);
        }
        return acc;
      },
      {added: [] as string[], updated: [] as string[]},
    );
    const removed = Object.keys(prevStatuses).filter((key) => !nextStatuses[key]);
    this.statuses = nextStatuses;
    this.lastChanged = {added, updated, removed};
    this.scheduleNextPoll();
    if (added.length > 0 || updated.length > 0 || removed.length > 0 || !this.hasNotifiedOnce) {
      this.hasNotifiedOnce = true;
      await this.notifySubscribers();
    }
  }

  public subscribe(
    subscriber: (args: {
      added: string[];
      updated: string[];
      removed: string[];
      locationStatuses: Record<string, LocationStatusEntryFragment>;
    }) => Promise<void>,
  ) {
    this.subscribers.add(subscriber);
    if (this.lastChanged !== EMPTY_CHANGES) {
      subscriber({
        ...this.lastChanged,
        locationStatuses: this.statuses,
      });
    }
    return () => this.subscribers.delete(subscriber);
  }

  private async notifySubscribers() {
    await Promise.all(
      Array.from(this.subscribers).map((subscriber) => {
        return subscriber({...this.lastChanged, locationStatuses: this.statuses});
      }),
    );
  }

  public destroy() {
    this.isDestroyed = true;
    clearTimeout(this.timeout);
    this.unsubscribeFromUserActivity();
  }

  public async refetch() {
    await this.loadFromServer();
  }
}
