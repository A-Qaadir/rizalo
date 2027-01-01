"use client";

import { Kbd } from "@/components/ui/Kbd";
import { AutonomyBadge } from "@/components/shared/AutonomyBadge";
import { HealthBadge } from "@/components/shared/HealthBadge";
import { useCommandPalette } from "@/components/layout/CommandPalette";

export function Topbar({
  title,
  subtitle,
  trail,
}: {
  title: string;
  subtitle?: string;
  trail?: string[];
}) {
  const palette = useCommandPalette();
  return (
    <header className="h-11 shrink-0 flex items-center justify-between pl-4 pr-3 border-b border-[var(--rz-border)] bg-[var(--rz-bg-raised)]">
      <div className="flex items-center gap-3 min-w-0">
        {trail && trail.length > 0 && (
          <nav aria-label="Breadcrumb" className="hidden lg:flex items-center gap-1 text-[11px] font-mono text-[var(--rz-fg-subtle)]">
            {trail.map((seg, i) => (
              <span key={i} className="flex items-center gap-1">
                {i > 0 && <span className="text-[var(--rz-fg-subtle)]">/</span>}
                <span className="text-[var(--rz-fg-muted)]">{seg}</span>
              </span>
            ))}
          </nav>
        )}
        <div className="flex items-baseline gap-3 min-w-0">
          <h1 className="text-[13px] font-semibold tracking-tight text-[var(--rz-fg)] truncate">
            {title}
          </h1>
          {subtitle && (
            <p className="text-[11px] text-[var(--rz-fg-muted)] truncate">
              {subtitle}
            </p>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          onClick={palette.open}
          className="group hidden md:flex items-center gap-2 h-7 pl-2 pr-1.5 rounded-sm bg-[var(--rz-surface-2)] rz-hairline text-[12px] text-[var(--rz-fg-muted)] hover:text-[var(--rz-fg)]"
        >
          <span className="opacity-60">⌕</span>
          <span>Jump to…</span>
          <span className="flex items-center gap-0.5">
            <Kbd>⌘</Kbd>
            <Kbd>K</Kbd>
          </span>
        </button>
        <AutonomyBadge max={3} />
        <span className="hidden lg:inline-flex items-center text-[var(--rz-fg-muted)]">
          <HealthBadge />
        </span>
        <span className="hidden lg:inline text-[11px] font-mono text-[var(--rz-fg-muted)]">
          a-qaadir
          <span className="text-[var(--rz-fg-subtle)]">@local</span>
        </span>
      </div>
    </header>
  );
}
