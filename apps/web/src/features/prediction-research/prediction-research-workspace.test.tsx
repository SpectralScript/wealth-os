import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { fetchMarketRisk } from "@/lib/api/prediction-research";

import { PredictionResearchWorkspace } from "./prediction-research-workspace";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "viewer", user: { id: "viewer" } }),
}));
vi.mock("@/lib/api/prediction-research", async (original) => ({
  ...await original<typeof import("@/lib/api/prediction-research")>(),
  fetchPredictionCatalog: async () => [{
    code: "market", name: "市场", tasks: [{
      name: "市场风险", code: "M03", task_id: "market.risk", stage: "forecast",
      scope: "market", priority: "P0", paradigms: [], horizons: [5], factor_categories: [],
    }],
  }],
  fetchModelPublications: async () => [],
  fetchMarketRisk: vi.fn(async () => ({ forecast: null, message: "等待发布" })),
}));

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
  vi.clearAllMocks();
});

function renderWorkspace() {
  render(<QueryClientProvider client={new QueryClient()}><PredictionResearchWorkspace /></QueryClientProvider>);
}

it("任务目录与模型列表共用报告入口，返回时保留原视图", async () => {
  renderWorkspace();
  const link = await screen.findByRole("link", { name: "查看 市场风险 评估" });
  expect(fetchMarketRisk).not.toHaveBeenCalled();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "任务目录" }), { button: 0 });
  const target = screen.getByRole("link", { name: "查看 市场风险 评估" });
  expect(target.getAttribute("href")).toBe(link.getAttribute("href"));
  fireEvent.click(target);
  expect(await screen.findByText("等待发布")).toBeTruthy();
  expect(fetchMarketRisk).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole("table", { name: "预测任务目录" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "返回任务目录" }));
  expect(screen.getByRole("table", { name: "预测任务目录" })).toBeTruthy();
  expect(window.location.hash).toBe("");
});

it("从报告链接直接打开后可返回模型列表", async () => {
  window.history.replaceState(null, "", "/research/predictions#market-risk-forecast");
  renderWorkspace();
  fireEvent.click(await screen.findByRole("button", { name: "返回模型列表" }));
  expect(await screen.findByRole("table", { name: "模型版本概览" })).toBeTruthy();
});
