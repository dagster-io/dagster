import {MockedProvider, MockedResponse} from '@apollo/client/testing';
import {act, waitFor} from '@testing-library/react';
import {renderHook} from '@testing-library/react-hooks';
import {GraphQLError} from 'graphql';
import {ReactNode} from 'react';

import {
  ApolloClient,
  ApolloLink,
  ApolloProvider,
  InMemoryCache,
  Observable,
} from '../../apollo-client';
import {AppContext, AppContextValue} from '../../app/AppContext';
import {
  buildDryRunInstigationTick,
  buildDryRunInstigationTicks,
  buildInstigationState,
  buildPipeline,
  buildPythonError,
  buildRepository,
  buildRepositoryLocation,
  buildRepositoryOrigin,
  buildRun,
  buildRuns,
  buildSchedule,
  buildWorkspace,
  buildWorkspaceLocationEntry,
} from '../../graphql/builders';
import {
  InstigationStatus,
  RepositoryLocationLoadStatus,
  RunStatus,
  RunsFilter,
} from '../../graphql/types';
import {buildQueryMock, getMockResultFn} from '../../testing/mocking';
import {ONE_HOUR_S, getHourlyBuckets} from '../HourlyDataCache/HourlyDataCache';
import {
  CompletedRunTimelineQueryVersion,
  FutureTicksQueryVariables,
} from '../types/useRunsForTimeline.types';
import {
  COMPLETED_RUN_TIMELINE_QUERY,
  FUTURE_TICKS_QUERY,
  ONGOING_RUN_TIMELINE_QUERY,
  useRunsForTimeline,
} from '../useRunsForTimeline';

const mockedCache = {
  has: jest.fn(),
  get: jest.fn(),
  set: jest.fn(),
  constructorArgs: {},
};

jest.mock('../../util/idb-lru-cache', () => {
  return {
    cache: (...args: unknown[]) => {
      mockedCache.constructorArgs = args;
      return mockedCache;
    },
  };
});

const mockCompletedRuns = (
  variables: Record<string, unknown>,
  result: Record<string, unknown>,
) => ({
  request: {
    query: COMPLETED_RUN_TIMELINE_QUERY,
    variables,
  },
  result,
});

const defaultOngoingRun = buildRun({
  id: '2',
  pipelineName: 'pipeline2',
  repositoryOrigin: buildRepositoryOrigin({
    id: '2',
    repositoryName: 'repo2',
    repositoryLocationName: 'location2',
  }),
  startTime: 1,
  endTime: 2,
  status: RunStatus.STARTED,
  externalJobSource: null,
});

const mockOngoingRuns = ({
  limit = 500,
  cursor,
  runsFilter,
  results = [defaultOngoingRun],
}: {
  limit?: number;
  results?: ReturnType<typeof buildRun>[];
  cursor?: string;
  runsFilter?: RunsFilter;
} = {}) =>
  buildQueryMock({
    query: ONGOING_RUN_TIMELINE_QUERY,
    variables: {
      inProgressFilter: {
        statuses: ['STARTED', 'STARTING', 'SUSPENDED', 'CANCELING'],
        ...runsFilter,
      },
      cursor,
      limit,
    },
    data: {
      ongoing: buildRuns({
        results,
      }),
    },
  });

const buildFutureTicksData = (tickTimestamp: number) => ({
  workspaceOrError: buildWorkspace({
    locationEntries: [
      buildWorkspaceLocationEntry({
        id: '1',
        name: 'repo1',
        loadStatus: RepositoryLocationLoadStatus.LOADED,
        locationOrLoadError: buildRepositoryLocation({
          id: '1',
          name: 'repo1',
          repositories: [
            buildRepository({
              id: '1',
              name: 'repo1',
              pipelines: new Array(4).fill(null).map((_, idx) =>
                buildPipeline({
                  id: `${idx}`,
                  name: `pipeline${idx}`,
                  isJob: true,
                }),
              ),
              schedules: [
                buildSchedule({
                  id: '1',
                  name: 'schedule1',
                  pipelineName: 'pipeline1',
                  scheduleState: buildInstigationState({
                    id: '1',
                    status: InstigationStatus.RUNNING,
                  }),
                  futureTicks: buildDryRunInstigationTicks({
                    results: [
                      buildDryRunInstigationTick({
                        timestamp: tickTimestamp,
                      }),
                    ],
                  }),
                }),
              ],
            }),
          ],
        }),
      }),
    ],
  }),
});

