import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchResearchEvidencePage } from "@/lib/api/research-judgments";

import { ResearchEvidence } from "./research-evidence";

vi.mock("@/lib/api/research-judgments", () => ({
  fetchResearchEvidencePage: vi.fn(),
}));

it("证据加载失败后可以重试并回到空状态", async () => {
  let fail: (error: Error) => void = () => undefined;
  const pending = new Promise<never>((_, reject) => { fail = reject; });
  vi.mocked(fetchResearchEvidencePage)
    .mockReturnValueOnce(pending)
    .mockResolvedValueOnce({ items: [], next_cursor: null });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ResearchEvidence access={{ id: "sample", owner: "alice:viewer", token: "sample", canManage: false }} />
    </QueryClientProvider>,
  );
  expect(screen.getByText("正在读取研究证据")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "登记证据" })).toBeNull();
  fail(new Error("读取研究证据失败"));
  expect(await screen.findByText("读取研究证据失败")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect(await screen.findByText("暂无研究证据")).toBeTruthy();
  expect(fetchResearchEvidencePage).toHaveBeenCalledTimes(2);
});
