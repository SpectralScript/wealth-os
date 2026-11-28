import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { readMarketEnvironmentExamples, readMarketOpportunitySimulation } from "./market-monitor-client";
import { OpportunityResults } from "./market-opportunity-panel";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "viewer", user: { id: "viewer", roles: ["viewer"] } }),
}));
vi.mock("./market-monitor-client", async (importOriginal) => ({
  ...await importOriginal<typeof import("./market-monitor-client")>(),
  readMarketOpportunitySimulation: vi.fn(),
  readMarketEnvironmentExamples: vi.fn(),
}));

import { MarketResearchWorkspace } from "./market-research-workspace";

afterEach(() => window.history.replaceState(null, "", "/market/validation"));

const simulation: OpenApiSchemas["MarketOpportunitiesRead"] = {
  version: "market-opportunity/v1", source: "simulation", summary: "priorities", priorities: ["A"],
  metrics: { momentum: 0.8 },
  rows: [{
    strategy: "A", score: 78.1, coverage: 1, threshold: 65, status: "priority", reason: "qualified",
    factors: [{ factor: "momentum", value: 0.8, weight: 3 }], missing_core: [], weak_core: [],
  }],
};

it("切换到模拟时才请求合成场景，极高风险保留评分并停止路由", async () => {
  const mock = vi.mocked(readMarketOpportunitySimulation);
  mock.mockImplementation(async (_token, scenario) => scenario.risk === "extreme" ?
    { ...simulation, summary: "veto", priorities: [],
      rows: [{ ...simulation.rows[0], status: "veto", reason: "risk" }] } : simulation);
  const client = new QueryClient();
  render(<QueryClientProvider client={client}>
    <MarketResearchWorkspace />
  </QueryClientProvider>);
  expect(mock).not.toHaveBeenCalled();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "路由模拟" }), { button: 0 });
  const table = await screen.findByRole("table", { name: "模拟策略路由结果" });
  expect(within(table).getByText("78.1")).toBeTruthy();
  expect(within(table).getByText("优先研究")).toBeTruthy();
  fireEvent.pointerDown(screen.getByRole("combobox", { name: "市场风险" }), {
    button: 0, ctrlKey: false, pointerId: 1, pointerType: "mouse",
  });
  fireEvent.click(await screen.findByRole("option", { name: "极高" }));
  await waitFor(() => expect(screen.getByText("独立风险否决，暂停研究路由")).toBeTruthy());
  expect(mock.mock.lastCall?.[1]).toMatchObject({ market: "M2", risk: "extreme" });
  expect(screen.getByText("78.1")).toBeTruthy();
  expect(screen.queryByText("优先研究")).toBeNull();
});

it("收盘机会卡片在预期差缺失时保留待核验信息", () => {
  render(<OpportunityResults report={{
    ...simulation,
    source: "close",
    summary: "pending",
    priorities: [],
    rows: [{
      ...simulation.rows[0], strategy: "E", status: "pending",
      reason: "missing_evidence", missing_core: ["event_surprise"],
    }],
  }} date="2026-11-27" />);
  expect(screen.getByText("缺少事件预期差")).toBeTruthy();
  expect(screen.getByText("2026-11-27 收盘")).toBeTruthy();
  expect(screen.getByRole("link", { name: "研究假设" })).toBeTruthy();
});

