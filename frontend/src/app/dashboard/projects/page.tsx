import { Topbar } from "@/components/layout/Topbar";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/Badge";

export default function ProjectsPage() {
  return (
    <>
      <Topbar title="Projects" subtitle="register a repo to start its Project Brain" />
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex flex-col gap-6">
          <Card>
            <CardHeader>
              <CardTitle>All projects</CardTitle>
              <Badge tone="neutral">0 total</Badge>
            </CardHeader>
            <CardBody>
              <EmptyState
                title="Empty"
                description="You haven’t registered any projects. In Phase 5 this list will fill as scans complete and the Project Brain is built."
                action={<Button disabled>Register repository</Button>}
              />
            </CardBody>
          </Card>
        </div>
      </main>
    </>
  );
}
