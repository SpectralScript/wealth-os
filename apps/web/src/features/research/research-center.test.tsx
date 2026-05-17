import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchBacktests: vi.fn(),
  fetchInstrumentProfile: vi.fn(),
  fetchInstruments: vi.fn(),
  fetchMarketCalendar: vi.fn(),
  fetchMarketRules: vi.fn(),
  fetchMarketSessions: vi.fn(),
  fetchMarkets: vi.fn(),
  fetchNewsArticles: vi.fn(),
  fetchSignals: vi.fn(),
  fetchStrategies: vi.fn(),
  fetchStrategyRuns: vi.fn(),
  fetchWatchlists: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { ResearchCenter } from "./research-center";

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
}

function expectUnifiedWorkspaceFrame() {
  const workspaceCard = screen.getByTestId("research-workspace-card");

  expect(screen.getAllByTestId("research-workspace-card")).toHaveLength(1);
  expect(workspaceCard.contains(screen.getByRole("heading", { name: "研究上下文" }))).toBe(true);
  expect(workspaceCard.contains(screen.getByLabelText("标的代码"))).toBe(true);
}

const market = {
  id: "market-cn",
  code: "CN",
  name: "中国 A 股",
  currency: "CNY",
  timezone: "Asia/Shanghai",
  exchanges: [{ id: "exchange-sse", code: "SSE", name: "上海证券交易所" }],
};

const instrument = {
  id: "instrument-1",
  symbol: "600000.SS",
  name: "浦发银行",
  instrument_type: "stock",
  lot_size: 100,
  tick_size: "0.01",
  listing_status: "listed",
  market,
  exchange: market.exchanges[0],
};

const profile = {
  instrument,
  daily_bars: [
    {
      id: "bar-1",
      market: "CN",
      symbol: "600000.SS",
      trade_date: "2026-05-15",
      open: "10.00",
      high: "10.20",
      low: "9.90",
      close: "10.10",
      volume: 1200000,
      amount: "12100000",
    },
  ],
  data_freshness: {
    latest_trade_date: "2026-05-15",
    latest_provider_code: "tushare",
    expected_latest_trade_date: "2026-05-15",
    status: "fresh",
    open_quality_issue_count: 0,
    worst_quality_severity: null,
    quality_issue_types: [],
  },
};

const strategy = {
  id: "strategy-1",
  code: "simple_momentum",
  name: "简单动量",
  description: "观察趋势延续。",
  is_active: true,
  created_at: "2026-05-17T09:00:00Z",
  current_version: {
    id: "version-1",
    strategy_id: "strategy-1",
    version: "v1",
    parameters: { lookback: 20, threshold: 0.03 },
    description: "默认参数。",
    is_active: true,
    created_at: "2026-05-17T09:00:00Z",
  },
};

const signal = {
  id: "signal-1",
  strategy_version_id: "version-1",
  strategy_run_id: "run-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  market: "CN",
  symbol: "600000.SS",
  signal_date: "2026-05-15",
  signal_type: "strategy_signal",
  direction: "buy",
  confidence: "0.72",
  status: "active",
  reason: "突破近 20 日高点。",
  expires_at: null,
  details: {},
  created_at: "2026-05-15T15:00:00Z",
};

const article = {
  id: "article-1",
  title: "浦发银行发布经营公告",
  summary: "资产质量保持稳定。",
  published_at: "2026-05-15T08:00:00Z",
  canonical_url: null,
  content_hash: "hash-1",
  event_type: "announcement",
  importance: 7,
  source: {
    id: "source-1",
    code: "cninfo",
    name: "巨潮资讯",
    source_type: "announcement",
  },
  source_document: {
    id: "doc-1",
    external_id: "doc-1",
    title: "公告原文",
    published_at: "2026-05-15T08:00:00Z",
    canonical_url: null,
    content_hash: "doc-hash",
    document_url: null,
  },
  instrument_links: [{ market: "CN", symbol: "600000.SS" }],
};

