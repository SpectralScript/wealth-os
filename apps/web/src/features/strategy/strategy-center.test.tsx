import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchSignals: vi.fn(),
  fetchStrategies: vi.fn(),
  fetchStrategyRuns: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { StrategyCenter } from "./strategy-center";

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
}

const strategy = {
  id: "strategy-1",
  code: "simple_momentum",
  name: "简单动量",
  description: "基于最近窗口收盘价涨跌幅生成买入或卖出信号。",
  is_active: true,
  created_at: "2026-05-15T08:00:00Z",
  current_version: {
    id: "version-1",
    strategy_id: "strategy-1",
    version: "v1",
    parameters: { lookback: 3, threshold: "0.03", expires_days: 5 },
    description: "默认参数快照。",
    is_active: true,
    created_at: "2026-05-15T08:00:00Z",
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
  confidence: "1.0000",
  status: "active",
  reason: "最近 3 个交易日收盘价涨幅超过 0.0300。",
  expires_at: "2026-05-20T15:00:00Z",
  details: { change_pct: "0.0500" },
  created_at: "2026-05-15T09:30:00Z",
};

const run = {
  id: "run-1",
  strategy_version_id: "version-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  run_type: "manual",
  status: "completed",
  universe: { market: "CN", symbols: ["600000.SS"] },
  start_date: "2026-05-15",
  end_date: "2026-05-15",
  started_at: "2026-05-15T09:30:00Z",
  finished_at: "2026-05-15T09:31:00Z",
  message: "created_or_updated_signals=1",
  created_at: "2026-05-15T09:30:00Z",
};

describe("策略中心", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchStrategies.mockResolvedValue([strategy]);
    apiMocks.fetchSignals.mockResolvedValue([signal]);
    apiMocks.fetchStrategyRuns.mockResolvedValue([run]);
  });

  it("展示策略名称、代码、版本和启用状态", async () => {
    render(<StrategyCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchStrategies).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchSignals).toHaveBeenCalledWith("access-token", {
        limit: 50,
      });
      expect(apiMocks.fetchStrategyRuns).toHaveBeenCalledWith("access-token", {
        limit: 5,
      });
    });

    expect(screen.getByRole("heading", { name: "策略中心" })).toBeTruthy();
    expect(screen.getByText("简单动量")).toBeTruthy();
    expect(screen.getAllByText("simple_momentum").length).toBeGreaterThan(0);
    expect(screen.getByText("v1")).toBeTruthy();
    expect(screen.getByText("启用")).toBeTruthy();
  });

  it("信号列表展示证券、方向、置信度、状态、理由和日期", async () => {
    render(<StrategyCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("600000.SS")).toBeTruthy();
    });

    expect(screen.getByText("买入")).toBeTruthy();
    expect(screen.getByText("100.00%")).toBeTruthy();
    expect(screen.getAllByText("生效中").length).toBeGreaterThan(0);
    expect(screen.getByText("最近 3 个交易日收盘价涨幅超过 0.0300。")).toBeTruthy();
    expect(screen.getByText("2026-05-15")).toBeTruthy();
  });

  it("生效信号提供创建订单草稿入口", async () => {
    render(<StrategyCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("600000.SS")).toBeTruthy();
    });

    const link = screen.getByRole("link", { name: "为 600000.SS 创建订单草稿" });
    expect(link.getAttribute("href")).toContain("/orders?");
    expect(link.getAttribute("href")).toContain("source_type=signal");
    expect(link.getAttribute("href")).toContain("source_id=signal-1");
    expect(link.getAttribute("href")).toContain("symbol=600000.SS");
  });

  it("用户可以按证券代码和信号状态筛选", async () => {
    render(<StrategyCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("600000.SS")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("证券代码"), {
      target: { value: "600000.SS" },
    });
    openSelect("信号状态");
    fireEvent.click(await screen.findByRole("option", { name: "生效中" }));
    fireEvent.click(screen.getByRole("button", { name: "筛选" }));

    await waitFor(() => {
      expect(apiMocks.fetchSignals).toHaveBeenLastCalledWith("access-token", {
        symbol: "600000.SS",
        status: "active",
        limit: 50,
      });
    });
  });

  it("API 返回空信号时展示空态", async () => {
    apiMocks.fetchSignals.mockResolvedValue([]);

    render(<StrategyCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("暂无策略信号。")).toBeTruthy();
    });
  });
});
