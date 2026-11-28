import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { MarketValidationWorkspace } from "./market-validation-workspace";

const { session, post } = vi.hoisted(() => ({ session: { roles: ["researcher"] }, post: vi.fn() }));
vi.mock("@/features/auth/session-context", () => ({ useSession: () => ({ accessToken: "test", user: session }) }));
vi.mock("@/lib/api/core", () => ({ postJson: post, getJson: vi.fn() }));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

beforeEach(() => {
  session.roles = ["researcher"];
  post.mockReset();
});

function openWorkspace() {
  render(<QueryClientProvider client={new QueryClient()}>
    <MarketValidationWorkspace />
  </QueryClientProvider>);
}

it("查看者权限不显示实验提交入口", () => {
  session.roles = ["viewer"];
  openWorkspace();
  expect(screen.getByText("需要研究员或管理员权限")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "运行五组对照实验" })).toBeNull();
});

it("上传实验文件后展示五组结果和可用的样本外区间", async () => {
  const metrics = {
    net_return: null, max_drawdown: null, sharpe: null, calmar: null,
    longest_loss_streak: null, switches: 0, switch_rate: 0, unfilled_rate: null,
    unproductive_trade_rate: null, missed_good_days: null, average_cash: 1,
    return_per_exposure: null, fees_cny: 0, attempts: 0, filled_orders: 0, unresolved_days: 2,
  };
  post.mockResolvedValue({
    experiments: ["A", "B", "C", "D", "E"].map((code) => ({
      code, verdict: code === "A" ? "baseline" : "insufficient", metrics, sensitivity: [], curve: [],
      windows: [{ train_start: "2025-01-01", train_end: "2025-06-01",
        test_start: "2025-06-04", test_end: "2025-07-04", selected: 0, metrics }],
    })),
    risk_veto_days: 2, excluded_tail: 0, input_sha256: "a".repeat(64),
  });
  openWorkspace();
  const file = new File(["{}"], "fixed.json", { type: "application/json" });
  Object.defineProperty(file, "text", { value: async () => "{}" });
  fireEvent.change(screen.getByLabelText("固定实验文件"), { target: { files: [file] } });
  fireEvent.submit(screen.getByRole("form", { name: "滚动样本外实验" }));

  const result = await screen.findByRole("table", { name: "五组样本外指标对照" });
  expect(within(result).getAllByText("样本不足")).toHaveLength(4);
  expect(within(result).getByText("E · 多策略路由与风险否决")).toBeTruthy();
  expect(within(result).queryByText("未成交订单率")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "全部指标" }));
  expect(within(screen.getByRole("table", { name: "五组样本外指标对照" })).getByText("未成交订单率")).toBeTruthy();
  expect(screen.queryByRole("table", { name: "滚动样本外窗口" })).toBeNull();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "窗口与参数" }), { button: 0, ctrlKey: false });
  expect(within(screen.getByRole("table", { name: "滚动样本外窗口" })).getByText("2025-06-04 – 2025-07-04")).toBeTruthy();
  expect(post).toHaveBeenCalledWith(expect.stringContaining("/environment/validation"),
    expect.objectContaining({ evidence: {}, baseline: "A", train_sessions: 120 }), "test");
});
