export function AccessDeniedState({
  requiredRole,
  reason,
}: {
  requiredRole?: string;
  reason?: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center gap-3 py-16 px-6">
      <div className="h-10 w-10 flex items-center justify-center rounded-full bg-[var(--rz-surface-2)] border border-[var(--rz-border)] text-[var(--rz-fg-muted)]">
        🔒
      </div>
      <h4 className="text-base font-semibold text-[var(--rz-fg)]">
        You don’t have access to this area
      </h4>
      <p className="text-sm text-[var(--rz-fg-muted)] max-w-md">
        {reason ??
          "Your current role doesn’t permit this view. Ask an administrator to grant access."}
      </p>
      {requiredRole && (
        <p className="text-xs text-[var(--rz-fg-subtle)]">
          Required role: <span className="font-mono">{requiredRole}</span>
        </p>
      )}
    </div>
  );
}
