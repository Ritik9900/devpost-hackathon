/**
 * The backend's JSON API. The session is an HttpOnly cookie the page never sees, and every
 * request that changes something carries `X-Requested-With`, which the backend requires.
 */
import { config } from '../config';

export class ApiError extends Error {
  readonly status: number;
  /** The backend's reason, such as `busy` or `wrong-details`. */
  readonly code: string;

  constructor(status: number, code: string) {
    super(code);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'DELETE';
  body?: unknown;
}

function errorCode(body: unknown, status: number): string {
  if (typeof body === 'object' && body !== null && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === 'object' && detail !== null && 'error' in detail) {
      return String((detail as { error: unknown }).error);
    }
  }
  return status >= 500 ? 'unavailable' : `http-${status}`;
}

export async function request<T>(path: string, { method = 'GET', body }: RequestOptions = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${config.apiBase}${path}`, {
      method,
      credentials: 'include',
      headers: {
        'X-Requested-With': 'fetch',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'offline');
  }
  if (!response.ok) {
    const parsed: unknown = await response.json().catch(() => null);
    throw new ApiError(response.status, errorCode(parsed, response.status));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export type ServerEvent = { type: string } & Record<string, unknown>;

/** Server-sent events. The browser reconnects by itself if the connection drops. */
export function listen(path: string, onEvent: (event: ServerEvent) => void): () => void {
  const source = new EventSource(`${config.apiBase}${path}`, { withCredentials: true });
  source.onmessage = (message) => {
    try {
      const event: unknown = JSON.parse(message.data as string);
      if (typeof event === 'object' && event !== null && 'type' in event) onEvent(event as ServerEvent);
    } catch {
      // A malformed line is skipped; the next one may be fine.
    }
  };
  return () => source.close();
}
