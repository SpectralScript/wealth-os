import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorParameterMatrix } from "./factor-parameter-matrix";

it("按共同样本浏览多个参数，在格内显示相关性并核对配对与覆盖", async () => {
  const comparison = {
    mode: "cross_section", selected_definition: "total_return_20d", registered_count: 12, horizons: [1, 5],
    common_samples: [{ horizon: 1, paired_count: 36 }, { horizon: 5, paired_count: 24 }],
    variants: [
      { definition_id: "total_return_5d", label: "5 日", status: "available", coverage_rate: 0.9, metrics: [
        { horizon: 1, paired_count: 36, rank_ic: -0.20, rank_icir: -0.30 },
        { horizon: 5, paired_count: 24, rank_ic: 0.10, rank_icir: 0.40 },
      ] },
      { definition_id: "total_return_20d", label: "20 日", status: "available", coverage_rate: 0.8, metrics: [
        { horizon: 1, paired_count: 36, rank_ic: 0.14, rank_icir: 0.20 },
        { horizon: 5, paired_count: 24, rank_ic: 0.30, rank_icir: 0.50 },
      ] },
      { definition_id: "total_return_250d", label: "250 日", status: "no_data", coverage_rate: 0, metrics: [] },
    ],
  } satisfies OpenApiSchemas["FactorParameterComparisonRead"];
  render(<FactorParameterMatrix comparison={comparison} activeHorizon={5} />);
  const matrix = within(screen.getByRole("table", { name: "参数与预测周期矩阵" }));
  const initial = matrix.getByRole("button", { name: "20 日，预测 5 日，Rank IC 0.30" });
  const previous = matrix.getByRole("button", { name: "20 日，预测 1 日，Rank IC 0.14" });
  expect(initial.getAttribute("aria-pressed")).toBe("true");
  expect(initial.tabIndex).toBe(0);
  expect(previous.tabIndex).toBe(-1);
  fireEvent.keyDown(initial, { key: "ArrowLeft" });
  expect(document.activeElement).toBe(previous);
  expect(previous.getAttribute("aria-pressed")).toBe("false");
  expect(matrix.getByRole("button", { name: "250 日，预测 1 日，Rank IC —" })).toBeTruthy();
  fireEvent.click(matrix.getByRole("button", { name: "5 日，预测 1 日，Rank IC -0.20" }));
  expect(screen.getByText("有效配对").nextElementSibling?.textContent).toBe("36");
  expect(screen.getByText("参数覆盖率").nextElementSibling?.textContent).toBe("90%");
  fireEvent.click(matrix.getByRole("button", { name: "250 日，预测 1 日，Rank IC —" }));
  expect(screen.getByText("有效配对").nextElementSibling?.textContent).toBe("—");
  expect(screen.getByText("参数覆盖率").nextElementSibling?.textContent).toBe("0%");
  fireEvent.keyDown(screen.getByRole("combobox", { name: "矩阵指标" }), { key: "ArrowDown" });
  fireEvent.click(await screen.findByRole("option", { name: "Rank ICIR（未年化）" }));
  expect(matrix.getByRole("button", { name: "5 日，预测 1 日，Rank ICIR -0.30" })).toBeTruthy();
});
