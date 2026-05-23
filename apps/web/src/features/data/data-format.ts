import type { StatusTone } from "@/components/ui/status-pill";
import { formatChinaDateTime } from "@/lib/time";
import type {
  DataDimensionCategoryRead,
  DataOverviewDatasetRead,
  DataProviderCatalogFieldRead,
  DataProviderCatalogItemRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
  DataSourceSelectionRead,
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
  executionMode: "execute_now",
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
  { value: "cn_a_daily_bars", label: "A 股日 K 数据" },
  { value: "cn_a_adj_factors", label: "A 股复权因子" },
  { value: "cn_a_finance_basic", label: "A 股基础财务" },
] as const;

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

export function formatDateTime(value: string | null) {
  return formatChinaDateTime(value);
}

export function datasetLabel(dataset: string) {
  return datasetOptions.find((option) => option.value === dataset)?.label ?? dataset;
}

export function isExecuteNowSupported(dataset: string, providerCode: string) {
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
      valueToInput(providerRecord?.config[field.key] ?? field.default),
    ]),
  );
}

export function configurableProviderFields(
  provider: DataProviderCatalogItemRead,
): DataProviderCatalogFieldRead[] {
  return provider.config_schema.filter((field) => !fixedRuntimeConfigKeys.has(field.key));
}

export function selectedCodesForDataset(
  catalog: DataProviderCatalogRead | null,
  selections: DataSourceSelectionRead[],
  datasetCode: string,
) {
  const dataset = catalog?.datasets.find((item) => item.code === datasetCode);
  const selectedCodes = selections
    .filter(
      (selection) =>
        selection.dataset === datasetCode &&
        (dataset?.market === null || selection.market === dataset?.market) &&
        selection.is_enabled,
    )
    .sort((left, right) => left.priority - right.priority)
    .map((selection) => selection.provider_code);

  if (selectedCodes.length > 0) {
    return selectedCodes;
  }

  return dataset?.recommended_providers.slice(0, 1) ?? [];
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
    MISSING_DAILY_BAR: "缺少日 K",
    MISSING_TRADE_DATE: "缺少开市日行情",
    STALE_DATA: "数据滞后",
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
  };
  return labels[jobType] ?? jobType;
}

export function bootstrapStepLabel(stepCode: string, fallback: string) {
  const labels: Record<string, string> = {
    cn_a_adj_factors: "A 股复权因子",
    cn_a_daily_bars: "A 股日 K",
    cn_a_finance_basic: "A 股基础财务",
    cn_a_instruments: "A 股证券信息",
    cn_a_trade_calendar: "A 股交易日历",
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
  return ["cn_a_trade_calendar", "cn_a_daily_bars", "cn_a_adj_factors"].includes(dataset);
}

export function datasetRequiresSymbols(dataset: string) {
  return ["cn_a_daily_bars", "cn_a_adj_factors", "cn_a_finance_basic"].includes(dataset);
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
