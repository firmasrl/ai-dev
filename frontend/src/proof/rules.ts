/**
 * What the proof sheet still needs before Complete is allowed (W2, FR-11).
 * The same three rules as the back end's ProofPolicy strategies
 * (backend/app/domain/completion.py); the server checks them again.
 */
import { LIMITS, type ProofLevel } from '../api/types';
import { textLength } from '../lib/text';

export interface PickedPhoto {
  file: File;
  /** True only when it came from the in-app camera input (level 3). */
  inApp: boolean;
  /** When the in-app camera took it; set for in-app photos only. */
  capturedAt?: string;
}

export const LEVEL_ORDER: readonly ProofLevel[] = ['NOTE_OR_PHOTO', 'PHOTO', 'STAMPED_PHOTO'];

export const LEVEL_HELP: Record<ProofLevel, string> = {
  NOTE_OR_PHOTO: 'A short note, a photo, or both.',
  PHOTO: 'A photo from the camera or the gallery. A note is optional.',
  STAMPED_PHOTO: 'A photo taken now with the camera in YourMove. Its time is recorded.',
};

/** Null when the proof fits the level; otherwise the sentence the sheet shows. */
export function missingProof(
  level: ProofLevel,
  note: string,
  photo: PickedPhoto | null,
): string | null {
  if (textLength(note.trim()) > LIMITS.note) {
    return `Shorten the note to ${LIMITS.note} characters.`;
  }
  if (level === 'NOTE_OR_PHOTO' && !note.trim() && !photo) {
    return 'Add a note or a photo.';
  }
  if (level === 'PHOTO' && !photo) {
    return 'Add a photo for the level you chose.';
  }
  if (level === 'STAMPED_PHOTO' && !photo?.inApp) {
    return photo
      ? 'This photo came from the gallery. Take one with the in-app camera.'
      : 'Take a photo with the in-app camera.';
  }
  return null;
}
