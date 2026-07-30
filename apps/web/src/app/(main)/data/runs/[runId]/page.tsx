import { DataRunDetailWorkspace } from "@/features/data-platform/data-run-detail-workspace";

export default async function DataRunDetailPage({
  params,
}: {
  params: Promise<{ runId: string }>;
}) {
  const { runId } = await params;
  return <DataRunDetailWorkspace runId={runId} />;
}
