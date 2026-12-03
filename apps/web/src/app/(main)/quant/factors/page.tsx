import { parseFactorCatalogQuery } from "@/features/factors/factor-catalog-query";
import { FactorCatalogWorkspace } from "@/features/factors/factor-catalog-workspace";

export const metadata = { title: "因子目录" };

export default async function FactorCatalogPage({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const query = parseFactorCatalogQuery({
    get: (key: string) => typeof params[key] === "string" ? params[key] : null,
  });
  return <FactorCatalogWorkspace initialQuery={query} />;
}
