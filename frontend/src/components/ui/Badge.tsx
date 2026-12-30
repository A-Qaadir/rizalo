import { HTMLAttributes } from "react";
import { cn } from "@/lib/cn";

type Tone = "neutral" | "accent" | "good" | "warn" | "bad" | "demo" | "live";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: Tone;
  mono?: boolean;
}

const tones: Record<Tone, string> = {
  neutral:
    "bg-transparent text-[var(--rz-fg-muted)] rz-hairline",
  accent:
    "bg-[var(--rz-accent-weak)] text-[var(--rz-accent)] " +
    "shadow-[inset_0_0_0_1px_var(--rz-border-accent)]",
  good:
    "bg-[rgba(134,216,115,0.08)] text-[var(--rz-good)] " +
    "shadow-[inset_0_0_0_1px_rgba(134,216,115,0.25)]",
  warn:
    "bg-[rgba(226,180,87,0.08)] text-[var(--rz-warn)] " +
    "shadow-[inset_0_0_0_1px_rgba(226,180,87,0.28)]",
  bad:
    "bg-[rgba(224,123,123,0.08)] text-[var(--rz-bad)] " +
    "shadow-[inset_0_0_0_1px_rgba(224,123,123,0.28)]",
  demo:
    "bg-[rgba(147,176,199,0.08)] text-[var(--rz-info)] " +
    "shadow-[inset_0_0_0_1px_rgba(147,176,199,0.3)]",
  live:
    "bg-[var(--rz-accent-weak)] text-[var(--rz-accent)] " +
    "shadow-[inset_0_0_0_1px_var(--rz-border-accent)]",
};

export function Badge({
  className,
  tone = "neutral",
  mono = false,
  children,
  ...rest
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 px-1.5 h-5 rounded-sm",
        "text-[10.5px] leading-none tracking-wide uppercase",
        mono ? "font-mono normal-case tracking-tight" : "font-medium",
        tones[tone],
        className,
      )}
      {...rest}
    >
      {tone === "live" && (
        <span className="h-1.5 w-1.5 rounded-full bg-[var(--rz-accent)] rz-dot-live" />
      )}
      {children}
    </span>
  );
}
