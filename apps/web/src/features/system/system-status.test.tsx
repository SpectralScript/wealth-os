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
    message: "生产部署配置已加载。",
  },
};

describe("系统状态页", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchSystemStatus.mockResolvedValue(systemStatus);
  });

  it("加载并展示运行环境、数据库、备份和部署状态", async () => {
    render(<SystemStatus accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchSystemStatus).toHaveBeenCalledWith("access-token");
    });

    expect(screen.getByRole("heading", { name: "系统状态" })).toBeTruthy();
    expect(screen.getByText("production")).toBeTruthy();
    expect(screen.getByText("数据库连接正常。")).toBeTruthy();
    expect(screen.getByText("尚未接入最近备份状态文件。")).toBeTruthy();
    expect(screen.getByText("生产部署配置已加载。")).toBeTruthy();
  });

  it("未登录时展示登录提示", () => {
    render(<SystemStatus accessToken={null} />);

    expect(screen.getByText("请先登录后查看系统状态。")).toBeTruthy();
    expect(apiMocks.fetchSystemStatus).not.toHaveBeenCalled();
  });
});
