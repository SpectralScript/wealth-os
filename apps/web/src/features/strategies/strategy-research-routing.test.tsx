import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchStrategyResearchRoute, type StrategyResearchRoute } from "@/lib/api/strategy-versions";

import { StrategyResearchRoutingWorkspace } from "./strategy-research-routing";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "sample", user: { id: "alice" } }),
}));
vi.mock("@/lib/api/strategy-versions", () => ({ fetchStrategyResearchRoute: vi.fn() }));

it("系统性风险暂停新增，恢复后仍须核对策略健康度与组合风险", async () => {
  const blocked: StrategyResearchRoute = {
    mode: "cash", market_status: "ok", market: "M6", market_risk: "veto", market_date: "2026-11-27",
    engine_version: "test", market_blocker: "market_risk", versions: [],
    matrix: [{ market: "M6", permissions: { fundamental_revaluation: "pause", sector_etf_rotation: "pause", leadership_momentum: "pause", market_rebound: "pause", stock_reversal: "pause", sentiment_events: "pause" } }],
    definitions: [
      { code: "C2", family: "leadership_momentum", title: "主线龙头强势回踩修复", horizon_sessions: [3, 20], track: "core" },
      { code: "E1", family: "stock_reversal", title: "个股残差反转", track: "experimental" },
      { code: "F1", family: "sentiment_events", title: "短线情绪修复", track: "experimental" },
    ],
  };
  vi.mocked(fetchStrategyResearchRoute).mockResolvedValueOnce(blocked).mockResolvedValueOnce({
    ...blocked, market: "M2", market_risk: "normal", market_blocker: null,
    matrix: [...blocked.matrix!, { market: "M2", permissions: {
      fundamental_revaluation: "priority", sector_etf_rotation: "priority", leadership_momentum: "priority",
      market_rebound: "observe", stock_reversal: "observe", sentiment_events: "observe",
    } }],
    versions: [{ id: "sample", name: "sample", title: "回踩研究样本", version: "1.0.0", project_id: "project",
      review_revision: 2, scope: { sub_strategy: "C2", markets: ["M2"] }, reason: "health_evidence_pending",
      gates: { data: "passed", certification: "passed", market: "passed", health: "pending", risk: "pending" } }],
  });
  render(<QueryClientProvider client={new QueryClient()}><StrategyResearchRoutingWorkspace /></QueryClientProvider>);

  expect(await screen.findByText("现金观察")).toBeTruthy();
  const summary = screen.getByRole("region", { name: "市场状态与路由结论" });
  expect(within(summary).getByRole("heading", { name: "MKT-06 · 系统性风险" })).toBeTruthy();
  expect(within(summary).getByText("暂停新增研究机会")).toBeTruthy();
  const riskyFit = within(screen.getByRole("region", { name: "当前市场适配" }));
  expect(within(riskyFit.getByRole("group", { name: "暂停新增" })).getAllByRole("listitem")).toHaveLength(6);
  expect(riskyFit.getByText("已有模拟头寸继续按原策略与风险流程管理。")).toBeTruthy();
  expect(screen.getByRole("link", { name: "登记子策略与适用范围" })).toBeTruthy();
  expect(screen.queryByText("初始研究周期")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "查看策略说明" }));
  expect(screen.getByRole("heading", { name: "初始研究周期" })).toBeTruthy();
  expect(screen.getByText("3～20 个交易日")).toBeTruthy();
  expect(screen.queryByRole("link", { name: "人工决定" })).toBeNull();
  expect(screen.getByRole("table", { name: "市场环境与策略适配矩阵" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "查看真实持仓" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重新核对" }));
  expect(await screen.findByText("待补同环境历史分布，可纸面跟踪")).toBeTruthy();
  expect(within(summary).getByRole("heading", { name: "MKT-02 · 结构性牛市" })).toBeTruthy();
  expect(within(summary).getByRole("heading", { name: "现金观察" })).toBeTruthy();
  const fit = within(screen.getByRole("region", { name: "当前市场适配" }));
  const priority = within(fit.getByRole("group", { name: "优先研究" }));
  const observe = within(fit.getByRole("group", { name: "条件观察" }));
  expect(priority.getAllByRole("listitem")).toHaveLength(3);
  expect(priority.getByRole("link", { name: "SC · 龙头动量" }).getAttribute("href")).toBe("/quant/strategy-boards#leadership_momentum");
  expect(observe.getAllByRole("listitem")).toHaveLength(3);
  expect(observe.getAllByText("实验策略")).toHaveLength(2);
  expect(screen.getByRole("rowheader", { name: /结构性牛市 当前状态/ }).getAttribute("aria-current")).toBe("true");
  expect(screen.getByRole("link", { name: "核对组合风险" }).getAttribute("href")).toBe("/risk/exposures");
  expect(screen.queryByRole("link", { name: "人工决定" })).toBeNull();
  expect(screen.getByRole("button", { name: "实证复核 sample 1.0.0" })).toBeTruthy();

  fireEvent.pointerDown(screen.getByRole("combobox", { name: "对照其他市场环境" }), {
    button: 0, ctrlKey: false, pointerId: 1, pointerType: "mouse",
  });
  fireEvent.click(await screen.findByRole("option", { name: "MKT-06 · 系统性风险" }));
  const comparison = within(screen.getByRole("region", { name: "市场情景对照" }));
  expect(within(comparison.getByRole("group", { name: "暂停新增" })).getAllByRole("listitem")).toHaveLength(6);
  expect(within(summary).getByRole("heading", { name: "MKT-02 · 结构性牛市" })).toBeTruthy();
});
