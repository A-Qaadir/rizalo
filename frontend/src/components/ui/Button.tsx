import { ButtonHTMLAttributes, forwardRef } from "react";
import { cn } from "@/lib/cn";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
}

const base =
  "inline-flex items-center justify-center gap-2 font-medium whitespace-nowrap " +
  "rounded-md transition-colors select-none " +
  "disabled:opacity-40 disabled:cursor-not-allowed";

const variants: Record<Variant, string> = {
  primary:
    "bg-[var(--rz-accent)] text-[var(--rz-accent-ink)] " +
    "hover:brightness-110 active:brightness-95 " +
    "shadow-[0_0_0_1px_var(--rz-border-accent),0_8px_24px_-12px_var(--rz-accent-glow)]",
  secondary:
    "bg-[var(--rz-surface-2)] text-[var(--rz-fg)] " +
    "hover:bg-[var(--rz-surface-3)] rz-hairline",
  ghost:
    "bg-transparent text-[var(--rz-fg-muted)] " +
    "hover:text-[var(--rz-fg)] hover:bg-[var(--rz-surface-2)]",
  danger:
    "bg-[rgba(224,123,123,0.12)] text-[var(--rz-bad)] " +
    "hover:bg-[rgba(224,123,123,0.2)] " +
    "shadow-[inset_0_0_0_1px_rgba(224,123,123,0.3)]",
};

const sizes: Record<Size, string> = {
  sm: "h-7 px-2.5 text-[12px]",
  md: "h-9 px-3.5 text-[13px]",
  lg: "h-11 px-5 text-sm",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  function Button(
    { className, variant = "primary", size = "md", type = "button", ...rest },
    ref,
  ) {
    return (
      <button
        ref={ref}
        type={type}
        className={cn(base, variants[variant], sizes[size], className)}
        {...rest}
      />
    );
  },
);
