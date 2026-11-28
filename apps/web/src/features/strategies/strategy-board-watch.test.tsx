import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchInstruments } from "@/lib/api/market";
import { addStrategyWatch, readStrategyWatch, removeStrategyWatch } from "@/lib/api/strategy-watch";

import { StrategyBoardWatch } from "./strategy-board-watch";

vi.mock("@/lib/api/market", () => ({ fetchInstruments: vi.fn() }));
vi.mock("@/lib/api/strategy-watch", async (load) => ({
  ...await load<typeof import("@/lib/api/strategy-watch")>(),
  addStrategyWatch: vi.fn(), readStrategyWatch: vi.fn(), removeStrategyWatch: vi.fn(),
}));
vi.mock("./strategy-board-instrument", () => ({ StrategyBoardInstrument: () => null }));

it("行业轮动可选择已登记 ETF 并从该标的发起研究", async () => {
  const empty = { strategy: "B1", capacity: 50, targets: [] } as const;
  const id = "b3bba9c3-e6f0-4c59-8ef9-5197220c99e5";
  vi.mocked(readStrategyWatch).mockResolvedValue({ ...empty, targets: [] });
  vi.mocked(fetchInstruments).mockResolvedValue({
    items: [{ id, symbol: "510300.SH", name: "验收 ETF", listing_status: "listed", market: { code: "CN" } }],
  } as Awaited<ReturnType<typeof fetchInstruments>>);
  vi.mocked(addStrategyWatch).mockResolvedValue({ ...empty, targets: [{
    instrument_id: id, market: "CN", symbol: "510300.SH", quote_symbol: "510300.SH", name: "验收 ETF", eligible: true,
  }] });
  vi.mocked(removeStrategyWatch).mockResolvedValue({ ...empty, targets: [] });
  render(<QueryClientProvider client={new QueryClient()}>
    <StrategyBoardWatch code="B1" access={{ token: "sample", owner: "alice", canResearch: true }} />
  </QueryClientProvider>);

  expect(await screen.findByText("尚无跟踪标的")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "添加跟踪标的" }));
  const dialog = within(screen.getByRole("dialog"));
  fireEvent.change(dialog.getByRole("textbox", { name: "证券代码或名称" }), { target: { value: "510300" } });
  const add = await dialog.findByRole("button", { name: "跟踪 验收 ETF" });
  await act(async () => { fireEvent.click(add); });
  expect(fetchInstruments).toHaveBeenCalledWith("sample", { q: "510300", kind: "etf", limit: 12 }, expect.any(AbortSignal));
  expect(await screen.findByRole("link", { name: "发起研究" })).toHaveAttribute("href", `/research/projects/new?strategy=B1&instrument=${id}`);
  expect(addStrategyWatch).toHaveBeenCalledWith("sample", "B1", id);

  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "停止跟踪 验收 ETF" })); });
  expect(await screen.findByText("尚无跟踪标的")).toBeVisible();
  expect(removeStrategyWatch).toHaveBeenCalledWith("sample", "B1", id);
});
