import type { StatusTone } from "@/components/ui/status-pill";
import { formatChinaDateTime } from "@/lib/time";
import type {
  DataDimensionCategoryRead,
  DataOverviewDatasetRead,
  DataProviderCatalogFieldRead,
  DataProviderCatalogItemRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

export type SyncExecutionMode = "execute_now" | "queued";

export type ManualSyncForm = {
  dataset: string;
  providerCode: string;
  executionMode: SyncExecutionMode;
  market: string;
  symbols: string;
  start: string;
  end: string;
};

export type BootstrapForm = {
  symbols: string;
  start: string;
  end: string;
};

export type ProviderConfigForm = Record<string, string>;

const fixedRuntimeConfigKeys = new Set(["base_url", "markets", "python_package", "timeout_seconds"]);

export const defaultManualSyncForm: ManualSyncForm = {
  dataset: "cn_a_daily_bars",
  providerCode: "",
  executionMode: "queued",
  market: "CN_A",
  symbols: "",
  start: "",
  end: "",
};

export const defaultBootstrapForm: BootstrapForm = {
  symbols: "",
  start: "",
  end: "",
};

export const datasetOptions = [
  { value: "cn_a_instruments", label: "A 股证券信息" },
  { value: "cn_a_trade_calendar", label: "A 股交易日历" },
  { value: "cn_a_trading_statuses", label: "A 股停复牌状态" },
  { value: "cn_a_daily_bars", label: "A 股日 K 数据" },
  { value: "cn_a_adj_factors", label: "A 股复权因子" },
  { value: "cn_a_corporate_actions", label: "A 股公司行动" },
  { value: "cn_a_daily_indicators", label: "A 股每日指标" },
  { value: "cn_a_finance_basic", label: "A 股基础财务" },
  { value: "cn_a_financial_statements", label: "A 股财务三表" },
  { value: "cn_index_daily_bars", label: "指数行情" },
  { value: "cn_index_weights", label: "指数成分权重" },
  { value: "cn_macro_indicators", label: "中国宏观指标" },
  { value: "cn_stock_news", label: "个股新闻" },
  { value: "cn_stock_announcements", label: "上市公司公告" },
  { value: "cn_market_sentiment", label: "市场情绪" },
  { value: "cn_a_money_flow", label: "A 股资金流" },
  { value: "cn_a_dragon_tiger", label: "龙虎榜" },
  { value: "cn_a_block_trades", label: "大宗交易" },
] as const;

const rawOnlyDatasets = new Set([
  "cn_a_daily_indicators",
  "cn_a_financial_statements",
  "cn_index_daily_bars",
  "cn_index_weights",
  "cn_macro_indicators",
  "cn_stock_news",
  "cn_stock_announcements",
  "cn_market_sentiment",
  "cn_a_money_flow",
  "cn_a_dragon_tiger",
  "cn_a_block_trades",
]);

const legacyDatasetLabels: Record<string, string> = {
  announcements: "公告与披露",
  cn_bond_rates: "国内利率与债券",
  cn_fund_nav: "国内基金净值",
  global_fx_rates: "外汇行情",
  global_macro: "国际宏观",
  hk_daily_bars: "港股日 K 数据",
  us_daily_bars: "美股日 K 数据",
};

export function toneForHealth(status: string | null | undefined): StatusTone {
  const normalized = status?.toUpperCase();
  if (normalized === "OK" || normalized === "HEALTHY" || normalized === "READY") {
    return "ok";
  }
  if (normalized === "FAILED" || normalized === "ERROR" || normalized === "DOWN") {
    return "failed";
  }
  if (normalized === "STALE" || normalized === "DEGRADED" || normalized === "WARNING") {
    return "degraded";
  }
  return "neutral";
}

export function toneForDatasetStatus(status: string): StatusTone {
  if (status === "ready") {
    return "ok";
  }
  if (status === "failed" || status === "blocked") {
    return "failed";
  }
  if (status === "degraded" || status === "stale") {
    return "degraded";
  }
  return "neutral";
}

export function toneForSeverity(severity: string): StatusTone {
  const normalized = severity.toLowerCase();
  if (normalized === "error" || normalized === "critical") {
    return "failed";
  }
  if (normalized === "warning") {
    return "degraded";
  }
  return "neutral";
}

export function severityText(severity: string) {
  const labels: Record<string, string> = {
    critical: "严重",
    error: "错误",
    info: "提示",
    warning: "警告",
  };
  return labels[severity] ?? labels[severity.toLowerCase()] ?? severity;
}

export function providerMappingStatusText(status: string) {
  const labels: Record<string, string> = {
    active: "启用",
    available: "可用",
    deprecated: "已弃用",
    inactive: "停用",
    raw_only: "仅原始入库",
  };
  return labels[status] ?? labels[status.toLowerCase()] ?? status;
}

export function dataTypeText(dataType: string) {
  const labels: Record<string, string> = {
    boolean: "布尔",
    date: "日期",
    datetime: "日期时间",
    decimal: "数值",
    integer: "整数",
    json: "JSON",
    string: "文本",
  };
  return labels[dataType] ?? labels[dataType.toLowerCase()] ?? dataType;
}

export function formatDateTime(value: string | null) {
  return formatChinaDateTime(value);
}

export function datasetLabel(dataset: string) {
  return datasetOptions.find((option) => option.value === dataset)?.label ?? legacyDatasetLabels[dataset] ?? dataset;
}

export function isExecuteNowSupported(dataset: string, providerCode: string) {
  if (usesDataProductPipeline(dataset)) {
    return false;
  }
  if (
    ["cn_a_corporate_actions", "cn_a_trading_statuses"].includes(dataset)
  ) {
    return providerCode === "tushare";
  }
  return (
    ["akshare", "tushare"].includes(providerCode) &&
    [
      "cn_a_instruments",
      "cn_a_trade_calendar",
      "cn_a_daily_bars",
      "cn_a_adj_factors",
      "cn_a_finance_basic",
    ].includes(dataset)
  );
}

export function usesDataProductPipeline(dataset: string) {
  return dataset === "cn_a_daily_bars";
}

export function isRawOnlyDataset(dataset: string) {
  return rawOnlyDatasets.has(dataset);
}

export function recommendedProviderCodesForDataset(
  catalog: DataProviderCatalogRead | null,
  datasetCode: string,
) {
  return catalog?.datasets.find((dataset) => dataset.code === datasetCode)?.recommended_providers ?? [];
}

export function providerCodesForDataset(
  dataset: DataOverviewDatasetRead | undefined,
  catalog: DataProviderCatalogRead | null,
) {
  const configuredCodes = [
    dataset?.primary_provider_code ?? null,
    ...(dataset?.fallback_provider_codes ?? []),
  ].filter((code): code is string => Boolean(code));

  if (configuredCodes.length > 0) {
    return [...new Set(configuredCodes)];
  }

  return recommendedProviderCodesForDataset(catalog, dataset?.code ?? "");
}

export function defaultProviderCodeForDataset(
  dataset: DataOverviewDatasetRead | undefined,
  catalog: DataProviderCatalogRead | null,
) {
  return providerCodesForDataset(dataset, catalog)[0] ?? "";
}

export function syncExecutionModeForProvider(dataset: string, providerCode: string): SyncExecutionMode {
  if (isRawOnlyDataset(dataset)) {
    return "queued";
  }
  return isExecuteNowSupported(dataset, providerCode) ? "execute_now" : "queued";
}

export function providerDisplayName(
  providerCode: string,
  catalog: DataProviderCatalogRead | null,
  providers: DataProviderWithHealthRead[],
) {
  return (
    providers.find((provider) => provider.code === providerCode)?.name ??
    catalog?.providers.find((provider) => provider.code === providerCode)?.name ??
    providerCode
  );
}

export function valueToInput(value: unknown) {
  if (Array.isArray(value)) {
    return value.join(",");
  }
  if (value === null || value === undefined) {
    return "";
  }
  return String(value);
}

export function inputToConfigValue(value: string, fieldType: string) {
  if (fieldType === "number") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : value;
  }
  if (fieldType === "string_list") {
    return parseSymbolList(value);
  }
  return value;
}

