import type { ReactNode } from "react";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="min-h-screen relative overflow-hidden bg-[var(--rz-bg)]">
      {/* Measurement grid background with a soft spotlight */}
      <div className="absolute inset-0 rz-grid-bg opacity-70" />
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          background:
            "radial-gradient(ellipse 60% 50% at 50% 30%, var(--rz-accent-glow), transparent 70%)",
          opacity: 0.4,
        }}
      />
      {/* top rule */}
      <div className="absolute top-0 inset-x-0 h-px bg-[var(--rz-border)]" />
      {/* bottom status bar */}
      <div className="absolute bottom-0 inset-x-0 h-9 border-t border-[var(--rz-border)] bg-[var(--rz-bg-raised)] flex items-center justify-between px-5 text-[11px] font-mono text-[var(--rz-fg-subtle)]">
        <span>rizalo · phase 3 · ui foundation</span>
        <span className="hidden sm:inline">
          no sessions · no backend · <span className="text-[var(--rz-warn)]">read-only preview</span>
        </span>
      </div>

      <div className="relative min-h-screen flex items-center justify-center p-6 pb-20">
        <div className="w-full max-w-[400px]">
          <div className="flex items-center gap-2 mb-6">
            <span className="relative h-5 w-5 rounded-sm bg-[var(--rz-accent)]">
              <span className="absolute inset-[4px] rounded-[1px] bg-[var(--rz-accent-ink)]/60" />
            </span>
            <span className="font-semibold tracking-tight text-lg">RIZALO</span>
            <span className="ml-1 text-[10px] font-mono text-[var(--rz-fg-subtle)] uppercase tracking-widest">
              engineering intelligence
            </span>
          </div>
          {children}
        </div>
      </div>
    </main>
  );
}
