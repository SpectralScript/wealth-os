import type { DataDimensionCategoryRead, DataDimensionItemRead } from "@/types/datahub";

export type DimensionListItem = {
  category: DataDimensionCategoryRead;
  item: DataDimensionItemRead;
};

export const allCategoriesValue = "__all_categories";
export const allImportancesValue = "__all_importances";
export const allIssueTypesValue = "__all_issue_types";
export const allQualityStatusesValue = "__all_quality_statuses";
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
    issueTypeFilter?: string;
    qualityStatusFilter?: string;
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
    if (!matchesQualityStatus(item, filters.qualityStatusFilter)) {
      return false;
    }
    if (!matchesIssueType(item, filters.issueTypeFilter)) {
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

function matchesQualityStatus(item: DataDimensionItemRead, qualityStatusFilter?: string) {
  const summary = qualitySummaryForItem(item);

  if (!qualityStatusFilter || qualityStatusFilter === allQualityStatusesValue) {
    return true;
  }
  if (qualityStatusFilter === "with_issues") {
    return summary.open_issue_count > 0;
  }
  if (qualityStatusFilter === "blocking") {
    return summary.blocking;
  }
  if (qualityStatusFilter === "clean") {
    return summary.open_issue_count === 0;
  }
  return true;
}

function matchesIssueType(item: DataDimensionItemRead, issueTypeFilter?: string) {
  if (!issueTypeFilter || issueTypeFilter === allIssueTypesValue) {
    return true;
  }
  return qualitySummaryForItem(item).issue_types.includes(issueTypeFilter);
}

function qualitySummaryForItem(item: DataDimensionItemRead) {
  return item.quality_summary ?? {
    open_issue_count: item.open_quality_issue_count,
    worst_severity: null,
    issue_types: [],
    affected_datasets: item.open_quality_issue_count > 0 ? item.dataset_codes : [],
    affected_symbols: [],
    latest_issue_at: null,
    suggested_action: item.open_quality_issue_count > 0 ? "sync" : "none",
    blocking: ["blocked", "failed"].includes(item.status),
  };
}

function buildDimensionSearchText(
  category: DataDimensionCategoryRead,
  item: DataDimensionItemRead,
) {
  const qualitySummary = qualitySummaryForItem(item);

  return [
    category.name,
    category.description,
    item.code,
    item.name,
    item.description,
    item.importance,
    item.update_frequency,
    item.primary_provider_name,
    qualitySummary.worst_severity,
    qualitySummary.suggested_action,
    ...qualitySummary.issue_types,
    ...qualitySummary.affected_datasets,
    ...qualitySummary.affected_symbols,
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
