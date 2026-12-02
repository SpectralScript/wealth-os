import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { Tabs, TabsContent } from "@/components/ui/tabs";

import { MarketBenchmarkBoard } from "./market-benchmark-board";
import type { MarketBenchmark } from "./market-monitor-client";
import { MarketWorkspaceTabs, useMarketWorkspaceView } from "./market-workspace-layout";

const { open } = vi.hoisted(() => ({ open: vi.fn() }));
vi.mock("./instrument-market-dialog", () => ({ useInstrumentMarketDialog: () => ({ open }) }));

const items: MarketBenchmark[] = [
  { symbol: "000300.SH", name: "沪深300", group: "size", focus: "大盘核心资产", close: 110, previous_close: 100,
    recent_closes: [100, 110], trade_date: "2026-11-27", status: "ok", source: "TuShare" },
  { symbol: "881001.WI", name: "万得全A", group: "market", focus: "整体 A 股趋势", close: null, previous_close: null,
    recent_closes: [], trade_date: null, status: "unconfigured", source: "Wind" },
  { symbol: "000001.SH", name: "上证指数", group: "market", focus: "整体 A 股趋势", close: 90, previous_close: 100,
    recent_closes: [100, 90], trade_date: "2026-11-27", status: "delayed", source: "TuShare" },
];

afterEach(() => {
  vi.clearAllMocks();
  window.history.replaceState(null, "", "/");
});

it("按涨跌幅双向排序并将无行情的指数保留在末尾，可按代码筛选后打开详情", () => {
  render(<MarketBenchmarkBoard items={items} pending={false} error={false} retry={vi.fn()} />);
  const table = screen.getByRole("table", { name: "主要指数行情" });
  const rowNames = () => within(table).getAllByRole("row").slice(1).map((row) => within(row).getByRole("button").textContent);
  const change = within(table).getByRole("button", { name: "涨跌幅" });
  fireEvent.click(change);
  expect(rowNames()).toEqual([expect.stringContaining("沪深300"), expect.stringContaining("上证指数"), expect.stringContaining("万得全A")]);
  fireEvent.click(change);
  expect(rowNames()).toEqual([expect.stringContaining("上证指数"), expect.stringContaining("沪深300"), expect.stringContaining("万得全A")]);
  expect(within(table).getByRole("columnheader", { name: "涨跌幅" }).getAttribute("aria-sort")).toBe("ascending");

  fireEvent.change(screen.getByRole("searchbox", { name: "筛选指数" }), { target: { value: "000300.sh" } });
  expect(rowNames()).toHaveLength(1);
  fireEvent.click(within(table).getByRole("button", { name: /沪深300/ }));
  expect(open).toHaveBeenCalledWith({ kind: "index", symbol: "000300.SH", name: "沪深300" });
});

it("同一个搜索框可筛选熟悉的指数并直接查询列表以外的完整代码", () => {
  render(<MarketBenchmarkBoard items={items} pending={false} error={false} retry={vi.fn()} allowLookup initialSymbol="000300.SH" />);
  const input = screen.getByRole("searchbox", { name: "筛选指数" });
  const lookup = screen.getByRole("button", { name: "按代码查看" });
  fireEvent.click(lookup);
  expect(open).toHaveBeenLastCalledWith({ kind: "index", symbol: "000300.SH", name: "沪深300" });

  fireEvent.change(input, { target: { value: "000680.sh" } });
  expect(screen.getByText("没有匹配的指数")).toBeTruthy();
  fireEvent.click(lookup);
  expect(open).toHaveBeenLastCalledWith({ kind: "index", symbol: "000680.SH", name: "000680.SH" });
});

it("切换列视图时保留当前排序列，改用重点列排序后收起附加列", () => {
  render(<MarketBenchmarkBoard items={items} pending={false} error={false} retry={vi.fn()} />);
  const table = within(screen.getByRole("table", { name: "主要指数行情" }));
  const settings = within(screen.getByRole("group", { name: "表格列视图" }));
  expect(table.queryByRole("columnheader", { name: "涨跌点数" })).toBeNull();
  fireEvent.click(settings.getByRole("button", { name: "全部列" }));
  fireEvent.click(table.getByRole("button", { name: "涨跌点数" }));
  fireEvent.click(settings.getByRole("button", { name: "重点列" }));
  expect(table.getByRole("columnheader", { name: "涨跌点数" }).getAttribute("aria-sort")).toBe("descending");
  expect(table.queryByRole("columnheader", { name: "编制机构 / 定位" })).toBeNull();
  fireEvent.click(table.getByRole("button", { name: "涨跌幅" }));
  expect(table.queryByRole("columnheader", { name: "涨跌点数" })).toBeNull();
});

