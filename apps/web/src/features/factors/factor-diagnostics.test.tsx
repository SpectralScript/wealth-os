import { render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { factorResultContract, type FactorICPoint, type SavedResult } from "@/types/program-run";

import { FactorDiagnostics } from "./factor-diagnostics";

vi.mock("./factor-ic-plot", () => ({
  FactorICPlot: ({ dates, points }: { dates: string[]; points: FactorICPoint[] }) => (
    <output aria-label="截面绘图输入">{JSON.stringify({ dates, points })}</output>
  ),
}));

function saved(horizon: 1 | 5): SavedResult {
  const series = [-1, horizon === 1 ? -1 : 1].map((ic, index) => ({
    cross_section: `2026-09-1${index + horizon}`,
    horizon, ic, rank_ic: ic, observation_count: 2,
  }));
  const metric = horizon === 1 ? null : 0;
  return {
    contract: factorResultContract,
    reference: { artifact_hash: `artifact-${horizon}` },
    result: {
      input: { parameters: { horizon, direction: 1, groups: 2 } },
      summary: {
        ic: horizon === 1 ? -1 : 0, rank_ic: horizon === 1 ? -1 : 0,
        icir: metric, rank_icir: metric,
        paired_count: 4, ic_section_count: 2, ic_observation_count: 4,
      },
      ic_series: series,
      group_series: [],
      excluded_sections: horizon === 1 ? {} : { "2026-09-17": "因子值恒定。" },
    },
  };
}

it("原样呈现 ICIR 空值与公共条件，切换周期时完整替换图表和明细", async () => {
  const { rerender } = render(<FactorDiagnostics saved={saved(1)} />);
  expect(screen.getByText(/ICIR 未定义。公共结果的 IC 截面值相同/)).toBeTruthy();
  expect(screen.getByText(/Rank ICIR 未定义。公共结果的 Rank IC 截面值相同/)).toBeTruthy();
  const first = screen.getByRole("table", { name: "IC 截面明细" });
  expect(within(first).getByText("2026-09-11")).toBeTruthy();
  expect(within(first).getAllByRole("row")).toHaveLength(3);
  const plot = await screen.findByLabelText("截面绘图输入");
  expect(JSON.parse(plot.textContent ?? "").points).toEqual(saved(1).result.ic_series);

  rerender(<FactorDiagnostics saved={saved(5)} />);
  expect(screen.getByText("5 个交易日复权收益 · 正向因子")).toBeTruthy();
  expect(screen.queryByText("2026-09-11")).toBeNull();
  expect(screen.queryByText(/未定义。/)).toBeNull();
  expect(screen.getAllByText("0")).toHaveLength(4);
  const second = screen.getByRole("table", { name: "IC 截面明细" });
  expect(within(second).getAllByRole("row")).toHaveLength(4);
  expect(within(second).getByText("因子值恒定。")).toBeTruthy();
  const nextPlot = await screen.findByLabelText("截面绘图输入");
  const drawing = JSON.parse(nextPlot.textContent ?? "");
  expect(drawing.dates).toEqual(["2026-09-15", "2026-09-16", "2026-09-17"]);
  expect(drawing.points).toEqual(saved(5).result.ic_series);
});

it("缺少逐指标原因时如实显示公共空值", () => {
  const run = saved(5);
  (run.result.summary as { icir: number | null }).icir = null;
  render(<FactorDiagnostics saved={run} />);
  expect(screen.getByText("ICIR 未定义。库返回空值，当前制品未提供逐指标原因。")).toBeTruthy();
});
