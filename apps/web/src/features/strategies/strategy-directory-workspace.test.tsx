import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { ApiClientError } from "@/lib/api/core";
import * as api from "@/lib/api/strategy-versions";

import { StrategyDirectoryWorkspace } from "./strategy-directory-workspace";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "token", user: { id: "alice" } }),
}));
vi.mock("@/lib/api/strategy-versions", () => ({
  fetchStrategyDirectory: vi.fn(),
  registerStrategyVersion: vi.fn(),
  setStrategyAvailability: vi.fn(),
}));

function mount() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <StrategyDirectoryWorkspace />
    </QueryClientProvider>,
  );
}

const directory: api.StrategyDirectory = {
  can_manage: false,
  catalog_configured: true,
  catalog_issue: null,
  rejected_packages: 0,
  packages: [],
  items: [],
  next_offset: null,
};

beforeEach(() => vi.resetAllMocks());

it("只读账号只显示本人目录，无登记入口", async () => {
  vi.mocked(api.fetchStrategyDirectory).mockResolvedValue(directory);
  mount();

  expect(await screen.findByText("当前账号仅可查看本人版本")).toBeTruthy();
  expect(screen.getByText("暂无本人策略版本")).toBeTruthy();
  expect(screen.queryByRole("combobox")).toBeNull();
  expect(screen.queryByText("登记策略版本")).toBeNull();
  expect(api.registerStrategyVersion).not.toHaveBeenCalled();
});

it("可重试全局错误，也可单独重验丢失的制品", async () => {
  vi.mocked(api.fetchStrategyDirectory)
    .mockRejectedValueOnce(new ApiClientError({
      category: "service", code: "unavailable", diagnostics: {}, request_id: null,
      message: "暂时无法读取目录。", retryable: true, suggestion: "", title: "请求未完成",
    }, 503))
    .mockResolvedValueOnce({ ...directory, can_manage: true, rejected_packages: 1 })
    .mockResolvedValue({ ...directory, can_manage: true });
  mount();

  expect(await screen.findByText("暂时无法读取目录。")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect(await screen.findByText("部分策略制品不可用")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重新核对制品" }));
  await screen.findByText("暂无可登记的制品");
  expect(screen.queryByText("部分策略制品不可用")).toBeNull();
});
