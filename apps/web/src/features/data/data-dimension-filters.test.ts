import { describe, expect, it } from "vitest";

import type { DataDimensionCategoryRead, DataDimensionItemRead } from "@/types/datahub";

import {
  allCategoriesValue,
  allImportancesValue,
  allIssueTypesValue,
  allQualityStatusesValue,
  allStatusesValue,
  buildDimensionStatusCounts,
  filterDimensionItems,
  flattenDimensionItems,
} from "./data-dimension-filters";

const baseItem: DataDimensionItemRead = {
  code: "price_volume",
  name: "价格成交量",
  description: "日线 OHLCV、成交额和跨市场历史行情。",
  importance: "核心",
  cadence: "日频",
  status: "degraded",
  status_reason: "存在待处理质量问题。",
  dataset_codes: ["cn_a_daily_bars"],
  dataset_names: ["A 股日 K 数据"],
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
  source_health_summary: "主源 TuShare Pro 可用。",
  latest_updated_at: null,
  update_trigger: "定时任务",
  update_frequency: "日频",
  schema_version: "v1",
  primary_key: ["instrument_code", "trade_date"],
  time_field: "trade_date",
  schema_fields: [
    {
      key: "close",
      label: "收盘价",
      data_type: "decimal",
      nullable: true,
      description: null,
    },
  ],
  provider_mappings: [
    {
      provider_code: "tushare",
      provider_name: "TuShare Pro",
      provider_api: "daily",
      status: "available",
      field_map: {
        close: "close",
      },
      notes: "当前默认数据源。",
    },
  ],
  sources: [
    {
      code: "tushare",
      name: "TuShare Pro",
      role: "primary",
      configured: true,
      health_status: "OK",
    },
  ],
};

const categories: DataDimensionCategoryRead[] = [
  {
    code: "stock_market",
    name: "股票行情",
    description: "行情类数据项。",
    items: [baseItem],
  },
  {
    code: "stock_fundamental",
    name: "股票基本面",
    description: "基本面数据项。",
    items: [
      {
        ...baseItem,
        code: "financial_indicator",
        name: "财务指标",
        description: "ROE、毛利率和成长性等指标。",
        importance: "重要",
        status: "not_configured",
        status_reason: "尚未选择主数据源。",
        dataset_codes: ["cn_a_finance_basic"],
        dataset_names: ["A 股基础财务"],
        primary_provider_code: null,
        primary_provider_name: null,
        fallback_provider_codes: [],
        fallback_provider_names: [],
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
        update_frequency: "季频/年频",
      },
      {
        ...baseItem,
        code: "income_statement",
        name: "利润表",
        description: "收入、成本和利润表字段。",
        status: "ready",
        status_reason: "同步数据已就绪。",
        dataset_codes: ["cn_a_finance_basic"],
        dataset_names: ["A 股基础财务"],
        open_quality_issue_count: 0,
        quality_summary: {
          open_issue_count: 0,
          worst_severity: null,
          issue_types: [],
          affected_datasets: [],
          affected_symbols: [],
          latest_issue_at: null,
          suggested_action: "none",
          blocking: false,
        },
        recommended_action: "none",
        recommended_action_label: "无需处理",
        recommended_action_reason: "当前数据项可用。",
        can_sync: true,
        sync_disabled_reason: null,
        source_health_summary: "主源 TuShare Pro 可用。",
        update_frequency: "季频/年频",
      },
    ],
  },
];

describe("data dimension filters", () => {
  it("flattens categories while preserving category context", () => {
    const items = flattenDimensionItems(categories);

    expect(items.map(({ category, item }) => `${category.code}:${item.code}`)).toEqual([
      "stock_market:price_volume",
      "stock_fundamental:financial_indicator",
      "stock_fundamental:income_statement",
    ]);
  });

  it("filters by category, query and attention status", () => {
    const items = flattenDimensionItems(categories);

    expect(
      filterDimensionItems(items, {
        categoryFilter: "stock_fundamental",
        query: "财务",
        statusFilter: allStatusesValue,
      }).map(({ item }) => item.code),
    ).toEqual(["financial_indicator", "income_statement"]);

    expect(
      filterDimensionItems(items, {
        categoryFilter: allCategoriesValue,
        query: "",
        statusFilter: "attention",
      }).map(({ item }) => item.code),
    ).toEqual(["price_volume"]);
  });

  it("filters by importance without losing category context", () => {
    const items = flattenDimensionItems(categories);

    expect(
      filterDimensionItems(items, {
        categoryFilter: allCategoriesValue,
        importanceFilter: "核心",
        query: "",
        statusFilter: allStatusesValue,
      }).map(({ category, item }) => `${category.code}:${item.code}`),
    ).toEqual(["stock_market:price_volume", "stock_fundamental:income_statement"]);

    expect(
      filterDimensionItems(items, {
        categoryFilter: allCategoriesValue,
        importanceFilter: "重要",
        query: "",
        statusFilter: allStatusesValue,
      }).map(({ item }) => item.code),
    ).toEqual(["financial_indicator"]);
  });

  it("filters by quality status as a dimension health signal", () => {
    const items = flattenDimensionItems(categories);

    expect(
      filterDimensionItems(items, {
        categoryFilter: allCategoriesValue,
        importanceFilter: "核心",
        qualityStatusFilter: "with_issues",
        query: "",
        statusFilter: allStatusesValue,
      }).map(({ item }) => item.code),
    ).toEqual(["price_volume"]);

    expect(
      filterDimensionItems(items, {
        categoryFilter: allCategoriesValue,
        importanceFilter: allImportancesValue,
        qualityStatusFilter: allQualityStatusesValue,
        query: "财务",
        statusFilter: allStatusesValue,
      }).map(({ item }) => item.code),
    ).toEqual(["financial_indicator", "income_statement"]);
  });

  it("filters by quality issue type", () => {
    const items = flattenDimensionItems(categories);

    expect(
      filterDimensionItems(items, {
        categoryFilter: allCategoriesValue,
        issueTypeFilter: "STALE_DATA",
        query: "",
        statusFilter: allStatusesValue,
      }).map(({ item }) => item.code),
    ).toEqual(["price_volume"]);

    expect(
      filterDimensionItems(items, {
        categoryFilter: allCategoriesValue,
        issueTypeFilter: allIssueTypesValue,
        qualityStatusFilter: "clean",
        query: "",
        statusFilter: allStatusesValue,
      }).map(({ item }) => item.code),
    ).toEqual(["financial_indicator", "income_statement"]);
  });

  it("counts ready and attention dimensions", () => {
    const counts = buildDimensionStatusCounts(flattenDimensionItems(categories));

    expect(counts).toEqual({ ready: 1, attention: 1 });
  });
});
