/**
 * One typed function per endpoint of docs/api-contract.md §3.
 * The screens call these (through TanStack Query), never fetch directly.
 */
import { apiGet, apiPost } from './client';
import type {
  CompletionRequest,
  CompletionResult,
  CreateGoalRequest,
  Encouragement,
  EncouragementRequest,
  GoalCreated,
  InviteCreated,
  IsoDate,
  LoginRequest,
  Me,
  Member,
  OccurrenceDetail,
  RedeemResult,
  RegisterRequest,
  TeamRef,
  Timeline,
  Uuid,
} from './types';

const enc = encodeURIComponent;

export const api = {
  register: (body: RegisterRequest) => apiPost<Me>('/v1/auth/register', body),
  login: (body: LoginRequest) => apiPost<Me>('/v1/auth/login', body),
  logout: () => apiPost<void>('/v1/auth/logout'),
  me: () => apiGet<Me>('/v1/me'),

  createTeam: (name: string) => apiPost<TeamRef>('/v1/teams', { name }),
  members: (teamId: Uuid) => apiGet<{ members: Member[] }>(`/v1/teams/${enc(teamId)}/members`),
  createInvite: (teamId: Uuid) => apiPost<InviteCreated>(`/v1/teams/${enc(teamId)}/invites`),
  redeemInvite: (code: string) => apiPost<RedeemResult>(`/v1/invites/${enc(code)}/redeem`),

  timeline: (teamId: Uuid, from: IsoDate, to: IsoDate) =>
    apiGet<Timeline>(`/v1/teams/${enc(teamId)}/timeline?from=${enc(from)}&to=${enc(to)}`),
  occurrence: (occurrenceId: Uuid) =>
    apiGet<OccurrenceDetail>(`/v1/occurrences/${enc(occurrenceId)}`),

  createGoal: (teamId: Uuid, body: CreateGoalRequest) =>
    apiPost<GoalCreated>(`/v1/teams/${enc(teamId)}/goals`, body),

  complete: (occurrenceId: Uuid, body: CompletionRequest) =>
    apiPost<CompletionResult>(
      `/v1/occurrences/${enc(occurrenceId)}/completion`,
      completionForm(body),
    ),

  encourage: (occurrenceId: Uuid, body: EncouragementRequest) =>
    apiPost<Encouragement>(`/v1/occurrences/${enc(occurrenceId)}/encouragements`, body),
};

/** The multipart form of contract §3.12. Empty optional fields are left out. */
export function completionForm(body: CompletionRequest): FormData {
  const form = new FormData();
  form.append('clientRequestId', body.clientRequestId);
  form.append('proofLevel', body.proofLevel);
  form.append('completedAt', body.completedAt);
  const note = body.note?.trim();
  if (note) {
    form.append('note', note);
  }
  if (body.photo) {
    form.append('photo', body.photo);
    form.append('photoCapturedInApp', body.photoCapturedInApp ? 'true' : 'false');
    if (body.photoCapturedAt) {
      form.append('photoCapturedAt', body.photoCapturedAt);
    }
  }
  return form;
}
