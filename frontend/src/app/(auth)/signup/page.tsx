"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";

type Status = "idle" | "loading" | "error";

export default function SignupPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus("loading");
    setError(null);
    await new Promise((r) => setTimeout(r, 400));
    setStatus("error");
    setError(
      "Account creation needs the backend, which ships in Phase 4. Nothing was sent anywhere.",
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Create your RIZALO account</CardTitle>
        <Badge tone="demo">Phase 3 · ui only</Badge>
      </CardHeader>
      <CardBody>
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <Input
            label="Full name"
            name="name"
            autoComplete="name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <Input
            label="Email"
            name="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Input
            label="Password"
            name="password"
            type="password"
            autoComplete="new-password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            hint="Minimum 8 characters."
            error={error ?? undefined}
          />
          <Button type="submit" disabled={status === "loading" || !email || !password || !name}>
            {status === "loading" ? "Creating…" : "Create account"}
          </Button>
          <div className="pt-2 text-sm text-[var(--rz-fg-muted)]">
            Already have an account?{" "}
            <Link href="/login" className="text-[var(--rz-accent)] hover:underline">
              Sign in
            </Link>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}
