import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { type FactorDiagnosticResult, type FactorGroupPoint, factorResultContract } from "@/types/program-run";

import { FactorDiagnostics } from "./factor-diagnostics";
import { formatGroupReturn } from "./factor-group-format";
import { FactorGroupReturnsPanel } from "./factor-group-returns-panel";

vi.mock("./factor-ic-plot", () => ({
  FactorICPlot: () => <output aria-label="IC 绘图输入" />,
}));

vi.mock("./factor-group-plot", () => ({
  FactorGroupPlot: ({ rows }: { rows: { date: string; returns: FactorGroupPoint | null }[] }) => (
    <output aria-label="分组绘图输入">{JSON.stringify(rows)}</output>
  ),
}));

function saved(): FactorDiagnosticResult {
  return {
    input: { factor: "total_return_1d", parameters: { horizon: 5, direction: -1, groups: 2 } },
    summary: {
      ic: 0, rank_ic: 0, icir: 0, rank_icir: 0, paired_count: 4,
      ic_section_count: 2, ic_observation_count: 4, long_short_return: 0.01,
      monotonicity: 0, group_section_count: 1, monotonicity_section_count: 2,
    },
    ic_series: [
      { cross_section: "2026-09-01", horizon: 5, ic: 1, rank_ic: 1, observation_count: 2 },
      { cross_section: "2026-09-02", horizon: 5, ic: -1, rank_ic: -1, observation_count: 2 },
    ],
    group_series: [{
      cross_section: "2026-09-02", horizon: 5, returns_by_group: { "1": -0.01, "2": 0 },
      long_short_return: 0.01,
    }],
    excluded_sections: { "2026-09-03": "因子值恒定。" },
  };
}

it("同一已保存结果可切换到分组诊断，保留原始按日收益与库排除原因", async () => {
  const result = saved();
  render(<FactorDiagnostics saved={{ contract: factorResultContract, reference: { artifact_hash: "result" }, result }} />);
  fireEvent.mouseDown(screen.getByRole("tab", { name: "分组毛收益" }), { button: 0, ctrlKey: false });
  const table = await screen.findByRole("table", { name: "分组毛收益明细" });
  expect(screen.getByText("5 个交易日复权收益 · 反向因子 · 2 组")).toBeTruthy();
  expect(screen.getByText(/费用与滑点未计入/)).toBeTruthy();
  expect(within(table).getByText("0%")).toBeTruthy();
  expect(within(table).getByText("-1%")).toBeTruthy();
  expect(within(table).getByText("因子值恒定。")).toBeTruthy();
  expect(within(table).getByText("库未报告完整分组收益")).toBeTruthy();
  expect(within(table).getAllByText("—")).toHaveLength(6);
  const chart = await screen.findByLabelText("分组绘图输入");
  expect(JSON.parse(chart.textContent ?? "")).toEqual([
    { date: "2026-09-01", returns: null },
    { date: "2026-09-02", returns: result.group_series[0] },
    { date: "2026-09-03", returns: null, reason: "因子值恒定。" },
  ]);
  expect(formatGroupReturn(1e-11)).not.toBe("0%");
});

it("没有完整收益时保留空值与独立的单调性状态", () => {
  const result = saved();
  result.group_series = [];
  result.summary.group_section_count = 0;
  result.summary.long_short_return = null;
  result.summary.monotonicity = null;
  result.summary.monotonicity_section_count = 0;
  render(<FactorGroupReturnsPanel result={result} />);
  expect(screen.getByText("库未报告完整分组截面，平均多空毛收益留空。")).toBeTruthy();
  expect(screen.getByText(/库未返回可用单调性/)).toBeTruthy();
  expect(screen.getByText("当前切片没有完整分组收益")).toBeTruthy();
  expect(screen.queryByLabelText("分组绘图输入")).toBeNull();
  expect(screen.queryByText("0%")).toBeNull();
});
