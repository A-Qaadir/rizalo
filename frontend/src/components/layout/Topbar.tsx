"use client";

import { Badge } from "@/components/ui/Badge";

export function Topbar({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <header className="h-14 shrink-0 flex items-center justify-between px-5 border-b border-[var(--rz-border)] bg-[var(--rz-surface)]">
      <div>
        <h1 className="text-sm font-semibold tracking-tight text-[var(--rz-fg)]">
          {title}
        </h1>
        {subtitle && (
          <p className="text-xs text-[var(--rz-fg-muted)]">{subtitle}</p>
        )}
      </div>
      <div className="flex items-center gap-2">
        <Badge tone="accent">L0–L3 default</Badge>
        <Badge tone="neutral">a-qaadir@local</Badge>
      </div>
    </header>
  );
}
