import { Link } from 'react-router';

import type { IsoDate, TimelineItem, Uuid } from '../api/types';
import { formatClock, formatShortDay } from '../lib/dates';
import { CATEGORY, PRIVATE_ICON, STATUS } from './labels';
import { todayItems } from './layout';

interface Props {
  items: TimelineItem[];
  meId: Uuid;
  today: IsoDate;
  onDone: (item: TimelineItem, button: HTMLButtonElement) => void;
}

/** W1 "Today" list: one card per goal, with a Done button that opens the proof sheet (W2). */
export function TodayList({ items, meId, today, onDone }: Props) {
  const mine = todayItems(items, meId, today);
  if (mine.length === 0) {
    return <p className="empty">Nothing planned for today. Add a goal with “+ Goal”.</p>;
  }
  return (
    <ul className="today-list">
      {mine.map((item) => {
        const title = item.title ?? 'Private goal';
        const due =
          item.scheduledDate === today ? 'due today' : `due ${formatShortDay(item.scheduledDate)}`;
        const kind = item.frequency === 'ONCE' ? 'One-off' : CATEGORY[item.category ?? 'OTHER'];
        return (
          <li key={item.id} className="card today-card">
            <div className="today-text">
              <Link to={`/occurrences/${item.id}`} className="today-title">
                {item.visibility === 'PRIVATE' && <span aria-hidden="true">{PRIVATE_ICON} </span>}
                {title}
              </Link>
              <p className="small">
                {kind} · {due}
                {item.visibility === 'PRIVATE' && ' · private'}
              </p>
            </div>
            {item.status === 'PLANNED' ? (
              <button
                type="button"
                className="btn btn--primary btn--done"
                aria-label={`Done: ${title}`}
                onClick={(event) => onDone(item, event.currentTarget)}
              >
                Done
              </button>
            ) : (
              <p className={`today-status today-status--${item.status.toLowerCase()}`}>
                <span aria-hidden="true">{STATUS[item.status].icon} </span>
                {item.status === 'COMPLETED' && item.completedAt
                  ? `Done at ${formatClock(item.completedAt)}`
                  : STATUS[item.status].label}
              </p>
            )}
          </li>
        );
      })}
    </ul>
  );
}
