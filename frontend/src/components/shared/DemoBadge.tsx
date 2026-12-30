import { Badge } from "@/components/ui/Badge";

/**
 * Explicit marker for any data on screen that is NOT backed by the real
 * platform yet. Required by CLAUDE.md §6: "No fabricated data presented as
 * real. Demo data must be labelled."
 */
export function DemoBadge() {
  return <Badge tone="demo">demo data</Badge>;
}
