"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/cn";

type Item = { href: string; label: string; disabled?: boolean };

const items: Item[] = [
  { href: "/dashboard", label: "Overview" },
  { href: "/dashboard/projects", label: "Projects" },
  { href: "/dashboard/investigations", label: "Investigations", disabled: true },
  { href: "/dashboard/repairs", label: "Repairs", disabled: true },
  { href: "/dashboard/security", label: "Security", disabled: true },
  { href: "/dashboard/risk", label: "Risk", disabled: true },
  { href: "/dashboard/memory", label: "Memory", disabled: true },
  { href: "/dashboard/settings", label: "Settings", disabled: true },
];

export function Sidebar() {
  const pathname = usePathname();
  return (
    <aside
      aria-label="Primary"
      className="hidden md:flex md:w-60 shrink-0 border-r border-[var(--rz-border)] bg-[var(--rz-surface)] flex-col"
    >
      <div className="h-14 flex items-center px-5 border-b border-[var(--rz-border)]">
        <Link
          href="/dashboard"
          className="flex items-center gap-2 font-semibold tracking-tight"
        >
          <span className="h-5 w-5 rounded-sm bg-[var(--rz-accent)]" />
          <span>RIZALO</span>
        </Link>
      </div>
      <nav className="p-3 flex flex-col gap-0.5 text-sm">
        {items.map((it) => {
          const active = pathname === it.href;
          const className = cn(
            "px-3 h-9 flex items-center rounded-md",
            active
              ? "bg-[var(--rz-surface-2)] text-[var(--rz-fg)] border border-[var(--rz-border)]"
              : "text-[var(--rz-fg-muted)] hover:bg-[var(--rz-surface-2)] hover:text-[var(--rz-fg)]",
            it.disabled &&
              "opacity-40 pointer-events-none select-none",
          );
          if (it.disabled) {
            return (
              <span
                key={it.href}
                className={className}
                aria-disabled="true"
                title="Comes online in a later phase"
              >
                {it.label}
              </span>
            );
          }
          return (
            <Link key={it.href} href={it.href} className={className}>
              {it.label}
            </Link>
          );
        })}
      </nav>
      <div className="mt-auto p-3 text-xs text-[var(--rz-fg-subtle)]">
        Phase 3 · UI foundation
      </div>
    </aside>
  );
}
