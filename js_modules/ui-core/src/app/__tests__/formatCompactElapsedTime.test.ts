import {formatCompactElapsedTime} from '../time/formatCompactElapsedTime';

const SECOND = 1000;
const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

describe('formatCompactElapsedTime', () => {
  it.each([
    {ms: 0, short: '0 sec', narrow: '0s'},
    {ms: 14 * SECOND + 900, short: '14 sec', narrow: '14s'},
    {ms: 59 * SECOND + 999, short: '59 sec', narrow: '59s'},
    {ms: MINUTE, short: '1 min', narrow: '1m'},
    {ms: 2 * MINUTE + 59 * SECOND, short: '2 min', narrow: '2m'},
    {ms: HOUR, short: '1 hr', narrow: '1h'},
    {ms: 23 * HOUR + 59 * MINUTE, short: '23 hr', narrow: '23h'},
    {ms: DAY, short: '1 day', narrow: '1d'},
    {ms: 2 * DAY + 23 * HOUR, short: '2 days', narrow: '2d'},
  ])('formats $ms ms as $short or $narrow', ({ms, short, narrow}) => {
    expect(formatCompactElapsedTime(ms, 'short')).toBe(short);
    expect(formatCompactElapsedTime(ms, 'narrow')).toBe(narrow);
  });

  it('treats a negative duration as zero', () => {
    expect(formatCompactElapsedTime(-500, 'narrow')).toBe('0s');
  });
});
