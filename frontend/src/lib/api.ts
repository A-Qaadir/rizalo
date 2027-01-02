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

export type RequestOptions = {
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

/* ---------- health ------------------------------------------------- */

export type HealthResponse = {
  status: string;
  service?: string;
};

export function health(opts?: RequestOptions): Promise<HealthResponse> {
  return request<HealthResponse>("/healthz", opts);
}

export type ReadinessResponse = {
  status: "ready" | "not_ready";
  checks: Record<string, string>; // e.g. { postgres: "ok", redis: "ok" }
};

/**
 * readyz either returns 200 (ready) or 503 (not_ready) — BOTH with a
 * populated body. Our request() throws on non-2xx, so we catch the
 * ApiError and surface the same shape. That lets the UI render the
 * per-service failure reasons when one of them is down.
 */
export async function readyz(opts?: RequestOptions): Promise<ReadinessResponse> {
  try {
    return await request<ReadinessResponse>("/readyz", opts);
  } catch (e) {
    if (e instanceof ApiError && e.status === 503) {
      // The 503 body IS the readiness shape; re-fetch as plain JSON.
      const res = await fetch(new URL("/readyz", config.apiUrl).toString(), {
        signal: opts?.signal,
        headers: opts?.headers,
      });
      return (await res.json()) as ReadinessResponse;
    }
    throw e;
  }
}

/* ---------- repositories ------------------------------------------- */

export type Repository = {
  id: string;
  tenant_id: string;
  slug: string;
  display_name: string;
  url: string;
  default_branch: string | null;
  status: string;
  created_at: string;
};

export function listRepositories(opts?: RequestOptions): Promise<Repository[]> {
  return request<Repository[]>("/repositories", opts);
}

export type RepositoryCreateIn = {
  slug: string;
  display_name: string;
  url: string;
};

export function createRepository(
  payload: RepositoryCreateIn,
  opts?: RequestOptions,
): Promise<Repository> {
  return request<Repository>("/repositories", { ...opts, method: "POST", body: payload });
}

/* ---------- AI BYOK credentials ------------------------------------ */

export type AICredential = {
  id: string;
  provider: string;
  label: string;
  key_fingerprint: string;
  created_at: string;
  last_used_at: string | null;
};

export function listAICredentials(
  opts?: RequestOptions,
): Promise<{ credentials: AICredential[] }> {
  return request<{ credentials: AICredential[] }>(
    "/tenants/me/ai-credentials",
    opts,
  );
}

export type AICredentialSetIn = {
  provider?: "anthropic";
  plaintext_key: string;
  label?: string;
};

export function setAICredential(
  payload: AICredentialSetIn,
  opts?: RequestOptions,
): Promise<AICredential> {
  return request<AICredential>("/tenants/me/ai-credentials", {
    ...opts,
    method: "PUT",
    body: payload,
  });
}

export function deleteAICredential(
  credentialId: string,
  opts?: RequestOptions,
): Promise<void> {
  return request<void>(`/tenants/me/ai-credentials/${credentialId}`, {
    ...opts,
    method: "DELETE",
  });
}

/* ---------- AI budget ---------------------------------------------- */

export type AIBudget = {
  daily_usd: string; // Decimals come over as strings to preserve precision
  used_usd_24h: string;
  max_daily_usd: string;
  default_daily_usd: string;
};

export function getAIBudget(opts?: RequestOptions): Promise<AIBudget> {
  return request<AIBudget>("/tenants/me/ai-budget", opts);
}

export function setAIBudget(
  dailyUsd: number | string,
  opts?: RequestOptions,
): Promise<AIBudget> {
  return request<AIBudget>("/tenants/me/ai-budget", {
    ...opts,
    method: "PUT",
    body: { daily_usd: String(dailyUsd) },
  });
}

/* ---------- investigations ----------------------------------------- */

export type FailingTest = {
  id: string;
  classname: string;
  name: string;
  file: string | null;
  line: number | null;
  outcome: string;
  message: string | null;
  duration_seconds: number;
};

export type InvestigationListItem = {
  id: string;
  status: string;
  source: string;
  created_at: string;
  failing_test: FailingTest;
  top_hypothesis_summary: string | null;
};

export function listInvestigationsForRepo(
  repoId: string,
  opts?: RequestOptions,
): Promise<{ investigations: InvestigationListItem[] }> {
  return request<{ investigations: InvestigationListItem[] }>(
    `/repositories/${repoId}/investigations`,
    opts,
  );
}

export type Hypothesis = {
  id: string;
  rank: number;
  summary: string;
  rationale: string;
  confidence: number;
  evidence: Record<string, unknown>[];
};

export type InvestigationDetail = {
  id: string;
  status: string;
  source: string;
  created_at: string;
  failing_test: FailingTest;
  hypotheses: Hypothesis[];
};

export function getInvestigation(
  investigationId: string,
  opts?: RequestOptions,
): Promise<InvestigationDetail> {
  return request<InvestigationDetail>(
    `/investigations/${investigationId}`,
    opts,
  );
}

/* ---------- test proposals (per-investigation) --------------------- */

export type TestProposal = {
  id: string;
  investigation_id: string;
  source: string;
  summary: string;
  rationale: string;
  file_path: string;
  test_name: string;
  code: string;
  covers_hypothesis_ids: string[];
  status: string;
  created_at: string;
};

export function listTestProposals(
  investigationId: string,
  opts?: RequestOptions,
): Promise<{ proposals: TestProposal[] }> {
  return request<{ proposals: TestProposal[] }>(
    `/investigations/${investigationId}/test-proposals`,
    opts,
  );
}

export function createTestProposal(
  investigationId: string,
  source: "heuristic" | "ai",
  opts?: RequestOptions,
): Promise<TestProposal> {
  return request<TestProposal>(
    `/investigations/${investigationId}/test-proposals`,
    { ...opts, method: "POST", body: { source } },
  );
}

/* ---------- project brain ------------------------------------------ */

export type BrainScan = {
  id: string;
  repository_id: string;
  revision_id: string;
  status: "running" | "ok" | "error" | "too_large" | "timeout";
  symbol_count: number;
  error: string | null;
  languages: string[];
  created_at: string;
  finished_at: string | null;
};

export type BrainScanSummary = {
  scan: BrainScan;
  counts_by_kind: Record<string, number>;
};

export function getLatestBrainScan(
  repoId: string,
  opts?: RequestOptions,
): Promise<BrainScanSummary | null> {
  return request<BrainScanSummary | null>(
    `/repositories/${repoId}/brain/scans/latest`,
    opts,
  );
}

export function startBrainScan(
  repoId: string,
  commitSha: string,
  opts?: RequestOptions,
): Promise<BrainScan> {
  return request<BrainScan>(
    `/repositories/${repoId}/revisions/${commitSha}/brain/scan`,
    { ...opts, method: "POST" },
  );
}

/* ---------- clone-run-investigate pipeline ------------------------ */

export type PipelineResult = {
  test_run_id: string;
  status: string;
  total: number;
  passed: number;
  failed: number;
  errored: number;
  skipped: number;
  investigation_ids: string[];
};

export function startTestRun(
  repoId: string,
  commitSha: string,
  body: { test_path?: string; walltime_seconds?: number },
  opts?: RequestOptions,
): Promise<PipelineResult> {
  return request<PipelineResult>(
    `/repositories/${repoId}/revisions/${commitSha}/test-runs`,
    { ...opts, method: "POST", body },
  );
}

/* ---------- auth helpers ------------------------------------------- */

/** For local dev only — the backend accepts X-Dev-Tenant when ENVIRONMENT=local. */
export function devTenantHeaders(tenantId: string): Record<string, string> {
  return { "X-Dev-Tenant": tenantId };
}
