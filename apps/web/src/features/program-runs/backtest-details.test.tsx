import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { fetchBacktestDetails } from "@/lib/api/program-runs";
import type { BacktestDetailsRead } from "@/types/program-run";

import { BacktestDetails } from "./backtest-details";

const state = vi.hoisted(() => ({ params: "", push: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: state.push }),
  useSearchParams: () => new URLSearchParams(state.params),
}));
vi.mock("@/lib/api/program-runs", () => ({ fetchBacktestDetails: vi.fn() }));

const page: BacktestDetailsRead = {
  run_id: "run", artifact_hash: "artifact", result_hash: "result", ledger_report_hash: "report",
  currency: "CNY", section: "fills", page: 1, page_size: 2, total: 1,
  items: [{
    kind: "fill", trade_date: "2026-11-26", asset_id: "600000.SH", side: "buy",
    status: "blocked", reason: "liquidity", price: null, commission: "0", tax: "0",
    order_id: "order", signal_id: "signal", market_row_identity: null, requested_quantity: 100,
    filled_quantity: 0, evidence: {
      event_hash: "event", sequence: 1, eligible_quantity: 0, cash_before: "10000",
      cash_after: "10000", position_before: 0, position_after: 0, gross_amount: null,
      volume_cap_quantity: 0, rule_hash: "rule", fee_lines: null,
    },
  }],
};

function renderDetails(available = true) {
  const client = new QueryClient();
  return render(<QueryClientProvider client={client}>
    <BacktestDetails token="token" owner="owner" runId="run" available={available} />
  </QueryClientProvider>);
}

beforeEach(() => {
  vi.resetAllMocks();
  state.params = "runId=run&backtestSection=fills";
});

it("保留未成交原因、无成交价和原始规则，并回链至对应明细", async () => {
  vi.mocked(fetchBacktestDetails).mockResolvedValue(page);
  renderDetails();
  await screen.findByText("未成交 · 可成交量不足");
  fireEvent.click(screen.getByRole("button", { name: "查看证据" }));
  const dialog = screen.getByRole("dialog", { name: "订单执行证据" });
  expect(within(dialog).getByText("无成交价")).toBeTruthy();
  expect(within(dialog).getByText("rule")).toBeTruthy();
  expect(within(dialog).getByRole("link", { name: "在原运行定位此明细" }).getAttribute("href"))
    .toContain("runId=run&backtestSection=fills&backtestPage=1&backtestRow=fill-order");
});

it("上一页禁用，下一页链接保留运行和分类", async () => {
  vi.mocked(fetchBacktestDetails).mockResolvedValue({ ...page, total: 3 });
  renderDetails();
  expect((await screen.findByRole("button", { name: "上一页" })).hasAttribute("disabled")).toBe(true);
  expect(screen.getByRole("link", { name: "下一页" }).getAttribute("href"))
    .toContain("runId=run&backtestSection=fills&backtestPage=2");
});

it("读取失败后能重试并回到原生空明细", async () => {
  vi.mocked(fetchBacktestDetails)
    .mockRejectedValueOnce(new Error("明细暂不可用"))
    .mockResolvedValue({ ...page, total: 0, items: [] });
  renderDetails();
  expect(screen.getByText("正在验真并读取回测明细…")).toBeTruthy();
  await screen.findByText("明细暂不可用");
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  await screen.findByText("暂无模拟订单");
  expect(screen.queryByRole("navigation", { name: "回测明细分页" })).toBeNull();
});
