import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { MarketEnvironment } from "./market-environment";

const { readClose, readIntraday, replace } = vi.hoisted(() => ({
  replace: vi.fn(),
  readClose: vi.fn(async () => ({ status: "ok" })),
  readIntraday: vi.fn(async () => ({ status: "closed", trade_date: "2026-11-28", checkpoints: [] })),
}));
vi.mock("@/features/auth/session-context", () => ({ useSession: () => ({ accessToken: "test", user: { id: "qa" } }) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));
vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("./market-monitor-client", async (load) => ({
  ...await load<typeof import("./market-monitor-client")>(),
  readMarketEnvironment: readClose,
  readMarketIntraday: readIntraday,
  readMarketOverview: async () => ({ items: [] }),
  readMarketBreadth: async () => ({ status: "ok", rows: [] }),
  readMarketActivity: async () => ({ status: "ok", rows: [] }),
  readMarketSentiment: async () => ({ status: "ok", rows: [] }),
  readMarketRisk: async () => ({ status: "ok", rows: [] }),
}));

afterEach(() => window.history.replaceState(null, "", "/"));

it("收盘和盘中在主视图切换并分别刷新", async () => {
  const client = new QueryClient();
  render(<QueryClientProvider client={client}><MarketEnvironment /></QueryClientProvider>);
  await screen.findByText("暂无可用的收盘状态");
  expect(readClose).toHaveBeenCalledTimes(1);
  expect(readIntraday).not.toHaveBeenCalled();

  fireEvent.mouseDown(screen.getByRole("tab", { name: "盘中观察" }), { button: 0 });
  await screen.findByText("2026-11-28 休市");
  fireEvent.click(screen.getByRole("button", { name: "刷新当前视图" }));
  await waitFor(() => expect(readIntraday).toHaveBeenCalledTimes(2));
  expect(readClose).toHaveBeenCalledTimes(1);

  expect(window.location.hash).toBe("#intraday");
  expect(screen.queryByRole("tab", { name: "模拟示例" })).toBeNull();
});

it("旧基准入口跳到指数行情", async () => {
  window.history.replaceState(null, "", "/market/overview#benchmarks");
  render(<QueryClientProvider client={new QueryClient()}><MarketEnvironment /></QueryClientProvider>);
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/market/indices#quotes"));
});
