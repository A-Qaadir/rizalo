import { ReactNode } from "react";

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center gap-3 py-16 px-6">
      {icon && (
        <div className="h-10 w-10 flex items-center justify-center rounded-full bg-[var(--rz-surface-2)] border border-[var(--rz-border)] text-[var(--rz-fg-muted)]">
          {icon}
        </div>
      )}
      <h4 className="text-base font-semibold text-[var(--rz-fg)]">{title}</h4>
      {description && (
        <p className="text-sm text-[var(--rz-fg-muted)] max-w-md">
          {description}
        </p>
      )}
      {action && <div className="pt-2">{action}</div>}
    </div>
  );
}
