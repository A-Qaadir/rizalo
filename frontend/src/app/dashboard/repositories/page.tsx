"use client";

/**
 * Repositories list — real call to GET /repositories.
 *
 * All five states per CLAUDE.md §6:
 *   loading               (initial fetch)
 *   error                 (non-2xx / network)
 *   empty                 (200 OK, zero repos)
 *   success (with data)   (200 OK, ≥1 repo)
 *   access-denied         (401/403 — surfaces the envelope message)
 */

import { useEffect, useState } from "react";

import { Topbar } from "@/components/layout/Topbar";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/shared/EmptyState";

import {
  ApiError,
  type Repository,
  devTenantHeaders,
  listRepositories,
} from "@/lib/api";

type State =
  | { kind: "loading" }
  | { kind: "ok"; repos: Repository[] }
  | { kind: "denied"; message: string }
  | { kind: "error"; message: string };

export default function RepositoriesPage() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function load() {
      try {
        // Dev auth — the OIDC-session path (ADR-0013) will replace this
        // once an IdP is picked. Until then the dev tenant id comes
        // from env so the UI can be wired against the real backend.
        const devTenant = process.env.NEXT_PUBLIC_DEV_TENANT_ID;
        const headers = devTenant ? devTenantHeaders(devTenant) : undefined;

        const repos = await listRepositories({
          headers,
          signal: controller.signal,
        });
        if (!cancelled) setState({ kind: "ok", repos });
      } catch (e) {
        if (cancelled || (e instanceof Error && e.name === "AbortError")) return;
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
          setState({ kind: "denied", message: e.message });
          return;
        }
        setState({
          kind: "error",
          message: e instanceof Error ? e.message : String(e),
        });
      }
    }

    load();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, []);

  return (
    <>
      <Topbar
        title="Repositories"
        subtitle="everything you have registered"
        trail={["a-qaadir", "personal", "repositories"]}
      />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex flex-col gap-5">
          <Card>
            <CardHeader>
              <CardTitle>Registered repositories</CardTitle>
            </CardHeader>
            <CardBody>
              {state.kind === "loading" && (
                <p className="text-sm text-[var(--rz-fg-muted)]">Loading…</p>
              )}

              {state.kind === "denied" && (
                <div className="text-sm">
                  <p className="text-red-400 font-medium">Access denied</p>
                  <p className="mt-1 text-[var(--rz-fg-muted)] font-mono text-xs">
                    {state.message}
                  </p>
                  <p className="mt-3 text-[var(--rz-fg-subtle)] text-xs">
                    Set <code>NEXT_PUBLIC_DEV_TENANT_ID</code> in
                    {" "}<code>.env.local</code> for dev, or sign in once OIDC is
                    wired (ADR-0013).
                  </p>
                </div>
              )}

              {state.kind === "error" && (
                <div className="text-sm">
                  <p className="text-red-400 font-medium">Couldn&apos;t load repositories</p>
                  <p className="mt-1 text-[var(--rz-fg-muted)] font-mono text-xs">
                    {state.message}
                  </p>
                </div>
              )}

              {state.kind === "ok" && state.repos.length === 0 && (
                <EmptyState
                  title="No repositories yet"
                  description="Register one via POST /repositories to see it here."
                />
              )}

              {state.kind === "ok" && state.repos.length > 0 && (
                <ul className="divide-y divide-[var(--rz-border)]">
                  {state.repos.map((r) => (
                    <li key={r.id} className="py-3 flex items-center justify-between">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-medium">{r.display_name}</span>
                          <Badge tone="neutral" mono>{r.status}</Badge>
                        </div>
                        <p className="mt-0.5 text-[11px] text-[var(--rz-fg-subtle)] font-mono truncate">
                          {r.url}
                        </p>
                      </div>
                      <span className="text-[11px] text-[var(--rz-fg-subtle)] font-mono">
                        {r.default_branch}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        </div>
      </main>
    </>
  );
}
