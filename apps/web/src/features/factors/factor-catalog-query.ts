import type { TableSort } from "@/components/ui/data-table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

export const FACTOR_CATALOG_PATH = "/quant/factors";
export const ALL_FACTORS = "all";
export const FACTOR_PAGE_SIZES = [10, 20, 50, 100] as const;
export const DEFAULT_FACTOR_PAGE_SIZE = 20;
export const factorStatuses = {
  supported: "支持计算",
  waiting: "缺标准数据",
  unsupported: "不支持",
} as const;

export type FactorObject = OpenApiSchemas["FactorCatalogEntryRead"]["object_types"][number];
export const factorObjectLabels = {
  stock: "股票",
  etf: "ETF",
  market_board: "市场板块",
  industry_board: "行业板块",
  theme_board: "题材板块",
  custom_board: "自定义板块",
} satisfies Record<FactorObject, string>;
export const factorObjectFilterLabels = { ...factorObjectLabels, board: "全部板块" };

type FactorObjectFilter = keyof typeof factorObjectFilterLabels;
const boardObjects = new Set<FactorObject>(["market_board", "industry_board", "theme_board", "custom_board"]);

type FactorStatus = keyof typeof factorStatuses;
const sortColumns = [
  "name", "identifier", "category", "status", "evaluation", "ic", "rank_ic", "rank_icir",
  "pearson_icir", "ic_positive_ratio", "ic_section_count", "monotonicity", "top_bucket_target_turnover",
  "rank_ic_p_value", "rank_ic_q_value", "missing_metrics",
  "rank_ic_positive_ratio", "coverage_rate", "paired_count", "long_short_return", "sample_end", "sample_start", "latest_pair_date", "pool_count", "covered_entity_count",
  "checked_at", "evaluated_at", "closed_through", "spearman", "latest_rank_ic", "recent_positive_ratio",
] as const;
type SortColumn = typeof sortColumns[number];

export const evaluationFilters = {
  all: "全部评估", available: "常规样本", sampled: "代表性样本", pending: "待更新", insufficient: "样本不足",
  failed: "更新失败", no_data: "暂无数据", waiting: "缺标准数据", unsupported: "不适用",
} as const;

export type FactorCatalogQuery = {
  evaluation: keyof typeof evaluationFilters;
  group: string;
  category: string;
  search: string;
  status: FactorStatus | typeof ALL_FACTORS;
  object: FactorObjectFilter | typeof ALL_FACTORS;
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

export function isFactorObjectFilter(value: string): value is FactorObjectFilter {
  return Object.hasOwn(factorObjectFilterLabels, value);
}

export function matchesFactorObject(objects: readonly FactorObject[], filter: FactorCatalogQuery["object"]) {
  if (filter === ALL_FACTORS) return true;
  if (filter === "board") return objects.some((object) => boardObjects.has(object));
  return objects.includes(filter);
}

export function parseFactorCatalogQuery(params: QueryParams): FactorCatalogQuery {
  const group = params.get("group") ?? "";
  const category = params.get("category") ?? "";
  const evaluation = params.get("evaluation") ?? "";
  const status = params.get("status") ?? "";
  const object = params.get("object") ?? "";
  const page = Number(params.get("page"));
  const size = Number(params.get("size"));
  const column = params.get("sort") ?? "";
  const direction = params.get("direction") === "desc" ? "descending" : "ascending";
  return {
    group: /^(I|II|III|IV|V|VI)$/.test(group) ? group : ALL_FACTORS,
    category: /^F(?:0[1-9]|1\d|2[0-3])$/.test(category) ? category : ALL_FACTORS,
    search: (params.get("q") ?? "").slice(0, 160),
    evaluation: Object.hasOwn(evaluationFilters, evaluation) ? evaluation as keyof typeof evaluationFilters : ALL_FACTORS,
    status: isFactorStatus(status) ? status : ALL_FACTORS,
    object: isFactorObjectFilter(object) ? object : ALL_FACTORS,
    page: Number.isSafeInteger(page) && page > 0 ? page - 1 : 0,
    pageSize: FACTOR_PAGE_SIZES.find((value) => value === size) ?? DEFAULT_FACTOR_PAGE_SIZE,
    sort: isFactorSortColumn(column) ? { column, direction } : undefined,
  };
}

export function factorCatalogQueryString(view: FactorCatalogQuery) {
  const params = new URLSearchParams();
  if (view.category !== ALL_FACTORS) params.set("category", view.category);
  if (view.group !== ALL_FACTORS) params.set("group", view.group);
  if (view.search.trim()) params.set("q", view.search.trim());
  if (view.status !== ALL_FACTORS) params.set("status", view.status);
  if (view.evaluation !== ALL_FACTORS) params.set("evaluation", view.evaluation);
  if (view.object !== ALL_FACTORS) params.set("object", view.object);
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

export type FactorParameters = { window?: string; valueTransform?: "log" | "log1p" };

export function parseFactorParameters(params: QueryParams): FactorParameters {
  const window = params.get("window");
  const transform = params.get("value_transform");
  return {
    window: window && /^[0-9a-z:/]{1,32}$/.test(window) ? window : undefined,
    valueTransform: transform === "log" || transform === "log1p" ? transform : undefined,
  };
}

export function factorDetailHref(name: string, catalogQuery = "", selection?: FactorParameters) {
  const params = new URLSearchParams(catalogQuery);
  params.set("factor", name);
  if (selection?.window) params.set("window", selection.window);
  if (selection?.valueTransform) params.set("value_transform", selection.valueTransform);
  return factorCatalogHref(params.toString());
}

export function parseFactorSelection(name: string | string[] | null | undefined) {
  return typeof name === "string" && /^[a-zA-Z0-9_.-]{1,128}$/.test(name) ? name : null;
}
export const maximumInputFactors = 3;
