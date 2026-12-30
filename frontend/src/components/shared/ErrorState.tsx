import { ReactNode } from "react";

export function ErrorState({
  title,
  description,
  correlationId,
  action,
}: {
  title: string;
  description?: string;
  correlationId?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center gap-3 py-16 px-6">
      <div className="h-10 w-10 flex items-center justify-center rounded-full bg-[rgba(248,113,113,0.1)] border border-[var(--rz-bad)]/30 text-[var(--rz-bad)]">
        !
      </div>
      <h4 className="text-base font-semibold text-[var(--rz-fg)]">{title}</h4>
      {description && (
        <p className="text-sm text-[var(--rz-fg-muted)] max-w-md">
          {description}
        </p>
      )}
      {correlationId && (
        <p className="text-xs text-[var(--rz-fg-subtle)] font-mono">
          correlation&nbsp;{correlationId}
        </p>
      )}
      {action && <div className="pt-2">{action}</div>}
    </div>
  );
}
