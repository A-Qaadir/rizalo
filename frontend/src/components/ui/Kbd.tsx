import { HTMLAttributes } from "react";
import { cn } from "@/lib/cn";

/** Tiny keyboard-key chip, e.g. <Kbd>⌘</Kbd> <Kbd>K</Kbd> */
export function Kbd({
  className,
  children,
  ...rest
}: HTMLAttributes<HTMLSpanElement>) {
  return (
    <kbd
      className={cn(
        "inline-flex items-center justify-center",
        "min-w-[1.4em] h-5 px-1 text-[10.5px] leading-none",
        "font-mono tracking-tight",
        "rounded-sm bg-[var(--rz-surface-2)] text-[var(--rz-fg-dim)]",
        "rz-hairline",
        className,
      )}
      {...rest}
    >
      {children}
    </kbd>
  );
}
