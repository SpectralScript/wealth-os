import { factorCatalogQueryString, parseFactorCatalogQuery } from "@/features/factors/factor-catalog-query";
import { FactorDetailWorkspace } from "@/features/factors/factor-detail-workspace";

export async function generateMetadata({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  return { title: `${name} · 因子详情` };
}

export default async function FactorDetailPage({ params, searchParams }: {
  params: Promise<{ name: string }>;
  searchParams: Promise<{ catalog?: string | string[] }>;
}) {
  const [{ name }, { catalog }] = await Promise.all([params, searchParams]);
  const catalogQuery = typeof catalog === "string" && catalog.length <= 1200
    ? factorCatalogQueryString(parseFactorCatalogQuery(new URLSearchParams(catalog))) : undefined;
  return <FactorDetailWorkspace name={name} catalogQuery={catalogQuery} />;
}
