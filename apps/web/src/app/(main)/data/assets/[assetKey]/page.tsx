import { DataAssetDetailWorkspace } from "@/features/data-platform/data-asset-detail-workspace";

export default async function DataAssetDetailPage({
  params,
}: {
  params: Promise<{ assetKey: string }>;
}) {
  const { assetKey } = await params;
  return <DataAssetDetailWorkspace assetKey={decodeURIComponent(assetKey)} />;
}
