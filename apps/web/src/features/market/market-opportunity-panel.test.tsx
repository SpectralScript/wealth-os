import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { fetchStrategyResearchRoute, type StrategyResearchRoute } from "@/lib/api/strategy-versions";

import { readMarketEnvironmentExamples } from "./market-monitor-client";
import { MarketOpportunityPanel } from "./market-opportunity-panel";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "viewer", user: { id: "viewer", roles: ["viewer"] } }),
}));
vi.mock("./market-monitor-client", async (importOriginal) => ({
  ...await importOriginal<typeof import("./market-monitor-client")>(),
  readMarketEnvironmentExamples: vi.fn(),
}));

import { MarketResearchWorkspace } from "./market-research-workspace";

afterEach(() => window.history.replaceState(null, "", "/market/validation"));

vi.mock("@/lib/api/strategy-versions", () => ({ fetchStrategyResearchRoute: vi.fn() }));

const paused = {
  fundamental_revaluation: "pause", sector_etf_rotation: "pause", leadership_momentum: "pause",
  market_rebound: "pause", stock_reversal: "pause", sentiment_events: "pause",
} as const;
const route: StrategyResearchRoute = {
  mode: "cash", market_status: "ok", market: "M2", market_date: "2026-11-27",
  engine_version: "market-regime/v5", market_risk: "normal", market_blocker: null,
  matrix: [
    { market: "M2", permissions: {
      ...paused, fundamental_revaluation: "priority", sector_etf_rotation: "priority",
      leadership_momentum: "priority", market_rebound: "observe", stock_reversal: "observe", sentiment_events: "observe",
    } },
    { market: "M6", permissions: paused },
  ],
  definitions: [], versions: [],
};

it("路由模拟使用当前六类策略矩阵，切换系统性风险后全部暂停", async () => {
  const mock = vi.mocked(fetchStrategyResearchRoute);
  mock.mockClear().mockResolvedValue(route);
  render(<QueryClientProvider client={new QueryClient()}><MarketResearchWorkspace /></QueryClientProvider>);
  expect(screen.getByRole("link", { name: "查看固定回测记录" })).toBeTruthy();
  expect(mock).not.toHaveBeenCalled();

  fireEvent.mouseDown(screen.getByRole("tab", { name: "路由模拟" }), { button: 0 });
  expect(await screen.findByText("SF · 情绪事件")).toBeTruthy();
  expect(within(screen.getByRole("group", { name: "优先研究" })).getAllByRole("listitem")).toHaveLength(3);
  fireEvent.pointerDown(screen.getByRole("combobox", { name: "假设市场环境" }), {
    button: 0, ctrlKey: false, pointerId: 1, pointerType: "mouse",
  });
  fireEvent.click(await screen.findByRole("option", { name: "MKT-06 · 系统性风险" }));
  await waitFor(() => expect(within(screen.getByRole("group", { name: "暂停新增" })).getAllByRole("listitem")).toHaveLength(6));
  expect(mock).toHaveBeenCalledTimes(1);
});

it("收盘策略路由显示现金观察，系统性风险时显示六类策略暂停新增", async () => {
  vi.mocked(fetchStrategyResearchRoute).mockResolvedValue({
    ...route, market: "M6", market_risk: "veto", market_blocker: "market_risk",
  });
  render(<QueryClientProvider client={new QueryClient()}><MarketOpportunityPanel /></QueryClientProvider>);
  expect(await screen.findByText("现金观察")).toBeTruthy();
  expect(screen.getByText("市场风控暂停研究路由。")).toBeTruthy();
  expect(within(screen.getByRole("group", { name: "优先研究" })).queryAllByRole("listitem")).toHaveLength(0);
  expect(within(screen.getByRole("group", { name: "暂停新增" })).getAllByRole("listitem")).toHaveLength(6);
  expect(screen.getByRole("link", { name: "查看路由详情" }).getAttribute("href")).toBe("/quant/routing");
});

it("只在典型实例标签打开后读取实例，切换时保留候选假设和证据缺口", async () => {
  const mock = vi.mocked(readMarketEnvironmentExamples);
  mock.mockResolvedValue([
    {
      id: "defensive_divergence", hypothesis: null, market: "M0", reason: "missing", risk: "unknown",
      metrics: [{ code: "csi300_return20", value: 0.05 }, { code: "equal_return20", value: -0.04 }],
      rule_market: "M1", checks: { breadth20_strong: false }, industries: [],
    },
    {
      id: "technology_rebound", hypothesis: "M4", market: "M0", reason: "missing", risk: "unknown",
      metrics: [{ code: "breadth_repair", value: 0.48, previous: 0.25 }],
      rule_market: "M4", checks: { advancing: null }, industries: [],
    },
    {
      id: "communication_leadership", hypothesis: "M2", market: "M0", reason: "missing", risk: "unknown",
      metrics: [{ code: "communication_return20", value: 0.22 }],
      rule_market: "M2", checks: { sector_leader: null },
      industries: [{ name: "通信", relative20: 0.212, checks: { industry_persistence: true } }],
    },
  ]);
  render(<QueryClientProvider client={new QueryClient()}>
    <MarketResearchWorkspace />
  </QueryClientProvider>);
  expect(mock).not.toHaveBeenCalled();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "典型实例" }), { button: 0 });
  expect(await screen.findByText("+5.0%")).toBeTruthy();
  expect(screen.getByText("假设数据")).toBeTruthy();
  expect(screen.getByRole("tablist", { name: "行情研究视图" }).getAttribute("data-tab-level")).toBe("1");
  expect(screen.getByRole("tablist", { name: "市场实例" }).getAttribute("data-tab-level")).toBe("2");

  fireEvent.mouseDown(screen.getByRole("tab", { name: "科技下跌后反弹" }), { button: 0 });
  expect(screen.getByText("25% → 48%")).toBeTruthy();
  expect(screen.getByText("MKT-04 · 下跌后修复 候选特征")).toBeTruthy();
  expect(screen.getByText("模型判定 · MKT-00 · 待分类")).toBeTruthy();
  expect(screen.getByText("风险证据未提供")).toBeTruthy();
  expect(screen.getByText("AR5 > 55%").nextElementSibling?.textContent).toBe("待核验");

  fireEvent.mouseDown(screen.getByRole("tab", { name: "横盘中的通信主线" }), { button: 0 });
  expect(screen.getByText("+22.0%")).toBeTruthy();
  expect(screen.getByText("MKT-02 · 结构性牛市 候选特征")).toBeTruthy();
  expect(mock).toHaveBeenCalledTimes(1);
});

it("识别原理展示三层证据用途，四种走势示意独立于行情与路由模拟请求", async () => {
  const simulationCalls = vi.mocked(fetchStrategyResearchRoute).mock.calls.length;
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
  expect(screen.getByRole("link", { name: "样本外验证" }).getAttribute("href")).toBe("/market/validation");
  expect(fetchStrategyResearchRoute).toHaveBeenCalledTimes(simulationCalls);
  expect(readMarketEnvironmentExamples).toHaveBeenCalledTimes(exampleCalls);
});
