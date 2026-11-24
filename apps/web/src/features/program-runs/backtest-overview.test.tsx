import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { fetchBacktestOverview } from "@/lib/api/program-runs";
import type { BacktestOverviewRead } from "@/types/program-run";

import { BacktestOverview } from "./backtest-overview";

vi.mock("@/lib/api/program-runs", () => ({ fetchBacktestOverview: vi.fn() }));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const evidence: BacktestOverviewRead = {
  artifact_hash: "artifact",
  overview: {
    request_hash: "request", result_hash: "result", performance_hash: "performance",
    benchmark_status: "not_bound", currency: "CNY", total_return: "0.0045", maximum_drawdown: "0",
    risk: {
      annualized_volatility: "0.050512374721", periods_per_year: 252,
      observation_count: 2, report_hash: "report", policy_hash: "policy", drawdown_episode: null,
    },
    points: [
      { trade_date: "2026-11-26", total_equity: "10000", return_rate: "0" },
      { trade_date: "2026-11-27", total_equity: "10045", return_rate: "0.0045" },
    ],
  },
};

function renderOverview(available = true) {
  const client = new QueryClient();
  return render(<QueryClientProvider client={client}>
    <BacktestOverview token="token" owner="owner" runId="run" available={available} />
  </QueryClientProvider>);
}

beforeEach(() => vi.resetAllMocks());

it("读取失败后从同一制品恢复并显示逐日权益和未绑定基准", async () => {
  vi.mocked(fetchBacktestOverview).mockRejectedValueOnce(new Error("暂时无法验真"))
    .mockResolvedValueOnce(evidence);
  renderOverview();
  expect(screen.getByText("正在验真并读取回测总览…")).toBeTruthy();
  await screen.findByText("暂时无法验真");
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  const table = await screen.findByRole("table", { name: "逐日权益与收益" });
  expect(within(table).getByText("10,045")).toBeTruthy();
  expect(within(table).getByText("0.45%")).toBeTruthy();
  expect(screen.getByText("未绑定基准")).toBeTruthy();
  expect(screen.getByText("5.0512%")).toBeTruthy();
});

it("单会话保留原始点，禁用区间切换，年化风险显示观测不足", async () => {
  vi.mocked(fetchBacktestOverview).mockResolvedValue({
    ...evidence, overview: { ...evidence.overview, risk: null, points: evidence.overview.points.slice(0, 1) },
  });
  renderOverview();
  await screen.findByText("观测不足");
  expect(screen.getByRole("combobox", { name: "起始会话" })).toHaveProperty("disabled", true);
  expect(screen.getByRole("button", { name: "恢复全区间" })).toHaveProperty("disabled", true);
});

it("没有保存结果时保留空态并不发起读取", () => {
  renderOverview(false);
  expect(screen.getByText("尚无回测总览")).toBeTruthy();
  expect(fetchBacktestOverview).not.toHaveBeenCalled();
});
