/**
 * Places timeline items on rows inside a member's lane, like a Gantt chart:
 * items that share a day go on different rows, and the sessions of one goal
 * stay on the same row where they fit. Plain functions, unit-tested on their own.
 */
import type { IsoDate, Member, TimelineItem, Uuid } from '../api/types';
import { daysBetween } from '../lib/dates';

export interface PlacedItem {
  item: TimelineItem;
  /** 0-based first and last visible day (columns) in the shown range. */
  firstColumn: number;
  lastColumn: number;
  row: number;
  /** The item starts before, or ends after, the shown range. */
  cutStart: boolean;
  cutEnd: boolean;
}

export interface Lane {
  member: Member;
  isMe: boolean;
  rows: number;
  items: PlacedItem[];
}

export function placeItems(items: TimelineItem[], from: IsoDate, to: IsoDate): PlacedItem[] {
  const span = daysBetween(from, to);
  // Group by goal, keeping the goals in the order they first appear.
  const goalOrder: Uuid[] = [];
  for (const item of items) {
    if (!goalOrder.includes(item.goalId)) {
      goalOrder.push(item.goalId);
    }
  }
  const ordered = [...items].sort(
    (a, b) =>
      goalOrder.indexOf(a.goalId) - goalOrder.indexOf(b.goalId) ||
      a.availableFrom.localeCompare(b.availableFrom),
  );

  const rowEnds: number[] = []; // last used column of each row
  const placed: PlacedItem[] = [];
  for (const item of ordered) {
    const first = Math.max(0, daysBetween(from, item.availableFrom));
    const last = Math.min(span, daysBetween(from, item.scheduledDate));
    if (last < 0 || first > span) {
      continue;
    }
    let row = rowEnds.findIndex((end) => end < first);
    if (row === -1) {
      row = rowEnds.length;
      rowEnds.push(last);
    } else {
      rowEnds[row] = last;
    }
    placed.push({
      item,
      firstColumn: first,
      lastColumn: last,
      row,
      cutStart: item.availableFrom < from,
      cutEnd: item.scheduledDate > to,
    });
  }
  return placed;
}

/** One lane per member; the member using the app first, then A–Z (never ranked). */
export function buildLanes(
  members: Member[],
  items: TimelineItem[],
  meId: Uuid,
  from: IsoDate,
  to: IsoDate,
): Lane[] {
  const sorted = [...members].sort(
    (a, b) =>
      Number(b.id === meId) - Number(a.id === meId) || a.displayName.localeCompare(b.displayName),
  );
  return sorted.map((member) => {
    const placed = placeItems(
      items.filter((item) => item.memberId === member.id && item.status !== 'CANCELLED'),
      from,
      to,
    );
    const rows = placed.reduce((most, entry) => Math.max(most, entry.row + 1), 0);
    return { member, isMe: member.id === meId, rows, items: placed };
  });
}

/** The member's own goals that can be done today. */
export function todayItems(items: TimelineItem[], meId: Uuid, today: IsoDate): TimelineItem[] {
  return items
    .filter(
      (item) =>
        item.memberId === meId &&
        item.status !== 'CANCELLED' &&
        item.availableFrom <= today &&
        today <= item.scheduledDate,
    )
    .sort(
      (a, b) =>
        Number(a.status !== 'PLANNED') - Number(b.status !== 'PLANNED') ||
        a.scheduledDate.localeCompare(b.scheduledDate),
    );
}