export function buildProviderConfigForm(
  catalog: DataProviderCatalogRead | null,
  providers: DataProviderWithHealthRead[],
  providerCode: string,
): ProviderConfigForm {
  const catalogProvider = catalog?.providers.find((provider) => provider.code === providerCode);
  const providerRecord = providers.find((provider) => provider.code === providerCode);
  if (!catalogProvider) {
    return {};
  }

  return Object.fromEntries(
    configurableProviderFields(catalogProvider).map((field) => [
      field.key,
      field.secret ? "" : valueToInput(providerRecord?.config[field.key] ?? field.default),
    ]),
  );
}

export function configurableProviderFields(
  provider: DataProviderCatalogItemRead,
): DataProviderCatalogFieldRead[] {
  return provider.config_schema.filter((field) => !fixedRuntimeConfigKeys.has(field.key));
}

export function selectedCodesForDimension(
  dimensions: DataDimensionCategoryRead[],
  dimensionCode: string,
) {
  const dimension = dimensions
    .flatMap((category) => category.items)
    .find((item) => item.code === dimensionCode);
  if (!dimension) {
    return [];
  }

  const configuredCodes = dimension.sources
    .filter((source) => source.configured)
    .map((source) => source.code);
  if (configuredCodes.length > 0) {
    return configuredCodes;
  }

  return dimension.sources.slice(0, 1).map((source) => source.code);
}

