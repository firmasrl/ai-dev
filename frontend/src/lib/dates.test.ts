import { describe, expect, it } from 'vitest';

import { safeNext } from '../auth/session';
import {
  addDays,
  formatRange,
  formatShortDay,
  isIsoDate,
  startOfWeek,
  weekdayIndex,
} from './dates';
import { textLength } from './text';

describe('day arithmetic', () => {
  it('adds days across a month, a year and a summer-time change', () => {
    expect(addDays('2026-11-30', 1)).toBe('2026-12-01');
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01');
    expect(addDays('2027-03-28', 1)).toBe('2027-03-29'); // clocks change in Europe that night
  });

  it('starts the week on Monday', () => {
    expect(startOfWeek('2026-12-10')).toBe('2026-12-07');
    expect(startOfWeek('2026-12-13')).toBe('2026-12-07');
    expect(weekdayIndex('2026-12-13')).toBe(6);
  });

  it('rejects impossible dates', () => {
    expect(isIsoDate('2026-02-29')).toBe(false);
    expect(isIsoDate('2028-02-29')).toBe(true);
    expect(isIsoDate('10/12/2026')).toBe(false);
  });

  it('writes days the British way', () => {
    expect(formatShortDay('2026-12-10')).toBe('Thu 10 Dec');
    expect(formatRange('2026-12-07', '2026-12-13')).toBe('7 – 13 Dec');
    expect(formatRange('2026-11-30', '2026-12-06')).toBe('30 Nov – 6 Dec');
  });
});

describe('small helpers', () => {
  it('counts characters as Python does', () => {
    expect(textLength('💪')).toBe(1);
    expect('💪'.length).toBe(2);
  });

  it('only follows ?next= inside the app', () => {
    expect(safeNext('/join/abc')).toBe('/join/abc');
    expect(safeNext('//evil.example')).toBe('/');
    expect(safeNext('https://evil.example')).toBe('/');
    expect(safeNext(null)).toBe('/');
  });
});
