import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchAshareBootstrapStatus: vi.fn(),
  fetchDataProviderCatalog: vi.fn(),
  fetchDataJobs: vi.fn(),
  fetchDataProviders: vi.fn(),
  fetchDataQualityIssues: vi.fn(),
  fetchDataSourceSelections: vi.fn(),
  runAshareBootstrap: vi.fn(),
  runDataJob: vi.fn(),
  saveDataProviderConfig: vi.fn(),
  saveDataSourceSelections: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { DataCenter } from "./data-center";

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
}

const healthyProvider = {
  id: "provider-1",
  code: "tushare",
  name: "TuShare Pro",
  provider_type: "market_data",
  config: { markets: ["CN_A"] },
  is_active: true,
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
    details: { quota_remaining: 1000 },
  },
};

const staleProvider = {
  ...healthyProvider,
  id: "provider-2",
  code: "cninfo",
  name: "巨潮资讯",
  provider_type: "announcement",
  health: {
    ...healthyProvider.health,
    id: "health-2",
    provider_code: "cninfo",
    status: "STALE",
    checked_at: "2026-05-17T08:00:00Z",
    last_success_at: "2026-05-15T08:00:00Z",
    failure_reason: "最近一次同步超过 SLA。",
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
      label: "行情连接检查",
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
      region: "CN",
      homepage: "https://tushare.pro",
      auth_type: "token",
      description: "国内量化常用数据平台。",
      supported_datasets: ["cn_a_daily_bars", "cn_a_instruments"],
      config_schema: [
        {
          key: "api_token_env",
          label: "Token 环境变量",
          field_type: "env",
          required: true,
          secret: true,
          default: "TUSHARE_TOKEN",
          description: "保存环境变量名，不直接保存 token。",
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
      ],
      notes: null,
    },
    {
      code: "akshare",
      name: "AKShare",
      provider_type: "public",
      region: "CN",
      homepage: "https://akshare.akfamily.xyz",
      auth_type: "none",
      description: "公开财经数据接口库。",
      supported_datasets: ["cn_a_daily_bars", "cn_a_instruments"],
      config_schema: [],
      notes: "公开源接口可能随上游变化。",
    },
    {
      code: "alpha_vantage",
      name: "Alpha Vantage",
      provider_type: "global",
      region: "GLOBAL",
      homepage: "https://www.alphavantage.co",
      auth_type: "api_key",
      description: "国际股票、外汇和宏观数据 API。",
      supported_datasets: ["us_daily_bars", "global_fx_rates"],
      config_schema: [
        {
          key: "api_key_env",
          label: "API Key 环境变量",
          field_type: "env",
          required: true,
          secret: true,
          default: "ALPHA_VANTAGE_API_KEY",
          description: null,
        },
      ],
      notes: null,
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
      recommended_providers: ["alpha_vantage"],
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

describe("行情同步", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    apiMocks.fetchAshareBootstrapStatus.mockResolvedValue(bootstrapStatus);
    apiMocks.fetchDataProviderCatalog.mockResolvedValue(providerCatalog);
    apiMocks.fetchDataProviders.mockResolvedValue([healthyProvider]);
    apiMocks.fetchDataJobs.mockResolvedValue([job]);
    apiMocks.fetchDataQualityIssues.mockResolvedValue([qualityIssue]);
    apiMocks.fetchDataSourceSelections.mockResolvedValue(sourceSelections);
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
    apiMocks.saveDataProviderConfig.mockResolvedValue(healthyProvider);
    apiMocks.saveDataSourceSelections.mockResolvedValue({ items: sourceSelections });
  });

  it("展示行情连接、同步记录和质量提醒", async () => {
    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchDataProviders).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchDataProviderCatalog).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchDataSourceSelections).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchAshareBootstrapStatus).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchDataJobs).toHaveBeenCalledWith("access-token", { limit: 20 });
      expect(apiMocks.fetchDataQualityIssues).toHaveBeenCalledWith("access-token", {
        statusFilter: "OPEN",
        limit: 20,
      });
    });

    expect(screen.getByRole("heading", { name: "行情同步" })).toBeTruthy();
    expect(screen.getAllByText("TuShare Pro").length).toBeGreaterThan(0);
    expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    expect(screen.getByText("行情滞后")).toBeTruthy();
    expect(screen.getByText("最近交易日日 K 尚未同步。")).toBeTruthy();
  });

  it("展示数据源配置目录、字段配置和当前多源选择", async () => {
    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "数据源配置" })).toBeTruthy();
    });

    expect(screen.getAllByText("TuShare Pro").length).toBeGreaterThan(0);
    expect(screen.getAllByText("AKShare").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Alpha Vantage").length).toBeGreaterThan(0);
    expect(screen.getByText("当前来源：TuShare Pro、AKShare")).toBeTruthy();
    expect(screen.getByLabelText("TuShare Pro Token 环境变量")).toBeTruthy();
  });

  it("可以保存数据源字段配置和数据类型的多来源选择", async () => {
    apiMocks.fetchDataSourceSelections.mockResolvedValue([sourceSelections[0]]);

    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByLabelText("TuShare Pro Token 环境变量")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("TuShare Pro Token 环境变量"), {
      target: { value: "MY_TUSHARE_TOKEN" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存数据源配置" }));

    await waitFor(() => {
      expect(apiMocks.saveDataProviderConfig).toHaveBeenCalledWith("access-token", "tushare", {
        name: "TuShare Pro",
        provider_type: "primary",
        is_active: true,
        config: {
          api_token_env: "MY_TUSHARE_TOKEN",
          base_url: "https://api.tushare.pro",
        },
      });
    });

    fireEvent.click(screen.getByLabelText("AKShare"));
    fireEvent.click(screen.getByRole("button", { name: "保存数据源选择" }));

    await waitFor(() => {
      expect(apiMocks.saveDataSourceSelections).toHaveBeenCalledWith("access-token", {
        items: [
          {
            dataset: "cn_a_daily_bars",
            market: "CN_A",
            provider_code: "tushare",
            priority: 1,
            is_enabled: true,
            purpose: "primary",
            config: {},
            notes: null,
          },
          {
            dataset: "cn_a_daily_bars",
            market: "CN_A",
            provider_code: "akshare",
            priority: 2,
            is_enabled: true,
            purpose: "fallback",
            config: {},
            notes: null,
          },
        ],
      });
    });
  });

  it("展示 A 股初次同步并可一键按顺序执行", async () => {
    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "A 股初次同步" })).toBeTruthy();
    });

    expect(screen.getByText("行情连接已就绪")).toBeTruthy();
    expect(screen.getByText(/行情连接检查/)).toBeTruthy();
    expect(screen.getAllByText(/A 股证券信息/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股交易日历/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股日 K/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股复权因子/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股基础财务/).length).toBeGreaterThan(0);

    fireEvent.change(screen.getByLabelText("初次同步证券代码"), {
      target: { value: "600000.SH,000001.SZ" },
    });
    fireEvent.change(screen.getByLabelText("初次同步开始日期"), {
      target: { value: "2026-05-14" },
    });
    fireEvent.change(screen.getByLabelText("初次同步结束日期"), {
      target: { value: "2026-05-16" },
    });
    fireEvent.click(screen.getByRole("button", { name: "开始同步" }));

    await waitFor(() => {
      expect(apiMocks.runAshareBootstrap).toHaveBeenCalledWith("access-token", {
        symbols: ["600000.SH", "000001.SZ"],
        start: "2026-05-14",
        end: "2026-05-16",
      });
    });
    expect(apiMocks.fetchDataJobs).toHaveBeenLastCalledWith("access-token", { limit: 20 });
    expect(screen.getByText("初次同步完成：6 / 6 个步骤完成。")).toBeTruthy();
  });

  it("行情连接未就绪时禁用一键同步", async () => {
    apiMocks.fetchAshareBootstrapStatus.mockResolvedValue({
      ...bootstrapStatus,
      provider_ready: false,
      tushare_token_configured: false,
    });

    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("需要完成行情连接")).toBeTruthy();
    });

    expect(screen.getByRole("button", { name: "开始同步" }).hasAttribute("disabled")).toBe(
      true,
    );
  });

  it("加载期间展示 loading 状态", () => {
    apiMocks.fetchDataProviders.mockReturnValue(new Promise(() => undefined));
    apiMocks.fetchDataJobs.mockReturnValue(new Promise(() => undefined));
    apiMocks.fetchDataQualityIssues.mockReturnValue(new Promise(() => undefined));

    render(<DataCenter accessToken="access-token" />);

    expect(screen.getByText("正在加载行情同步...")).toBeTruthy();
  });

  it("可以立即执行 A 股日 K 同步并刷新任务列表", async () => {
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

    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    });

    fireEvent.change(screen.getByLabelText("市场代码"), { target: { value: "CN_A" } });
    fireEvent.change(screen.getByLabelText("证券代码"), {
      target: { value: "600000.SH,000001.SZ" },
    });
    fireEvent.change(screen.getByLabelText("开始日期"), { target: { value: "2026-05-15" } });
    fireEvent.change(screen.getByLabelText("结束日期"), { target: { value: "2026-05-16" } });
    fireEvent.click(screen.getByRole("button", { name: "立即同步" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith("access-token", {
        job_code: "manual_cn_a_daily_bars_sync",
        provider_code: "tushare",
        dataset: "cn_a_daily_bars",
        market: "CN_A",
        symbols: ["600000.SH", "000001.SZ"],
        job_type: "manual_sync",
        execute_now: true,
        params: {
          start: "2026-05-15",
          end: "2026-05-16",
        },
      });
    });
    expect(apiMocks.fetchDataJobs).toHaveBeenLastCalledWith("access-token", { limit: 20 });
    expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    expect(screen.getByText("同步已完成：抓取 2 条，写入 1 条，更新 1 条。")).toBeTruthy();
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

    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getAllByText("A 股日 K 数据").length).toBeGreaterThan(0);
    });

    openSelect("同步内容");
    fireEvent.click(await screen.findByRole("option", { name: "A 股证券信息" }));
    fireEvent.click(screen.getByRole("button", { name: "立即同步" }));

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
    expect(screen.getByText("同步已完成：抓取 2 条，写入 2 条，更新 0 条。")).toBeTruthy();
  });

  it("没有记录时展示真实空态", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([]);
    apiMocks.fetchDataJobs.mockResolvedValue([]);
    apiMocks.fetchDataQualityIssues.mockResolvedValue([]);

    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("尚未添加行情连接。")).toBeTruthy();
      expect(screen.getByText("暂无同步记录。")).toBeTruthy();
      expect(screen.getByText("暂无待处理的行情质量提醒。")).toBeTruthy();
    });
  });

  it("数据源 stale 时展示过期原因和最近成功时间", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([staleProvider]);

    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("巨潮资讯")).toBeTruthy();
      expect(screen.getByText("最近一次同步超过 SLA。")).toBeTruthy();
      expect(screen.getByText(/最近成功/)).toBeTruthy();
    });
  });

  it("加载失败时展示错误状态", async () => {
    apiMocks.fetchDataProviders.mockRejectedValue(new Error("数据源加载失败。"));

    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("数据源加载失败。")).toBeTruthy();
    });
  });
});
