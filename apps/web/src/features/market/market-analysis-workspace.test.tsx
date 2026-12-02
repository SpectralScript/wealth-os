import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";

import { MarketAnalysisWorkspace } from "./market-analysis-workspace";
import { searchMarketInstruments } from "./market-monitor-client";

const fixedClient = vi.hoisted(() => ({
  listFixedDataVersions: vi.fn(), getFixedDataVersion: vi.fn(), getMarketChartHistory: vi.fn(),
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
const replace = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));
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
  const input = screen.getByRole("combobox", { name: "搜索 ETF 或场内基金" }) as HTMLInputElement;
  fireEvent.change(input, { target: { value: "创业板 ETF" } });
  fireEvent.click(await screen.findByRole("option", { name: /创业板ETF/ }));
  expect(screen.getByRole("heading", { name: "fund 159915.SZ" })).toBeTruthy();
  expect(window.location.search).toBe("?kind=fund&symbol=159915.SZ");
  expect(screen.getByRole("tab", { name: "ETF / 场内基金" }).getAttribute("aria-selected")).toBe("true");

  const recent = within(screen.getByRole("navigation", { name: "最近查看" }));
  const codes = () => recent.getAllByRole("button").map((button) => button.textContent);
  expect(codes()).toEqual([expect.stringContaining("159915.SZ"), "510300.SH"]);
  expect(recent.getByRole("button", { name: /创业板ETF/ })).toBeTruthy();
  fireEvent.click(recent.getByRole("button", { name: "510300.SH" }));
  expect(input.value).toBe("510300.SH");
  expect(window.location.search).toBe("?kind=fund&symbol=510300.SH");
  expect(codes()).toEqual([expect.stringContaining("159915.SZ"), "510300.SH"]);
});

it("股票搜索标注沪深股票的交易所和上市板别并排除北交所股票", async () => {
  vi.mocked(searchMarketInstruments).mockResolvedValueOnce({ status: "ok", items: [
    { kind: "stock", symbol: "688001.SH", name: "科创样本", listing_board: "star" },
    { kind: "stock", symbol: "920001.BJ", name: "北交所样本", listing_board: "beijing" },
  ] });
  renderWorkspace({ mode: "instruments" });
  fireEvent.change(screen.getByRole("searchbox", { name: "搜索股票" }), { target: { value: "样本" } });
  const results = within(await screen.findByRole("list", { name: "标的搜索结果" }));
  const star = results.getByRole("button", { name: /^科创样本 688001/ });
  expect(within(star).getByText("上交所 · 科创板")).toBeTruthy();
  expect(results.queryByRole("button", { name: /^北交所样本 920001/ })).toBeNull();
});

it("北交所股票深链接展示提示并不加载行情", () => {
  renderWorkspace({ mode: "instruments", initialKind: "stock", initialSymbol: "920001.BJ" });
  expect(screen.getByText("暂不支持北交所股票")).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "stock 920001.BJ" })).toBeNull();
});

it("从导航进入股票与ETF先展示股票和 ETF，榜单与固定版本各有入口", () => {
  window.history.replaceState(null, "", "/market/instruments");
  renderWorkspace({ mode: "instruments" });
  expect(screen.getByRole("tab", { name: "股票" }).getAttribute("aria-selected")).toBe("true");
  expect(screen.getByRole("searchbox", { name: "搜索股票" })).toBeTruthy();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "ETF / 场内基金" }), { button: 0, ctrlKey: false });
  expect(window.location.search + window.location.hash).toBe("?kind=fund#fund");
  expect(screen.getByRole("combobox", { name: "搜索 ETF 或场内基金" })).toBeTruthy();
  expect(screen.queryByRole("searchbox", { name: "搜索股票" })).toBeNull();
  expect(screen.queryByRole("tab", { name: "固定版本" })).toBeNull();
  expect(screen.queryByRole("tab", { name: "股票分组" })).toBeNull();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "股票榜单" }), { button: 0, ctrlKey: false });
  expect(window.location.hash).toBe("#dashboard");
  fireEvent.click(screen.getByRole("button", { name: "固定版本" }));
  expect(window.location.hash).toBe("#versions");
  expect(document.activeElement).toBe(screen.getByRole("heading", { name: "固定版本行情" }));
  fireEvent.click(screen.getByRole("button", { name: "返回行情" }));
  expect(screen.getByRole("tab", { name: "股票榜单" }).getAttribute("aria-selected")).toBe("true");
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "固定版本" }));
});

