/**
 * An in-memory fake of the YourMove API v1 (docs/api-contract.md).
 *
 * The screens are built while the real back end is still being written, so
 * this fake answers every endpoint of the contract with the same JSON shapes,
 * status codes and `{ detail }` errors. It is used in three places:
 *   - Vitest: `createFakeFetch(fake)` replaces `fetch`;
 *   - `npm run dev:mock`: the same, in the browser (src/mocks/browser.ts);
 *   - Playwright: `page.route` hands each `/v1` request to the fake (e2e/support).
 *
 * It is NOT the business logic. The rules it checks are copied from the
 * contract so the screens' error paths can be tried; the back end's
 * `app/domain` stays the source of truth. Simplifications: one time zone (the
 * device's), no 72-hour offline rule, and its own "times per week" spread.
 */
import type {
  Category,
  Completion,
  Encouragement,
  Frequency,
  Goal,
  IsoDate,
  Me,
  Member,
  OccurrenceStatus,
  ProofLevel,
  Reaction,
  Role,
  TeamRef,
  TimelineItem,
  Visibility,
  Weekday,
} from '../api/types';
import { CATEGORIES, LIMITS, REACTIONS, WEEKDAYS } from '../api/types';
import {
  addDays,
  daysBetween,
  isIsoDate,
  startOfWeek,
  toIsoDate,
  weekdayIndex,
} from '../lib/dates';
import { textLength } from '../lib/text';
import { uuidV4 } from '../lib/uuid';

// ------------------------------------------------------------------ transport types

/** The part of FormData the fake reads; browser, jsdom and Node FormData all have it. */
export interface FormLike {
  get(name: string): unknown;
}

export interface FakeRequest {
  method: string;
  url: URL;
  json?: unknown;
  form?: FormLike;
}

export interface FakeResponse {
  status: number;
  body?: unknown;
}

// ------------------------------------------------------------------ stored rows

interface UserRow {
  id: string;
  email: string;
  /** Null for the seeded personas: they cannot log in with a password. */
  password: string | null;
  displayName: string;
  timeZone: string;
}

interface TeamRow {
  id: string;
  name: string;
  members: Map<string, Role>;
}

interface InviteRow {
  code: string;
  teamId: string;
  expiresAt: Date;
  usedBy: string | null;
}

interface GoalRow extends Goal {
  teamId: string;
  ownerId: string;
}

interface OccurrenceRow {
  id: string;
  goalId: string;
  memberId: string;
  availableFrom: IsoDate;
  scheduledDate: IsoDate;
  status: OccurrenceStatus;
}

interface CompletionRow extends Completion {
  clientRequestId: string;
}

class HttpError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

const MAX_MEMBERS = 8;
const INVITE_DAYS = 7;
const CLOCK_TOLERANCE_MS = 5 * 60_000;
const PHOTO_MAX_BYTES = 10 * 1024 * 1024;
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const PROOF_LEVELS: readonly ProofLevel[] = ['NOTE_OR_PHOTO', 'PHOTO', 'STAMPED_PHOTO'];
const FREQUENCIES: readonly Frequency[] = ['ONCE', 'DAILY', 'TIMES_PER_WEEK', 'WEEKDAYS'];

export interface FakeApiOptions {
  /** Load the "Weekly Movers" team (Alex, Sam, Jo). Default true. */
  seed?: boolean;
  /** Start logged in as Alex. Default true when seeded. */
  signedIn?: boolean;
  now?: () => Date;
}

export interface Personas {
  alex: UserRow;
  sam: UserRow;
  jo: UserRow;
  team: TeamRow;
}

export class FakeApi {
  readonly users = new Map<string, UserRow>();
  readonly teams = new Map<string, TeamRow>();
  readonly invites = new Map<string, InviteRow>();
  readonly goals = new Map<string, GoalRow>();
  readonly occurrences = new Map<string, OccurrenceRow>();
  readonly completions = new Map<string, CompletionRow>(); // by occurrence id
  readonly encouragements: Encouragement[] = [];
  /** Every request the fake received, for assertions in tests. */
  readonly log: { method: string; path: string; json?: unknown; form?: Record<string, string> }[] =
    [];
  /** Stands in for the httpOnly session cookie. */
  sessionUserId: string | null = null;
  readonly personas: Personas | null = null;
  readonly now: () => Date;

  constructor(options: FakeApiOptions = {}) {
    this.now = options.now ?? (() => new Date());
    if (options.seed ?? true) {
      this.personas = this.seedWeeklyMovers();
      if (options.signedIn ?? true) {
        this.sessionUserId = this.personas.alex.id;
      }
    }
  }

  today(): IsoDate {
    return toIsoDate(this.now());
  }

  // ---------------------------------------------------------------- test helpers

