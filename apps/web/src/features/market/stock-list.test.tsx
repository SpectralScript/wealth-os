import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { StockList } from "./stock-list";

const read = vi.hoisted(() => vi.fn());
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "test", user: { id: "investor" } }),
}));
vi.mock("./market-monitor-client", async load => ({
  ...await load<typeof import("./market-monitor-client")>(), readMarketEquitySnapshot: read,
}));

beforeEach(() => {
  const storage = new Map<string, string>();
  Object.defineProperty(window, "localStorage", { configurable: true, value: {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
  } });
  read.mockReset().mockResolvedValue({ trade_date: "2026-01-05", indicators_status: "ok",
    items: { "600001.SH": { pe_ttm: 9 }, "600002.SH": { pe_ttm: 30 } } });
});

function mount(scope = "test", tradeDate: string | null = "2026-01-05", server = false) {
  return render(<QueryClientProvider client={new QueryClient()}>
    <StockList scope={scope} label="观察名单" rows={["指数", "600001.SS", "600002.SH", "600001.SH", "900901.SH"]}
      serverPage={server ? { total: 12, onSortChange: vi.fn() } : undefined}
      rowKey={row => row} symbol={row => row === "指数" ? undefined : row} tradeDate={tradeDate}
      columns={[{ id: "name", label: "标的", render: row => row },
        { id: "note", label: "备注", render: () => "关注" }]} />
  </QueryClientProvider>);
}

function picker() {
  fireEvent.click(screen.getByRole("button", { name: "显示列" }));
  return within(screen.getByRole("dialog"));
}

it("只按所选字段批量读取指定日期的 A 股，按数值排序并将缺失值置后", async () => {
  mount();
  const menu = picker();
  fireEvent.change(menu.getByRole("searchbox"), { target: { value: "PE_TTM" } });
  expect(menu.queryByText("换手率")).toBeNull();
  expect(read).not.toHaveBeenCalled();
  fireEvent.click(menu.getByRole("checkbox", { name: "市盈率 TTM" }));
  expect(await screen.findByText("30.00倍")).toBeVisible();
  expect(read).toHaveBeenCalledTimes(1);
  expect(read.mock.calls[0][1]).toEqual({ symbols: ["600001.SH", "600002.SH"], trade_date: "2026-01-05", include: "indicators" });
  fireEvent.keyDown(document, { key: "Escape" });
  fireEvent.click(screen.getByRole("button", { name: "市盈率 TTM" }));
  const rows = screen.getAllByRole("row");
  expect(rows[1]).toHaveTextContent("600002.SH");
  expect(rows.at(-1)).toHaveTextContent("—");
});

it("预设保留业务选择，按模块保存，历史日期缺失时禁用补数", async () => {
  const first = mount();
  const menu = picker();
  fireEvent.click(menu.getByRole("checkbox", { name: "备注" }));
  fireEvent.click(menu.getByRole("button", { name: "估值" }));
  expect(await screen.findByText("30.00倍")).toBeVisible();
  first.unmount();
  const other = mount("other");
  expect(screen.queryByText("市净率")).toBeNull();
  expect(screen.getByText("备注")).toBeVisible();
  other.unmount();
  const frozen = mount("test", null);
  expect(screen.queryByText("备注")).toBeNull();
  expect(screen.queryByText("市净率")).toBeNull();
  expect(read).toHaveBeenCalledTimes(1);
  frozen.unmount();
  mount("test", "2026-01-05", true);
  expect(screen.getByText("市净率")).toBeVisible();
  expect(screen.queryByRole("button", { name: "市净率" })).toBeNull();
  fireEvent.click(picker().getByRole("button", { name: "恢复默认" }));
  expect(screen.queryByText("30.00倍")).toBeNull();
});
