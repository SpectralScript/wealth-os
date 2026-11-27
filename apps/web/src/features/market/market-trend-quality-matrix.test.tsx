import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketTrendQualityMatrix } from "./market-trend-quality-matrix";

function row(
  name: string, symbol: string, slope: number | null, r2: number | null, er: number | null,
): OpenApiSchemas["MarketDirectionRowRead"] {
  return {
    symbol, name, kind: "index", source: "TuShare", status: "ok", trade_date: "2026-11-27",
    trend: {
      moving_averages: {}, slopes: { 20: slope }, regression_r2: { 20: r2 }, efficiency_ratio: { 20: er },
      acceleration: null, ma_alignment: null, ma_repair: null, slope_regime: null, acceleration_regime: null,
    },
  };
}

it("筛选正斜率并按 ER 排序，缺失值始终排在有效值之后", () => {
  const up = row("沪深 300", "000300.SH", 0.005, 0.5, 0);
  const down = row("科创 50", "000688.SH", -0.004, 0.8, 0.75);
  const missing = row("中证全指", "000985.CSI", null, null, null);
  const onOpen = vi.fn();
  render(<MarketTrendQualityMatrix benchmarks={[up, down, missing]} sectors={[]} onOpen={onOpen} />);

  const matrix = within(screen.getByRole("table", { name: "主要指数趋势质量" }));
  const erSort = matrix.getByRole("button", { name: "效率比 ER" });
  fireEvent.click(erSort);
  expect(matrix.getByRole("columnheader", { name: "效率比 ER" }).getAttribute("aria-sort")).toBe("descending");
  expect(matrix.getAllByRole("row")[1].textContent).toContain("科创 50");
  expect(matrix.getAllByRole("row")[1].textContent).toContain("很强");
  fireEvent.click(erSort);
  expect(matrix.getAllByRole("row")[1].textContent).toContain("沪深 300");
  expect(matrix.getAllByRole("row")[1].textContent).toContain("0.00");
  expect(matrix.getAllByRole("row").at(-1)?.textContent).toContain("中证全指");
  fireEvent.click(screen.getByRole("checkbox", { name: "仅看正斜率" }));
  expect(matrix.getAllByRole("row")).toHaveLength(2);
  fireEvent.click(matrix.getByRole("button", { name: "沪深 300" }));
  expect(onOpen).toHaveBeenCalledWith(up);
});
