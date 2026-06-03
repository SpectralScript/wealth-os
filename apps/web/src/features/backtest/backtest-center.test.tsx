import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  createBacktest: vi.fn(),
  fetchBacktestDetail: vi.fn(),
  fetchBacktestEquity: vi.fn(),
  fetchBacktestTrades: vi.fn(),
  fetchBacktests: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { BacktestCenter } from "./backtest-center";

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

const report = {
  id: "report-1",
  backtest_run_id: "backtest-1",
  metrics: {
    final_equity: "2034.4900",
    max_drawdown: "0.00000000",
    total_return: "0.01724500",
    trade_count: 1,
    win_rate: "0.0000",
  },
  summary: "回测完成，交易 1 笔，最终权益 2034.4900。",
  created_at: "2026-05-15T09:40:00Z",
};

const backtest = {
  id: "backtest-1",
  strategy_version_id: "version-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  name: "simple_momentum@v1 CN 2026-05-11~2026-05-14",
  status: "completed",
  market: "CN",
  universe: { symbols: ["600000.SS"] },
  start_date: "2026-05-11",
  end_date: "2026-05-14",
  initial_cash: "2000.0000",
  cash: "974.4900",
  holdings: { "600000.SS": { quantity: 100 } },
  parameters: { lookback: 3, threshold: "0.03" },
  fee_model: { commission_bps: "2.5", min_fee: "5.00" },
  slippage_model: { slippage_bps: "5.0" },
  rule_snapshot: { engine: "deterministic_v1" },
  started_at: "2026-05-15T09:30:00Z",
  finished_at: "2026-05-15T09:31:00Z",
  message: "回测完成，交易 1 笔。",
  created_at: "2026-05-15T09:30:00Z",
  report,
};

const equityPoint = {
  id: "equity-1",
  backtest_run_id: "backtest-1",
  trade_date: "2026-05-14",
  cash: "974.4900",
  market_value: "1060.0000",
  total_equity: "2034.4900",
  daily_return: "0.00400000",
  drawdown: "0.00000000",
  positions: {
    "600000.SS": {
      quantity: 100,
      close: "10.6000",
      market_value: "1060.0000",
    },
  },
  created_at: "2026-05-15T09:40:00Z",
};

const trade = {
  id: "trade-1",
  backtest_run_id: "backtest-1",
  market: "CN",
  symbol: "600000.SS",
  side: "buy",
  trade_date: "2026-05-12",
  price: "10.2000",
  quantity: 100,
  gross_amount: "1020.0000",
  fee: "5.0000",
  slippage: "0.5100",
  net_amount: "1025.5100",
  reason: "fixture buy",
  signal_id: "signal-1",
  created_at: "2026-05-15T09:40:00Z",
};

describe("策略验证", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchBacktests.mockResolvedValue([backtest]);
    apiMocks.fetchBacktestDetail.mockResolvedValue(backtest);
    apiMocks.fetchBacktestEquity.mockResolvedValue([equityPoint]);
    apiMocks.fetchBacktestTrades.mockResolvedValue([trade]);
  });

  it("展示历史回测名称、策略、状态、区间和最终权益", async () => {
    render(<BacktestCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchBacktests).toHaveBeenCalledWith("access-token", { limit: 20 });
    });

    expect(screen.getByRole("heading", { name: "策略验证" })).toBeTruthy();
    expect(screen.getAllByText("simple_momentum@v1 CN 2026-05-11~2026-05-14").length).toBeGreaterThan(0);
    expect(screen.getAllByText("simple_momentum").length).toBeGreaterThan(0);
    expect(screen.getAllByText("已完成").length).toBeGreaterThan(0);
    expect(screen.getByText("2026-05-11 至 2026-05-14")).toBeTruthy();
    expect(screen.getAllByText("2034.4900").length).toBeGreaterThan(0);
  });

  it("用户可提交策略代码、市场、证券、日期和初始资金创建回测", async () => {
    apiMocks.createBacktest.mockResolvedValue({
      ...backtest,
      id: "backtest-2",
      name: "simple_momentum@v1 CN 2026-05-12~2026-05-15",
    });

    render(<BacktestCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("回测配置")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("策略代码"), {
      target: { value: "simple_momentum" },
    });
    fireEvent.change(screen.getByLabelText("市场代码"), { target: { value: "CN" } });
    fireEvent.change(screen.getByLabelText("证券代码"), {
      target: { value: "600000.SS" },
    });
    await pickDate("开始日期", "2026-05-12");
    await pickDate("结束日期", "2026-05-15");
    fireEvent.change(screen.getByLabelText("初始资金"), { target: { value: "100000" } });
    fireEvent.click(screen.getByRole("button", { name: "运行回测" }));

    await waitFor(() => {
      expect(apiMocks.createBacktest).toHaveBeenCalledWith("access-token", {
        strategy_code: "simple_momentum",
        version: "v1",
        market: "CN",
        symbols: ["600000.SS"],
        start_date: "2026-05-12",
        end_date: "2026-05-15",
        initial_cash: "100000",
        fee_model: { commission_bps: "2.5", min_fee: "5.00" },
        slippage_model: { slippage_bps: "5.0" },
      });
    });
  });

  it("选中回测后展示指标、权益曲线和交易明细", async () => {
    render(<BacktestCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchBacktestDetail).toHaveBeenCalledWith("access-token", "backtest-1");
      expect(apiMocks.fetchBacktestEquity).toHaveBeenCalledWith("access-token", "backtest-1");
      expect(apiMocks.fetchBacktestTrades).toHaveBeenCalledWith("access-token", "backtest-1");
    });

    expect(screen.getByText("指标摘要")).toBeTruthy();
    expect(screen.getByText("总收益率")).toBeTruthy();
    expect(screen.getByText("1.72%")).toBeTruthy();
    expect(screen.getByText("权益曲线")).toBeTruthy();
    expect(screen.getByText("2026-05-14")).toBeTruthy();
    expect(screen.getByText("交易明细")).toBeTruthy();
    expect(screen.getByText("买入")).toBeTruthy();
    expect(screen.getByText("1025.5100")).toBeTruthy();
  });

  it("无回测记录时展示空态", async () => {
    apiMocks.fetchBacktests.mockResolvedValue([]);

    render(<BacktestCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("暂无回测记录。")).toBeTruthy();
    });
  });

  it("回测配置不预填固定市场、证券和日期", async () => {
    render(<BacktestCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("回测配置")).toBeTruthy();
    });

    expect((screen.getByLabelText("市场代码") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("证券代码") as HTMLInputElement).value).toBe("");
    expect(screen.getByRole("button", { name: "开始日期" }).textContent).toContain("选择日期");
    expect(screen.getByRole("button", { name: "结束日期" }).textContent).toContain("选择日期");
  });
});
