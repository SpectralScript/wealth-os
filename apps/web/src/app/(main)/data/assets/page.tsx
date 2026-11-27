import { DataAssetsWorkspace } from "@/features/data-platform/data-assets-workspace";

export const metadata = { title: "标准数据" };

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