  addUser(fields: { email: string; displayName: string; password?: string | null }): UserRow {
    const user: UserRow = {
      id: uuidV4(),
      email: fields.email.toLowerCase(),
      password: fields.password ?? null,
      displayName: fields.displayName,
      timeZone: 'Europe/Kyiv',
    };
    this.users.set(user.id, user);
    return user;
  }

  addTeam(name: string, ownerId: string): TeamRow {
    const team: TeamRow = { id: uuidV4(), name, members: new Map([[ownerId, 'OWNER']]) };
    this.teams.set(team.id, team);
    return team;
  }

  addInvite(teamId: string, expiresAt?: Date): InviteRow {
    const invite: InviteRow = {
      code: inviteCode(),
      teamId,
      expiresAt: expiresAt ?? new Date(this.now().getTime() + INVITE_DAYS * 86_400_000),
      usedBy: null,
    };
    this.invites.set(invite.code, invite);
    return invite;
  }

  addGoal(fields: Omit<GoalRow, 'id'>): GoalRow {
    const goal: GoalRow = { ...fields, id: uuidV4() };
    this.goals.set(goal.id, goal);
    for (const [availableFrom, scheduledDate] of planDays(goal)) {
      const occurrence: OccurrenceRow = {
        id: uuidV4(),
        goalId: goal.id,
        memberId: goal.ownerId,
        availableFrom,
        scheduledDate,
        status: 'PLANNED',
      };
      this.occurrences.set(occurrence.id, occurrence);
    }
    return goal;
  }

  occurrencesOf(goalId: string): OccurrenceRow[] {
    return [...this.occurrences.values()]
      .filter((occurrence) => occurrence.goalId === goalId)
      .sort((a, b) => a.scheduledDate.localeCompare(b.scheduledDate));
  }

  // ---------------------------------------------------------------- entry point

  async handle(request: FakeRequest): Promise<FakeResponse> {
    this.log.push({
      method: request.method,
      path: request.url.pathname + request.url.search,
      json: request.json,
      form: request.form ? formSnapshot(request.form) : undefined,
    });
    try {
      return await this.route(request);
    } catch (error) {
      if (error instanceof HttpError) {
        return { status: error.status, body: { detail: error.message } };
      }
      throw error;
    }
  }

  private async route(request: FakeRequest): Promise<FakeResponse> {
    const { method } = request;
    const path = request.url.pathname.replace(/\/+$/, '');
    let match: RegExpMatchArray | null;

    if (method === 'GET' && path === '/v1/health') {
      return { status: 200, body: { status: 'ok', version: 'fake' } };
    }
    if (method === 'POST' && path === '/v1/auth/register') return this.register(request.json);
    if (method === 'POST' && path === '/v1/auth/login') return this.login(request.json);
    if (method === 'POST' && path === '/v1/auth/logout') {
      this.sessionUserId = null;
      return { status: 204 };
    }
    if (method === 'GET' && path === '/v1/me') {
      return { status: 200, body: this.meOf(this.requireUser()) };
    }
    if (method === 'POST' && path === '/v1/teams') return this.createTeam(request.json);
    if (method === 'GET' && (match = path.match(/^\/v1\/teams\/([^/]+)\/members$/))) {
      return this.listMembers(match[1]);
    }
    if (method === 'POST' && (match = path.match(/^\/v1\/teams\/([^/]+)\/invites$/))) {
      return this.createInvite(match[1]);
    }
    if (method === 'POST' && (match = path.match(/^\/v1\/invites\/([^/]+)\/redeem$/))) {
      return this.redeem(decodeURIComponent(match[1]));
    }
    if (method === 'GET' && (match = path.match(/^\/v1\/teams\/([^/]+)\/timeline$/))) {
      return this.timeline(match[1], request.url.searchParams);
    }
    if (method === 'POST' && (match = path.match(/^\/v1\/teams\/([^/]+)\/goals$/))) {
      return this.createGoal(match[1], request.json);
    }
    if (method === 'GET' && (match = path.match(/^\/v1\/occurrences\/([^/]+)$/))) {
      return this.occurrenceDetail(match[1]);
    }
    if (method === 'POST' && (match = path.match(/^\/v1\/occurrences\/([^/]+)\/completion$/))) {
      return this.complete(match[1], request.form);
    }
    if (method === 'POST' && (match = path.match(/^\/v1\/occurrences\/([^/]+)\/encouragements$/))) {
      return this.encourage(match[1], request.json);
    }
    throw new HttpError(404, 'Not Found');
  }

  // ---------------------------------------------------------------- accounts

