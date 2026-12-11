import {Colors} from '@dagster-io/ui-components';

import {RunStatus} from '../../graphql/types';
import {mergeStatusToBackground} from '../mergeStatusToBackground';

describe('mergeStatusToBackground', () => {
  const failedA = {
    id: 'failed-a',
    status: RunStatus.FAILURE,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const failedB = {
    id: 'failed-b',
    status: RunStatus.FAILURE,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const canceledA = {
    id: 'canceled-a',
    status: RunStatus.CANCELED,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const canceledB = {
    id: 'canceled-b',
    status: RunStatus.CANCELED,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const succeededA = {
    id: 'succeeded-a',
    status: RunStatus.SUCCESS,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const succeededB = {
    id: 'succeeded-b',
    status: RunStatus.SUCCESS,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const inProgressA = {
    id: 'inProgress-a',
    status: RunStatus.STARTED,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const inProgressB = {
    id: 'inProgress-b',
    status: RunStatus.STARTED,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const queuedA = {
    id: 'queued-a',
    status: RunStatus.QUEUED,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const queuedB = {
    id: 'queued-b',
    status: RunStatus.QUEUED,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const scheduledA = {
    id: 'scheduled-a',
    status: 'SCHEDULED' as const,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };
  const scheduledB = {
    id: 'scheduled-b',
    status: 'SCHEDULED' as const,
    startTime: 10,
    endTime: 50,
    automation: null,
    externalJobSource: null,
  };

  it('uses a single color if all runs are the same status', () => {
    expect(mergeStatusToBackground([failedA, failedB])).toBe(Colors.accentRed());
    expect(mergeStatusToBackground([succeededA, succeededB])).toBe(Colors.accentGreen());
    expect(mergeStatusToBackground([inProgressA, inProgressB])).toBe(Colors.accentBlue());
    expect(mergeStatusToBackground([queuedA, queuedB])).toBe(Colors.backgroundDisabled());
    expect(mergeStatusToBackground([scheduledA, scheduledB])).toBe(Colors.backgroundDisabled());
    // Canceled runs are not failures: they get their own (gray) segment.
    expect(mergeStatusToBackground([canceledA, canceledB])).toBe(Colors.accentGray());
  });

  it('counts canceled runs separately from failed runs', () => {
    const mixed = mergeStatusToBackground([succeededA, failedA, canceledA]);
    expect(mixed).toBe(
      `linear-gradient(to right, ${Colors.accentRed()} 33.3%, ${Colors.accentGray()} 33.3% 66.7%, ${Colors.accentGreen()} 66.7%)`,
    );
  });

  it('splits the background if there are two statuses, in order', () => {
    const failedSucceeded = mergeStatusToBackground([failedA, succeededA]);
    expect(failedSucceeded).toBe(
      `linear-gradient(to right, ${Colors.accentRed()} 50.0%, ${Colors.accentGreen()} 50.0%)`,
    );
    const succeededFailed = mergeStatusToBackground([succeededA, failedA]);
    expect(succeededFailed).toBe(
      `linear-gradient(to right, ${Colors.accentRed()} 50.0%, ${Colors.accentGreen()} 50.0%)`,
    );
    const succeededInProgress = mergeStatusToBackground([succeededA, inProgressA]);
    expect(succeededInProgress).toBe(
      `linear-gradient(to right, ${Colors.accentGreen()} 50.0%, ${Colors.accentBlue()} 50.0%)`,
    );

    // More than two runs
    const failFailSuccess = mergeStatusToBackground([failedA, failedB, succeededA]);
    expect(failFailSuccess).toBe(
      `linear-gradient(to right, ${Colors.accentRed()} 66.7%, ${Colors.accentGreen()} 66.7%)`,
    );
  });

  it('splits the background if there are 3+ statuses, in order', () => {
    const succeedFailInProgress = mergeStatusToBackground([succeededA, failedA, inProgressA]);
    expect(succeedFailInProgress).toBe(
      `linear-gradient(to right, ${Colors.accentRed()} 33.3%, ${Colors.accentGreen()} 33.3% 66.7%, ${Colors.accentBlue()} 66.7%)`,
    );

    const succeed2xFailInProgress = mergeStatusToBackground([
      succeededA,
      succeededB,
      failedA,
      inProgressA,
    ]);
    expect(succeed2xFailInProgress).toBe(
      `linear-gradient(to right, ${Colors.accentRed()} 25.0%, ${Colors.accentGreen()} 25.0% 75.0%, ${Colors.accentBlue()} 75.0%)`,
    );

    const allOfTheAbove = mergeStatusToBackground([
      succeededA,
      failedA,
      inProgressA,
      queuedA,
      scheduledA,
    ]);
    expect(allOfTheAbove).toBe(
      `linear-gradient(to right, ${Colors.accentRed()} 20.0%, ${Colors.accentGreen()} 20.0% 40.0%, ${Colors.accentBlue()} 40.0% 60.0%, ${Colors.backgroundDisabled()} 60.0% 80.0%, ${Colors.backgroundDisabled()} 80.0%)`,
    );
  });
});
