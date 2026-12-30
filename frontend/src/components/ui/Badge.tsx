import { HTMLAttributes } from "react";
import { cn } from "@/lib/cn";

type Tone = "neutral" | "accent" | "good" | "warn" | "bad" | "demo";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: Tone;
}

const tones: Record<Tone, string> = {
  neutral:
    "bg-[var(--rz-surface-3)] text-[var(--rz-fg-muted)] border-[var(--rz-border)]",
  accent:
    "bg-[var(--rz-accent-weak)] text-[var(--rz-accent)] border-[var(--rz-accent)]/30",
  good: "bg-[rgba(74,222,128,0.1)] text-[var(--rz-good)] border-[var(--rz-good)]/30",
  warn: "bg-[rgba(251,191,36,0.1)] text-[var(--rz-warn)] border-[var(--rz-warn)]/30",
  bad:  "bg-[rgba(248,113,113,0.1)] text-[var(--rz-bad)]  border-[var(--rz-bad)]/30",
  demo: "bg-[rgba(147,197,253,0.1)] text-[var(--rz-info)] border-[var(--rz-info)]/40",
};

export function Badge({
  className,
  tone = "neutral",
  ...rest
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 px-2 py-0.5 rounded-sm",
        "text-[11px] font-medium tracking-wide uppercase",
        "border",
        tones[tone],
        className,
      )}
      {...rest}
    />
  );
}