const strategyRun = {
  id: "run-1",
  strategy_version_id: "version-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  run_type: "daily_signal",
  status: "completed",
  universe: { symbols: ["600000.SS"] },
  start_date: "2026-05-15",
  end_date: "2026-05-15",
  started_at: "2026-05-15T15:00:00Z",
  finished_at: "2026-05-15T15:01:00Z",
  message: "生成 1 条信号。",
  created_at: "2026-05-15T15:00:00Z",
};

const backtest = {
  id: "backtest-1",
  strategy_version_id: "version-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  name: "简单动量 CN 回测",
  status: "completed",
  market: "CN",
  universe: { symbols: ["600000.SS"] },
  start_date: "2026-01-01",
  end_date: "2026-05-15",
  initial_cash: "100000",
  cash: "110000",
  holdings: {},
  parameters: { lookback: 20 },
  fee_model: {},
  slippage_model: {},
  rule_snapshot: {},
  started_at: "2026-05-15T15:00:00Z",
  finished_at: "2026-05-15T15:01:00Z",
  message: null,
  created_at: "2026-05-15T15:00:00Z",
  report: {
    id: "report-1",
    backtest_run_id: "backtest-1",
    metrics: {
      final_equity: "110000",
      total_return: "0.10",
      max_drawdown: "0.05",
      trade_count: 8,
    },
    summary: "收益稳定。",
    created_at: "2026-05-15T15:01:00Z",
  },
};

