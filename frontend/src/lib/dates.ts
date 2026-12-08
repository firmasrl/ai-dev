/**
 * Day arithmetic on `YYYY-MM-DD` strings.
 *
 * The API speaks in days of the member's own time zone, so the app never turns
 * a day into a moment in time. All sums are done in UTC, where every day has
 * 24 hours, so a clock change (summer time) can never move a date.
 */
import type { IsoDate, IsoDateTime } from '../api/types';

const DAY_MS = 86_400_000;

function pad(value: number): string {
  return String(value).padStart(2, '0');
}

/** The local calendar day of a moment, as `YYYY-MM-DD`. */
export function toIsoDate(moment: Date): IsoDate {
  return `${moment.getFullYear()}-${pad(moment.getMonth() + 1)}-${pad(moment.getDate())}`;
}

/** Today on this phone, in its own time zone. */
export function todayIso(): IsoDate {
  return toIsoDate(new Date());
}

function utcOf(day: IsoDate): Date {
  const [year, month, date] = day.split('-').map(Number);
  return new Date(Date.UTC(year, month - 1, date));
}

function fromUtc(moment: Date): IsoDate {
  return moment.toISOString().slice(0, 10);
}

export function isIsoDate(value: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && fromUtc(utcOf(value)) === value;
}

export function addDays(day: IsoDate, count: number): IsoDate {
  return fromUtc(new Date(utcOf(day).getTime() + count * DAY_MS));
}

/** Whole days from `from` to `to` (negative when `to` is earlier). */
export function daysBetween(from: IsoDate, to: IsoDate): number {
  return Math.round((utcOf(to).getTime() - utcOf(from).getTime()) / DAY_MS);
}

/** 0 = Monday … 6 = Sunday (ISO order, as in the back end). */
export function weekdayIndex(day: IsoDate): number {
  return (utcOf(day).getUTCDay() + 6) % 7;
}

/** The Monday of the week that holds `day`. */
export function startOfWeek(day: IsoDate): IsoDate {
  return addDays(day, -weekdayIndex(day));
}

export function weekDays(monday: IsoDate): IsoDate[] {
  return Array.from({ length: 7 }, (_, index) => addDays(monday, index));
}

const shortDay = new Intl.DateTimeFormat('en-GB', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
});
const longDay = new Intl.DateTimeFormat('en-GB', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  timeZone: 'UTC',
});
const dayAndMonth = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
});
const clock = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' });

/** "Tue 8 Dec" */
export function formatShortDay(day: IsoDate): string {
  return shortDay.format(utcOf(day)).replace(',', '');
}

/** "Tuesday 8 December" */
export function formatLongDay(day: IsoDate): string {
  return longDay.format(utcOf(day)).replace(',', '');
}

/** "7 – 13 Dec", or "29 Dec – 4 Jan" across a month. */
export function formatRange(from: IsoDate, to: IsoDate): string {
  const [fromText, toText] = [dayAndMonth.format(utcOf(from)), dayAndMonth.format(utcOf(to))];
  const sameMonth = from.slice(0, 7) === to.slice(0, 7);
  return sameMonth ? `${fromText.split(' ')[0]} – ${toText}` : `${fromText} – ${toText}`;
}

/** "18:05" in this phone's time zone. */
export function formatClock(moment: IsoDateTime): string {
  return clock.format(new Date(moment));
}

/** "Tue 8 Dec, 18:05" in this phone's time zone. */
export function formatMoment(moment: IsoDateTime): string {
  return `${formatShortDay(toIsoDate(new Date(moment)))}, ${formatClock(moment)}`;
}