  private register(body: unknown): FakeResponse {
    const input = asObject(body);
    const email = String(input.email ?? '')
      .trim()
      .toLowerCase();
    const password = String(input.password ?? '');
    const displayName = String(input.displayName ?? '').trim();
    const timeZone = String(input.timeZone ?? '').trim() || 'UTC';
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || email.length > 254) {
      throw new HttpError(422, 'Enter a valid email address.');
    }
    if (password.length < LIMITS.passwordMin || password.length > LIMITS.passwordMax) {
      throw new HttpError(422, `A password has ${LIMITS.passwordMin} to 128 characters.`);
    }
    if (!displayName || textLength(displayName) > LIMITS.displayName) {
      throw new HttpError(422, 'A display name has 1 to 40 characters.');
    }
    if ([...this.users.values()].some((user) => user.email === email)) {
      throw new HttpError(409, 'An account with this email already exists.');
    }
    const user = this.addUser({ email, displayName, password });
    user.timeZone = timeZone;
    this.sessionUserId = user.id;
    return { status: 201, body: this.meOf(user) };
  }

  private login(body: unknown): FakeResponse {
    const input = asObject(body);
    const email = String(input.email ?? '')
      .trim()
      .toLowerCase();
    const user = [...this.users.values()].find((candidate) => candidate.email === email);
    if (!user || user.password === null || user.password !== input.password) {
      throw new HttpError(401, 'Email or password is incorrect.');
    }
    this.sessionUserId = user.id;
    return { status: 200, body: this.meOf(user) };
  }

  private requireUser(): UserRow {
    const user = this.sessionUserId ? this.users.get(this.sessionUserId) : undefined;
    if (!user) {
      throw new HttpError(401, 'Please log in.');
    }
    return user;
  }

  private meOf(user: UserRow): Me {
    const teams: TeamRef[] = [...this.teams.values()]
      .filter((team) => team.members.has(user.id))
      .map((team) => ({ id: team.id, name: team.name, role: team.members.get(user.id)! }));
    const { id, email, displayName, timeZone } = user;
    return { id, email, displayName, timeZone, teams };
  }

  // ---------------------------------------------------------------- teams and invites

  private requireMember(teamId: string, user: UserRow): TeamRow {
    const team = this.teams.get(teamId);
    if (!team) {
      throw new HttpError(404, 'Not Found');
    }
    if (!team.members.has(user.id)) {
      throw new HttpError(403, 'You are not a member of this team.');
    }
    return team;
  }

  private membersOf(team: TeamRow): Member[] {
    return [...team.members.entries()]
      .map(([id, role]) => ({ id, role, displayName: this.users.get(id)!.displayName }))
      .sort((a, b) => a.displayName.localeCompare(b.displayName));
  }

  private createTeam(body: unknown): FakeResponse {
    const user = this.requireUser();
    const name = String(asObject(body).name ?? '').trim();
    if (!name) {
      throw new HttpError(422, 'Give the team a name.');
    }
    if (textLength(name) > LIMITS.teamName) {
      throw new HttpError(422, 'A team name can have at most 80 characters.');
    }
    const team = this.addTeam(name, user.id);
    return { status: 201, body: { id: team.id, name: team.name, role: 'OWNER' } };
  }

  private listMembers(teamId: string): FakeResponse {
    const team = this.requireMember(teamId, this.requireUser());
    return { status: 200, body: { members: this.membersOf(team) } };
  }

  private createInvite(teamId: string): FakeResponse {
    const user = this.requireUser();
    const team = this.requireMember(teamId, user);
    if (team.members.get(user.id) !== 'OWNER') {
      throw new HttpError(403, 'Only the team owner can invite people.');
    }
    const invite = this.addInvite(team.id);
    return {
      status: 201,
      body: {
        code: invite.code,
        url: `/join/${invite.code}`,
        expiresAt: invite.expiresAt.toISOString(),
      },
    };
  }

  private redeem(code: string): FakeResponse {
    const user = this.requireUser();
    const invite = this.invites.get(code);
    const gone = new HttpError(410, 'This invite has expired. Ask for a new link.');
    if (!invite) {
      throw gone;
    }
    const team = this.teams.get(invite.teamId)!;
    const teamRef = (role: Role): TeamRef => ({ id: team.id, name: team.name, role });
    if (team.members.has(user.id)) {
      return {
        status: 200,
        body: { result: 'ALREADY_MEMBER', team: teamRef(team.members.get(user.id)!) },
      };
    }
    if (invite.usedBy !== null || this.now() >= invite.expiresAt) {
      throw gone;
    }
    if (team.members.size >= MAX_MEMBERS) {
      throw new HttpError(409, `This team is full (${MAX_MEMBERS} members).`);
    }
    team.members.set(user.id, 'MEMBER');
    invite.usedBy = user.id;
    return { status: 200, body: { result: 'JOINED', team: teamRef('MEMBER') } };
  }

  // ---------------------------------------------------------------- timeline and detail

  private statusOf(occurrence: OccurrenceRow): OccurrenceStatus {
    // Contract §3.9: still PLANNED after its day has ended counts as MISSED.
    if (occurrence.status === 'PLANNED' && occurrence.scheduledDate < this.today()) {
      return 'MISSED';
    }
    return occurrence.status;
  }

  private itemOf(occurrence: OccurrenceRow, viewer: UserRow): TimelineItem {
    const goal = this.goals.get(occurrence.goalId)!;
    const completion = this.completions.get(occurrence.id) ?? null;
    const hidden = goal.visibility === 'PRIVATE' && goal.ownerId !== viewer.id;
    return {
      id: occurrence.id,
      goalId: goal.id,
      memberId: occurrence.memberId,
      title: hidden ? null : goal.title,
      category: hidden ? null : goal.category,
      visibility: goal.visibility,
      frequency: goal.frequency,
      availableFrom: occurrence.availableFrom,
      scheduledDate: occurrence.scheduledDate,
      status: this.statusOf(occurrence),
      completedAt: hidden || !completion ? null : completion.completedAt,
      proofLevel: hidden || !completion ? null : completion.proofLevel,
    };
  }

  private timeline(teamId: string, query: URLSearchParams): FakeResponse {
    const user = this.requireUser();
    const team = this.requireMember(teamId, user);
    const from = query.get('from') ?? '';
    const to = query.get('to') ?? '';
    if (!isIsoDate(from) || !isIsoDate(to)) {
      throw new HttpError(422, 'Give the dates as YYYY-MM-DD.');
    }
    if (to < from) {
      throw new HttpError(422, 'The end date cannot be before the start date.');
    }
    if (daysBetween(from, to) + 1 > LIMITS.timelineDays) {
      throw new HttpError(422, 'The timeline shows at most 42 days at a time.');
    }
    const items = [...this.occurrences.values()]
      .filter((occurrence) => this.goals.get(occurrence.goalId)!.teamId === team.id)
      .filter((occurrence) => occurrence.status !== 'CANCELLED')
      .filter((occurrence) => occurrence.availableFrom <= to && occurrence.scheduledDate >= from)
      .map((occurrence) => this.itemOf(occurrence, user))
      .sort(
        (a, b) =>
          a.scheduledDate.localeCompare(b.scheduledDate) ||
          (a.title ?? '').localeCompare(b.title ?? ''),
      );
    return {
      status: 200,
      body: {
        team: { id: team.id, name: team.name },
        from,
        to,
        today: this.today(),
        members: this.membersOf(team),
        items,
      },
    };
  }

  private visibleOccurrence(occurrenceId: string, user: UserRow) {
    const occurrence = this.occurrences.get(occurrenceId);
    if (!occurrence) {
      throw new HttpError(404, 'Not Found');
    }
    const goal = this.goals.get(occurrence.goalId)!;
    const team = this.requireMember(goal.teamId, user);
    if (goal.visibility === 'PRIVATE' && goal.ownerId !== user.id) {
      throw new HttpError(403, 'This goal is private.');
    }
    return { occurrence, goal, team };
  }

  private occurrenceDetail(occurrenceId: string): FakeResponse {
    const user = this.requireUser();
    const { occurrence, goal, team } = this.visibleOccurrence(occurrenceId, user);
    const owner = this.membersOf(team).find((member) => member.id === occurrence.memberId)!;
    return {
      status: 200,
      body: {
        occurrence: this.itemOf(occurrence, user),
        teamId: team.id,
        owner,
        goal: publicGoal(goal),
        completion: this.completionBody(occurrence.id),
        encouragements: this.encouragements.filter((item) => item.occurrenceId === occurrence.id),
      },
    };
  }

  private completionBody(occurrenceId: string): Completion | null {
    const row = this.completions.get(occurrenceId);
    if (!row) {
      return null;
    }
    const { id, occurrenceId: occurrence, proofLevel, completedAt, receivedAt, wasOffline } = row;
    return {
      id,
      occurrenceId: occurrence,
      proofLevel,
      completedAt,
      receivedAt,
      wasOffline,
      note: row.note,
      photo: row.photo,
    };
  }

  // ---------------------------------------------------------------- goals

  private createGoal(teamId: string, body: unknown): FakeResponse {
    const user = this.requireUser();
    const team = this.requireMember(teamId, user);
    const input = asObject(body);
    const title = String(input.title ?? '').trim();
    if (!title) {
      throw new HttpError(422, 'Give the goal a title.');
    }
    if (textLength(title) > LIMITS.goalTitle) {
      throw new HttpError(422, 'A goal title can have at most 80 characters.');
    }
    const category = input.category as Category;
    if (!CATEGORIES.includes(category)) {
      throw new HttpError(422, 'Choose a category.');
    }
    const startDate = String(input.startDate ?? '');
    const dueDate = String(input.dueDate ?? '');
    if (!isIsoDate(startDate) || !isIsoDate(dueDate)) {
      throw new HttpError(422, 'Give the dates as YYYY-MM-DD.');
    }
    if (dueDate < startDate) {
      throw new HttpError(422, 'The due date cannot be before the start date.');
    }
    const frequency = input.frequency as Frequency;
    if (!FREQUENCIES.includes(frequency)) {
      throw new HttpError(422, 'Choose how often the goal repeats.');
    }
    const timesPerWeek = input.timesPerWeek ?? null;
    const weekdays = input.weekdays ?? null;
    if (frequency === 'TIMES_PER_WEEK') {
      if (typeof timesPerWeek !== 'number' || timesPerWeek < 1 || timesPerWeek > 7) {
        throw new HttpError(422, 'Choose between 1 and 7 times per week.');
      }
    } else if (timesPerWeek !== null) {
      throw new HttpError(422, "Only the 'times per week' setting takes a count.");
    }
    if (frequency === 'WEEKDAYS') {
      if (
        !Array.isArray(weekdays) ||
        weekdays.length === 0 ||
        !weekdays.every((day) => WEEKDAYS.includes(day as Weekday))
      ) {
        throw new HttpError(422, 'Choose at least one weekday.');
      }
    } else if (weekdays !== null) {
      throw new HttpError(422, "Only the 'chosen weekdays' setting takes weekdays.");
    }
    const visibility = input.visibility as Visibility;
    if (visibility !== 'TEAM' && visibility !== 'PRIVATE') {
      throw new HttpError(422, 'Choose who can see the goal.');
    }
    const goal = this.addGoal({
      teamId: team.id,
      ownerId: user.id,
      title,
      category,
      startDate,
      dueDate,
      frequency,
      timesPerWeek: timesPerWeek as number | null,
      weekdays: weekdays as Weekday[] | null,
      visibility,
    });
    return {
      status: 201,
      body: { goal: publicGoal(goal), occurrenceCount: this.occurrencesOf(goal.id).length },
    };
  }

  // ---------------------------------------------------------------- completion (W2)

  private async complete(occurrenceId: string, form: FormLike | undefined): Promise<FakeResponse> {
    const user = this.requireUser();
    if (!form) {
      throw new HttpError(422, 'Send the completion as multipart form data.');
    }
    const { occurrence } = this.visibleOccurrence(occurrenceId, user);
    if (occurrence.memberId !== user.id) {
      throw new HttpError(403, 'Only the member this goal is planned for can complete it.');
    }
    const field = (name: string) => {
      const value = form.get(name);
      return typeof value === 'string' ? value : null;
    };
    const clientRequestId = field('clientRequestId');
    if (!clientRequestId) {
      throw new HttpError(422, 'A completion needs a clientRequestId.');
    }
    const existing = this.completions.get(occurrence.id);
    if (existing) {
      if (existing.clientRequestId === clientRequestId) {
        // IT-02: the same request again gives the first answer again.
        return {
          status: 200,
          body: {
            completion: this.completionBody(occurrence.id),
            occurrence: this.itemOf(occurrence, user),
          },
        };
      }
      throw new HttpError(409, 'This goal is already completed.');
    }
    const status = this.statusOf(occurrence);
    if (status === 'MISSED') {
      throw new HttpError(422, 'This day has ended. Plan a comeback instead.');
    }
    if (status !== 'PLANNED') {
      throw new HttpError(422, `A ${status.toLowerCase()} occurrence cannot be completed.`);
    }

    const level = field('proofLevel') as ProofLevel;
    if (!PROOF_LEVELS.includes(level)) {
      throw new HttpError(422, 'Choose a proof level.');
    }
    const completedAt = parseZonedTime(field('completedAt'), 'completedAt');
    const now = this.now();
    if (completedAt.getTime() > now.getTime() + CLOCK_TOLERANCE_MS) {
      throw new HttpError(422, "The phone's clock is ahead of the server. Check the phone's time.");
    }
    const day = toIsoDate(completedAt);
    if (day > occurrence.scheduledDate) {
      throw new HttpError(422, 'This day has ended. Plan a comeback instead.');
    }
    if (day < occurrence.availableFrom) {
      throw new HttpError(422, 'This goal is not due yet.');
    }

    const note = field('note')?.trim() || null;
    if (note && textLength(note) > LIMITS.note) {
      throw new HttpError(422, 'A note can have at most 500 characters.');
    }
    const photoValue = form.get('photo');
    const photo = isBlob(photoValue) ? photoValue : null;
    if (photo && !PHOTO_TYPES.includes(photo.type)) {
      throw new HttpError(422, 'The photo must be a JPEG, PNG or WebP image.');
    }
    if (photo && photo.size > PHOTO_MAX_BYTES) {
      throw new HttpError(422, 'The photo can be at most 10 MB.');
    }
    const capturedInApp = field('photoCapturedInApp') === 'true';
    const capturedAtText = field('photoCapturedAt');
    const capturedAt = capturedAtText ? parseZonedTime(capturedAtText, 'photoCapturedAt') : null;

    if (level === 'NOTE_OR_PHOTO' && !note && !photo) {
      throw new HttpError(422, 'Add a note or a photo as proof.');
    }
    if (level === 'PHOTO' && !photo) {
      throw new HttpError(422, 'This level needs a photo.');
    }
    if (
      level === 'STAMPED_PHOTO' &&
      !(
        photo &&
        capturedInApp &&
        capturedAt &&
        capturedAt.getTime() <= completedAt.getTime() + CLOCK_TOLERANCE_MS
      )
    ) {
      throw new HttpError(422, 'This level needs a photo taken in the app.');
    }

    const receivedAt = now.toISOString();
    const row: CompletionRow = {
      id: uuidV4(),
      occurrenceId: occurrence.id,
      proofLevel: level,
      completedAt: completedAt.toISOString(),
      receivedAt,
      wasOffline: false,
      note,
      photo: photo
        ? {
            url: await blobToDataUrl(photo),
            expiresAt: new Date(now.getTime() + 10 * 60_000).toISOString(),
            capturedAt: capturedAt ? capturedAt.toISOString() : null,
            capturedInApp,
          }
        : null,
      clientRequestId,
    };
    this.completions.set(occurrence.id, row);
    occurrence.status = 'COMPLETED';
    return {
      status: 201,
      body: {
        completion: this.completionBody(occurrence.id),
        occurrence: this.itemOf(occurrence, user),
      },
    };
  }

  // ---------------------------------------------------------------- encouragement (W3)

  private encourage(occurrenceId: string, body: unknown): FakeResponse {
    const user = this.requireUser();
    const { occurrence, goal } = this.visibleOccurrence(occurrenceId, user);
    if (goal.ownerId === user.id || occurrence.memberId === user.id) {
      throw new HttpError(403, "Encouragement is for teammates' goals.");
    }
    if (this.statusOf(occurrence) !== 'COMPLETED') {
      throw new HttpError(422, 'You can encourage a goal once it is completed.');
    }
    const input = asObject(body);
    let text: string | null = null;
    let emoji: Reaction | null = null;
    if (input.kind === 'TEXT') {
      text = String(input.text ?? '').trim();
      if (!text) {
        throw new HttpError(422, 'Write a message first.');
      }
      if (textLength(text) > LIMITS.message) {
        throw new HttpError(422, 'A message can have at most 280 characters.');
      }
    } else if (input.kind === 'REACTION') {
      if (!REACTIONS.includes(input.emoji as Reaction)) {
        throw new HttpError(422, 'Choose one of the reactions.');
      }
      emoji = input.emoji as Reaction;
    } else {
      throw new HttpError(422, 'Send a reaction or a text message.');
    }
    const encouragement: Encouragement = {
      id: uuidV4(),
      occurrenceId: occurrence.id,
      author: { id: user.id, displayName: user.displayName },
      kind: input.kind,
      text,
      emoji,
      createdAt: this.now().toISOString(),
    };
    this.encouragements.push(encouragement);
    return { status: 201, body: encouragement };
  }

  // ---------------------------------------------------------------- demo data

  /**
   * The fictional team from the Stage 1 wireframes: "Weekly Movers" with Alex
   * (the member using the app), Sam and Jo. Dates are set around today, so the
   * current week always has done, missed and planned goals.
   */
  private seedWeeklyMovers(): Personas {
    const today = this.today();
    const monday = startOfWeek(today);
    const alex = this.addUser({ email: 'alex@example.test', displayName: 'Alex' });
    const sam = this.addUser({ email: 'sam@example.test', displayName: 'Sam' });
    const jo = this.addUser({ email: 'jo@example.test', displayName: 'Jo' });
    sam.timeZone = 'Europe/Warsaw';
    jo.timeZone = 'Europe/London';
    const team = this.addTeam('Weekly Movers', alex.id);
    team.members.set(sam.id, 'MEMBER');
    team.members.set(jo.id, 'MEMBER');

    const base = {
      teamId: team.id,
      timesPerWeek: null,
      weekdays: null,
      visibility: 'TEAM' as const,
    };
    const longRun = { startDate: addDays(monday, -7), dueDate: addDays(monday, 27) };

    const alexGym = this.addGoal({
      ...base,
      ...longRun,
      ownerId: alex.id,
      title: 'Gym',
      category: 'FITNESS',
      frequency: 'WEEKDAYS',
      weekdays: ['MON', 'WED', 'FRI'],
    });
    const alexRead = this.addGoal({
      ...base,
      ownerId: alex.id,
      title: 'Read 20 pages',
      category: 'STUDY',
      frequency: 'DAILY',
      startDate: monday,
      dueDate: addDays(monday, 27),
    });
    this.addGoal({
      ...base,
      ownerId: alex.id,
      title: 'Study – Chapter 5',
      category: 'STUDY',
      frequency: 'ONCE',
      startDate: monday,
      dueDate: addDays(today, 2),
    });
    const samGym = this.addGoal({
      ...base,
      ...longRun,
      ownerId: sam.id,
      title: 'Gym',
      category: 'FITNESS',
      frequency: 'TIMES_PER_WEEK',
      timesPerWeek: 3,
    });
    const samJobs = this.addGoal({
      ...base,
      ...longRun,
      ownerId: sam.id,
      title: 'Job applications',
      category: 'WORK',
      frequency: 'WEEKDAYS',
      weekdays: ['TUE', 'THU'],
    });
    const joRun = this.addGoal({
      ...base,
      ...longRun,
      ownerId: jo.id,
      title: 'Run',
      category: 'FITNESS',
      frequency: 'WEEKDAYS',
      weekdays: ['TUE', 'SAT'],
    });
    const joPrivate = this.addGoal({
      ...base,
      ownerId: jo.id,
      title: 'Doctor appointment',
      category: 'HEALTH',
      frequency: 'ONCE',
      visibility: 'PRIVATE',
      startDate: addDays(monday, 2),
      dueDate: addDays(monday, 3),
    });
    this.addGoal({
      ...base,
      ownerId: jo.id,
      title: 'Paint the hallway',
      category: 'HOME',
      frequency: 'ONCE',
      startDate: addDays(monday, 5),
      dueDate: addDays(monday, 6),
    });

    // Past sessions: most done, some missed (Alex's Wednesday gym, every third day of reading).
    const completePast = (goal: GoalRow, skip: (day: IsoDate) => boolean = () => false) => {
      for (const occurrence of this.occurrencesOf(goal.id)) {
        if (occurrence.scheduledDate < today && !skip(occurrence.scheduledDate)) {
          this.seedCompletion(occurrence, { note: 'Done.' });
        }
      }
    };
    completePast(alexGym, (day) => weekdayIndex(day) === 2);
    completePast(alexRead, (day) => daysBetween(monday, day) % 3 === 2);
    completePast(samJobs);
    completePast(joRun);
    completePast(joPrivate);

    // Sam's first gym session this week is done with an in-app photo and has
    // encouragement, as in wireframe W3 ("Gym · Sam").
    for (const occurrence of this.occurrencesOf(samGym.id)) {
      if (occurrence.scheduledDate < monday) {
        this.seedCompletion(occurrence, { note: 'Done.' });
      }
    }
    const samThisWeek = this.occurrencesOf(samGym.id).find(
      (occurrence) => occurrence.scheduledDate >= monday && occurrence.scheduledDate <= today,
    );
    if (samThisWeek) {
      const completion = this.seedCompletion(samThisWeek, {
        note: 'Leg day done, felt good 💪',
        level: 'STAMPED_PHOTO',
        photo: true,
      });
      const at = (minutes: number) =>
        new Date(new Date(completion.completedAt).getTime() + minutes * 60_000).toISOString();
      const say = (author: UserRow, fields: Partial<Encouragement>, minutes: number) =>
        this.encouragements.push({
          id: uuidV4(),
          occurrenceId: samThisWeek.id,
          author: { id: author.id, displayName: author.displayName },
          kind: 'TEXT',
          text: null,
          emoji: null,
          createdAt: at(minutes),
          ...fields,
        });
      say(jo, { kind: 'REACTION', emoji: '👏' }, 3);
      say(jo, { text: 'Nice one, Sam!' }, 4);
      say(alex, { kind: 'REACTION', emoji: '🔥' }, 10);
      say(alex, { text: 'Inspired. Going tomorrow morning.' }, 11);
    }
    return { alex, sam, jo, team };
  }

  private seedCompletion(
    occurrence: OccurrenceRow,
    options: { note: string; level?: ProofLevel; photo?: boolean },
  ): CompletionRow {
    // 18:05 on its day, or a little before now if that is still to come.
    const evening = new Date(`${occurrence.scheduledDate}T18:05:00`);
    const startOfToday = new Date(`${this.today()}T00:00:00`);
    const completedAt =
      evening < this.now()
        ? evening
        : new Date(Math.max(startOfToday.getTime(), this.now().getTime() - 60 * 60_000));
    const row: CompletionRow = {
      id: uuidV4(),
      occurrenceId: occurrence.id,
      proofLevel: options.level ?? 'NOTE_OR_PHOTO',
      completedAt: completedAt.toISOString(),
      receivedAt: completedAt.toISOString(),
      wasOffline: false,
      note: options.note,
      photo: options.photo
        ? {
            url: DEMO_PHOTO,
            expiresAt: new Date(this.now().getTime() + 10 * 60_000).toISOString(),
            capturedAt: new Date(completedAt.getTime() - 3 * 60_000).toISOString(),
            capturedInApp: true,
          }
        : null,
      clientRequestId: uuidV4(),
    };
    this.completions.set(occurrence.id, row);
    occurrence.status = 'COMPLETED';
    return row;
  }
}

