import { cn } from "@/lib/cn";

/** Thin animated "scanning" strip — use on in-progress surfaces. */
export function ScanLine({ className }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={cn(
        "relative h-[2px] overflow-hidden rz-scan",
        "bg-[var(--rz-border)]",
        className,
      )}
    />
  );
}

/** Three-dot progress indicator for inline "analysing" cues. */
export function ScanDots({ label }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[var(--rz-fg-muted)] text-[11px] font-mono">
      {label ?? "analysing"}
      <span className="rz-dots inline-block w-3 text-[var(--rz-accent)]" />
    </span>
  );
}
