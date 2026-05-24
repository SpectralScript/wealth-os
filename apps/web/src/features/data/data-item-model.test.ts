import { describe, expect, it } from "vitest";

import type { DataDimensionCategoryRead, DataOverviewDatasetRead } from "@/types/datahub";

import {
  allCategoriesValue,
  allImportancesValue,
  allIssueTypesValue,
  allQualityStatusesValue,
  allStatusesValue,
  buildDataItemQueueCounts,
  defaultDataItemFilterState,
  filterDimensionItems,
  firstDatasetCodeForDimension,
  flattenDimensionItems,
  queueFilterToFilterState,
  selectedDimensionCodeForItems,
} from "./data-item-model";

const categories = [
  {
    code: "stock_market",
    name: "股票行情",
    description: "行情类数据项。",
    items: [
      {
        code: "price_volume",
        name: "价格成交量",
        description: "日线行情。",
        importance: "核心",
        cadence: "日频",
        status: "degraded",
        status_reason: "存在待处理质量问题。",
        dataset_codes: ["cn_a_daily_bars", "hk_daily_bars"],
        dataset_names: ["A 股日 K 数据", "港股日 K 数据"],
        primary_provider_code: "tushare",
        primary_provider_name: "TuShare Pro",
        fallback_provider_codes: ["akshare"],
        fallback_provider_names: ["AKShare"],
        latest_job: null,
        open_quality_issue_count: 1,
        quality_summary: {
          open_issue_count: 1,
          worst_severity: "warning",
          issue_types: ["STALE_DATA"],
          affected_datasets: ["cn_a_daily_bars"],
          affected_symbols: ["600000.SH"],
          latest_issue_at: "2026-05-16",
          suggested_action: "sync",
          blocking: false,
        },
        recommended_action: "sync",
        recommended_action_label: "补跑同步",
        recommended_action_reason: "存在待处理质量问题，建议补跑受影响数据集。",
        can_sync: true,
        sync_disabled_reason: null,
        source_health_summary: "主源 TuShare Pro 可用，备用源 AKShare 可用。",
        latest_updated_at: null,
        update_trigger: "定时任务",
        update_frequency: "日频",
        schema_version: "v1",
        primary_key: ["instrument_code", "trade_date"],
        time_field: "trade_date",
        schema_fields: [],
        provider_mappings: [],
        sources: [],
      },
      {
        code: "financial_indicator",
        name: "财务指标",
        description: "财务指标。",
        importance: "重要",
        cadence: "季频",
        status: "not_configured",
        status_reason: "尚未选择主数据源。",
        dataset_codes: ["cn_a_finance_basic"],
        dataset_names: ["A 股基础财务"],
        primary_provider_code: null,
        primary_provider_name: null,
        fallback_provider_codes: [],
        fallback_provider_names: [],
        latest_job: null,
        open_quality_issue_count: 0,
        quality_summary: {
          open_issue_count: 0,
          worst_severity: null,
          issue_types: [],
          affected_datasets: [],
          affected_symbols: [],
          latest_issue_at: null,
          suggested_action: "configure_source",
          blocking: false,
        },
        recommended_action: "configure_source",
        recommended_action_label: "配置主源",
        recommended_action_reason: "当前数据项尚未配置主数据源。",
        can_sync: false,
        sync_disabled_reason: "请先配置主数据源。",
        source_health_summary: "尚未配置主数据源。",
        latest_updated_at: null,
        update_trigger: "手动",
        update_frequency: "季频",
        schema_version: "v1",
        primary_key: ["instrument_code", "period"],
        time_field: "period",
        schema_fields: [],
        provider_mappings: [],
        sources: [],
      },
    ],
  },
] satisfies DataDimensionCategoryRead[];

const datasets = [
  { code: "cn_a_daily_bars", name: "A 股日 K 数据" },
  { code: "hk_daily_bars", name: "港股日 K 数据" },
] as DataOverviewDatasetRead[];

describe("data item model", () => {
  it("defaults to attention queue and first actionable item", () => {
    const items = flattenDimensionItems(categories);
    const filters = defaultDataItemFilterState();

    expect(filters.statusFilter).toBe("attention");
    expect(selectedDimensionCodeForItems(items, null)).toBe("price_volume");
  });

  it("counts queue summary actions", () => {
    const counts = buildDataItemQueueCounts(flattenDimensionItems(categories));

    expect(counts).toEqual({
      total: 2,
      attention: 1,
      notConfigured: 1,
      withIssues: 1,
    });
  });

  it("filters by more filters without losing category context", () => {
    const filtered = filterDimensionItems(flattenDimensionItems(categories), {
      categoryFilter: allCategoriesValue,
      importanceFilter: "重要",
      issueTypeFilter: allIssueTypesValue,
      qualityStatusFilter: allQualityStatusesValue,
      query: "",
      statusFilter: allStatusesValue,
    });

    expect(filtered.map(({ item }) => item.code)).toEqual(["financial_indicator"]);
  });

  it("picks the first available dataset for selected dimension", () => {
    expect(firstDatasetCodeForDimension(categories[0].items[0], datasets)).toBe("cn_a_daily_bars");
  });

  it("keeps existing status and filter constants stable", () => {
    expect(allImportancesValue).toBe("__all_importances");
  });

  it("maps queue summary filters to filter state", () => {
    const current = defaultDataItemFilterState();

    expect(queueFilterToFilterState("all", current)).toMatchObject({
      statusFilter: allStatusesValue,
      qualityStatusFilter: allQualityStatusesValue,
    });
    expect(queueFilterToFilterState("with_issues", current)).toMatchObject({
      statusFilter: allStatusesValue,
      qualityStatusFilter: "with_issues",
    });
    expect(queueFilterToFilterState("not_configured", current)).toMatchObject({
      statusFilter: "not_configured",
      qualityStatusFilter: allQualityStatusesValue,
    });
  });
});
