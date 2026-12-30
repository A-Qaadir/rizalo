import { Topbar } from "@/components/layout/Topbar";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/Badge";

export default function ProjectsPage() {
  return (
    <>
      <Topbar
        title="Projects"
        subtitle="register a repo to start a Project Brain"
        trail={["a-qaadir", "personal", "projects"]}
      />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex flex-col gap-5">
          <Card>
            <CardHeader>
              <CardTitle>All projects</CardTitle>
              <Badge tone="neutral" mono>0 total</Badge>
            </CardHeader>
            <CardBody>
              <EmptyState
                title="Empty"
                description="No projects are registered yet. In Phase 5 this list fills as scans complete and each Project Brain is built, with revision and status shown inline."
                action={<Button disabled>Register repository</Button>}
              />
            </CardBody>
          </Card>
        </div>
      </main>
    </>
  );
}
