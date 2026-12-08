import { screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';

import { freezeTime, renderApp } from '../test/renderApp';

/** The lane of one member, found by its heading. */
function lane(name: RegExp) {
  return screen.getByRole('region', { name });
}

describe('W1 – week timeline and Today list', () => {
  beforeEach(() => freezeTime()); // Thursday 10 December 2026

  it('shows one lane per member: the member using the app first, then A–Z', async () => {
    renderApp('/');

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Weekly Movers' }),
    ).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Week of 7 – 13 Dec' })).toBeInTheDocument();
    const names = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent);
    expect(names).toEqual(['Alex (you)', 'Jo', 'Sam']);
  });

  it('gives every bar its status as an icon and as words, not only a colour', async () => {
    renderApp('/');
    await screen.findByRole('region', { name: /Alex/ });

    const done = within(lane(/Alex/)).getByRole('link', { name: 'Gym, done, Mon 7 Dec' });
    const missed = within(lane(/Alex/)).getByRole('link', { name: 'Gym, missed, Wed 9 Dec' });
    const planned = within(lane(/Alex/)).getByRole('link', { name: 'Gym, planned, Fri 11 Dec' });
    expect(done).toHaveTextContent('✓');
    expect(missed).toHaveTextContent('✕');
    expect(planned).toHaveTextContent('○');
    // Each status also has its own bar style (solid, dashed, outline).
    expect(done).toHaveClass('bar--completed');
    expect(missed).toHaveClass('bar--missed');
    expect(planned).toHaveClass('bar--planned');
    // The legend explains the icons in words.
    expect(screen.getByText('missed (dashed)')).toBeInTheDocument();
  });

  it("hides the title of a teammate's private goal and does not link to it (FR-09)", async () => {
    renderApp('/');
    await screen.findByRole('region', { name: /Jo/ });

    const joLane = lane(/^Jo/);
    expect(within(joLane).getByText('Private')).toBeInTheDocument();
    expect(within(joLane).queryByRole('link', { name: /Private goal/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/Doctor appointment/)).not.toBeInTheDocument();
  });

  it("lists today's own goals with a Done button each", async () => {
    renderApp('/');

    const today = await screen.findByRole('region', { name: 'Today · Thu 10 Dec' });
    const buttons = await within(today).findAllByRole('button', { name: /^Done/ });
    // A screen reader hears which goal each button completes …
    expect(buttons[0]).toHaveAccessibleName('Done: Read 20 pages');
    expect(buttons[1]).toHaveAccessibleName('Done: Study – Chapter 5');
    expect(buttons).toHaveLength(2);
    // … and the button shows the short word on screen.
    expect(buttons[0]).toHaveTextContent(/^Done$/);
    expect(within(today).getByText('One-off · due Sat 12 Dec')).toBeInTheDocument();
  });

  it('moves between weeks with the buttons and with the arrow keys', async () => {
    const { user } = renderApp('/');
    await screen.findByRole('heading', { name: 'Week of 7 – 13 Dec' });

    await user.click(screen.getByRole('button', { name: 'Next week' }));
    expect(await screen.findByRole('heading', { name: 'Week of 14 – 20 Dec' })).toBeInTheDocument();

    await user.keyboard('{ArrowLeft}{ArrowLeft}');
    expect(
      await screen.findByRole('heading', { name: 'Week of 30 Nov – 6 Dec' }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'This week' }));
    expect(await screen.findByRole('heading', { name: 'Week of 7 – 13 Dec' })).toBeInTheDocument();
  });
});