describe("研究中心", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    apiMocks.fetchMarkets.mockResolvedValue([market]);
    apiMocks.fetchMarketCalendar.mockResolvedValue([
      { id: "calendar-1", trade_date: "2026-05-15", is_open: true, note: null },
    ]);
    apiMocks.fetchMarketRules.mockResolvedValue([
      {
        id: "rule-1",
        rule_code: "lot_size",
        effective_from: "2026-01-01",
        effective_to: null,
        rules: { lot_size: 100 },
        exchange: market.exchanges[0],
      },
    ]);
    apiMocks.fetchMarketSessions.mockResolvedValue([
      { id: "session-1", name: "morning", start_time: "09:30", end_time: "11:30", order: 1 },
    ]);
    apiMocks.fetchInstruments.mockResolvedValue({
      items: [instrument],
      total: 1,
      limit: 8,
      offset: 0,
      has_next: false,
    });
    apiMocks.fetchInstrumentProfile.mockResolvedValue(profile);
    apiMocks.fetchWatchlists.mockResolvedValue([
      {
        id: "watchlist-1",
        name: "核心观察",
        description: "优先跟踪。",
        items: [
          {
            id: "watchlist-item-1",
            market: "CN",
            symbol: "600000.SS",
            note: "银行样本。",
            priority: 8,
            target_price: "11.00",
            stop_loss_price: "9.20",
            created_at: "2026-05-15T00:00:00Z",
            updated_at: "2026-05-15T00:00:00Z",
          },
        ],
        created_at: "2026-05-15T00:00:00Z",
        updated_at: "2026-05-15T00:00:00Z",
      },
    ]);
    apiMocks.fetchNewsArticles.mockResolvedValue([article]);
    apiMocks.fetchStrategies.mockResolvedValue([strategy]);
    apiMocks.fetchSignals.mockResolvedValue([signal]);
    apiMocks.fetchStrategyRuns.mockResolvedValue([strategyRun]);
    apiMocks.fetchBacktests.mockResolvedValue([backtest]);
  });

  it("默认展示研究概览，并一次性加载研究快照", async () => {
    render(<ResearchCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchMarkets).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchInstruments).toHaveBeenCalledWith("access-token", {
        limit: 8,
        offset: 0,
        sort: "market",
      });
      expect(apiMocks.fetchStrategies).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchSignals).toHaveBeenCalledWith("access-token", {
        status: "active",
        limit: 8,
      });
      expect(apiMocks.fetchBacktests).toHaveBeenCalledWith("access-token", { limit: 5 });
    });

    expect(screen.getByRole("heading", { name: "研究中心" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "研究概览" })).toBeTruthy();
    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("活跃信号").length).toBeGreaterThan(0);
    expect(screen.getByText("简单动量 CN 回测")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "证券工作区" })).toBeNull();
  });

  it("市场规则工作区只展示市场、交易时段、交易日历和规则", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="market-rules" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "市场规则" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getByText("中国 A 股")).toBeTruthy();
    expect(await screen.findByText("09:30-11:30")).toBeTruthy();
    expect(screen.getByText("2026-05-15")).toBeTruthy();
    expect(screen.getByText("lot_size")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "标的画像" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "研究概览" })).toBeNull();
  });

  it("标的管理工作区只承载标的画像、候选标的和观察清单", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="instrument-pool" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "标的管理" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("600000.SS").length).toBeGreaterThan(0);
    expect(screen.getAllByText("浦发银行").length).toBeGreaterThan(0);
    expect(await screen.findAllByText("数据正常：2026-05-15")).toHaveLength(2);
    expect(screen.getByText("核心观察")).toBeTruthy();
    expect(screen.queryByText("浦发银行发布经营公告")).toBeNull();
    expect(screen.queryByText("突破近 20 日高点。")).toBeNull();

    fireEvent.change(screen.getByLabelText("标的代码"), { target: { value: "000001.SZ" } });
    fireEvent.click(screen.getByRole("button", { name: "定位标的" }));

    await waitFor(() => {
      expect(apiMocks.fetchInstrumentProfile).toHaveBeenLastCalledWith(
        "access-token",
        "CN",
        "000001.SZ",
      );
    });
  });

  it("事件监测工作区集中展示新闻公告和关联标的，不混入信号操作", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="event-radar" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "事件监测" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("浦发银行发布经营公告").length).toBeGreaterThan(0);
    expect(screen.getByText("资产质量保持稳定。")).toBeTruthy();
    expect(screen.getByText("CN / 600000.SS")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "生成订单草稿" })).toBeNull();
  });

  it("信号管理集中展示可行动信号，并保留进入交易的动作", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="signal-desk" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "信号管理" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getByText("突破近 20 日高点。")).toBeTruthy();
    expect(screen.getAllByText("买入").length).toBeGreaterThan(0);
    expect(screen.getByText("72.00%")).toBeTruthy();
    expect(screen.getByRole("link", { name: "生成订单草稿" }).getAttribute("href")).toBe(
      "/trading?tab=orders&source_type=signal&source_id=signal-1",
    );
    expect(screen.queryByText("浦发银行发布经营公告")).toBeNull();
  });

  it("策略验证工作区集中展示策略版本、运行和最近回测，不混入信号队列", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "策略验证" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("simple_momentum").length).toBeGreaterThan(0);
    expect(screen.getByText("版本 v1")).toBeTruthy();
    expect(screen.getByText("生成 1 条信号。")).toBeTruthy();
    expect(screen.getByText("总收益率 10.00%")).toBeTruthy();
    expect(screen.queryByText("突破近 20 日高点。")).toBeNull();

    openSelect("策略");
    fireEvent.click(await screen.findByRole("option", { name: "simple_momentum · 简单动量" }));

    await waitFor(() => {
      expect(apiMocks.fetchSignals).toHaveBeenLastCalledWith("access-token", {
        market: "CN",
        symbol: "600000.SS",
        strategyCode: "simple_momentum",
        limit: 5,
      });
    });
  });

  it("未登录时展示登录提示，不拉取研究数据", () => {
    render(<ResearchCenter accessToken={null} />);

    expect(screen.getByText("请先登录后查看研究中心。")).toBeTruthy();
    expect(apiMocks.fetchMarkets).not.toHaveBeenCalled();
  });
});