// ------------------------------------------------------------------ helpers

/** The days a goal is planned: [first day it may be done, its own day]. */
function planDays(goal: Goal): Array<[IsoDate, IsoDate]> {
  if (goal.frequency === 'ONCE') {
    return [[goal.startDate, goal.dueDate]];
  }
  const days: IsoDate[] = [];
  for (let day = goal.startDate; day <= goal.dueDate; day = addDays(day, 1)) {
    days.push(day);
  }
  let chosen = days;
  if (goal.frequency === 'WEEKDAYS') {
    const wanted = new Set((goal.weekdays ?? []).map((name) => WEEKDAYS.indexOf(name)));
    chosen = days.filter((day) => wanted.has(weekdayIndex(day)));
  } else if (goal.frequency === 'TIMES_PER_WEEK') {
    // A simplified copy of the back end's spread: a full week of 3 gives
    // Monday, Wednesday and Friday; a short week gets a rounded-up share.
    const count = goal.timesPerWeek ?? 1;
    const weeks = new Map<IsoDate, IsoDate[]>();
    for (const day of days) {
      const key = startOfWeek(day);
      weeks.set(key, [...(weeks.get(key) ?? []), day]);
    }
    chosen = [];
    for (const weekDays of weeks.values()) {
      const share = Math.min(weekDays.length, Math.ceil((count * weekDays.length) / 7));
      for (let index = 0; index < share; index += 1) {
        chosen.push(weekDays[Math.floor((index * weekDays.length) / share)]);
      }
    }
  }
  return chosen.map((day) => [day, day]);
}