const mockFutureTicks = (start: number, end: number) =>
  buildQueryMock({
    query: FUTURE_TICKS_QUERY,
    variables: {tickCursor: start, ticksUntil: end},
    data: buildFutureTicksData(1624410000),
  });

function buildMocks(runsFilter?: RunsFilter) {
  const start = 0;
  const initialRange = [start, start + ONE_HOUR_S * 3] as const;
  const buckets = getHourlyBuckets(initialRange[0], initialRange[1]);
  expect(buckets).toHaveLength(3);

  const mocks: MockedResponse[] = buckets.map((bucket, index) => {
    const [start, end] = bucket;
    const updatedBefore = end;
    const updatedAfter = start;
    return mockCompletedRuns(
      {
        completedFilter: {
          statuses: ['FAILURE', 'SUCCESS', 'CANCELED'],
          updatedBefore,
          updatedAfter,
          ...runsFilter,
        },
        cursor: undefined,
        limit: 500,
      },
      {
        data: {
          completed: buildRuns({
            results: [
              buildRun({
                id: `1-${index}`,
                pipelineName: `pipeline${index}`,
                repositoryOrigin: buildRepositoryOrigin({
                  id: `1-${index}`,
                  repositoryName: 'repo1',
                  repositoryLocationName: 'repo1',
                }),
                startTime: updatedAfter,
                endTime: updatedBefore,
                status: RunStatus.SUCCESS,
                externalJobSource: null,
              }),
            ],
          }),
        },
      },
    );
  });

  mocks.push(mockOngoingRuns({runsFilter}), mockFutureTicks(initialRange[0], initialRange[1]));

  return {mocks, buckets, initialRange};
}

const contextWithCacheId: AppContextValue = {
  localCacheIdPrefix: 'test',
  basePath: '',
  rootServerURI: '',
  telemetryEnabled: false,
};

