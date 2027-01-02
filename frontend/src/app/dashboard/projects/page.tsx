"use client";

/**
 * Projects page — the full list, with all five states per CLAUDE.md §6:
 *   loading / error / empty / success / access-denied
 *
 * Differs from /dashboard/repositories (which was a Phase 9g starter)
 * by adding: sort by created_at desc, a count in the header, a row-
 * level action stub pointing at where Phase 11c (investigation UI)
 * will go.
 */

import Link from "next/link";
import { useEffect, useState } from "react";

import { Topbar } from "@/components/layout/Topbar";
import { Badge } from "@/components/ui/Badge";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/shared/EmptyState";
import {
  ApiError,
  type Repository,
  listRepositories,
} from "@/lib/api";
import { useTenantHeaders } from "@/lib/useAuth";

type State =
  | { kind: "loading" }
  | { kind: "ok"; repos: Repository[] }
  | { kind: "denied"; message: string }
  | { kind: "error"; message: string };

export default function ProjectsPage() {
  const headers = useTenantHeaders();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function load() {
      try {
        const repos = await listRepositories({
          headers,
          signal: controller.signal,
        });
        // Newest first; backend may or may not sort, we sort here.
        const sorted = [...repos].sort((a, b) =>
          b.created_at.localeCompare(a.created_at),
        );
        if (!cancelled) setState({ kind: "ok", repos: sorted });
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
  }, [headers]);

  const count = state.kind === "ok" ? state.repos.length : null;

  return (
    <>
      <Topbar
        title="Projects"
        subtitle="registered repositories"
        trail={["a-qaadir", "personal", "projects"]}
      />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex flex-col gap-5">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle>Registered repositories</CardTitle>
                <span className="text-[11px] font-mono text-[var(--rz-fg-subtle)]">
                  {count === null ? "…" : `${count} total`}
                </span>
              </div>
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
                    Set <code>NEXT_PUBLIC_DEV_TENANT_ID</code> in{" "}
                    <code>.env.local</code> for dev, or sign in once OIDC is
                    wired (ADR-0013).
                  </p>
                </div>
              )}

              {state.kind === "error" && (
                <div className="text-sm">
                  <p className="text-red-400 font-medium">
                    Couldn&apos;t load projects
                  </p>
                  <p className="mt-1 text-[var(--rz-fg-muted)] font-mono text-xs">
                    {state.message}
                  </p>
                </div>
              )}

              {state.kind === "ok" && state.repos.length === 0 && (
                <EmptyState
                  title="No projects yet"
                  description="Register one from the dashboard — POST /repositories creates it with a slug, display name, and URL. Cloning and scanning are explicit opt-in actions."
                />
              )}

              {state.kind === "ok" && state.repos.length > 0 && (
                <ul className="divide-y divide-[var(--rz-border)]">
                  {state.repos.map((r) => (
                    <li key={r.id} className="py-3">
                      <Link
                        href={`/dashboard/projects/${r.id}`}
                        className="flex items-center justify-between group"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="font-medium group-hover:text-[var(--rz-accent)]">
                              {r.display_name}
                            </span>
                            <Badge tone="neutral" mono>
                              {r.status}
                            </Badge>
                            <span className="text-[10px] font-mono text-[var(--rz-fg-subtle)]">
                              {r.slug}
                            </span>
                          </div>
                          <p className="mt-0.5 text-[11px] text-[var(--rz-fg-subtle)] font-mono truncate">
                            {r.url}
                          </p>
                        </div>
                        <div className="flex items-center gap-3 shrink-0">
                          <span className="text-[11px] text-[var(--rz-fg-subtle)] font-mono">
                            {r.default_branch ?? "—"}
                          </span>
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>

          {/* Honest note about what's NOT built yet — no fake CTAs */}
          <p className="text-[11px] font-mono text-[var(--rz-fg-subtle)] text-center">
            Investigation / test-proposal / release-decision views land in
            Phase 11c.{" "}
            <Link
              href="/dashboard"
              className="underline hover:text-[var(--rz-fg)]"
            >
              back to dashboard
            </Link>
          </p>
        </div>
      </main>
    </>
  );
}
