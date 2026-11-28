import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";

import { MarketAnalysisWorkspace } from "./market-analysis-workspace";
import { searchMarketInstruments } from "./market-monitor-client";

const fixedClient = vi.hoisted(() => ({
  listFixedDataVersions: vi.fn(), getFixedDataVersion: vi.fn(), getMarketChart: vi.fn(),
}));
vi.mock("@/features/auth/session-context", () => ({ useSession: () => ({ accessToken: "test", user: { id: "qa" } }) }));
vi.mock("@/features/data-platform/use-data-platform-client", () => ({
  useDataPlatformClient: () => ({ client: fixedClient, isAuthenticated: true, cacheScope: "qa" }),
}));
vi.mock("./instrument-market-dialog", () => ({
  InlineInstrumentMarket: ({ target }: { target: { kind: string; symbol: string } }) => <h2>{target.kind} {target.symbol}</h2>,
  useInstrumentMarketDialog: () => null,
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("@/lib/api/watchlists", async (load) => ({
  ...await load<typeof import("@/lib/api/watchlists")>(),
  readWatchlists: vi.fn().mockResolvedValue([]),
}));
vi.mock("./market-monitor-client", async (importOriginal) => ({
  ...await importOriginal<typeof import("./market-monitor-client")>(),
  searchMarketInstruments: vi.fn().mockResolvedValue({ status: "ok", items: [
    { kind: "fund", symbol: "159915.SZ", name: "创业板ETF" },
  ] }),
}));

function renderWorkspace(props: Parameters<typeof MarketAnalysisWorkspace>[0]) {
  return render(<QueryClientProvider client={new QueryClient()}><NotificationProvider>
    <MarketAnalysisWorkspace {...props} />
  </NotificationProvider></QueryClientProvider>);
}

afterEach(() => window.history.replaceState(null, "", "/"));

it("基金深链接直接打开详情，按名称搜索后同步最近标的和地址", async () => {
  window.history.replaceState(null, "", "/market/instruments?kind=fund&symbol=510300.SH");
  renderWorkspace({ mode: "instruments", initialKind: "fund", initialSymbol: "510300.SH" });
  expect(screen.getByRole("heading", { name: "fund 510300.SH" })).toBeTruthy();
  const input = screen.getByRole("combobox", { name: "搜索行情标的" }) as HTMLInputElement;
  fireEvent.change(input, { target: { value: "创业板 ETF" } });
  fireEvent.click(await screen.findByRole("option", { name: /创业板ETF/ }));
  expect(screen.getByRole("heading", { name: "fund 159915.SZ" })).toBeTruthy();
  expect(window.location.search).toBe("?kind=fund&symbol=159915.SZ");
  expect(screen.getByRole("tab", { name: "标的行情" }).getAttribute("aria-selected")).toBe("true");

  const recent = within(screen.getByRole("navigation", { name: "最近查看" }));
  const codes = () => recent.getAllByRole("button").map((button) => button.textContent);
  expect(codes()).toEqual([expect.stringContaining("159915.SZ"), "510300.SH"]);
  expect(recent.getByRole("button", { name: /创业板ETF/ })).toBeTruthy();
  fireEvent.click(recent.getByRole("button", { name: "510300.SH" }));
  expect(input.value).toBe("510300.SH");
  expect(window.location.search).toBe("?kind=fund&symbol=510300.SH");
  expect(codes()).toEqual([expect.stringContaining("159915.SZ"), "510300.SH"]);
});

it("股票搜索同时标注挂牌交易所和上市板别", async () => {
  vi.mocked(searchMarketInstruments).mockResolvedValueOnce({ status: "ok", items: [
    { kind: "stock", symbol: "688001.SH", name: "科创样本", listing_board: "star" },
    { kind: "stock", symbol: "920001.BJ", name: "北交所样本", listing_board: "beijing" },
  ] });
  renderWorkspace({ mode: "instruments" });
  fireEvent.change(screen.getByRole("searchbox", { name: "搜索行情标的" }), { target: { value: "样本" } });
  const results = within(await screen.findByRole("list", { name: "标的搜索结果" }));
  const star = results.getByRole("button", { name: /^科创样本 688001/ });
  expect(within(star).getByText("上交所 · 科创板")).toBeTruthy();
  const beijing = results.getByRole("button", { name: /^北交所样本 920001/ });
  expect(within(beijing).getByText("北交所")).toBeTruthy();
  expect(beijing.textContent).not.toContain("北交所 · 北交所");
});

it("从导航进入股票与基金先提供标的查询，榜单与固定版本各有入口", () => {
  window.history.replaceState(null, "", "/market/instruments");
  renderWorkspace({ mode: "instruments" });
  expect(screen.getByRole("tab", { name: "标的行情" }).getAttribute("aria-selected")).toBe("true");
  expect(screen.getByRole("searchbox", { name: "搜索行情标的" })).toBeTruthy();
  expect(screen.queryByRole("tab", { name: "固定版本" })).toBeNull();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "股票榜单" }), { button: 0, ctrlKey: false });
  expect(window.location.hash).toBe("#dashboard");
  fireEvent.click(screen.getByRole("button", { name: "固定版本" }));
  expect(window.location.hash).toBe("#versions");
  expect(document.activeElement).toBe(screen.getByRole("heading", { name: "固定版本行情" }));
  fireEvent.click(screen.getByRole("button", { name: "返回行情" }));
  expect(screen.getByRole("tab", { name: "股票榜单" }).getAttribute("aria-selected")).toBe("true");
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "固定版本" }));
});

it("固定版本进入即读最近窗口，预取在版本起点截断", async () => {
  const reference = { id: "version-1", label: "固定日线", registered_at: "2026-11-26T00:00:00Z" };
  fixedClient.getMarketChart.mockClear();
  fixedClient.listFixedDataVersions.mockResolvedValue({ items: [reference], next_cursor: null });
  fixedClient.getFixedDataVersion.mockResolvedValue({
    reference, business_time_start: "2026-01-01T00:00:00Z", business_time_end: "2026-11-26T00:00:00Z",
  });
  fixedClient.getMarketChart.mockImplementation(async (_id, { symbol, start }) => ({
    symbol, reference, rows: [{ trade_date: start, close: 10 }],
  }));
  window.history.replaceState(null, "", "/market/instruments?symbol=600000.SH#versions");
  renderWorkspace({ mode: "instruments", initialKind: "stock", initialSymbol: "600000.SH" });
  expect(await screen.findByRole("heading", { name: "600000.SH" })).toBeTruthy();
  await waitFor(() => expect(fixedClient.getMarketChart).toHaveBeenCalledTimes(2));
  expect(fixedClient.getMarketChart.mock.calls.map(([id, query]) => [id, query])).toEqual([
    ["version-1", { symbol: "600000.SH", start: "2026-05-26", end: "2026-11-26" }],
    ["version-1", { symbol: "600000.SH", start: "2026-01-01", end: "2026-05-26" }],
  ]);
});
