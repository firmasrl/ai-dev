/**
 * Thin wrapper around fetch for the YourMove API (`/v1/...`).
 *
 * Requests go to the same origin as the app; in development Vite proxies
 * `/v1` to the FastAPI server (see vite.config.ts). `credentials: 'include'`
 * is set now so the httpOnly session cookie works once log-in exists.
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

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(path, {
    headers: { Accept: 'application/json' },
    credentials: 'include',
  });
  if (!response.ok) {
    throw new ApiError(response.status, `GET ${path} failed with ${response.status}`);
  }
  return (await response.json()) as T;
}

export interface HealthResponse {
  status: string;
  version: string;
}

export function getHealth(): Promise<HealthResponse> {
  return apiGet<HealthResponse>('/v1/health');
}
