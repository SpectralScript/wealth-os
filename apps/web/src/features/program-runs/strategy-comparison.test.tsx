import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { fetchStrategyComparison, type StrategyComparisonRead } from "@/lib/api/strategy-comparison";

import { StrategyComparison } from "./strategy-comparison";

const state = vi.hoisted(() => ({ params: "", push: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: state.push }),
  useSearchParams: () => new URLSearchParams(state.params),
}));
vi.mock("@/lib/api/strategy-comparison", () => ({
  fetchStrategyComparison: vi.fn(),
  saveStrategyReview: vi.fn(),
}));
vi.mock("@/lib/api/program-runs", () => ({ fetchRuns: vi.fn() }));

const baselineId = "00000000-0000-0000-0000-000000000001";
const variantId = "00000000-0000-0000-0000-000000000002";
const side = {
  source_run_id: "strategy", strategy_name: "comparison_sample", strategy_version: "1.0.0",
  implementation_hash: "implementation", request_hash: "request", result_hash: "result",
  artifact_hash: "artifact", manifest_hash: "manifest",
};
const metrics = {
  final_equity: "10000", total_return: "0", maximum_drawdown: "0",
  total_direct_cost: "0", fill_count: 0, blocked_count: 0,
};
const comparison: StrategyComparisonRead = {
  baseline: { ...side, run_id: baselineId, parameters: { target_shares: 0 } },
  variant: { ...side, run_id: variantId, parameters: { target_shares: 100 } },
  conditions: [{ key: "delay", label: "额外执行延迟（会话）", baseline: "1", variant: "1", matches: true }],
  comparison_hash: "comparison", comparable: true, currency: "CNY", benchmark_status: "not_bound",
  baseline_metrics: metrics, variant_metrics: { ...metrics, final_equity: "10045", total_return: "0.0045" },
  can_review: true, review_revision: 0, review: null,
};

function renderComparison() {
  const client = new QueryClient();
  return render(<QueryClientProvider client={client}>
    <StrategyComparison token="token" owner="owner" baseline={baselineId} />
  </QueryClientProvider>);
}

beforeEach(() => {
  vi.resetAllMocks();
  state.params = `compareVariant=${variantId}`;
});

it("条件可比时展示两边原生绩效，明确要求人工结论和理由", async () => {
  vi.mocked(fetchStrategyComparison).mockResolvedValue(comparison);
  renderComparison();
  expect(screen.getByText("正在验真并核对固定比较条件…")).toBeTruthy();
  const table = await screen.findByRole("table", { name: "可比绩效" });
  expect(within(table).getByText("10,045")).toBeTruthy();
  expect(within(table).getByText("0.45%")).toBeTruthy();
  expect(screen.getByRole("button", { name: "保存人工结论" }).hasAttribute("disabled")).toBe(true);
});

it("恢复读取后保留条件差异，隐藏不可比绩效与复核", async () => {
  vi.mocked(fetchStrategyComparison).mockRejectedValueOnce(new Error("比较暂不可用"))
    .mockResolvedValue({
      ...comparison, comparable: false, baseline_metrics: null, variant_metrics: null,
      conditions: [{ ...comparison.conditions[0], variant: "0", matches: false }],
    });
  renderComparison();
  await screen.findByText("比较暂不可用");
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  const table = await screen.findByRole("table", { name: "固定条件核对" });
  expect(within(table).getByText("额外执行延迟（会话）")).toBeTruthy();
  expect(screen.queryByRole("form", { name: "人工复核" })).toBeNull();
  expect(screen.queryByRole("table", { name: "可比绩效" })).toBeNull();
});

it("只读角色可查已保存结论", async () => {
  vi.mocked(fetchStrategyComparison).mockResolvedValue({
    ...comparison, can_review: false, review_revision: 1,
    review: { comparison_hash: "comparison", decision: "watch", reason: "等待更多样本",
              revision: 1, updated_at: "2026-11-24T02:00:00Z" },
  });
  renderComparison();
  await screen.findByText("已保存 · 待观察");
  expect(screen.getByText("等待更多样本")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "保存人工结论" })).toBeNull();
});
