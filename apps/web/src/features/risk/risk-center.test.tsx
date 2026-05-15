import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchRiskChecks: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { RiskCenter } from "./risk-center";

const riskCheck = {
  id: "risk-1",
  portfolio_id: "portfolio-1",
  risk_rule_id: "rule-1",
  check_type: "cash_check",
  status: "BLOCK",
  severity: "critical",
  subject_type: "trade_intent",
  subject_id: "CN:600000.SS",
  evidence: {
    available_cash: "10000.00",
    required_cash: "12000.00",
  },
  message: "可用现金不足。",
  checked_at: "2026-05-15T09:30:00Z",
  created_at: "2026-05-15T09:30:00Z",
};

describe("风控中心", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchRiskChecks.mockResolvedValue([riskCheck]);
  });

  it("展示最近检查结果、状态、严重程度和证据摘要", async () => {
    render(<RiskCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchRiskChecks).toHaveBeenCalledWith("access-token", { limit: 20 });
    });

    expect(screen.getByRole("heading", { name: "风控中心" })).toBeTruthy();
    expect(screen.getByText("cash_check")).toBeTruthy();
    expect(screen.getByText("阻断")).toBeTruthy();
    expect(screen.getByText("严重")).toBeTruthy();
    expect(screen.getByText("可用现金不足。")).toBeTruthy();
    expect(screen.getByText("available_cash: 10000.00")).toBeTruthy();
    expect(screen.getByText("required_cash: 12000.00")).toBeTruthy();
  });

  it("无风控结果时展示空态", async () => {
    apiMocks.fetchRiskChecks.mockResolvedValue([]);

    render(<RiskCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("暂无风控检查结果。")).toBeTruthy();
    });
  });
});
