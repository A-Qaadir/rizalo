import type { ReactNode } from "react";
import { Sidebar } from "@/components/layout/Sidebar";
import { StatusRail } from "@/components/layout/StatusRail";
import { CommandPaletteProvider } from "@/components/layout/CommandPalette";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <CommandPaletteProvider>
      <div className="min-h-screen flex">
        <StatusRail />
        <Sidebar />
        <div className="flex-1 flex flex-col min-w-0">{children}</div>
      </div>
    </CommandPaletteProvider>
  );
}
