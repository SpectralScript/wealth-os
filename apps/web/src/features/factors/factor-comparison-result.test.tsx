import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { saveComparisonView, type FactorComparison } from "@/lib/api/factor-comparisons";

import { FactorComparisonResult } from "./factor-comparison-result";

vi.mock("@/lib/api/factor-comparisons", () => ({ saveComparisonView: vi.fn() }));

function comparison(): FactorComparison {
  const left = {
    run_id: "left-run", factor: "book_to_price", feature_definition_hash: "feature",
    dataset_id: "dataset", snapshot_id: "snapshot", symbols: ["000001.SZ", "600000.SH"],
    start: "2026-09-01", end: "2026-09-03", horizon: 1, direction: 1 as const,
    groups: 2, label: "forward_adjusted_return_1d", history_mode: "current_restated",
    artifact_hash: "artifact", manifest_hash: "left-manifest",
  };
  const metrics = {
    ic: 0, rank_ic: 1, icir: null, rank_icir: 0, ic_section_count: 2, paired_count: 4,
    long_short_return: 0, monotonicity: 0, group_section_count: 2, monotonicity_section_count: 2,
  };
  return {
    left, right: { ...left, run_id: "right-run", factor: "total_return_1d", manifest_hash: "right-manifest" },
    differences: [], left_metrics: metrics, right_metrics: { ...metrics, long_short_return: 0.01 },
    saved_view: null, saved_view_stale: false,
  };
}

function show(result: FactorComparison) {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}>
    <FactorComparisonResult token="token" owner="owner" result={result} refreshing={false} />
  </QueryClientProvider>);
}

it("筛选保留原制品的零值，只将显示条件和研究判断绑定到两份原引用", async () => {
  const result = comparison();
  show(result);
  const table = screen.getByRole("table", { name: "可比因子指标" });
  const icir = () => within(table).queryByRole("row", { name: /^ICIR / });
  expect(icir()).toBeTruthy();
  expect(within(table).getByText("0%")).toBeTruthy();
  expect(within(table).getByText("+1 个百分点")).toBeTruthy();
  fireEvent.click(screen.getByRole("checkbox", { name: "仅显示两侧均有值的指标" }));
  expect(icir()).toBeNull();
  expect(within(table).getByText("0%")).toBeTruthy();
  fireEvent.change(screen.getByRole("textbox", { name: "筛选依据（可选）" }), { target: { value: "固定样本待扩展" } });
  fireEvent.click(screen.getByRole("button", { name: "保存筛选视图" }));
  await waitFor(() => expect(saveComparisonView).toHaveBeenCalledWith("token", "left-run", "right-run", {
    metric_group: "all", available_only: true, judgment: "watch", note: "固定样本待扩展",
    left_manifest_hash: "left-manifest", right_manifest_hash: "right-manifest",
  }));
  expect(result.left_metrics?.icir).toBeNull();
  expect(result.left_metrics?.long_short_return).toBe(0);
});

it("逐项提示不可比条件，保留回到原运行的入口", () => {
  show({ ...comparison(), differences: ["固定 Dataset", "收益周期"], left_metrics: null, right_metrics: null });
  expect(screen.getByText("当前两条评估不可比")).toBeTruthy();
  expect(screen.getByText("固定 Dataset")).toBeTruthy();
  expect(screen.getByText("收益周期")).toBeTruthy();
  expect(screen.queryByRole("table")).toBeNull();
  expect(screen.queryByRole("button", { name: "保存筛选视图" })).toBeNull();
  expect(screen.getByRole("link", { name: /查看右侧原运行/ })).toBeTruthy();
});
