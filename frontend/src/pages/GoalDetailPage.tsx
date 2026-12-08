import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router';

import { api } from '../api/endpoints';
import {
  LIMITS,
  REACTIONS,
  type Encouragement,
  type EncouragementRequest,
  type OccurrenceDetail,
  type Reaction,
} from '../api/types';
import { useSignedInMe } from '../auth/session';
import { ErrorState, FormError, LoadingState } from '../components/States';
import { formatClock, formatMoment, formatShortDay, todayIso } from '../lib/dates';
import { textLength } from '../lib/text';
import { ProofSheet } from '../proof/ProofSheet';
import {
  CATEGORY,
  LEVEL,
  PRIVATE_ICON,
  REACTION_NAME,
  STATUS,
  repeatText,
} from '../timeline/labels';

/**
 * W3: one goal session with its proof, reactions and messages (FR-04, FR-06).
 * Teammates can cheer a completed goal; the owner sees what they received.
 */
export function GoalDetailPage() {
  const { occurrenceId = '' } = useParams();
  const me = useSignedInMe();
  const detail = useQuery({
    queryKey: ['occurrence', occurrenceId],
    queryFn: () => api.occurrence(occurrenceId),
  });

  if (detail.isPending) {
    return <LoadingState label="Loading the goal…" />;
  }
  if (detail.isError) {
    return (
      <div className="page">
        <BackLink />
        <h1>Goal</h1>
        <ErrorState error={detail.error} onRetry={() => void detail.refetch()} />
      </div>
    );
  }
  return <GoalDetail detail={detail.data} meId={me.id} />;
}

function BackLink() {
  return (
    <Link to="/" className="back-link">
      <span aria-hidden="true">‹ </span>Timeline
    </Link>
  );
}

function GoalDetail({ detail, meId }: { detail: OccurrenceDetail; meId: string }) {
  const { occurrence, goal, owner, completion } = detail;
  const isMine = owner.id === meId;
  const today = todayIso();
  const [sheetOpen, setSheetOpen] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);
  const doneButtonRef = useRef<HTMLButtonElement>(null);
  const status = STATUS[occurrence.status];
  const canComplete =
    isMine &&
    occurrence.status === 'PLANNED' &&
    occurrence.availableFrom <= today &&
    today <= occurrence.scheduledDate;

  let statusText: string;
  if (occurrence.status === 'COMPLETED' && completion) {
    statusText = `Completed ${formatMoment(completion.completedAt)}`;
  } else if (occurrence.status === 'PLANNED') {
    statusText =
      occurrence.availableFrom === occurrence.scheduledDate
        ? `Planned for ${formatShortDay(occurrence.scheduledDate)}`
        : `Planned, due ${formatShortDay(occurrence.scheduledDate)}`;
  } else if (occurrence.status === 'MISSED') {
    statusText = `Missed on ${formatShortDay(occurrence.scheduledDate)}`;
  } else {
    statusText = status.label.charAt(0).toUpperCase() + status.label.slice(1);
  }

  return (
    <>
      <div className="page" inert={sheetOpen}>
        <BackLink />
        <h1 className="detail-title">
          {goal.title} · {isMine ? 'You' : owner.displayName}
        </h1>
        <p className="small">
          {CATEGORY[goal.category]} · {repeatText(goal)}
          {goal.visibility === 'PRIVATE' && (
            <>
              {' · '}
              <span aria-hidden="true">{PRIVATE_ICON} </span>private
            </>
          )}
        </p>
        <p className={`chip chip--${occurrence.status.toLowerCase()}`}>
          <span aria-hidden="true">{status.icon} </span>
          {statusText}
        </p>
        <p className="flash" role="status">
          {flash}
        </p>
        {canComplete && (
          <button
            ref={doneButtonRef}
            type="button"
            className="btn btn--primary btn--block"
            aria-label={`Done: ${goal.title}`}
            onClick={() => setSheetOpen(true)}
          >
            Done
          </button>
        )}

        {completion && (
          <section aria-labelledby="proof-heading" className="proof">
            <h2 id="proof-heading" className="section-title">
              Proof
            </h2>
            <p className="small">
              {LEVEL[completion.proofLevel].long}
              {completion.photo?.capturedInApp && completion.photo.capturedAt
                ? ` at ${formatClock(completion.photo.capturedAt)}`
                : ''}
            </p>
            {completion.photo && (
              <img
                className="proof-photo"
                src={completion.photo.url}
                alt={`Proof photo for “${goal.title}” by ${isMine ? 'you' : owner.displayName}`}
              />
            )}
            {completion.note && (
              <blockquote className="card proof-note">“{completion.note}”</blockquote>
            )}
          </section>
        )}

        <Encouragements detail={detail} meId={meId} />
      </div>

      {sheetOpen && (
        <ProofSheet
          item={occurrence}
          today={today}
          onClose={() => {
            setSheetOpen(false);
            requestAnimationFrame(() => doneButtonRef.current?.focus());
          }}
          onCompleted={() => {
            setSheetOpen(false);
            setFlash(`“${goal.title}” is done. Nice work!`);
          }}
        />
      )}
    </>
  );
}

