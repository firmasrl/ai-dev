import { fireEvent, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';

import type { CreateGoalRequest } from '../api/types';
import { freezeTime, renderApp } from '../test/renderApp';

function sentGoals(fake: ReturnType<typeof renderApp>['fake']) {
  return fake.log.filter((request) => request.method === 'POST' && request.path.endsWith('/goals'));
}

describe('goal editor', () => {
  beforeEach(() => freezeTime());

  it('opens from "+ Goal" on the timeline', async () => {
    const { user } = renderApp('/');

    await user.click(await screen.findByRole('link', { name: 'New goal' }));

    expect(await screen.findByRole('heading', { name: 'New goal' })).toBeInTheDocument();
  });

  it('needs a title of 1 to 80 characters', async () => {
    const { user, fake } = renderApp('/goals/new');
    const title = await screen.findByLabelText('Title');

    await user.click(screen.getByRole('button', { name: 'Save goal' }));
    expect(screen.getByText('Give the goal a title.')).toBeInTheDocument();
    expect(title).toHaveFocus();
    expect(title).toHaveAttribute('aria-invalid', 'true');

    await user.click(title);
    await user.paste('x'.repeat(81));
    expect(screen.getByText('A goal title can have at most 80 characters.')).toBeInTheDocument();
    expect(screen.getByText('81 / 80 characters')).toBeInTheDocument();

    await user.keyboard('{Backspace}');
    expect(screen.queryByText(/at most 80 characters/)).not.toBeInTheDocument();
    expect(sentGoals(fake)).toHaveLength(0);
  });

  it('refuses a due date before the start date, and accepts the same day', async () => {
    const { user, fake } = renderApp('/goals/new');
    await user.type(await screen.findByLabelText('Title'), 'Dentist');

    fireEvent.change(screen.getByLabelText('Start date'), { target: { value: '2026-12-15' } });
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2026-12-14' } });
    await user.click(screen.getByRole('button', { name: 'Save goal' }));
    expect(screen.getByText('The due date cannot be before the start date.')).toBeInTheDocument();
    expect(screen.getByLabelText('Due date')).toHaveFocus();
    expect(screen.getByLabelText('Due date')).toHaveAttribute('min', '2026-12-15');
    expect(sentGoals(fake)).toHaveLength(0);

    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2026-12-15' } });
    await user.click(screen.getByRole('button', { name: 'Save goal' }));

    expect(await screen.findByText('Goal “Dentist” created.')).toBeInTheDocument();
    expect(sentGoals(fake)[0].json).toMatchObject({
      startDate: '2026-12-15',
      dueDate: '2026-12-15',
      frequency: 'ONCE',
    });
  });

  it('asks for at least one weekday when repeating on chosen weekdays', async () => {
    const { user, fake } = renderApp('/goals/new');
    await user.type(await screen.findByLabelText('Title'), 'Swim');
    await user.selectOptions(screen.getByLabelText('Repeat'), 'WEEKDAYS');

    await user.click(screen.getByRole('button', { name: 'Save goal' }));
    expect(screen.getByText('Choose at least one weekday.')).toBeInTheDocument();

    await user.click(screen.getByRole('checkbox', { name: 'Friday' }));
    await user.click(screen.getByRole('checkbox', { name: 'Tuesday' }));
    await user.click(screen.getByRole('button', { name: 'Save goal' }));

    expect(await screen.findByText('Goal “Swim” created.')).toBeInTheDocument();
    expect(sentGoals(fake)[0].json).toMatchObject({ weekdays: ['TUE', 'FRI'], timesPerWeek: null });
  });

  it('creates a "times a week" goal that then shows on the timeline', async () => {
    const { user, fake } = renderApp('/goals/new');

    await user.type(await screen.findByLabelText('Title'), 'Yoga');
    await user.selectOptions(screen.getByLabelText('Category'), 'HEALTH');
    await user.selectOptions(screen.getByLabelText('Repeat'), 'TIMES_PER_WEEK');
    await user.clear(screen.getByLabelText('Times per week'));
    await user.type(screen.getByLabelText('Times per week'), '8');
    await user.click(screen.getByRole('button', { name: 'Save goal' }));
    expect(screen.getByText('Choose between 1 and 7 times per week.')).toBeInTheDocument();

    await user.clear(screen.getByLabelText('Times per week'));
    await user.type(screen.getByLabelText('Times per week'), '2');
    await user.click(screen.getByRole('radio', { name: /Only me/ }));
    await user.click(screen.getByRole('button', { name: 'Save goal' }));

    expect(await screen.findByText('Goal “Yoga” created.')).toBeInTheDocument();
    const body = sentGoals(fake)[0].json as CreateGoalRequest;
    expect(body).toEqual({
      title: 'Yoga',
      category: 'HEALTH',
      startDate: '2026-12-10',
      dueDate: '2026-12-16',
      frequency: 'TIMES_PER_WEEK',
      timesPerWeek: 2,
      weekdays: null,
      visibility: 'PRIVATE',
    });
    const bars = await screen.findAllByRole('link', { name: /^Yoga, planned, .*, private$/ });
    expect(bars.length).toBeGreaterThan(0);
  });
});
