import { describe, expect, it } from 'vitest';

import { missingProof, type PickedPhoto } from './rules';

const file = new File(['x'], 'p.png', { type: 'image/png' });
const gallery: PickedPhoto = { file, inApp: false };
const camera: PickedPhoto = { file, inApp: true, capturedAt: '2026-12-10T08:00:00.000Z' };

describe('missingProof – what each proof level needs (FR-11, UT-07 on the client)', () => {
  it.each([
    ['NOTE_OR_PHOTO', '', null, 'Add a note or a photo.'],
    ['NOTE_OR_PHOTO', '   ', null, 'Add a note or a photo.'],
    ['NOTE_OR_PHOTO', 'Done', null, null],
    ['NOTE_OR_PHOTO', '', gallery, null],
    ['PHOTO', 'Done', null, 'Add a photo for the level you chose.'],
    ['PHOTO', '', gallery, null],
    ['STAMPED_PHOTO', '', null, 'Take a photo with the in-app camera.'],
    [
      'STAMPED_PHOTO',
      '',
      gallery,
      'This photo came from the gallery. Take one with the in-app camera.',
    ],
    ['STAMPED_PHOTO', '', camera, null],
  ] as const)('%s with note "%s" and photo %o → %s', (level, note, photo, expected) => {
    expect(missingProof(level, note, photo)).toBe(expected);
  });

  it('allows a note of 500 characters and refuses 501', () => {
    expect(missingProof('NOTE_OR_PHOTO', 'a'.repeat(500), null)).toBeNull();
    expect(missingProof('NOTE_OR_PHOTO', 'a'.repeat(501), null)).toBe(
      'Shorten the note to 500 characters.',
    );
  });
});
