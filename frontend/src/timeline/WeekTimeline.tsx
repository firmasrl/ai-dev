import type { CSSProperties } from 'react';
import { Link } from 'react-router';

import type { IsoDate, Member, TimelineItem, Uuid } from '../api/types';
import { formatShortDay, weekDays } from '../lib/dates';
import { PRIVATE_ICON, STATUS } from './labels';
import { buildLanes, type PlacedItem } from './layout';

interface Props {
  from: IsoDate;
  today: IsoDate;
  members: Member[];
  items: TimelineItem[];
  meId: Uuid;
}

/**
 * W1: the shared week, one lane per member (FR-03). A home-made CSS grid, as
 * the build recommendation (§2) says: Gantt libraries fight the wireframe.
 *
 * Each bar shows its status as an icon and a bar style (solid, outlined,
 * dashed), and says it in words to screen readers and in its tooltip
 * ("Gym, done, Tue 8 Dec"), so colour is never the only signal (NFR-06).
 */
export function WeekTimeline({ from, today, members, items, meId }: Props) {
  const days = weekDays(from);
  const to = days[days.length - 1];
  const lanes = buildLanes(members, items, meId, from, to);

  return (
    <div className="timeline">
      <div className="timeline-head" aria-hidden="true">
        <span />
        {days.map((day) => {
          const [weekday, date] = formatShortDay(day).split(' ');
          return (
            <span key={day} className={day === today ? 'timeline-day is-today' : 'timeline-day'}>
              {weekday.charAt(0)} {date}
              {day === today && ' ▼'}
            </span>
          );
        })}
      </div>
      {lanes.map((lane) => (
        <section key={lane.member.id} className="lane" aria-labelledby={`lane-${lane.member.id}`}>
          <h3 id={`lane-${lane.member.id}`} className="lane-name">
            {lane.member.displayName}
            {lane.isMe && <span className="lane-you"> (you)</span>}
          </h3>
          {lane.items.length === 0 ? (
            <p className="lane-empty">Nothing planned this week</p>
          ) : (
            <ul className="lane-grid">
              {lane.items.map((placed) => (
                <li
                  key={placed.item.id}
                  style={{
                    gridColumn: `${placed.firstColumn + 1} / ${placed.lastColumn + 2}`,
                    gridRow: placed.row + 1,
                  }}
                >
                  <Bar placed={placed} />
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
      <p className="legend">
        <span>
          <span aria-hidden="true">{STATUS.COMPLETED.icon}</span> done (solid)
        </span>
        <span>
          <span aria-hidden="true">{STATUS.PLANNED.icon}</span> planned (outline)
        </span>
        <span>
          <span aria-hidden="true">{STATUS.MISSED.icon}</span> missed (dashed)
        </span>
        <span>
          <span aria-hidden="true">{PRIVATE_ICON}</span> private
        </span>
      </p>
    </div>
  );
}

function Bar({ placed }: { placed: PlacedItem }) {
  const { item } = placed;
  const status = STATUS[item.status];
  const hidden = item.title === null;
  const isPrivate = item.visibility === 'PRIVATE';
  const when =
    item.availableFrom === item.scheduledDate
      ? formatShortDay(item.scheduledDate)
      : `${formatShortDay(item.availableFrom)} to ${formatShortDay(item.scheduledDate)}`;
  const name = hidden ? 'Private goal' : item.title;
  const description = `${name}, ${status.label}, ${when}${isPrivate && !hidden ? ', private' : ''}`;

  const className = [
    'bar',
    `bar--${item.status.toLowerCase()}`,
    isPrivate ? 'bar--private' : '',
    placed.cutStart ? 'bar--cut-start' : '',
    placed.cutEnd ? 'bar--cut-end' : '',
  ]
    .filter(Boolean)
    .join(' ');

  // One text for screen readers, and the short visible text hidden from them.
  // (Browsers put spaces between flex items when they build a name, so the
  // visible title and a hidden ", done" next to it would read "Gym , done".)
  const content = (
    <>
      <span aria-hidden="true" className="bar-visible">
        <span className="bar-icon">{status.icon}</span>
        {isPrivate && <span className="bar-icon">{PRIVATE_ICON}</span>}
        <span className="bar-text">{hidden ? 'Private' : item.title}</span>
      </span>
      <span className="sr-only">{description}</span>
    </>
  );

  const style = { '--span': placed.lastColumn - placed.firstColumn + 1 } as CSSProperties;
  if (hidden) {
    // Someone else's private goal: no details to open (FR-09).
    return (
      <span className={className} title={description} style={style}>
        {content}
      </span>
    );
  }
  return (
    <Link to={`/occurrences/${item.id}`} className={className} title={description} style={style}>
      {content}
    </Link>
  );
}
