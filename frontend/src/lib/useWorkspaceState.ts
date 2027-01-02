"use client";

/**
 * Aggregated workspace state for the dashboard: one hook that fans
 * out to /readyz, /repositories, BYOK status, budget, and returns
 * one atomic snapshot the dashboard renders.
 *
 * - Each leaf probe has its OWN error state — a Redis outage should
 *   not prevent the repo list from showing.
 * - Refreshes every 30s (same cadence as HealthBadge).
 */

import { useEffect, useState } from "react";

import {
  ApiError,
  type AIBudget,
  type AICredential,
  type ReadinessResponse,
  type Repository,
  getAIBudget,
  listAICredentials,
  listRepositories,
  readyz,
} from "./api";
import { useTenantHeaders } from "./useAuth";

type Leaf<T> =
  | { kind: "loading" }
  | { kind: "ok"; value: T }
  | { kind: "error"; message: string };

export type WorkspaceState = {
  readiness: Leaf<ReadinessResponse>;
  repositories: Leaf<Repository[]>;
  aiCredentials: Leaf<AICredential[]>;
  aiBudget: Leaf<AIBudget>;
  /** Monotonic counter — components can use this to force a refetch. */
  revision: number;
  refresh: () => void;
};

async function _safe<T>(p: Promise<T>): Promise<Leaf<T>> {
  try {
    return { kind: "ok", value: await p };
  } catch (e) {
    const msg =
      e instanceof ApiError
        ? e.status === 0
          ? "offline"
          : `HTTP ${e.status}: ${e.message}`
        : e instanceof Error
          ? e.message
          : "error";
    return { kind: "error", message: msg };
  }
}

export function useWorkspaceState(): WorkspaceState {
  const headers = useTenantHeaders();
  const [revision, setRevision] = useState(0);
  const [readiness, setReadiness] = useState<Leaf<ReadinessResponse>>({
    kind: "loading",
  });
  const [repositories, setRepositories] = useState<Leaf<Repository[]>>({
    kind: "loading",
  });
  const [aiCredentials, setAICredentials] = useState<Leaf<AICredential[]>>({
    kind: "loading",
  });
  const [aiBudget, setAIBudget] = useState<Leaf<AIBudget>>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function probe() {
      const [r, repos, creds, budget] = await Promise.all([
        _safe(readyz({ signal: controller.signal })),
        _safe(listRepositories({ headers, signal: controller.signal })),
        _safe(
          listAICredentials({ headers, signal: controller.signal }).then(
            (b) => b.credentials,
          ),
        ),
        _safe(getAIBudget({ headers, signal: controller.signal })),
      ]);
      if (cancelled) return;
      setReadiness(r);
      setRepositories(repos);
      setAICredentials(creds);
      setAIBudget(budget);
    }

    probe();
    const id = setInterval(probe, 30_000);
    return () => {
      cancelled = true;
      controller.abort();
      clearInterval(id);
    };
    // revision in deps lets refresh() kick a reload
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [revision]);

  return {
    readiness,
    repositories,
    aiCredentials,
    aiBudget,
    revision,
    refresh: () => setRevision((n) => n + 1),
  };
}
