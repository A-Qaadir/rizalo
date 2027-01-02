"use client";

/**
 * Project Brain card — shows the latest scan for this repo plus a
 * Scan button. POSTs the scan with a revision sha the user enters
 * (usually a short-hash from git). Honest about states:
 *
 *   - never scanned       → "No scan yet" + form
 *   - running             → status badge (polled by parent)
 *   - ok                  → counts by kind
 *   - error/timeout/too_large → the backend's error message verbatim
 *
 * The scan button is rate-limited server-side to 5/min/tenant.
 */

import { useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import {
  ApiError,
  type BrainScanSummary,
  startBrainScan,
} from "@/lib/api";

type Props = {
  repoId: string;
  defaultBranch: string | null;
  scan: BrainScanSummary | null | undefined;
  /** Called after a successful POST; parent re-fetches latest. */
  onScanned: () => void;
};

export function BrainCard({ repoId, defaultBranch, scan, onScanned }: Props) {
  const [sha, setSha] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await startBrainScan(repoId, sha.trim());
      onScanned();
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
          <CardTitle>Project Brain</CardTitle>
          {scan && <StatusBadge status={scan.scan.status} />}
        </div>
      </CardHeader>
      <CardBody>
        {scan === undefined && (
          <p className="text-sm text-[var(--rz-fg-muted)]">Loading…</p>
        )}
        {scan === null && (
          <p className="text-sm text-[var(--rz-fg-muted)] mb-3">
            No scan yet. Paste a commit SHA below to analyse this
            repository. The scan clones with{" "}
            <span className="font-mono">--depth=1</span>, extracts Python
            symbols with the AST, and deletes the workspace when done.
          </p>
        )}

        {scan && scan.scan.status === "ok" && (
          <div className="mb-4">
            <div className="text-2xl font-mono">
              {scan.scan.symbol_count}
              <span className="text-[12px] text-[var(--rz-fg-muted)] ml-2">
                symbols
              </span>
            </div>
            <ul className="mt-2 space-y-1 text-[12px] font-mono">
              {Object.entries(scan.counts_by_kind).map(([kind, n]) => (
                <li
                  key={kind}
                  className="flex items-center justify-between max-w-xs"
                >
                  <span className="text-[var(--rz-fg-muted)]">{kind}</span>
                  <span>{n}</span>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[11px] font-mono text-[var(--rz-fg-subtle)]">
              scanned {new Date(scan.scan.created_at).toLocaleString()}
              {scan.scan.languages.length > 0
                ? ` · ${scan.scan.languages.join(", ")}`
                : ""}
            </p>
          </div>
        )}

        {scan && scan.scan.status !== "ok" && scan.scan.error && (
          <div className="mb-4 text-[12px] font-mono text-red-400 bg-[var(--rz-surface-2)] rz-hairline rounded-sm p-2">
            {scan.scan.error}
          </div>
        )}

        <form onSubmit={submit} className="flex gap-2 items-end">
          <label className="flex flex-col gap-1 text-[12px] flex-1">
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
          <Button type="submit" disabled={submitting}>
            {submitting ? "Scanning…" : scan ? "Rescan" : "Scan"}
          </Button>
        </form>
        {error && (
          <div className="mt-2 text-[12px] font-mono text-red-400">{error}</div>
        )}
        <p className="mt-2 text-[10px] text-[var(--rz-fg-subtle)]">
          Only HTTPS repos, depth=1, 5 minute walltime, 100 MB cap. Private
          repos need the credential-per-repo endpoint that lands in a later phase.
        </p>
      </CardBody>
    </Card>
  );
}

function StatusBadge({ status }: { status: string }) {
  const tone =
    status === "ok"
      ? "good"
      : status === "running"
        ? "warn"
        : status === "error" || status === "timeout" || status === "too_large"
          ? "bad"
          : "neutral";
  return (
    <Badge tone={tone as "good" | "warn" | "bad" | "neutral"} mono>
      {status}
    </Badge>
  );
}
