import { DataSnapshotDetailWorkspace } from "@/features/data-platform/data-snapshot-detail-workspace";

export default async function DataSnapshotDetailPage({
  params,
}: {
  params: Promise<{ snapshotId: string }>;
}) {
  const { snapshotId } = await params;
  return <DataSnapshotDetailWorkspace snapshotId={snapshotId} />;
}
