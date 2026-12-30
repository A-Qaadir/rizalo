import { LoadingState } from "@/components/shared/LoadingState";

export default function DashboardLoading() {
  return (
    <main className="flex-1 flex items-center justify-center">
      <LoadingState label="Loading workspace" />
    </main>
  );
}
