"use client";

/**
 * Project detail: the repo's metadata + its list of investigations.
 * Clicking an investigation row opens /dashboard/investigations/{id}.
 */

import Link from "next/link";
import { use, useEffect, useState } from "react";

import { Topbar } from "@/components/layout/Topbar";
import { Badge } from "@/components/ui/Badge";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/shared/EmptyState";
import {
  ApiError,
  type BrainScanSummary,
  type InvestigationListItem,
  type Repository,
  getLatestBrainScan,
  listInvestigationsForRepo,
  listRepositories,
} from "@/lib/api";
import { useTenantHeaders } from "@/lib/useAuth";

import { BrainCard } from "../_components/BrainCard";
import { RunTestsCard } from "../_components/RunTestsCard";

type Leaf<T> =
  | { kind: "loading" }
  | { kind: "ok"; value: T }
  | { kind: "error"; message: string };

export default function ProjectDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const headers = useTenantHeaders();
  const [repo, setRepo] = useState<Leaf<Repository | null>>({ kind: "loading" });
  const [invs, setInvs] = useState<Leaf<InvestigationListItem[]>>({
    kind: "loading",
  });
  // undefined = loading, null = no scan yet, value = latest summary
  const [brain, setBrain] = useState<BrainScanSummary | null | undefined>(
    undefined,
  );
  const [brainRev, setBrainRev] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    async function load() {
      try {
        const [all, iv, b] = await Promise.all([
          listRepositories({ headers, signal: controller.signal }),
          listInvestigationsForRepo(id, {
            headers,
            signal: controller.signal,
          }),
          getLatestBrainScan(id, { headers, signal: controller.signal }),
        ]);
        if (cancelled) return;
        const one = all.find((r) => r.id === id) ?? null;
        setRepo({ kind: "ok", value: one });
        setInvs({ kind: "ok", value: iv.investigations });
        setBrain(b);
      } catch (e) {
        if (cancelled || (e instanceof Error && e.name === "AbortError")) return;
        const msg =
          e instanceof ApiError ? e.message : e instanceof Error ? e.message : "error";
        setRepo({ kind: "error", message: msg });
        setInvs({ kind: "error", message: msg });
        setBrain(null);
      }
    }
    load();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [id, headers, brainRev]);

  return (
    <>
      <Topbar
        title={repo.kind === "ok" && repo.value ? repo.value.display_name : "Project"}
        subtitle={repo.kind === "ok" && repo.value ? repo.value.slug : undefined}
        trail={[
          "a-qaadir",
          "personal",
          "projects",
          repo.kind === "ok" && repo.value ? repo.value.slug : id.slice(0, 8),
        ]}
      />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex flex-col gap-5">
          <Card>
            <CardHeader>
              <CardTitle>Repository</CardTitle>
            </CardHeader>
            <CardBody>
              {repo.kind === "loading" && (
                <p className="text-sm text-[var(--rz-fg-muted)]">Loading…</p>
              )}
              {repo.kind === "error" && (
                <p className="text-sm text-red-400">{repo.message}</p>
              )}
              {repo.kind === "ok" && !repo.value && (
                <p className="text-sm text-[var(--rz-fg-muted)]">
                  Project not found in this tenant.
                </p>
              )}
              {repo.kind === "ok" && repo.value && (
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-[12px] font-mono">
                  <dt className="text-[var(--rz-fg-subtle)]">slug</dt>
                  <dd>{repo.value.slug}</dd>
                  <dt className="text-[var(--rz-fg-subtle)]">url</dt>
                  <dd>
                    <a
                      href={repo.value.url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="underline hover:text-[var(--rz-accent)]"
                    >
                      {repo.value.url}
                    </a>
                  </dd>
                  <dt className="text-[var(--rz-fg-subtle)]">default branch</dt>
                  <dd>{repo.value.default_branch ?? "—"}</dd>
                  <dt className="text-[var(--rz-fg-subtle)]">status</dt>
                  <dd>
                    <Badge tone="neutral" mono>
                      {repo.value.status}
                    </Badge>
                  </dd>
                  <dt className="text-[var(--rz-fg-subtle)]">registered</dt>
                  <dd>{new Date(repo.value.created_at).toLocaleString()}</dd>
                </dl>
              )}
            </CardBody>
          </Card>

          {repo.kind === "ok" && repo.value && (
            <>
              <BrainCard
                repoId={id}
                defaultBranch={repo.value.default_branch}
                scan={brain}
                onScanned={() => setBrainRev((n) => n + 1)}
              />
              <RunTestsCard
                repoId={id}
                defaultBranch={repo.value.default_branch}
              />
            </>
          )}

          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle>Investigations</CardTitle>
                <span className="text-[11px] font-mono text-[var(--rz-fg-subtle)]">
                  {invs.kind === "ok" ? `${invs.value.length} total` : "…"}
                </span>
              </div>
            </CardHeader>
            <CardBody>
              {invs.kind === "loading" && (
                <p className="text-sm text-[var(--rz-fg-muted)]">Loading…</p>
              )}
              {invs.kind === "error" && (
                <p className="text-sm text-red-400">{invs.message}</p>
              )}
              {invs.kind === "ok" && invs.value.length === 0 && (
                <EmptyState
                  title="No investigations yet"
                  description="Investigations are created when a failing test is recorded for this repo. The clone-and-run pipeline is coming in a later phase; for now, backend-side seeding (`scripts/seed_example_investigation.py`) creates demo ones against the dev DB so you can see the UI work."
                />
              )}
              {invs.kind === "ok" && invs.value.length > 0 && (
                <ul className="divide-y divide-[var(--rz-border)]">
                  {invs.value.map((i) => (
                    <li key={i.id} className="py-3">
                      <Link
                        href={`/dashboard/investigations/${i.id}`}
                        className="flex items-start gap-3 group"
                      >
                        <Badge
                          tone={i.source === "ai" ? "accent" : "neutral"}
                          mono
                        >
                          {i.source}
                        </Badge>
                        <div className="flex-1 min-w-0">
                          <div className="font-mono text-[12px] text-[var(--rz-fg)] group-hover:text-[var(--rz-accent)] truncate">
                            {i.failing_test.classname}::{i.failing_test.name}
                          </div>
                          {i.top_hypothesis_summary && (
                            <p className="mt-0.5 text-[11px] text-[var(--rz-fg-muted)] truncate">
                              {i.top_hypothesis_summary}
                            </p>
                          )}
                        </div>
                        <span className="text-[11px] font-mono text-[var(--rz-fg-subtle)]">
                          {new Date(i.created_at).toLocaleString()}
                        </span>
                      </Link>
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
