import { screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { freezeTime, renderApp } from '../test/renderApp';

function photo(name = 'proof.png') {
  return new File([new Uint8Array([137, 80, 78, 71])], name, { type: 'image/png' });
}

async function openSheetFromHome() {
  const app = renderApp('/');
  // One tap from the home screen (NFR-02 allows two).
  await app.user.click(await screen.findByRole('button', { name: 'Done: Read 20 pages' }));
  const sheet = screen.getByRole('dialog', { name: 'Complete “Read 20 pages”' });
  return { ...app, sheet };
}

describe('W2 – proof sheet', () => {
  beforeEach(() => freezeTime());

  it('opens in one tap from Done, with the heading focused', async () => {
    const { sheet } = await openSheetFromHome();

    expect(sheet).toHaveAttribute('aria-modal', 'true');
    expect(within(sheet).getByRole('heading', { name: 'Complete “Read 20 pages”' })).toHaveFocus();
  });

  it('keeps Complete disabled, and says why, until the proof fits the chosen level', async () => {
    const { user, sheet, fake } = await openSheetFromHome();
    const complete = within(sheet).getByRole('button', { name: 'Complete' });

    // Level 1: a note or a photo.
    expect(within(sheet).getByRole('radio', { name: '1 · Note or photo' })).toBeChecked();
    expect(complete).toBeDisabled();
    expect(within(sheet).getByText('Add a note or a photo.')).toBeInTheDocument();
    await user.type(within(sheet).getByLabelText('Note (optional)'), 'Read on the bus');
    expect(complete).toBeEnabled();

    // Level 2: a note is not enough, it needs a photo.
    await user.click(within(sheet).getByRole('radio', { name: '2 · Photo' }));
    expect(complete).toBeDisabled();
    expect(within(sheet).getByText('Add a photo for the level you chose.')).toBeInTheDocument();
    await user.upload(within(sheet).getByLabelText(/Add a photo/), photo());
    expect(complete).toBeEnabled();

    // Level 3: a photo from the gallery is not enough, it must come from the in-app camera.
    await user.click(within(sheet).getByRole('radio', { name: '3 · In-app photo' }));
    expect(complete).toBeDisabled();
    expect(
      within(sheet).getByText('This photo came from the gallery. Take one with the in-app camera.'),
    ).toBeInTheDocument();
    const camera = within(sheet).getByLabelText(/Take a photo now/);
    expect(camera).toHaveAttribute('capture', 'environment');
    await user.upload(camera, photo('camera.png'));
    expect(within(sheet).getByText('Ready to complete.')).toBeInTheDocument();
    expect(complete).toBeEnabled();

    await user.click(complete);

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(await screen.findByText('“Read 20 pages” is done. Nice work!')).toBeInTheDocument();
    const sent = fake.log.find((request) => request.path.endsWith('/completion'))!.form!;
    expect(sent).toMatchObject({
      proofLevel: 'STAMPED_PHOTO',
      note: 'Read on the bus',
      photo: '[file image/png, 4 bytes]',
      photoCapturedInApp: 'true',
      completedAt: new Date().toISOString(),
      photoCapturedAt: new Date().toISOString(),
    });
    expect(sent.clientRequestId).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
    );
    // The Today card now says it is done, in words.
    const today = screen.getByRole('region', { name: 'Today · Thu 10 Dec' });
    expect(await within(today).findByText(/Done at/)).toBeInTheDocument();
  });

  it('closes with Esc and puts the focus back on the Done button', async () => {
    const { user } = await openSheetFromHome();

    await user.keyboard('{Escape}');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Done: Read 20 pages' })).toHaveFocus(),
    );
  });

  it('says it needs a connection when the phone is offline', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    const { user, sheet } = await openSheetFromHome();

    await user.type(within(sheet).getByLabelText('Note (optional)'), 'Done');

    expect(within(sheet).getByText(/You're offline/)).toBeInTheDocument();
    expect(within(sheet).getByRole('button', { name: 'Complete' })).toBeDisabled();
    vi.restoreAllMocks();
  });
});
