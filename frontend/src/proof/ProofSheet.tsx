import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
  type KeyboardEvent,
} from 'react';

import { api } from '../api/endpoints';
import type { CompletionResult, IsoDate, ProofLevel, TimelineItem } from '../api/types';
import { FormError } from '../components/States';
import { formatClock, formatShortDay } from '../lib/dates';
import { useOnline } from '../lib/online';
import { uuidV4 } from '../lib/uuid';
import { CATEGORY, LEVEL } from '../timeline/labels';
import { LEVEL_HELP, LEVEL_ORDER, missingProof, type PickedPhoto } from './rules';

interface Props {
  item: TimelineItem;
  today: IsoDate;
  onClose: () => void;
  onCompleted: (result: CompletionResult) => void;
}

const PHOTO_ACCEPT = 'image/jpeg,image/png,image/webp';
const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * W2: complete with proof. A bottom sheet that opens with one tap on Done
 * (NFR-02 allows two). The member picks the proof level (FU-10), and Complete
 * stays disabled, with a sentence saying why, until the proof fits the level
 * (Stage 1 §7.3 "Error prevention").
 *
 * Offline saving (the Dexie queue, NFR-05) is build step 7. Until then the
 * sheet says it needs a connection instead of pretending to save.
 */
export function ProofSheet({ item, today, onClose, onCompleted }: Props) {
  const queryClient = useQueryClient();
  const online = useOnline();
  const [level, setLevel] = useState<ProofLevel>('NOTE_OR_PHOTO');
  const [note, setNote] = useState('');
  const [photo, setPhoto] = useState<PickedPhoto | null>(null);
  // One id per completion: if the request is sent again (a retry), the server
  // gives the first answer again instead of a second record (IT-02).
  const [clientRequestId] = useState(uuidV4);
  const dialogRef = useRef<HTMLDivElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const title = item.title ?? 'Private goal';

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const previewUrl = useMemo(
    () =>
      photo && typeof URL.createObjectURL === 'function' ? URL.createObjectURL(photo.file) : null,
    [photo],
  );
  useEffect(
    () => () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    },
    [previewUrl],
  );

  const complete = useMutation({
    mutationFn: () =>
      api.complete(item.id, {
        clientRequestId,
        proofLevel: level,
        completedAt: new Date().toISOString(),
        note,
        photo: photo?.file,
        photoCapturedAt: photo?.capturedAt,
        photoCapturedInApp: photo?.inApp,
      }),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ['timeline'] });
      void queryClient.invalidateQueries({ queryKey: ['occurrence', item.id] });
      onCompleted(result);
    },
  });

  const missing = missingProof(level, note, photo);
  const canComplete = !missing && online && !complete.isPending;

  function pickPhoto(event: ChangeEvent<HTMLInputElement>, inApp: boolean) {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = ''; // so choosing the same file again still fires
    if (file) {
      setPhoto({ file, inApp, capturedAt: inApp ? new Date().toISOString() : undefined });
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (canComplete) {
      complete.mutate();
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') {
      event.preventDefault();
      onClose();
      return;
    }
    if (event.key !== 'Tab' || !dialogRef.current) {
      return;
    }
    // Keep Tab inside the sheet while it is open.
    const focusable = [...dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE)];
    if (focusable.length === 0) {
      return;
    }
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    const inside = focusable.includes(document.activeElement as HTMLElement);
    if (event.shiftKey && (document.activeElement === first || !inside)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (document.activeElement === last || !inside)) {
      event.preventDefault();
      first.focus();
    }
  }

  return (
    <div className="sheet-layer">
      <div className="sheet-backdrop" onClick={onClose} aria-hidden="true" />
      <div
        ref={dialogRef}
        className="sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="sheet-title"
        aria-describedby="sheet-subtitle"
        onKeyDown={onKeyDown}
      >
        <div className="sheet-grab" aria-hidden="true" />
        {!online && (
          <p className="banner banner--offline" role="status">
            <span aria-hidden="true">⚡ </span>
            You&apos;re offline. Connect to the internet to send your completion.
          </p>
        )}
        <h2 id="sheet-title" ref={headingRef} tabIndex={-1} className="sheet-title">
          Complete “{title}”
        </h2>
        <p id="sheet-subtitle" className="small">
          {formatShortDay(today)} · {item.category ? CATEGORY[item.category] : 'Goal'}
        </p>

        <form onSubmit={submit} className="form" noValidate>
          <fieldset className="segmented">
            <legend>Proof level – your choice</legend>
            <div className="segmented-options">
              {LEVEL_ORDER.map((option) => (
                <label key={option} className={level === option ? 'seg seg--on' : 'seg'}>
                  <input
                    type="radio"
                    name="proof-level"
                    value={option}
                    checked={level === option}
                    onChange={() => setLevel(option)}
                    className="seg-input"
                  />
                  {LEVEL[option].short}
                </label>
              ))}
            </div>
            <p className="hint">{LEVEL_HELP[level]}</p>
          </fieldset>

          {level === 'STAMPED_PHOTO' ? (
            <label className="camera">
              <input
                type="file"
                accept={PHOTO_ACCEPT}
                capture="environment"
                className="camera-input"
                onChange={(event) => pickPhoto(event, true)}
              />
              <span aria-hidden="true" className="camera-icon">
                📷
              </span>
              <span className="camera-label">Take a photo now</span>
              <span className="small">The camera opens and the time is recorded.</span>
            </label>
          ) : (
            <label className="camera">
              <input
                type="file"
                accept={PHOTO_ACCEPT}
                className="camera-input"
                onChange={(event) => pickPhoto(event, false)}
              />
              <span aria-hidden="true" className="camera-icon">
                📷
              </span>
              <span className="camera-label">Add a photo</span>
              <span className="small">Take one or choose from the gallery.</span>
            </label>
          )}

          {photo && (
            <div className="photo-picked">
              {previewUrl && <img src={previewUrl} alt="" className="photo-thumb" />}
              <p>
                <span aria-hidden="true">✓ </span>
                Photo added
                {photo.inApp && photo.capturedAt
                  ? ` · taken in the app at ${formatClock(photo.capturedAt)}`
                  : ' · from the gallery or camera'}
              </p>
              <button type="button" className="btn btn--quiet" onClick={() => setPhoto(null)}>
                Remove photo
              </button>
            </div>
          )}

          <div className="field">
            <label htmlFor="proof-note">Note (optional)</label>
            <textarea
              id="proof-note"
              rows={2}
              value={note}
              placeholder="e.g. “Leg day done”"
              onChange={(event) => setNote(event.target.value)}
            />
          </div>

          <p
            id="proof-status"
            className={missing ? 'proof-status proof-status--missing' : 'proof-status'}
            aria-live="polite"
          >
            <span aria-hidden="true">{missing ? '⚠ ' : '✓ '}</span>
            {missing ?? 'Ready to complete.'}
          </p>
          <FormError error={complete.error} />
          <button
            type="submit"
            className="btn btn--primary btn--block"
            disabled={!canComplete}
            aria-describedby="proof-status"
          >
            {complete.isPending ? 'Sending…' : 'Complete'}
          </button>
          <button type="button" className="btn btn--quiet btn--block" onClick={onClose}>
            Cancel
          </button>
        </form>
      </div>
    </div>
  );
}