export function jobStatusText(status: string) {
  const labels: Record<string, string> = {
    blocked: "已阻断",
    completed: "已完成",
    cancelled: "已取消",
    degraded: "降级",
    failed: "失败",
    healthy: "可用",
    not_configured: "未配置",
    ok: "可用",
    pending: "等待中",
    queued: "排队中",
    ready: "可用",
    running: "运行中",
    stale: "过期",
    syncing: "运行中",
    warning: "告警",
  };
  return labels[status] ?? status;
}

export function issueStatusText(status: string) {
  const labels: Record<string, string> = {
    OPEN: "待处理",
    open: "待处理",
    resolved: "已处理",
    RESOLVED: "已处理",
  };
  return labels[status] ?? status;
}

export function issueTypeText(issueType: string) {
  const labels: Record<string, string> = {
    CORPORATE_ACTION_DATE_ORDER: "公司行动日期顺序异常",
    CORPORATE_ACTION_TERMS_MISSING: "公司行动条款缺失",
    CORPORATE_ACTION_TERMS_NEGATIVE: "公司行动条款为负",
    DUPLICATE_CORPORATE_ACTION_VERSION: "公司行动版本重复",
    MISSING_DAILY_BAR: "缺少日 K",
    MISSING_TRADE_DATE: "缺少开市日行情",
    STALE_DATA: "数据滞后",
    TRADING_STATUS_SYNC_FAILED: "停复牌状态同步失败",
  };
  return labels[issueType] ?? issueType;
}

export function jobTypeText(jobType: string) {
  const labels: Record<string, string> = {
    bootstrap_sync: "初始化同步",
    fetch_daily_bars: "日 K 同步",
    manual_sync: "按需同步",
    scheduled_sync: "定时同步",
    sync_dataset: "数据同步",
    sync_trading_statuses: "停复牌状态同步",
  };
  return labels[jobType] ?? jobType;
}

export function bootstrapStepLabel(stepCode: string, fallback: string) {
  const labels: Record<string, string> = {
    cn_a_adj_factors: "A 股复权因子",
    cn_a_corporate_actions: "A 股公司行动",
    cn_a_daily_bars: "A 股日 K",
    cn_a_finance_basic: "A 股基础财务",
    cn_a_instruments: "A 股证券信息",
    cn_a_trade_calendar: "A 股交易日历",
    cn_a_trading_statuses: "A 股停复牌状态",
    provider_check: "数据源可用性检查",
  };
  return labels[stepCode] ?? fallback;
}

export function bootstrapStepMessage(stepCode: string, message: string | null) {
  if (stepCode === "provider_check") {
    return "数据源可用。";
  }
  return message;
}

export function parseSymbolList(value: string) {
  return value
    .split(/[\s,，]+/)
    .map((symbol) => symbol.trim())
    .filter(Boolean);
}

export function datasetRequiresDateRange(dataset: string) {
  return [
    "cn_a_trade_calendar",
    "cn_a_trading_statuses",
    "cn_a_daily_bars",
    "cn_a_adj_factors",
  ].includes(dataset);
}

export function datasetRequiresSymbols(dataset: string) {
  return [
    "cn_a_daily_bars",
    "cn_a_adj_factors",
    "cn_a_corporate_actions",
    "cn_a_finance_basic",
  ].includes(dataset);
}

export function canRunManualSync(form: ManualSyncForm) {
  if (!form.providerCode) {
    return false;
  }
  if (datasetRequiresDateRange(form.dataset) && (!form.start || !form.end)) {
    return false;
  }
  if (datasetRequiresSymbols(form.dataset) && parseSymbolList(form.symbols).length === 0) {
    return false;
  }
  return true;
}

export function canRunBootstrap(form: BootstrapForm, tokenConfigured: boolean | undefined) {
  return Boolean(tokenConfigured && form.start && form.end && parseSymbolList(form.symbols).length > 0);
}
