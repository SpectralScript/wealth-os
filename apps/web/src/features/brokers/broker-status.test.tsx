import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchBrokerStatus: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { BrokerStatus } from "./broker-status";

const brokerStatus = {
  live_trading_enabled: false,
  emergency_stop_active: true,
  connections: [
    {
      id: "connection-1",
      broker_type: "paper",
      environment: "sandbox",
      display_name: "Paper Sandbox",
      status: "connected",
      capabilities: {
        submit_order: true,
        account_snapshot: true,
      },
      last_synced_at: "2026-05-17T08:30:00Z",
      created_at: "2026-05-17T08:00:00Z",
      updated_at: "2026-05-17T08:30:00Z",
    },
  ],
  safety_switches: [
    {
      id: "switch-1",
      portfolio_id: "portfolio-1",
      scope_type: "global",
      scope_id: "global",
      broker_type: "*",
      environment: "*",
      switch_code: "emergency_stop",
      is_active: true,
      reason: "人工紧急停止。",
      activated_at: "2026-05-17T09:00:00Z",
      deactivated_at: null,
      created_at: "2026-05-17T09:00:00Z",
      updated_at: "2026-05-17T09:00:00Z",
    },
  ],
};

describe("券商状态页", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchBrokerStatus.mockResolvedValue(brokerStatus);
  });

  it("展示 live trading 默认关闭、paper adapter 状态和紧急停止状态", async () => {
    render(<BrokerStatus accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchBrokerStatus).toHaveBeenCalledWith("access-token");
    });

    expect(screen.getByRole("heading", { name: "券商状态" })).toBeTruthy();
    expect(screen.getByText("实盘写入关闭")).toBeTruthy();
    expect(screen.getByText("紧急停止已启用")).toBeTruthy();
    expect(screen.getByText("Paper Sandbox")).toBeTruthy();
    expect(screen.getByText("paper / sandbox")).toBeTruthy();
    expect(screen.getByText("已连接")).toBeTruthy();
  });

  it("全局 emergency stop active 时展示阻断原因和最近更新时间", async () => {
    render(<BrokerStatus accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("人工紧急停止。")).toBeTruthy();
    });

    expect(screen.getByText("global · emergency_stop")).toBeTruthy();
    expect(screen.getAllByText(/2026/).length).toBeGreaterThan(0);
  });

  it("未登录时展示登录提示", () => {
    render(<BrokerStatus accessToken={null} />);

    expect(screen.getByText("请先登录后查看券商状态。")).toBeTruthy();
    expect(apiMocks.fetchBrokerStatus).not.toHaveBeenCalled();
  });
});
