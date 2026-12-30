"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";

type Status = "idle" | "loading" | "error";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus("loading");
    setError(null);
    // Phase 3: no backend yet. We don't fake a session — we show the
    // honest "backend not available" state and offer the UI preview.
    await new Promise((r) => setTimeout(r, 400));
    setStatus("error");
    setError(
      "Backend is not running. The API ships in Phase 4. Use “Preview the shell” to inspect the workspace UI.",
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Sign in</CardTitle>
        <Badge tone="demo">Phase 3 · ui only</Badge>
      </CardHeader>
      <CardBody>
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <Input
            label="Email"
            name="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
          />
          <Input
            label="Password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            error={error ?? undefined}
          />
          <Button
            type="submit"
            disabled={status === "loading" || !email || !password}
          >
            {status === "loading" ? "Signing in…" : "Sign in"}
          </Button>
          <div className="pt-2 flex items-center justify-between text-sm">
            <Link
              href="/signup"
              className="text-[var(--rz-accent)] hover:underline"
            >
              Create an account
            </Link>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => router.push("/dashboard")}
            >
              Preview the shell →
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}
