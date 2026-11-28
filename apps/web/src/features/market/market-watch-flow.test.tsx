import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";
import { readWatchlistMarket, readWatchlists, updateWatchlist, type StockWatchlist } from "@/lib/api/watchlists";

import { MarketStockGroupActions } from "./market-add-to-stock-group";
import { MarketInstrumentSearch } from "./market-instrument-search";
import { MarketStockBoard } from "./market-stock-board";
import { stockGroupKey } from "./market-stock-group-state";
import { MarketStockGroups } from "./market-stock-groups";
import { readMarketStockBoard } from "./market-monitor-client";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "test", user: { id: "qa" } }),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("./instrument-market-dialog", () => ({
  useInstrumentMarketDialog: () => null,
  InlineInstrumentMarket: ({ target }: { target: { symbol: string } }) => <h2>{target.symbol} K线</h2>,
}));
vi.mock("@/lib/api/watchlists", async (load) => ({
  ...await load<typeof import("@/lib/api/watchlists")>(),
  readWatchlists: vi.fn(),
  readWatchlistMarket: vi.fn().mockResolvedValue({ status: "unavailable" }),
  updateWatchlist: vi.fn(),
}));
vi.mock("./market-monitor-client", async (load) => ({
  ...await load<typeof import("./market-monitor-client")>(),
  searchMarketInstruments: vi.fn().mockResolvedValue({
    status: "ok", items: [{ kind: "stock", symbol: "600000.SH", name: "浦发银行" }],
  }),
  readMarketStockBoard: vi.fn().mockResolvedValue({
    status: "ok", trade_date: "2026-11-26", trading_days: ["2026-11-27", "2026-11-26"],
    quotes: { limit_up: [], limit_down: [], turnover: [], moves: [], unverified_limits: 0 },
    disclosures: [],
  }),
}));

const date = "2026-11-26T00:00:00Z";
const group = { id: "group-1", name: "主线跟踪", is_default: false, description: null, items: [], created_at: date, updated_at: date };
const defaultGroup = { ...group, id: "default", name: "自选股", is_default: true };
const member = (symbol: string) => ({
  id: symbol, market: "CN", symbol, note: null, priority: 0, target_price: null, stop_loss_price: null,
  created_at: date, updated_at: date,
});
afterEach(() => window.history.replaceState(null, "", "/"));

function renderWithCache(element: React.ReactNode, groups: StockWatchlist[] = [defaultGroup, group]) {
  const client = new QueryClient();
  client.setQueryData(stockGroupKey("qa"), groups);
  vi.mocked(readWatchlists).mockImplementation(async () => client.getQueryData(stockGroupKey("qa")) ?? []);
  render(<QueryClientProvider client={client}><NotificationProvider>{element}</NotificationProvider></QueryClientProvider>);
  return client;
}