/** The goal as the API sends it: without the team and owner columns. */
function publicGoal(goal: GoalRow): Goal {
  const { id, title, category, visibility, frequency, timesPerWeek, weekdays, startDate, dueDate } =
    goal;
  return { id, title, category, visibility, frequency, timesPerWeek, weekdays, startDate, dueDate };
}

function asObject(body: unknown): Record<string, unknown> {
  return body && typeof body === 'object' ? (body as Record<string, unknown>) : {};
}

function isBlob(value: unknown): value is Blob {
  return (
    !!value &&
    typeof value === 'object' &&
    typeof (value as Blob).size === 'number' &&
    typeof (value as Blob).type === 'string'
  );
}

function parseZonedTime(value: string | null, name: string): Date {
  if (!value || !/(Z|[+-]\d{2}:\d{2})$/.test(value) || Number.isNaN(Date.parse(value))) {
    throw new HttpError(422, `Send ${name} as an ISO time with a time zone.`);
  }
  return new Date(value);
}

function inviteCode(): string {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
  const bytes = new Uint8Array(22);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => alphabet[byte % 64]).join('');
}

function formSnapshot(form: FormLike): Record<string, string> {
  const names = [
    'clientRequestId',
    'proofLevel',
    'completedAt',
    'note',
    'photo',
    'photoCapturedAt',
    'photoCapturedInApp',
  ];
  const snapshot: Record<string, string> = {};
  for (const name of names) {
    const value = form.get(name);
    if (typeof value === 'string') {
      snapshot[name] = value;
    } else if (isBlob(value)) {
      snapshot[name] = `[file ${value.type}, ${value.size} bytes]`;
    }
  }
  return snapshot;
}

async function blobToDataUrl(blob: Blob): Promise<string> {
  if (typeof FileReader !== 'undefined') {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(blob);
    });
  }
  // Node (Playwright) has no FileReader.
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let binary = '';
  for (const byte of bytes) {
    binary += String.fromCharCode(byte);
  }
  return `data:${blob.type};base64,${btoa(binary)}`;
}

/** A stand-in "photo" for the demo data: a small drawing, not a real picture. */
const DEMO_PHOTO =
  'data:image/svg+xml;charset=utf-8,' +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400" viewBox="0 0 640 400">' +
      '<rect width="640" height="400" fill="#dfe8ec"/>' +
      '<rect x="250" y="150" width="140" height="100" rx="14" fill="#5b7480"/>' +
      '<circle cx="320" cy="200" r="32" fill="#dfe8ec"/><circle cx="320" cy="200" r="20" fill="#5b7480"/>' +
      '<text x="320" y="300" font-family="sans-serif" font-size="22" text-anchor="middle" fill="#2c3e46">Demo proof photo</text>' +
      '</svg>',
  );
