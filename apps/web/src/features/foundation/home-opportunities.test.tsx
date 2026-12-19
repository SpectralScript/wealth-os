import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { getJson } from "@/lib/api/core";

import { HomeOpportunities } from "./home-opportunities";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ user: { id: "alice", roles: ["researcher"] }, accessToken: "sample" }),
}));
vi.mock("@/lib/api/core", async (original) => ({
  ...(await original<typeof import("@/lib/api/core")>()),
  getJson: vi.fn(),
}));

function mount() {
  const client = new QueryClient();
  render(<QueryClientProvider client={client}><HomeOpportunities /></QueryClientProvider>);
  return client;
}

it("工作台沿用本人研究队列顺序，保留退出提示和证据卡链接", async () => {
  const items = Array.from({ length: 5 }, (_, index) => ({
    id: `00000000-0000-0000-0000-00000000000${index}`,
    headline: `研究样本${index}`,
    state: index ? "reviewed" : "invalidated",
    holds_paper_slot: !index,
    updated_at: "2026-12-12T10:00:00Z",
  }));
  vi.mocked(getJson).mockResolvedValueOnce({ items });
  const client = mount();
  expect(screen.getByText("读取研究机会")).toBeTruthy();
  const first = await screen.findByRole("link", { name: "研究样本0" });
  expect(first.getAttribute("href")).toBe("/research/daily?opportunity=" + items[0].id);
  expect(screen.getByText("假设失效 · 待核对退出")).toBeTruthy();
  expect(screen.getAllByRole("link")).toHaveLength(4);
  expect(screen.queryByText("研究样本4")).toBeNull();
  expect(client.getQueryData(["opportunity-queue", "alice:researcher", "", "all", ""])).toEqual({ items });
});

it("研究队列读取失败后允许单独重试，空队列仍说明登记方式", async () => {
  vi.mocked(getJson).mockRejectedValueOnce(new Error("暂时无法读取")).mockResolvedValueOnce({ items: [] });
  mount();
  fireEvent.click(await screen.findByRole("button", { name: "重试" }));
  expect(await screen.findByText(/暂无研究机会/)).toBeTruthy();
});