function Encouragements({ detail, meId }: { detail: OccurrenceDetail; meId: string }) {
  const queryClient = useQueryClient();
  const { occurrence, owner, encouragements } = detail;
  const isMine = owner.id === meId;
  const canEncourage = !isMine && occurrence.status === 'COMPLETED';
  const [message, setMessage] = useState('');

  const send = useMutation({
    mutationFn: (body: EncouragementRequest) => api.encourage(occurrence.id, body),
    onSuccess: (created: Encouragement) => {
      queryClient.setQueryData<OccurrenceDetail>(['occurrence', occurrence.id], (old) =>
        old ? { ...old, encouragements: [...old.encouragements, created] } : old,
      );
      if (created.kind === 'TEXT') {
        setMessage('');
      }
    },
  });

  const counts = new Map<Reaction, { total: number; mine: boolean }>();
  for (const reaction of REACTIONS) {
    counts.set(reaction, { total: 0, mine: false });
  }
  for (const item of encouragements) {
    if (item.kind === 'REACTION' && item.emoji) {
      const entry = counts.get(item.emoji)!;
      entry.total += 1;
      entry.mine ||= item.author.id === meId;
    }
  }
  const messages = encouragements.filter((item) => item.kind === 'TEXT');

  const length = textLength(message.trim());
  const over = length - LIMITS.message;
  const canSend = canEncourage && length > 0 && over <= 0 && !send.isPending;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (canSend) {
      send.mutate({ kind: 'TEXT', text: message.trim() });
    }
  }

  return (
    <section aria-labelledby="encouragement-heading" className="encouragement">
      <h2 id="encouragement-heading" className="section-title">
        Encouragement
      </h2>
      <ul className="reactions" aria-label="Reactions">
        {REACTIONS.map((reaction) => {
          const { total, mine } = counts.get(reaction)!;
          const name = REACTION_NAME[reaction];
          return (
            <li key={reaction}>
              <button
                type="button"
                className={mine ? 'reaction reaction--mine' : 'reaction'}
                disabled={!canEncourage || send.isPending}
                onClick={() => send.mutate({ kind: 'REACTION', emoji: reaction })}
                aria-label={`${name}: ${total}${mine ? ', including yours' : ''}${canEncourage ? '. Add yours' : ''}`}
              >
                <span aria-hidden="true">
                  {reaction} {total}
                </span>
              </button>
            </li>
          );
        })}
      </ul>

      {messages.length === 0 ? (
        <p className="empty">No messages yet.</p>
      ) : (
        <ol className="messages">
          {messages.map((item) => (
            <li key={item.id} className={item.author.id === meId ? 'bubble bubble--me' : 'bubble'}>
              <b>{item.author.id === meId ? 'You' : item.author.displayName}</b> · {item.text}
            </li>
          ))}
        </ol>
      )}

      <FormError error={send.error} />

      {canEncourage ? (
        <form onSubmit={submit} className="message-form" noValidate>
          <label htmlFor="message-text">Write a short message to {owner.displayName}</label>
          <textarea
            id="message-text"
            rows={2}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            aria-describedby="message-count"
            aria-invalid={over > 0 ? true : undefined}
          />
          <div className="message-row">
            <p id="message-count" className={over > 0 ? 'counter counter--over' : 'counter'}>
              {over > 0 ? (
                <>
                  <span aria-hidden="true">⚠ </span>
                  {length} / {LIMITS.message} – {over} {over === 1 ? 'character' : 'characters'} too
                  many
                </>
              ) : (
                `${length} / ${LIMITS.message}`
              )}
            </p>
            <button type="submit" className="btn btn--primary" disabled={!canSend}>
              Send
            </button>
          </div>
        </form>
      ) : (
        <p className="hint">
          {isMine
            ? 'Your teammates can cheer you on here.'
            : `You can encourage ${owner.displayName} once this goal is completed.`}
        </p>
      )}
    </section>
  );
}
