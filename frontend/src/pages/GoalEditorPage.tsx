import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router';

import { api } from '../api/endpoints';
import { CATEGORIES, LIMITS, WEEKDAYS, type Frequency, type Weekday } from '../api/types';
import { useCurrentTeam } from '../auth/session';
import { FieldError, FormError } from '../components/States';
import { toCreateGoalRequest, validateGoal, type GoalDraft } from '../goals/validate';
import { addDays, todayIso } from '../lib/dates';
import { textLength } from '../lib/text';
import { CATEGORY, FREQUENCY, WEEKDAY } from '../timeline/labels';

const FREQUENCIES: Frequency[] = ['ONCE', 'DAILY', 'TIMES_PER_WEEK', 'WEEKDAYS'];
const FIELD_ORDER = ['title', 'startDate', 'dueDate', 'timesPerWeek', 'weekdays'] as const;

/** Create a goal (FR-02): title, category, dates, repeat setting and who can see it. */
export function GoalEditorPage() {
  const team = useCurrentTeam();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<GoalDraft>(() => {
    const today = todayIso();
    return {
      title: '',
      category: 'OTHER',
      startDate: today,
      dueDate: addDays(today, 6),
      frequency: 'ONCE',
      timesPerWeek: '3',
      weekdays: [],
      visibility: 'TEAM',
    };
  });
  const [tried, setTried] = useState(false);

  const create = useMutation({
    mutationFn: () => api.createGoal(team!.id, toCreateGoalRequest(draft)),
    onSuccess: ({ goal }) => {
      void queryClient.invalidateQueries({ queryKey: ['timeline'] });
      void navigate('/', { state: { flash: `Goal “${goal.title}” created.` } });
    },
  });

  if (!team) {
    return <Navigate to="/" replace />;
  }

  const errors = tried ? validateGoal(draft) : {};
  const titleLength = textLength(draft.title.trim());

  function update<K extends keyof GoalDraft>(key: K, value: GoalDraft[K]) {
    setDraft((old) => ({ ...old, [key]: value }));
  }

  function toggleWeekday(day: Weekday, on: boolean) {
    setDraft((old) => ({
      ...old,
      weekdays: on
        ? WEEKDAYS.filter((name) => name === day || old.weekdays.includes(name))
        : old.weekdays.filter((name) => name !== day),
    }));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    const found = validateGoal(draft);
    const first = FIELD_ORDER.find((field) => found[field]);
    if (first) {
      document.getElementById(first === 'weekdays' ? 'goal-weekday-MON' : `goal-${first}`)?.focus();
      return;
    }
    create.mutate();
  }

  const describe = (field: (typeof FIELD_ORDER)[number], extra?: string) =>
    [errors[field] ? `goal-${field}-error` : null, extra].filter(Boolean).join(' ') || undefined;

  return (
    <div className="page">
      <Link to="/" className="back-link">
        <span aria-hidden="true">‹ </span>Timeline
      </Link>
      <h1>New goal</h1>
      <form onSubmit={submit} className="form" noValidate>
        <div className="field">
          <label htmlFor="goal-title">Title</label>
          <input
            id="goal-title"
            value={draft.title}
            onChange={(event) => update('title', event.target.value)}
            placeholder="e.g. Gym"
            aria-invalid={errors.title ? true : undefined}
            aria-describedby={describe('title', 'goal-title-count')}
          />
          <p id="goal-title-count" className="hint">
            {titleLength} / {LIMITS.goalTitle} characters
          </p>
          <FieldError id="goal-title-error" message={errors.title} />
        </div>

        <div className="field">
          <label htmlFor="goal-category">Category</label>
          <select
            id="goal-category"
            value={draft.category}
            onChange={(event) => update('category', event.target.value as GoalDraft['category'])}
          >
            {CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {CATEGORY[category]}
              </option>
            ))}
          </select>
        </div>

        <div className="field-row">
          <div className="field">
            <label htmlFor="goal-startDate">Start date</label>
            <input
              id="goal-startDate"
              type="date"
              value={draft.startDate}
              onChange={(event) => update('startDate', event.target.value)}
              aria-invalid={errors.startDate ? true : undefined}
              aria-describedby={describe('startDate')}
            />
            <FieldError id="goal-startDate-error" message={errors.startDate} />
          </div>
          <div className="field">
            <label htmlFor="goal-dueDate">Due date</label>
            <input
              id="goal-dueDate"
              type="date"
              value={draft.dueDate}
              min={draft.startDate || undefined}
              onChange={(event) => update('dueDate', event.target.value)}
              aria-invalid={errors.dueDate ? true : undefined}
              aria-describedby={describe('dueDate')}
            />
            <FieldError id="goal-dueDate-error" message={errors.dueDate} />
          </div>
        </div>

        <div className="field">
          <label htmlFor="goal-frequency">Repeat</label>
          <select
            id="goal-frequency"
            value={draft.frequency}
            onChange={(event) => update('frequency', event.target.value as Frequency)}
          >
            {FREQUENCIES.map((frequency) => (
              <option key={frequency} value={frequency}>
                {FREQUENCY[frequency]}
              </option>
            ))}
          </select>
        </div>

        {draft.frequency === 'TIMES_PER_WEEK' && (
          <div className="field">
            <label htmlFor="goal-timesPerWeek">Times per week</label>
            <input
              id="goal-timesPerWeek"
              type="number"
              inputMode="numeric"
              min={1}
              max={7}
              value={draft.timesPerWeek}
              onChange={(event) => update('timesPerWeek', event.target.value)}
              aria-invalid={errors.timesPerWeek ? true : undefined}
              aria-describedby={describe('timesPerWeek')}
            />
            <FieldError id="goal-timesPerWeek-error" message={errors.timesPerWeek} />
          </div>
        )}

        {draft.frequency === 'WEEKDAYS' && (
          <fieldset
            className="field weekdays"
            aria-describedby={errors.weekdays ? 'goal-weekdays-error' : undefined}
          >
            <legend>On these days</legend>
            <div className="weekday-options">
              {WEEKDAYS.map((day) => (
                <label key={day} className="check">
                  <input
                    id={`goal-weekday-${day}`}
                    type="checkbox"
                    checked={draft.weekdays.includes(day)}
                    onChange={(event) => toggleWeekday(day, event.target.checked)}
                  />
                  <span aria-hidden="true">{WEEKDAY[day].short}</span>
                  <span className="sr-only">{WEEKDAY[day].long}</span>
                </label>
              ))}
            </div>
            <FieldError id="goal-weekdays-error" message={errors.weekdays} />
          </fieldset>
        )}

        <fieldset className="field">
          <legend>Who can see it</legend>
          <label className="check">
            <input
              type="radio"
              name="goal-visibility"
              checked={draft.visibility === 'TEAM'}
              onChange={() => update('visibility', 'TEAM')}
            />
            The team
          </label>
          <label className="check">
            <input
              type="radio"
              name="goal-visibility"
              checked={draft.visibility === 'PRIVATE'}
              onChange={() => update('visibility', 'PRIVATE')}
            />
            Only me (teammates see a “Private” bar, not the title)
          </label>
        </fieldset>

        <FormError error={create.error} />
        <button type="submit" className="btn btn--primary btn--block" disabled={create.isPending}>
          {create.isPending ? 'Saving…' : 'Save goal'}
        </button>
      </form>
    </div>
  );
}
