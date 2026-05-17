import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchAshareBootstrapStatus: vi.fn(),
  fetchDataJobs: vi.fn(),
  fetchDataProviders: vi.fn(),
  fetchDataQualityIssues: vi.fn(),
  runAshareBootstrap: vi.fn(),
  runDataJob: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { DataCenter } from "./data-center";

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
      label: "Provider 检查",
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

describe("Data Center", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    apiMocks.fetchAshareBootstrapStatus.mockResolvedValue(bootstrapStatus);
    apiMocks.fetchDataProviders.mockResolvedValue([healthyProvider]);
    apiMocks.fetchDataJobs.mockResolvedValue([job]);
    apiMocks.fetchDataQualityIssues.mockResolvedValue([qualityIssue]);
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
  });

  it("展示数据源健康、任务和数据质量问题", async () => {
    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchDataProviders).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchAshareBootstrapStatus).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchDataJobs).toHaveBeenCalledWith("access-token", { limit: 20 });
      expect(apiMocks.fetchDataQualityIssues).toHaveBeenCalledWith("access-token", {
        statusFilter: "OPEN",
        limit: 20,
      });
    });

    expect(screen.getByRole("heading", { name: "数据中心" })).toBeTruthy();
    expect(screen.getByText("tushare")).toBeTruthy();
    expect(screen.getByText("cn_daily_bar_sync_20260517")).toBeTruthy();
    expect(screen.getByText("STALE_DATA")).toBeTruthy();
    expect(screen.getByText("最近交易日日 K 尚未同步。")).toBeTruthy();
  });

  it("展示 A 股启动引导、TuShare token 状态并可一键按顺序执行", async () => {
    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "A 股启动引导" })).toBeTruthy();
    });

    expect(screen.getByText("TUSHARE_TOKEN 已配置")).toBeTruthy();
    expect(screen.getByText(/Provider 检查/)).toBeTruthy();
    expect(screen.getAllByText(/A 股证券主数据/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股交易日历/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股日 K/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股复权因子/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/A 股基础财务/).length).toBeGreaterThan(0);

    fireEvent.change(screen.getByLabelText("引导证券代码"), {
      target: { value: "600000.SH,000001.SZ" },
    });
    fireEvent.change(screen.getByLabelText("引导开始日期"), {
      target: { value: "2026-05-14" },
    });
    fireEvent.change(screen.getByLabelText("引导结束日期"), {
      target: { value: "2026-05-16" },
    });
    fireEvent.click(screen.getByRole("button", { name: "一键启动数据" }));

    await waitFor(() => {
      expect(apiMocks.runAshareBootstrap).toHaveBeenCalledWith("access-token", {
        symbols: ["600000.SH", "000001.SZ"],
        start: "2026-05-14",
        end: "2026-05-16",
      });
    });
    expect(apiMocks.fetchDataJobs).toHaveBeenLastCalledWith("access-token", { limit: 20 });
    expect(screen.getByText("启动引导完成：6 / 6 个步骤完成。")).toBeTruthy();
  });

  it("TUSHARE_TOKEN 未配置时禁用一键启动", async () => {
    apiMocks.fetchAshareBootstrapStatus.mockResolvedValue({
      ...bootstrapStatus,
      provider_ready: false,
      tushare_token_configured: false,
    });

    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("TUSHARE_TOKEN 未配置")).toBeTruthy();
    });

    expect(screen.getByRole("button", { name: "一键启动数据" }).hasAttribute("disabled")).toBe(
      true,
    );
  });

  it("加载期间展示 loading 状态", () => {
    apiMocks.fetchDataProviders.mockReturnValue(new Promise(() => undefined));
    apiMocks.fetchDataJobs.mockReturnValue(new Promise(() => undefined));
    apiMocks.fetchDataQualityIssues.mockReturnValue(new Promise(() => undefined));

    render(<DataCenter accessToken="access-token" />);

    expect(screen.getByText("正在加载数据中心...")).toBeTruthy();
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
      expect(screen.getByText("cn_daily_bar_sync_20260517")).toBeTruthy();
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
    expect(screen.getByText("manual_cn_daily_bar_sync")).toBeTruthy();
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
      expect(screen.getByText("cn_daily_bar_sync_20260517")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("数据集"), {
      target: { value: "cn_a_instruments" },
    });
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
      expect(screen.getByText("尚未注册数据源。")).toBeTruthy();
      expect(screen.getByText("暂无数据任务。")).toBeTruthy();
      expect(screen.getByText("暂无开放的数据质量问题。")).toBeTruthy();
    });
  });

  it("数据源 stale 时展示过期原因和最近成功时间", async () => {
    apiMocks.fetchDataProviders.mockResolvedValue([staleProvider]);

    render(<DataCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("cninfo")).toBeTruthy();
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
