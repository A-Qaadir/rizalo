"use client";

/**
 * Single-investigation view: failing test + ranked hypotheses +
 * existing test proposals + "Generate proposal" button (heuristic
 * or AI).
 *
 * Real API only. Respects every failure mode from #35/#36:
 *   503 → no key or vault unset (AI path)
 *   429 → over daily budget (AI path)
 *   502 → provider failed (AI path) — never silently downgrades
 */

import Link from "next/link";
import { use, useEffect, useState } from "react";

import { Topbar } from "@/components/layout/Topbar";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import {
  ApiError,
  type InvestigationDetail,
  type TestProposal,
  createTestProposal,
  getInvestigation,
  listTestProposals,
} from "@/lib/api";
import { useTenantHeaders } from "@/lib/useAuth";

type Leaf<T> =
  | { kind: "loading" }
  | { kind: "ok"; value: T }
  | { kind: "error"; message: string; status?: number };

export default function InvestigationDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const headers = useTenantHeaders();
  const [inv, setInv] = useState<Leaf<InvestigationDetail>>({
    kind: "loading",
  });
  const [proposals, setProposals] = useState<Leaf<TestProposal[]>>({
    kind: "loading",
  });
  const [revision, setRevision] = useState(0);
  const [generating, setGenerating] = useState<null | "heuristic" | "ai">(null);
  const [generateErr, setGenerateErr] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function load() {
      try {
        const [i, p] = await Promise.all([
          getInvestigation(id, { headers, signal: controller.signal }),
          listTestProposals(id, { headers, signal: controller.signal }),
        ]);
        if (cancelled) return;
        setInv({ kind: "ok", value: i });
        setProposals({ kind: "ok", value: p.proposals });
      } catch (e) {
        if (cancelled || (e instanceof Error && e.name === "AbortError")) return;
        const msg =
          e instanceof ApiError ? e.message : e instanceof Error ? e.message : "error";
        const status = e instanceof ApiError ? e.status : undefined;
        setInv({ kind: "error", message: msg, status });
        setProposals({ kind: "error", message: msg, status });
      }
    }
    load();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [id, headers, revision]);

  async function generate(source: "heuristic" | "ai") {
    setGenerating(source);
    setGenerateErr(null);
    try {
      await createTestProposal(id, source, { headers });
      setRevision((n) => n + 1);
    } catch (e) {
      setGenerateErr(
        e instanceof ApiError
          ? `[${e.status}] ${e.message}`
          : e instanceof Error
            ? e.message
            : String(e),
      );
    } finally {
      setGenerating(null);
    }
  }

  return (
    <>
      <Topbar
        title="Investigation"
        subtitle={inv.kind === "ok" ? inv.value.failing_test.name : "…"}
        trail={["a-qaadir", "personal", "investigations", id.slice(0, 8)]}
      />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex flex-col gap-5">
          {inv.kind === "loading" && (
            <p className="text-sm text-[var(--rz-fg-muted)]">Loading…</p>
          )}
          {inv.kind === "error" && (
            <Card>
              <CardBody>
                <p className="text-sm text-red-400">
                  {inv.status === 404
                    ? "Investigation not found (or not in this tenant)."
                    : `Failed to load: ${inv.message}`}
                </p>
                <Link
                  href="/dashboard/projects"
                  className="mt-3 inline-block text-xs text-[var(--rz-fg-muted)] hover:text-[var(--rz-fg)]"
                >
                  ← back to projects
                </Link>
              </CardBody>
            </Card>
          )}

          {inv.kind === "ok" && (
            <>
              <FailingTestCard inv={inv.value} />
              <HypothesesCard inv={inv.value} />
              <ProposalsCard
                proposals={proposals}
                generating={generating}
                onGenerate={generate}
                error={generateErr}
              />
            </>
          )}
        </div>
      </main>
    </>
  );
}

function FailingTestCard({ inv }: { inv: InvestigationDetail }) {
  const t = inv.failing_test;
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle>Failing test</CardTitle>
          <div className="flex gap-2">
            <Badge tone="bad" mono>
              {t.outcome}
            </Badge>
            <Badge tone="neutral" mono>
              {inv.source}
            </Badge>
          </div>
        </div>
      </CardHeader>
      <CardBody>
        <div className="font-mono text-sm">
          {t.classname}
          <span className="text-[var(--rz-fg-subtle)]">::</span>
          {t.name}
        </div>
        {t.file && (
          <p className="mt-1 text-[11px] font-mono text-[var(--rz-fg-subtle)]">
            {t.file}
            {t.line ? `:${t.line}` : ""}
          </p>
        )}
        {t.message && (
          <pre className="mt-3 text-[12px] font-mono bg-[var(--rz-surface-2)] rz-hairline rounded-sm p-3 whitespace-pre-wrap text-[var(--rz-fg)]">
            {t.message}
          </pre>
        )}
      </CardBody>
    </Card>
  );
}

