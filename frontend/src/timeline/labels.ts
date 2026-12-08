/**
 * Words and icons for statuses, levels and repeat settings, in one place so
 * every screen uses the same ones (Stage 1 §7.3 "Consistency"). Status is
 * always shown by an icon AND text, never by colour alone (NFR-06).
 */
import type {
  Category,
  Frequency,
  Goal,
  OccurrenceStatus,
  ProofLevel,
  Reaction,
  Weekday,
} from '../api/types';

export const STATUS: Record<OccurrenceStatus, { icon: string; label: string }> = {
  PLANNED: { icon: '○', label: 'planned' },
  COMPLETED: { icon: '✓', label: 'done' },
  MISSED: { icon: '✕', label: 'missed' },
  RESCHEDULED: { icon: '↻', label: 'moved' },
  CANCELLED: { icon: '–', label: 'cancelled' },
};

export const PRIVATE_ICON = '🔒';

export const LEVEL: Record<ProofLevel, { short: string; long: string }> = {
  NOTE_OR_PHOTO: { short: '1 · Note or photo', long: 'Level 1 · note or photo' },
  PHOTO: { short: '2 · Photo', long: 'Level 2 · photo' },
  STAMPED_PHOTO: { short: '3 · In-app photo', long: 'Level 3 · photo taken in the app' },
};

export const CATEGORY: Record<Category, string> = {
  FITNESS: 'Fitness',
  STUDY: 'Study',
  WORK: 'Work',
  HEALTH: 'Health',
  HOME: 'Home',
  OTHER: 'Other',
};

export const WEEKDAY: Record<Weekday, { short: string; long: string }> = {
  MON: { short: 'Mon', long: 'Monday' },
  TUE: { short: 'Tue', long: 'Tuesday' },
  WED: { short: 'Wed', long: 'Wednesday' },
  THU: { short: 'Thu', long: 'Thursday' },
  FRI: { short: 'Fri', long: 'Friday' },
  SAT: { short: 'Sat', long: 'Saturday' },
  SUN: { short: 'Sun', long: 'Sunday' },
};

export const FREQUENCY: Record<Frequency, string> = {
  ONCE: 'Once, by the due date',
  DAILY: 'Every day',
  TIMES_PER_WEEK: 'A number of times a week',
  WEEKDAYS: 'On chosen weekdays',
};

export const REACTION_NAME: Record<Reaction, string> = {
  '👏': 'applause',
  '💪': 'strong',
  '🔥': 'on fire',
  '🎉': 'celebrate',
};

/** "3 times a week", "Mon, Wed, Fri", "Every day", "One-off". */
export function repeatText(
  goal: Pick<Goal, 'frequency' | 'timesPerWeek' | 'weekdays'> | { frequency: Frequency },
): string {
  if (goal.frequency === 'ONCE') {
    return 'One-off';
  }
  if (goal.frequency === 'DAILY') {
    return 'Every day';
  }
  if (goal.frequency === 'TIMES_PER_WEEK') {
    const count = 'timesPerWeek' in goal ? goal.timesPerWeek : null;
    return count ? `${count} ${count === 1 ? 'time' : 'times'} a week` : 'A few times a week';
  }
  const days = 'weekdays' in goal ? goal.weekdays : null;
  return days && days.length > 0 ? days.map((day) => WEEKDAY[day].short).join(', ') : 'Weekly';
}
