import { cn } from "@/lib/cn";

/**
 * A code-shaped "source" chip — repository-aware references.
 * Example: <SourceRef path="src/core/auth.py" line={42} revision="abc1234" />
 */
export function SourceRef({
  path,
  line,
  revision,
  onClick,
  className,
}: {
  path: string;
  line?: number;
  revision?: string;
  onClick?: () => void;
  className?: string;
}) {
  const Tag = onClick ? "button" : "span";
  return (
    <Tag
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1.5 h-5 px-1.5 rounded-sm",
        "font-mono text-[11px] text-[var(--rz-fg-muted)]",
        "rz-hairline bg-[var(--rz-surface)]",
        onClick && "hover:text-[var(--rz-fg)] hover:bg-[var(--rz-surface-2)] cursor-pointer",
        className,
      )}
    >
      <span className="text-[var(--rz-fg-dim)]">{path}</span>
      {line !== undefined && (
        <span className="text-[var(--rz-accent)]">:{line}</span>
      )}
      {revision && (
        <>
          <span className="text-[var(--rz-fg-subtle)]">@</span>
          <span className="text-[var(--rz-fg-subtle)]">{revision.slice(0, 7)}</span>
        </>
      )}
    </Tag>
  );
}
