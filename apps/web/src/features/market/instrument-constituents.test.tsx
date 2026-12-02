import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, expect, it, vi } from "vitest";

import { InstrumentConstituentsPanel, type ConstituentView, type MarketInstrumentTarget } from "./instrument-market-panels";

const { read, snapshot, pageQuotes } = vi.hoisted(() => ({ read: vi.fn(), snapshot: vi.fn(), pageQuotes: vi.fn() }));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "test", user: { id: "constituents-test" } }),
}));
vi.mock("./market-monitor-client", async (load) => ({
  ...await load<typeof import("./market-monitor-client")>(),
  readMarketConstituents: read,
  readMarketEquitySnapshot: snapshot,
}));
vi.mock("@/lib/api/core", async (load) => ({
  ...await load<typeof import("@/lib/api/core")>(),
  postJson: pageQuotes,
}));

beforeEach(() => {
  read.mockReset();
  snapshot.mockReset().mockResolvedValue({ quotes_status: "ok", indicators_status: "ok", items: {} });
  pageQuotes.mockReset().mockResolvedValue({ items: {} });
  const entries = new Map<string, string>();
  Object.defineProperty(window, "localStorage", { configurable: true, value: {
    getItem: (key: string) => entries.get(key) ?? null,
    setItem: (key: string, value: string) => entries.set(key, value),
  } });
});

function mount(target: MarketInstrumentTarget, tradeDate?: string) {
  const onOpen = vi.fn();
  function TestPanel() {
    const [view, onChange] = useState<ConstituentView>({ keyword: "", page: 0 });
    return <InstrumentConstituentsPanel target={target} tradeDate={tradeDate}
      view={view} onChange={onChange} onOpen={onOpen} />;
  }
  render(<QueryClientProvider client={new QueryClient()}><TestPanel /></QueryClientProvider>);
  return onOpen;
}

it("在完整名单中按名称和代码筛选，可翻到末页并打开带名称的个股详情", async () => {
  const constituents = Array.from({ length: 52 }, (_, i) => ({
    symbol: `${600000 + i}.SH`, name: `样本股票 ${i + 1}`, weight: (i + 1) / 1378,
  }));
  read.mockResolvedValue({
    status: "ok", constituent_basis: "weight_snapshot", constituent_count: 52, constituents,
  });
  const open = mount({ kind: "index", symbol: "000300.SH", name: "沪深300" });
  const table = within(await screen.findByRole("table", { name: "成分股名单" }));
  expect(table.getAllByRole("row")).toHaveLength(26);
  expect(screen.getByText("共 52 只")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "下一页" }));
  fireEvent.click(screen.getByRole("button", { name: "下一页" }));
  expect(table.getByText("样本股票 52")).toBeVisible();
  expect(screen.getByRole("button", { name: "下一页" })).toBeDisabled();

  fireEvent.click(table.getByRole("button", { name: "权重" }));
  expect(table.getByRole("columnheader", { name: "权重" })).toHaveAttribute("aria-sort", "descending");
  expect(table.getAllByRole("row")[1]).toHaveTextContent("样本股票 52");
  expect(screen.getByRole("button", { name: "首页" })).toBeDisabled();

  const search = screen.getByRole("searchbox", { name: "筛选成分股" });
  fireEvent.change(search, { target: { value: "样本股票 30" } });
  expect(table.getAllByRole("row")).toHaveLength(2);
  fireEvent.click(table.getByRole("button", { name: "600029.SH" }));
  expect(open).toHaveBeenCalledWith({ kind: "stock", symbol: "600029.SH", name: "样本股票 30" });
  fireEvent.change(search, { target: { value: "600051.sh" } });
  expect(table.getByText("样本股票 52")).toBeVisible();
  expect(read).toHaveBeenCalledTimes(1);
});

