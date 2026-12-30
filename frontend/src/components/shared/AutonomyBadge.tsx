import { cn } from "@/lib/cn";

type Level = 0 | 1 | 2 | 3 | 4 | 5;

const labels: Record<Level, { name: string; intent: string }> = {
  0: { name: "L0 observe",  intent: "read-only" },
  1: { name: "L1 analyse",  intent: "read-only" },
  2: { name: "L2 generate", intent: "sandbox" },
  3: { name: "L3 verify",   intent: "sandbox" },
  4: { name: "L4 propose",  intent: "needs human" },
  5: { name: "L5 prod",     intent: "per-action approval" },
};

/** The platform's current autonomy ceiling. Always visible in the topbar. */
export function AutonomyBadge({
  max = 3,
  className,
}: {
  max?: Level;
  className?: string;
}) {
  const { name, intent } = labels[max];
  const hot = max >= 4;
  return (
    <span
      title={`Autonomy ceiling: ${name} (${intent})`}
      className={cn(
        "inline-flex items-center gap-2 h-6 pl-1 pr-2 rounded-sm font-mono text-[11px]",
        hot
          ? "text-[var(--rz-warn)] shadow-[inset_0_0_0_1px_rgba(226,180,87,0.3)]"
          : "text-[var(--rz-accent)] shadow-[inset_0_0_0_1px_var(--rz-border-accent)]",
        className,
      )}
    >
      <span
        className={cn(
          "h-4 w-5 rounded-sm flex items-center justify-center text-[10px] font-semibold",
          hot
            ? "bg-[rgba(226,180,87,0.14)] text-[var(--rz-warn)]"
            : "bg-[var(--rz-accent-weak)] text-[var(--rz-accent)]",
        )}
      >
        L{max}
      </span>
      <span className="opacity-80">{intent}</span>
    </span>
  );
}
