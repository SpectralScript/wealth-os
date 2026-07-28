import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchAshareBootstrapStatus: vi.fn(),
  fetchDataItemRecords: vi.fn(),
  fetchDataJobWorkbench: vi.fn(),
  fetchDataProviderCatalog: vi.fn(),
  fetchDataJobs: vi.fn(),
  fetchDataOverview: vi.fn(),
  fetchDataProviders: vi.fn(),
  fetchDataQualityIssues: vi.fn(),
  fetchDataWorkspaceOverview: vi.fn(),
  resolveDataQualityIssue: vi.fn(),
  runAshareBootstrap: vi.fn(),
  runDataJob: vi.fn(),
  saveDataDimensionSourceSelections: vi.fn(),
  saveDataProviderConfig: vi.fn(),
  testAllDataProviderConnections: vi.fn(),
  testDataProviderConnection: vi.fn(),
}));

const jobsApiMocks = vi.hoisted(() => ({
  cancelJobRun: vi.fn(),
}));

const sonnerMock = vi.hoisted(() => {
  const toast = Object.assign(vi.fn(), {
    error: vi.fn(),
    info: vi.fn(),
    success: vi.fn(),
  });

  return { toast };
});

vi.mock("@/lib/api/data", () => apiMocks);
vi.mock("@/lib/api/jobs", () => jobsApiMocks);

vi.mock("sonner", () => ({
  Toaster: () => <div data-testid="sonner-toaster" />,
  toast: sonnerMock.toast,
}));

import { NotificationProvider } from "@/components/ui/notification";

import { DataCenter } from "./data-center";

function renderWithNotifications(ui: Parameters<typeof render>[0]) {
  return render(ui, { wrapper: NotificationProvider });
}

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
}

async function pickDate(name: string, date: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  for (let attempt = 0; attempt < 12; attempt += 1) {
    const target = screen.queryByRole("button", { name: date });
    if (target) {
      fireEvent.click(target);
      return;
    }

    fireEvent.click(screen.getByRole("button", { name: "Go to the Previous Month" }));
  }

  fireEvent.click(await screen.findByRole("button", { name: date }));
}

const healthyProvider = {
  id: "provider-1",
  code: "tushare",
  name: "TuShare Pro",
  provider_type: "market_data",
  config: { markets: ["CN_A"] },
  configured_secret_keys: ["api_token"],
  is_active: true,
  operational_status: "ready",
  next_action: "可作为数据项主源或备用源。",
  health: {
    id: "health-1",
    provider_code: "tushare",
    status: "OK",
    message: "数据源注册可用。",
    checked_at: "2026-05-17T09:00:00Z",
    last_success_at: "2026-05-17T09:00:00Z",
    last_failure_at: null,
    failure_reason: null,
    latency_ms: 100,
    details: {
      quota_remaining: 1000,
      suggested_action: "可作为数据项主源或备用源。",
    },
  },
};

const staleProvider = {
  ...healthyProvider,
  id: "provider-2",
  code: "akshare",
  name: "AKShare",
  provider_type: "public",
  configured_secret_keys: [],
  operational_status: "degraded",
  next_action: "数据源需要关注，建议重新测试或切换备用源。",
  health: {
    ...healthyProvider.health,
    id: "health-2",
    provider_code: "akshare",
    status: "STALE",
    checked_at: "2026-05-17T08:00:00Z",
    last_success_at: "2026-05-15T08:00:00Z",
    failure_reason: "最近一次同步超过 SLA。",
  },
};

const healthyAkshareProvider = {
  ...healthyProvider,
  id: "provider-akshare",
  code: "akshare",
  name: "AKShare",
  provider_type: "public",
  config: {},
  configured_secret_keys: [],
  health: {
    ...healthyProvider.health,
    id: "health-akshare",
    provider_code: "akshare",
    message: "AKShare 小数据探活成功，返回 1 条单标的日 K 记录。",
    details: {
      provider_type: "supplemental",
      overwrite_policy: "requires_explicit_fallback",
      probe_api: "stock_zh_a_hist",
      probe_symbol: "000001",
      sample_count: 1,
      suggested_action: "适合作为公开补充源、校验源和轻量研究源。",
    },
  },
};

const job = {
  id: "job-1",
  job_code: "cn_daily_bar_sync_20260517",
  provider_code: "tushare",
  dataset: "cn_a_daily_bars",
  market: "CN_A",
  symbols: ["600000.SH"],
  job_type: "scheduled_sync",
  status: "completed",
  started_at: "2026-05-17T09:00:00Z",
  finished_at: "2026-05-17T09:01:00Z",
  records_fetched: 1,
  records_inserted: 1,
  records_updated: 0,
  records_failed: 0,
  error_message: null,
  params: { trade_date: "2026-05-16" },
  lineage: { source: "tushare.daily" },
  created_at: "2026-05-17T09:00:00Z",
};

const failedJob = {
  ...job,
  id: "job-failed",
  job_code: "manual_failed_cn_daily_bar_sync",
  job_type: "manual_sync",
  status: "failed",
  records_fetched: 0,
  records_inserted: 0,
  records_updated: 0,
  records_failed: 1,
  error_message: "上游接口返回空结果。",
  created_at: "2026-05-17T10:00:00Z",
};

const qualityIssue = {
  id: "issue-1",
  dataset: "cn_a_daily_bars",
  provider_code: "tushare",
  market: "CN_A",
  symbol: "600000.SH",
  issue_type: "STALE_DATA",
  severity: "warning",
  issue_date: "2026-05-16",
  description: "最近交易日日 K 尚未同步。",
  evidence: { latest_trade_date: "2026-05-15" },
  status: "OPEN",
  resolved_by: null,
  resolved_at: null,
  created_at: "2026-05-17T09:00:00Z",
};

const financeQualityIssue = {
  ...qualityIssue,
  id: "issue-finance",
  dataset: "cn_a_finance_basic",
  provider_code: "tushare",
  symbol: "000001.SZ",
  issue_type: "MISSING_TRADE_DATE",
  severity: "error",
  issue_date: "2026-05-16",
  description: "财务指标缺少最新报告期。",
  evidence: { period_end: "2026-03-31" },
  created_at: "2026-05-18T09:00:00Z",
};

const bootstrapStatus = {
  provider_code: "tushare",
  provider_registered: true,
  provider_active: true,
  provider_ready: true,
  tushare_token_configured: true,
  tushare_base_url: "https://api.tushare.pro",
  provider_health: healthyProvider.health,
  steps: [
    {
      step_code: "provider_check",
      label: "数据源可用性检查",
      dataset: null,
      status: "completed",
      job_id: null,
      records_fetched: 0,
      records_inserted: 0,
      records_updated: 0,
      message: "TuShare token 已配置。",
    },
    {
      step_code: "cn_a_instruments",
      label: "A 股证券主数据",
      dataset: "cn_a_instruments",
      status: "pending",
      job_id: null,
      records_fetched: 0,
      records_inserted: 0,
      records_updated: 0,
      message: null,
    },
    {
      step_code: "cn_a_trade_calendar",
      label: "A 股交易日历",
      dataset: "cn_a_trade_calendar",
      status: "pending",
      job_id: null,
      records_fetched: 0,
      records_inserted: 0,
      records_updated: 0,
      message: null,
    },
    {
      step_code: "cn_a_daily_bars",
      label: "A 股日 K",
      dataset: "cn_a_daily_bars",
      status: "pending",
      job_id: null,
      records_fetched: 0,
      records_inserted: 0,
      records_updated: 0,
      message: null,
    },
    {
      step_code: "cn_a_adj_factors",
      label: "A 股复权因子",
      dataset: "cn_a_adj_factors",
      status: "pending",
      job_id: null,
      records_fetched: 0,
      records_inserted: 0,
      records_updated: 0,
      message: null,
    },
    {
      step_code: "cn_a_finance_basic",
      label: "A 股基础财务",
      dataset: "cn_a_finance_basic",
      status: "pending",
      job_id: null,
      records_fetched: 0,
      records_inserted: 0,
      records_updated: 0,
      message: null,
    },
  ],
};

const providerCatalog = {
  providers: [
    {
      code: "tushare",
      name: "TuShare Pro",
      provider_type: "primary",
      homepage: "https://tushare.pro",
      auth_type: "token",
      description: "国内量化常用数据平台。",
      supported_datasets: ["cn_a_daily_bars", "cn_a_instruments"],
      capabilities: [
        {
          dataset: "cn_a_daily_bars",
          market: "CN_A",
          category: "行情",
          status: "available",
          role: "primary",
          provider_api: "daily",
          execution_mode: "execute_now",
          notes: "已接入标准化同步任务，可立即执行或排队运行。",
        },
        {
          dataset: "cn_a_instruments",
          market: "CN_A",
          category: "基础资料",
          status: "available",
          role: "primary",
          provider_api: "stock_basic",
          execution_mode: "execute_now",
          notes: "已接入标准化同步任务，可立即执行或排队运行。",
        },
        {
          dataset: "cn_fund_nav",
          market: "CN",
          category: "基金",
          status: "planned",
          role: "primary",
          provider_api: "fund_nav",
          execution_mode: "queued",
          notes: "已纳入数据源能力规划，等待适配器和标准化同步任务接入。",
        },
      ],
      raw_apis: [
        {
          provider_api: "daily",
          name: "A 股日线行情",
          category: "股票行情",
          market: "CN_A",
          status: "available",
          execution_mode: "raw_fetch",
          permission_level: "points",
          update_frequency: "日频",
          fields: ["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"],
          params: ["ts_code", "start_date", "end_date", "trade_date"],
          notes: null,
        },
        {
          provider_api: "stock_basic",
          name: "A 股证券主数据",
          category: "股票基础",
          market: "CN_A",
          status: "available",
          execution_mode: "raw_fetch",
          permission_level: "points",
          update_frequency: "低频",
          fields: ["ts_code", "name", "list_status", "list_date"],
          params: ["list_status"],
          notes: null,
        },
      ],
      config_schema: [
        {
          key: "api_token",
          label: "Token",
          field_type: "password",
          required: true,
          secret: true,
          default: null,
          description: "优先使用数据源动态配置。",
        },
        {
          key: "python_package",
          label: "Python SDK 包名",
          field_type: "text",
          required: false,
          secret: false,
          default: "tushare",
          description: null,
        },
        {
          key: "base_url",
          label: "接口地址",
          field_type: "url",
          required: false,
          secret: false,
          default: "https://api.tushare.pro",
          description: null,
        },
        {
          key: "markets",
          label: "启用市场",
          field_type: "string_list",
          required: false,
          secret: false,
          default: ["CN_A"],
          description: null,
        },
        {
          key: "timeout_seconds",
          label: "请求超时秒数",
          field_type: "number",
          required: false,
          secret: false,
          default: 30,
          description: null,
        },
      ],
      notes: null,
    },
    {
      code: "akshare",
      name: "AKShare",
      provider_type: "public",
      homepage: "https://akshare.akfamily.xyz",
      auth_type: "none",
      description: "公开财经数据接口库。",
      supported_datasets: ["cn_a_daily_bars", "cn_a_instruments"],
      capabilities: [
        {
          dataset: "cn_a_daily_bars",
          market: "CN_A",
          category: "行情",
          status: "available",
          role: "fallback",
          provider_api: "stock_zh_a_hist",
          execution_mode: "execute_now",
          notes: "已接入标准化同步任务，可立即执行或排队运行。",
        },
        {
          dataset: "cn_a_instruments",
          market: "CN_A",
          category: "基础资料",
          status: "available",
          role: "fallback",
          provider_api: "stock_info_a_code_name",
          execution_mode: "execute_now",
          notes: "已接入标准化同步任务，可立即执行或排队运行。",
        },
        {
          dataset: "us_daily_bars",
          market: "US",
          category: "行情",
          status: "planned",
          role: "fallback",
          provider_api: "stock_us_hist",
          execution_mode: "queued",
          notes: "已纳入数据源能力规划，等待适配器和标准化同步任务接入。",
        },
      ],
      raw_apis: [
        {
          provider_api: "stock_zh_a_hist",
          name: "A 股历史行情",
          category: "股票行情",
          market: "CN_A",
          status: "available",
          execution_mode: "raw_fetch",
          permission_level: "public",
          update_frequency: "日频",
          fields: [],
          params: ["symbol", "period", "start_date", "end_date", "adjust"],
          notes: null,
        },
        {
          provider_api: "stock_info_a_code_name",
          name: "A 股证券代码名称",
          category: "股票基础",
          market: "CN_A",
          status: "available",
          execution_mode: "raw_fetch",
          permission_level: "public",
          update_frequency: "低频",
          fields: [],
          params: [],
          notes: null,
        },
      ],
      config_schema: [],
      notes: "公开源接口可能随上游变化。",
    },
  ],
  datasets: [
    {
      code: "cn_a_daily_bars",
      name: "A 股日 K 数据",
      market: "CN_A",
      category: "行情",
      description: "A 股日线行情。",
      recommended_providers: ["tushare", "akshare"],
    },
    {
      code: "us_daily_bars",
      name: "美股日 K 数据",
      market: "US",
      category: "行情",
      description: "美股日线行情。",
      recommended_providers: [],
    },
    {
      code: "cn_fund_nav",
      name: "国内基金净值",
      market: "CN",
      category: "基金",
      description: "公募基金净值。",
      recommended_providers: [],
    },
  ],
};

const sourceSelections = [
  {
    id: "selection-1",
    dataset: "cn_a_daily_bars",
    market: "CN_A",
    provider_code: "tushare",
    provider_name: "TuShare Pro",
    priority: 1,
    is_enabled: true,
    purpose: "primary",
    config: {},
    notes: null,
    updated_at: "2026-05-17T09:00:00Z",
  },
  {
    id: "selection-2",
    dataset: "cn_a_daily_bars",
    market: "CN_A",
    provider_code: "akshare",
    provider_name: "AKShare",
    priority: 2,
    is_enabled: true,
    purpose: "fallback",
    config: {},
    notes: null,
    updated_at: "2026-05-17T09:00:00Z",
  },
];