it("富途快照只发送成分表所显示的证券", async () => {
  const constituents = Array.from({ length: 52 }, (_, i) => ({
    symbol: `${600000 + i}.SH`, name: `样本股票 ${i + 1}`, weight: 1 / 52,
  }));
  read.mockResolvedValue({ status: "ok", constituent_basis: "weight_snapshot", constituents });
  mount({ kind: "index", symbol: "000300.SH", name: "沪深300" });
  await screen.findByRole("table", { name: "成分股名单" });
  await waitFor(() => expect(pageQuotes).toHaveBeenCalledTimes(1));
  const [endpoint, first] = pageQuotes.mock.lastCall!;
  expect(endpoint).toBe("/api/v1/market-monitor/page-quotes");
  expect(first.targets).toEqual(constituents.slice(0, 25).map(({ symbol }) => ({ symbol, kind: "stock" })));

  fireEvent.click(screen.getByRole("button", { name: "下一页" }));
  await waitFor(() => expect(pageQuotes).toHaveBeenCalledTimes(2));
  expect(pageQuotes.mock.lastCall![1].targets).toEqual(
    constituents.slice(25, 50).map(({ symbol }) => ({ symbol, kind: "stock" })),
  );
});

it("行业成员可展示没有发布权重的名称及代码", async () => {
  read.mockResolvedValue({ status: "ok", constituent_basis: "industry_membership", constituents: [
    { symbol: "002241.SZ", name: "歌尔股份", weight: null, listing_board: "main" },
  ] });
  mount({ kind: "index", symbol: "801080.SI", name: "电子" });
  expect(await screen.findByText("歌尔股份")).toBeVisible();
  expect(screen.getByText("深交所 · 主板")).toBeVisible();
  expect(screen.queryByRole("columnheader", { name: "权重" })).toBeNull();
});

it("等权成分随行情使用同一个收盘交易日", async () => {
  read.mockResolvedValue({ status: "ok", constituent_basis: "equal_weight_sample", constituents: [
    { symbol: "600000.SH", name: "浦发银行", weight: 0.5 },
  ] });
  mount({ kind: "equal-weight", symbol: "CN-A-EW", name: "全市场等权指数" }, "2026-11-27");
  expect(await screen.findByRole("columnheader", { name: "等权系数" })).toBeVisible();
  expect(read).toHaveBeenCalledWith("test", "CN-A-EW", "2026-11-27", expect.any(AbortSignal));
});


it("按成分批量读取行情，选择指标后保留排序并保存列偏好", async () => {
  read.mockResolvedValue({ status: "ok", observation_date: "2026-10-30", constituents: [
    { symbol: "600000.SH", name: "浦发银行", weight: 0.6 },
    { symbol: "920001.BJ", name: "北交所样本", weight: 0.4 },
  ] });
  snapshot.mockResolvedValue({
    trade_date: "2026-11-27", quotes_status: "ok", indicators_status: "ok", items: {
      "600000.SH": { close: 12.35, turnover_rate: 0.025, pe_ttm: 5.2 },
      "920001.BJ": { close: 11.2, turnover_rate: 0.035, pe_ttm: 6.8 },
    },
  });
  mount({ kind: "index", symbol: "000300.SH", name: "沪深300" });

  const table = within(await screen.findByRole("table", { name: "成分股名单" }));
  expect(await table.findByText("12.35")).toBeVisible();
  expect(table.getByText("2.50%")).toBeVisible();
  fireEvent.click(table.getByRole("button", { name: "换手率" }));
  expect(table.getAllByRole("row")[1]).toHaveTextContent("北交所样本");

  fireEvent.click(screen.getByRole("button", { name: "显示列" }));
  const picker = screen.getByRole("dialog", { name: "成分股显示列" });
  fireEvent.click(within(picker).getByRole("checkbox", { name: "市盈率 TTM" }));
  fireEvent.click(within(picker).getByRole("checkbox", { name: "最新价" }));
  expect(table.getByText("5.20倍")).toBeInTheDocument();
  expect(table.queryByRole("columnheader", { name: "最新价" })).toBeNull();
  expect(table.getByRole("columnheader", { name: "换手率" })).toHaveAttribute("aria-sort", "descending");
  expect(window.localStorage.getItem("wealth-os:constituent-columns:index:constituents-test:v1")).toContain("pe_ttm");

  fireEvent.click(within(picker).getByRole("button", { name: "恢复默认" }));
  expect(table.getByText("12.35")).toBeInTheDocument();
  expect(table.queryByRole("columnheader", { name: "市盈率 TTM" })).toBeNull();
  expect(snapshot).toHaveBeenCalledTimes(1);
  expect(snapshot).toHaveBeenCalledWith("test", {
    include: "all", symbols: ["600000.SH", "920001.BJ"], trade_date: undefined,
  }, expect.any(AbortSignal));
});
