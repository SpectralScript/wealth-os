import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  createDailyReview: vi.fn(),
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

const overview = {
  portfolio_id: "portfolio-1",
  start: "2026-06-01",
  end: "2026-06-30",
  daily_review_count: 1,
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
  mistake_summary: { discipline: 1 },
  action_items: [],
  created_at: "2026-05-17T18:20:00Z",
  updated_at: "2026-05-17T18:20:00Z",
};

describe("复盘中心", () => {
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

    expect(screen.getByRole("heading", { name: "复盘中心" })).toBeTruthy();
    expect(screen.getByText("暂无每日复盘记录。")).toBeTruthy();
  });

  it("可以提交每日复盘表单", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="journal" />);

    await screen.findByText("暂无每日复盘记录。");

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
      name: "CN 600000.SS / buy / 100.0000 @ 10.0000",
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

  it("最近成交下拉只展示当前组合成交", async () => {
    apiMocks.fetchPortfolios.mockResolvedValue([portfolio, growthPortfolio]);
    apiMocks.fetchTrades.mockResolvedValue([filledTrade, growthTrade]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    expect(await screen.findByRole("option", {
      name: "CN 600000.SS / buy / 100.0000 @ 10.0000",
    })).toBeTruthy();
    expect(screen.queryByRole("option", {
      name: "CN 000001.SZ / sell / 100.0000 @ 11.0000",
    })).toBeNull();
    fireEvent.keyDown(document.body, { key: "Escape" });

    openSelect("组合");
    fireEvent.click(await screen.findByRole("option", { name: "成长组合" }));

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    expect(await screen.findByRole("option", {
      name: "CN 000001.SZ / sell / 100.0000 @ 11.0000",
    })).toBeTruthy();
    expect(screen.queryByRole("option", {
      name: "CN 600000.SS / buy / 100.0000 @ 10.0000",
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
      name: "CN 600000.SS / buy / 100.0000 @ 10.0000",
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
    expect(screen.getAllByText("1200.0000").length).toBeGreaterThan(0);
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

  it("复盘总览展示 ReviewHub 摘要且不渲染编辑表单", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="overview" />);

    expect(await screen.findByText("本期复盘总览")).toBeTruthy();
    expect(screen.getByText("2.00%")).toBeTruthy();
    expect(screen.getByText("2 项")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "保存复盘记录" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "交易复盘" })).toBeNull();
  });

  it("绩效分析工作区展示已生成周期总结", async () => {
    apiMocks.fetchMonthlyReviews.mockResolvedValue([monthlyReview]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="performance" />);

    expect(await screen.findByText("周期总结")).toBeTruthy();
    expect(await screen.findByText("2026 年 6 月")).toBeTruthy();
    expect(screen.getByText("交易日 1 天 / 错误 1 项")).toBeTruthy();
  });
});
