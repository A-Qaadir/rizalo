import { ButtonHTMLAttributes, forwardRef } from "react";
import { cn } from "@/lib/cn";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
}

const base =
  "inline-flex items-center justify-center font-medium whitespace-nowrap rounded-md " +
  "transition-colors disabled:opacity-40 disabled:cursor-not-allowed select-none";

const variants: Record<Variant, string> = {
  primary:
    "bg-[var(--rz-accent)] text-[#06202a] hover:bg-cyan-300 " +
    "border border-transparent",
  secondary:
    "bg-[var(--rz-surface-2)] text-[var(--rz-fg)] " +
    "border border-[var(--rz-border)] hover:bg-[var(--rz-surface-3)]",
  ghost:
    "bg-transparent text-[var(--rz-fg-muted)] hover:text-[var(--rz-fg)] " +
    "hover:bg-[var(--rz-surface-2)] border border-transparent",
  danger:
    "bg-[var(--rz-bad)] text-[#2a0a0a] hover:brightness-110 " +
    "border border-transparent",
};

const sizes: Record<Size, string> = {
  sm: "h-8 px-3 text-sm",
  md: "h-10 px-4 text-sm",
  lg: "h-12 px-6 text-base",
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