it("旧查询链接在所属证券页自动搜索，并可直接选择结果", async () => {
  window.history.replaceState(null, "", "/market/instruments?kind=fund&q=%E5%88%9B%E4%B8%9A%E6%9D%BFETF#quotes");
  renderWorkspace({ mode: "instruments", initialKind: "fund", initialQuery: "创业板ETF" });
  expect(screen.getByRole("tab", { name: "ETF / 场内基金" }).getAttribute("aria-selected")).toBe("true");
  fireEvent.click(await screen.findByRole("option", { name: /创业板ETF/ }));
  expect(screen.getByRole("heading", { name: "fund 159915.SZ" })).toBeTruthy();
  expect(window.location.search).toBe("?kind=fund&symbol=159915.SZ");
});

it.each([
  ["instruments", "/market/instruments"], ["indices", "/market/indices"],
] as const)("旧股票分组入口 %s 保留分组和成员参数", async (mode, path) => {
  replace.mockClear();
  window.history.replaceState(null, "", `${path}?group=group-1&member=600000.SH#groups`);
  renderWorkspace({ mode });
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/market/indices/groups?group=group-1&member=600000.SH"));
});

it("市场、行业、题材、聚类、自定义并列，市场的三个视图在次级标签中切换", () => {
  window.history.replaceState(null, "", "/market/indices");
  renderWorkspace({ mode: "indices" });
  const categories = screen.getByRole("navigation", { name: "板块与指数分类" });
  expect(categories.getAttribute("data-tab-level")).toBe("1");
  const navigation = within(categories);
  expect(navigation.getAllByRole("link").map((link) => link.textContent)).toEqual(["市场板块", "行业板块", "题材板块", "聚类板块", "自定义板块"]);
  expect(navigation.getByRole("link", { name: "聚类板块" }).getAttribute("href")).toBe("/market/indices/clusters");
  expect(navigation.getByRole("link", { name: "市场板块" }).getAttribute("aria-current")).toBe("page");
  const marketTabs = screen.getByRole("tablist", { name: "市场视图" });
  expect(marketTabs.getAttribute("data-tab-level")).toBe("2");
  const market = within(marketTabs);
  expect(market.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["A 股指数", "风格比较", "全球市场"]);
  const style = market.getByRole("tab", { name: "风格比较" });
  fireEvent.mouseDown(style, { button: 0, ctrlKey: false });
  expect(window.location.hash).toBe("#styles");
  expect(style.getAttribute("aria-selected")).toBe("true");
});

it.each([
  ["industries", "行业板块"], ["themes", "题材板块"], ["groups", "自定义板块"],
] as const)("分类子页面 %s 有独立地址并标记当前位置", (indexSection, label) => {
  window.history.replaceState(null, "", `/market/indices/${indexSection}`);
  renderWorkspace({ mode: "indices", indexSection });
  expect(screen.getByRole("heading", { level: 1, name: label })).toBeTruthy();
  const navigation = within(screen.getByRole("navigation", { name: "板块与指数分类" }));
  expect(navigation.getByRole("link", { name: label }).getAttribute("aria-current")).toBe("page");
  expect(navigation.getByRole("link", { name: "市场板块" }).getAttribute("href")).toBe("/market/indices");
  expect(screen.queryByRole("tablist", { name: "市场视图" })).toBeNull();
});

it.each(["structure", "market-structure"])("旧板块入口 %s 跳转行业子页面", async (anchor) => {
  replace.mockClear();
  window.history.replaceState(null, "", `/market/indices#${anchor}`);
  renderWorkspace({ mode: "indices" });
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/market/indices/industries"));
});

it("固定版本进入即读最近窗口，预取在版本起点截断", async () => {
  const reference = { id: "version-1", label: "固定日线", registered_at: "2026-11-26T00:00:00Z" };
  fixedClient.getMarketChartHistory.mockClear();
  fixedClient.listFixedDataVersions.mockResolvedValue({ items: [reference], next_cursor: null });
  fixedClient.getFixedDataVersion.mockResolvedValue({
    reference, business_time_start: "2026-01-01T00:00:00Z", business_time_end: "2026-11-26T00:00:00Z",
  });
  fixedClient.getMarketChartHistory.mockImplementation(async (_id, { symbol, before }) => {
    const latest = before === "2026-11-26";
    return {
      symbol, reference, rows: [{ trade_date: latest ? "2026-05-26" : "2026-01-01", close: 10 }],
      next_before: latest ? "2026-05-26" : null,
    };
  });
  window.history.replaceState(null, "", "/market/instruments?symbol=600000.SH#versions");
  renderWorkspace({ mode: "instruments", initialKind: "stock", initialSymbol: "600000.SH" });
  expect(await screen.findByRole("heading", { name: "600000.SH" })).toBeTruthy();
  await waitFor(() => expect(fixedClient.getMarketChartHistory).toHaveBeenCalledTimes(2));
  expect(fixedClient.getMarketChartHistory.mock.calls.map(([id, query]) => [id, query])).toEqual([
    ["version-1", { symbol: "600000.SH", before: "2026-11-26", period: "day" }],
    ["version-1", { symbol: "600000.SH", before: "2026-05-26", period: "day" }],
  ]);
});
