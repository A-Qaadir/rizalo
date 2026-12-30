"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/cn";
import { Badge } from "@/components/ui/Badge";

type Item = {
  href: string;
  label: string;
  short: string;   // mono shorthand shown on the rail
  disabled?: boolean;
  tone?: "soon" | "later";
};

const groups: { label: string; items: Item[] }[] = [
  {
    label: "Workspace",
    items: [
      { href: "/dashboard",           label: "Overview",       short: "~" },
      { href: "/dashboard/projects",  label: "Projects",       short: "proj" },
    ],
  },
  {
    label: "Intelligence",
    items: [
      { href: "/dashboard/brain",         label: "Project Brain",    short: "brain",   disabled: true, tone: "later" },
      { href: "/dashboard/graph",         label: "Graph",            short: "graph",   disabled: true, tone: "later" },
      { href: "/dashboard/testing",       label: "Testing",          short: "test",    disabled: true, tone: "later" },
      { href: "/dashboard/runtime",       label: "Runtime",          short: "runtime", disabled: true, tone: "later" },
    ],
  },
  {
    label: "Operate",
    items: [
      { href: "/dashboard/investigations", label: "Investigations", short: "invst", disabled: true, tone: "later" },
      { href: "/dashboard/repairs",        label: "Repairs",        short: "repair", disabled: true, tone: "later" },
      { href: "/dashboard/security",       label: "Security",       short: "sec",    disabled: true, tone: "later" },
      { href: "/dashboard/risk",           label: "Risk",           short: "risk",   disabled: true, tone: "later" },
      { href: "/dashboard/memory",         label: "Memory",         short: "mem",    disabled: true, tone: "later" },
    ],
  },
];

export function Sidebar() {
  const pathname = usePathname();
  return (
    <aside
      aria-label="Primary"
      className="hidden md:flex md:w-56 shrink-0 border-r border-[var(--rz-border)] bg-[var(--rz-bg-raised)] flex-col"
    >
      <div className="h-11 flex items-center px-4 border-b border-[var(--rz-border)]">
        <Link
          href="/dashboard"
          className="flex items-center gap-2 font-semibold tracking-tight"
        >
          <span className="relative h-4 w-4 rounded-sm bg-[var(--rz-accent)]">
            <span className="absolute inset-[3px] rounded-[1px] bg-[var(--rz-accent-ink)]/60" />
          </span>
          <span className="text-[13px] text-[var(--rz-fg)]">RIZALO</span>
        </Link>
      </div>

      <nav className="flex-1 overflow-y-auto py-3 px-2">
        {groups.map((g) => (
          <div key={g.label} className="mb-5">
            <div className="px-2 pb-1 text-[10px] uppercase tracking-[0.12em] text-[var(--rz-fg-subtle)] font-mono">
              {g.label}
            </div>
            <ul className="flex flex-col gap-0.5">
              {g.items.map((it) => {
                const active = pathname === it.href;
                const cls = cn(
                  "group flex items-center gap-2 h-7 pl-2 pr-1.5 rounded-sm text-[13px]",
                  active
                    ? "bg-[var(--rz-surface-2)] text-[var(--rz-fg)]"
                    : "text-[var(--rz-fg-muted)] hover:bg-[var(--rz-surface-2)] hover:text-[var(--rz-fg)]",
                  it.disabled && "opacity-50 pointer-events-none",
                );
                const inner = (
                  <>
                    <span
                      className={cn(
                        "w-1 h-3 rounded-[1px]",
                        active ? "bg-[var(--rz-accent)]" : "bg-transparent",
                      )}
                    />
                    <span className="flex-1">{it.label}</span>
                    <span className="font-mono text-[10px] text-[var(--rz-fg-subtle)]">
                      {it.short}
                    </span>
                  </>
                );
                return it.disabled ? (
                  <li key={it.href}>
                    <span className={cls} aria-disabled>
                      {inner}
                    </span>
                  </li>
                ) : (
                  <li key={it.href}>
                    <Link href={it.href} className={cls}>
                      {inner}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>

      <div className="px-3 py-3 border-t border-[var(--rz-border)] flex items-center justify-between">
        <Badge tone="demo" mono>phase&nbsp;3</Badge>
        <span className="text-[10px] text-[var(--rz-fg-subtle)] font-mono">
          build a7c2
        </span>
      </div>
    </aside>
  );
}
