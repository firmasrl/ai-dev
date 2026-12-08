/**
 * The fake must behave like the contract, or the screens are tested against
 * the wrong thing. These check the rules the screens rely on most.
 */
import { beforeEach, describe, expect, it } from 'vitest';

import type { Timeline } from '../api/types';
import { freezeTime } from '../test/renderApp';
import { FakeApi, type FakeResponse } from './fakeApi';

function form(fields: Record<string, string>) {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) {
    data.append(name, value);
  }
  return data;
}

function call(fake: FakeApi, method: string, path: string, extra: object = {}) {
  return fake.handle({ method, url: new URL(path, 'http://localhost'), ...extra });
}

describe('FakeApi follows docs/api-contract.md', () => {
  let fake: FakeApi;
  let readId: string;

  beforeEach(() => {
    freezeTime();
    fake = new FakeApi();
    const read = [...fake.goals.values()].find((goal) => goal.title === 'Read 20 pages')!;
    readId = fake.occurrencesOf(read.id).find((o) => o.scheduledDate === '2026-12-10')!.id;
  });

  it('applies a repeated completion (same clientRequestId) once: 201, then 200 (IT-02)', async () => {
    const fields = {
      clientRequestId: '0b7c3b9e-6a43-4a57-9b3e-2f4d3f1a2b3c',
      proofLevel: 'NOTE_OR_PHOTO',
      completedAt: new Date().toISOString(),
      note: 'Done',
    };
    const first = await call(fake, 'POST', `/v1/occurrences/${readId}/completion`, {
      form: form(fields),
    });
    const again = await call(fake, 'POST', `/v1/occurrences/${readId}/completion`, {
      form: form(fields),
    });
    const other = await call(fake, 'POST', `/v1/occurrences/${readId}/completion`, {
      form: form({ ...fields, clientRequestId: '1b7c3b9e-6a43-4a57-9b3e-2f4d3f1a2b3c' }),
    });

    expect(first.status).toBe(201);
    expect(again).toEqual({ ...first, status: 200 });
    expect(other).toEqual({ status: 409, body: { detail: 'This goal is already completed.' } });
  });

  it('refuses proof that does not fit the level (422)', async () => {
    const result = await call(fake, 'POST', `/v1/occurrences/${readId}/completion`, {
      form: form({
        clientRequestId: '0b7c3b9e-6a43-4a57-9b3e-2f4d3f1a2b3c',
        proofLevel: 'PHOTO',
        completedAt: new Date().toISOString(),
        note: 'Only a note',
      }),
    });

    expect(result).toEqual({ status: 422, body: { detail: 'This level needs a photo.' } });
  });

  it("hides a teammate's private goal in the timeline and refuses its detail (403)", async () => {
    const team = fake.personas!.team;
    const timeline = (await call(
      fake,
      'GET',
      `/v1/teams/${team.id}/timeline?from=2026-12-07&to=2026-12-13`,
    )) as FakeResponse & { body: Timeline };
    const hidden = timeline.body.items.filter((item) => item.visibility === 'PRIVATE');

    expect(hidden.length).toBeGreaterThan(0);
    expect(hidden.every((item) => item.title === null && item.category === null)).toBe(true);
    expect((await call(fake, 'GET', `/v1/occurrences/${hidden[0].id}`)).status).toBe(403);
  });

  it('refuses a timeline range over 42 days, and a non-member (403)', async () => {
    const team = fake.personas!.team;
    const tooLong = await call(
      fake,
      'GET',
      `/v1/teams/${team.id}/timeline?from=2026-12-01&to=2027-01-12`,
    );
    expect(tooLong.status).toBe(422);

    fake.sessionUserId = fake.addUser({ email: 'out@example.test', displayName: 'Out' }).id;
    const outsider = await call(
      fake,
      'GET',
      `/v1/teams/${team.id}/timeline?from=2026-12-07&to=2026-12-13`,
    );
    expect(outsider.status).toBe(403);
  });

  it('answers 401 with a detail when nobody is logged in', async () => {
    fake.sessionUserId = null;

    expect(await call(fake, 'GET', '/v1/me')).toEqual({
      status: 401,
      body: { detail: 'Please log in.' },
    });
  });
});
