import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  createDailyReview: vi.fn(),
  createMistakeReview: vi.fn(),
  createTradeReview: vi.fn(),
  fetchDailyReviews: vi.fn(),
  fetchMistakeReviews: vi.fn(),
  fetchMonthlyReviews: vi.fn(),
  fetchPerformanceDaily: vi.fn(),
  fetchPortfolios: vi.fn(),
  fetchReviewOverview: vi.fn(),
  fetchTrades: vi.fn(),
  fetchTradeReviews: vi.fn(),
  generateMonthlyReview: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { NotificationProvider } from "@/components/ui/notification";

import { ReviewCenter } from "./review-center";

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

const portfolio = {
  id: "portfolio-1",
  user_id: "user-1",
  name: "复盘组合",
  description: null,
  base_currency: "CNY",
  status: "active",
  created_at: "2026-05-17T08:00:00Z",
  updated_at: "2026-05-17T08:00:00Z",
};

const growthPortfolio = {
  ...portfolio,
  id: "portfolio-2",
  name: "成长组合",
};

const filledTrade = {
  id: "trade-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  account_id: "account-1",
  order_id: "order-1",
  order_plan_id: "plan-1",
  source_type: "strategy_signal",
  source_id: "signal-1",
  broker_type: "simulated",
  execution_id: "exec-1",
  market: "CN",
  symbol: "600000.SS",
  side: "buy",
  quantity: "100.0000",
  price: "10.0000",
  amount: "1000.0000",
  fee: "1.0000",
  currency: "CNY",
  traded_at: "2026-05-17T09:35:00Z",
  created_at: "2026-05-17T09:35:01Z",
};

const growthTrade = {
  ...filledTrade,
  id: "trade-2",
  portfolio_id: "portfolio-2",
  order_id: "order-2",
  execution_id: "exec-2",
  symbol: "000001.SZ",
  side: "sell",
  price: "11.0000",
};

const dailyReview = {
  id: "daily-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  review_date: "2026-05-17",
  market_summary: "严格执行仓位纪律。",
  discipline_score: 5,
  mood_score: 4,
  key_decisions: ["暂停追高"],
  action_items: ["复查订单费用"],
  created_at: "2026-05-17T18:00:00Z",
  updated_at: "2026-05-17T18:00:00Z",
};

const performance = {
  id: "performance-1",
  portfolio_id: "portfolio-1",
  performance_date: "2026-05-17",
  attribution_type: "total",
  beginning_equity: "100000.0000",
  ending_equity: "102000.0000",
  cash_flow: "0.0000",
  realized_pnl: "1200.0000",
  unrealized_pnl: "800.0000",
  fee: "6.0000",
  return_rate: "0.02000000",
  attribution: { trading: "2000.0000" },
  created_at: "2026-05-17T18:10:00Z",
};

const tradeReview = {
  id: "trade-review-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  trade_id: "trade-1",
  review_date: "2026-05-17",
  thesis: "突破后回踩买入。",
  execution_notes: "止损太慢。",
  outcome: "loss",
  lessons: ["缩短止损确认时间"],
  created_at: "2026-05-17T18:30:00Z",
  updated_at: "2026-05-17T18:30:00Z",
};

const mistakeReview = {
  id: "mistake-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  trade_review_id: "trade-review-1",
  mistake_type: "execution_delay",
  severity: "high",
  description: "止损太慢。",
  root_cause: "突破后回踩买入。",
  prevention: "缩短止损确认时间",
  occurred_on: "2026-06-03",
  created_at: "2026-06-03T18:30:00Z",
  updated_at: "2026-06-03T18:30:00Z",
};

const overview = {
  portfolio_id: "portfolio-1",
  start: "2026-06-01",
  end: "2026-06-30",
  daily_review_count: 1,
  trade_count: 1,
  trade_review_count: 1,
  mistake_count: 1,
  open_action_item_count: 2,
  latest_performance_date: "2026-05-17",
  latest_return_rate: "0.02000000",
  total_return_rate: "0.02000000",
  total_realized_pnl: "1200.0000",
  total_unrealized_pnl: "800.0000",
  total_fee: "6.0000",
  net_pnl: "2000.0000",
};