function HypothesesCard({ inv }: { inv: InvestigationDetail }) {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle>Ranked hypotheses</CardTitle>
          <span className="text-[11px] font-mono text-[var(--rz-fg-subtle)]">
            {inv.hypotheses.length} total
          </span>
        </div>
      </CardHeader>
      <CardBody>
        {inv.hypotheses.length === 0 ? (
          <p className="text-sm text-[var(--rz-fg-muted)]">
            The investigation produced no hypotheses. The test proposal will
            be a scaffold pinned to the failing test only.
          </p>
        ) : (
          <ol className="space-y-4">
            {inv.hypotheses.map((h) => (
              <li key={h.id} className="flex flex-col gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-[11px] font-mono text-[var(--rz-fg-subtle)]">
                    #{h.rank}
                  </span>
                  <span className="text-sm font-medium flex-1">
                    {h.summary}
                  </span>
                  <Badge
                    tone={h.confidence >= 0.5 ? "good" : "neutral"}
                    mono
                  >
                    {(h.confidence * 100).toFixed(0)}%
                  </Badge>
                </div>
                <p className="text-[12px] text-[var(--rz-fg-muted)] ml-6 whitespace-pre-wrap">
                  {h.rationale}
                </p>
                {h.evidence.length > 0 && (
                  <ul className="ml-6 text-[11px] font-mono text-[var(--rz-fg-subtle)] space-y-0.5">
                    {h.evidence.map((e, i) => (
                      <li key={i}>
                        {String(e.path ?? "")}
                        {e.line !== undefined && e.line !== null
                          ? `:${String(e.line)}`
                          : ""}
                        {e.note ? ` — ${String(e.note)}` : ""}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ol>
        )}
      </CardBody>
    </Card>
  );
}

function ProposalsCard({
  proposals,
  generating,
  onGenerate,
  error,
}: {
  proposals: Leaf<TestProposal[]>;
  generating: null | "heuristic" | "ai";
  onGenerate: (s: "heuristic" | "ai") => void;
  error: string | null;
}) {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle>Test proposals</CardTitle>
          <div className="flex gap-2">
            <Button
              onClick={() => onGenerate("heuristic")}
              disabled={generating !== null}
            >
              {generating === "heuristic" ? "Generating…" : "Generate (heuristic)"}
            </Button>
            <Button
              onClick={() => onGenerate("ai")}
              disabled={generating !== null}
            >
              {generating === "ai" ? "Generating…" : "Generate (AI)"}
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardBody>
        {error && (
          <div className="mb-3 text-[12px] font-mono text-red-400 bg-[var(--rz-surface-2)] rz-hairline rounded-sm p-2">
            {error}
          </div>
        )}
        {proposals.kind === "loading" && (
          <p className="text-sm text-[var(--rz-fg-muted)]">Loading…</p>
        )}
        {proposals.kind === "error" && (
          <p className="text-sm text-red-400">{proposals.message}</p>
        )}
        {proposals.kind === "ok" && proposals.value.length === 0 && (
          <p className="text-sm text-[var(--rz-fg-muted)]">
            No proposals yet. Click <em>Generate (heuristic)</em> for a
            deterministic scaffold, or <em>Generate (AI)</em> if your
            Anthropic key is set up under Settings → AI.
          </p>
        )}
        {proposals.kind === "ok" &&
          proposals.value.map((p) => (
            <details key={p.id} className="border-b border-[var(--rz-border)] py-3">
              <summary className="cursor-pointer list-none flex items-center gap-2">
                <Badge
                  tone={p.source === "ai" ? "accent" : "neutral"}
                  mono
                >
                  {p.source}
                </Badge>
                <span className="font-mono text-[12px]">{p.file_path}</span>
                <span className="text-[11px] text-[var(--rz-fg-subtle)] ml-auto">
                  {new Date(p.created_at).toLocaleString()}
                </span>
              </summary>
              <div className="mt-3 flex flex-col gap-2">
                <p className="text-sm">{p.summary}</p>
                <p className="text-[12px] text-[var(--rz-fg-muted)] whitespace-pre-wrap">
                  {p.rationale}
                </p>
                <pre className="text-[12px] font-mono bg-[var(--rz-surface-2)] rz-hairline rounded-sm p-3 overflow-x-auto whitespace-pre">
                  {p.code}
                </pre>
              </div>
            </details>
          ))}
      </CardBody>
    </Card>
  );
}
