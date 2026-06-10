import type {
  DataDimensionCategoryRead,
  DataDimensionItemRead,
  DataOverviewDatasetRead,
  DataOverviewRead,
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

export type DataItemAction = {
  title: string;
  description: string;
  label: string;
  actionLabel?: string;
  tone: "ok" | "degraded" | "failed" | "neutral";
  href?: string;
};

export type DataQualityActionItem = {
  title: string;
  description: string;
  label: string;
  actionLabel?: string;
  tone: "degraded" | "failed" | "neutral";
  href: string;
};

export const allCategoriesValue = "__all_categories";
export const allImportancesValue = "__all_importances";
export const allIssueTypesValue = "__all_issue_types";
export const allQualityStatusesValue = "__all_quality_statuses";
export const allStatusesValue = "__all_statuses";

const severityWeight: Record<string, number> = {
  critical: 4,
  high: 3,
  medium: 2,
  low: 1,
};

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

export function buildDataQualityActionItems(overview: DataOverviewRead | null): DataQualityActionItem[] {
  const issueCount = overview?.summary.open_quality_issue_count ?? 0;

  if (issueCount === 0) {
    return [];
  }

  const firstIssueItem = overview?.dimensions
    .flatMap((category) => category.items)
    .filter((item) => dataQualityIssueCount(item) > 0)
    .sort((left, right) => dataQualityIssuePriority(right) - dataQualityIssuePriority(left))[0];

  if (!firstIssueItem) {
    return [
      {
        title: "数据质量存在待处理事项",
        description: `${issueCount} 个质量问题可能影响研究、交易或复盘口径，先修复后再确认交易计划。`,
        href: "/data/items",
        tone: "degraded",
        label: "数据",
        actionLabel: "去处理数据质量",
      },
    ];
  }

  const action = buildDimensionActionItem(firstIssueItem);

  return [
    {
      title: action.title,
      description: action.description,
      href: action.href ?? `/data/items/${firstIssueItem.code}`,
      tone: action.tone === "failed" ? "failed" : "degraded",
      label: action.label,
      actionLabel: action.actionLabel,
    },
  ];
}

export function buildDimensionActionItem(item: DataDimensionItemRead): DataItemAction {
  if (!item.primary_provider_code || item.status === "not_configured") {
    return {
      title: "先选择主数据源，再执行首次同步。",
      description:
        item.recommended_action_reason || "当前数据项尚未配置主源，保存来源后会刷新可执行同步数据。",
      label: item.recommended_action_label || "配置主源",
      actionLabel: "去配置主源",
      tone: "degraded",
      href: "/data/sources",
    };
  }

  if (item.open_quality_issue_count > 0 || ["degraded", "stale"].includes(item.status)) {
    return {
      title: "先处理质量问题，再补跑关联同步数据。",
      description:
        item.recommended_action_reason || "建议先查看质量问题线索，确认影响标的和日期。",
      label: item.recommended_action_label || "补跑同步",
      actionLabel: "去补跑同步",
      tone: "degraded",
      href: `/data/items/${item.code}`,
    };
  }

  if (["failed", "blocked"].includes(item.status)) {
    return {
      title: "先确认数据源健康和最近失败任务。",
      description:
        item.recommended_action_reason || "检查数据源探活、任务错误信息和字段映射，再重新执行同步。",
      label: item.recommended_action_label || "检查数据源",
      actionLabel: "去检查数据源",
      tone: "failed",
      href: "/data/sources",
    };
  }

  return {
    title: "保持当前来源配置并定期复查。",
    description:
      item.recommended_action_reason || "当前数据项可用，可以按需同步抽样数据并关注后续质量问题。",
    label: item.recommended_action_label || "无需处理",
    tone: "ok",
  };
}

export function isAttentionStatus(status: string) {
  return ["blocked", "degraded", "failed", "stale"].includes(status);
}

function dataQualityIssueCount(item: DataDimensionItemRead): number {
  return qualitySummaryForItem(item).open_issue_count || item.open_quality_issue_count;
}

function dataQualityIssuePriority(item: DataDimensionItemRead): number {
  const summary = qualitySummaryForItem(item);
  const severity = summary.worst_severity ?? "";

  return (
    (summary.blocking ? 1000 : 0) +
    (severityWeight[severity] ?? 0) * 100 +
    dataQualityIssueCount(item)
  );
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
