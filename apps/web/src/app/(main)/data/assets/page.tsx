import { DataAssetsWorkspace } from "@/features/data-platform/data-assets-workspace";

export default async function DataAssetsPage({
  searchParams,
}: {
  searchParams: Promise<{ feature?: string; item?: string }>;
}) {
  const { feature, item } = await searchParams;
  return (
    <DataAssetsWorkspace initialFeature={feature} initialItemCode={item} />
  );
}
