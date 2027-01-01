/**
 * Typed RIZALO API client.
 *
 * - Every request goes through `request()` so auth, correlation-id
 *   propagation, and error shapes stay uniform.
 * - Returns plain typed values on 2xx; throws `ApiError` on non-2xx
 *   with the backend's `{error: {code, message, correlation_id}}`
 *   envelope parsed out.
 * - No retry, no caching — those are UI concerns (SWR / React Query
 *   at the call site).
 */

import { config } from "./config";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly correlationId: string | null;

  constructor(
    status: number,
    message: string,
    code: string | null,
    correlationId: string | null,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.correlationId = correlationId;
  }
}

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "DELETE" | "PATCH";
  body?: unknown;
  /** Bearer token, if you have one. For dev, pass an X-Dev-Tenant via `headers`. */
  bearer?: string;
  headers?: Record<string, string>;
  /** AbortSignal passthrough — wire a component's AbortController here. */
  signal?: AbortSignal;
};

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const url = new URL(path, config.apiUrl).toString();
  const init: RequestInit = {
    method: opts.method ?? "GET",
    headers: {
      Accept: "application/json",
      ...(opts.body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(opts.bearer ? { Authorization: `Bearer ${opts.bearer}` } : {}),
      ...(opts.headers ?? {}),
    },
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    signal: opts.signal,
  };

  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (networkError) {
    // fetch() throws on network failure, CORS errors, AbortError, etc.
    // Normalise to ApiError with status 0 so callers can handle one type.
    if (networkError instanceof Error && networkError.name === "AbortError") {
      throw networkError; // bubble AbortError — callers expect it
    }
    throw new ApiError(
      0,
      networkError instanceof Error ? networkError.message : "network error",
      "network_error",
      null,
    );
  }

  const correlationId = response.headers.get("X-Correlation-Id");

  if (response.ok) {
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }

  // Non-2xx: try to parse the error envelope defined in
  // backend/app/errors.py. Degrade gracefully if it isn't JSON.
  let code: string | null = null;
  let message = `HTTP ${response.status}`;
  try {
    const body = (await response.json()) as {
      error?: { code?: string; message?: string };
    };
    code = body.error?.code ?? null;
    message = body.error?.message ?? message;
  } catch {
    /* non-JSON response */
  }
  throw new ApiError(response.status, message, code, correlationId);
}

/* ---------- Typed endpoints ---------------------------------------- */

export type HealthResponse = {
  status: string;
  version?: string;
};

export function health(opts?: RequestOptions): Promise<HealthResponse> {
  return request<HealthResponse>("/healthz", opts);
}

export type Repository = {
  id: string;
  slug: string;
  display_name: string;
  url: string;
  default_branch: string;
  status: string;
  created_at: string;
};

export function listRepositories(opts?: RequestOptions): Promise<Repository[]> {
  return request<Repository[]>("/repositories", opts);
}

/** For local dev only — mirrors `ENVIRONMENT=local` backend posture. */
export function devTenantHeaders(tenantId: string): Record<string, string> {
  return { "X-Dev-Tenant": tenantId };
}
