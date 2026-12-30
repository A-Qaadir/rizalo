import Link from "next/link";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/shared/EmptyState";

export default function NotFound() {
  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <EmptyState
        title="Not found"
        description="This page doesn’t exist, or it hasn’t been built yet."
        action={
          <Link href="/dashboard">
            <Button>Back to workspace</Button>
          </Link>
        }
      />
    </main>
  );
}