it("标的可直接追加到既有股组，立即更新列表并提供该组地址", async () => {
  window.history.replaceState(null, "", "/market/instruments#dashboard");
  vi.mocked(updateWatchlist).mockResolvedValue({ ...group, items: [member("600000.SH")] });
  const client = renderWithCache(<MarketStockGroupActions symbol="600000.SH" name="浦发银行" />);
  fireEvent.click(screen.getByRole("button", { name: "将浦发银行加入其他股组" }));
  const options = await screen.findByRole("dialog", { name: "加入其他股组" });
  expect(within(options).queryByRole("button", { name: /^自选股/ })).toBeNull();
  fireEvent.click(within(options).getByRole("button", { name: /主线跟踪/ }));
  expect(await within(options).findByText("已加入「主线跟踪」")).toBeTruthy();
  expect(updateWatchlist).toHaveBeenCalledWith("test", "group-1", { add_stock_symbols: ["600000.SH"] });
  expect(client.getQueryData(stockGroupKey("qa"))).toEqual([defaultGroup, { ...group, items: [member("600000.SH")] }]);
  const groupLink = within(options).getByRole("link", { name: "查看股组" });
  expect(groupLink.getAttribute("href")).toBe("/market/instruments?group=group-1#groups");
  expect((within(options).getByRole("button", { name: /主线跟踪 已加入/ }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(groupLink);
  expect(window.location.pathname + window.location.search + window.location.hash).toBe("/market/instruments?group=group-1#groups");
});

it("搜索与榜单共享自选状态，一键加入和移除只影响默认股组", async () => {
  vi.mocked(updateWatchlist).mockClear();
  const custom = { ...group, items: [member("600000.SH")] };
  const saved = { ...defaultGroup, items: [{ ...member("600000.SS"), id: "existing-item" }] };
  vi.mocked(updateWatchlist).mockResolvedValueOnce(saved).mockResolvedValueOnce(defaultGroup);
  vi.mocked(readMarketStockBoard).mockResolvedValueOnce({
    status: "ok", trade_date: "2026-11-26", trading_days: ["2026-11-26"],
    quotes: {
      limit_up: [{ symbol: "600000.SH", name: "浦发银行", close: 10, change: 0.1 }],
      limit_down: [], turnover: [], moves: [], move_threshold: 0.05, move_size: 100, turnover_size: 100,
    },
  });
  const open = vi.fn();
  const client = renderWithCache(<>
    <MarketInstrumentSearch scope="stock" stockGroupActions onSelect={open} />
    <MarketStockBoard active />
  </>, [defaultGroup, custom]);
  const search = screen.getByRole("searchbox", { name: "搜索标的" });
  fireEvent.change(search, { target: { value: "浦发" } });
  const results = within(await screen.findByRole("list", { name: "标的搜索结果" }));
  const table = within(await screen.findByRole("table", { name: "涨停榜" }));
  const fromSearch = results.getByRole("button", { name: "自选股 · 浦发银行" });
  const fromBoard = table.getByRole("button", { name: "自选股 · 浦发银行" });
  fireEvent.keyDown(search, { key: "ArrowDown" });
  expect(document.activeElement).toBe(results.getByRole("button", { name: /^浦发银行 600000/ }));
  fireEvent.click(fromSearch);
  await waitFor(() => expect(fromBoard.getAttribute("aria-pressed")).toBe("true"));
  expect(vi.mocked(updateWatchlist).mock.calls[0]).toEqual(["test", "default", { add_stock_symbols: ["600000.SH"] }]);
  expect(open).not.toHaveBeenCalled();
  fireEvent.click(fromBoard);
  await waitFor(() => expect(fromSearch.getAttribute("aria-pressed")).toBe("false"));
  expect(vi.mocked(updateWatchlist).mock.calls[1]).toEqual(["test", "default", { remove_item_ids: ["existing-item"] }]);
  expect(client.getQueryData(stockGroupKey("qa"))).toEqual([defaultGroup, custom]);
});

it("股组在报价缺失时仍可就地查看成分，并能回到原列表焦点", async () => {
  window.history.replaceState(null, "", "/market/instruments?group=group-1#groups");
  const client = renderWithCache(<MarketStockGroups active />);
  client.setQueryData(stockGroupKey("qa"), [{ ...group, items: [member("600000.SH"), member("600519.SH")] }]);
  const first = await screen.findByRole("button", { name: /^600000.SH/ });
  const second = screen.getByRole("button", { name: /^600519.SH/ });
  first.focus();
  fireEvent.keyDown(first, { key: "ArrowDown" });
  expect(document.activeElement).toBe(second);
  fireEvent.click(second);
  expect(await screen.findByRole("heading", { name: "600519.SH K线" })).toBeTruthy();
  expect(new URLSearchParams(window.location.search).get("member")).toBe("600519.SH");
  fireEvent.click(screen.getByRole("button", { name: "返回股组走势" }));
  await waitFor(() => expect(document.activeElement).toBe(second));
  expect(new URLSearchParams(window.location.search).has("member")).toBe(false);
});

it("优先打开默认自选股并锁定组名，保留按成分筛选和指数区间切换", async () => {
  const defaultGroup = { ...group, id: "default", name: "自选股", is_default: true, items: [member("600000.SH"), member("920001.BJ")] };
  vi.mocked(readWatchlistMarket).mockResolvedValueOnce({
    status: "ok", trade_date: "2026-11-26", valid_members: 2,
    rows: [
      { trade_date: "2026-11-25", close: 1000, return_ratio: null, constituents: null },
      { trade_date: "2026-11-26", close: 1020, return_ratio: 0.02, constituents: 2 },
    ],
  });
  const client = new QueryClient();
  client.setQueryData(stockGroupKey("qa"), [group, defaultGroup]);
  render(<QueryClientProvider client={client}><MarketStockGroups active /></QueryClientProvider>);
  expect(screen.getByRole("combobox", { name: "股组" }).textContent).toBe("自选股");
  expect(screen.queryByRole("button", { name: "删除股组" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "编辑成分" }));
  const editor = await screen.findByRole("dialog", { name: "编辑自选股" });
  expect(within(editor).queryByRole("textbox", { name: "股组名称" })).toBeNull();
  fireEvent.click(within(editor).getByRole("button", { name: "取消" }));
  fireEvent.change(screen.getByRole("searchbox", { name: "搜索股组成分" }), { target: { value: "920001" } });
  expect(screen.queryByRole("button", { name: /^600000.SH/ })).toBeNull();
  expect(screen.getByRole("button", { name: /^920001.BJ/ })).toBeTruthy();
  const range = await screen.findByRole("button", { name: "20 日" });
  const requests = vi.mocked(readWatchlistMarket).mock.calls.length;
  fireEvent.click(range);
  expect(range.getAttribute("aria-pressed")).toBe("true");
  expect(vi.mocked(readWatchlistMarket).mock.calls.length).toBe(requests);
  fireEvent.mouseDown(screen.getByRole("tab", { name: "指标与因子" }), { button: 0 });
  expect(screen.getByRole("heading", { name: "趋势质量" })).toBeTruthy();
});

it("榜单从地址恢复交易日和榜单类型，切换类型后保留日期", async () => {
  window.history.replaceState(null, "", "/market/instruments?board=disclosures&day=2026-11-26#dashboard");
  renderWithCache(<MarketStockBoard active />);
  expect(screen.getByRole("tab", { name: "龙虎榜" }).getAttribute("aria-selected")).toBe("true");
  await waitFor(() => expect(vi.mocked(readMarketStockBoard)).toHaveBeenCalledWith("test", "disclosures", "2026-11-26", expect.any(AbortSignal)));
  fireEvent.mouseDown(screen.getByRole("tab", { name: "跌停榜" }), { button: 0 });
  expect(window.location.search).toBe("?board=limit_down&day=2026-11-26");
  await waitFor(() => expect(vi.mocked(readMarketStockBoard)).toHaveBeenLastCalledWith("test", "quotes", "2026-11-26", expect.any(AbortSignal)));
});
