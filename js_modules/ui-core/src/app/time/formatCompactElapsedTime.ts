import {DAY_MS, HOUR_MS, MINUTE_MS, SECOND_MS, unitToShortLabel} from '../../ui/formatDuration';

type ElapsedTimeUnit = 'second' | 'minute' | 'hour' | 'day';
type ElapsedTimeUnitDisplay = 'short' | 'narrow';

const NARROW_LABELS = {
  second: 's',
  minute: 'm',
  hour: 'h',
  day: 'd',
} as const satisfies Record<ElapsedTimeUnit, string>;

/** Returns the largest unit that fits in a non-negative elapsed time, its names and its length. */
export const getElapsedTimeUnit = (elapsedMs: number) => {
  if (elapsedMs < MINUTE_MS) {
    return {unit: 'second', pluralUnit: 'seconds', unitMs: SECOND_MS} as const;
  }
  if (elapsedMs < HOUR_MS) {
    return {unit: 'minute', pluralUnit: 'minutes', unitMs: MINUTE_MS} as const;
  }
  if (elapsedMs < DAY_MS) {
    return {unit: 'hour', pluralUnit: 'hours', unitMs: HOUR_MS} as const;
  }
  return {unit: 'day', pluralUnit: 'days', unitMs: DAY_MS} as const;
};

/**
 * Formats a duration in its largest whole unit, rounded down; negatives read as zero. For example:
 *   - Short: 14 sec, 2 min, 3 hr, 2 days
 *   - Narrow: 14s, 2m, 3h, 2d
 */
export const formatCompactElapsedTime = (ms: number, unitDisplay: ElapsedTimeUnitDisplay) => {
  const elapsedMs = Math.max(0, ms);
  const {unit, pluralUnit, unitMs} = getElapsedTimeUnit(elapsedMs);
  const count = Math.floor(elapsedMs / unitMs);
  if (unitDisplay === 'narrow') {
    return `${count}${NARROW_LABELS[unit]}`;
  }
  return `${count} ${unitToShortLabel[count === 1 ? unit : pluralUnit]}`;
};