const monthlyReview = {
  id: "monthly-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  year: 2026,
  month: 6,
  summary: "",
  performance_summary: { trading_days: 1, total_return_rate: "0.02000000" },
  attribution_summary: { total_pnl: "2000.0000", fee: "6.0000" },
  mistake_summary: { discipline: 1, execution_delay: 2 },
  action_items: [],
  created_at: "2026-05-17T18:20:00Z",
  updated_at: "2026-05-17T18:20:00Z",
};

describe("复盘", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date("2026-06-03T10:00:00+08:00"));
    apiMocks.fetchPortfolios.mockResolvedValue([portfolio]);
    apiMocks.fetchDailyReviews.mockResolvedValue([]);
    apiMocks.fetchMistakeReviews.mockResolvedValue([]);
    apiMocks.fetchMonthlyReviews.mockResolvedValue([]);
    apiMocks.fetchPerformanceDaily.mockResolvedValue([]);
    apiMocks.fetchTrades.mockResolvedValue([filledTrade]);
    apiMocks.fetchTradeReviews.mockResolvedValue([]);
    apiMocks.fetchReviewOverview.mockResolvedValue(overview);
    apiMocks.createDailyReview.mockResolvedValue(dailyReview);
    apiMocks.createMistakeReview.mockResolvedValue(mistakeReview);
    apiMocks.createTradeReview.mockResolvedValue(tradeReview);
    apiMocks.generateMonthlyReview.mockResolvedValue(monthlyReview);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("加载每日复盘列表和空态", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="journal" />);

    await waitFor(() => {
      expect(apiMocks.fetchDailyReviews).toHaveBeenCalledWith("access-token", {
        portfolioId: "portfolio-1",
        limit: 20,
      });
    });

    expect(screen.getByRole("heading", { name: "复盘" })).toBeTruthy();
    expect(
      screen.getByText(
        "暂无每日复盘记录。先补充当天市场、执行纪律和改进动作，再回到交易归因核对偏差来源。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "填写每日复盘" }).getAttribute("href")).toBe(
      "#daily-market-summary",
    );
    expect(screen.getByRole("link", { name: "查看交易归因" }).getAttribute("href")).toBe(
      "/reviews/trades",
    );
  });

  it("可以提交每日复盘表单", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="journal" />);

    await screen.findByRole("heading", { name: "暂无每日复盘记录" });

    fireEvent.change(screen.getByLabelText("市场摘要"), {
      target: { value: "严格执行仓位纪律。" },
    });
    fireEvent.change(screen.getByLabelText("纪律评分"), {
      target: { value: "5" },
    });
    fireEvent.change(screen.getByLabelText("改进动作"), {
      target: { value: "复查订单费用" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存复盘记录" }));

    await waitFor(() => {
      expect(apiMocks.createDailyReview).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        review_date: "2026-06-03",
        market_summary: "严格执行仓位纪律。",
        discipline_score: 5,
        mood_score: null,
        key_decisions: [],
        action_items: ["复查订单费用"],
      });
    });

    await waitFor(() => {
      expect(screen.getAllByText("严格执行仓位纪律。").length).toBeGreaterThan(0);
    });
  });

  it("可以提交交易复盘表单", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await waitFor(() => {
      expect(apiMocks.fetchTrades).toHaveBeenCalledWith("access-token", {
        limit: 20,
      });
      expect(apiMocks.fetchTradeReviews).toHaveBeenCalledWith("access-token", {
        limit: 10,
      });
    });

    openSelect("选择成交");
    fireEvent.click(await screen.findByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    }));
    openSelect("结果归类");
    fireEvent.click(await screen.findByRole("option", { name: "亏损" }));
    fireEvent.change(screen.getByLabelText("交易逻辑"), {
      target: { value: "突破后回踩买入。" },
    });
    fireEvent.change(screen.getByLabelText("执行偏差"), {
      target: { value: "止损太慢。" },
    });
    fireEvent.change(screen.getByLabelText("归因结论"), {
      target: { value: "缩短止损确认时间" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存交易复盘" }));

    await waitFor(() => {
      expect(apiMocks.createTradeReview).toHaveBeenCalledWith("access-token", {
        trade_id: "trade-1",
        review_date: "2026-06-03",
        thesis: "突破后回踩买入。",
        execution_notes: "止损太慢。",
        outcome: "loss",
        lessons: ["缩短止损确认时间"],
      });
    });

    expect(await screen.findByText("止损太慢。")).toBeTruthy();
  });

  it("交易复盘为空时提示从成交和流程错误归因开始", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无交易复盘" })).toBeTruthy();
    });

    const emptyTradeReviewState = screen
      .getByRole("heading", { name: "暂无交易复盘" })
      .closest('[data-slot="empty"]');
    expect(emptyTradeReviewState).toBeTruthy();
    expect(
      within(emptyTradeReviewState as HTMLElement).getByText(
        "暂无交易复盘。先选择已成交记录，补充交易逻辑、执行偏差和归因结论。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyTradeReviewState as HTMLElement)
        .getByRole("link", { name: "选择成交复盘" })
        .getAttribute("href"),
    ).toBe(
      "#trade-review-trade",
    );
    expect(
      within(emptyTradeReviewState as HTMLElement)
        .getByRole("link", { name: "查看成交记录" })
        .getAttribute("href"),
    ).toBe("/trading/records");

    expect(screen.getByRole("heading", { name: "暂无错误沉淀" })).toBeTruthy();
    const emptyMistakeState = screen
      .getByRole("heading", { name: "暂无错误沉淀" })
      .closest('[data-slot="empty"]');
    expect(emptyMistakeState).toBeTruthy();
    expect(
      within(emptyMistakeState as HTMLElement).getByText(
        "暂无错误沉淀。若交易复盘发现流程错误，先标记结果归类并记录错误类型，后续用于周期总结复查。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyMistakeState as HTMLElement)
        .getByRole("link", { name: "标记流程错误" })
        .getAttribute("href"),
    ).toBe(
      "#trade-review-outcome",
    );
    expect(
      within(emptyMistakeState as HTMLElement)
        .getByRole("link", { name: "选择成交复盘" })
        .getAttribute("href"),
    ).toBe("#trade-review-trade");
  });

  it("没有可复盘成交时引导先查看成交记录和订单执行", async () => {
    apiMocks.fetchTrades.mockResolvedValue([]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无可复盘成交" })).toBeTruthy();
    });

    const emptyAvailableTradeState = screen
      .getByRole("heading", { name: "暂无可复盘成交" })
      .closest('[data-slot="empty"]');
    expect(emptyAvailableTradeState).toBeTruthy();
    expect(screen.getByText("当前组合还没有可用于交易复盘的成交记录。先确认订单是否成交，再补充复盘。")).toBeTruthy();
    expect(
      within(emptyAvailableTradeState as HTMLElement)
        .getByRole("link", { name: "查看成交记录" })
        .getAttribute("href"),
    ).toBe(
      "/trading/records",
    );
    expect(
      within(emptyAvailableTradeState as HTMLElement)
        .getByRole("link", { name: "查看订单执行" })
        .getAttribute("href"),
    ).toBe(
      "/trading/execution",
    );
    expect((screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
  });

  it("交易复盘标记流程错误时同步生成错误沉淀", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    fireEvent.click(await screen.findByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    }));
    openSelect("结果归类");
    fireEvent.click(await screen.findByRole("option", { name: "流程错误" }));
    openSelect("错误类型");
    fireEvent.click(await screen.findByRole("option", { name: "执行延迟" }));
    openSelect("严重程度");
    fireEvent.click(await screen.findByRole("option", { name: "高" }));
    fireEvent.change(screen.getByLabelText("交易逻辑"), {
      target: { value: "突破后回踩买入。" },
    });
    fireEvent.change(screen.getByLabelText("执行偏差"), {
      target: { value: "止损太慢。" },
    });
    fireEvent.change(screen.getByLabelText("归因结论"), {
      target: { value: "缩短止损确认时间" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存交易复盘" }));

    await waitFor(() => {
      expect(apiMocks.createMistakeReview).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        trade_review_id: "trade-review-1",
        mistake_type: "execution_delay",
        severity: "high",
        description: "止损太慢。",
        root_cause: "突破后回踩买入。",
        prevention: "缩短止损确认时间",
        occurred_on: "2026-06-03",
      });
    });
    expect(await screen.findByText("执行延迟")).toBeTruthy();
    expect(screen.getByText("高")).toBeTruthy();
    expect(screen.queryByText("execution_delay")).toBeNull();
  });

  it("最近交易复盘使用成交摘要而不是裸交易 ID", async () => {
    apiMocks.fetchTradeReviews.mockResolvedValue([tradeReview]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    expect(await screen.findByRole("heading", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "trade-1" })).toBeNull();
  });

  it("从成交记录进入交易归因时预选对应成交", async () => {
    renderWithNotifications(
      <ReviewCenter
        accessToken="access-token"
        initialTradeId="trade-1"
        workspace="trades"
      />,
    );

    await waitFor(() => {
      expect(
        (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
      ).toBe(false);
    });

    expect(screen.getByRole("heading", { name: "已选成交事实" })).toBeTruthy();
    expect(screen.getByText("CN 600000.SS / 买入")).toBeTruthy();
    expect(screen.getByText("100 股 @ 10.00 CNY")).toBeTruthy();
    expect(screen.getByText("成交金额")).toBeTruthy();
    expect(screen.getByText("1,000.00 CNY")).toBeTruthy();
    expect(screen.getByText("费用")).toBeTruthy();
    expect(screen.getByText("1.00 CNY")).toBeTruthy();
    expect(screen.queryByText("100.0000 股 @ 10.0000 CNY")).toBeNull();
    expect(screen.queryByText("1000.0000 CNY")).toBeNull();
    expect(screen.getByText("成交时间")).toBeTruthy();
    expect(screen.getByText("2026/5/17 17:35:00")).toBeTruthy();
    expect(screen.getByRole("link", { name: "策略信号" }).getAttribute("href")).toBe(
      "/research/signal-desk?signal_id=signal-1",
    );
    expect(screen.getByRole("link", { name: "查看原始计划" }).getAttribute("href")).toBe(
      "/trading/plans#order-plan-plan-1",
    );
    expect(screen.getByRole("link", { name: "查看执行记录" }).getAttribute("href")).toBe(
      "/trading/execution#order-order-1",
    );

    fireEvent.change(screen.getByLabelText("执行偏差"), {
      target: { value: "从成交记录进入后补充归因。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存交易复盘" }));

    await waitFor(() => {
      expect(apiMocks.createTradeReview).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          trade_id: "trade-1",
          execution_notes: "从成交记录进入后补充归因。",
        }),
      );
    });
    expect(
      (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
    ).toBe(false);
  });

  it("成交深链目标不在最近成交列表时按 ID 取回并预选", async () => {
    const archivedTrade = {
      ...filledTrade,
      id: "trade-old",
      symbol: "000001.SZ",
      quantity: "200.0000",
      price: "15.0000",
      amount: "3000.0000",
      fee: "2.0000",
      traded_at: "2026-04-15T09:35:00Z",
    };
    apiMocks.fetchTrades.mockImplementation(
      (_accessToken: string, params?: { id?: string; limit?: number }) => {
        if (params?.id === "trade-old") {
          return Promise.resolve([archivedTrade]);
        }
        return Promise.resolve([filledTrade]);
      },
    );

    renderWithNotifications(
      <ReviewCenter
        accessToken="access-token"
        initialTradeId="trade-old"
        workspace="trades"
      />,
    );

    await waitFor(() => {
      expect(apiMocks.fetchTrades).toHaveBeenCalledWith("access-token", {
        id: "trade-old",
        limit: 1,
      });
    });

    expect(await screen.findByText("CN 000001.SZ / 买入")).toBeTruthy();
    expect(screen.getByText("200 股 @ 15.00 CNY")).toBeTruthy();
    expect(
      (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
    ).toBe(false);
  });

  it("最近成交下拉只展示当前组合成交", async () => {
    apiMocks.fetchPortfolios.mockResolvedValue([portfolio, growthPortfolio]);
    apiMocks.fetchTrades.mockResolvedValue([filledTrade, growthTrade]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    expect(await screen.findByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    })).toBeTruthy();
    expect(screen.queryByRole("option", {
      name: "CN 000001.SZ / 卖出 / 100 @ 11.00",
    })).toBeNull();
    fireEvent.keyDown(document.body, { key: "Escape" });

    openSelect("组合");
    fireEvent.click(await screen.findByRole("option", { name: "成长组合" }));

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    expect(await screen.findByRole("option", {
      name: "CN 000001.SZ / 卖出 / 100 @ 11.00",
    })).toBeTruthy();
    expect(screen.queryByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    })).toBeNull();
  });

  it("成交列表刷新后清空不再存在的交易复盘成交", async () => {
    apiMocks.fetchTrades.mockResolvedValueOnce([filledTrade]).mockResolvedValueOnce([]);

    const { rerender } = renderWithNotifications(
      <ReviewCenter accessToken="access-token" workspace="trades" />,
    );

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    fireEvent.click(await screen.findByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    }));
    expect(
      (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
    ).toBe(false);

    rerender(<ReviewCenter accessToken="next-access-token" workspace="trades" />);

    await waitFor(() => {
      expect(apiMocks.fetchTrades).toHaveBeenCalledWith("next-access-token", {
        limit: 20,
      });
    });

    await waitFor(() => {
      expect(
        (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
      ).toBe(true);
    });
  });

  it("切换组合后按当前组合加载和保存复盘", async () => {
    apiMocks.fetchPortfolios.mockResolvedValue([portfolio, growthPortfolio]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="journal" />);

    await waitFor(() => {
      expect(apiMocks.fetchDailyReviews).toHaveBeenCalledWith("access-token", {
        portfolioId: "portfolio-1",
        limit: 20,
      });
    });

    openSelect("组合");
    fireEvent.click(await screen.findByRole("option", { name: "成长组合" }));

    await waitFor(() => {
      expect(apiMocks.fetchDailyReviews).toHaveBeenCalledWith("access-token", {
        portfolioId: "portfolio-2",
        limit: 20,
      });
      expect(apiMocks.fetchPerformanceDaily).toHaveBeenCalledWith("access-token", {
        portfolioId: "portfolio-2",
        attributionType: "total",
        limit: 20,
      });
    });

    fireEvent.change(screen.getByLabelText("市场摘要"), {
      target: { value: "切换组合后复盘。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存复盘记录" }));

    await waitFor(() => {
      expect(apiMocks.createDailyReview).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          portfolio_id: "portfolio-2",
          review_date: "2026-06-03",
        }),
      );
    });
  });

  it("展示绩效分析摘要并生成周期总结", async () => {
    apiMocks.fetchPerformanceDaily.mockResolvedValue([performance]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="performance" />);

    expect((await screen.findAllByText("2.00%")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("1,200.00").length).toBeGreaterThan(0);
    expect(screen.queryByText("1200.0000")).toBeNull();
    expect(screen.queryByRole("heading", { name: "每日复盘记录" })).toBeNull();

    await waitFor(() => {
      expect(
        (screen.getByRole("button", { name: "生成周期总结" }) as HTMLButtonElement).disabled,
      ).toBe(false);
    });
    fireEvent.click(screen.getByRole("button", { name: "生成周期总结" }));

    await waitFor(() => {
      expect(apiMocks.generateMonthlyReview).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        year: 2026,
        month: 6,
      });
    });
    expect(await screen.findByText("周期总结已生成。")).toBeTruthy();
  });

  it("绩效分析为空时给出数据、复盘和周期总结下一步", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="performance" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无绩效归因数据" })).toBeTruthy();
    });

    const emptyAttributionState = screen
      .getByRole("heading", { name: "暂无绩效归因数据" })
      .closest('[data-slot="empty"]');
    expect(emptyAttributionState).toBeTruthy();
    expect(
      within(emptyAttributionState as HTMLElement).getByText(
        "暂无绩效归因数据。先同步成交、资金和费用，再回到交易复盘核对收益来源。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyAttributionState as HTMLElement)
        .getByRole("link", { name: "同步成交与资金" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyAttributionState as HTMLElement)
        .getByRole("link", { name: "查看交易复盘" })
        .getAttribute("href"),
    ).toBe("/reviews/trades");
    expect(screen.getByRole("heading", { name: "暂无日度绩效" })).toBeTruthy();
    const emptyDailyPerformanceState = screen
      .getByRole("heading", { name: "暂无日度绩效" })
      .closest('[data-slot="empty"]');
    expect(emptyDailyPerformanceState).toBeTruthy();
    expect(
      within(emptyDailyPerformanceState as HTMLElement).getByText(
        "暂无日度绩效。先同步成交与资金形成权益曲线，再用每日复盘解释单日波动。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyDailyPerformanceState as HTMLElement)
        .getByRole("link", { name: "查看每日复盘" })
        .getAttribute("href"),
    ).toBe("/reviews/journal");
    expect(
      within(emptyDailyPerformanceState as HTMLElement)
        .getByRole("link", { name: "同步成交与资金" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(screen.getByRole("heading", { name: "暂无周期总结" })).toBeTruthy();
    expect(
      (screen.getByRole("button", { name: "生成周期总结" }) as HTMLButtonElement).disabled,
    ).toBe(true);
    const emptyMonthlyReviewState = screen
      .getByRole("heading", { name: "暂无周期总结" })
      .closest('[data-slot="empty"]');
    expect(emptyMonthlyReviewState).toBeTruthy();
    expect(
      within(emptyMonthlyReviewState as HTMLElement).getByText(
        "暂无周期总结。先同步成交与资金并补齐交易复盘，形成日度绩效后再生成可回看的月度结论。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyMonthlyReviewState as HTMLElement)
        .getByRole("link", { name: "同步成交与资金" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyMonthlyReviewState as HTMLElement)
        .getByRole("link", { name: "查看交易复盘" })
        .getAttribute("href"),
    ).toBe("/reviews/trades");
    expect(
      within(emptyMonthlyReviewState as HTMLElement).queryByRole("link", {
        name: "生成周期总结",
      }),
    ).toBeNull();
  });

  it("复盘总览展示 ReviewHub 摘要且不渲染编辑表单", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="overview" />);

    expect(await screen.findByText("本期复盘总览")).toBeTruthy();
    expect(screen.getByText("2.00%")).toBeTruthy();
    expect(screen.getByText("2 项")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "闭环动作" })).toBeTruthy();
    expect(screen.getByRole("link", { name: /复盘改进动作尚未闭环/ }).getAttribute("href")).toBe(
      "/reviews/journal",
    );
    expect(screen.queryByRole("button", { name: "保存复盘记录" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "交易复盘" })).toBeNull();
  });

  it("复盘总览为空时提示先补复盘和绩效证据", async () => {
    apiMocks.fetchReviewOverview.mockResolvedValue(null);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="overview" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无复盘总览" })).toBeTruthy();
    });

    const emptyOverviewState = screen
      .getByRole("heading", { name: "暂无复盘总览" })
      .closest('[data-slot="empty"]');
    expect(emptyOverviewState).toBeTruthy();
    expect(
      within(emptyOverviewState as HTMLElement).getByText(
        "暂无复盘总览。先补齐每日复盘、交易归因和绩效证据，再回到这里检查本月收益、错误沉淀和待闭环动作。",
      ),
    ).toBeTruthy();
    expect(screen.queryByText("暂无复盘总览。")).toBeNull();
    expect(
      within(emptyOverviewState as HTMLElement)
        .getByRole("link", { name: "填写每日复盘" })
        .getAttribute("href"),
    ).toBe(
      "/reviews/journal",
    );
    expect(
      within(emptyOverviewState as HTMLElement)
        .getByRole("link", { name: "查看交易复盘" })
        .getAttribute("href"),
    ).toBe("/reviews/trades");
    expect(
      within(emptyOverviewState as HTMLElement)
        .getByRole("link", { name: "查看绩效分析" })
        .getAttribute("href"),
    ).toBe(
      "/reviews/performance",
    );
  });

  it("绩效分析页面展示已生成周期总结", async () => {
    apiMocks.fetchMonthlyReviews.mockResolvedValue([monthlyReview]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="performance" />);

    expect(await screen.findByText("周期总结")).toBeTruthy();
    expect(await screen.findByText("2026 年 6 月")).toBeTruthy();
    expect(screen.getByText("交易日 1 天 / 错误 3 项")).toBeTruthy();
    expect(screen.getByText("错误分布：纪律偏差 1 项、执行延迟 2 项")).toBeTruthy();
  });
});
