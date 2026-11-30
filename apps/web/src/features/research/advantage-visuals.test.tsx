import "@testing-library/jest-dom/vitest";
import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { EdgeComparison } from "./advantage-visuals";

function sample(known: number, count: number): OpenApiSchemas["EdgeDistributionSampleRead"] {
  return {
    sample: "test", matched: known + 2, known_outcomes: known, cash: 0, benchmark_pairs: known,
    net_expectancy: known ? 0.01 : null, benchmark_increment: null, positive_ratio: null,
    avg_win: null, avg_loss: null, occupied_mean: null, payoff: null, tail_loss: null,
    histogram: [{ lower: null, upper: 0, count }, { lower: 0, upper: null, count: known - count }],
    clusters: {
      confidence_lower: known ? -0.02 : null, confidence_upper: known ? 0.04 : null,
      confidence_state: known ? "uncertain" : "insufficient", cycles: 0, dates: 0,
      overlap_blocks: 0, dependent_blocks: 0, effective_count: 0, themes: 0, largest_theme_share: null,
    },
  };
}

it("收益分布分别除以各段已知样本，并区分缺失与零占比", () => {
  const report = { supplied: 110, unmatched: 0, missing_conditions: 0, embargoed: 0,
    reference: sample(100, 30), validation: sample(10, 0) };
  const { rerender } = render(<EdgeComparison result={report} sample="validation" />);
  const bins = within(screen.getByLabelText("各收益区间的样本占比"));
  expect(bins.getByText("30%")).toBeInTheDocument();
  expect(bins.getByText("0%")).toBeInTheDocument();
  expect(screen.getByText(/10 \/ 12 个结果已知/)).toBeInTheDocument();
  rerender(<EdgeComparison result={{ ...report, validation: sample(0, 0) }} sample="validation" />);
  expect(screen.getByText(/置信区间待齐/)).toBeInTheDocument();
  expect(screen.queryByText("0%", { exact: true })).not.toBeInTheDocument();
});
