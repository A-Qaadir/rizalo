"use client";

import { cn } from "@/lib/cn";

/**
 * A thin vertical rail on the far left, always visible.
 * Shows at-a-glance platform posture: environment, autonomy ceiling,
 * sandbox state, AI provider — the things an operator would want to
 * see without clicking.
 */
export function StatusRail() {
  return (
    <aside
      aria-label="Platform status rail"
      className="hidden md:flex w-6 shrink-0 flex-col items-center justify-between py-3 bg-[var(--rz-rail)] border-r border-[var(--rz-border)]"
    >
      <div className="flex flex-col items-center gap-3">
        <RailDot title="ENV · local dev" tone="neutral" />
        <RailDot title="AUTONOMY · L3 verify" tone="accent" />
        <RailDot title="SANDBOX · not running" tone="warn" />
        <RailDot title="AI · anthropic" tone="info" />
      </div>
      <span
        className="rz-mono text-[9px] tracking-widest text-[var(--rz-fg-subtle)]"
        style={{ writingMode: "vertical-rl", transform: "rotate(180deg)" }}
      >
        RIZALO · PHASE 3
      </span>
    </aside>
  );
}

function RailDot({
  title,
  tone,
}: {
  title: string;
  tone: "neutral" | "accent" | "warn" | "info";
}) {
  const bg: Record<typeof tone, string> = {
    neutral: "bg-[var(--rz-fg-subtle)]",
    accent: "bg-[var(--rz-accent)]",
    warn: "bg-[var(--rz-warn)]",
    info: "bg-[var(--rz-info)]",
  };
  return (
    <span title={title} className={cn("h-1.5 w-1.5 rounded-full", bg[tone])} />
  );
}