describe('useRunsForTimeline', () => {
  it('fetches and processes run data correctly', async () => {
    const {mocks, buckets, initialRange} = buildMocks();
    const wrapper = ({children}: {children: ReactNode}) => (
      <MockedProvider mocks={mocks} addTypename={false}>
        {children}
      </MockedProvider>
    );

    const {result} = renderHook(
      () => useRunsForTimeline({rangeMs: [initialRange[0] * 1000, initialRange[1] * 1000]}),
      {wrapper},
    );

    // Initial state
    expect(result.current.jobs).toEqual([]);
    expect(result.current.loading).toBe(true);

    await waitFor(() => {
      // Add 1 for the ongoing run
      expect(result.current.jobs).toHaveLength(buckets.length + 1);
    });

    const pipeline0 = result.current.jobs.find((job) => job.name === 'pipeline0');

    expect(pipeline0).toEqual({
      key: 'pipeline0-repo1@repo1',
      name: 'pipeline0',
      type: 'job',
      repoAddress: {name: 'repo1', location: 'repo1'},
      path: '/locations/repo1@repo1/jobs/pipeline0',
      runs: [
        {
          id: `1-0`,
          status: RunStatus.SUCCESS,
          // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
          startTime: buckets[0]![0] * 1000,
          // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
          endTime: buckets[0]![1] * 1000,
          automation: null,
          externalJobSource: null,
          isRetry: false,
        },
      ],
    });
  });

  describe('future ticks', () => {
    type TimelineProps = {rangeMs: readonly [number, number]; showTicks?: boolean};

    const SECOND_MS = 1000;
    const MINUTE_MS = 60 * SECOND_MS;
    const HOUR_MS = 60 * MINUTE_MS;
    // Just after a five minute mark, so ~4 minutes pass before the fetched window moves.
    const START_MS = 1000 * HOUR_MS + 10 * SECOND_MS;

    beforeEach(() => {
      jest.useFakeTimers({now: START_MS});
    });

    afterEach(() => {
      jest.useRealTimers();
    });

    // Mirrors useTimelineRange: the hour window plus an hour of lookahead, shifted by paging.
    const timelineRange = ({windowHours = 12, offsetMs = 0} = {}) =>
      [Date.now() - windowHours * HOUR_MS + offsetMs, Date.now() + HOUR_MS + offsetMs] as const;

    const setup = async ({
      showTicks,
      rangeMs = timelineRange(),
      delayMs = () => 300,
      fails = () => false,
    }: {
      showTicks?: boolean;
      rangeMs?: readonly [number, number];
      // Called with the 1-based number of the ticks request.
      delayMs?: (request: number) => number;
      fails?: (request: number) => boolean;
    } = {}) => {
      const requests: {cursorMs: number; untilMs: number}[] = [];

      const respondToTicks = (variables: FutureTicksQueryVariables) => {
        const cursor = variables.tickCursor ?? 0;
        const until = variables.ticksUntil ?? 0;
        requests.push({cursorMs: cursor * 1000, untilMs: until * 1000});
        const response = fails(requests.length)
          ? {errors: [new GraphQLError('Timed out')]}
          : // The last tick of the requested window.
            {data: buildFutureTicksData(until - 10 * 60)};
        return {response, delay: delayMs(requests.length)};
      };

      const respondTo = (operationName: string, variables: FutureTicksQueryVariables) => {
        if (operationName === 'FutureTicksQuery') {
          return respondToTicks(variables);
        }
        if (operationName === 'OngoingRunTimelineQuery') {
          return {response: {data: {ongoing: buildRuns({results: []})}}, delay: 50};
        }
        return {response: {data: {completed: buildRuns({results: []})}}, delay: 50};
      };

      const link = new ApolloLink(
        ({operationName, variables}) =>
          new Observable((observer) => {
            const {response, delay} = respondTo(operationName, variables);
            const timeout = setTimeout(() => {
              observer.next(response);
              observer.complete();
            }, delay);
            return () => clearTimeout(timeout);
          }),
      );
      const client = new ApolloClient({link, cache: new InMemoryCache({addTypename: false})});

      const wrapper = ({children}: {children?: ReactNode} & TimelineProps) => (
        <ApolloProvider client={client}>{children}</ApolloProvider>
      );
      const initialProps: TimelineProps = {rangeMs, showTicks};
      const {result, rerender} = renderHook((props: TimelineProps) => useRunsForTimeline(props), {
        wrapper,
        initialProps,
      });

      const hasScheduledTick = () =>
        result.current.jobs.some((job) => job.runs.some((run) => run.status === 'SCHEDULED'));

      const wait = (ms: number) =>
        act(async () => {
          await jest.advanceTimersByTimeAsync(ms);
        });

      const update = async (props: TimelineProps) => {
        rerender(props);
        await wait(2 * SECOND_MS);
      };

      // Let time pass, with the range sliding forward as it does on the overview timeline.
      const slide = async (ms: number, onStep?: () => void) => {
        const endMs = Date.now() + ms;
        while (Date.now() < endMs) {
          await wait(Math.min(31 * SECOND_MS, endMs - Date.now()));
          rerender({rangeMs: timelineRange(), showTicks});
          onStep?.();
        }
        await wait(0);
      };

      // What the refresh button on the timeline's countdown does.
      const refetch = () =>
        act(async () => {
          const refetched = result.current.refreshState.refetch();
          await jest.advanceTimersByTimeAsync(2 * SECOND_MS);
          await refetched;
        });

      await wait(2 * SECOND_MS);
      return {requests, hasScheduledTick, wait, update, slide, refetch};
    };

    it('fetches ticks from now through the range end, and shows them', async () => {
      const {requests, hasScheduledTick} = await setup();
      expect(requests).toHaveLength(1);
      // The range starts 12h ago, but ticks before now are never shown.
      expect(requests[0]?.cursorMs).toBe(START_MS);
      expect(requests[0]?.untilMs).toBeGreaterThanOrEqual(START_MS + HOUR_MS);
      expect(hasScheduledTick()).toBe(true);
    });

    it('does not fetch ticks when showTicks is false', async () => {
      const {requests, slide, refetch} = await setup({showTicks: false});
      await slide(3 * MINUTE_MS);
      await refetch();
      expect(requests).toHaveLength(0);
    });

    it('refetches ticks when the timeline is refreshed manually', async () => {
      const {requests, wait, refetch} = await setup();
      await wait(10 * SECOND_MS);
      expect(requests).toHaveLength(1);
      await refetch();
      expect(requests).toHaveLength(2);
    });

    it('hides ticks when showTicks is turned off', async () => {
      const {hasScheduledTick, update} = await setup();
      expect(hasScheduledTick()).toBe(true);
      await update({rangeMs: timelineRange(), showTicks: false});
      expect(hasScheduledTick()).toBe(false);
    });

    it('does not fetch ticks when the range ends in the past', async () => {
      const {requests, wait, refetch} = await setup({
        rangeMs: [START_MS - 2 * HOUR_MS, START_MS - HOUR_MS],
      });
      await wait(3 * MINUTE_MS);
      await refetch();
      expect(requests).toHaveLength(0);
    });

    it('fetches about once a minute while the range slides forward with now', async () => {
      const {requests, hasScheduledTick, slide} = await setup();
      let missing = 0;
      await slide(10 * MINUTE_MS, () => {
        missing += hasScheduledTick() ? 0 : 1;
      });
      // Once a minute, plus one each time the fetched window moves (every five minutes).
      expect(requests.length).toBeGreaterThanOrEqual(10);
      expect(requests.length).toBeLessThanOrEqual(12);
      expect(missing).toBe(0);
    });

    it('always requests ticks through the end of the sliding range', async () => {
      const {requests, slide} = await setup();
      await slide(10 * MINUTE_MS, () => {
        expect(requests[requests.length - 1]?.untilMs).toBeGreaterThanOrEqual(timelineRange()[1]);
      });
    });

    it('does not refetch when the window size changes', async () => {
      const {requests, update} = await setup();
      await update({rangeMs: timelineRange({windowHours: 24})});
      await update({rangeMs: timelineRange({windowHours: 1})});
      expect(requests).toHaveLength(1);
    });

    it('refetches right away when paging later or back to now, but not when paging earlier', async () => {
      const {requests, hasScheduledTick, update} = await setup();

      const later = timelineRange({offsetMs: 24 * HOUR_MS});
      await update({rangeMs: later});
      expect(requests).toHaveLength(2);
      // Starts at the paged range, not at now, so the server skips the ticks in between.
      expect(requests[1]?.cursorMs).toBeLessThanOrEqual(later[0]);
      expect(requests[1]?.cursorMs).toBeGreaterThan(later[0] - 5 * MINUTE_MS);
      expect(requests[1]?.untilMs).toBeGreaterThanOrEqual(later[1]);
      expect(hasScheduledTick()).toBe(true);

      await update({rangeMs: timelineRange({offsetMs: -12 * HOUR_MS})});
      expect(requests).toHaveLength(2);
      expect(hasScheduledTick()).toBe(false);

      await update({rangeMs: timelineRange()});
      expect(requests).toHaveLength(3);
      expect(hasScheduledTick()).toBe(true);
    });

    it('waits for a slow fetch instead of superseding it', async () => {
      const {requests, hasScheduledTick, slide} = await setup({delayMs: () => 90 * SECOND_MS});
      await slide(80 * SECOND_MS);
      expect(requests).toHaveLength(1);
      expect(hasScheduledTick()).toBe(false);

      await slide(15 * SECOND_MS);
      expect(requests).toHaveLength(1);
      expect(hasScheduledTick()).toBe(true);
    });

    it('ignores a slow response that arrives after a newer one', async () => {
      const {requests, hasScheduledTick, update, wait} = await setup({
        delayMs: (request) => (request === 1 ? 20 * SECOND_MS : 300),
      });
      await update({rangeMs: timelineRange({offsetMs: 24 * HOUR_MS})});
      expect(requests).toHaveLength(2);
      expect(hasScheduledTick()).toBe(true);

      // The first response's ticks are all before the range that is now shown.
      await wait(25 * SECOND_MS);
      expect(requests).toHaveLength(2);
      expect(hasScheduledTick()).toBe(true);
    });

    it('retries a failed fetch at the next refresh', async () => {
      const {requests, hasScheduledTick, slide} = await setup({fails: (request) => request === 1});
      expect(hasScheduledTick()).toBe(false);

      await slide(40 * SECOND_MS);
      expect(requests).toHaveLength(1);

      await slide(30 * SECOND_MS);
      expect(requests).toHaveLength(2);
      expect(hasScheduledTick()).toBe(true);
    });

    it('keeps showing the previous ticks when a refetch fails', async () => {
      const {requests, hasScheduledTick, slide} = await setup({fails: (request) => request === 2});
      await slide(70 * SECOND_MS);
      expect(requests).toHaveLength(2);
      expect(hasScheduledTick()).toBe(true);
    });
  });

  it('requests only missing intervals considering hourly buckets', async () => {
    const start = 0;
    const initialInterval = [start, start + ONE_HOUR_S] as const; // Initial interval to populate the cache
    const extendedInterval = [start, start + ONE_HOUR_S * 3] as const; // Extended interval to test missing segment request

    let interval: readonly [number, number] = initialInterval;

    const initialBuckets = getHourlyBuckets(initialInterval[0], initialInterval[1]);
    const extendedBuckets = getHourlyBuckets(extendedInterval[0], extendedInterval[1]); // Remove the first bucket since it was already fetched.

    expect(initialBuckets).toHaveLength(1);
    expect(extendedBuckets).toHaveLength(3);

    const initialCompletedRunsVariables = initialBuckets.map((bucket) => ({
      completedFilter: {
        statuses: ['FAILURE', 'SUCCESS', 'CANCELED'],
        updatedBefore: bucket[1],
        updatedAfter: bucket[0],
      },
      cursor: undefined,
      limit: 500,
    }));

    const extendedCompletedRunsVariables = extendedBuckets.map((bucket) => ({
      completedFilter: {
        statuses: ['FAILURE', 'SUCCESS', 'CANCELED'],
        updatedBefore: bucket[1],
        updatedAfter: bucket[0],
      },
      cursor: undefined,
      limit: 500,
    }));

    const initialCompletedRunsResult = {
      data: {
        completed: buildRuns({
          results: [
            buildRun({
              id: '1',
              pipelineName: 'pipeline1',
              repositoryOrigin: buildRepositoryOrigin({
                id: '1',
                repositoryName: 'repo1',
                repositoryLocationName: 'repo1',
              }),
              startTime: initialInterval[0],
              endTime: initialInterval[1],
              updateTime: initialInterval[1],
              status: RunStatus.SUCCESS,
              externalJobSource: null,
            }),
          ],
        }),
      },
    };

    const extendedCompletedRunsResult = {
      data: {
        completed: buildRuns({
          results: [
            buildRun({
              id: '2',
              pipelineName: 'pipeline2',
              repositoryOrigin: buildRepositoryOrigin({
                id: '2',
                repositoryName: 'repo2',
                repositoryLocationName: 'location2',
              }),
              startTime: extendedInterval[0],
              endTime: extendedInterval[1],
              updateTime: extendedInterval[1],
              status: RunStatus.SUCCESS,
              externalJobSource: null,
            }),
          ],
        }),
      },
    };

    const initialMocks = initialCompletedRunsVariables.map((variables) =>
      mockCompletedRuns(variables, initialCompletedRunsResult),
    );

    const extendedMocks = extendedCompletedRunsVariables.map((variables) =>
      mockCompletedRuns(variables, extendedCompletedRunsResult),
    );
    const extendedMockResultFns = extendedMocks.map((mock) => getMockResultFn(mock));

    const mocks = [
      ...initialMocks,
      ...extendedMocks,
      mockOngoingRuns(),
      mockFutureTicks(initialInterval[0], initialInterval[1]),
      mockFutureTicks(extendedInterval[0], extendedInterval[1]),
    ];

    const wrapper = ({children}: {children?: ReactNode}) => (
      <MockedProvider mocks={mocks} addTypename={false}>
        {children}
      </MockedProvider>
    );

    // Render hook with initial interval to populate the cache
    const {result, rerender} = renderHook(
      () => useRunsForTimeline({rangeMs: [interval[0] * 1000, interval[1] * 1000]}),
      {wrapper},
    );

    // Initial state
    expect(result.current.jobs).toEqual([]);
    expect(result.current.loading).toBe(true);

    // Wait for the hook to update with initial interval data
    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    // Verify the initial data
    expect(result.current.jobs).toHaveLength(2);
    expect(result.current.loading).toBe(false);
    // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
    expect(result.current.jobs[0]!.runs).toHaveLength(1);

    // Rerender hook with extended interval
    interval = extendedInterval;
    rerender();

    // Wait for the hook to update with extended interval data
    await waitFor(() => {
      // This bucket was not called because it was already fettched;
      expect(extendedMockResultFns[0]).not.toHaveBeenCalled();
      extendedMockResultFns.slice(1).forEach((mock) => {
        expect(mock).toHaveBeenCalled();
      });
    });
  });

  it('paginates a bucket correctly', async () => {
    const start = 0;
    const interval = [start, start + ONE_HOUR_S] as const;
    const buckets = getHourlyBuckets(interval[0], interval[1]);
    expect(buckets).toHaveLength(1);

    // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
    const bucket = buckets[0]!;
    const updatedBefore = bucket[1];
    const updatedAfter = bucket[0];

    const mockPaginatedRuns = ({
      cursor,
      result,
    }: {
      cursor?: string | undefined;
      result: Record<string, unknown>;
    }) => ({
      request: {
        query: COMPLETED_RUN_TIMELINE_QUERY,
        variables: {
          completedFilter: {
            statuses: ['FAILURE', 'SUCCESS', 'CANCELED'],
            updatedBefore,
            updatedAfter,
          },
          cursor,
          limit: 1,
        },
      },
      result,
    });

    const firstPageResult = {
      data: {
        completed: buildRuns({
          results: [
            buildRun({
              id: '1-1',
              pipelineName: 'pipeline1',
              repositoryOrigin: buildRepositoryOrigin({
                id: '1-1',
                repositoryName: 'repo1',
                repositoryLocationName: 'repo1',
              }),
              startTime: updatedAfter,
              endTime: updatedBefore,
              updateTime: updatedBefore,
              status: RunStatus.SUCCESS,
              externalJobSource: null,
            }),
          ],
        }),
      },
    };

    const secondPageResult = {
      data: {
        completed: buildRuns({
          results: [
            buildRun({
              id: '1-2',
              pipelineName: 'pipeline1',
              repositoryOrigin: buildRepositoryOrigin({
                id: '1-1',
                repositoryName: 'repo1',
                repositoryLocationName: 'repo1',
              }),
              startTime: updatedAfter,
              endTime: updatedBefore,
              updateTime: updatedBefore,
              status: RunStatus.SUCCESS,
              externalJobSource: null,
            }),
          ],
        }),
      },
    };

    const thirdPageResult = {
      data: {
        completed: buildRuns({
          results: [],
        }),
      },
    };

    const mocks = [
      mockPaginatedRuns({result: firstPageResult}),
      mockPaginatedRuns({cursor: '1-1', result: secondPageResult}),
      mockPaginatedRuns({cursor: '1-2', result: thirdPageResult}),
      mockOngoingRuns({limit: 1}),
      mockOngoingRuns({limit: 1, results: [], cursor: '2'}),
    ];

    const mockCbs = mocks.map(getMockResultFn);

    const wrapper = ({children}: {children: ReactNode}) => (
      <MockedProvider mocks={mocks} addTypename={false}>
        {children}
      </MockedProvider>
    );

    const {result} = renderHook(
      () => useRunsForTimeline({rangeMs: [interval[0] * 1000, interval[1] * 1000], batchLimit: 1}),
      {wrapper},
    );

    // Initial state
    expect(result.current.jobs).toEqual([]);
    expect(result.current.loading).toBe(true);

    await waitFor(() => {
      expect(result.current.jobs).toHaveLength(2);
    });

    // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
    expect(result.current.jobs[0]!.runs).toHaveLength(2);

    // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
    expect(result.current.jobs[0]!.runs[0]).toEqual({
      id: '1-1',
      status: 'SUCCESS',
      // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
      startTime: buckets[0]![0] * 1000,
      // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
      endTime: buckets[0]![1] * 1000,
      automation: null,
      externalJobSource: null,
      isRetry: false,
    });

    // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
    expect(result.current.jobs[0]!.runs[1]).toEqual({
      id: '1-2',
      status: 'SUCCESS',
      // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
      startTime: buckets[0]![0] * 1000,
      // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
      endTime: buckets[0]![1] * 1000,
      automation: null,
      externalJobSource: null,
      isRetry: false,
    });

    mockCbs.forEach((mockFn) => {
      expect(mockFn).toHaveBeenCalled();
    });
  });

  it('uses cached data from indexedb and only requests missing interval and combines the cached data with the fetched data', async () => {
    const sixDaysAgo = Date.now() / 1000 - 6 * 24 * 60 * 60;
    const start = Math.floor(sixDaysAgo / ONE_HOUR_S) * ONE_HOUR_S;
    const initialRange = [start, start + ONE_HOUR_S] as const;
    const buckets = getHourlyBuckets(initialRange[0], initialRange[1]);
    expect(buckets).toHaveLength(1);

    const cachedRange = [start, start + ONE_HOUR_S / 2] as const;

    const mocks: MockedResponse[] = [
      mockCompletedRuns(
        {
          completedFilter: {
            statuses: ['FAILURE', 'SUCCESS', 'CANCELED'],
            // We only fetch the range missing from the cache
            updatedBefore: initialRange[1],
            updatedAfter: cachedRange[1],
          },
          cursor: undefined,
          limit: 500,
        },
        {
          data: {
            completed: buildRuns({
              results: [
                buildRun({
                  id: `1-0`,
                  pipelineName: `pipeline0`,
                  repositoryOrigin: buildRepositoryOrigin({
                    id: `1-0`,
                    repositoryName: 'repo1',
                    repositoryLocationName: 'repo1',
                  }),
                  startTime: initialRange[0],
                  endTime: initialRange[1],
                  updateTime: initialRange[1],
                  status: RunStatus.SUCCESS,
                  externalJobSource: null,
                }),
              ],
            }),
          },
        },
      ),
    ];

    mocks.push(mockOngoingRuns({results: []}), mockFutureTicks(initialRange[0], initialRange[1]));

    const wrapper = ({children}: {children: ReactNode}) => (
      <AppContext.Provider value={contextWithCacheId}>
        <MockedProvider mocks={mocks} addTypename={false}>
          {children}
        </MockedProvider>
      </AppContext.Provider>
    );

    mockedCache.has.mockResolvedValue(true);

    const startHour = Math.floor(start / ONE_HOUR_S);
    mockedCache.get.mockResolvedValue({
      value: {
        version: CompletedRunTimelineQueryVersion,
        cache: new Map([
          [
            startHour,
            [
              {
                start: cachedRange[0],
                end: cachedRange[1],
                data: [
                  buildRun({
                    id: 'cached-run',
                    pipelineName: 'pipeline0',
                    repositoryOrigin: buildRepositoryOrigin({
                      id: '1-1',
                      repositoryName: 'repo1',
                      repositoryLocationName: 'repo1',
                    }),
                    startTime: initialRange[0],
                    endTime: initialRange[1],
                    updateTime: initialRange[1],
                    status: RunStatus.SUCCESS,
                    externalJobSource: null,
                  }),
                ],
              },
            ],
          ],
        ]),
      },
    });

    const {result} = renderHook(
      () => useRunsForTimeline({rangeMs: [initialRange[0] * 1000, initialRange[1] * 1000]}),
      {
        wrapper,
      },
    );

    // Initial state
    expect(result.current.jobs).toEqual([]);
    expect(result.current.loading).toBe(true);

    await waitFor(() => {
      expect(result.current.jobs).toHaveLength(1);
    });

    expect(result.current.jobs.find((job) => job.name === 'pipeline0')).toEqual({
      key: 'pipeline0-repo1@repo1',
      name: 'pipeline0',
      type: 'job',
      repoAddress: {name: 'repo1', location: 'repo1'},
      path: '/locations/repo1@repo1/jobs/pipeline0',
      runs: [
        {
          endTime: initialRange[1] * 1000,
          id: 'cached-run',
          startTime: initialRange[0] * 1000,
          status: RunStatus.SUCCESS,
          automation: null,
          externalJobSource: null,
          isRetry: false,
        },
        {
          endTime: initialRange[1] * 1000,
          id: '1-0',
          startTime: initialRange[0] * 1000,
          status: RunStatus.SUCCESS,
          automation: null,
          externalJobSource: null,
          isRetry: false,
        },
      ],
    });
  });

  it('uses the main cache when no filters are provided', async () => {
    const {mocks, initialRange} = buildMocks();

    const wrapper = ({children}: {children: ReactNode}) => (
      <AppContext.Provider value={contextWithCacheId}>
        <MockedProvider mocks={mocks} addTypename={false}>
          {children}
        </MockedProvider>
      </AppContext.Provider>
    );

    renderHook(
      () => useRunsForTimeline({rangeMs: [initialRange[0] * 1000, initialRange[1] * 1000]}),
      {wrapper},
    );

    await waitFor(() => {
      expect(mockedCache.constructorArgs).toEqual([
        {dbName: 'HourlyDataCache:test-useRunsForTimeline', maxCount: 1},
      ]);
      expect(mockedCache.set).toHaveBeenCalled();
    });
  });

  it('uses the filtered cache when filters are provided', async () => {
    const {mocks, initialRange} = buildMocks({
      tags: [{key: 'dagster/backfill_id', value: '1234'}],
    });

    const wrapper = ({children}: {children: ReactNode}) => (
      <AppContext.Provider value={contextWithCacheId}>
        <MockedProvider mocks={mocks} addTypename={false}>
          {children}
        </MockedProvider>
      </AppContext.Provider>
    );

    const props = {
      rangeMs: [initialRange[0] * 1000, initialRange[1] * 1000] as [number, number],
      filter: {tags: [{key: 'dagster/backfill_id', value: '1234'}]},
    };
    renderHook(() => useRunsForTimeline(props), {wrapper});

    await waitFor(() => {
      expect(mockedCache.constructorArgs).toEqual([
        {dbName: 'HourlyDataCache:test-useRunsForTimeline-filtered', maxCount: 3},
      ]);
      expect(mockedCache.set).toHaveBeenCalled();
    });
  });

  it('does not commit data to the cache if a paginated bucket is not fully fetched', async () => {
    const start = 0;
    const interval = [start, start + ONE_HOUR_S] as const;
    const buckets = getHourlyBuckets(interval[0], interval[1]);
    expect(buckets).toHaveLength(1);

    // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
    const bucket = buckets[0]!;
    const updatedBefore = bucket[1];
    const updatedAfter = bucket[0];

    const mockPaginatedRuns = ({
      cursor,
      result,
    }: {
      cursor?: string | undefined;
      result: Record<string, unknown>;
    }) => ({
      request: {
        query: COMPLETED_RUN_TIMELINE_QUERY,
        variables: {
          completedFilter: {
            statuses: ['FAILURE', 'SUCCESS', 'CANCELED'],
            updatedBefore,
            updatedAfter,
          },
          cursor,
          limit: 1,
        },
      },
      result,
    });

    const firstPageResult = {
      data: {
        completed: buildRuns({
          results: [
            buildRun({
              id: '1-1',
              pipelineName: 'pipeline1',
              repositoryOrigin: buildRepositoryOrigin({
                id: '1-1',
                repositoryName: 'repo1',
                repositoryLocationName: 'repo1',
              }),
              startTime: updatedAfter,
              endTime: updatedBefore,
              updateTime: updatedBefore,
              status: RunStatus.SUCCESS,
              externalJobSource: null,
            }),
          ],
        }),
      },
    };

    // Throw an error when fetching the second page
    const secondPageResult = {
      data: {
        completed: buildPythonError(),
      },
    };

    const mocks = [
      mockPaginatedRuns({result: firstPageResult}),
      mockPaginatedRuns({cursor: '1-1', result: secondPageResult}),
    ];

    const wrapper = ({children}: {children: ReactNode}) => (
      <AppContext.Provider value={contextWithCacheId}>
        <MockedProvider mocks={mocks} addTypename={false}>
          {children}
        </MockedProvider>
      </AppContext.Provider>
    );

    const {result} = renderHook(
      () => useRunsForTimeline({rangeMs: [interval[0] * 1000, interval[1] * 1000], batchLimit: 1}),
      {wrapper},
    );

    // Initial state
    expect(result.current.jobs).toEqual([]);
    expect(result.current.loading).toBe(true);

    await waitFor(() => {
      expect(result.current.jobs).toHaveLength(0);
    });

    expect(mockedCache.set).not.toHaveBeenCalled();
  });
});
