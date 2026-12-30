export function LoadingState({ label = "Loading" }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col items-center justify-center text-center gap-3 py-16 px-6"
    >
      <div className="h-6 w-6 rounded-full border-2 border-[var(--rz-border-strong)] border-t-[var(--rz-accent)] animate-spin" />
      <p className="text-sm text-[var(--rz-fg-muted)]">{label}…</p>
    </div>
  );
}

export function SkeletonLine({ width = "100%" }: { width?: string }) {
  return (
    <div
      aria-hidden
      className="h-3 rounded-sm bg-[var(--rz-surface-2)] animate-pulse"
      style={{ width }}
    />
  );
}
