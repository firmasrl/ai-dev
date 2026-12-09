/**
 * Thin wrapper around fetch for the YourMove API (`/v1/...`).
 *
 * Requests go to the same origin as the app; in development Vite proxies
 * `/v1` to the FastAPI server (see vite.config.ts). `credentials: 'include'`
 * sends the httpOnly session cookie (`ym_session`), which the app never reads.
 *
 * Every error becomes an `ApiError` whose message is the API's `detail`
 * sentence (docs/api-contract.md §1), ready to show to the member.
 */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

/** Status 0 means the request never reached the server. */
export const OFFLINE_MESSAGE = 'No connection. Check your internet and try again.';

function messageFrom(body: unknown, status: number): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const { detail } = body as { detail: unknown };
    if (typeof detail === 'string' && detail.trim()) {
      return detail;
    }
    // FastAPI's own validation errors send a list; show the first message.
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: unknown };
      if (typeof first?.msg === 'string') {
        return first.msg;
      }
    }
  }
  if (status === 413) {
    // The server refuses the body before reading it, so there is no { detail } to show.
    return 'This is too large to send. A photo can be at most 10 MB.';
  }
  return `Something went wrong (error ${status}). Please try again.`;
}

type Body = FormData | object | undefined;

async function request<T>(method: string, path: string, body?: Body): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    // The browser sets the multipart boundary itself; do not set Content-Type.
    payload = body;
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await fetch(path, { method, headers, body: payload, credentials: 'include' });
  } catch {
    throw new ApiError(0, OFFLINE_MESSAGE);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  const text = await response.text();
  let json: unknown = undefined;
  if (text) {
    try {
      json = JSON.parse(text);
    } catch {
      json = undefined;
    }
  }
  if (!response.ok) {
    throw new ApiError(response.status, messageFrom(json, response.status));
  }
  return json as T;
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>('GET', path);
}

export function apiPost<T>(path: string, body?: Body): Promise<T> {
  return request<T>('POST', path, body);
}

export interface HealthResponse {
  status: string;
  version: string;
}

export function getHealth(): Promise<HealthResponse> {
  return apiGet<HealthResponse>('/v1/health');
}
