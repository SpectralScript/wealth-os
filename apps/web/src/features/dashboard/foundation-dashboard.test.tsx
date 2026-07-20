import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchHealth: vi.fn(),
  fetchPublicMarketOverview: vi.fn(),
}));

vi.mock("@/lib/api/platform", () => apiMocks);
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    accessToken: "session-token",
  }),
}));

import { FoundationDashboard } from "./foundation-dashboard";

const health = {
  service: "WealthQuant API",
  environment: "development",
  status: "OK",
  status_text: "正常",
  version: "0.1.0",
  checked_at: "2026-05-15T09:30:00Z",
  components: [
    {
      name: "api",
      display_name: "服务连接",
      status: "OK",
      status_text: "正常",
      message: "服务连接正常。",
    },
    {
      name: "database",
      display_name: "PostgreSQL",
      status: "DEGRADED",
      status_text: "降级",
      message: "PostgreSQL 连通性检查将在数据里程碑接入。",
    },
  ],
};

const publicMarketOverview = {
  source: "新浪财经公开行情",
  updated_at: "2026-05-15T16:15:00+08:00",
  items: [
    {
      symbol: "sh000300",
      name: "沪深 300",
      market: "A 股宽基",
      price: 4859.59,
      change: -55.0,
      change_percent: -1.12,
      updated_at: "2026-05-15T16:15:00+08:00",
      points: [4911.62, 4912.89, 4908.79, 4859.59],
    },
    {
      symbol: "fx_susdcnh",
      name: "美元/离岸人民币",
      market: "汇率",
      price: 6.8111,
      change: -0.0015,
      change_percent: -0.02,
      updated_at: "2026-05-16T05:00:05+08:00",
      points: [6.8123, 6.8118, 6.8111],
    },
  ],
};

describe("公开首页", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchHealth.mockResolvedValue(health);
    apiMocks.fetchPublicMarketOverview.mockResolvedValue(publicMarketOverview);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("展示登录入口、公开市场信息、系统介绍和运行概览", async () => {
    render(<FoundationDashboard />);

    await waitFor(() => {
      expect(apiMocks.fetchHealth).toHaveBeenCalled();
    });

    expect(screen.getAllByRole("link", { name: "登录系统" })[0].getAttribute("href")).toBe("/login");
    expect(screen.getAllByRole("link", { name: "创建账号" })[0].getAttribute("href")).toBe("/register");
    expect(screen.getByRole("heading", { name: "公开市场概览" })).toBeTruthy();
    expect(screen.getAllByText("沪深 300").length).toBeGreaterThan(0);
    expect(screen.getAllByText("美元/离岸人民币").length).toBeGreaterThan(0);
    expect(screen.getAllByText("4,859.59").length).toBeGreaterThan(0);
    expect(screen.getAllByText("-1.12%").length).toBeGreaterThan(0);
    expect(screen.getByText(/新浪财经公开行情/)).toBeTruthy();
    expect(screen.getByLabelText("沪深 300 盘中走势")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "中低频量化交易面板" })).toBeNull();
    expect(screen.getByRole("heading", { name: "运行概览" })).toBeTruthy();
    expect(screen.getByText("服务连接")).toBeTruthy();
    expect(screen.queryByText("观察")).toBeNull();
    expect(screen.queryByText("先检查")).toBeNull();
    expect(screen.queryByText("人工确认")).toBeNull();
    expect(screen.queryByText(/里程碑/)).toBeNull();
    expect(screen.queryByRole("link", { name: "证券库" })).toBeNull();
  });

  it("定时刷新公开市场概览并更新行情数值", async () => {
    vi.useFakeTimers();
    apiMocks.fetchPublicMarketOverview
      .mockResolvedValueOnce(publicMarketOverview)
      .mockResolvedValueOnce({
        ...publicMarketOverview,
        updated_at: "2026-05-15T16:16:00+08:00",
        items: [
          {
            ...publicMarketOverview.items[0],
            price: 4862,
            change: -52.59,
            change_percent: -1.07,
            points: [4911.62, 4908.79, 4862],
          },
        ],
      });

    render(<FoundationDashboard />);

    await act(async () => {
      await Promise.resolve();
    });
    expect(screen.getAllByText("4,859.59").length).toBeGreaterThan(0);

    await act(async () => {
      vi.advanceTimersByTime(60_000);
      await Promise.resolve();
    });

    expect(screen.getAllByText("4,862.00").length).toBeGreaterThan(0);
    expect(apiMocks.fetchPublicMarketOverview).toHaveBeenCalledTimes(2);
  });
});
