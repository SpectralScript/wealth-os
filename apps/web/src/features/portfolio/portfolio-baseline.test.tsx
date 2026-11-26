import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchActualPortfolios } from "@/lib/api/portfolio-opening";

import { PortfolioBaseline } from "./portfolio-baseline";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ status: "authenticated", accessToken: "sample", user: { id: "alice", roles: ["viewer"] } }),
}));
vi.mock("@/lib/api/portfolio-opening", () => ({ fetchActualPortfolios: vi.fn() }));

it("真实组合读取失败可重试，查看角色没有新建操作", async () => {
  let reject: (reason: Error) => void = () => undefined;
  vi.mocked(fetchActualPortfolios)
    .mockReturnValueOnce(new Promise<never>((_, fail) => { reject = fail; }))
    .mockResolvedValueOnce([]);
  render(<QueryClientProvider client={new QueryClient()}><PortfolioBaseline mode="accounts" /></QueryClientProvider>);
  expect(screen.getByText("正在读取真实组合")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "新建真实组合" })).toBeNull();
  reject(new Error("真实组合读取暂时失败"));
  expect(await screen.findByText("真实组合读取暂时失败")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect(await screen.findByText("暂无真实组合")).toBeTruthy();
});

it("无真实组合的持仓页面可进入账户入口", async () => {
  vi.mocked(fetchActualPortfolios).mockResolvedValueOnce([]);
  render(<QueryClientProvider client={new QueryClient()}><PortfolioBaseline mode="positions" /></QueryClientProvider>);
  const action = await screen.findByRole("link", { name: "前往组合账户" });
  expect(action.getAttribute("href")).toBe("/portfolio/accounts");
});
