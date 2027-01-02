"use client";

/**
 * Clone-run-investigate card. Kicks off the real pipeline:
 *   POST /repositories/{id}/revisions/{sha}/test-runs
 *
 * On success, summarises pass/fail counts and surfaces the
 * investigation IDs created (one per failing test). Each is a
 * link to /dashboard/investigations/{id} so you can jump directly
 * into the failure you want to look at.
 *
 * On failure, surfaces the backend's message verbatim (clone
 * rejection → 400, sandbox timeout → 500 with a clear reason).
 */

import Link from "next/link";
import { useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import {
  ApiError,
  type PipelineResult,
  startTestRun,
} from "@/lib/api";
import { useTenantHeaders } from "@/lib/useAuth";

type Props = {
  repoId: string;
  defaultBranch: string | null;
};

export function RunTestsCard({ repoId, defaultBranch }: Props) {
  const headers = useTenantHeaders();
  const [sha, setSha] = useState("");
  const [testPath, setTestPath] = useState("tests");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PipelineResult | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    setResult(null);
    try {
      const r = await startTestRun(
        repoId, sha.trim(),
        { test_path: testPath.trim(), walltime_seconds: 180 },
        { headers },
      );
      setResult(r);
    } catch (e) {
      setError(
        e instanceof ApiError
          ? `[${e.status}] ${e.code ?? "error"}: ${e.message}`
          : e instanceof Error
            ? e.message
            : String(e),
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle>Run test suite</CardTitle>
          {result && (
            <Badge
              tone={result.failed > 0 ? "bad" : result.status === "ok" ? "good" : "warn"}
              mono
            >
              {result.status}
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardBody>
        <p className="text-sm text-[var(--rz-fg-muted)] mb-3">
          Clones the revision, runs pytest in the rootless-Docker sandbox
          (<span className="font-mono">--network=none</span>,{" "}
          <span className="font-mono">--read-only</span>, dropped caps,
          3-minute walltime), and auto-creates an Investigation with
          ranked hypotheses for every failing test.
        </p>

        <form onSubmit={submit} className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-[12px]">
            <span className="text-[var(--rz-fg-muted)]">
              commit SHA{" "}
              <span className="text-[var(--rz-fg-subtle)] font-mono">
                (40 hex chars{defaultBranch ? ` from ${defaultBranch}` : ""})
              </span>
            </span>
            <input
              value={sha}
              onChange={(e) => setSha(e.target.value)}
              placeholder="abcd1234… (40 hex chars)"
              required
              pattern="[0-9a-fA-F]{7,40}"
              className="bg-[var(--rz-surface-2)] rz-hairline rounded-sm px-2 py-1.5 text-sm font-mono outline-none focus:border-[var(--rz-accent)]"
            />
          </label>

          <label className="flex flex-col gap-1 text-[12px]">
            <span className="text-[var(--rz-fg-muted)]">
              test path{" "}
              <span className="text-[var(--rz-fg-subtle)] font-mono">
                ([A-Za-z0-9_./*-]+; forwarded verbatim to pytest)
              </span>
            </span>
            <input
              value={testPath}
              onChange={(e) => setTestPath(e.target.value)}
              placeholder="tests"
              required
              pattern="[A-Za-z0-9_./*-]+"
              className="bg-[var(--rz-surface-2)] rz-hairline rounded-sm px-2 py-1.5 text-sm font-mono outline-none focus:border-[var(--rz-accent)]"
            />
          </label>

          <div className="flex justify-end">
            <Button type="submit" disabled={submitting}>
              {submitting ? "Running…" : "Run tests"}
            </Button>
          </div>
        </form>

        {error && (
          <div className="mt-3 text-[12px] font-mono text-red-400 bg-[var(--rz-surface-2)] rz-hairline rounded-sm p-2">
            {error}
          </div>
        )}

        {result && (
          <div className="mt-4 flex flex-col gap-3">
            <div className="grid grid-cols-5 gap-3 text-[12px] font-mono">
              <Stat label="total" value={result.total} />
              <Stat label="passed" value={result.passed} tone={result.passed > 0 ? "good" : undefined} />
              <Stat label="failed" value={result.failed} tone={result.failed > 0 ? "bad" : undefined} />
              <Stat label="errored" value={result.errored} tone={result.errored > 0 ? "bad" : undefined} />
              <Stat label="skipped" value={result.skipped} />
            </div>
            {result.investigation_ids.length > 0 && (
              <div className="mt-2">
                <p className="text-[12px] text-[var(--rz-fg-muted)] mb-2">
                  {result.investigation_ids.length} investigation
                  {result.investigation_ids.length === 1 ? "" : "s"} created:
                </p>
                <ul className="space-y-1">
                  {result.investigation_ids.map((id) => (
                    <li key={id}>
                      <Link
                        href={`/dashboard/investigations/${id}`}
                        className="text-[12px] font-mono text-[var(--rz-accent)] hover:underline"
                      >
                        {id} →
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        <p className="mt-3 text-[10px] text-[var(--rz-fg-subtle)]">
          Rate-limited 2/min per tenant. The sandbox has{" "}
          <span className="font-mono">--network=none</span>, so the test
          suite cannot install dependencies at runtime — any{" "}
          <span className="font-mono">pip install</span> step must be
          built into a custom runner image (coming in a later phase). For
          now this works best on repos whose tests import only the
          repo's own code.
        </p>
      </CardBody>
    </Card>
  );
}

function Stat({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone?: "good" | "bad";
}) {
  const color =
    tone === "good"
      ? "text-emerald-400"
      : tone === "bad"
        ? "text-red-400"
        : "text-[var(--rz-fg)]";
  return (
    <div>
      <div className="text-[var(--rz-fg-subtle)]">{label}</div>
      <div className={`text-lg ${color}`}>{value}</div>
    </div>
  );
}
