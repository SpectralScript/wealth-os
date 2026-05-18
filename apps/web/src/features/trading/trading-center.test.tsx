import { render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchTradingOverview: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { NotificationProvider } from "@/components/ui/notification";

import { TradingCenter } from "./trading-center";

function renderWithNotifications(ui: Parameters<typeof render>[0]) {
  return render(ui, { wrapper: NotificationProvider });
}

const overview = {
  context: {
    portfolio_id: "portfolio-1",
    account_id: "account-1",
    trade_date: "2026-05-17",
    broker_type: "simulated",
    environment: "sandbox",
  },
  summary: {
    portfolio_count: 1,
    account_count: 1,
    position_count: 1,
    open_order_plan_count: 2,
    pending_risk_count: 1,
    pass_order_plan_count: 0,
    warn_order_plan_count: 1,
    block_order_plan_count: 0,
    submitted_order_count: 1,
    filled_order_count: 0,
    trade_count: 1,
    risk_check_count: 1,
    open_data_quality_issue_count: 0,
    emergency_stop_active: true,
    live_trading_enabled: false,
  },
  portfolios: [
    {
      id: "portfolio-1",
      user_id: "user-1",
      name: "核心交易组合",
      description: "用于交易中心。",
      base_currency: "CNY",
      status: "active",
      created_at: "2026-05-17T08:00:00Z",
      updated_at: "2026-05-17T08:00:00Z",
    },
  ],
  accounts: [
    {
      id: "account-1",
      portfolio_id: "portfolio-1",
      name: "模拟现金账户",
      account_type: "simulated",
      currency: "CNY",
      cash_balance: "100000.0000",
      available_cash: "88000.0000",
      created_at: "2026-05-17T08:00:00Z",
      updated_at: "2026-05-17T08:00:00Z",
    },
  ],
  portfolio_summary: {
    portfolio_id: "portfolio-1",
    cash_balance: "100000.0000",
    available_cash: "88000.0000",
    market_value: "12000.0000",
    total_equity: "112000.0000",
    position_count: 1,
    market_exposure: { CN: "0.10714286" },
    industry_exposure: { 银行: "0.10714286" },
  },
  positions: [
    {
      id: "position-1",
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
      updated_at: "2026-05-17T08:00:00Z",
      created_at: "2026-05-17T08:00:00Z",
    },
  ],
  order_plans: [
    {
      id: "plan-pending",
      user_id: "user-1",
      portfolio_id: "portfolio-1",
      source_type: "strategy_signal",
      source_id: "signal-1",
      market: "CN",
      symbol: "000001.SZ",
      side: "buy",
      order_type: "limit",
      quantity: "500.0000",
      limit_price: "16.0000",
      estimated_amount: "8000.0000",
      status: "draft",
      risk_status: "PENDING",
      risk_result_id: null,
      warn_reason: null,
      submitted_at: null,
      approved_at: null,
      rejected_at: null,
      created_at: "2026-05-17T09:00:00Z",
      updated_at: "2026-05-17T09:00:00Z",
    },
    {
      id: "plan-warn",
      user_id: "user-1",
      portfolio_id: "portfolio-1",
      source_type: "manual",
      source_id: null,
      market: "CN",
      symbol: "600000.SS",
      side: "buy",
      order_type: "limit",
      quantity: "1000.0000",
      limit_price: "12.0000",
      estimated_amount: "12000.0000",
      status: "risk_checked",
      risk_status: "WARN",
      risk_result_id: "risk-1",
      warn_reason: null,
      submitted_at: null,
      approved_at: null,
      rejected_at: null,
      created_at: "2026-05-17T09:01:00Z",
      updated_at: "2026-05-17T09:01:00Z",
    },
  ],
  orders: [
    {
      id: "order-1",
      user_id: "user-1",
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      order_plan_id: "plan-warn",
      broker_type: "simulated",
      client_order_id: "simulated-001",
      idempotency_key: "overview-001",
      market: "CN",
      symbol: "600000.SS",
      side: "buy",
      order_type: "limit",
      quantity: "1000.0000",
      limit_price: "12.0000",
      status: "submitted",
      submitted_at: "2026-05-17T09:35:00Z",
      filled_at: null,
      canceled_at: null,
      rejection_reason: null,
      created_at: "2026-05-17T09:35:00Z",
      updated_at: "2026-05-17T09:35:00Z",
    },
  ],
  trades: [
    {
      id: "trade-1",
      user_id: "user-1",
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      order_id: "order-1",
      broker_type: "simulated",
      execution_id: "exec-1",
      market: "CN",
      symbol: "600000.SS",
      side: "buy",
      quantity: "1000.0000",
      price: "12.0000",
      amount: "12000.0000",
      fee: "5.0000",
      currency: "CNY",
      traded_at: "2026-05-17T09:36:00Z",
      created_at: "2026-05-17T09:36:00Z",
    },
  ],
  risk_checks: [
    {
      id: "risk-1",
      portfolio_id: "portfolio-1",
      risk_rule_id: "rule-1",
      check_type: "cash_check",
      status: "WARN",
      severity: "warning",
      subject_type: "order_plan",
      subject_id: "plan-warn",
      evidence: { available_cash: "88000.00", required_cash: "12000.00" },
      message: "单笔交易接近现金使用阈值。",
      checked_at: "2026-05-17T09:30:00Z",
      created_at: "2026-05-17T09:30:00Z",
    },
  ],
  risk_summary: { PASS: 0, WARN: 1, BLOCK: 0 },
  broker_status: {
    live_trading_enabled: false,
    emergency_stop_active: true,
    connections: [
      {
        id: "connection-1",
        broker_type: "paper",
        environment: "sandbox",
        display_name: "Paper Sandbox",
        status: "connected",
        capabilities: { place_order: true, query_positions: true },
        last_synced_at: "2026-05-17T09:00:00Z",
        created_at: "2026-05-17T08:00:00Z",
        updated_at: "2026-05-17T09:00:00Z",
      },
    ],
    safety_switches: [
      {
        id: "switch-1",
        portfolio_id: "portfolio-1",
        scope_type: "portfolio",
        scope_id: "portfolio-1",
        broker_type: "*",
        environment: "*",
        switch_code: "emergency_stop",
        is_active: true,
        reason: "测试组合紧急停止。",
        activated_at: "2026-05-17T09:01:00Z",
        deactivated_at: null,
        created_at: "2026-05-17T09:01:00Z",
        updated_at: "2026-05-17T09:01:00Z",
      },
    ],
  },
  data_quality_issues: [],
  pending_actions: [
    {
      action_type: "emergency_stop",
      severity: "critical",
      title: "紧急停止已启用",
      description: "当前安全开关处于启用状态，提交交易计划前需要确认约束原因。",
      subject_type: "broker_safety",
      subject_id: null,
    },
    {
      action_type: "risk_check_required",
      severity: "warning",
      title: "000001.SZ 需要执行交易前检查",
      description: "交易计划尚未完成预检查，确认前需要先生成检查结果。",
      subject_type: "order_plan",
      subject_id: "plan-pending",
    },
  ],
  timeline: [
    {
      id: "trade-trade-1",
      item_type: "trade",
      title: "600000.SS 成交",
      description: "1000.0000 股 · 12000.0000 CNY",
      occurred_at: "2026-05-17T09:36:00Z",
      status: "filled",
      subject_id: "trade-1",
    },
  ],
};

describe("交易中心", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchTradingOverview.mockResolvedValue(overview);
  });

  it("按交易概览展示交易指标、待处理事项和上下文状态", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="overview" />);

    await waitFor(() => {
      expect(apiMocks.fetchTradingOverview).toHaveBeenCalledWith("access-token", {});
    });

    expect(screen.getByText("交易概览")).toBeTruthy();
    expect(screen.getByText("交易指标摘要")).toBeTruthy();
    expect(screen.getByText("待处理事项")).toBeTruthy();
    expect(screen.getByText("上下文与安全状态")).toBeTruthy();
    expect(screen.getAllByText("核心交易组合").length).toBeGreaterThan(0);
    expect(screen.getByText("可用现金")).toBeTruthy();
    expect(screen.getByText("88000.0000")).toBeTruthy();
    expect(screen.getByText("待检查计划")).toBeTruthy();
    expect(screen.getAllByText("1").length).toBeGreaterThan(0);
    expect(screen.getAllByText("紧急停止已启用").length).toBeGreaterThan(0);
    expect(screen.getByText("Paper Sandbox")).toBeTruthy();
  });

  it("账户与持仓工作区使用统一的资金、库存和暴露表述", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="positions" />);

    await waitFor(() => {
      expect(screen.getByText("账户与持仓")).toBeTruthy();
    });

    expect(screen.getAllByText("模拟现金账户").length).toBeGreaterThan(0);
    expect(screen.getByText("资金概况")).toBeTruthy();
    expect(screen.getByText("持仓明细")).toBeTruthy();
    expect(screen.getByText("暴露结构")).toBeTruthy();
    expect(screen.getAllByText("600000.SS").length).toBeGreaterThan(0);
    expect(screen.getAllByText("银行").length).toBeGreaterThan(0);
    expect(screen.getAllByText("CN").length).toBeGreaterThan(0);
    expect(screen.queryByText("新建交易意图")).toBeNull();
  });

  it("交易计划工作区统一为交易意图、预检查和人工确认", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(screen.getByText("交易计划")).toBeTruthy();
    });

    expect(screen.getAllByText("新建交易意图").length).toBeGreaterThan(0);
    expect(screen.getByText("计划审核队列")).toBeTruthy();
    expect(screen.getByText("000001.SZ")).toBeTruthy();
    expect(screen.getByText("待预检查")).toBeTruthy();
    expect(screen.getAllByText("600000.SS").length).toBeGreaterThan(0);
    expect(screen.queryByText("执行订单")).toBeNull();
  });

  it("订单执行工作区只展示执行订单、执行连接和成交动作", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="execution" />);

    await waitFor(() => {
      expect(screen.getByText("订单执行")).toBeTruthy();
    });

    expect(screen.getByText("执行订单")).toBeTruthy();
    expect(screen.getByText("执行连接")).toBeTruthy();
    expect(screen.getByText("已提交")).toBeTruthy();
    expect(screen.getByText("Paper Sandbox")).toBeTruthy();
    expect(screen.getByText("模拟成交")).toBeTruthy();
    expect(screen.queryByText("新建交易意图")).toBeNull();
    expect(screen.queryByText("交易前检查记录")).toBeNull();
  });

  it("成交记录工作区展示成交明细和事件时间线", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="records" />);

    await waitFor(() => {
      expect(screen.getByText("成交记录")).toBeTruthy();
    });

    expect(screen.getByText("成交明细")).toBeTruthy();
    expect(screen.getByText("交易事件时间线")).toBeTruthy();
    expect(screen.getByText("exec-1")).toBeTruthy();
    expect(screen.getByText("600000.SS 成交")).toBeTruthy();
  });

  it("风控与安全工作区统一为检查记录、数据影响和安全状态", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="risk" />);

    await waitFor(() => {
      expect(screen.getByText("风控与安全")).toBeTruthy();
    });

    expect(screen.getByText("风控指标摘要")).toBeTruthy();
    expect(screen.getByText("交易前检查记录")).toBeTruthy();
    expect(screen.getByText("现金可用性检查")).toBeTruthy();
    expect(screen.getByText("单笔交易接近现金使用阈值。")).toBeTruthy();
    expect(screen.getByText("数据质量影响")).toBeTruthy();
    expect(screen.getByText("安全开关状态")).toBeTruthy();
    expect(screen.getByText("测试组合紧急停止。")).toBeTruthy();
    expect(screen.queryByText("Paper Sandbox")).toBeNull();
  });

  it.each(["overview", "positions", "plans", "execution", "records", "risk"] as const)(
    "%s 工作区把标题、上下文控件和内容统一收纳在同一张工作区卡片中",
    async (workspace) => {
      renderWithNotifications(
        <TradingCenter accessToken="access-token" showIntro={false} workspace={workspace} />,
      );

      await waitFor(() => {
        expect(screen.getByTestId("trading-workspace-card")).toBeTruthy();
      });

      const workspaceCards = screen.getAllByTestId("trading-workspace-card");
      expect(workspaceCards).toHaveLength(1);

      const workspaceCard = within(workspaceCards[0]);
      expect(workspaceCard.getByText("组合")).toBeTruthy();
      expect(workspaceCard.getByText("账户")).toBeTruthy();
      expect(workspaceCard.getByText("交易日")).toBeTruthy();
      expect(workspaceCard.getAllByTestId("trading-section-title").length).toBeGreaterThan(0);
    },
  );

  it("交易工作区区块标题使用统一层级和字号", async () => {
    renderWithNotifications(
      <TradingCenter accessToken="access-token" showIntro={false} workspace="plans" />,
    );

    await waitFor(() => {
      expect(screen.getByText("交易计划")).toBeTruthy();
    });

    for (const sectionTitle of screen.getAllByTestId("trading-section-title")) {
      expect(sectionTitle.className).toContain("text-base");
      expect(sectionTitle.className).toContain("font-semibold");
    }
  });
});
