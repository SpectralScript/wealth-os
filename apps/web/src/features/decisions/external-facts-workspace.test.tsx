import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchActualPortfolios } from "@/lib/api/portfolio-opening";

import { ExternalFactsWorkspace } from "./external-facts-workspace";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ status: "authenticated", accessToken: "sample", user: { id: "alice", roles: ["viewer"] } }),
}));
vi.mock("@/lib/api/portfolio-opening", () => ({ fetchActualPortfolios: vi.fn() }));

it("真实账本读取中的提示、失败重试和无账户恢复入口", async () => {
  let reject: (reason: Error) => void = () => undefined;
  vi.mocked(fetchActualPortfolios)
    .mockReturnValueOnce(new Promise<never>((_, fail) => { reject = fail; }))
    .mockResolvedValueOnce([]);
  render(<QueryClientProvider client={new QueryClient()}><ExternalFactsWorkspace mode="reconciliation" /></QueryClientProvider>);
  expect(screen.getByText("正在读取真实组合")).toBeTruthy();
  reject(new Error("真实账本读取暂时失败"));
  expect(await screen.findByText("真实账本读取暂时失败")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect((await screen.findByRole("link", { name: "查看组合账户" })).getAttribute("href")).toBe("/portfolio/accounts");
  expect(screen.queryByRole("button", { name: "导入离线账单" })).toBeNull();
});
