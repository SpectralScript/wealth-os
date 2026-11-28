import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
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
    definitions: [{ code: "C2", family: "leadership_momentum", title: "主线龙头强势回踩修复", horizon_sessions: [3, 20], track: "core" }],
  };
  vi.mocked(fetchStrategyResearchRoute).mockResolvedValueOnce(blocked).mockResolvedValueOnce({
    ...blocked, market: "M2", market_risk: "normal", market_blocker: null,
    versions: [{ id: "sample", name: "sample", title: "回踩研究样本", version: "1.0.0", project_id: "project",
      review_revision: 2, scope: { sub_strategy: "C2", markets: ["M2"] }, reason: "health_evidence_pending",
      gates: { data: "passed", certification: "passed", market: "passed", health: "pending", risk: "pending" } }],
  });
  render(<QueryClientProvider client={new QueryClient()}><StrategyResearchRoutingWorkspace /></QueryClientProvider>);

  expect(await screen.findByText("现金观察")).toBeTruthy();
  expect(screen.getByRole("link", { name: "登记子策略与适用范围" })).toBeTruthy();
  fireEvent.click(screen.getByText("初始研究周期"));
  expect(screen.getByText("3～20 个交易日")).toBeTruthy();
  expect(screen.queryByRole("link", { name: "人工决定" })).toBeNull();
  expect(screen.getByRole("table", { name: "市场环境与策略适配矩阵" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "核对已有持仓" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重新核对" }));
  expect(await screen.findByText("待补同环境历史分布，可纸面跟踪")).toBeTruthy();
  expect(screen.getByRole("link", { name: "核对组合风险" }).getAttribute("href")).toBe("/risk/exposures");
  expect(screen.queryByRole("link", { name: "人工决定" })).toBeNull();
  expect(screen.getByRole("button", { name: "实证复核 sample 1.0.0" })).toBeTruthy();
});
