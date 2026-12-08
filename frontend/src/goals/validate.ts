/**
 * Checks for the goal editor, the same rules as the back end's GoalPlan and
 * RecurrenceRule (backend/app/domain/goals.py, recurrence.py). The server
 * checks them again; these give the member the answer before sending.
 */
import { LIMITS, type CreateGoalRequest, type Frequency, type Weekday } from '../api/types';
import { isIsoDate } from '../lib/dates';
import { textLength } from '../lib/text';

export interface GoalDraft {
  title: string;
  category: CreateGoalRequest['category'];
  startDate: string;
  dueDate: string;
  frequency: Frequency;
  timesPerWeek: string;
  weekdays: Weekday[];
  visibility: CreateGoalRequest['visibility'];
}

export type GoalErrors = Partial<
  Record<'title' | 'startDate' | 'dueDate' | 'timesPerWeek' | 'weekdays', string>
>;

export function validateGoal(draft: GoalDraft): GoalErrors {
  const errors: GoalErrors = {};
  const title = draft.title.trim();
  if (!title) {
    errors.title = 'Give the goal a title.';
  } else if (textLength(title) > LIMITS.goalTitle) {
    errors.title = `A goal title can have at most ${LIMITS.goalTitle} characters.`;
  }
  if (!isIsoDate(draft.startDate)) {
    errors.startDate = 'Choose a start date.';
  }
  if (!isIsoDate(draft.dueDate)) {
    errors.dueDate = 'Choose a due date.';
  } else if (isIsoDate(draft.startDate) && draft.dueDate < draft.startDate) {
    errors.dueDate = 'The due date cannot be before the start date.';
  }
  if (draft.frequency === 'TIMES_PER_WEEK') {
    const count = Number(draft.timesPerWeek);
    if (!Number.isInteger(count) || count < 1 || count > 7) {
      errors.timesPerWeek = 'Choose between 1 and 7 times per week.';
    }
  }
  if (draft.frequency === 'WEEKDAYS' && draft.weekdays.length === 0) {
    errors.weekdays = 'Choose at least one weekday.';
  }
  return errors;
}

/** The request body of contract §3.11. Call only when validateGoal found nothing. */
export function toCreateGoalRequest(draft: GoalDraft): CreateGoalRequest {
  return {
    title: draft.title.trim(),
    category: draft.category,
    startDate: draft.startDate,
    dueDate: draft.dueDate,
    frequency: draft.frequency,
    timesPerWeek: draft.frequency === 'TIMES_PER_WEEK' ? Number(draft.timesPerWeek) : null,
    weekdays: draft.frequency === 'WEEKDAYS' ? draft.weekdays : null,
    visibility: draft.visibility,
  };
}
