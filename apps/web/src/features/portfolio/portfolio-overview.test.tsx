import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchPortfolioPositions: vi.fn(),
  fetchPortfolioSummary: vi.fn(),
  fetchPortfolios: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { PortfolioOverview } from "./portfolio-overview";

const portfolio = {
  id: "portfolio-1",
  user_id: "user-1",
  name: "长期组合",
  description: "长期跟踪组合。",
  base_currency: "CNY",
  status: "active",
  created_at: "2026-05-15T09:00:00Z",
  updated_at: "2026-05-15T09:00:00Z",
};

const summary = {
  portfolio_id: "portfolio-1",
  cash_balance: "80000.0000",
  available_cash: "75000.0000",
  market_value: "20000.0000",
  total_equity: "100000.0000",
  position_count: 2,
  market_exposure: { CN: "0.20000000" },
  industry_exposure: { 科技: "0.08000000", 银行: "0.12000000" },
};

const positions = [
  {
    id: "position-1",
    portfolio_id: "portfolio-1",
    account_id: "account-1",
    market: "CN",
    symbol: "000001.SZ",
    quantity: "500.0000",
    available_quantity: "500.0000",
    average_cost: "15.0000",
    last_price: "16.0000",
    market_value: "8000.0000",
    industry: "科技",
    updated_at: "2026-05-15T09:00:00Z",
    created_at: "2026-05-15T09:00:00Z",
  },
  {
    id: "position-2",
    portfolio_id: "portfolio-1",
    account_id: "account-1",
    market: "CN",
    symbol: "600000.SS",
    quantity: "1000.0000",
    available_quantity: "800.0000",
    average_cost: "10.0000",
    last_price: "12.0000",
    market_value: "12000.0000",
    industry: "银行",
    updated_at: "2026-05-15T09:00:00Z",
    created_at: "2026-05-15T09:00:00Z",
  },
];

describe("账户与持仓", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchPortfolios.mockResolvedValue([portfolio]);
    apiMocks.fetchPortfolioSummary.mockResolvedValue(summary);
    apiMocks.fetchPortfolioPositions.mockResolvedValue(positions);
  });

  it("展示现金、持仓市值、总权益和持仓列表", async () => {
    render(<PortfolioOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchPortfolios).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchPortfolioSummary).toHaveBeenCalledWith("access-token", "portfolio-1");
      expect(apiMocks.fetchPortfolioPositions).toHaveBeenCalledWith("access-token", "portfolio-1");
    });

    expect(screen.getByRole("heading", { name: "账户与持仓" })).toBeTruthy();
    expect(screen.getByText("长期组合")).toBeTruthy();
    expect(screen.getByText("80000.0000")).toBeTruthy();
    expect(screen.getByText("20000.0000")).toBeTruthy();
    expect(screen.getByText("100000.0000")).toBeTruthy();
    expect(screen.getByText("000001.SZ")).toBeTruthy();
    expect(screen.getByText("600000.SS")).toBeTruthy();
  });

  it("展示市场和行业暴露", async () => {
    render(<PortfolioOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("暴露分析")).toBeTruthy();
    });

    expect(screen.getByText("CN")).toBeTruthy();
    expect(screen.getByText("20.00%")).toBeTruthy();
    expect(screen.getAllByText("科技").length).toBeGreaterThan(0);
    expect(screen.getByText("8.00%")).toBeTruthy();
    expect(screen.getAllByText("银行").length).toBeGreaterThan(0);
    expect(screen.getByText("12.00%")).toBeTruthy();
  });
});
