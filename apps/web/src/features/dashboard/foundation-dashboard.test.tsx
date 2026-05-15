import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchHealth: vi.fn(),
  fetchSignals: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);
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
      display_name: "API 服务",
      status: "OK",
      status_text: "正常",
      message: "FastAPI 应用正在处理请求。",
    },
  ],
};

const signal = {
  id: "signal-1",
  strategy_version_id: "version-1",
  strategy_run_id: "run-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  market: "CN",
  symbol: "600000.SS",
  signal_date: "2026-05-15",
  signal_type: "strategy_signal",
  direction: "buy",
  confidence: "1.0000",
  status: "active",
  reason: "最近 3 个交易日收盘价涨幅超过 0.0300。",
  expires_at: "2026-05-20T15:00:00Z",
  details: { change_pct: "0.0500" },
  created_at: "2026-05-15T09:30:00Z",
};

describe("基础驾驶舱", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchHealth.mockResolvedValue(health);
    apiMocks.fetchSignals.mockResolvedValue([signal]);
  });

  it("展示最新策略信号块，包含方向、证券和理由", async () => {
    render(<FoundationDashboard />);

    await waitFor(() => {
      expect(apiMocks.fetchSignals).toHaveBeenCalledWith("session-token", {
        limit: 5,
        status: "active",
      });
    });

    expect(screen.getByRole("heading", { name: "最新策略信号" })).toBeTruthy();
    expect(screen.getByText("买入")).toBeTruthy();
    expect(screen.getByText("600000.SS")).toBeTruthy();
    expect(screen.getByText("最近 3 个交易日收盘价涨幅超过 0.0300。")).toBeTruthy();
  });
});
