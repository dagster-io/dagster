import {formatCompactElapsedTime, getElapsedTimeUnit} from './formatCompactElapsedTime';
import {DAY_MS} from '../../ui/formatDuration';

// Past this many days a short date reads better than a day count.
const MAX_DAYS = 99;

type DateFormatOptions = {
  locale: string;
  timezone: string;
};

/**
 * Formats how long ago a timestamp was, falling back to a short date past 99 days. For example:
 *   - 5 sec ago, 12 min ago, 3 hr ago, 9 days ago
 *   - May 1, or May 1, 2025 in another year
 */
export const formatCompactTimeAgo = (
  nowMs: number,
  thenMs: number,
  {locale, timezone}: DateFormatOptions,
) => {
  const elapsedMs = Math.max(0, nowMs - thenMs);
  if (Math.floor(elapsedMs / DAY_MS) <= MAX_DAYS) {
    return `${formatCompactElapsedTime(elapsedMs, 'short')} ago`;
  }

  // Any fixed locale serves the comparison; the displayed date uses the caller's locale.
  const yearOf = (ms: number) =>
    new Date(ms).toLocaleDateString('en-US', {year: 'numeric', timeZone: timezone});

  return new Date(thenMs).toLocaleDateString(locale, {
    month: 'short',
    day: 'numeric',
    year: yearOf(thenMs) === yearOf(nowMs) ? undefined : 'numeric',
    timeZone: timezone,
  });
};

export const getNextCompactTimeAgoUpdateMs = (nowMs: number, thenMs: number) => {
  const elapsedMs = Math.max(0, nowMs - thenMs);
  const {unitMs} = getElapsedTimeUnit(elapsedMs);
  return unitMs - (elapsedMs % unitMs);
};