const dataOverview = {
  summary: {
    dataset_count: 2,
    data_dimension_count: 80,
    data_source_count: 1,
    ready_dataset_count: 1,
    degraded_dataset_count: 1,
    failed_dataset_count: 0,
    open_quality_issue_count: 1,
    running_job_count: 0,
  },
  datasets: [
    {
      code: "cn_a_daily_bars",
      name: "A 股日 K 数据",
      market: "CN_A",
      category: "行情",
      status: "degraded",
      status_reason: "存在待处理质量问题。",
      primary_provider_code: "tushare",
      primary_provider_name: "TuShare Pro",
      fallback_provider_codes: ["akshare"],
      fallback_provider_names: ["AKShare"],
      latest_job: job,
      latest_success_at: "2026-05-17T09:01:00Z",
      latest_data_at: "2026-05-16",
      open_quality_issue_count: 1,
      worst_quality_severity: "warning",
      quality_issue_types: ["STALE_DATA"],
    },
    {
      code: "cn_a_instruments",
      name: "A 股证券信息",
      market: "CN_A",
      category: "基础资料",
      status: "ready",
      status_reason: "同步数据已就绪。",
      primary_provider_code: "tushare",
      primary_provider_name: "TuShare Pro",
      fallback_provider_codes: [],
      fallback_provider_names: [],
      latest_job: null,
      latest_success_at: null,
      latest_data_at: null,
      open_quality_issue_count: 0,
      worst_quality_severity: null,
      quality_issue_types: [],
    },
  ],
  dimensions: [
    {
      code: "stock_market",
      name: "股票行情",
      description: "用于研究、交易检查和复盘的价格、成交和复权口径数据。",
      items: [
        {
          code: "price_volume",
          name: "价格成交量",
          description: "日线 OHLCV、成交额和跨市场历史行情，是中低频策略、交易检查和复盘的主时间轴。",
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
          latest_job: job,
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
          latest_updated_at: "2026-05-17T09:01:00Z",
          update_trigger: "定时任务",
          update_frequency: "日频",
          schema_version: "v1",
          primary_key: ["instrument_code", "trade_date"],
          time_field: "trade_date",
          schema_fields: [
            {
              key: "instrument_code",
              label: "标的代码",
              data_type: "string",
              nullable: false,
              description: null,
            },
            {
              key: "trade_date",
              label: "交易日期",
              data_type: "date",
              nullable: false,
              description: null,
            },
            {
              key: "open",
              label: "开盘价",
              data_type: "decimal",
              nullable: true,
              description: null,
            },
            {
              key: "high",
              label: "最高价",
              data_type: "decimal",
              nullable: true,
              description: null,
            },
            {
              key: "low",
              label: "最低价",
              data_type: "decimal",
              nullable: true,
              description: null,
            },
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
                ts_code: "instrument_code",
                trade_date: "trade_date",
                open: "open",
                high: "high",
                low: "low",
                close: "close",
              },
              notes: "当前默认数据源，字段经适配层转换为 WealthQuant 内部 schema。",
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
        },
        {
          code: "security_master",
          name: "证券主数据",
          description: "统一标的代码、交易所、上市状态和资产类型。",
          importance: "核心",
          cadence: "低频更新",
          status: "ready",
          status_reason: "同步数据已就绪。",
          dataset_codes: ["cn_a_instruments"],
          dataset_names: ["A 股证券信息"],
          primary_provider_code: "tushare",
          primary_provider_name: "TuShare Pro",
          fallback_provider_codes: [],
          fallback_provider_names: [],
          latest_job: null,
          open_quality_issue_count: 0,
          latest_updated_at: null,
          update_trigger: "定时任务",
          update_frequency: "低频更新",
          schema_version: "v1",
          primary_key: ["instrument_code"],
          time_field: null,
          schema_fields: [
            {
              key: "instrument_code",
              label: "标的代码",
              data_type: "string",
              nullable: false,
              description: null,
            },
          ],
          provider_mappings: [
            {
              provider_code: "tushare",
              provider_name: "TuShare Pro",
              provider_api: "stock_basic",
              status: "available",
              field_map: {
                ts_code: "instrument_code",
              },
              notes: "当前默认数据源，字段经适配层转换为 WealthQuant 内部 schema。",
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
        },
        {
          code: "trading_calendar",
          name: "交易日历",
          description: "交易日、休市日、前后交易日和市场开放约束。",
          importance: "核心",
          cadence: "年度/按需更新",
          status: "ready",
          status_reason: "同步数据已就绪。",
          dataset_codes: ["cn_a_trade_calendar"],
          dataset_names: ["A 股交易日历"],
          primary_provider_code: "tushare",
          primary_provider_name: "TuShare Pro",
          fallback_provider_codes: [],
          fallback_provider_names: [],
          latest_job: null,
          open_quality_issue_count: 0,
          latest_updated_at: null,
          update_trigger: "定时任务",
          update_frequency: "年度/按需更新",
          schema_version: "v1",
          primary_key: ["exchange", "trade_date"],
          time_field: "trade_date",
          schema_fields: [
            {
              key: "trade_date",
              label: "交易日期",
              data_type: "date",
              nullable: false,
              description: null,
            },
          ],
          provider_mappings: [
            {
              provider_code: "tushare",
              provider_name: "TuShare Pro",
              provider_api: "trade_cal",
              status: "available",
              field_map: {
                cal_date: "trade_date",
              },
              notes: "当前默认数据源，字段经适配层转换为 WealthQuant 内部 schema。",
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
        },
        {
          code: "adjustment",
          name: "复权因子",
          description: "复权因子和价格校正数据。",
          importance: "核心",
          cadence: "日频",
          status: "ready",
          status_reason: "同步数据已就绪。",
          dataset_codes: ["cn_a_adj_factors"],
          dataset_names: ["A 股复权因子"],
          primary_provider_code: "tushare",
          primary_provider_name: "TuShare Pro",
          fallback_provider_codes: [],
          fallback_provider_names: [],
          latest_job: null,
          open_quality_issue_count: 0,
          latest_updated_at: null,
          update_trigger: "定时任务",
          update_frequency: "日频",
          schema_version: "v1",
          primary_key: ["instrument_code", "trade_date"],
          time_field: "trade_date",
          schema_fields: [
            {
              key: "adjust_factor",
              label: "复权因子",
              data_type: "decimal",
              nullable: false,
              description: null,
            },
          ],
          provider_mappings: [
            {
              provider_code: "tushare",
              provider_name: "TuShare Pro",
              provider_api: "adj_factor",
              status: "available",
              field_map: {
                adj_factor: "adjust_factor",
              },
              notes: "当前默认数据源，字段经适配层转换为 WealthQuant 内部 schema。",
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
        },
      ],
    },
    {
      code: "stock_fundamental",
      name: "股票基本面",
      description: "解释公司质量、盈利能力和资产负债结构的低频数据。",
      items: [
        {
          code: "financial_indicator",
          name: "财务指标",
          description: "盈利、资产负债、净资产收益率和利润率等低频基本面指标。",
          importance: "重要",
          cadence: "季频/年频",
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
          latest_updated_at: null,
          update_trigger: "定时任务",
          update_frequency: "季频/年频",
          schema_version: "v1",
          primary_key: ["instrument_code", "period_end"],
          time_field: "period_end",
          schema_fields: [
            {
              key: "instrument_code",
              label: "标的代码",
              data_type: "string",
              nullable: false,
              description: null,
            },
            {
              key: "period_end",
              label: "报告期",
              data_type: "date",
              nullable: false,
              description: null,
            },
            {
              key: "value_payload",
              label: "指标载荷",
              data_type: "json",
              nullable: true,
              description: null,
            },
          ],
          provider_mappings: [
            {
              provider_code: "tushare",
              provider_name: "TuShare Pro",
              provider_api: "fina_indicator",
              status: "available",
              field_map: {
                ts_code: "instrument_code",
                end_date: "period_end",
                value_payload: "value_payload",
              },
              notes: "当前默认数据源，字段经适配层转换为 WealthQuant 内部 schema。",
            },
          ],
          sources: [
            {
              code: "tushare",
              name: "TuShare Pro",
              role: "recommended",
              configured: false,
              health_status: "OK",
            },
          ],
        },
      ],
    },
  ],
};

const macroDataset = {
  code: "cn_macro_indicators",
  name: "中国宏观指标",
  market: "CN",
  category: "宏观经济",
  status: "ready",
  status_reason: "原始抓取链路已就绪。",
  primary_provider_code: "akshare",
  primary_provider_name: "AKShare",
  fallback_provider_codes: ["tushare"],
  fallback_provider_names: ["TuShare Pro"],
  latest_job: null,
  latest_success_at: null,
  latest_data_at: null,
  open_quality_issue_count: 0,
  worst_quality_severity: null,
  quality_issue_types: [],
};

const macroDimensionCategory = {
  code: "macro_economy",
  name: "宏观经济",
  description: "影响股票估值、流动性和风险偏好的宏观经济数据。",
  items: [
    {
      code: "macro_indicators",
      name: "中国宏观指标",
      description: "PMI、CPI、PPI、货币供应量、社融、LPR 和 GDP。",
      importance: "重要",
      cadence: "月频/季频",
      status: "ready",
      status_reason: "原始抓取链路已就绪。",
      dataset_codes: ["cn_macro_indicators"],
      dataset_names: ["中国宏观指标"],
      primary_provider_code: "akshare",
      primary_provider_name: "AKShare",
      fallback_provider_codes: ["tushare"],
      fallback_provider_names: ["TuShare Pro"],
      latest_job: null,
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
      latest_updated_at: null,
      update_trigger: "原始抓取",
      update_frequency: "月频/季频",
      schema_version: "v1",
      primary_key: ["indicator_code", "period"],
      time_field: "period",
      schema_fields: [
        {
          key: "indicator_code",
          label: "指标代码",
          data_type: "string",
          nullable: false,
          description: null,
        },
        {
          key: "period",
          label: "统计期",
          data_type: "string",
          nullable: false,
          description: null,
        },
      ],
      provider_mappings: [
        {
          provider_code: "akshare",
          provider_name: "AKShare",
          provider_api: "macro_china_pmi",
          status: "raw_only",
          field_map: {
            月份: "period",
            value_payload: "value_payload",
          },
          notes: "先保存原始快照，再由适配器转换为系统数据项。",
        },
      ],
      sources: [
        {
          code: "akshare",
          name: "AKShare",
          role: "primary",
          configured: true,
          health_status: "OK",
        },
        {
          code: "tushare",
          name: "TuShare Pro",
          role: "fallback",
          configured: true,
          health_status: "OK",
        },
      ],
      recommended_action: "none",
      recommended_action_label: "保持观察",
      recommended_action_reason: "当前数据项可用。",
      can_sync: true,
      sync_disabled_reason: null,
      source_health_summary: "主源 AKShare 可用，备用源 TuShare Pro 可用。",
    },
  ],
};

const stockResearchOverview = {
  ...dataOverview,
  summary: {
    ...dataOverview.summary,
    data_dimension_count: dataOverview.summary.data_dimension_count + 1,
    dataset_count: dataOverview.summary.dataset_count + 1,
  },
  datasets: [...dataOverview.datasets, macroDataset],
  dimensions: [...dataOverview.dimensions, macroDimensionCategory],
};

const stockResearchProviderCatalog = {
  ...providerCatalog,
  providers: providerCatalog.providers.map((provider) =>
    provider.code === "akshare"
      ? {
          ...provider,
          capabilities: [
            ...provider.capabilities,
            {
              dataset: "cn_macro_indicators",
              market: "CN",
              category: "宏观经济",
              status: "available",
              role: "primary",
              provider_api: "macro_china_pmi",
              execution_mode: "queued",
              notes: "已接入原始抓取和标准化 adapter，等待后台任务落库。",
            },
          ],
        }
      : provider,
  ),
  datasets: [
    ...providerCatalog.datasets,
    {
      code: "cn_macro_indicators",
      name: "中国宏观指标",
      market: "CN",
      category: "宏观经济",
      description: "股票投研相关宏观数据。",
      recommended_providers: ["akshare", "tushare"],
    },
  ],
};

describe("数据", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    apiMocks.fetchDataWorkspaceOverview.mockRejectedValue(
      new Error("旧 API 不支持 workspace projection。"),
    );
    apiMocks.fetchAshareBootstrapStatus.mockResolvedValue(bootstrapStatus);
    apiMocks.fetchDataItemRecords.mockResolvedValue({
      items: [],
      total: 0,
      limit: 5,
      offset: 0,
    });
    apiMocks.fetchDataProviderCatalog.mockResolvedValue(providerCatalog);
    apiMocks.fetchDataProviders.mockResolvedValue([healthyProvider]);
    apiMocks.fetchDataOverview.mockResolvedValue(dataOverview);
    apiMocks.fetchDataJobs.mockResolvedValue([job]);
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [job],
      total: 1,
      summary: {
        running_count: 0,
        failed_count: 0,
        queued_count: 0,
        completed_count: 1,
        latest_success_at: "2026-05-17T09:01:00Z",
      },
      limit: 50,
      offset: 0,
    });
    apiMocks.fetchDataQualityIssues.mockResolvedValue([qualityIssue]);
    apiMocks.resolveDataQualityIssue.mockResolvedValue({
      ...qualityIssue,
      status: "RESOLVED",
      resolved_by: "user-1",
      resolved_at: "2026-05-18T10:00:00Z",
    });
    apiMocks.runAshareBootstrap.mockResolvedValue({
      ...bootstrapStatus,
      provider_health: healthyProvider.health,
      steps: bootstrapStatus.steps.map((step) => ({ ...step, status: "completed" })),
    });
    apiMocks.runDataJob.mockResolvedValue({
      ...job,
      id: "job-2",
      job_code: "manual_cn_daily_bar_sync",
      status: "completed",
      records_fetched: 2,
      records_inserted: 1,
      records_updated: 1,
    });
    jobsApiMocks.cancelJobRun.mockResolvedValue({});
    apiMocks.saveDataProviderConfig.mockResolvedValue(healthyProvider);
    apiMocks.saveDataDimensionSourceSelections.mockResolvedValue({ items: sourceSelections });
    apiMocks.testAllDataProviderConnections.mockResolvedValue([
      healthyProvider.health,
      healthyAkshareProvider.health,
    ]);
    apiMocks.testDataProviderConnection.mockResolvedValue(healthyProvider.health);
  });

  it("优先使用按工作区裁剪的单一首屏投影", async () => {
    apiMocks.fetchDataWorkspaceOverview.mockResolvedValue({
      projection_version: "v1",
      cache_key: "data-workspace:v1:sources",
      as_of: "2026-07-21T09:00:00+08:00",
      workspace: "sources",
      findings: [],
      overview: null,
      providers: [healthyProvider],
      jobs: [],
      quality_issues: [],
      bootstrap: null,
      provider_catalog: providerCatalog,
    });

    renderWithNotifications(
      <DataCenter accessToken="access-token" showIntro={false} workspace="sources" />,
    );

    expect(await screen.findByRole("heading", { name: "数据源管理" })).toBeTruthy();
    expect(apiMocks.fetchDataWorkspaceOverview).toHaveBeenCalledWith(
      "access-token",
      "sources",
    );
    expect(apiMocks.fetchDataOverview).not.toHaveBeenCalled();
    expect(apiMocks.fetchDataJobs).not.toHaveBeenCalled();
    expect(apiMocks.fetchDataQualityIssues).not.toHaveBeenCalled();
  });

  it("默认展示可检索、可操作的数据项管理工作台", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchDataProviders).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchDataOverview).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchDataProviderCatalog).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchAshareBootstrapStatus).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchDataJobs).toHaveBeenCalledWith("access-token", { limit: 20 });
      expect(apiMocks.fetchDataQualityIssues).toHaveBeenCalledWith("access-token", {
        statusFilter: "OPEN",
        limit: 20,
      });
    });

    expect(screen.getByRole("heading", { name: "数据" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "数据项管理" })).toBeTruthy();
    expect(screen.getAllByTestId("data-workspace-card")).toHaveLength(1);
    expect(screen.getByRole("textbox", { name: "搜索数据项" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "数据类型" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "可用状态" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "需处理 1" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "未配置 1" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "有质量问题 1" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "更多筛选" })).toBeTruthy();
    expect(screen.queryByRole("combobox", { name: "重要级别" })).toBeNull();
    expect(screen.queryByRole("combobox", { name: "质量状态" })).toBeNull();
    expect(screen.getByRole("heading", { name: "数据项工作台" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "价格成交量" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /价格成交量/ })).toBeTruthy();
    expect(screen.getByText("当前显示 1 / 5 个数据项")).toBeTruthy();
    expect(screen.getAllByText("主源：TuShare Pro").length).toBeGreaterThan(0);
    expect(screen.getAllByText("最近同步：2026/5/17 17:01:00").length).toBeGreaterThan(0);
    expect(screen.getAllByText("80 个数据项").length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "同步操作" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "同步数据" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "字段与来源映射" })).toBeNull();
    expect(screen.getByRole("button", { name: "查看技术详情" })).toBeTruthy();
    expect(screen.getAllByText("股票行情").length).toBeGreaterThan(0);
    expect(screen.getAllByText("TuShare Pro（主源）").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "查看 TuShare Pro 数据源" }).getAttribute("href")).toBe(
      "/data/sources/tushare",
    );
    expect(screen.getByRole("combobox", { name: "价格成交量数据源" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "下一步动作" })).toBeTruthy();
    expect(screen.getByText("先处理质量问题，再补跑关联同步数据。")).toBeTruthy();
    expect(screen.getByText("建议先查看质量问题线索，确认影响标的和日期。")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "质量诊断" })).toBeTruthy();
    expect(screen.getByText("推荐处置：补跑同步")).toBeTruthy();
    expect(screen.getByText("最严重级别：警告")).toBeTruthy();
    expect(screen.getByText("影响数据集：A 股日 K 数据")).toBeTruthy();
    expect(screen.getByText("影响标的：600000.SH")).toBeTruthy();
    expect(screen.getByText("主键")).toBeTruthy();
    const itemSummaryFacts = screen.getByText("主键").closest("dl");
    expect(itemSummaryFacts).toBeTruthy();
    expect(itemSummaryFacts?.className ?? "").toContain("xl:grid-cols-4");
    expect(screen.getByText("主数据源").closest("dl")).toBe(itemSummaryFacts);
    expect(screen.getByText("主键").closest("div")?.className).toContain("bg-background");
    expect(screen.getByText("instrument_code + trade_date")).toBeTruthy();
    expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    expect(screen.getByRole("combobox", { name: "A 股日 K 数据执行数据源" })).toBeTruthy();
    expect(screen.getByLabelText("A 股日 K 数据证券代码")).toBeTruthy();
    expect(screen.getByRole("button", { name: "A 股日 K 数据提交 Pipeline" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "质量问题线索" })).toBeTruthy();
    expect(screen.getByText("最近交易日日 K 尚未同步。")).toBeTruthy();
    expect(screen.getAllByText("600000.SH").length).toBeGreaterThan(0);
    expect(screen.getByText("警告")).toBeTruthy();
    expect(screen.queryByText("warning")).toBeNull();
    expect(screen.getByRole("heading", { name: "最近同步证据" })).toBeTruthy();
    expect(screen.getByText("cn_daily_bar_sync_20260517")).toBeTruthy();
    expect(screen.getAllByText(/定时同步/).length).toBeGreaterThan(0);
    expect(screen.getByText("抓取 1")).toBeTruthy();
    expect(screen.getByText("写入 1 / 更新 0 / 失败 0")).toBeTruthy();
    const latestJobFacts = screen.getByText("写入结果").closest("dl");
    expect(latestJobFacts).toBeTruthy();
    expect(latestJobFacts?.className ?? "").toContain("sm:grid-cols-3");
    expect(screen.getByText("任务标的").closest("dl")).toBe(latestJobFacts);
    expect(screen.getByText("写入结果").closest("div")?.className).toContain("bg-background");
    expect(screen.getAllByText("2026/5/17 17:01:00").length).toBeGreaterThan(0);
    expect(screen.getByText("定时任务")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "查看技术详情" }));
    expect(screen.getByRole("heading", { name: "字段与来源映射" })).toBeTruthy();
    expect(screen.getAllByText("close").length).toBeGreaterThan(0);
    expect(screen.getByText("收盘价")).toBeTruthy();
    expect(screen.getAllByText("数值").length).toBeGreaterThan(0);
    expect(screen.queryByText("decimal")).toBeNull();
    expect(screen.getByText("TuShare Pro / daily")).toBeTruthy();
    expect(screen.getAllByText("可用").length).toBeGreaterThan(0);
    expect(screen.queryByText("available")).toBeNull();

    expect(screen.queryByRole("heading", { name: "数据源管理" })).toBeNull();
    expect(screen.getByRole("heading", { name: "A 股数据初始化" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "数据质量问题" })).toBeNull();
  });

  it("数据项管理工作台支持搜索并切换当前数据项", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "搜索数据项" })).toBeTruthy();
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "财务" },
    });

    expect(screen.getByRole("heading", { name: "财务指标" })).toBeTruthy();
    expect(screen.getByText("当前显示 1 / 5 个数据项")).toBeTruthy();
    expect(screen.getAllByText("股票基本面").length).toBeGreaterThan(0);
    expect(screen.getByRole("combobox", { name: "财务指标数据源" }).textContent).toContain("选择数据源");
    expect(screen.getByText("尚未保存主数据源，请选择一个数据源后保存。")).toBeTruthy();
    expect(screen.getByText("先选择主数据源，再执行首次同步。")).toBeTruthy();
    expect(screen.getByText("当前数据项尚未配置主源，保存来源后会刷新可执行同步数据。")).toBeTruthy();
    expect(screen.getByText("请先配置主数据源")).toBeTruthy();
    expect(screen.getByText("保存主数据源后，系统会刷新关联同步数据和执行数据源。")).toBeTruthy();
    const emptyPrimarySourceState = screen
      .getByRole("heading", { name: "请先配置主数据源" })
      .closest('[data-slot="empty"]');
    expect(emptyPrimarySourceState).toBeTruthy();
    const primarySourceActions = within(emptyPrimarySourceState as HTMLElement).getByRole("group", {
      name: "主数据源恢复路径",
    });
    expect(
      within(primarySourceActions)
        .getByRole("link", { name: "选择主数据源" })
        .getAttribute("href"),
    ).toBe(`#data-source-financial_indicator`);
    expect(
      within(primarySourceActions)
        .getByRole("link", { name: "管理数据源" })
        .getAttribute("href"),
    ).toBe("/data/sources");
    expect(screen.queryByRole("button", { name: "A 股基础财务立即同步" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "价格成交量" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "同步任务编排" })).toBeNull();
    expect(screen.queryByRole("combobox", { name: "同步数据" })).toBeNull();
  });

  it("数据项已配置主源但没有可执行数据集时引导检查来源覆盖", async () => {
    apiMocks.fetchDataOverview.mockResolvedValue({
      ...dataOverview,
      dimensions: dataOverview.dimensions.map((category) =>
        category.code === "stock_fundamental"
          ? {
              ...category,
              items: category.items.map((item) =>
                item.code === "financial_indicator"
                  ? {
                      ...item,
                      status: "ready",
                      status_reason: "已配置主数据源，等待同步数据集映射。",
                      primary_provider_code: "tushare",
                      primary_provider_name: "TuShare Pro",
                      sources: item.sources.map((source) => ({
                        ...source,
                        configured: source.code === "tushare",
                        role: source.code === "tushare" ? "primary" : source.role,
                      })),
                    }
                  : item,
              ),
            }
          : category,
      ),
    });

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "搜索数据项" })).toBeTruthy();
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "财务" },
    });

    const emptyDatasetState = screen
      .getByRole("heading", { name: "暂无可执行同步数据" })
      .closest('[data-slot="empty"]');
    expect(emptyDatasetState).toBeTruthy();
    expect(screen.getByText("当前数据项还没有映射到可执行的数据集。")).toBeTruthy();
    expect(
      within(emptyDatasetState as HTMLElement)
        .getByRole("link", { name: "检查数据源覆盖" })
        .getAttribute("href"),
    ).toBe("#sources-financial_indicator");
    expect(
      within(emptyDatasetState as HTMLElement)
        .getByRole("link", { name: "管理数据源" })
        .getAttribute("href"),
    ).toBe("/data/sources");
  });

  it("股票投研数据项展示新分组并为 raw-only 数据显示原始抓取入口", async () => {
    apiMocks.fetchDataOverview.mockResolvedValue(stockResearchOverview);
    apiMocks.fetchDataItemRecords.mockResolvedValue({
      items: [
        {
          id: "record-1",
          data_item_code: "cn_macro_indicators",
          provider_code: "akshare",
          record_key: { indicator_code: "macro_china_pmi", period: "2026-04" },
          key_hash: "sha256:pmi-key",
          values: {
            tags: ["PMI", "月度"],
            trend: { direction: "扩张", sample_count: 1 },
            value: 50.4,
          },
          lineage: { provider_api: "macro_china_pmi" },
          source_hash: "sha256:pmi-source",
          observed_at: "2026-05-31T10:00:00Z",
          effective_at: "2026-04-30T00:00:00Z",
          known_at: "2026-05-10T00:00:00Z",
          ingested_at: "2026-05-31T10:00:00Z",
          created_at: "2026-05-31T10:00:00Z",
          updated_at: "2026-05-31T10:00:00Z",
        },
      ],
      total: 1,
      limit: 5,
      offset: 0,
    });
    apiMocks.fetchDataProviderCatalog.mockResolvedValue(stockResearchProviderCatalog);
    apiMocks.fetchDataProviders.mockResolvedValue([healthyProvider, healthyAkshareProvider]);

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "搜索数据项" })).toBeTruthy();
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "PMI" },
    });

    expect(screen.getByText("当前显示 1 / 6 个数据项")).toBeTruthy();
    expect(screen.getAllByRole("heading", { name: "中国宏观指标" }).length).toBeGreaterThan(0);
    expect(screen.getAllByText("宏观经济").length).toBeGreaterThan(0);
    expect(screen.getAllByText("原始抓取").length).toBeGreaterThan(0);
    expect(screen.getByText("原始抓取：保存上游返回和 lineage，等待 adapter/worker 标准化。")).toBeTruthy();
    expect(screen.getByRole("button", { name: "中国宏观指标创建原始抓取任务" })).toBeTruthy();
    await waitFor(() => {
      expect(apiMocks.fetchDataItemRecords).toHaveBeenCalledWith("access-token", "cn_macro_indicators", {
        limit: 5,
        providerCode: "akshare",
      });
    });
    expect(screen.getByRole("heading", { name: "标准化记录预览" })).toBeTruthy();
    expect(screen.getByText("macro_china_pmi")).toBeTruthy();
    expect(screen.getByText("50.4")).toBeTruthy();
    expect(screen.getByText("direction：扩张；sample_count：1")).toBeTruthy();
    expect(screen.getByText("PMI、月度")).toBeTruthy();
    expect(screen.getByText("生效")).toBeTruthy();
    expect(screen.getByText("市场已知")).toBeTruthy();
    expect(screen.getByText("系统入库")).toBeTruthy();
    expect(screen.queryByText(/"direction"/)).toBeNull();
    const recordPreview = screen.getByRole("heading", { name: "标准化记录预览" }).closest("section");
    const keyFacts = within(recordPreview as HTMLElement).getByText("indicator_code").closest("dl");
    expect(keyFacts?.className).toContain("gap-2");
    expect(within(recordPreview as HTMLElement).getByText("period").closest("dl")).toBe(keyFacts);
    expect(
      within(recordPreview as HTMLElement).getByText("indicator_code").closest("div")?.className,
    ).toContain("bg-background");

    fireEvent.click(screen.getByRole("button", { name: "中国宏观指标创建原始抓取任务" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          dataset: "cn_macro_indicators",
          execute_now: false,
          job_type: "raw_fetch",
          provider_code: "akshare",
        }),
      );
    });
  });

  it("raw-only 数据项未配置主数据源时仍展示不可变版本记录", async () => {
    apiMocks.fetchDataOverview.mockResolvedValue({
      ...stockResearchOverview,
      datasets: stockResearchOverview.datasets.map((dataset) =>
        dataset.code === "cn_macro_indicators"
          ? {
              ...dataset,
              primary_provider_code: null,
              primary_provider_name: null,
            }
          : dataset,
      ),
      dimensions: stockResearchOverview.dimensions.map((category) =>
        category.code === "macro_economy"
          ? {
              ...category,
              items: category.items.map((item) => ({
                ...item,
                primary_provider_code: null,
                primary_provider_name: null,
                sources: item.sources.map((source) => ({
                  ...source,
                  configured: false,
                  role: "recommended",
                })),
              })),
            }
          : category,
      ),
    });

    renderWithNotifications(
      <DataCenter
        accessToken="access-token"
        initialDatasetCode="cn_macro_indicators"
        workspace="items"
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "标准化记录预览" })).toBeTruthy();
    });

    expect(screen.getByRole("heading", { name: "请先配置主数据源" })).toBeTruthy();
    expect(
      await screen.findByRole("heading", { name: "暂无标准化记录" }),
    ).toBeTruthy();
    expect(apiMocks.fetchDataItemRecords).toHaveBeenCalledWith(
      "access-token",
      "cn_macro_indicators",
      {
        limit: 5,
        providerCode: undefined,
      },
    );
  });

  it("raw-only 数据项缺少标准化记录时引导查看同步任务和数据源", async () => {
    apiMocks.fetchDataOverview.mockResolvedValue(stockResearchOverview);
    apiMocks.fetchDataItemRecords.mockResolvedValue({
      items: [],
      total: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "搜索数据项" })).toBeTruthy();
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "PMI" },
    });

    await waitFor(() => {
      expect(apiMocks.fetchDataItemRecords).toHaveBeenCalledWith(
        "access-token",
        "cn_macro_indicators",
        {
          limit: 5,
          providerCode: "akshare",
        },
      );
    });

    const emptyRecordState = screen
      .getByRole("heading", { name: "暂无标准化记录" })
      .closest('[data-slot="empty"]');
    expect(emptyRecordState).toBeTruthy();
    expect(screen.getByText("完成原始抓取并等待 worker 标准化后，这里会展示最近记录。")).toBeTruthy();
    expect(
      within(emptyRecordState as HTMLElement)
        .getByRole("link", { name: "查看同步任务" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyRecordState as HTMLElement)
        .getByRole("link", { name: "检查数据源" })
        .getAttribute("href"),
    ).toBe("/data/sources");
  });

  it("raw-only 数据项加载标准化记录时使用加载状态而不是空态", async () => {
    apiMocks.fetchDataOverview.mockResolvedValue(stockResearchOverview);
    apiMocks.fetchDataItemRecords.mockImplementation(
      () => new Promise(() => {
        // 保持请求未完成，用于稳定验证加载中状态。
      }),
    );
    apiMocks.fetchDataProviderCatalog.mockResolvedValue(stockResearchProviderCatalog);
    apiMocks.fetchDataProviders.mockResolvedValue([healthyProvider, healthyAkshareProvider]);

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "搜索数据项" })).toBeTruthy();
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "PMI" },
    });

    const loadingText = await screen.findByText("系统正在读取最近落库的数据项记录。");
    expect(loadingText.closest('[data-slot="empty"]')).toBeNull();
  });

  it("数据项没有同步证据时引导执行同步并查看任务记录", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "搜索数据项" })).toBeTruthy();
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "证券主数据" },
    });

    expect(screen.getAllByRole("heading", { name: "证券主数据" }).length).toBeGreaterThan(0);
    const emptySyncState = screen
      .getByRole("heading", { name: "暂无同步证据" })
      .closest('[data-slot="empty"]');
    expect(emptySyncState).toBeTruthy();
    expect(screen.getByText("当前数据项还没有可追溯的同步任务记录。")).toBeTruthy();
    expect(
      within(emptySyncState as HTMLElement)
        .getByRole("link", { name: "执行同步" })
        .getAttribute("href"),
    ).toBe("#datasets-security_master");
    expect(
      within(emptySyncState as HTMLElement)
        .getByRole("link", { name: "查看同步任务" })
        .getAttribute("href"),
    ).toBe("/data/runs");
  });

  it("数据项管理支持通过初始数据项代码直接定位详情", async () => {
    renderWithNotifications(
      <DataCenter
        accessToken="access-token"
        initialItemCode="financial_indicator"
        workspace="items"
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "财务指标" })).toBeTruthy();
    });

    expect(screen.getByRole("combobox", { name: "财务指标数据源" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "价格成交量" })).toBeNull();
  });

  it("数据项管理支持通过初始数据集代码定位受影响数据项", async () => {
    renderWithNotifications(
      <DataCenter
        accessToken="access-token"
        initialDatasetCode="cn_a_finance_basic"
        workspace="items"
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "财务指标" })).toBeTruthy();
    });

    expect(screen.getByRole("combobox", { name: "财务指标数据源" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "请先配置主数据源" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "执行同步" }).getAttribute("href")).toBe(
      "#datasets-financial_indicator",
    );
    expect(screen.queryByRole("heading", { name: "价格成交量" })).toBeNull();
  });

  it("数据项管理工作台支持按重要级别筛选", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "更多筛选" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "更多筛选" }));
    openSelect("重要级别");
    fireEvent.click(screen.getByRole("option", { name: "重要" }));

    expect(screen.getByText("当前显示 1 / 5 个数据项")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "财务指标" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /财务指标/ })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "价格成交量" })).toBeNull();
    expect(screen.queryByRole("button", { name: /价格成交量/ })).toBeNull();
  });

  it("数据项管理工作台将质量问题融合为数据项筛选条件", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "更多筛选" })).toBeTruthy();
    });
    fireEvent.click(screen.getByRole("button", { name: "更多筛选" }));
    expect(screen.getByRole("combobox", { name: "问题类型" })).toBeTruthy();

    openSelect("质量状态");
    fireEvent.click(screen.getByRole("option", { name: "有质量问题" }));

    expect(screen.getByText("当前显示 1 / 5 个数据项")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "价格成交量" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /价格成交量/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /证券主数据/ })).toBeNull();
    expect(screen.getByText("先处理质量问题，再补跑关联同步数据。")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "质量问题线索" })).toBeTruthy();
    expect(screen.getByText("最近交易日日 K 尚未同步。")).toBeTruthy();
  });

  it("数据项管理工作台支持按质量问题类型筛选", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "更多筛选" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "更多筛选" }));
    openSelect("问题类型");
    fireEvent.click(screen.getByRole("option", { name: "数据滞后" }));

    expect(screen.getByText("当前显示 1 / 5 个数据项")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "价格成交量" })).toBeTruthy();
    expect(screen.getByText("推荐处置：补跑同步")).toBeTruthy();
    expect(screen.getByText("最近交易日日 K 尚未同步。")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /证券主数据/ })).toBeNull();
  });

  it("数据项管理工作台可以直接标记质量问题已处理", async () => {
    apiMocks.fetchDataQualityIssues
      .mockResolvedValueOnce([qualityIssue])
      .mockResolvedValueOnce([]);

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "标记已处理" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "标记已处理" }));

    await waitFor(() => {
      expect(apiMocks.resolveDataQualityIssue).toHaveBeenCalledWith("access-token", "issue-1");
      expect(apiMocks.fetchDataOverview).toHaveBeenCalledTimes(2);
      expect(apiMocks.fetchDataQualityIssues).toHaveBeenLastCalledWith("access-token", {
        statusFilter: "OPEN",
        limit: 20,
      });
    });
    expect(screen.getByText("暂无关联质量问题")).toBeTruthy();
    const emptyQualityState = screen
      .getByRole("heading", { name: "暂无关联质量问题" })
      .closest('[data-slot="empty"]');
    expect(emptyQualityState).toBeTruthy();
    const emptyQualityActions = within(emptyQualityState as HTMLElement).getByRole("group", {
      name: "质量问题复查路径",
    });
    expect(
      within(emptyQualityActions)
        .getByRole("link", { name: "检查同步证据" })
        .getAttribute("href"),
    ).toBe("#latest-job-price_volume");
    expect(
      within(emptyQualityActions)
        .getByRole("link", { name: "复查主数据源" })
        .getAttribute("href"),
    ).toBe("#data-source-price_volume");
    expect(screen.queryByText("最近交易日日 K 尚未同步。")).toBeNull();
    expect(sonnerMock.toast.success).toHaveBeenCalledWith("质量问题已标记为处理完成。", {
      duration: 5000,
    });
  });

  it("数据项管理工作台空搜索结果可以一键清空筛选", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "搜索数据项" })).toBeTruthy();
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "不存在的数据项" },
    });

    expect(screen.getByText("没有匹配的数据项")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "价格成交量" })).toBeNull();
    const emptySearchState = screen
      .getByRole("heading", { name: "没有匹配的数据项" })
      .closest('[data-slot="empty"]');
    expect(emptySearchState).toBeTruthy();
    expect(
      within(emptySearchState as HTMLElement)
        .getByRole("button", { name: "清空筛选" })
        .closest('[data-slot="empty-content"]'),
    ).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "清空筛选" }));

    expect((screen.getByRole("textbox", { name: "搜索数据项" }) as HTMLInputElement).value).toBe("");
    expect(screen.getByRole("heading", { name: "价格成交量" })).toBeTruthy();
  });

  it("数据项目录为空时引导检查数据源和同步任务", async () => {
    apiMocks.fetchDataOverview.mockResolvedValue({
      ...dataOverview,
      summary: {
        ...dataOverview.summary,
        data_dimension_count: 0,
        open_quality_issue_count: 0,
      },
      datasets: [],
      dimensions: [],
    });

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无可选数据项" })).toBeTruthy();
    });

    const emptySelectionState = screen
      .getByRole("heading", { name: "暂无可选数据项" })
      .closest('[data-slot="empty"]');
    expect(emptySelectionState).toBeTruthy();
    expect(
      within(emptySelectionState as HTMLElement)
        .getByRole("link", { name: "管理数据源" })
        .getAttribute("href"),
    ).toBe("/data/sources");
    expect(
      within(emptySelectionState as HTMLElement)
        .getByRole("link", { name: "查看同步任务" })
        .getAttribute("href"),
    ).toBe("/data/runs");
  });

  it("数据项摘要入口可以快速切换队列", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "未配置 1" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "未配置 1" }));

    expect(screen.getByText("当前显示 1 / 5 个数据项")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "财务指标" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "价格成交量" })).toBeNull();
  });

  it("数据项同步区只展示当前选择的同步数据", async () => {
    apiMocks.fetchDataOverview.mockResolvedValueOnce({
      ...dataOverview,
      dimensions: dataOverview.dimensions.map((category) =>
        category.code === "stock_market"
          ? {
              ...category,
              items: category.items.map((item) =>
                item.code === "price_volume"
                  ? {
                      ...item,
                      dataset_codes: ["cn_a_daily_bars", "cn_a_instruments"],
                      dataset_names: ["A 股日 K 数据", "A 股证券信息"],
                    }
                  : item,
              ),
            }
          : category,
      ),
    });

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: "同步数据" })).toBeTruthy();
    });

    expect(screen.getByRole("button", { name: "A 股日 K 数据提交 Pipeline" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /A 股证券信息/ })).toBeNull();

    openSelect("同步数据");
    fireEvent.click(screen.getByRole("option", { name: "A 股证券信息" }));

    expect(screen.queryByRole("button", { name: "A 股日 K 数据提交 Pipeline" })).toBeNull();
    expect(screen.getByRole("button", { name: "A 股证券信息立即同步" })).toBeTruthy();
  });

  it("可以在数据项管理工作台保存数据项使用的数据源", async () => {
    const overviewWithAkshareCandidate = {
      ...dataOverview,
      dimensions: dataOverview.dimensions.map((category) =>
        category.code === "stock_market"
          ? {
              ...category,
              items: category.items.map((item) =>
                item.code === "price_volume"
                  ? {
                      ...item,
                      provider_mappings: [
                        ...item.provider_mappings,
                        {
                          provider_code: "akshare",
                          provider_name: "AKShare",
                          provider_api: "stock_zh_a_hist",
                          status: "available",
                          field_map: {
                            symbol: "instrument_code",
                            date: "trade_date",
                            close: "close",
                          },
                          notes: "备用数据源映射。",
                        },
                      ],
                      sources: [
                        ...item.sources,
                        {
                          code: "akshare",
                          name: "AKShare",
                          role: "fallback",
                          configured: false,
                          health_status: "OK",
                        },
                      ],
                    }
                  : item,
              ),
            }
          : category,
      ),
    };
    const overviewWithAkshareSelected = {
      ...overviewWithAkshareCandidate,
      datasets: overviewWithAkshareCandidate.datasets.map((dataset) =>
        dataset.code === "cn_a_daily_bars"
          ? {
              ...dataset,
              primary_provider_code: "akshare",
              primary_provider_name: "AKShare",
              fallback_provider_codes: ["tushare"],
              fallback_provider_names: ["TuShare Pro"],
            }
          : dataset,
      ),
      dimensions: overviewWithAkshareCandidate.dimensions.map((category) =>
        category.code === "stock_market"
          ? {
              ...category,
              items: category.items.map((item) =>
                item.code === "price_volume"
                  ? {
                      ...item,
                      primary_provider_code: "akshare",
                      primary_provider_name: "AKShare",
                      fallback_provider_codes: ["tushare"],
                      fallback_provider_names: ["TuShare Pro"],
                      sources: item.sources.map((source) =>
                        source.code === "akshare"
                          ? { ...source, role: "primary", configured: true }
                          : { ...source, role: "fallback", configured: false },
                      ),
                    }
                  : item,
              ),
            }
          : category,
      ),
    };
    apiMocks.fetchDataOverview
      .mockResolvedValueOnce(overviewWithAkshareCandidate)
      .mockResolvedValueOnce(overviewWithAkshareSelected);

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: "价格成交量数据源" })).toBeTruthy();
    });

    openSelect("价格成交量数据源");
    fireEvent.click(await screen.findByRole("option", { name: "AKShare" }));

    await waitFor(() => {
      expect(apiMocks.saveDataDimensionSourceSelections).toHaveBeenCalledWith(
        "access-token",
        "price_volume",
        { provider_codes: ["akshare"] },
      );
    });
    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: "价格成交量数据源" }).textContent).toContain(
        "AKShare",
      );
      expect(screen.getByRole("combobox", { name: "A 股日 K 数据执行数据源" }).textContent).toContain(
        "AKShare",
      );
    });
  });

  it("数据源管理页面以工作台方式展示摘要、列表和当前数据源详情", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "数据源管理" })).toBeTruthy();
      expect(screen.getAllByTestId("data-workspace-card")).toHaveLength(1);
    });

    expect(screen.queryByRole("heading", { name: "数据源工作台" })).toBeNull();
    expect(screen.queryByText("在一个工作台内完成数据源状态查看、连接测试和配置维护；数据项使用哪个来源仍在数据项管理页选择。")).toBeNull();
    expect(screen.getByRole("heading", { name: "数据源指挥中心" })).toBeTruthy();
    expect(screen.getByText("先判断整体健康，再选择数据源处理配置、探活和接口证据。")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "数据源目录" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "数据源档案" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "影响与处置" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "能力矩阵" })).toBeNull();
    expect(screen.queryByText("治理状态")).toBeNull();
    expect(screen.getByText("接入覆盖")).toBeTruthy();
    expect(screen.getByText("当前可用")).toBeTruthy();
    expect(screen.getByText("待处置")).toBeTruthy();
    expect(screen.getByText("最近探活")).toBeTruthy();
    const runSummarySection = screen.getByRole("heading", { name: "数据源指挥中心" }).closest("section");
    expect(runSummarySection).toBeTruthy();
    expect(within(runSummarySection as HTMLElement).queryByText("2 个候选数据源")).toBeNull();
    expect(screen.getAllByText("TuShare Pro").length).toBeGreaterThan(0);
    expect(screen.getAllByText("AKShare").length).toBeGreaterThan(0);
    expect(screen.getAllByText("可用").length).toBeGreaterThan(0);
    expect(screen.queryByText("健康状态：可用")).toBeNull();
    expect(screen.queryByRole("heading", { name: "接入建议" })).toBeNull();
    expect(screen.getByRole("heading", { name: "连接配置" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "可用原始数据接口" })).toBeTruthy();
    expect(screen.getByText("仅展示当前已接入或可原始抓取的上游接口；展开接口查看类别、权限、频率和原始参数。")).toBeTruthy();
    expect(screen.getByText("stock_zh_a_hist")).toBeTruthy();
    expect(screen.getByText("stock_info_a_code_name")).toBeTruthy();
    expect(screen.queryByText("stock_us_hist")).toBeNull();
    expect(screen.getByRole("heading", { name: "探活证据" })).toBeTruthy();
    expect(screen.queryByText("先测试连接，系统会自动注册公开数据源。")).toBeNull();
    expect(screen.getByText("检查时间")).toBeTruthy();
    expect(screen.getByText("最近成功")).toBeTruthy();
    expect(screen.getByText("延迟")).toBeTruthy();
    expect(screen.getAllByText("2026/5/17 17:00:00").length).toBeGreaterThan(0);
    expect(screen.queryByText("数据源注册可用。")).toBeNull();
    expect(screen.getAllByText("未注册").length).toBeGreaterThan(0);
    expect(screen.queryByText("CN · token")).toBeNull();
    expect(screen.queryByText("GLOBAL · api_key")).toBeNull();
    expect(screen.queryByLabelText("TuShare Pro Token")).toBeNull();
    expect(screen.getByRole("heading", { name: "AKShare 数据源档案" })).toBeTruthy();
    expect(screen.getByText("无需填写 Token 或 SDK 包名，系统使用内置 AKShare 运行时。")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));
    expect(screen.getByRole("heading", { name: "TuShare Pro 数据源档案" })).toBeTruthy();
    expect(screen.queryByText("适合作为主数据源，优先用于稳定同步和覆盖优先的数据项。需要维护 Token 配置。")).toBeNull();
    expect(screen.queryByText("可作为数据项主源或备用源。")).toBeNull();
    expect(screen.getByLabelText("TuShare Pro Token")).toBeTruthy();
    expect(screen.queryByLabelText("TuShare Pro Python SDK 包名")).toBeNull();
    expect(screen.queryByLabelText("TuShare Pro 请求超时秒数")).toBeNull();
    expect(screen.queryByRole("button", { name: "保存连接配置" })).toBeNull();
    expect(screen.getByRole("button", { name: "保存配置" })).toBeTruthy();
    expect(screen.queryByText("健康状态：可用")).toBeNull();
    expect(screen.getByText("daily")).toBeTruthy();
    expect(screen.getByText("stock_basic")).toBeTruthy();
    expect(screen.queryByText("fund_nav")).toBeNull();
    expect(screen.getByText("数据源注册可用。")).toBeTruthy();
    expect(screen.getAllByText("2026/5/17 17:00:00").length).toBeGreaterThan(0);
    expect(screen.getAllByText("100 ms").length).toBeGreaterThan(0);
    expect(screen.getByText("最近失败")).toBeTruthy();
    expect(screen.queryByText("注册状态")).toBeNull();
    expect(screen.queryByText("探活 API")).toBeNull();
    expect(screen.queryByText("探活标的")).toBeNull();
    expect(screen.queryByText("样本数量")).toBeNull();
    expect(screen.queryByText("处置建议")).toBeNull();
    expect(screen.queryByText("CN · primary · token")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /管理 AKShare/ }));
    expect(screen.getByRole("heading", { name: "AKShare 数据源档案" })).toBeTruthy();
    expect(screen.getByText("无需填写 Token 或 SDK 包名，系统使用内置 AKShare 运行时。")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "依赖此数据源的数据项" })).toBeNull();
    expect(screen.queryByText("当前数据源被哪些数据项作为主源或备用源使用；调整主源请进入数据项管理。")).toBeNull();
    expect(screen.queryByText("作为备用源")).toBeNull();
    expect(screen.queryByRole("link", { name: "查看价格成交量" })).toBeNull();
    expect(screen.queryByRole("combobox", { name: "A 股日 K 数据主数据源" })).toBeNull();
    expect(screen.queryByLabelText("TuShare Pro Token")).toBeNull();
    expect(screen.queryByRole("button", { name: "保存来源策略" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "按需同步" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "数据质量问题" })).toBeNull();
  });

  it("数据源管理页面使用稳定的选择卡片尺寸和更清晰的选中态", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /管理 AKShare/ })).toBeTruthy();
      expect(screen.getByRole("button", { name: /管理 TuShare Pro/ })).toBeTruthy();
    });

    const akshareButton = screen.getByRole("button", { name: /管理 AKShare/ });
    const tushareButton = screen.getByRole("button", { name: /管理 TuShare Pro/ });

    expect(akshareButton.getAttribute("data-state")).toBe("selected");
    expect(tushareButton.getAttribute("data-state")).toBe("idle");
    expect(akshareButton.className).toContain("min-h-");
    expect(akshareButton.className).toContain("h-auto");
    expect(akshareButton.className).toContain("items-start");
    expect(akshareButton.className).toContain("whitespace-normal");
    expect(tushareButton.className).toContain("min-h-");
    expect(akshareButton.className).toContain("border");
    expect(tushareButton.className).toContain("border");
    expect(akshareButton.className).toContain("data-[state=selected]");

    fireEvent.click(tushareButton);

    expect(akshareButton.getAttribute("data-state")).toBe("idle");
    expect(tushareButton.getAttribute("data-state")).toBe("selected");
    expect(akshareButton.className).toContain("min-h-");
    expect(tushareButton.className).toContain("min-h-");
  });

  it("数据源详情以档案、配置、探活和全宽原始接口组织信息", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "连接配置" })).toBeTruthy();
      expect(screen.queryByRole("heading", { name: "支持的数据项" })).toBeNull();
      expect(screen.getByRole("heading", { name: "可用原始数据接口" })).toBeTruthy();
      expect(screen.getByRole("heading", { name: "探活证据" })).toBeTruthy();
    });

    const connectionHeading = screen.getByRole("heading", { name: "连接配置" });
    const rawApiHeading = screen.getByRole("heading", { name: "可用原始数据接口" });
    const healthHeading = screen.getByRole("heading", { name: "探活证据" });
    const sourceProfileHeading = screen.getByRole("heading", { name: "AKShare 数据源档案" });

    const sourceProfileCard = sourceProfileHeading.closest(".rounded-md");
    const sourceProfileFacts = within(sourceProfileCard as HTMLElement)
      .getByText("数据项覆盖")
      .closest("dl");
    expect(sourceProfileFacts?.className).toContain("gap-2");
    expect(within(sourceProfileCard as HTMLElement).getByText("配置方式").closest("dl")).toBe(
      sourceProfileFacts,
    );
    expect(
      within(sourceProfileCard as HTMLElement).getByText("数据项覆盖").closest("div")?.className,
    ).toContain("bg-background");
    expect(connectionHeading.compareDocumentPosition(healthHeading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(healthHeading.compareDocumentPosition(rawApiHeading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText("仅展示当前已接入或可原始抓取的上游接口；展开接口查看类别、权限、频率和原始参数。")).toBeTruthy();
    expect(screen.getByText("stock_zh_a_hist")).toBeTruthy();
    expect(screen.getByText("stock_info_a_code_name")).toBeTruthy();
    expect(screen.queryByText("stock_us_hist")).toBeNull();
    const rawApiSection = screen.getByRole("region", { name: "原始数据接口" });
    const rawApiListItems = within(rawApiSection).getAllByRole("listitem");
    expect(rawApiListItems).toHaveLength(2);
    const rawApiList = rawApiListItems[0].closest("ul");
    expect(rawApiList?.className).toContain("overflow-x-hidden");
    const stockHistDetails = within(rawApiSection).getByText("stock_zh_a_hist").closest("details");
    const stockHistSummary = within(rawApiSection).getByText("stock_zh_a_hist").closest("summary");
    expect(stockHistSummary?.className).toContain("min-w-0");
    expect(stockHistSummary?.className).toContain("overflow-hidden");
    expect(stockHistSummary?.className).not.toContain("minmax(320px");
    expect(stockHistDetails?.open).toBe(false);
    fireEvent.click(stockHistSummary as HTMLElement);
    expect(stockHistDetails?.open).toBe(true);
    expect(within(rawApiSection).queryByText("覆盖数据项")).toBeNull();
    expect(within(rawApiSection).queryByText("A 股日 K 数据")).toBeNull();
    expect(within(stockHistDetails as HTMLElement).getByText("接入状态")).toBeTruthy();
    const rawApiFacts = within(stockHistDetails as HTMLElement).getByText("接入状态").closest("dl");
    expect(rawApiFacts?.className).toContain("gap-2");
    expect(within(stockHistDetails as HTMLElement).getByText("输出字段").closest("dl")).toBe(
      rawApiFacts,
    );
    expect(
      within(stockHistDetails as HTMLElement).getByText("接入状态").closest("div")?.className,
    ).toContain("bg-background");
    expect(within(stockHistDetails as HTMLElement).getByText("市场")).toBeTruthy();
    expect(within(stockHistDetails as HTMLElement).getByText("类别")).toBeTruthy();
    expect(within(stockHistDetails as HTMLElement).getByText("权限")).toBeTruthy();
    expect(within(stockHistDetails as HTMLElement).getByText("执行方式")).toBeTruthy();
    expect(within(stockHistDetails as HTMLElement).getByText("更新频率")).toBeTruthy();
    expect(within(stockHistDetails as HTMLElement).getByText("输入参数")).toBeTruthy();
    expect(within(stockHistDetails as HTMLElement).getByText("输出字段")).toBeTruthy();
    expect(within(stockHistDetails as HTMLElement).getByText("symbol、period、start_date、end_date、adjust")).toBeTruthy();
    fireEvent.click(stockHistSummary as HTMLElement);
    expect(stockHistDetails?.open).toBe(false);
    expect(screen.queryByText("注册状态")).toBeNull();
    expect(screen.getByText("健康状态")).toBeTruthy();
    expect(screen.getByText("最近成功")).toBeTruthy();
    const healthSection = healthHeading.closest("section");
    const healthFacts = within(healthSection as HTMLElement).getByText("检查时间").closest("dl");
    expect(healthFacts?.className).toContain("gap-2");
    expect(within(healthSection as HTMLElement).getByText("失败类型").closest("dl")).toBe(
      healthFacts,
    );
    expect(
      within(healthSection as HTMLElement).getByText("检查时间").closest("div")?.className,
    ).toContain("bg-background");
    expect(screen.getByText("延迟")).toBeTruthy();
    expect(screen.getByText("状态说明")).toBeTruthy();
    expect(screen.getByText("失败类型")).toBeTruthy();
    expect(screen.queryByText("处置建议")).toBeNull();
    expect(screen.queryByText("字段")).toBeNull();
    expect(screen.queryByText("当前值")).toBeNull();
    expect(screen.getByText("最近失败")).toBeTruthy();
    expect(screen.queryByText("探活 API")).toBeNull();
    expect(screen.queryByText("探活标的")).toBeNull();
    expect(screen.queryByText("样本数量")).toBeNull();
  });

  it("数据源没有可用原始接口时引导配置同步数据和查看任务记录", async () => {
    apiMocks.fetchDataProviderCatalog.mockResolvedValue({
      ...providerCatalog,
      providers: providerCatalog.providers.map((provider) =>
        provider.code === "akshare"
          ? {
              ...provider,
              raw_apis: provider.raw_apis.map((rawApi) => ({
                ...rawApi,
                status: "planned",
              })),
            }
          : provider,
      ),
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无可用原始接口" })).toBeTruthy();
    });

    const emptyRawApiState = screen
      .getByRole("heading", { name: "暂无可用原始接口" })
      .closest('[data-slot="empty"]');
    expect(emptyRawApiState).toBeTruthy();
    expect(screen.getByText("当前数据源还没有已接入或可原始抓取的上游接口。")).toBeTruthy();
    expect(
      within(emptyRawApiState as HTMLElement)
        .getByRole("link", { name: "配置同步数据" })
        .getAttribute("href"),
    ).toBe("/data/items");
    expect(
      within(emptyRawApiState as HTMLElement)
        .getByRole("link", { name: "查看同步任务" })
        .getAttribute("href"),
    ).toBe("/data/runs");
  });

  it("数据源详情不再展示能力矩阵", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "数据源档案" })).toBeTruthy();
    });

    expect(screen.queryByRole("heading", { name: "能力矩阵" })).toBeNull();
    expect(screen.queryByText("stock_us_hist")).toBeNull();
    expect(screen.queryByText("排队任务")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));

    expect(screen.queryByText("fund_nav")).toBeNull();
    expect(screen.queryByRole("heading", { name: "能力矩阵" })).toBeNull();
  });

  it("数据源管理页面按分类展示候选数据源", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "公开数据源" })).toBeTruthy();
      expect(screen.getByRole("heading", { name: "需授权数据源" })).toBeTruthy();
    });

    expect(screen.getByText("0/1 可用")).toBeTruthy();
    expect(screen.getByText("1/1 可用")).toBeTruthy();
    expect(screen.getAllByText("公开来源").length).toBeGreaterThan(0);
    expect(screen.getAllByText("主要来源").length).toBeGreaterThan(0);
    expect(screen.getAllByText("TuShare Pro").length).toBeGreaterThan(0);
    expect(screen.getAllByText("AKShare").length).toBeGreaterThan(0);
  });

  it("数据源管理支持通过初始数据源代码直接定位档案", async () => {
    renderWithNotifications(
      <DataCenter
        accessToken="access-token"
        initialProviderCode="tushare"
        workspace="sources"
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "TuShare Pro 数据源档案" })).toBeTruthy();
    });

    expect(screen.getByLabelText("TuShare Pro Token")).toBeTruthy();
    expect(screen.getByRole("button", { name: /管理 TuShare Pro/ }).getAttribute("data-state")).toBe(
      "selected",
    );
  });

  it("数据源管理页面不展示候选目录外的历史注册数据源", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([
      healthyProvider,
      {
        ...healthyProvider,
        id: "provider-legacy",
        code: "legacy_public_source",
        name: "历史公开源",
        provider_type: "public",
        health: null,
      },
    ]);

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getAllByText("TuShare Pro").length).toBeGreaterThan(0);
      expect(screen.getAllByText("AKShare").length).toBeGreaterThan(0);
    });

    expect(screen.queryByText("历史公开源")).toBeNull();
  });

  it("可以在数据源管理页面保存数据源字段配置", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /管理 TuShare Pro/ })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));
    fireEvent.change(screen.getByLabelText("TuShare Pro Token"), {
      target: { value: "dynamic-token" },
    });
    expect(screen.queryByLabelText("TuShare Pro Python SDK 包名")).toBeNull();
    expect(screen.queryByLabelText("TuShare Pro 接口地址")).toBeNull();
    expect(screen.queryByLabelText("TuShare Pro 启用市场")).toBeNull();
    expect(screen.queryByLabelText("TuShare Pro 请求超时秒数")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "测试连接" }));

    await waitFor(() => {
      expect(apiMocks.testDataProviderConnection).toHaveBeenCalledWith("access-token", "tushare");
    });
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "tushare 连接测试完成：可用。数据源注册可用。延迟 100 ms。",
      { duration: 5000 },
    );
    expect(screen.queryByText("健康状态：可用")).toBeNull();
    expect(screen.getAllByText("2026/5/17 17:00:00").length).toBeGreaterThan(0);
    expect(screen.getAllByText("100 ms").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

    await waitFor(() => {
      expect(apiMocks.saveDataProviderConfig).toHaveBeenCalledWith("access-token", "tushare", {
        name: "TuShare Pro",
        provider_type: "primary",
        is_active: true,
        config: {
          api_token: "dynamic-token",
        },
      });
    });
    await waitFor(() => {
      expect((screen.getByLabelText("TuShare Pro Token") as HTMLInputElement).value).toBe("");
    });
    expect(screen.getByPlaceholderText("留空沿用已保存 Token")).toBeTruthy();
  });

  it("保存配置后展示服务端探活状态和处置建议", async () => {
    apiMocks.saveDataProviderConfig.mockResolvedValueOnce({
      ...healthyProvider,
      operational_status: "degraded",
      next_action: "请检查 TuShare Token、网络和上游服务状态后重新测试连接。",
      health: {
        ...healthyProvider.health,
        status: "DEGRADED",
        message: "TuShare 探活请求失败：network down",
        failure_reason: "TuShare 探活请求失败：network down",
        details: {
          failure_kind: "provider_probe_failed",
          suggested_action: "请检查 TuShare Token、网络和上游服务状态后重新测试连接。",
        },
      },
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /管理 TuShare Pro/ })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));
    fireEvent.change(screen.getByLabelText("TuShare Pro Token"), {
      target: { value: "dynamic-token" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

    await waitFor(() => {
      expect(sonnerMock.toast.info).toHaveBeenCalledWith(
        "TuShare Pro 配置已保存，探活状态：降级。请检查 TuShare Token、网络和上游服务状态后重新测试连接。",
        { duration: 5000 },
      );
    });
  });

  it("探活证据将失败类型翻译为可读处置线索", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([
      {
        ...healthyProvider,
        operational_status: "degraded",
        next_action: "请在数据源管理中保存 TuShare Pro Token 后重新测试连接。",
        health: {
          ...healthyProvider.health,
          status: "DEGRADED",
          message: "TuShare Token 未配置。",
          failure_reason: "TuShare Token 未配置。",
          details: {
            failure_kind: "missing_credentials",
            suggested_action: "请在数据源管理中保存 TuShare Pro Token 后重新测试连接。",
          },
        },
      },
    ]);

    renderWithNotifications(
      <DataCenter accessToken="access-token" initialProviderCode="tushare" workspace="sources" />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "探活证据" })).toBeTruthy();
    });

    expect(screen.getByText("失败类型")).toBeTruthy();
    expect(screen.getByText("凭证缺失")).toBeTruthy();
  });

  it("数据源管理页面不再展示依赖数据项区域", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "数据源档案" })).toBeTruthy();
    });

    expect(screen.queryByRole("combobox", { name: "A 股日 K 数据主数据源" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "依赖此数据源的数据项" })).toBeNull();
    expect(screen.queryByText("作为备用源")).toBeNull();
    expect(screen.queryByRole("link", { name: "查看价格成交量" })).toBeNull();
  });

  it("必填配置为空时阻止保存并提示字段", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([
      { ...healthyProvider, configured_secret_keys: [] },
    ]);

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /管理 TuShare Pro/ })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));
    fireEvent.change(screen.getByLabelText("TuShare Pro Token"), {
      target: { value: "" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

    expect(apiMocks.saveDataProviderConfig).not.toHaveBeenCalled();
    expect(screen.getByText("请填写 TuShare Pro Token。")).toBeTruthy();
    expect(sonnerMock.toast.error).toHaveBeenCalledWith("请先补全必填配置。", {
      duration: 5000,
    });
  });

  it("数据源已注册但未探活时不显示可用", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([{ ...healthyProvider, health: null }]);

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getAllByText("未测试").length).toBeGreaterThan(0);
      expect(screen.queryByText("健康状态：可用")).toBeNull();
    });
  });

  it("可以在数据项管理页面保存数据项使用的数据源", async () => {
    apiMocks.fetchDataOverview.mockResolvedValue({
      ...dataOverview,
      dimensions: dataOverview.dimensions.map((category) =>
        category.code === "stock_market"
          ? {
              ...category,
              items: category.items.map((item) =>
                item.code === "price_volume"
                  ? {
                      ...item,
                      provider_mappings: [
                        ...item.provider_mappings,
                        {
                          provider_code: "akshare",
                          provider_name: "AKShare",
                          provider_api: "stock_zh_a_hist",
                          status: "available",
                          field_map: {
                            symbol: "instrument_code",
                            date: "trade_date",
                            close: "close",
                          },
                          notes: "备用数据源映射。",
                        },
                      ],
                      sources: [
                        ...item.sources,
                        {
                          code: "akshare",
                          name: "AKShare",
                          role: "fallback",
                          configured: false,
                          health_status: null,
                        },
                      ],
                    }
                  : item,
              ),
            }
          : category,
      ),
    });

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: "价格成交量数据源" })).toBeTruthy();
    });

    openSelect("价格成交量数据源");
    fireEvent.click(await screen.findByRole("option", { name: "AKShare" }));

    await waitFor(() => {
      expect(apiMocks.saveDataDimensionSourceSelections).toHaveBeenCalledWith(
        "access-token",
        "price_volume",
        {
          provider_codes: ["akshare"],
        },
      );
      expect(apiMocks.fetchDataOverview).toHaveBeenLastCalledWith("access-token");
    });
  });

  it("数据项管理页面展示 A 股数据初始化和单项同步配置", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "A 股数据初始化" })).toBeTruthy();
    });

    expect(screen.getByRole("heading", { name: "数据项工作台" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "同步操作" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "同步任务记录" })).toBeNull();
    expect(screen.getAllByTestId("data-workspace-card")).toHaveLength(1);
    expect(screen.queryByRole("heading", { name: "数据源管理" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "数据质量问题" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "同步任务编排" })).toBeNull();
    expect(screen.getByText("数据源已就绪")).toBeTruthy();
    expect(screen.getByText(/数据源可用性检查/)).toBeTruthy();
    expect(screen.getAllByText(/A 股证券信息/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股交易日历/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股日 K/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股复权因子/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股基础财务/).length).toBeGreaterThan(0);

    fireEvent.change(screen.getByLabelText("初始化证券代码"), {
      target: { value: "600000.SH,000001.SZ" },
    });
    await pickDate("初始化开始日期", "2026-05-14");
    await pickDate("初始化结束日期", "2026-05-16");
    fireEvent.click(screen.getByRole("button", { name: "开始初始化" }));

    await waitFor(() => {
      expect(apiMocks.runAshareBootstrap).toHaveBeenCalledWith("access-token", {
        symbols: ["600000.SH", "000001.SZ"],
        start: "2026-05-14",
        end: "2026-05-16",
      });
    });
    expect(apiMocks.fetchDataJobs).toHaveBeenLastCalledWith("access-token", { limit: 20 });
    expect(sonnerMock.toast.success).toHaveBeenCalledWith("数据初始化完成：6 / 6 个步骤完成。", {
      duration: 5000,
    });
  });

  it("同步与运行记录页面展示全局任务记录", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "同步与运行记录" })).toBeTruthy();
    });

    expect(screen.getByRole("heading", { name: "运行工作台" })).toBeTruthy();
    expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    expect(screen.getAllByText("tushare · CN_A").length).toBeGreaterThan(0);
    expect(screen.getAllByText("定时同步").length).toBeGreaterThan(0);
    expect(screen.getByText("1 / 0 / 0")).toBeTruthy();
    expect(document.querySelector('select[name="run-filter-同步数据"]')).toBeTruthy();
    expect(document.querySelector('select[name="run-filter-数据源"]')).toBeTruthy();
    expect(document.querySelector('select[name="run-filter-任务状态"]')).toBeTruthy();
    expect(document.querySelector('select[name="run-filter-任务类型"]')).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "数据项工作台" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "数据源管理" })).toBeNull();
  });

  it("同步与运行记录页面加载运行工作台数据", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalledWith("access-token", {
        limit: 50,
        offset: 0,
      });
    });
  });

  it("排队数据任务展示统一执行状态并可通过 JobRun 取消", async () => {
    const execution = {
      id: "execution-data-1",
      job_type: "data_sync" as const,
      queue: "data",
      status: "queued" as const,
      progress: 0,
      current_step: null,
      attempt: 0,
      max_attempts: 1,
      error_code: null,
      error_message: null,
      domain_run_id: "job-queued",
      result: null,
      queued_at: "2026-05-17T11:00:00Z",
      started_at: null,
      heartbeat_at: null,
      finished_at: null,
      cancel_requested_at: null,
      created_at: "2026-05-17T11:00:00Z",
      updated_at: "2026-05-17T11:00:00Z",
      steps: [],
    };
    const queuedJob = {
      ...job,
      id: "job-queued",
      job_code: "manual_queued_cn_daily_bar_sync",
      status: "queued",
      started_at: null,
      finished_at: null,
      execution,
    };
    apiMocks.fetchDataJobWorkbench
      .mockResolvedValueOnce({
        items: [queuedJob],
        total: 1,
        summary: {
          running_count: 0,
          failed_count: 0,
          queued_count: 1,
          completed_count: 0,
          latest_success_at: null,
        },
        limit: 50,
        offset: 0,
      })
      .mockResolvedValueOnce({
        items: [
          {
            ...queuedJob,
            status: "cancelled",
            execution: {
              ...execution,
              status: "cancelled",
              finished_at: "2026-05-17T11:01:00Z",
              cancel_requested_at: "2026-05-17T11:01:00Z",
            },
          },
        ],
        total: 1,
        summary: {
          running_count: 0,
          failed_count: 0,
          queued_count: 0,
          completed_count: 0,
          latest_success_at: null,
        },
        limit: 50,
        offset: 0,
      });
    jobsApiMocks.cancelJobRun.mockResolvedValue({
      ...execution,
      status: "cancelled",
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    expect(await screen.findByText("执行 0% · 排队中")).toBeTruthy();
    expect(screen.getByText("执行状态")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "取消排队" }));

    await waitFor(() => {
      expect(jobsApiMocks.cancelJobRun).toHaveBeenCalledWith(
        "access-token",
        "execution-data-1",
      );
    });
    await waitFor(() => {
      expect(screen.getAllByText("已取消").length).toBeGreaterThan(0);
    });
  });

  it("同步与运行记录页面可以翻到下一页记录", async () => {
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [job],
      total: 75,
      summary: {
        running_count: 0,
        failed_count: 0,
        queued_count: 0,
        completed_count: 75,
        latest_success_at: "2026-05-17T09:01:00Z",
      },
      limit: 50,
      offset: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByText("当前显示 1 / 75 条任务")).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "下一页" }));

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenLastCalledWith("access-token", {
        limit: 50,
        offset: 50,
      });
    });
  });

  it("同步与运行记录页面展示运行摘要、处置队列和任务详情", async () => {
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [failedJob, { ...job, status: "queued", id: "job-queued" }, job],
      total: 3,
      summary: {
        running_count: 0,
        failed_count: 1,
        queued_count: 1,
        completed_count: 1,
        latest_success_at: "2026-05-17T09:01:00Z",
      },
      limit: 50,
      offset: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByText("待处置失败")).toBeTruthy();
    });

    expect(screen.getAllByText("运行中").length).toBeGreaterThan(0);
    expect(screen.getAllByText("排队中").length).toBeGreaterThan(0);
    expect(screen.getByText("最近成功")).toBeTruthy();
    expect(screen.getByText("处置队列")).toBeTruthy();
    expect(screen.getAllByText("上游接口返回空结果。").length).toBeGreaterThan(0);

    fireEvent.click(screen.getAllByRole("button", { name: /查看 A 股日 K 数据/ })[0]);

    const jobDetail = screen.getByRole("heading", { name: "任务详情" }).closest("section");
    expect(jobDetail).toBeTruthy();
    expect(screen.getByText("manual_failed_cn_daily_bar_sync")).toBeTruthy();
    const jobFacts = within(jobDetail as HTMLElement).getByText("同步数据").closest("dl");
    expect(jobFacts?.className).toContain("xl:grid-cols-3");
    expect(within(jobDetail as HTMLElement).getByText("同步数据").closest("div")?.className).toContain(
      "bg-background",
    );
    expect(within(jobDetail as HTMLElement).getByText("错误信息").closest("dl")).toBe(jobFacts);
    expect(screen.getByText("600000.SH")).toBeTruthy();
    expect(screen.getByText("交易日期")).toBeTruthy();
    expect(screen.getByText("2026-05-16")).toBeTruthy();
    expect(screen.getByText("来源接口")).toBeTruthy();
    expect(screen.getByText("tushare.daily")).toBeTruthy();
    expect(screen.queryByText(/"trade_date"/)).toBeNull();
  });

  it("处置队列为空但摘要有失败任务时可以切到失败筛选", async () => {
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [job],
      total: 75,
      summary: {
        running_count: 0,
        failed_count: 2,
        queued_count: 0,
        completed_count: 73,
        latest_success_at: "2026-05-17T09:01:00Z",
      },
      limit: 50,
      offset: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByText("当前范围内有 2 个失败任务，但不在当前页。")).toBeTruthy();
    });

    const emptyFailedPageState = screen
      .getByRole("heading", { name: "当前页没有失败任务" })
      .closest('[data-slot="empty"]');
    expect(emptyFailedPageState).toBeTruthy();
    expect(
      within(emptyFailedPageState as HTMLElement)
        .getByRole("link", { name: "查看运行记录" })
        .getAttribute("href"),
    ).toBe("#data-run-records");
    expect(
      within(emptyFailedPageState as HTMLElement)
        .getByRole("link", { name: "配置同步数据" })
        .getAttribute("href"),
    ).toBe("/data/items");

    fireEvent.click(
      within(emptyFailedPageState as HTMLElement).getByRole("button", { name: "查看失败任务" }),
    );

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenLastCalledWith("access-token", {
        limit: 50,
        offset: 0,
        statusFilter: "failed",
      });
    });
  });

  it("运行记录加载失败后可以在工作台内重新加载", async () => {
    apiMocks.fetchDataJobWorkbench
      .mockRejectedValueOnce(new Error("运行记录加载失败。"))
      .mockResolvedValueOnce({
        items: [job],
        total: 1,
        summary: {
          running_count: 0,
          failed_count: 0,
          queued_count: 0,
          completed_count: 1,
          latest_success_at: "2026-05-17T09:01:00Z",
        },
        limit: 50,
        offset: 0,
      });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByText("运行记录加载失败。")).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "重新加载运行记录" }));

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalledTimes(2);
      expect(screen.queryByText("运行记录加载失败。")).toBeNull();
    });
  });

  it("运行记录筛选会按条件刷新工作台", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalledWith("access-token", {
        limit: 50,
        offset: 0,
      });
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索任务" }), {
      target: { value: "空结果" },
    });
    fireEvent.click(screen.getByRole("button", { name: "查询" }));
    openSelect("任务状态");
    fireEvent.click(await screen.findByRole("option", { name: "失败" }));

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenLastCalledWith("access-token", {
        limit: 50,
        offset: 0,
        search: "空结果",
        statusFilter: "failed",
      });
    });
  });

  it("运行记录按同步数据筛选为空时提供该数据集的配置入口", async () => {
    apiMocks.fetchDataJobWorkbench
      .mockResolvedValueOnce({
        items: [job],
        total: 1,
        summary: {
          running_count: 0,
          failed_count: 0,
          queued_count: 0,
          completed_count: 1,
          latest_success_at: "2026-05-17T09:01:00Z",
        },
        limit: 50,
        offset: 0,
      })
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        summary: {
          running_count: 0,
          failed_count: 0,
          queued_count: 0,
          completed_count: 0,
          latest_success_at: null,
        },
        limit: 50,
        offset: 0,
      });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalledWith("access-token", {
        limit: 50,
        offset: 0,
      });
    });

    openSelect("同步数据");
    fireEvent.click(await screen.findByRole("option", { name: "A 股日 K 数据" }));

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenLastCalledWith(
        "access-token",
        expect.objectContaining({
          limit: 50,
          offset: 0,
          dataset: "cn_a_daily_bars",
        }),
      );
    });

    const emptyRunState = screen
      .getByRole("heading", { name: "没有符合筛选条件的同步记录" })
      .closest('[data-slot="empty"]');
    expect(emptyRunState).toBeTruthy();
    expect(
      within(emptyRunState as HTMLElement)
        .getByRole("link", { name: "配置这个同步数据" })
        .getAttribute("href"),
    ).toBe("/data/items?dataset=cn_a_daily_bars");
    expect(
      within(emptyRunState as HTMLElement)
        .getByRole("button", { name: "清空筛选" }),
    ).toBeTruthy();
  });

  it("运行记录搜索在提交后刷新工作台", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalledWith("access-token", {
        limit: 50,
        offset: 0,
      });
    });
    const callsBeforeSearch = apiMocks.fetchDataJobWorkbench.mock.calls.length;

    fireEvent.change(screen.getByRole("textbox", { name: "搜索任务" }), {
      target: { value: "空结果" },
    });

    expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalledTimes(callsBeforeSearch);

    fireEvent.click(screen.getByRole("button", { name: "查询" }));

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenLastCalledWith("access-token", {
        limit: 50,
        offset: 0,
        search: "空结果",
      });
    });
  });

  it("运行记录页面可以重试失败任务并刷新工作台", async () => {
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [failedJob],
      total: 1,
      summary: {
        running_count: 0,
        failed_count: 1,
        queued_count: 0,
        completed_count: 0,
        latest_success_at: null,
      },
      limit: 50,
      offset: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /查看 A 股日 K 数据/ })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: /查看 A 股日 K 数据/ }));
    fireEvent.click(screen.getByRole("button", { name: "重试 A 股日 K 数据" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith("access-token", {
        job_code: "retry_manual_failed_cn_daily_bar_sync",
        provider_code: "tushare",
        dataset: "cn_a_daily_bars",
        market: "CN_A",
        symbols: ["600000.SH"],
        job_type: "manual_sync",
        execute_now: false,
        params: { trade_date: "2026-05-16" },
      });
      expect(apiMocks.fetchDataJobs).toHaveBeenLastCalledWith("access-token", { limit: 20 });
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalled();
    });
  });

  it("数据源未就绪时禁用数据初始化", async () => {
    apiMocks.fetchAshareBootstrapStatus.mockResolvedValue({
      ...bootstrapStatus,
      provider_ready: false,
      tushare_token_configured: false,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("需要完成数据源配置")).toBeTruthy();
    });

    expect(screen.getByRole("button", { name: "开始初始化" }).hasAttribute("disabled")).toBe(
      true,
    );
  });

  it("加载期间展示 loading 状态", () => {
    apiMocks.fetchDataProviders.mockReturnValue(new Promise(() => undefined));
    apiMocks.fetchDataJobs.mockReturnValue(new Promise(() => undefined));
    apiMocks.fetchDataQualityIssues.mockReturnValue(new Promise(() => undefined));

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    expect(screen.getByText("正在加载数据...")).toBeTruthy();
  });

  it("可以提交 A 股日 K 数据产品 Pipeline 并刷新任务列表", async () => {
    apiMocks.fetchDataJobs
      .mockResolvedValueOnce([job])
      .mockResolvedValueOnce([
        {
          ...job,
          id: "job-2",
          job_code: "manual_cn_daily_bar_sync",
          status: "completed",
          records_fetched: 2,
          records_inserted: 1,
          records_updated: 1,
        },
      ]);

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    });

    fireEvent.change(screen.getByLabelText("A 股日 K 数据市场代码"), { target: { value: "CN_A" } });
    fireEvent.change(screen.getByLabelText("A 股日 K 数据证券代码"), {
      target: { value: "600000.SH,000001.SZ" },
    });
    await pickDate("A 股日 K 数据开始日期", "2026-05-15");
    await pickDate("A 股日 K 数据结束日期", "2026-05-16");
    expect(screen.getAllByText("TuShare Pro（主源 · 可用）").length).toBeGreaterThan(0);
    expect(
      screen.getAllByText("异步 Pipeline：依次保存 Raw、标准化分区、质量检查和可复现 Snapshot。")
        .length,
    ).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "A 股日 K 数据提交 Pipeline" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith("access-token", {
        job_code: "manual_cn_a_daily_bars_sync",
        provider_code: "tushare",
        dataset: "cn_a_daily_bars",
        market: "CN_A",
        symbols: ["600000.SH", "000001.SZ"],
        job_type: "manual_sync",
        execute_now: false,
        params: {
          start: "2026-05-15",
          end: "2026-05-16",
        },
      });
    });
    expect(apiMocks.fetchDataJobs).toHaveBeenLastCalledWith("access-token", { limit: 20 });
    expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "数据产品 Pipeline 已提交：可在运行记录或数据产品工作区跟踪。",
      { duration: 5000 },
    );
  });

  it("按所选数据项的数据源提交 AKShare 数据产品 Pipeline", async () => {
    const akshareProvider = {
      ...healthyProvider,
      id: "provider-akshare",
      code: "akshare",
      name: "AKShare",
      provider_type: "public",
      config: {},
      health: {
        ...healthyProvider.health,
        id: "health-akshare",
        provider_code: "akshare",
      },
    };
    apiMocks.fetchDataProviders.mockResolvedValue([healthyProvider, akshareProvider]);
    apiMocks.fetchDataOverview.mockResolvedValue({
      ...dataOverview,
      datasets: dataOverview.datasets.map((dataset) =>
        dataset.code === "cn_a_daily_bars"
          ? {
              ...dataset,
              primary_provider_code: "akshare",
              primary_provider_name: "AKShare",
              fallback_provider_codes: ["tushare"],
              fallback_provider_names: ["TuShare Pro"],
            }
          : dataset,
      ),
    });

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getAllByText("AKShare（主源 · 可用）").length).toBeGreaterThan(0);
    });
    openSelect("A 股日 K 数据执行方式");
    fireEvent.click(await screen.findByRole("option", { name: "数据产品 Pipeline" }));

    fireEvent.change(screen.getByLabelText("A 股日 K 数据市场代码"), { target: { value: "CN_A" } });
    fireEvent.change(screen.getByLabelText("A 股日 K 数据证券代码"), {
      target: { value: "600000.SH" },
    });
    await pickDate("A 股日 K 数据开始日期", "2026-05-15");
    await pickDate("A 股日 K 数据结束日期", "2026-05-16");
    fireEvent.click(screen.getByRole("button", { name: "A 股日 K 数据提交 Pipeline" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith("access-token", {
        job_code: "manual_cn_a_daily_bars_sync",
        provider_code: "akshare",
        dataset: "cn_a_daily_bars",
        market: "CN_A",
        symbols: ["600000.SH"],
        job_type: "manual_sync",
        execute_now: false,
        params: {
          start: "2026-05-15",
          end: "2026-05-16",
        },
      });
    });
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "数据产品 Pipeline 已提交：可在运行记录或数据产品工作区跟踪。",
      { duration: 5000 },
    );
  });

  it("可以选择并立即执行 A 股证券主数据同步", async () => {
    apiMocks.runDataJob.mockResolvedValue({
      ...job,
      id: "job-3",
      job_code: "manual_cn_a_instruments_sync",
      dataset: "cn_a_instruments",
      status: "completed",
      records_fetched: 2,
      records_inserted: 2,
      records_updated: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "证券主数据" },
    });
    expect(screen.getByRole("heading", { name: "证券主数据" })).toBeTruthy();
    expect(screen.getByText("保持当前来源配置并定期复查。")).toBeTruthy();
    expect(screen.queryByText("保持当前来源策略并定期复查。")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "A 股证券信息立即同步" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith("access-token", {
        job_code: "manual_cn_a_instruments_sync",
        provider_code: "tushare",
        dataset: "cn_a_instruments",
        market: "CN_A",
        symbols: [],
        job_type: "manual_sync",
        execute_now: true,
        params: {},
      });
    });
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "同步任务完成：读取 2 条，新增 2 条，更新 0 条。",
      { duration: 5000 },
    );
  });

  it("可以按 TuShare 数据集规则立即执行交易日历、复权因子、公司行动和基础财务同步", async () => {
    apiMocks.fetchDataProviderCatalog.mockResolvedValue({
      ...providerCatalog,
      datasets: [
        ...providerCatalog.datasets,
        {
          code: "cn_a_trade_calendar",
          name: "A 股交易日历",
          market: "CN_A",
          category: "基础资料",
          description: "沪深北交易日历。",
          recommended_providers: ["tushare"],
        },
        {
          code: "cn_a_adj_factors",
          name: "A 股复权因子",
          market: "CN_A",
          category: "行情",
          description: "A 股复权因子。",
          recommended_providers: ["tushare"],
        },
        {
          code: "cn_a_finance_basic",
          name: "A 股基础财务",
          market: "CN_A",
          category: "财务",
          description: "A 股基础财务指标。",
          recommended_providers: ["tushare"],
        },
        {
          code: "cn_a_corporate_actions",
          name: "A 股公司行动",
          market: "CN_A",
          category: "财务",
          description: "A 股分红、送股、转增和除权除息安排。",
          recommended_providers: ["tushare"],
        },
      ],
    });
    apiMocks.fetchDataOverview.mockResolvedValue({
      ...dataOverview,
      dimensions: dataOverview.dimensions.map((category) =>
        category.code === "stock_fundamental"
          ? {
              ...category,
              items: [
                ...category.items.map((item) =>
                  item.code === "financial_indicator"
                    ? {
                        ...item,
                        status: "ready",
                        status_reason: "同步数据已就绪。",
                        primary_provider_code: "tushare",
                        primary_provider_name: "TuShare Pro",
                        sources: item.sources.map((source) => ({
                          ...source,
                          role: "primary",
                          configured: source.code === "tushare",
                        })),
                      }
                    : item,
                ),
                {
                  ...category.items[0],
                  code: "dividend",
                  name: "分红送转",
                  description: "分红、送股、转增和除权除息安排。",
                  cadence: "事件触发",
                  status: "ready",
                  status_reason: "同步数据已就绪。",
                  dataset_codes: ["cn_a_corporate_actions"],
                  dataset_names: ["A 股公司行动"],
                  primary_provider_code: "tushare",
                  primary_provider_name: "TuShare Pro",
                  sources: category.items[0].sources.map((source) => ({
                    ...source,
                    role: "primary",
                    configured: source.code === "tushare",
                  })),
                },
              ],
            }
          : category,
      ),
      datasets: [
        ...dataOverview.datasets,
        {
          code: "cn_a_trade_calendar",
          name: "A 股交易日历",
          market: "CN_A",
          category: "基础资料",
          status: "ready",
          status_reason: "同步数据已就绪。",
          primary_provider_code: "tushare",
          primary_provider_name: "TuShare Pro",
          fallback_provider_codes: [],
          fallback_provider_names: [],
          latest_job: null,
          latest_success_at: null,
          latest_data_at: null,
          open_quality_issue_count: 0,
          worst_quality_severity: null,
          quality_issue_types: [],
        },
        {
          code: "cn_a_adj_factors",
          name: "A 股复权因子",
          market: "CN_A",
          category: "行情",
          status: "ready",
          status_reason: "同步数据已就绪。",
          primary_provider_code: "tushare",
          primary_provider_name: "TuShare Pro",
          fallback_provider_codes: [],
          fallback_provider_names: [],
          latest_job: null,
          latest_success_at: null,
          latest_data_at: null,
          open_quality_issue_count: 0,
          worst_quality_severity: null,
          quality_issue_types: [],
        },
        {
          code: "cn_a_finance_basic",
          name: "A 股基础财务",
          market: "CN_A",
          category: "财务",
          status: "ready",
          status_reason: "同步数据已就绪。",
          primary_provider_code: "tushare",
          primary_provider_name: "TuShare Pro",
          fallback_provider_codes: [],
          fallback_provider_names: [],
          latest_job: null,
          latest_success_at: null,
          latest_data_at: null,
          open_quality_issue_count: 0,
          worst_quality_severity: null,
          quality_issue_types: [],
        },
        {
          code: "cn_a_corporate_actions",
          name: "A 股公司行动",
          market: "CN_A",
          category: "财务",
          status: "ready",
          status_reason: "同步数据已就绪。",
          primary_provider_code: "tushare",
          primary_provider_name: "TuShare Pro",
          fallback_provider_codes: [],
          fallback_provider_names: [],
          latest_job: null,
          latest_success_at: null,
          latest_data_at: null,
          open_quality_issue_count: 0,
          worst_quality_severity: null,
          quality_issue_types: [],
        },
      ],
    });

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "交易日历" },
    });
    expect(screen.getByRole("heading", { name: "交易日历" })).toBeTruthy();
    await pickDate("A 股交易日历开始日期", "2026-05-15");
    await pickDate("A 股交易日历结束日期", "2026-05-16");
    fireEvent.click(screen.getByRole("button", { name: "A 股交易日历立即同步" }));
    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenLastCalledWith("access-token", {
        job_code: "manual_cn_a_trade_calendar_sync",
        provider_code: "tushare",
        dataset: "cn_a_trade_calendar",
        market: "CN_A",
        symbols: [],
        job_type: "manual_sync",
        execute_now: true,
        params: {
          start: "2026-05-15",
          end: "2026-05-16",
        },
      });
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "分红送转" },
    });
    expect(screen.getByRole("heading", { name: "分红送转" })).toBeTruthy();
    expect(screen.queryByLabelText("A 股公司行动开始日期")).toBeNull();
    expect(screen.queryByLabelText("A 股公司行动结束日期")).toBeNull();
    fireEvent.change(screen.getByLabelText("A 股公司行动证券代码"), {
      target: { value: "600000.SH" },
    });
    fireEvent.click(screen.getByRole("button", { name: "A 股公司行动立即同步" }));
    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenLastCalledWith("access-token", {
        job_code: "manual_cn_a_corporate_actions_sync",
        provider_code: "tushare",
        dataset: "cn_a_corporate_actions",
        market: "CN_A",
        symbols: ["600000.SH"],
        job_type: "manual_sync",
        execute_now: true,
        params: {},
      });
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "复权因子" },
    });
    expect(screen.getByRole("heading", { name: "复权因子" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("A 股复权因子证券代码"), {
      target: { value: "600000.SH" },
    });
    await pickDate("A 股复权因子开始日期", "2026-05-15");
    await pickDate("A 股复权因子结束日期", "2026-05-16");
    fireEvent.click(screen.getByRole("button", { name: "A 股复权因子立即同步" }));
    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenLastCalledWith("access-token", {
        job_code: "manual_cn_a_adj_factors_sync",
        provider_code: "tushare",
        dataset: "cn_a_adj_factors",
        market: "CN_A",
        symbols: ["600000.SH"],
        job_type: "manual_sync",
        execute_now: true,
        params: {
          start: "2026-05-15",
          end: "2026-05-16",
        },
      });
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索数据项" }), {
      target: { value: "财务指标" },
    });
    expect(screen.getByRole("heading", { name: "财务指标" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("A 股基础财务证券代码"), {
      target: { value: "600000.SH" },
    });
    fireEvent.click(screen.getByRole("button", { name: "A 股基础财务立即同步" }));
    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenLastCalledWith("access-token", {
        job_code: "manual_cn_a_finance_basic_sync",
        provider_code: "tushare",
        dataset: "cn_a_finance_basic",
        market: "CN_A",
        symbols: ["600000.SH"],
        job_type: "manual_sync",
        execute_now: true,
        params: {},
      });
      });
  });

  it("TuShare Pro 已保存 Token 时不回填明文并允许留空沿用", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([
      {
        ...healthyProvider,
        config: { timeout_seconds: 30 },
        configured_secret_keys: ["api_token"],
      },
    ]);

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /管理 TuShare Pro/ })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));

    expect((screen.getByLabelText("TuShare Pro Token") as HTMLInputElement).value).toBe("");
    expect(screen.getByText("已保存 Token，留空表示沿用。")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

    await waitFor(() => {
      expect(apiMocks.saveDataProviderConfig).toHaveBeenCalledWith("access-token", "tushare", {
        name: "TuShare Pro",
        provider_type: "primary",
        is_active: true,
        config: {
          api_token: "",
        },
      });
    });
    expect(sonnerMock.toast.error).not.toHaveBeenCalledWith("请先补全必填配置。", {
      duration: 5000,
    });
  });

  it("测试未注册 AKShare 后刷新健康状态显示", async () => {
    apiMocks.fetchDataProviders
      .mockResolvedValueOnce([healthyProvider])
      .mockResolvedValue([healthyProvider, healthyAkshareProvider]);
    apiMocks.testDataProviderConnection.mockResolvedValue(healthyAkshareProvider.health);

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /管理 AKShare/ })).toBeTruthy();
      expect(screen.getAllByText("未注册").length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getByRole("button", { name: "测试连接" }));

    await waitFor(() => {
      expect(apiMocks.testDataProviderConnection).toHaveBeenCalledWith("access-token", "akshare");
      expect(apiMocks.fetchDataProviders).toHaveBeenCalledTimes(2);
    });
    expect(screen.getAllByText("可用").length).toBeGreaterThan(0);
    expect(screen.getAllByText("stock_zh_a_hist").length).toBeGreaterThan(0);
    expect(screen.queryByText("000001")).toBeNull();
    expect(screen.queryByText("样本数量")).toBeNull();
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "akshare 连接测试完成：可用。AKShare 小数据探活成功，返回 1 条单标的日 K 记录。延迟 100 ms。",
      { duration: 5000 },
    );
  });

  it("数据源管理支持一键检查全部候选数据源", async () => {
    apiMocks.fetchDataProviders
      .mockResolvedValueOnce([healthyProvider])
      .mockResolvedValue([healthyProvider, healthyAkshareProvider]);

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "检查全部" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "检查全部" }));

    await waitFor(() => {
      expect(apiMocks.testAllDataProviderConnections).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchDataProviders).toHaveBeenCalledTimes(2);
    });
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "全部数据源检查完成：2 个可用，0 个需处理。",
      { duration: 5000 },
    );
  });

  it("同步与运行记录展示最近任务并支持重试失败任务", async () => {
    apiMocks.fetchDataJobs.mockResolvedValue([failedJob, job]);
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [failedJob, job],
      total: 2,
      summary: {
        running_count: 0,
        failed_count: 1,
        queued_count: 0,
        completed_count: 1,
        latest_success_at: "2026-05-17T09:01:00Z",
      },
      limit: 50,
      offset: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "运行工作台" })).toBeTruthy();
    });

    expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    expect(screen.getAllByText("失败").length).toBeGreaterThan(0);
    expect(screen.getAllByText("上游接口返回空结果。").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: "重试 A 股日 K 数据" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith("access-token", {
        job_code: "retry_manual_failed_cn_daily_bar_sync",
        provider_code: "tushare",
        dataset: "cn_a_daily_bars",
        market: "CN_A",
        symbols: ["600000.SH"],
        job_type: "manual_sync",
        execute_now: false,
        params: { trade_date: "2026-05-16" },
      });
      expect(apiMocks.fetchDataJobs).toHaveBeenLastCalledWith("access-token", { limit: 20 });
    });
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "失败任务已重新提交为数据产品 Pipeline，可在运行记录中继续跟踪。",
      { duration: 5000 },
    );
  });

  it("重试排队任务时提示等待 worker 执行", async () => {
    const plannedFailedJob = {
      ...failedJob,
      dataset: "cn_fund_nav",
      job_code: "manual_failed_cn_fund_nav_sync",
      status: "failed",
    };
    apiMocks.fetchDataJobs.mockResolvedValue([plannedFailedJob]);
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [plannedFailedJob],
      total: 1,
      summary: {
        running_count: 0,
        failed_count: 1,
        queued_count: 0,
        completed_count: 0,
        latest_success_at: null,
      },
      limit: 50,
      offset: 0,
    });
    apiMocks.runDataJob.mockResolvedValueOnce({
      ...plannedFailedJob,
      id: "job-queued-retry",
      status: "queued",
      records_fetched: 0,
      records_inserted: 0,
      records_updated: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "运行工作台" })).toBeTruthy();
    });

    expect(screen.getByRole("button", { name: "重试 国内基金净值" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重试 国内基金净值" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith("access-token", {
        job_code: "retry_manual_failed_cn_fund_nav_sync",
        provider_code: "tushare",
        dataset: "cn_fund_nav",
        market: "CN_A",
        symbols: ["600000.SH"],
        job_type: "manual_sync",
        execute_now: false,
        params: { trade_date: "2026-05-16" },
      });
    });
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "失败任务已重新提交：等待 worker 执行。",
      { duration: 5000 },
    );
  });

  it("数据源详情不再展示影响处置聚合区域", async () => {
    apiMocks.fetchDataOverview.mockResolvedValue({
      ...dataOverview,
      summary: {
        ...dataOverview.summary,
        ready_dataset_count: 0,
        degraded_dataset_count: 0,
        stale_dataset_count: 1,
      },
      datasets: dataOverview.datasets.map((dataset) =>
        dataset.code === "cn_a_daily_bars"
          ? {
              ...dataset,
              status: "stale",
              status_reason: "最近成功同步已超过 36 小时 SLA。",
              freshness_status: "stale",
              freshness_reason: "最近成功同步已超过 36 小时 SLA。",
              sla_hours: 36,
              stale_after_at: "2026-05-21T21:01:00Z",
              open_quality_issue_count: 0,
              worst_quality_severity: null,
              quality_issue_types: [],
            }
          : dataset,
      ),
    });
    apiMocks.fetchDataJobs.mockResolvedValue([failedJob, job]);

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "数据源档案" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));

    expect(screen.queryByRole("heading", { name: "影响与处置" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "SLA 治理" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "失败原因聚合" })).toBeNull();
    expect(screen.queryByText("过期数据项")).toBeNull();
    expect(screen.queryByText("阻断数据项")).toBeNull();
    expect(screen.queryByText("最近成功同步已超过 36 小时 SLA。")).toBeNull();
    expect(screen.queryByText("SLA：36 小时")).toBeNull();
    expect(screen.queryByRole("link", { name: "处理 A 股日 K 数据" })).toBeNull();
    expect(screen.queryByText("影响数据项：A 股日 K 数据")).toBeNull();
  });

  it("数据项管理通过质量状态筛选定位待处理问题", async () => {
    apiMocks.fetchDataQualityIssues.mockResolvedValue([qualityIssue, financeQualityIssue]);

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "更多筛选" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "更多筛选" }));
    openSelect("质量状态");
    fireEvent.click(screen.getByRole("option", { name: "有质量问题" }));

    expect(screen.getByText("当前显示 1 / 5 个数据项")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "价格成交量" })).toBeTruthy();
    expect(screen.getByText("最近交易日日 K 尚未同步。")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "数据质量问题" })).toBeNull();
  });

  it("各页面没有记录时展示对应真实空态", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([]);
    apiMocks.fetchDataJobs.mockResolvedValue([]);
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [],
      total: 0,
      summary: {
        running_count: 0,
        failed_count: 0,
        queued_count: 0,
        completed_count: 0,
        latest_success_at: null,
      },
      limit: 50,
      offset: 0,
    });
    apiMocks.fetchDataQualityIssues.mockResolvedValue([]);

    const { rerender } = renderWithNotifications(
      <DataCenter accessToken="access-token" workspace="sources" />,
    );

    await waitFor(() => {
      expect(screen.getAllByText("未注册").length).toBeGreaterThan(0);
      expect(screen.queryByText("健康状态：未注册")).toBeNull();
      expect(screen.getByText("检查时间")).toBeTruthy();
      expect(screen.getByText("最近成功")).toBeTruthy();
      expect(screen.getByText("延迟")).toBeTruthy();
      expect(screen.getAllByText("尚无记录").length).toBeGreaterThan(0);
      expect(screen.getAllByText("暂无记录").length).toBeGreaterThan(0);
    });

    rerender(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByText("暂无同步记录")).toBeTruthy();
      expect(screen.getByText("完成一次同步后，这里会展示真实运行记录。")).toBeTruthy();
    });
    const emptyAttentionState = screen
      .getByRole("heading", { name: "暂无待处置任务" })
      .closest('[data-slot="empty"]');
    expect(emptyAttentionState).toBeTruthy();
    expect(screen.getByText("当前筛选范围内没有失败、运行中或排队任务。")).toBeTruthy();
    expect(
      within(emptyAttentionState as HTMLElement)
        .getByRole("link", { name: "查看运行记录" })
        .getAttribute("href"),
    ).toBe("#data-run-records");
    expect(
      within(emptyAttentionState as HTMLElement)
        .getByRole("link", { name: "配置同步数据" })
        .getAttribute("href"),
    ).toBe("/data/items");
    const emptyRunState = screen
      .getByRole("heading", { name: "暂无同步记录" })
      .closest('[data-slot="empty"]');
    expect(emptyRunState).toBeTruthy();
    expect(
      within(emptyRunState as HTMLElement)
        .getByRole("link", { name: "配置同步数据" })
        .getAttribute("href"),
    ).toBe("/data/items");
    expect(
      within(emptyRunState as HTMLElement)
        .getByRole("link", { name: "检查数据源" })
        .getAttribute("href"),
    ).toBe("/data/sources");
    const emptyRunDetailState = screen
      .getByRole("heading", { name: "暂无可查看任务详情" })
      .closest('[data-slot="empty"]');
    expect(emptyRunDetailState).toBeTruthy();
    expect(
      within(emptyRunDetailState as HTMLElement)
        .getByRole("link", { name: "配置同步数据" })
        .getAttribute("href"),
    ).toBe("/data/items");
    expect(
      within(emptyRunDetailState as HTMLElement)
        .getByRole("link", { name: "检查数据源" })
        .getAttribute("href"),
    ).toBe("/data/sources");

    rerender(<DataCenter accessToken="access-token" workspace="items" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "数据项管理" })).toBeTruthy();
      expect(screen.getByText("暂无关联质量问题")).toBeTruthy();
    });
  });

  it("数据源目录为空时引导配置同步数据和查看任务记录", async () => {
    apiMocks.fetchDataProviderCatalog.mockResolvedValue({
      ...providerCatalog,
      providers: [],
    });
    apiMocks.fetchDataProviders.mockResolvedValue([]);

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无可管理数据源" })).toBeTruthy();
    });

    const emptySourceState = screen
      .getByRole("heading", { name: "暂无可管理数据源" })
      .closest('[data-slot="empty"]');
    expect(emptySourceState).toBeTruthy();
    expect(
      within(emptySourceState as HTMLElement).getByText(
        "暂无可管理数据源。先确认数据源目录是否随版本加载，再回到数据项配置主源；如果刚完成同步，查看同步任务确认是否生成上游证据。",
      ),
    ).toBeTruthy();
    expect(screen.queryByText("当前目录中没有可管理的数据源。")).toBeNull();
    expect(
      within(emptySourceState as HTMLElement)
        .getByRole("link", { name: "配置数据项主源" })
        .getAttribute("href"),
    ).toBe("/data/items");
    expect(
      within(emptySourceState as HTMLElement)
        .getByRole("link", { name: "查看同步任务" })
        .getAttribute("href"),
    ).toBe("/data/runs");
  });

  it("数据源 stale 时保留摘要并展示处置提示", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([staleProvider]);

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);

    await waitFor(() => {
      expect(screen.getAllByText("AKShare").length).toBeGreaterThan(0);
      expect(screen.getAllByText("过期").length).toBeGreaterThan(0);
      expect(screen.getAllByText("2026/5/17 16:00:00").length).toBeGreaterThan(0);
      expect(screen.getAllByText("2026/5/15 16:00:00").length).toBeGreaterThan(0);
      expect(screen.getAllByText("100 ms").length).toBeGreaterThan(0);
      expect(screen.queryByText("数据源需要关注，建议重新测试或切换备用源。")).toBeNull();
      expect(screen.getByText("最近一次同步超过 SLA。")).toBeTruthy();
    });
  });

  it("加载失败时展示错误状态", async () => {
    apiMocks.fetchDataProviders.mockRejectedValue(new Error("数据源加载失败。"));

    renderWithNotifications(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("数据源加载失败。")).toBeTruthy();
    });
  });
});
