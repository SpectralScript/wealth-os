import { DataAssetsWorkspace } from "@/features/data-platform/data-assets-workspace";
import { maximumInputFactors } from "@/features/factors/factor-catalog-query";

export const metadata = { title: "标准数据" };

export default async function DataAssetsPage({
  searchParams,
}: {
  searchParams: Promise<{ feature?: string; item?: string; factor?: string | string[] }>;
}) {
  const { feature, item, factor } = await searchParams;
  const requested = Array.isArray(factor) ? factor : factor ? [factor] : [];
  const initialFactors = feature === "inputs"
    ? [...new Set(requested.filter((name) => /^[a-z][a-z0-9_]{0,99}$/.test(name)))].slice(0, maximumInputFactors)
    : undefined;
  return (
    <DataAssetsWorkspace initialFeature={feature} initialItemCode={item} initialFactors={initialFactors} />
  );
}
