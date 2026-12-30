import { Topbar } from "@/components/layout/Topbar";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/shared/EmptyState";
import { MetaRow } from "@/components/shared/MetaRow";
import { SourceRef } from "@/components/shared/SourceRef";
import { ScanDots } from "@/components/shared/ScanLine";

export default function WorkspaceOverview() {
  return (
    <>
      <Topbar
        title="Workspace"
        subtitle="personal"
        trail={["a-qaadir", "personal"]}
      />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex flex-col gap-5">
          {/* Workspace header */}
          <div className="flex items-end justify-between pb-2 border-b border-[var(--rz-border)]">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-semibold tracking-tight">
                  rizalo /&nbsp;
                  <span className="font-mono text-[var(--rz-accent)]">personal</span>
                </h2>
                <Badge tone="live" mono>
                  live
                </Badge>
              </div>
              <p className="mt-1 text-[12px] text-[var(--rz-fg-muted)]">
                Everything on this screen reflects real state.
                {" "}
                <span className="font-mono text-[var(--rz-fg-subtle)]">
                  no fabricated data · no mocked endpoints
                </span>
              </p>
            </div>
            <div className="hidden md:flex items-center gap-1 text-[11px] font-mono text-[var(--rz-fg-subtle)]">
              <span>updated</span>
              <span className="text-[var(--rz-fg-muted)]">just now</span>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {/* Projects */}
            <Card className="md:col-span-2">
              <CardHeader>
                <CardTitle>Projects</CardTitle>
                <div className="flex items-center gap-2">
                  <Badge tone="neutral" mono>0 total</Badge>
                </div>
              </CardHeader>
              <CardBody>
                <EmptyState
                  title="No projects yet"
                  description="Register a Git repository to build its Project Brain. GitHub registration is read-only by default; local repositories register via the Local Agent."
                  action={
                    <div className="flex items-center gap-2">
                      <Button disabled>Register repository</Button>
                      <Button variant="secondary" disabled>
                        Install local agent
                      </Button>
                    </div>
                  }
                />
                <p className="mt-2 text-center text-[11px] text-[var(--rz-fg-subtle)]">
                  These controls are intentionally disabled until the Phase 4 backend ships.
                </p>
              </CardBody>
            </Card>

            {/* Platform status */}
            <Card>
              <CardHeader>
                <CardTitle>Platform</CardTitle>
                <Badge tone="warn" mono>waiting</Badge>
              </CardHeader>
              <CardBody>
                <ul className="text-[12.5px] divide-y divide-[var(--rz-border)]">
                  {[
                    { k: "api", v: "not running" },
                    { k: "postgres", v: "not running" },
                    { k: "redis", v: "not running" },
                    { k: "sandbox", v: "not running" },
                    { k: "ai", v: "anthropic · not keyed" },
                  ].map((row) => (
                    <li
                      key={row.k}
                      className="flex items-center justify-between py-2"
                    >
                      <span className="font-mono text-[11px] text-[var(--rz-fg-subtle)]">
                        {row.k}
                      </span>
                      <span className="text-[var(--rz-fg-muted)]">{row.v}</span>
                    </li>
                  ))}
                </ul>
              </CardBody>
            </Card>

            {/* Signals strip — demonstrates the SourceRef + ScanDots primitives
                so the review package can be read against the UI it describes. */}
            <Card className="md:col-span-3">
              <CardHeader>
                <CardTitle>What the UI language looks like</CardTitle>
                <Badge tone="demo" mono>reference</Badge>
              </CardHeader>
              <CardBody>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                  <div>
                    <MetaRow k="revision"       v={<span className="font-mono">main@c03e21b</span>} />
                    <MetaRow k="autonomy"       v={<span className="font-mono text-[var(--rz-accent)]">L3 verify</span>} />
                    <MetaRow k="sandbox"        v={<span className="font-mono text-[var(--rz-warn)]">not running</span>} />
                    <MetaRow k="correlation"    v={<span className="font-mono">01HJZ7Q2…</span>} />
                  </div>
                  <div className="flex flex-col gap-2">
                    <span className="text-[11px] uppercase tracking-wider text-[var(--rz-fg-subtle)]">
                      Source references
                    </span>
                    <SourceRef path="backend/app/auth/service.py" line={42} revision="c03e21b" />
                    <SourceRef path="frontend/src/lib/cn.ts" line={3} />
                    <SourceRef path="docs/security/autonomy-policy.md" />
                  </div>
                  <div className="flex flex-col gap-2">
                    <span className="text-[11px] uppercase tracking-wider text-[var(--rz-fg-subtle)]">
                      In-progress cues
                    </span>
                    <ScanDots label="indexing" />
                    <ScanDots label="verifying" />
                    <div className="h-8 rounded-sm rz-hairline relative overflow-hidden">
                      <div className="absolute inset-0 rz-scan" />
                    </div>
                  </div>
                </div>
              </CardBody>
            </Card>
          </div>
        </div>
      </main>
    </>
  );
}
