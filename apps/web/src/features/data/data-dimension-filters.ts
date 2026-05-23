import type { DataDimensionCategoryRead, DataDimensionItemRead } from "@/types/datahub";

export type DimensionListItem = {
  category: DataDimensionCategoryRead;
  item: DataDimensionItemRead;
};

export const allCategoriesValue = "__all_categories";
export const allImportancesValue = "__all_importances";
export const allStatusesValue = "__all_statuses";

export function flattenDimensionItems(categories: DataDimensionCategoryRead[]): DimensionListItem[] {
  return categories.flatMap((category) => category.items.map((item) => ({ category, item })));
}

export function filterDimensionItems(
  items: DimensionListItem[],
  filters: {
    query: string;
    categoryFilter: string;
    statusFilter: string;
    importanceFilter?: string;
  },
) {
  const normalizedQuery = filters.query.trim().toLowerCase();
  return items.filter(({ category, item }) => {
    if (filters.categoryFilter !== allCategoriesValue && category.code !== filters.categoryFilter) {
      return false;
    }
    if (
      filters.importanceFilter &&
      filters.importanceFilter !== allImportancesValue &&
      item.importance !== filters.importanceFilter
    ) {
      return false;
    }
    if (filters.statusFilter === "attention" && !isAttentionStatus(item.status)) {
      return false;
    }
    if (
      filters.statusFilter !== allStatusesValue &&
      filters.statusFilter !== "attention" &&
      item.status !== filters.statusFilter
    ) {
      return false;
    }
    if (!normalizedQuery) {
      return true;
    }
    return buildDimensionSearchText(category, item).includes(normalizedQuery);
  });
}

export function buildDimensionStatusCounts(items: DimensionListItem[]) {
  const ready = items.filter(({ item }) => item.status === "ready").length;
  const attention = items.filter(({ item }) => isAttentionStatus(item.status)).length;
  return { ready, attention };
}

function isAttentionStatus(status: string) {
  return ["blocked", "degraded", "failed", "stale"].includes(status);
}

function buildDimensionSearchText(
  category: DataDimensionCategoryRead,
  item: DataDimensionItemRead,
) {
  return [
    category.name,
    category.description,
    item.code,
    item.name,
    item.description,
    item.importance,
    item.update_frequency,
    item.primary_provider_name,
    ...item.dataset_names,
    ...item.schema_fields.flatMap((field) => [field.key, field.label, field.data_type]),
    ...item.provider_mappings.flatMap((mapping) => [
      mapping.provider_name,
      mapping.provider_api,
      ...Object.keys(mapping.field_map),
      ...Object.values(mapping.field_map),
    ]),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
}
