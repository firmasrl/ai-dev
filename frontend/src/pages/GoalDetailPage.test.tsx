import { screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';

import { freezeTime, renderApp } from '../test/renderApp';

/** Open a bar of a member's lane on the W1 timeline (one tap), landing on W3. */
async function openFromTimeline(member: RegExp, bar: string) {
  const app = renderApp('/');
  const lane = await screen.findByRole('region', { name: member });
  await app.user.click(within(lane).getByRole('link', { name: bar }));
  return app;
}

describe('W3 – goal detail with proof and messages', () => {
  beforeEach(() => freezeTime());

  it("shows a teammate's proof, reactions and messages", async () => {
    await openFromTimeline(/^Sam/, 'Gym, done, Mon 7 Dec');

    expect(await screen.findByRole('heading', { level: 1, name: 'Gym · Sam' })).toBeInTheDocument();
    expect(screen.getByText('Completed Mon 7 Dec, 18:05')).toBeInTheDocument();
    expect(screen.getByText('Level 3 · photo taken in the app at 18:02')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Proof photo for “Gym” by Sam' })).toBeInTheDocument();
    expect(screen.getByText('“Leg day done, felt good 💪”')).toBeInTheDocument();

    const messages = screen.getAllByRole('listitem').filter((item) => item.matches('.bubble'));
    expect(messages.map((item) => item.textContent)).toEqual([
      'Jo · Nice one, Sam!',
      'You · Inspired. Going tomorrow morning.',
    ]);
    expect(screen.getByRole('button', { name: 'applause: 1. Add yours' })).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'on fire: 1, including yours. Add yours' }),
    ).toBeInTheDocument();
  });

  it('counts message characters as the server does, and blocks more than 280', async () => {
    const { user } = await openFromTimeline(/^Sam/, 'Gym, done, Mon 7 Dec');
    const box = await screen.findByLabelText('Write a short message to Sam');
    const send = screen.getByRole('button', { name: 'Send' });

    expect(screen.getByText('0 / 280')).toBeInTheDocument();
    expect(send).toBeDisabled();

    await user.type(box, 'Go 💪');
    // "💪" is one character for Python, not two.
    expect(screen.getByText('4 / 280')).toBeInTheDocument();
    expect(send).toBeEnabled();

    await user.clear(box);
    await user.click(box);
    await user.paste('a'.repeat(280));
    expect(screen.getByText('280 / 280')).toBeInTheDocument();
    expect(send).toBeEnabled();

    await user.paste('b');
    expect(screen.getByText(/281 \/ 280 – 1 character too many/)).toBeInTheDocument();
    expect(box).toHaveAttribute('aria-invalid', 'true');
    expect(send).toBeDisabled();
  });

  it('sends a message and a reaction, and shows them straight away', async () => {
    const { user, fake } = await openFromTimeline(/^Sam/, 'Gym, done, Mon 7 Dec');

    await user.type(await screen.findByLabelText('Write a short message to Sam'), 'See you Friday');
    await user.click(screen.getByRole('button', { name: 'Send' }));
    expect(
      await screen.findByText(
        (_, element) =>
          !!element?.matches('.bubble') && element.textContent === 'You · See you Friday',
      ),
    ).toBeInTheDocument();
    expect(screen.getByLabelText('Write a short message to Sam')).toHaveValue('');

    await user.click(screen.getByRole('button', { name: 'strong: 0. Add yours' }));
    expect(
      await screen.findByRole('button', { name: 'strong: 1, including yours. Add yours' }),
    ).toBeInTheDocument();
    expect(fake.log.filter((request) => request.path.endsWith('/encouragements'))).toHaveLength(2);
  });

  it('on your own goal, shows what teammates sent but no message box', async () => {
    await openFromTimeline(/^Alex/, 'Gym, done, Mon 7 Dec');

    expect(await screen.findByRole('heading', { level: 1, name: 'Gym · You' })).toBeInTheDocument();
    expect(screen.getByText('Your teammates can cheer you on here.')).toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'applause: 0' })).toBeDisabled();
  });

  it('offers Done on your own goal that is due today, and opens the proof sheet', async () => {
    const { user } = await openFromTimeline(/^Alex/, 'Read 20 pages, planned, Thu 10 Dec');

    await user.click(await screen.findByRole('button', { name: 'Done: Read 20 pages' }));

    expect(screen.getByRole('dialog', { name: 'Complete “Read 20 pages”' })).toBeInTheDocument();
  });
});
