import { redirect } from "next/navigation";

import { FACTOR_CATALOG_PATH, factorCatalogQueryString, factorDetailHref, parseFactorCatalogQuery, parseFactorParameters, parseFactorSelection } from "@/features/factors/factor-catalog-query";

export default async function FactorDetailPage({ params, searchParams }: {
  params: Promise<{ name: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ name }, selection] = await Promise.all([params, searchParams]);
  const { catalog } = selection;
  const factor = parseFactorSelection(name);
  if (!factor) redirect(FACTOR_CATALOG_PATH);
  const query = typeof catalog === "string" && catalog.length <= 1200
    ? factorCatalogQueryString(parseFactorCatalogQuery(new URLSearchParams(catalog))) : "";
  redirect(factorDetailHref(factor, query, parseFactorParameters({
    get: (key) => typeof selection[key] === "string" ? selection[key] : null,
  })));
}
