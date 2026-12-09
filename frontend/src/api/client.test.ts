import { describe, expect, it, vi } from 'vitest';

import { ApiError, OFFLINE_MESSAGE, apiGet, apiPost } from './client';
import { completionForm } from './endpoints';

function answer(status: number, body?: unknown) {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValue(
        new Response(body === undefined ? null : JSON.stringify(body), { status }),
      ),
  );
}

describe('API client', () => {
  it('turns { detail } into an ApiError carrying the sentence and status', async () => {
    answer(410, { detail: 'This invite has expired. Ask for a new link.' });

    await expect(apiPost('/v1/invites/x/redeem')).rejects.toEqual(
      new ApiError(410, 'This invite has expired. Ask for a new link.'),
    );
  });

  it("shows the first message of FastAPI's list-shaped 422", async () => {
    answer(422, { detail: [{ loc: ['body', 'title'], msg: 'Field required', type: 'missing' }] });

    await expect(apiGet('/v1/me')).rejects.toMatchObject({
      status: 422,
      message: 'Field required',
    });
  });

  it('explains a body that was too large to send (413 has no JSON)', async () => {
    answer(413);

    await expect(apiGet('/v1/me')).rejects.toMatchObject({
      status: 413,
      message: 'This is too large to send. A photo can be at most 10 MB.',
    });
  });

  it('has a plain sentence when the answer has no JSON', async () => {
    answer(500);

    await expect(apiGet('/v1/me')).rejects.toMatchObject({
      status: 500,
      message: 'Something went wrong (error 500). Please try again.',
    });
  });

  it('reports "no connection" as status 0 when fetch itself fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));

    await expect(apiGet('/v1/me')).rejects.toEqual(new ApiError(0, OFFLINE_MESSAGE));
  });

  it('sends JSON with the session cookie, and accepts 204 with no body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal('fetch', fetchMock);

    await expect(apiPost('/v1/auth/login', { email: 'a@b.c' })).resolves.toBeUndefined();
    expect(fetchMock).toHaveBeenCalledWith('/v1/auth/login', {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: '{"email":"a@b.c"}',
      credentials: 'include',
    });
  });

  it('builds the completion form of contract §3.12, leaving out empty fields', () => {
    const form = completionForm({
      clientRequestId: '0b7c3b9e-6a43-4a57-9b3e-2f4d3f1a2b3c',
      proofLevel: 'NOTE_OR_PHOTO',
      completedAt: '2026-12-10T08:00:00.000Z',
      note: '   ',
    });

    expect([...form.keys()]).toEqual(['clientRequestId', 'proofLevel', 'completedAt']);
  });
});
