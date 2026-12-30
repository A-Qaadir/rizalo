import type { ReactNode } from "react";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="min-h-screen rz-grid-bg flex items-center justify-center p-6">
      <div className="w-full max-w-md">
        <div className="flex items-center gap-2 mb-6">
          <span className="h-5 w-5 rounded-sm bg-[var(--rz-accent)]" />
          <span className="font-semibold tracking-tight text-lg">RIZALO</span>
        </div>
        {children}
        <p className="mt-6 text-center text-xs text-[var(--rz-fg-subtle)]">
          Phase 3 UI foundation. Authentication wiring arrives with Phase 4.
        </p>
      </div>
    </main>
  );
}
