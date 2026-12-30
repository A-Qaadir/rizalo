import { Topbar } from "@/components/layout/Topbar";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/shared/EmptyState";

export default function WorkspaceOverview() {
  return (
    <>
      <Topbar
        title="Workspace overview"
        subtitle="personal · phase 3 preview · no backend yet"
      />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex flex-col gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Projects</CardTitle>
              <Badge tone="neutral">0 total</Badge>
            </CardHeader>
            <CardBody>
              <EmptyState
                title="No projects yet"
                description="Register a Git repository to build its Project Brain. Local and GitHub repositories are supported; GitHub registration is read-only by default."
                action={
                  <div className="flex gap-2">
                    <Button disabled>Register repository</Button>
                    <Button variant="secondary" disabled>
                      Install local agent
                    </Button>
                  </div>
                }
              />
              <p className="mt-2 text-center text-xs text-[var(--rz-fg-subtle)]">
                These buttons are disabled by design. They come online in Phase 4
                when the backend ships.
              </p>
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Platform status</CardTitle>
              <Badge tone="warn">waiting for backend</Badge>
            </CardHeader>
            <CardBody>
              <ul className="text-sm flex flex-col gap-2">
                <li className="flex items-center justify-between">
                  <span className="text-[var(--rz-fg-muted)]">API gateway</span>
                  <Badge tone="warn">not running</Badge>
                </li>
                <li className="flex items-center justify-between">
                  <span className="text-[var(--rz-fg-muted)]">PostgreSQL</span>
                  <Badge tone="warn">not running</Badge>
                </li>
                <li className="flex items-center justify-between">
                  <span className="text-[var(--rz-fg-muted)]">Redis</span>
                  <Badge tone="warn">not running</Badge>
                </li>
                <li className="flex items-center justify-between">
                  <span className="text-[var(--rz-fg-muted)]">Sandbox pool</span>
                  <Badge tone="warn">not running</Badge>
                </li>
              </ul>
              <p className="mt-4 text-xs text-[var(--rz-fg-subtle)]">
                Phase 3 is UI only. No data on this page is fabricated — the
                services listed above are genuinely not running.
              </p>
            </CardBody>
          </Card>
        </div>
      </main>
    </>
  );
}
