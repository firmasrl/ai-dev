import { useQuery } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router';

import { api } from '../api/endpoints';
import type { CompletionResult, Me, TeamRef, TimelineItem } from '../api/types';
import { ErrorState, LoadingState } from '../components/States';
import {
  addDays,
  formatRange,
  formatShortDay,
  isIsoDate,
  startOfWeek,
  todayIso,
} from '../lib/dates';
import { ProofSheet } from '../proof/ProofSheet';
import { TodayList } from '../timeline/TodayList';
import { WeekTimeline } from '../timeline/WeekTimeline';

/** While the app is open it asks again every 3 s (build recommendation §1, instead of SSE). */
const REFRESH_MS = 3_000;

interface Props {
  me: Me;
  team: TeamRef;
}

/**
 * W1, the home screen: the team's week (one lane per member) and the
 * member's Today list. Done opens the proof sheet (W2) over this screen.
 * Keys (Stage 1 §7.3): ← and → change the week, N starts a new goal.
 */
export function TimelinePage({ me, team }: Props) {
  const navigate = useNavigate();
  const location = useLocation();
  const [params, setParams] = useSearchParams();
  const today = todayIso();
  const thisWeek = startOfWeek(today);
  const weekParam = params.get('week');
  const from = weekParam && isIsoDate(weekParam) ? startOfWeek(weekParam) : thisWeek;
  const to = addDays(from, 6);

  const [sheetItem, setSheetItem] = useState<TimelineItem | null>(null);
  const [flash, setFlash] = useState<string | null>(
    (location.state as { flash?: string } | null)?.flash ?? null,
  );
  const openerRef = useRef<HTMLButtonElement | null>(null);
  const todayHeadingRef = useRef<HTMLHeadingElement>(null);

  const week = useQuery({
    queryKey: ['timeline', team.id, from, to],
    queryFn: () => api.timeline(team.id, from, to),
    refetchInterval: sheetItem ? false : REFRESH_MS,
  });
  const todayQuery = useQuery({
    queryKey: ['timeline', team.id, today, today],
    queryFn: () => api.timeline(team.id, today, today),
    refetchInterval: sheetItem ? false : REFRESH_MS,
  });

  function showWeek(monday: string) {
    setParams(monday === thisWeek ? {} : { week: monday });
  }

  useEffect(() => {
    if (sheetItem) {
      return undefined;
    }
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const typing = target?.closest('input, textarea, select, [contenteditable="true"]');
      if (typing || event.altKey || event.ctrlKey || event.metaKey) {
        return;
      }
      if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        const next = addDays(from, event.key === 'ArrowLeft' ? -7 : 7);
        setParams(next === thisWeek ? {} : { week: next });
      } else if (event.key === 'n' || event.key === 'N') {
        void navigate('/goals/new');
      }
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [sheetItem, from, thisWeek, setParams, navigate]);

  function openSheet(item: TimelineItem, button: HTMLButtonElement) {
    openerRef.current = button;
    setFlash(null);
    setSheetItem(item);
  }

  function closeSheet() {
    setSheetItem(null);
    // Back to the Done button that opened the sheet.
    requestAnimationFrame(() => openerRef.current?.focus());
  }

  function completed(result: CompletionResult) {
    setSheetItem(null);
    setFlash(`“${result.occurrence.title ?? 'Goal'}” is done. Nice work!`);
    // The Done button is gone now, so focus moves to the Today heading.
    requestAnimationFrame(() => todayHeadingRef.current?.focus());
  }

  return (
    <>
      <div className="page page--wide" inert={sheetItem !== null}>
        <div className="appbar">
          <h1 className="appbar-title">{team.name}</h1>
          <Link to="/team" className="small">
            Team
          </Link>
        </div>

        <p className="flash" role="status">
          {flash}
        </p>

        <section aria-labelledby="week-heading" className="week">
          <div className="week-nav">
            <button
              type="button"
              className="btn btn--icon"
              onClick={() => showWeek(addDays(from, -7))}
              aria-label="Previous week"
            >
              ‹
            </button>
            <h2 id="week-heading" className="week-title">
              <span className="sr-only">Week of</span> {formatRange(from, to)}
            </h2>
            <button
              type="button"
              className="btn btn--icon"
              onClick={() => showWeek(addDays(from, 7))}
              aria-label="Next week"
            >
              ›
            </button>
            {from !== thisWeek && (
              <button type="button" className="btn btn--quiet" onClick={() => showWeek(thisWeek)}>
                This week
              </button>
            )}
          </div>
          {week.isPending ? (
            <LoadingState label="Loading the week…" />
          ) : week.isError ? (
            <ErrorState error={week.error} onRetry={() => void week.refetch()} />
          ) : (
            <WeekTimeline
              from={from}
              today={today}
              members={week.data.members}
              items={week.data.items}
              meId={me.id}
            />
          )}
        </section>

        <section aria-labelledby="today-heading" className="today">
          <h2 id="today-heading" ref={todayHeadingRef} tabIndex={-1} className="section-title">
            Today · {formatShortDay(today)}
          </h2>
          {todayQuery.isPending ? (
            <LoadingState label="Loading today…" />
          ) : todayQuery.isError ? (
            <ErrorState error={todayQuery.error} onRetry={() => void todayQuery.refetch()} />
          ) : (
            <TodayList
              items={todayQuery.data.items}
              meId={me.id}
              today={today}
              onDone={openSheet}
            />
          )}
        </section>

        <Link to="/goals/new" className="fab" aria-label="New goal" aria-keyshortcuts="N">
          <span aria-hidden="true">＋ </span>Goal
        </Link>
      </div>

      {sheetItem && (
        <ProofSheet item={sheetItem} today={today} onClose={closeSheet} onCompleted={completed} />
      )}
    </>
  );
}
