import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchSystemStatus: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { SystemStatus } from "./system-status";

const systemStatus = {
  service: "WealthQuant API",
  version: "0.10.0",
  environment: "production",
  checked_at: "2026-05-17T00:00:00Z",
  database: {
    status: "ok",
    status_text: "正常",
    message: "数据库连接正常。",
  },
  backups: {
    status: "unknown",
    status_text: "待配置",
    message: "尚未接入最近备份状态文件。",
  },
  deployment: {
    status: "ok",
    status_text: "正常",
    message: "服务配置正常。",
  },
};

describe("账户与服务页", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchSystemStatus.mockResolvedValue(systemStatus);
  });

  it("加载并展示数据保存、备份保护和服务可用性", async () => {
    render(<SystemStatus accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchSystemStatus).toHaveBeenCalledWith("access-token");
    });

    expect(screen.getByRole("heading", { name: "账户与服务" })).toBeTruthy();
    expect(screen.getByText("投资记录和账户数据可以正常读取。")).toBeTruthy();
    expect(screen.getByText("尚未接入最近备份状态文件。")).toBeTruthy();
    expect(screen.getByText("当前服务配置正常，可以继续使用。")).toBeTruthy();
  });

  it("未登录时展示登录提示", () => {
    render(<SystemStatus accessToken={null} />);

    expect(screen.getByText("请先登录后查看服务保障。")).toBeTruthy();
    expect(apiMocks.fetchSystemStatus).not.toHaveBeenCalled();
  });
});
