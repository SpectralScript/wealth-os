import type {
  DataDimensionCategoryRead,
  DataDimensionItemRead,
  DataOverviewDatasetRead,
} from "@/types/datahub";

export type DimensionListItem = {
  category: DataDimensionCategoryRead;
  item: DataDimensionItemRead;
};

export type DataItemFilterState = {
  query: string;
  categoryFilter: string;
  statusFilter: string;
  importanceFilter: string;
  qualityStatusFilter: string;
  issueTypeFilter: string;
};

export type DataItemFilterInput = {
  query: string;
  categoryFilter: string;
  statusFilter: string;
  importanceFilter?: string;
  qualityStatusFilter?: string;
  issueTypeFilter?: string;
};

export type DataItemQueueFilter = "all" | "attention" | "not_configured" | "with_issues";

export const allCategoriesValue = "__all_categories";
export const allImportancesValue = "__all_importances";
export const allIssueTypesValue = "__all_issue_types";
export const allQualityStatusesValue = "__all_quality_statuses";
export const allStatusesValue = "__all_statuses";

export function defaultDataItemFilterState(): DataItemFilterState {
  return {
    query: "",
    categoryFilter: allCategoriesValue,
    statusFilter: "attention",
    importanceFilter: allImportancesValue,
    qualityStatusFilter: allQualityStatusesValue,
    issueTypeFilter: allIssueTypesValue,
  };
}

export function flattenDimensionItems(categories: DataDimensionCategoryRead[]): DimensionListItem[] {
  return categories.flatMap((category) => category.items.map((item) => ({ category, item })));
}

export function filterDimensionItems(items: DimensionListItem[], filters: DataItemFilterInput) {
  const normalizedQuery = filters.query.trim().toLowerCase();
  const importanceFilter = filters.importanceFilter ?? allImportancesValue;
  const issueTypeFilter = filters.issueTypeFilter ?? allIssueTypesValue;
  const qualityStatusFilter = filters.qualityStatusFilter ?? allQualityStatusesValue;

  return items.filter(({ category, item }) => {
    if (filters.categoryFilter !== allCategoriesValue && category.code !== filters.categoryFilter) {
      return false;
    }
    if (importanceFilter !== allImportancesValue && item.importance !== importanceFilter) {
      return false;
    }
    if (!matchesQualityStatus(item, qualityStatusFilter)) {
      return false;
    }
    if (!matchesIssueType(item, issueTypeFilter)) {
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

export function buildDataItemQueueCounts(items: DimensionListItem[]) {
  return {
    total: items.length,
    attention: items.filter(({ item }) => isAttentionStatus(item.status)).length,
    notConfigured: items.filter(({ item }) => item.status === "not_configured").length,
    withIssues: items.filter(({ item }) => qualitySummaryForItem(item).open_issue_count > 0).length,
  };
}

export function queueFilterToFilterState(
  queueFilter: DataItemQueueFilter,
  current: DataItemFilterState,
): DataItemFilterState {
  if (queueFilter === "all") {
    return {
      ...current,
      statusFilter: allStatusesValue,
      qualityStatusFilter: allQualityStatusesValue,
    };
  }
  if (queueFilter === "with_issues") {
    return {
      ...current,
      statusFilter: allStatusesValue,
      qualityStatusFilter: "with_issues",
    };
  }
  return {
    ...current,
    statusFilter: queueFilter,
    qualityStatusFilter: allQualityStatusesValue,
  };
}

export function selectedDimensionCodeForItems(
  items: DimensionListItem[],
  currentCode: string | null,
) {
  if (currentCode && items.some(({ item }) => item.code === currentCode)) {
    return currentCode;
  }
  return items[0]?.item.code ?? null;
}

export function firstDatasetCodeForDimension(
  item: DataDimensionItemRead,
  datasets: DataOverviewDatasetRead[],
) {
  const datasetCodes = new Set(item.dataset_codes);
  return (
    datasets.find((dataset) => datasetCodes.has(dataset.code))?.code ??
    item.dataset_codes[0] ??
    null
  );
}

export function isAttentionStatus(status: string) {
  return ["blocked", "degraded", "failed", "stale"].includes(status);
}

function matchesQualityStatus(item: DataDimensionItemRead, qualityStatusFilter: string) {
  const summary = qualitySummaryForItem(item);

  if (qualityStatusFilter === allQualityStatusesValue) {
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

function matchesIssueType(item: DataDimensionItemRead, issueTypeFilter: string) {
  if (issueTypeFilter === allIssueTypesValue) {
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
    item.recommended_action,
    item.recommended_action_label,
    item.recommended_action_reason,
    item.source_health_summary,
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