it("只在典型实例标签打开后读取实例，切换时保留候选假设和证据缺口", async () => {
  const mock = vi.mocked(readMarketEnvironmentExamples);
  const report: OpenApiSchemas["MarketOpportunitiesRead"] = {
    ...simulation, priorities: [], summary: "pending", rows: [],
  };
  mock.mockResolvedValue([
    {
      id: "defensive_divergence", hypothesis: null, market: "M0", reason: "missing", risk: "unknown",
      metrics: [{ code: "csi300_return20", value: 0.05 }, { code: "equal_return20", value: -0.04 }],
      rule_market: "M1", checks: { breadth20_strong: false }, industries: [],
      focus: [], opportunities: report,
    },
    {
      id: "technology_rebound", hypothesis: "M4", market: "M0", reason: "missing", risk: "unknown",
      metrics: [{ code: "breadth_repair", value: 0.48, previous: 0.25 }],
      rule_market: "M4", checks: { advancing: null }, industries: [],
      focus: ["C"], opportunities: report,
    },
    {
      id: "communication_leadership", hypothesis: "M2", market: "M0", reason: "missing", risk: "unknown",
      metrics: [{ code: "communication_return20", value: 0.22 }],
      rule_market: "M2", checks: { sector_leader: null },
      industries: [{ name: "通信", relative20: 0.212, checks: { industry_persistence: true } }],
      focus: ["B"], opportunities: report,
    },
  ]);
  render(<QueryClientProvider client={new QueryClient()}>
    <MarketResearchWorkspace />
  </QueryClientProvider>);
  expect(mock).not.toHaveBeenCalled();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "典型实例" }), { button: 0 });
  expect(await screen.findByText("+5.0%")).toBeTruthy();
  expect(screen.getByText("假设数据")).toBeTruthy();

  fireEvent.mouseDown(screen.getByRole("tab", { name: "科技下跌后反弹" }), { button: 0 });
  expect(screen.getByText("25% → 48%")).toBeTruthy();
  expect(screen.getByText("M4 候选特征")).toBeTruthy();
  expect(screen.getByText("模型判定 · M0 未知或混合")).toBeTruthy();
  expect(screen.getByText("C 超跌反弹")).toBeTruthy();
  expect(screen.getByText(/研究路由待确认/)).toBeTruthy();
  expect(screen.getByText("AR5 > 55%").nextElementSibling?.textContent).toBe("待核验");

  fireEvent.mouseDown(screen.getByRole("tab", { name: "横盘中的通信主线" }), { button: 0 });
  expect(screen.getByText("+22.0%")).toBeTruthy();
  expect(screen.getByText("B 主升浪加速")).toBeTruthy();
  expect(mock).toHaveBeenCalledTimes(1);
});

it("识别原理展示三层证据用途，四种走势示意独立于行情与路由模拟请求", async () => {
  const simulationCalls = vi.mocked(readMarketOpportunitySimulation).mock.calls.length;
  const exampleCalls = vi.mocked(readMarketEnvironmentExamples).mock.calls.length;
  render(<QueryClientProvider client={new QueryClient()}>
    <MarketResearchWorkspace />
  </QueryClientProvider>);

  expect(screen.queryByRole("region", { name: "市场环境的三个层次" })).toBeNull();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "识别原理" }), { button: 0 });
  const layers = await screen.findByRole("region", { name: "市场环境的三个层次" });
  for (const name of ["市场驱动力", "参与者行为", "可观测市场特征"]) {
    expect(within(layers).getByRole("heading", { name })).toBeTruthy();
  }
  expect(within(layers).getByRole("link", { name: "核对收盘证据" }).getAttribute("href")).toBe("/market/overview#market-state-title");
  expect(screen.getByText("模拟走势")).toBeTruthy();
  expect(screen.getByText("动量、突破、主升浪")).toBeTruthy();

  fireEvent.mouseDown(screen.getByRole("tab", { name: "均值回归" }), { button: 0 });
  expect(screen.getByText("区间波段、反弹")).toBeTruthy();
  expect(screen.queryByText("动量、突破、主升浪")).toBeNull();

  fireEvent.mouseDown(screen.getByRole("tab", { name: "结构性行情" }), { button: 0 });
  expect(screen.getByText(/宽基近似横盘，同期强势行业逐步跑赢/)).toBeTruthy();

  fireEvent.mouseDown(screen.getByRole("tab", { name: "风险释放" }), { button: 0 });
  expect(screen.getByText("空仓观察、复核退出与风险条件")).toBeTruthy();
  expect(screen.getByRole("link", { name: "样本外对照实验" }).getAttribute("href")).toBe("/market/validation");
  expect(readMarketOpportunitySimulation).toHaveBeenCalledTimes(simulationCalls);
  expect(readMarketEnvironmentExamples).toHaveBeenCalledTimes(exampleCalls);
});
