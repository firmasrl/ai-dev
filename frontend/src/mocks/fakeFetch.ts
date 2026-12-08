/**
 * Turns the FakeApi into a `fetch` function, for Vitest and for
 * `npm run dev:mock`. Only `/v1/...` requests go to the fake; anything else
 * goes to `passThrough` (the real fetch) when one is given.
 */
import type { FakeApi, FakeResponse, FormLike } from './fakeApi';

type FetchLike = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

export interface FakeFetchOptions {
  /** Pretend the network takes this long, so loading states can be seen. */
  latencyMs?: number;
  passThrough?: FetchLike;
}

function origin(): string {
  return globalThis.location?.origin ?? 'http://localhost';
}

export function toResponse(result: FakeResponse): Response {
  if (result.status === 204 || result.body === undefined) {
    return new Response(null, { status: result.status });
  }
  return new Response(JSON.stringify(result.body), {
    status: result.status,
    headers: { 'Content-Type': 'application/json' },
  });
}

export function createFakeFetch(fake: FakeApi, options: FakeFetchOptions = {}): FetchLike {
  return async (input, init) => {
    const href = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    const url = new URL(href, origin());
    if (!url.pathname.startsWith('/v1/')) {
      if (options.passThrough) {
        return options.passThrough(input, init);
      }
      return new Response(null, { status: 404 });
    }

    const method = (init?.method ?? 'GET').toUpperCase();
    const body = init?.body;
    let json: unknown;
    let form: FormLike | undefined;
    if (typeof body === 'string') {
      json = JSON.parse(body);
    } else if (body && typeof (body as FormData).get === 'function') {
      form = body as FormData;
    }

    if (options.latencyMs) {
      await new Promise((resolve) => setTimeout(resolve, options.latencyMs));
    }
    return toResponse(await fake.handle({ method, url, json, form }));
  };
}