it("从强弱图返回表格时保留已选的列视图", () => {
  render(<MarketBenchmarkBoard items={items} pending={false} error={false} retry={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: "全部列" }));
  fireEvent.click(screen.getByRole("button", { name: "强弱图" }));
  fireEvent.click(screen.getByRole("button", { name: "表格" }));
  expect(screen.getByRole("button", { name: "全部列" }).getAttribute("aria-pressed")).toBe("true");
  expect(screen.getByRole("columnheader", { name: "涨跌点数" })).toBeTruthy();
});

it("表格与强弱图共享筛选结果，图块继续打开同一指数", () => {
  render(<MarketBenchmarkBoard items={items} pending={false} error={false} retry={vi.fn()} />);
  fireEvent.change(screen.getByRole("searchbox", { name: "筛选指数" }), { target: { value: "沪深300" } });
  fireEvent.click(screen.getByRole("button", { name: "强弱图" }));
  const tiles = screen.getByRole("region", { name: "收盘涨跌幅" });
  expect(within(tiles).getAllByRole("button")).toHaveLength(1);
  fireEvent.click(within(tiles).getByRole("button", { name: /沪深300/ }));
  expect(open).toHaveBeenCalledWith({ kind: "index", symbol: "000300.SH", name: "沪深300" });
  fireEvent.click(screen.getByRole("button", { name: "表格" }));
  expect(within(screen.getByRole("table", { name: "主要指数行情" })).getAllByRole("row")).toHaveLength(2);
});

it("搜索宽基指数时可省略名称里的空格", () => {
  const benchmark = { ...items[0], symbol: "000903.SH", name: "中证 A100" };
  render(<MarketBenchmarkBoard items={[...items, benchmark]} pending={false} error={false} retry={vi.fn()} />);
  fireEvent.change(screen.getByRole("searchbox", { name: "筛选指数" }), { target: { value: "中证A100" } });
  const table = screen.getByRole("table", { name: "主要指数行情" });
  expect(within(table).getAllByRole("row")).toHaveLength(2);
  fireEvent.click(within(table).getByRole("button", { name: /中证 A100/ }));
  expect(open).toHaveBeenCalledWith({ kind: "index", symbol: benchmark.symbol, name: benchmark.name });
});

const views = [{ value: "overview", label: "收盘总览" }, { value: "risk", label: "市场风险" }];
const aliases = { "market-risk-title": "risk" };

function LinkedView() {
  const view = useMarketWorkspaceView(views, aliases);
  return <Tabs value={view.value} onValueChange={view.setValue} activationMode="manual">
    <MarketWorkspaceTabs label="行情视图" views={views} />
    <TabsContent value="overview">收盘数据</TabsContent>
    <TabsContent value="risk"><p id="market-risk-title">风险数据</p></TabsContent>
  </Tabs>;
}

it("旧的风险锚点可打开对应视图，切换时同步地址且支持浏览器返回", () => {
  const scrollIntoView = vi.fn();
  const previous = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = scrollIntoView;
  try {
    window.history.replaceState(null, "", "#market-risk-title");
    render(<LinkedView />);
    expect(screen.getByRole("tabpanel").textContent).toBe("风险数据");
    expect(scrollIntoView).toHaveBeenCalledOnce();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "收盘总览" }), { button: 0 });
    expect(window.location.hash).toBe("#overview");
    expect(screen.getByRole("tabpanel").textContent).toBe("收盘数据");

    act(() => {
      window.history.replaceState(null, "", "#market-risk-title");
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(screen.getByRole("tabpanel").textContent).toBe("风险数据");
  } finally {
    Element.prototype.scrollIntoView = previous;
  }
});
