import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";
import { readMarketFavorites, readWatchlistMarketStructure, readWatchlists, updateWatchlist, type StockWatchlist } from "@/lib/api/watchlists";

import { MarketStockGroupActions } from "./market-add-to-stock-group";
import { MarketInstrumentSearch } from "./market-instrument-search";
import { MarketFavoritesWorkspace } from "./market-favorites-workspace";
import { MarketStockBoard } from "./market-stock-board";
import { stockGroupKey } from "./market-stock-group-state";
import { MarketStockGroups } from "./market-stock-groups";
import { readMarketStockBoard } from "./market-monitor-client";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "test", user: { id: "qa" } }),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));
const openGroup = vi.hoisted(() => vi.fn());
vi.mock("./instrument-market-dialog", () => ({
  useInstrumentMarketDialog: () => ({ open: openGroup, remove: vi.fn() }),
}));
vi.mock("@/lib/api/watchlists", async (load) => ({
  ...await load<typeof import("@/lib/api/watchlists")>(),
  readWatchlists: vi.fn(),
  readMarketFavorites: vi.fn().mockResolvedValue([]),
  readWatchlistMarketStructure: vi.fn().mockResolvedValue({ status: "unavailable", group: { top_k: 2, rows: [] } }),
  readWatchlistConstituents: vi.fn().mockResolvedValue({ status: "empty" }),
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
  window.history.replaceState(null, "", "/market/indices/groups");
  vi.mocked(updateWatchlist).mockResolvedValue({ ...group, items: [member("600000.SH")] });
  const client = renderWithCache(<MarketStockGroupActions symbol="600000.SH" name="浦发银行" />);
  fireEvent.click(screen.getByRole("button", { name: "将浦发银行加入其他股票分组" }));
  const options = await screen.findByRole("dialog", { name: "加入其他股票分组" });
  expect(within(options).queryByRole("button", { name: /^自选股/ })).toBeNull();
  fireEvent.click(within(options).getByRole("button", { name: /主线跟踪/ }));
  expect(await within(options).findByText("已加入「主线跟踪」")).toBeTruthy();
  expect(updateWatchlist).toHaveBeenCalledWith("test", "group-1", { add_stock_symbols: ["600000.SH"] });
  expect(client.getQueryData(stockGroupKey("qa"))).toEqual([defaultGroup, { ...group, items: [member("600000.SH")] }]);
  const groupLink = within(options).getByRole("link", { name: "查看股票分组" });
  expect(groupLink.getAttribute("href")).toBe("/market/indices/groups?group=group-1");
  expect((within(options).getByRole("button", { name: /主线跟踪 已加入/ }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(groupLink);
  expect(window.location.pathname + window.location.search + window.location.hash).toBe("/market/indices/groups?group=group-1");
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
  expect(vi.mocked(updateWatchlist).mock.calls[0]).toEqual(["test", "default", {
    add_stock_symbols: ["600000.SH"], stock_display_names: { "600000.SH": "浦发银行" },
  }]);
  expect(open).not.toHaveBeenCalled();
  fireEvent.click(fromBoard);
  await waitFor(() => expect(fromSearch.getAttribute("aria-pressed")).toBe("false"));
  expect(vi.mocked(updateWatchlist).mock.calls[1]).toEqual(["test", "default", { remove_item_ids: ["existing-item"] }]);
  expect(client.getQueryData(stockGroupKey("qa"))).toEqual([defaultGroup, custom]);
});

it("分组地址和列表名称都直接打开自编行情", async () => {
  openGroup.mockClear();
  window.history.replaceState(null, "", "/market/indices/groups?group=group-1");
  renderWithCache(<MarketStockGroups active />, [defaultGroup, { ...group, items: [member("600000.SH")] }]);
  await waitFor(() => expect(openGroup).toHaveBeenCalledWith({ kind: "stock-group", symbol: group.id, name: group.name }));
  fireEvent.click(screen.getByRole("button", { name: "主线跟踪" }));
  expect(openGroup).toHaveBeenLastCalledWith({ kind: "stock-group", symbol: group.id, name: group.name }, "chart");
  expect(screen.queryByRole("button", { name: "查看主线跟踪指数" })).toBeNull();
  expect(await screen.findByText("暂时无法读取分组行情")).toBeTruthy();
});

it("自定义股票分组保留轮动和成分编辑，自选股独立跟踪", async () => {
  vi.mocked(readWatchlistMarketStructure).mockResolvedValueOnce({
    status: "ok", trade_date: "2026-11-26", group: { top_k: 2, rows: [] },
  });
  renderWithCache(<MarketStockGroups active />);
  const table = screen.getByRole("table", { name: "股票分组强度与内部广度" });
  expect(await screen.findByRole("heading", { name: "分组轮动对比" })).toBeTruthy();
  expect(within(table).queryByRole("button", { name: "删除自选股" })).toBeNull();
  expect(within(table).queryByRole("button", { name: "编辑自选股" })).toBeNull();
  fireEvent.click(within(table).getByRole("button", { name: "编辑主线跟踪" }));
  const editor = await screen.findByRole("dialog", { name: "编辑股票分组" });
  expect(within(editor).getByRole("textbox", { name: "分组名称" })).toBeTruthy();
  fireEvent.click(within(editor).getByRole("button", { name: "取消" }));
  fireEvent.change(screen.getByRole("searchbox", { name: "筛选分组" }), { target: { value: "主线" } });
  expect(within(table).queryByRole("button", { name: /^自选股$/ })).toBeNull();
  expect(within(table).getByRole("button", { name: /^主线跟踪$/ })).toBeTruthy();
});

it("个人自选从原有股票星标及新分类加载，板块与同代码指数各自打开", async () => {
  openGroup.mockClear();
  vi.mocked(readMarketFavorites).mockResolvedValueOnce([
    { kind: "index", symbol: "801780.SI", name: "银行指数", created_at: date },
    { kind: "industry", symbol: "801780.SI", name: "银行板块", created_at: date },
    { kind: "market-board", symbol: "star", name: "科创板", created_at: date },
  ]);
  renderWithCache(<MarketFavoritesWorkspace />, [
    { ...defaultGroup, items: [{ ...member("600000.SS"), display_name: "浦发银行" }] },
    group,
  ]);
  expect(screen.getByRole("button", { name: "浦发银行" })).toBeTruthy();
  const board = await screen.findByRole("button", { name: "银行板块" });
  expect(screen.queryByText("科创板", { exact: true })).toBeNull();
  fireEvent.click(board);
  expect(openGroup).toHaveBeenLastCalledWith({
    kind: "board", symbol: "801780.SI", name: "银行板块", boardKind: "industry",
  });
  fireEvent.click(screen.getByRole("button", { name: "银行指数" }));
  expect(openGroup).toHaveBeenLastCalledWith({ kind: "index", symbol: "801780.SI", name: "银行指数" });
  fireEvent.mouseDown(screen.getByRole("tab", { name: "板块" }), { button: 0 });
  expect(screen.queryByRole("button", { name: "银行指数" })).toBeNull();
  expect(screen.getByRole("button", { name: "银行板块" })).toBeTruthy();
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
