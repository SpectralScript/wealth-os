import { redirect } from "next/navigation";

export default async function DataAssetDetailPage({
  params,
}: {
  params: Promise<{ assetKey: string }>;
}) {
  const { assetKey } = await params;
  const decodedAssetKey = decodeURIComponent(assetKey);
  redirect(
    `/data/assets?item=${encodeURIComponent(decodedAssetKey)}&feature=details`,
  );
}
