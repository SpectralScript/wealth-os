import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  approveOrderPlan: vi.fn(),
  createOrderPlan: vi.fn(),
  fetchOrderPlans: vi.fn(),
  fetchOrders: vi.fn(),
  fetchPortfolios: vi.fn(),
  fetchTrades: vi.fn(),
  rejectOrderPlan: vi.fn(),
  runOrderPlanRiskCheck: vi.fn(),
  simulateFillOrder: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { NotificationProvider } from "@/components/ui/notification";
import type { OrderPlanRead, OrderRead, TradeRead } from "@/types/order";

import { OrderCenter } from "./order-center";

function renderWithNotifications(ui: Parameters<typeof render>[0]) {
  return render(ui, { wrapper: NotificationProvider });
}

const passPlan: OrderPlanRead = {
  id: "plan-pass",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  source_type: "manual",
  source_id: null,
  market: "CN",
  symbol: "600000.SS",
  side: "buy",
  order_type: "limit",
  quantity: "1000.0000",
  limit_price: "10.5000",
  estimated_amount: "10500.0000",
  status: "risk_checked",
  risk_status: "PASS",
  risk_result_id: "risk-pass",
  warn_reason: null,
  submitted_at: null,
  approved_at: null,
  rejected_at: null,
  created_at: "2026-05-17T09:00:00Z",
  updated_at: "2026-05-17T09:00:00Z",
};

const warnPlan: OrderPlanRead = {
  ...passPlan,
  id: "plan-warn",
  symbol: "000001.SZ",
  risk_status: "WARN",
  risk_result_id: "risk-warn",
};

const blockPlan: OrderPlanRead = {
  ...passPlan,
  id: "plan-block",
  symbol: "00700.HK",
  risk_status: "BLOCK",
  risk_result_id: "risk-block",
};

const filledOrder: OrderRead = {
  id: "order-history",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  account_id: "account-1",
  order_plan_id: "plan-pass",
  broker_type: "simulated",
  client_order_id: "client-history",
  idempotency_key: "api-idem-history",
  market: "CN",
  symbol: "600000.SS",
  side: "buy",
  order_type: "limit",
  quantity: "1000.0000",
  limit_price: "10.5000",
  status: "filled",
  submitted_at: "2026-05-17T09:05:00Z",
  filled_at: "2026-05-17T09:06:00Z",
  canceled_at: null,
  rejection_reason: null,
  created_at: "2026-05-17T09:05:00Z",
  updated_at: "2026-05-17T09:06:00Z",
};

const filledTrade: TradeRead = {
  id: "trade-history",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  account_id: "account-1",
  order_id: "order-history",
  broker_type: "simulated",
  execution_id: "exec-history",
  market: "CN",
  symbol: "600000.SS",
  side: "buy",
  quantity: "1000.0000",
  price: "10.5000",
  amount: "10500.0000",
  fee: "0.0000",
  currency: "CNY",
  traded_at: "2026-05-17T09:06:00Z",
  created_at: "2026-05-17T09:06:00Z",
};

describe("订单中心", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchPortfolios.mockResolvedValue([]);
    apiMocks.fetchOrderPlans.mockResolvedValue([]);
    apiMocks.fetchOrders.mockResolvedValue([]);
    apiMocks.fetchTrades.mockResolvedValue([]);
  });

  it("展示草稿列表、风险状态和订单时间线空态", async () => {
    apiMocks.fetchOrderPlans.mockResolvedValue([passPlan, warnPlan, blockPlan]);

    renderWithNotifications(
      <OrderCenter
        accessToken="access-token"
        initialOrderPlans={[passPlan, warnPlan, blockPlan]}
      />,
    );

    await waitFor(() => {
      expect(apiMocks.fetchPortfolios).toHaveBeenCalledWith("access-token");
    });

    expect(screen.getByRole("heading", { name: "交易订单" })).toBeTruthy();
    expect(screen.getByText("草稿列表")).toBeTruthy();
    expect(screen.getByText("600000.SS")).toBeTruthy();
    expect(screen.getByText("通过")).toBeTruthy();
    expect(screen.getByText("警告")).toBeTruthy();
    expect(screen.getByText("阻断")).toBeTruthy();
    expect(screen.getByText("暂无订单时间线。")).toBeTruthy();
  });

  it("从 API 加载历史订单草稿、订单和成交", async () => {
    apiMocks.fetchOrderPlans.mockResolvedValue([passPlan]);
    apiMocks.fetchOrders.mockResolvedValue([filledOrder]);
    apiMocks.fetchTrades.mockResolvedValue([filledTrade]);

    renderWithNotifications(<OrderCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchPortfolios).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchOrderPlans).toHaveBeenCalledWith("access-token", { limit: 50 });
      expect(apiMocks.fetchOrders).toHaveBeenCalledWith("access-token", { limit: 50 });
      expect(apiMocks.fetchTrades).toHaveBeenCalledWith("access-token", { limit: 50 });
    });

    expect(screen.getByText("600000.SS 已成交")).toBeTruthy();
    expect(screen.getByText("600000.SS 模拟成交")).toBeTruthy();
    expect(screen.getByText("1000.0000 股 · 10500.0000 CNY")).toBeTruthy();
  });

  it("BLOCK 风控结果禁用批准动作", () => {
    renderWithNotifications(<OrderCenter accessToken={null} initialOrderPlans={[blockPlan]} />);

    const approveButton = screen.getByRole("button", { name: "批准 00700.HK" });
    expect((approveButton as HTMLButtonElement).disabled).toBe(true);
  });

  it("WARN 风控结果批准前必须填写说明", () => {
    renderWithNotifications(<OrderCenter accessToken={null} initialOrderPlans={[warnPlan]} />);

    const approveButton = screen.getByRole("button", { name: "批准 000001.SZ" });
    expect((approveButton as HTMLButtonElement).disabled).toBe(true);

    fireEvent.change(screen.getByPlaceholderText("填写 WARN 说明"), {
      target: { value: "流动性风险已人工确认。" },
    });

    expect((approveButton as HTMLButtonElement).disabled).toBe(false);
  });

  it("创建草稿表单不预填固定市场和证券", () => {
    renderWithNotifications(<OrderCenter accessToken={null} />);

    expect((screen.getByLabelText("市场") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("证券代码") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("数量") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("限价") as HTMLInputElement).value).toBe("");
  });
});
