import { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

/**
 * One line of key/value metadata, mono-key, free-form value.
 * Used in headers, side panels, cards — gives RIZALO its "receipts" feel.
 */
export function MetaRow({
  k,
  v,
  className,
  ...rest
}: {
  k: string;
  v: ReactNode;
} & Omit<HTMLAttributes<HTMLDivElement>, "k">) {
  return (
    <div
      className={cn(
        "flex items-center gap-3 py-1.5 text-[12px]",
        className,
      )}
      {...rest}
    >
      <span className="w-24 shrink-0 font-mono text-[11px] text-[var(--rz-fg-subtle)]">
        {k}
      </span>
      <span className="text-[var(--rz-fg-dim)]">{v}</span>
    </div>
  );
}
