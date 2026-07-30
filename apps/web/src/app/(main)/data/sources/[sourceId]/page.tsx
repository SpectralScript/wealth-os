import { DataSourceDetailWorkspace } from "@/features/data-platform/data-source-detail-workspace";

export default async function DataSourceDetailPage({
  params,
}: {
  params: Promise<{ sourceId: string }>;
}) {
  const { sourceId } = await params;
  return <DataSourceDetailWorkspace sourceId={decodeURIComponent(sourceId)} />;
}
