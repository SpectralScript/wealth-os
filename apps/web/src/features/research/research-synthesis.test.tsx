import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchConclusions } from "@/lib/api/research-synthesis";

import { ResearchConclusions } from "./research-synthesis";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/api/research-synthesis", () => ({ fetchConclusions: vi.fn() }));

it("结论读取展示加载与恢复，查阅角色不显示起草操作", async () => {
  let reject: (reason: Error) => void = () => undefined;
  vi.mocked(fetchConclusions)
    .mockReturnValueOnce(new Promise<never>((_, fail) => { reject = fail; }))
    .mockResolvedValueOnce({ items: [], next_cursor: null });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ResearchConclusions access={{ id: "sample", owner: "alice:viewer", token: "sample", canManage: false }} />
    </QueryClientProvider>,
  );
  expect(screen.getByText("正在读取结论")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "起草结论" })).toBeNull();
  reject(new Error("结论读取暂时失败"));
  expect(await screen.findByText("结论读取暂时失败")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect(await screen.findByText("暂无研究结论")).toBeTruthy();
});

it("切换证据层次后使用服务端筛选并显示对应空态", async () => {
  const fetch = vi.mocked(fetchConclusions).mockResolvedValue({ items: [], next_cursor: null });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ResearchConclusions access={{ id: "sample", owner: "alice:viewer", token: "sample", canManage: false }} />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("暂无研究结论")).toBeTruthy();
  fireEvent.pointerDown(screen.getByRole("combobox", { name: "证据层次筛选" }), {
    button: 0, pointerType: "mouse", ctrlKey: false,
  });
  fireEvent.click(await screen.findByRole("option", { name: "样本外及前向验证" }));
  expect(await screen.findByText("该层次暂无结论")).toBeTruthy();
  expect(fetch).toHaveBeenLastCalledWith("sample", "sample", "", expect.any(AbortSignal), "out_of_sample_forward");
});
