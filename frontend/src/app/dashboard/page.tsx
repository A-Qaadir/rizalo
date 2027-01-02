"use client";

/**
 * Workspace overview — real data only.
 *
 * Every tile reflects what the backend actually reports:
 *   - Projects count: listRepositories()
 *   - Platform panel: /readyz checks (postgres, redis) + HealthBadge
 *     + AI credential state
 *   - AI status: listAICredentials().length + getAIBudget() used vs limit
 *
 * No hardcoded numbers. No "coming soon" copy on buttons that don't do
 * anything. Register repo opens a real modal that POSTs to /repositories.
 */

import Link from "next/link";
import { useState } from "react";

import { Topbar } from "@/components/layout/Topbar";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/shared/EmptyState";
import { useWorkspaceState } from "@/lib/useWorkspaceState";

import { RegisterRepositoryModal } from "./_components/RegisterRepositoryModal";

export default function WorkspaceOverview() {
  const state = useWorkspaceState();
  const [registerOpen, setRegisterOpen] = useState(false);

  const projectCount =
    state.repositories.kind === "ok" ? state.repositories.value.length : null;
  const aiCredentialCount =
    state.aiCredentials.kind === "ok" ? state.aiCredentials.value.length : null;

  return (
    <>
      <Topbar
        title="Workspace"
        subtitle="personal"
        trail={["a-qaadir", "personal"]}
      />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex flex-col gap-5">
          {/* Header */}
          <div className="flex items-end justify-between pb-2 border-b border-[var(--rz-border)]">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-semibold tracking-tight">
                  rizalo /&nbsp;
                  <span className="font-mono text-[var(--rz-accent)]">
                    personal
                  </span>
                </h2>
                <Badge tone="live" mono>
                  live
                </Badge>
              </div>
              <p className="mt-1 text-[12px] text-[var(--rz-fg-muted)]">
                Everything on this screen reflects real state.{" "}
                <span className="font-mono text-[var(--rz-fg-subtle)]">
                  no fabricated data · no mocked endpoints
                </span>
              </p>
            </div>
            <div className="hidden md:flex items-center gap-2 text-[11px] font-mono text-[var(--rz-fg-subtle)]">
              <button
                onClick={state.refresh}
                className="px-2 py-1 rounded-sm bg-[var(--rz-surface-2)] rz-hairline hover:text-[var(--rz-fg)]"
                title="Refresh (auto every 30s)"
              >
                refresh
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* Projects tile */}
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Projects</CardTitle>
                  <span className="text-[11px] font-mono text-[var(--rz-fg-subtle)]">
                    {state.repositories.kind === "loading"
                      ? "…"
                      : state.repositories.kind === "error"
                        ? "error"
                        : `${projectCount} total`}
                  </span>
                </div>
              </CardHeader>
              <CardBody>
                {state.repositories.kind === "error" && (
                  <p className="text-sm text-red-400">
                    {state.repositories.message}
                  </p>
                )}
                {state.repositories.kind === "ok" &&
                  state.repositories.value.length === 0 && (
                    <EmptyState
                      title="No projects yet"
                      description="Register a repository to start. A repo needs only a slug, display name, and URL — no code is executed until you explicitly request a scan."
                    />
                  )}
                {state.repositories.kind === "ok" &&
                  state.repositories.value.length > 0 && (
                    <ul className="divide-y divide-[var(--rz-border)]">
                      {state.repositories.value.slice(0, 5).map((r) => (
                        <li
                          key={r.id}
                          className="py-2 flex items-center justify-between"
                        >
                          <Link
                            href="/dashboard/projects"
                            className="text-sm hover:text-[var(--rz-accent)]"
                          >
                            {r.display_name}
                          </Link>
                          <Badge tone="neutral" mono>
                            {r.status}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                <div className="mt-4 flex gap-2">
                  <Button onClick={() => setRegisterOpen(true)}>
                    Register repository
                  </Button>
                  <Link
                    href="/dashboard/projects"
                    className="text-[12px] self-center text-[var(--rz-fg-muted)] hover:text-[var(--rz-fg)]"
                  >
                    View all →
                  </Link>
                </div>
              </CardBody>
            </Card>

            {/* Platform tile */}
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Platform</CardTitle>
                  <span className="text-[11px] font-mono text-[var(--rz-fg-subtle)]">
                    {state.readiness.kind === "loading"
                      ? "…"
                      : state.readiness.kind === "error"
                        ? "offline"
                        : state.readiness.value.status === "ready"
                          ? "ready"
                          : "degraded"}
                  </span>
                </div>
              </CardHeader>
              <CardBody>
                {state.readiness.kind === "loading" && (
                  <p className="text-sm text-[var(--rz-fg-muted)]">
                    checking…
                  </p>
                )}
                {state.readiness.kind === "error" && (
                  <p className="text-sm text-red-400">
                    {state.readiness.message}
                  </p>
                )}
                {state.readiness.kind === "ok" && (
                  <ul className="space-y-1.5">
                    {Object.entries(state.readiness.value.checks).map(
                      ([svc, result]) => (
                        <li
                          key={svc}
                          className="flex items-center justify-between text-[12px] font-mono"
                        >
                          <span className="text-[var(--rz-fg-muted)]">
                            {svc}
                          </span>
                          <span
                            className={
                              result === "ok"
                                ? "text-emerald-400"
                                : "text-red-400"
                            }
                          >
                            {result}
                          </span>
                        </li>
                      ),
                    )}
                  </ul>
                )}
              </CardBody>
            </Card>

            {/* AI tile */}
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>AI</CardTitle>
                  <span className="text-[11px] font-mono text-[var(--rz-fg-subtle)]">
                    {aiCredentialCount === null
                      ? "…"
                      : aiCredentialCount === 0
                        ? "no key set"
                        : "anthropic · keyed"}
                  </span>
                </div>
              </CardHeader>
              <CardBody>
                {state.aiBudget.kind === "ok" && (
                  <div className="space-y-2 text-[12px] font-mono">
                    <div className="flex justify-between">
                      <span className="text-[var(--rz-fg-muted)]">
                        daily budget
                      </span>
                      <span>${state.aiBudget.value.daily_usd}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[var(--rz-fg-muted)]">
                        used (24h)
                      </span>
                      <span>${state.aiBudget.value.used_usd_24h}</span>
                    </div>
                    <div className="flex justify-between text-[var(--rz-fg-subtle)]">
                      <span>platform max</span>
                      <span>${state.aiBudget.value.max_daily_usd}</span>
                    </div>
                  </div>
                )}
                {state.aiBudget.kind === "error" && (
                  <p className="text-sm text-red-400">
                    {state.aiBudget.message}
                  </p>
                )}
                <div className="mt-4">
                  <Link
                    href="/dashboard/settings/ai"
                    className="text-[12px] text-[var(--rz-fg-muted)] hover:text-[var(--rz-fg)]"
                  >
                    {aiCredentialCount === 0
                      ? "Add your Anthropic key →"
                      : "Manage AI settings →"}
                  </Link>
                </div>
              </CardBody>
            </Card>
          </div>
        </div>
      </main>

      {registerOpen && (
        <RegisterRepositoryModal
          onClose={() => setRegisterOpen(false)}
          onCreated={() => {
            setRegisterOpen(false);
            state.refresh();
          }}
        />
      )}
    </>
  );
}
