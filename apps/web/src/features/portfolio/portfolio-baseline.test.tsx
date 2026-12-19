import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchActualAccounts, fetchActualPortfolios } from "@/lib/api/portfolio-opening";

import { PortfolioBaseline } from "./portfolio-baseline";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ status: "authenticated", accessToken: "sample", user: { id: "alice", roles: ["viewer"] } }),
}));
vi.mock("@/lib/api/portfolio-opening", () => ({ fetchActualPortfolios: vi.fn(), fetchActualAccounts: vi.fn(), fetchAccountPositions: async () => [], fetchAccountLots: async () => [], fetchOpeningHistory: async () => ({ items: [] }) }));

it("真实组合读取失败可重试，查看角色没有新建操作", async () => {
  let reject: (reason: Error) => void = () => undefined;
  vi.mocked(fetchActualPortfolios)
    .mockReturnValueOnce(new Promise<never>((_, fail) => { reject = fail; }))
    .mockResolvedValueOnce([]);
  render(<QueryClientProvider client={new QueryClient()}><PortfolioBaseline /></QueryClientProvider>);
  expect(screen.getByText("正在读取真实组合")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "新增账户" })).toBeNull();
  reject(new Error("真实组合读取暂时失败"));
  expect(await screen.findByText("真实组合读取暂时失败")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect(await screen.findByText("暂无真实组合")).toBeTruthy();
});

it("没有账户时可直接进入实盘", async () => {
  vi.mocked(fetchActualPortfolios).mockResolvedValueOnce([]);
  render(<QueryClientProvider client={new QueryClient()}><PortfolioBaseline /></QueryClientProvider>);
  const action = await screen.findByRole("link", { name: "前往实盘跟踪" });
  expect(action.getAttribute("href")).toBe("/portfolio/resonance?mode=live");
});

it("深链指定的账户归属不符时不切换到其他账户", async () => {
  vi.mocked(fetchActualPortfolios).mockResolvedValueOnce([{ id: "P", name: "组合" }] as Awaited<ReturnType<typeof fetchActualPortfolios>>);
  vi.mocked(fetchActualAccounts).mockResolvedValueOnce([
    { id: "A", name: "首个账户", portfolio_id: "P" },
    { id: "B", name: "错配账户", portfolio_id: "Q" },
  ] as Awaited<ReturnType<typeof fetchActualAccounts>>);
  render(<QueryClientProvider client={new QueryClient()}>
    <PortfolioBaseline initialPortfolio="P" initialAccount="B" />
  </QueryClientProvider>);
  expect(await screen.findByText("未找到所选账户")).toBeTruthy();
  expect(screen.queryByRole("navigation", { name: "当前账户与决策" })).toBeNull();
  expect(screen.queryByText("账面现金")).toBeNull();
});


it("账户内一次查看一类记录，持仓空态可直接核对期初", async () => {
  vi.mocked(fetchActualPortfolios).mockResolvedValueOnce([{ id: "P", name: "组合" }] as Awaited<ReturnType<typeof fetchActualPortfolios>>);
  vi.mocked(fetchActualAccounts).mockResolvedValueOnce([
    { id: "A", name: "账户", portfolio_id: "P", currency: "CNY", cash_balance: "0", available_cash: "0" },
  ] as Awaited<ReturnType<typeof fetchActualAccounts>>);
  render(<QueryClientProvider client={new QueryClient()}>
    <PortfolioBaseline initialPortfolio="P" initialAccount="A" />
  </QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: "核对期初记录" }));
  expect(await screen.findByText("尚未确认期初记录")).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "账户持仓" })).toBeNull();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "成本批次" }), { button: 0 });
  expect(await screen.findByText("暂无有效批次")).toBeTruthy();
  expect(screen.queryByText("尚未确认期初记录")).toBeNull();
});
