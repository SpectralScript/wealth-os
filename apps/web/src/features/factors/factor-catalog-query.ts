import type { TableSort } from "@/components/ui/data-table";

export const FACTOR_CATALOG_PATH = "/quant/factors";
export const ALL_FACTORS = "all";
export const FACTOR_PAGE_SIZES = [10, 20, 50, 100] as const;
export const DEFAULT_FACTOR_PAGE_SIZE = 20;
export const factorStatuses = {
  supported: "支持自动评估",
  fixed: "固定版本计算",
  limited: "自动评估受限",
  missing: "缺少依赖数据",
} as const;

type FactorStatus = keyof typeof factorStatuses;
type SortColumn = "name" | "identifier" | "category" | "status";
const sortColumns: readonly SortColumn[] = ["name", "identifier", "category", "status"];

export type FactorCatalogQuery = {
  group: string;
  category: string;
  search: string;
  status: FactorStatus | typeof ALL_FACTORS;
  page: number;
  pageSize: number;
  sort?: TableSort<SortColumn>;
};

type QueryParams = Pick<URLSearchParams, "get">;

export function isFactorSortColumn(value: string): value is SortColumn {
  return sortColumns.some((column) => column === value);
}

function isFactorStatus(value: string): value is FactorStatus {
  return Object.hasOwn(factorStatuses, value);
}

export function parseFactorCatalogQuery(params: QueryParams): FactorCatalogQuery {
  const group = params.get("group") ?? "";
  const category = params.get("category") ?? "";
  const status = params.get("status") ?? "";
  const page = Number(params.get("page"));
  const size = Number(params.get("size"));
  const column = params.get("sort") ?? "";
  const direction = params.get("direction") === "desc" ? "descending" : "ascending";
  return {
    group: /^(I|II|III|IV|V|VI)$/.test(group) ? group : ALL_FACTORS,
    category: /^F(?:0[1-9]|1\d|2[0-3])$/.test(category) ? category : ALL_FACTORS,
    search: (params.get("q") ?? "").slice(0, 160),
    status: isFactorStatus(status) ? status : ALL_FACTORS,
    page: Number.isSafeInteger(page) && page > 0 ? page - 1 : 0,
    pageSize: FACTOR_PAGE_SIZES.find((value) => value === size) ?? DEFAULT_FACTOR_PAGE_SIZE,
    sort: isFactorSortColumn(column) ? { column, direction } : undefined,
  };
}

export function factorCatalogQueryString(view: FactorCatalogQuery) {
  const params = new URLSearchParams();
  if (view.category !== ALL_FACTORS) params.set("category", view.category);
  else if (view.group !== ALL_FACTORS) params.set("group", view.group);
  if (view.search.trim()) params.set("q", view.search.trim());
  if (view.status !== ALL_FACTORS) params.set("status", view.status);
  if (view.page > 0) params.set("page", String(view.page + 1));
  if (view.pageSize !== DEFAULT_FACTOR_PAGE_SIZE) params.set("size", String(view.pageSize));
  if (view.sort) {
    params.set("sort", view.sort.column);
    if (view.sort.direction === "descending") params.set("direction", "desc");
  }
  return params.toString();
}

export function factorCatalogHref(query: string) {
  return query ? `${FACTOR_CATALOG_PATH}?${query}` : FACTOR_CATALOG_PATH;
}

export function factorDetailHref(name: string, category: string, catalogQuery: string) {
  const path = `${FACTOR_CATALOG_PATH}/${encodeURIComponent(name)}`;
  if (!catalogQuery || catalogQuery === `category=${category}`) return path;
  return `${path}?${new URLSearchParams({ catalog: catalogQuery })}`;
}
