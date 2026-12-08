import { describe, expect, it } from 'vitest';

import type { TimelineItem } from '../api/types';
import { buildLanes, placeItems, todayItems } from './layout';

function item(fields: Partial<TimelineItem> & Pick<TimelineItem, 'id'>): TimelineItem {
  return {
    goalId: fields.id,
    memberId: 'me',
    title: fields.id,
    category: 'OTHER',
    visibility: 'TEAM',
    frequency: 'DAILY',
    availableFrom: '2026-12-07',
    scheduledDate: '2026-12-07',
    status: 'PLANNED',
    completedAt: null,
    proofLevel: null,
    ...fields,
  };
}

describe('timeline layout', () => {
  it('puts items that share a day on different rows, and reuses free rows', () => {
    const placed = placeItems(
      [
        item({ id: 'a', availableFrom: '2026-12-07', scheduledDate: '2026-12-09' }),
        item({ id: 'b', availableFrom: '2026-12-08', scheduledDate: '2026-12-08' }),
        item({ id: 'c', availableFrom: '2026-12-10', scheduledDate: '2026-12-10' }),
      ],
      '2026-12-07',
      '2026-12-13',
    );

    expect(placed.map((p) => [p.item.id, p.firstColumn, p.lastColumn, p.row])).toEqual([
      ['a', 0, 2, 0],
      ['b', 1, 1, 1],
      ['c', 3, 3, 0],
    ]);
  });

  it('cuts a bar at the edges of the shown week and marks it', () => {
    const [placed] = placeItems(
      [item({ id: 'long', availableFrom: '2026-12-01', scheduledDate: '2026-12-20' })],
      '2026-12-07',
      '2026-12-13',
    );

    expect(placed).toMatchObject({ firstColumn: 0, lastColumn: 6, cutStart: true, cutEnd: true });
  });

  it('puts the member using the app first, then the others A–Z, never by score', () => {
    const members = [
      { id: 's', displayName: 'Sam', role: 'MEMBER' as const },
      { id: 'me', displayName: 'Zoe', role: 'OWNER' as const },
      { id: 'j', displayName: 'Jo', role: 'MEMBER' as const },
    ];

    const lanes = buildLanes(members, [], 'me', '2026-12-07', '2026-12-13');

    expect(lanes.map((lane) => lane.member.displayName)).toEqual(['Zoe', 'Jo', 'Sam']);
  });

  it('lists a one-off goal under Today on every day from its start to its due date', () => {
    const once = item({
      id: 'once',
      frequency: 'ONCE',
      availableFrom: '2026-12-07',
      scheduledDate: '2026-12-12',
    });

    expect(todayItems([once], 'me', '2026-12-06')).toEqual([]);
    expect(todayItems([once], 'me', '2026-12-07')).toEqual([once]);
    expect(todayItems([once], 'me', '2026-12-12')).toEqual([once]);
    expect(todayItems([once], 'me', '2026-12-13')).toEqual([]);
    expect(todayItems([once], 'someone-else', '2026-12-10')).toEqual([]);
  });
});
