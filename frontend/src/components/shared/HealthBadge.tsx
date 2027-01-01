"use client";

/**
 * Live backend-health indicator. Polls GET /healthz every 30s.
 *
 * Four visible states, one per the CLAUDE.md §6 checklist:
 *   loading          (first fetch, no prior success)
 *   error            (network or non-2xx)
 *   success          (backend reachable, status reported)
 *   (no empty)       the health endpoint either answers or errors; never empty
 */

import { useEffect, useState } from "react";

import { ApiError, health } from "@/lib/api";

type State =
  | { kind: "loading" }
  | { kind: "ok"; status: string; at: Date }
  | { kind: "error"; message: string; at: Date };

export function HealthBadge() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function poll() {
      try {
        const r = await health({ signal: controller.signal });
        if (!cancelled) setState({ kind: "ok", status: r.status, at: new Date() });
      } catch (e) {
        if (cancelled || (e instanceof Error && e.name === "AbortError")) return;
        const msg =
          e instanceof ApiError
            ? `${e.status === 0 ? "offline" : `HTTP ${e.status}`}`
            : "error";
        setState({ kind: "error", message: msg, at: new Date() });
      }
    }

    poll();
    const id = setInterval(poll, 30_000);
    return () => {
      cancelled = true;
      controller.abort();
      clearInterval(id);
    };
  }, []);

  if (state.kind === "loading") {
    return (
      <span
        className="inline-flex items-center gap-1.5 text-[11px] font-mono text-[var(--rz-fg-subtle)]"
        aria-live="polite"
      >
        <span className="h-1.5 w-1.5 rounded-full bg-[var(--rz-fg-subtle)]" />
        backend: checking…
      </span>
    );
  }

  if (state.kind === "error") {
    return (
      <span
        className="inline-flex items-center gap-1.5 text-[11px] font-mono text-red-400"
        aria-live="polite"
        title={`last check ${state.at.toLocaleTimeString()}`}
      >
        <span className="h-1.5 w-1.5 rounded-full bg-red-500" />
        backend: {state.message}
      </span>
    );
  }

  return (
    <span
      className="inline-flex items-center gap-1.5 text-[11px] font-mono text-emerald-400"
      aria-live="polite"
      title={`${state.status} · last check ${state.at.toLocaleTimeString()}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
      backend: {state.status}
    </span>
  );
}
