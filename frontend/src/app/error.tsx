"use client";

import { Button } from "@/components/ui/Button";
import { ErrorState } from "@/components/shared/ErrorState";

export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <ErrorState
        title="Something went wrong"
        description={error.message || "An unexpected error occurred rendering this page."}
        correlationId={error.digest}
        action={<Button onClick={() => reset()}>Try again</Button>}
      />
    </main>
  );
}
