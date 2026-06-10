import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
  details: {
    suggested_limit_price: "10.50",
    suggested_quantity: "1000",
  },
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
    code: "akshare",
    name: "AKShare",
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

describe("研究", () => {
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

    expect(screen.getByRole("heading", { name: "研究" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "研究概览" })).toBeTruthy();
    expectUnifiedWorkspaceFrame();
    expect(screen.getByRole("heading", { name: "研究动作" })).toBeTruthy();
    expect(screen.getByRole("link", { name: /有策略信号等待研究确认/ }).getAttribute("href")).toBe(
      "/research/signal-desk?signal_id=signal-1",
    );
    expect(screen.getByRole("link", { name: /有高重要性事件需要评估/ }).getAttribute("href")).toBe(
      "/research/event-radar",
    );
    expect(screen.getAllByText("活跃信号").length).toBeGreaterThan(0);
    expect(screen.getByText("简单动量 CN 回测")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "证券页面" })).toBeNull();
  });

  it("研究概览缺少线索和验证时给出恢复研究流程的下一步", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);
    apiMocks.fetchSignals.mockResolvedValue([]);
    apiMocks.fetchBacktests.mockResolvedValue([]);

    render(<ResearchCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无待处理研究线索" })).toBeTruthy();
    });

    const emptyClueState = screen
      .getByRole("heading", { name: "暂无待处理研究线索" })
      .closest('[data-slot="empty"]');
    expect(emptyClueState).toBeTruthy();
    expect(
      within(emptyClueState as HTMLElement).getByText(
        "暂无待处理研究线索。先同步公告新闻并检查信号台，再决定是否补充观察标的或生成交易意图。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyClueState as HTMLElement)
        .getByRole("link", { name: "同步事件数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyClueState as HTMLElement)
        .getByRole("link", { name: "查看信号台" })
        .getAttribute("href"),
    ).toBe("/research/signal-desk");

    const emptyValidationState = screen
      .getByRole("heading", { name: "暂无回测记录" })
      .closest('[data-slot="empty"]');
    expect(emptyValidationState).toBeTruthy();
    expect(
      within(emptyValidationState as HTMLElement).getByText(
        "暂无回测记录。先补齐行情、市场规则和策略参数，再回到策略验证确认收益、回撤和交易次数。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyValidationState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(emptyValidationState as HTMLElement)
        .getByRole("link", { name: "配置研究数据" })
        .getAttribute("href"),
    ).toBe("/data/items");
    expect(screen.queryByText("暂无待处理研究线索。")).toBeNull();
    expect(screen.queryByText("暂无回测记录。")).toBeNull();
  });

  it("研究概览已有标的但没有策略时提示先配置研究策略", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);
    apiMocks.fetchSignals.mockResolvedValue([]);
    apiMocks.fetchStrategies.mockResolvedValue([]);
    apiMocks.fetchStrategyRuns.mockResolvedValue([]);
    apiMocks.fetchBacktests.mockResolvedValue([]);

    render(<ResearchCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("link", { name: /尚未配置研究策略/ })).toBeTruthy();
    });

    expect(
      screen.getByText(
        "已有候选标的但缺少可验证策略，先配置策略版本，再运行回测生成可复查的信号依据。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: /尚未配置研究策略/ }).getAttribute("href")).toBe(
      "/research/strategy-validation",
    );
    expect(screen.queryByRole("heading", { name: "暂无研究待办" })).toBeNull();
  });

  it("研究概览没有市场规则时提示先补齐基础口径", async () => {
    apiMocks.fetchMarkets.mockResolvedValue([]);
    apiMocks.fetchNewsArticles.mockResolvedValue([]);
    apiMocks.fetchSignals.mockResolvedValue([]);

    render(<ResearchCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("link", { name: /尚未配置市场规则/ })).toBeTruthy();
    });

    expect(
      screen.getByText(
        "缺少市场、交易日历和交易规则口径，先补齐基础规则，再确认回测区间和信号是否可交易。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: /尚未配置市场规则/ }).getAttribute("href")).toBe(
      "/research/market-rules",
    );
  });

  it("市场规则页面只展示市场、交易时段、交易日历和规则", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="market-rules" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "市场规则" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(await screen.findByText("中国 A 股")).toBeTruthy();
    expect(await screen.findByText("09:30-11:30")).toBeTruthy();
    expect(screen.getByText("2026-05-15")).toBeTruthy();
    expect(screen.getAllByText("每手股数").length).toBeGreaterThan(0);
    expect(screen.getByText("每手股数: 100")).toBeTruthy();
    expect(screen.queryByText("lot_size")).toBeNull();
    expect(screen.queryByRole("heading", { name: "标的画像" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "研究概览" })).toBeNull();
  });

  it("市场规则页面为空时引导补齐市场基础数据", async () => {
    apiMocks.fetchMarkets.mockResolvedValue([]);
    apiMocks.fetchMarketCalendar.mockResolvedValue([]);
    apiMocks.fetchMarketRules.mockResolvedValue([]);
    apiMocks.fetchMarketSessions.mockResolvedValue([]);
    apiMocks.fetchInstruments.mockResolvedValue({
      items: [],
      total: 0,
      limit: 8,
      offset: 0,
      has_next: false,
    });

    render(<ResearchCenter accessToken="access-token" workspace="market-rules" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "尚未配置市场" })).toBeTruthy();
    });

    const marketState = screen
      .getByRole("heading", { name: "尚未配置市场" })
      .closest('[data-slot="empty"]');
    expect(marketState).toBeTruthy();
    expect(
      within(marketState as HTMLElement).getByText(
        "尚未配置市场。先同步市场、交易所、币种和时区，否则研究筛选、回测区间和下单日历会缺少共同口径。",
      ),
    ).toBeTruthy();
    expect(
      within(marketState as HTMLElement)
        .getByRole("link", { name: "同步市场基础数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(marketState as HTMLElement)
        .getByRole("link", { name: "查看数据项" })
        .getAttribute("href"),
    ).toBe("/data/items");

    const scheduleState = screen
      .getByRole("heading", { name: "暂无交易日程" })
      .closest('[data-slot="empty"]');
    expect(scheduleState).toBeTruthy();
    expect(
      within(scheduleState as HTMLElement).getByText(
        "暂无交易日程记录。先同步交易时段和交易日历，再检查候选标的是否能按有效交易日生成信号。",
      ),
    ).toBeTruthy();
    expect(
      within(scheduleState as HTMLElement)
        .getByRole("link", { name: "同步交易日历" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(scheduleState as HTMLElement)
        .getByRole("link", { name: "查看标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");

    const ruleState = screen
      .getByRole("heading", { name: "暂无生效市场规则" })
      .closest('[data-slot="empty"]');
    expect(ruleState).toBeTruthy();
    expect(
      within(ruleState as HTMLElement).getByText(
        "暂无生效市场规则。先补齐涨跌停、交易单位和价格步长等规则，再回到策略验证确认回测口径。",
      ),
    ).toBeTruthy();
    expect(
      within(ruleState as HTMLElement)
        .getByRole("link", { name: "同步规则数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(ruleState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");

    expect(screen.queryByText("暂无数据")).toBeNull();
  });

  it("标的管理页面只承载标的画像、候选标的和观察清单", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="instrument-pool" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "标的管理" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("600000.SS").length).toBeGreaterThan(0);
    expect(screen.getAllByText("浦发银行").length).toBeGreaterThan(0);
    expect(await screen.findAllByText("数据正常：2026-05-15")).toHaveLength(2);
    expect(screen.getByText("上市")).toBeTruthy();
    expect(screen.queryByText("listed")).toBeNull();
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

  it("标的画像缺少日 K 时使用统一空态提示", async () => {
    apiMocks.fetchInstrumentProfile.mockResolvedValue({
      ...profile,
      daily_bars: [],
    });

    render(<ResearchCenter accessToken="access-token" workspace="instrument-pool" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无日 K 数据" })).toBeTruthy();
    });

    expect(
      screen.getByText(
        "暂无日 K 数据。先同步行情数据，确认复权、停牌和成交量完整后，再回到标的画像判断近期趋势。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "同步行情数据" }).getAttribute("href")).toBe(
      "/data/runs",
    );
    expect(screen.getByRole("link", { name: "查看数据项" }).getAttribute("href")).toBe(
      "/data/items",
    );
  });

  it("标的范围为空时引导同步证券主数据并回到候选标的", async () => {
    apiMocks.fetchInstruments.mockResolvedValue({
      items: [],
      total: 0,
      limit: 8,
      offset: 0,
      has_next: false,
    });
    apiMocks.fetchWatchlists.mockResolvedValue([]);

    render(<ResearchCenter accessToken="access-token" workspace="instrument-pool" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无候选标的" })).toBeTruthy();
    });

    const waitingProfileState = screen
      .getByRole("heading", { name: "等待选择" })
      .closest('[data-slot="empty"]');
    expect(waitingProfileState).toBeTruthy();
    expect(
      screen.getByText(
        "尚未选择研究标的。先输入市场和代码定位标的；如果候选池为空，先同步证券主数据。",
      ),
    ).toBeTruthy();
    expect(
      within(waitingProfileState as HTMLElement)
        .getByRole("link", { name: "定位标的" })
        .getAttribute("href"),
    ).toBe("#research-symbol");
    expect(
      within(waitingProfileState as HTMLElement)
        .getByRole("link", { name: "查看候选标的" })
        .getAttribute("href"),
    ).toBe("#research-candidate-instruments");
    expect(
      within(waitingProfileState as HTMLElement)
        .getByRole("link", { name: "同步证券主数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");

    const emptyCandidateState = screen
      .getByRole("heading", { name: "暂无候选标的" })
      .closest('[data-slot="empty"]');
    expect(emptyCandidateState).toBeTruthy();
    expect(
      screen.getByText(
        "暂无候选标的。先同步证券主数据形成研究池，再回到标的范围筛选适合低频跟踪的证券。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyCandidateState as HTMLElement)
        .getByRole("link", { name: "同步证券主数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyCandidateState as HTMLElement)
        .getByRole("link", { name: "查看数据项" })
        .getAttribute("href"),
    ).toBe("/data/items");

    const emptyWatchlistState = screen
      .getByRole("heading", { name: "暂无观察清单" })
      .closest('[data-slot="empty"]');
    expect(emptyWatchlistState).toBeTruthy();
    expect(
      screen.getByText(
        "暂无观察清单。先从候选标的挑选需要跟踪的证券，再补充目标价、止损和研究备注，形成可复查的低频观察池。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyWatchlistState as HTMLElement)
        .getByRole("link", { name: "查看候选标的" })
        .getAttribute("href"),
    ).toBe("#research-candidate-instruments");
    expect(
      within(emptyWatchlistState as HTMLElement)
        .getByRole("link", { name: "查看数据项" })
        .getAttribute("href"),
    ).toBe("/data/items");
  });

  it("事件监测页面集中展示新闻公告和关联标的，不混入信号操作", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="event-radar" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "事件监测" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("浦发银行发布经营公告").length).toBeGreaterThan(0);
    expect(screen.getByText("资产质量保持稳定。")).toBeTruthy();
    expect(screen.getAllByText("公告事件").length).toBeGreaterThan(0);
    expect(screen.queryByText(/announcement/)).toBeNull();
    expect(screen.getByText("CN / 600000.SS")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "生成交易意图" })).toBeNull();
  });

  it("事件监测为空时提示同步事件数据", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);

    render(<ResearchCenter accessToken="access-token" workspace="event-radar" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无事件线索" })).toBeTruthy();
    });

    const emptyEventState = screen
      .getByRole("heading", { name: "暂无事件线索" })
      .closest('[data-slot="empty"]');
    expect(emptyEventState).toBeTruthy();
    expect(
      within(emptyEventState as HTMLElement).getByText(
        "暂无事件线索。先同步公告和新闻，再把高重要性事件关联到观察标的，避免研究只看价格不看催化。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyEventState as HTMLElement)
        .getByRole("link", { name: "同步事件数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyEventState as HTMLElement)
        .getByRole("link", { name: "管理标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");
    const emptyImpactState = screen
      .getByRole("heading", { name: "暂无事件影响范围" })
      .closest('[data-slot="empty"]');
    expect(emptyImpactState).toBeTruthy();
    expect(
      within(emptyImpactState as HTMLElement).getByText(
        "暂无事件影响范围记录。先确认事件是否关联到候选标的，再回到标的管理维护观察池。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyImpactState as HTMLElement)
        .getByRole("link", { name: "同步事件数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyImpactState as HTMLElement)
        .getByRole("link", { name: "管理标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");
  });

  it("信号管理集中展示可行动信号，并保留进入交易的动作", async () => {
    render(
      <ResearchCenter
        accessToken="access-token"
        initialSignalId="signal-1"
        workspace="signal-desk"
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "信号管理" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getByText("突破近 20 日高点。")).toBeTruthy();
    expect(screen.getByText("当前待确认")).toBeTruthy();
    expect(screen.getAllByText("买入").length).toBeGreaterThan(0);
    expect(screen.getByText("72.00%")).toBeTruthy();
    expect(screen.getByText("参数完整：买入 600000.SS · 1,000 股 · 限价 10.50")).toBeTruthy();
    const draftHref = screen.getByRole("link", { name: "生成交易意图" }).getAttribute("href");
    expect(draftHref).toContain("/trading/plans?");
    expect(draftHref).toContain("source_type=signal");
    expect(draftHref).toContain("source_id=signal-1");
    expect(draftHref).toContain("market=CN");
    expect(draftHref).toContain("symbol=600000.SS");
    expect(draftHref).toContain("side=buy");
    expect(draftHref).toContain("quantity=1000");
    expect(draftHref).toContain("limit_price=10.50");
    expect(screen.queryByText("浦发银行发布经营公告")).toBeNull();
  });

  it("信号深链指向非默认标的时仍展示并标记目标信号", async () => {
    const targetSignal = {
      ...signal,
      id: "signal-target",
      symbol: "000001.SZ",
      reason: "交易总览带来的信号需要确认。",
      details: {
        suggested_limit_price: "16.20",
        suggested_quantity: "500",
      },
    };
    const defaultSignal = {
      ...signal,
      id: "signal-default",
      reason: "默认标的信号。",
    };
    apiMocks.fetchSignals.mockImplementation((_accessToken: string, params?: { symbol?: string }) =>
      Promise.resolve(params?.symbol ? [defaultSignal] : [targetSignal, defaultSignal]),
    );

    render(
      <ResearchCenter
        accessToken="access-token"
        initialSignalId="signal-target"
        workspace="signal-desk"
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "信号管理" })).toBeTruthy();
    });

    expect(screen.getByText("交易总览带来的信号需要确认。")).toBeTruthy();
    expect(screen.getAllByText("000001.SZ").length).toBeGreaterThan(0);
    expect(screen.getByText("当前待确认")).toBeTruthy();
    expect(screen.getByText("参数完整：买入 000001.SZ · 500 股 · 限价 16.20")).toBeTruthy();
  });

  it("信号深链目标不在初始快照时按 ID 取回目标信号", async () => {
    const targetSignal = {
      ...signal,
      id: "signal-target",
      symbol: "000001.SZ",
      reason: "分页外的交易信号需要确认。",
      details: {
        suggested_limit_price: "16.20",
        suggested_quantity: "500",
      },
    };
    const defaultSignal = {
      ...signal,
      id: "signal-default",
      reason: "默认活跃信号。",
    };
    apiMocks.fetchSignals.mockImplementation(
      (_accessToken: string, params?: { id?: string; symbol?: string }) => {
        if (params?.id === "signal-target") {
          return Promise.resolve([targetSignal]);
        }
        if (params?.symbol) {
          return Promise.resolve([defaultSignal]);
        }
        return Promise.resolve([defaultSignal]);
      },
    );

    render(
      <ResearchCenter
        accessToken="access-token"
        initialSignalId="signal-target"
        workspace="signal-desk"
      />,
    );

    await waitFor(() => {
      expect(apiMocks.fetchSignals).toHaveBeenCalledWith("access-token", {
        id: "signal-target",
        limit: 1,
      });
    });

    expect(await screen.findByText("分页外的交易信号需要确认。")).toBeTruthy();
    expect(screen.getByText("当前待确认")).toBeTruthy();
    expect(screen.getByText("参数完整：买入 000001.SZ · 500 股 · 限价 16.20")).toBeTruthy();
  });

  it("信号管理为空时提示回到策略验证补充信号依据", async () => {
    apiMocks.fetchSignals.mockResolvedValue([]);

    render(<ResearchCenter accessToken="access-token" workspace="signal-desk" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无信号触发依据" })).toBeTruthy();
    });

    const emptySignalQueueState = screen
      .getByRole("heading", { name: "暂无待处理策略信号" })
      .closest('[data-slot="empty"]');
    expect(emptySignalQueueState).toBeTruthy();
    expect(
      within(emptySignalQueueState as HTMLElement).getByText(
        "暂无待处理策略信号。先回到策略验证确认最近运行与回测结果，再决定是否生成交易意图。",
      ),
    ).toBeTruthy();
    const signalQueueActions = within(emptySignalQueueState as HTMLElement).getByRole("group", {
      name: "待处理策略信号恢复路径",
    });
    expect(
      within(signalQueueActions)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(signalQueueActions)
        .getByRole("link", { name: "管理标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");

    const emptySignalEvidenceState = screen
      .getByRole("heading", { name: "暂无信号触发依据" })
      .closest('[data-slot="empty"]');
    expect(emptySignalEvidenceState).toBeTruthy();
    expect(
      within(emptySignalEvidenceState as HTMLElement).getByText(
        "暂无信号触发依据。先补齐策略运行、行情窗口和候选标的，确保每个信号都有可复查的触发原因。",
      ),
    ).toBeTruthy();
    expect(
      within(emptySignalEvidenceState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(emptySignalEvidenceState as HTMLElement)
        .getByRole("link", { name: "管理标的范围" })
        .getAttribute("href"),
    ).toBe("/research/instrument-pool");
  });

  it("信号缺少建议数量或限价时提示补充交易参数", async () => {
    apiMocks.fetchSignals.mockResolvedValue([
      {
        ...signal,
        details: {},
      },
    ]);

    render(<ResearchCenter accessToken="access-token" workspace="signal-desk" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "信号管理" })).toBeTruthy();
    });

    await waitFor(() => {
      expect(screen.getByText("缺少数量和限价")).toBeTruthy();
    });
    expect(screen.queryByRole("link", { name: "生成交易意图" })).toBeNull();
    const draftHref = screen.getByRole("link", { name: "补充交易参数" }).getAttribute("href");
    expect(draftHref).toContain("/trading/plans?");
    expect(draftHref).toContain("source_type=signal");
    expect(draftHref).toContain("source_id=signal-1");
    expect(draftHref).toContain("market=CN");
    expect(draftHref).toContain("symbol=600000.SS");
    expect(draftHref).toContain("side=buy");
    expect(draftHref).not.toContain("quantity=");
    expect(draftHref).not.toContain("limit_price=");
  });

  it("策略验证页面集中展示策略版本、运行和最近回测，不混入信号队列", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "策略验证" })).toBeTruthy();
    });

    expectUnifiedWorkspaceFrame();
    expect(screen.getAllByText("simple_momentum").length).toBeGreaterThan(0);
    expect(screen.getByText("版本 v1")).toBeTruthy();
    expect(screen.getByText("版本").closest("div")?.className).toContain("bg-muted/20");
    expect(screen.getByText("阈值").closest("dl")?.className).toContain("gap-2");
    expect(screen.getByText(/每日信号生成/)).toBeTruthy();
    expect(screen.queryByText(/daily_signal/)).toBeNull();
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

  it("策略验证为空时提示先配置策略并补齐验证证据", async () => {
    apiMocks.fetchStrategies.mockResolvedValue([]);
    apiMocks.fetchStrategyRuns.mockResolvedValue([]);
    apiMocks.fetchBacktests.mockResolvedValue([]);

    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "尚未配置策略" })).toBeTruthy();
    });

    const emptyStrategyState = screen
      .getByRole("heading", { name: "尚未配置策略" })
      .closest('[data-slot="empty"]');
    expect(emptyStrategyState).toBeTruthy();
    expect(
      within(emptyStrategyState as HTMLElement).getByText(
        "尚未配置策略。先配置研究数据、市场规则和策略版本，再运行验证形成信号依据。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyStrategyState as HTMLElement)
        .getByRole("link", { name: "配置研究数据" })
        .getAttribute("href"),
    ).toBe("/data/items?dataset=cn_a_daily_bars");
    expect(
      within(emptyStrategyState as HTMLElement)
        .getByRole("link", { name: "查看市场规则" })
        .getAttribute("href"),
    ).toBe("/research/market-rules");
    const emptyRunState = screen
      .getByRole("heading", { name: "暂无策略运行记录" })
      .closest('[data-slot="empty"]');
    expect(emptyRunState).toBeTruthy();
    expect(
      within(emptyRunState as HTMLElement).getByText(
        "暂无策略运行记录。先确认策略版本和数据窗口，再触发运行，生成可复查的信号来源。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyRunState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(emptyRunState as HTMLElement)
        .getByRole("link", { name: "配置研究数据" })
        .getAttribute("href"),
    ).toBe("/data/items?dataset=cn_a_daily_bars");
    const emptyBacktestState = screen
      .getByRole("heading", { name: "暂无策略回测记录" })
      .closest('[data-slot="empty"]');
    expect(emptyBacktestState).toBeTruthy();
    expect(
      within(emptyBacktestState as HTMLElement).getByText(
        "暂无策略回测记录。先补齐行情和市场规则，再通过收益、回撤和交易次数判断策略是否值得进入信号队列。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyBacktestState as HTMLElement)
        .getByRole("link", { name: "查看策略验证" })
        .getAttribute("href"),
    ).toBe("/research/strategy-validation");
    expect(
      within(emptyBacktestState as HTMLElement)
        .getByRole("link", { name: "配置研究数据" })
        .getAttribute("href"),
    ).toBe("/data/items?dataset=cn_a_daily_bars");
  });

  it("未登录时展示登录提示，不拉取研究数据", () => {
    render(<ResearchCenter accessToken={null} />);

    expect(screen.getByText("请先登录后查看研究。")).toBeTruthy();
    expect(screen.getByRole("link", { name: "登录系统" }).getAttribute("href")).toBe(
      "/login?next=%2Fdashboard",
    );
    expect(apiMocks.fetchMarkets).not.toHaveBeenCalled();
  });
});
