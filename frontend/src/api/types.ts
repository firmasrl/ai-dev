/**
 * Types of the YourMove API, version 1. They copy `docs/api-contract.md`
 * one to one: if one changes, change the other in the same commit.
 */

export type Uuid = string;
/** A day without a time: `YYYY-MM-DD`. */
export type IsoDate = string;
/** An ISO 8601 time with a zone, e.g. `2026-12-08T17:05:00Z`. */
export type IsoDateTime = string;

export type Role = 'OWNER' | 'MEMBER';
export type OccurrenceStatus = 'PLANNED' | 'COMPLETED' | 'MISSED' | 'RESCHEDULED' | 'CANCELLED';
export type ProofLevel = 'NOTE_OR_PHOTO' | 'PHOTO' | 'STAMPED_PHOTO';
export type Frequency = 'ONCE' | 'DAILY' | 'TIMES_PER_WEEK' | 'WEEKDAYS';
export type Visibility = 'TEAM' | 'PRIVATE';
export type Category = 'FITNESS' | 'STUDY' | 'WORK' | 'HEALTH' | 'HOME' | 'OTHER';
export type Weekday = 'MON' | 'TUE' | 'WED' | 'THU' | 'FRI' | 'SAT' | 'SUN';
export type Reaction = '👏' | '💪' | '🔥' | '🎉';

export const CATEGORIES: readonly Category[] = [
  'FITNESS',
  'STUDY',
  'WORK',
  'HEALTH',
  'HOME',
  'OTHER',
];
export const WEEKDAYS: readonly Weekday[] = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'];
export const REACTIONS: readonly Reaction[] = ['👏', '💪', '🔥', '🎉'];

/** Limits from the contract and `backend/app/domain`. */
export const LIMITS = {
  displayName: 40,
  passwordMin: 10,
  passwordMax: 128,
  teamName: 80,
  goalTitle: 80,
  note: 500,
  message: 280,
  timelineDays: 42,
} as const;

export interface TeamRef {
  id: Uuid;
  name: string;
  role: Role;
}

export interface Me {
  id: Uuid;
  email: string;
  displayName: string;
  timeZone: string;
  teams: TeamRef[];
}

export interface Member {
  id: Uuid;
  displayName: string;
  role: Role;
}

export interface TimelineItem {
  id: Uuid;
  goalId: Uuid;
  memberId: Uuid;
  /** Null for someone else's private goal. */
  title: string | null;
  category: Category | null;
  visibility: Visibility;
  frequency: Frequency;
  availableFrom: IsoDate;
  scheduledDate: IsoDate;
  status: OccurrenceStatus;
  completedAt: IsoDateTime | null;
  proofLevel: ProofLevel | null;
}

export interface Timeline {
  team: { id: Uuid; name: string };
  from: IsoDate;
  to: IsoDate;
  today: IsoDate;
  members: Member[];
  items: TimelineItem[];
}

export interface ProofPhoto {
  url: string;
  expiresAt: IsoDateTime;
  capturedAt: IsoDateTime | null;
  capturedInApp: boolean;
}

export interface Completion {
  id: Uuid;
  occurrenceId: Uuid;
  proofLevel: ProofLevel;
  completedAt: IsoDateTime;
  receivedAt: IsoDateTime;
  wasOffline: boolean;
  note: string | null;
  photo: ProofPhoto | null;
}

export interface Encouragement {
  id: Uuid;
  occurrenceId: Uuid;
  author: { id: Uuid; displayName: string };
  kind: 'TEXT' | 'REACTION';
  text: string | null;
  emoji: Reaction | null;
  createdAt: IsoDateTime;
}

export interface Goal {
  id: Uuid;
  title: string;
  category: Category;
  visibility: Visibility;
  frequency: Frequency;
  timesPerWeek: number | null;
  weekdays: Weekday[] | null;
  startDate: IsoDate;
  dueDate: IsoDate;
}

export interface OccurrenceDetail {
  occurrence: TimelineItem;
  teamId: Uuid;
  owner: Member;
  goal: Goal;
  completion: Completion | null;
  encouragements: Encouragement[];
}

// ---------------------------------------------------------------- requests

export interface RegisterRequest {
  email: string;
  password: string;
  displayName: string;
  timeZone: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface CreateGoalRequest {
  title: string;
  category: Category;
  startDate: IsoDate;
  dueDate: IsoDate;
  frequency: Frequency;
  timesPerWeek: number | null;
  weekdays: Weekday[] | null;
  visibility: Visibility;
}

export interface CompletionRequest {
  clientRequestId: Uuid;
  proofLevel: ProofLevel;
  completedAt: IsoDateTime;
  note?: string;
  photo?: File;
  photoCapturedAt?: IsoDateTime;
  photoCapturedInApp?: boolean;
}

export type EncouragementRequest =
  { kind: 'TEXT'; text: string } | { kind: 'REACTION'; emoji: Reaction };

// ---------------------------------------------------------------- responses

export interface InviteCreated {
  code: string;
  url: string;
  expiresAt: IsoDateTime;
}

export interface RedeemResult {
  result: 'JOINED' | 'ALREADY_MEMBER';
  team: TeamRef;
}

export interface GoalCreated {
  goal: Goal;
  occurrenceCount: number;
}

export interface CompletionResult {
  completion: Completion;
  occurrence: TimelineItem;
}
