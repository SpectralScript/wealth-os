import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  approveOrderPlan: vi.fn(),
  createOrderPlan: vi.fn(),
  fetchTradingOverview: vi.fn(),
  rejectOrderPlan: vi.fn(),
  runOrderPlanRiskCheck: vi.fn(),
  simulateFillOrder: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

const sonnerMock = vi.hoisted(() => {
  const toast = Object.assign(vi.fn(), {
    error: vi.fn(),
    info: vi.fn(),
    success: vi.fn(),
  });

  return { toast };
});

vi.mock("sonner", () => ({
  Toaster: () => <div data-testid="sonner-toaster" />,
  toast: sonnerMock.toast,
}));

import { NotificationProvider } from "@/components/ui/notification";

import { TradingCenter } from "./trading-center";

function renderWithNotifications(ui: Parameters<typeof render>[0]) {
  return render(ui, { wrapper: NotificationProvider });
}

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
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
      description: "用于交易。",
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
      order_plan_id: "plan-pending",
      source_type: "strategy_signal",
      source_id: "signal-1",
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

describe("交易", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchTradingOverview.mockResolvedValue(overview);
    apiMocks.approveOrderPlan.mockResolvedValue(overview.orders[0]);
    apiMocks.createOrderPlan.mockResolvedValue(overview.order_plans[0]);
    apiMocks.rejectOrderPlan.mockResolvedValue(overview.order_plans[0]);
    apiMocks.runOrderPlanRiskCheck.mockResolvedValue(overview.order_plans[0]);
    apiMocks.simulateFillOrder.mockResolvedValue(overview.trades[0]);
    sonnerMock.toast.error.mockClear();
    sonnerMock.toast.info.mockClear();
    sonnerMock.toast.success.mockClear();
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
    expect(screen.getByRole("link", { name: /紧急停止已启用/ }).getAttribute("href")).toBe(
      "/trading/risk",
    );
    expect(
      screen.getByRole("link", { name: /000001.SZ 需要执行交易前检查/ }).getAttribute("href"),
    ).toBe("/trading/plans#order-plan-plan-pending");
    expect(screen.getByText("Paper Sandbox")).toBeTruthy();
  });

  it("交易待办队列为空但摘要有待检查计划时仍展示兜底动作", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      pending_actions: [],
      summary: {
        ...overview.summary,
        emergency_stop_active: false,
        open_data_quality_issue_count: 0,
        pending_risk_count: 2,
        warn_order_plan_count: 0,
      },
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="overview" />);

    await waitFor(() => {
      expect(screen.getByRole("link", { name: /有交易计划等待预检查/ })).toBeTruthy();
    });

    expect(screen.getByText("2 个计划需要完成交易前风控检查，检查通过后再进入人工确认。")).toBeTruthy();
    expect(screen.getByRole("link", { name: /有交易计划等待预检查/ }).getAttribute("href")).toBe(
      "/trading/plans",
    );
    expect(screen.queryByRole("heading", { name: "暂无交易待办" })).toBeNull();
  });

  it("账户与持仓页面使用统一的资金、库存和暴露表述", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="positions" />);

    await waitFor(() => {
      expect(screen.getByText("账户与持仓")).toBeTruthy();
    });

    expect(screen.getAllByText("模拟现金账户").length).toBeGreaterThan(0);
    expect(screen.getByText("本地模拟账户 · CNY")).toBeTruthy();
    expect(screen.queryByText("simulated · CNY")).toBeNull();
    expect(screen.getByText("100,000.00")).toBeTruthy();
    expect(screen.getByText("88,000.00")).toBeTruthy();
    expect(screen.queryByText("100000.0000")).toBeNull();
    expect(screen.getByText("1,000")).toBeTruthy();
    expect(screen.getByText("800")).toBeTruthy();
    expect(screen.getByText("10.00")).toBeTruthy();
    expect(screen.getByText("12.00")).toBeTruthy();
    expect(screen.getByText("12,000.00")).toBeTruthy();
    expect(screen.queryByText("1000.0000")).toBeNull();
    expect(screen.queryByText("12000.0000")).toBeNull();
    expect(screen.getByText("资金概况")).toBeTruthy();
    expect(screen.getByText("持仓明细")).toBeTruthy();
    expect(screen.getByText("暴露结构")).toBeTruthy();
    expect(screen.getAllByText("600000.SS").length).toBeGreaterThan(0);
    expect(screen.getAllByText("银行").length).toBeGreaterThan(0);
    expect(screen.getAllByText("CN").length).toBeGreaterThan(0);
    expect(screen.queryByText("新建交易意图")).toBeNull();
  });

  it("交易计划页面统一为交易意图、预检查和人工确认", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(screen.getByText("交易计划")).toBeTruthy();
    });

    expect(screen.getAllByText("新建交易意图").length).toBeGreaterThan(0);
    expect(screen.getByText("计划审核队列")).toBeTruthy();
    expect(document.getElementById("order-plan-plan-pending")).toBeTruthy();
    expect(document.getElementById("order-plan-plan-warn")).toBeTruthy();
    expect(screen.getByText("000001.SZ")).toBeTruthy();
    expect(screen.getByText("买入 500 · 限价")).toBeTruthy();
    expect(screen.getByText("已预检查 · 预计金额 12,000.00")).toBeTruthy();
    expect(screen.queryByText("买入 500.0000 · 限价")).toBeNull();
    expect(screen.queryByText("已预检查 · 预计金额 12000.0000")).toBeNull();
    expect(screen.getByText("待预检查")).toBeTruthy();
    expect(screen.getAllByText("600000.SS").length).toBeGreaterThan(0);
    expect(screen.queryByText("执行订单")).toBeNull();
  });

  it("新建交易意图前先校验必要字段，避免空表单进入 API", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "新建交易意图" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "新建交易意图" }));

    expect(apiMocks.createOrderPlan).not.toHaveBeenCalled();
    expect(sonnerMock.toast.error).toHaveBeenCalledWith("请先填写证券代码、市场、数量和限价。", {
      duration: 5000,
    });
    expect(apiMocks.fetchTradingOverview).toHaveBeenCalledTimes(1);
  });

  it("新建交易意图时只展示当前可执行的限价类型", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "新建交易意图" })).toBeTruthy();
    });

    openSelect("类型");

    expect(await screen.findByRole("option", { name: "限价" })).toBeTruthy();
    expect(screen.queryByRole("option", { name: "市价" })).toBeNull();
  });

  it("从研究信号进入交易计划时保留来源用于生成草稿", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      summary: {
        ...overview.summary,
        emergency_stop_active: false,
        open_data_quality_issue_count: 0,
      },
      broker_status: {
        ...overview.broker_status,
        emergency_stop_active: false,
        safety_switches: [],
      },
    });

    renderWithNotifications(
      <TradingCenter
        accessToken="access-token"
        initialDraftSource={{
          limitPrice: "10.50",
          market: "CN",
          quantity: "1000",
          side: "buy",
          sourceId: "signal-1",
          sourceType: "signal",
          symbol: "600000.SS",
        }}
        workspace="plans"
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("来自策略信号")).toBeTruthy();
    });

    expect(screen.getByText(/signal-1/)).toBeTruthy();
    expect(screen.getByText("请先核对数量、限价和交易前约束，创建后立刻执行预检查。")).toBeTruthy();
    expect(screen.getByText("交易意图：买入 600000.SS · CN · 1,000 股 · 限价 10.50")).toBeTruthy();
    expect(screen.queryByText(/signal \/ signal-1 \/ CN \/ 600000\.SS \/ buy/)).toBeNull();
    expect((screen.getByLabelText("证券代码") as HTMLInputElement).value).toBe("600000.SS");
    expect((screen.getByLabelText("市场") as HTMLInputElement).value).toBe("CN");
    expect((screen.getByLabelText("数量") as HTMLInputElement).value).toBe("1000");
    expect((screen.getByLabelText("限价") as HTMLInputElement).value).toBe("10.50");
    fireEvent.click(screen.getByRole("button", { name: "新建交易意图" }));

    await waitFor(() => {
      expect(apiMocks.createOrderPlan).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          market: "CN",
          limit_price: "10.50",
          quantity: "1000",
          side: "buy",
          source_id: "signal-1",
          source_type: "strategy_signal",
          symbol: "600000.SS",
        }),
      );
    });
  });

  it("从缺参研究信号进入交易计划时明确提示补齐交易参数", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      summary: {
        ...overview.summary,
        emergency_stop_active: false,
        open_data_quality_issue_count: 0,
      },
      broker_status: {
        ...overview.broker_status,
        emergency_stop_active: false,
        safety_switches: [],
      },
    });

    renderWithNotifications(
      <TradingCenter
        accessToken="access-token"
        initialDraftSource={{
          market: "CN",
          side: "buy",
          sourceId: "signal-1",
          sourceType: "signal",
          symbol: "600000.SS",
        }}
        workspace="plans"
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("来自策略信号")).toBeTruthy();
    });

    expect(screen.getByText("信号缺少数量和限价，请补齐后再创建交易意图。")).toBeTruthy();
    expect(screen.getByText("交易意图：买入 600000.SS · CN · 限价")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "新建交易意图" }));

    expect(apiMocks.createOrderPlan).not.toHaveBeenCalled();
    expect(sonnerMock.toast.error).toHaveBeenCalledWith(
      "策略信号缺少数量和限价，请补齐后再创建交易意图。",
      { duration: 5000 },
    );
  });

  it("存在开放数据质量问题时暂缓交易计划确认", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      summary: {
        ...overview.summary,
        open_data_quality_issue_count: 2,
      },
      data_quality_issues: [
        {
          id: "quality-1",
          dataset: "daily_bar",
          market: "CN",
          symbol: "600000.SS",
          issue_type: "STALE_DATA",
          severity: "warning",
          status: "open",
          description: "日 K 行情滞后。",
          created_at: "2026-05-17T08:30:00Z",
        },
      ],
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(screen.getByText("先处理数据质量问题")).toBeTruthy();
    });

    expect(screen.getByText("当前存在 2 个开放数据质量问题，先完成数据修复或确认后再批准交易计划。")).toBeTruthy();
    expect(screen.getByRole("link", { name: /查看数据质量影响/ }).getAttribute("href")).toBe(
      "/trading/risk",
    );
    expect(screen.getByRole("link", { name: /去处理数据质量/ }).getAttribute("href")).toBe(
      "/data/items?dataset=daily_bar",
    );
    expect(
      (screen.getByRole("button", { name: "批准 600000.SS" }) as HTMLButtonElement).disabled,
    ).toBe(true);
  });

  it("紧急停止启用时禁止批准已通过预检查的计划", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      order_plans: [
        {
          ...overview.order_plans[0],
          id: "plan-pass",
          symbol: "000002.SZ",
          status: "risk_checked",
          risk_status: "PASS",
          warn_reason: null,
        },
      ],
      summary: {
        ...overview.summary,
        open_data_quality_issue_count: 0,
        open_order_plan_count: 1,
        pending_risk_count: 0,
        pass_order_plan_count: 1,
        warn_order_plan_count: 0,
      },
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(screen.getByText("交易安全门已阻断")).toBeTruthy();
    });

    expect(screen.getByText("紧急停止处于启用状态，先关闭或处理安全开关，再批准交易计划。")).toBeTruthy();
    expect(screen.getByRole("link", { name: /查看安全开关/ }).getAttribute("href")).toBe(
      "/trading/risk",
    );
    expect(
      (screen.getByRole("button", { name: "批准 000002.SZ" }) as HTMLButtonElement).disabled,
    ).toBe(true);
  });

  it("没有账户上下文时提示先选择账户并禁止批准计划", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      context: {
        ...overview.context,
        account_id: null,
      },
      accounts: [],
      order_plans: [
        {
          ...overview.order_plans[1],
          id: "plan-pass",
          risk_status: "PASS",
          warn_reason: null,
        },
      ],
      summary: {
        ...overview.summary,
        account_count: 0,
        emergency_stop_active: false,
        open_data_quality_issue_count: 0,
        open_order_plan_count: 1,
        pending_risk_count: 0,
        pass_order_plan_count: 1,
        warn_order_plan_count: 0,
      },
      broker_status: {
        ...overview.broker_status,
        emergency_stop_active: false,
        safety_switches: [],
      },
      data_quality_issues: [],
      pending_actions: [],
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(screen.getByText("先选择交易账户")).toBeTruthy();
    });

    expect(screen.getByText("当前组合没有可用于提交订单的账户，先选择或配置账户，再批准交易计划。")).toBeTruthy();
    expect(screen.getByRole("link", { name: /配置交易接入/ }).getAttribute("href")).toBe(
      "/settings/trading-access",
    );
    expect(screen.getByRole("link", { name: /查看账户与持仓/ }).getAttribute("href")).toBe(
      "/trading/positions",
    );
    expect(
      (screen.getByRole("button", { name: "批准 600000.SS" }) as HTMLButtonElement).disabled,
    ).toBe(true);
  });

  it("交易计划批准成功后提示已进入订单执行并刷新概览", async () => {
    const passOverview = {
      ...overview,
      summary: {
        ...overview.summary,
        emergency_stop_active: false,
        open_data_quality_issue_count: 0,
        open_order_plan_count: 1,
        pending_risk_count: 0,
        pass_order_plan_count: 1,
        warn_order_plan_count: 0,
      },
      broker_status: {
        ...overview.broker_status,
        emergency_stop_active: false,
        safety_switches: [],
      },
      order_plans: [
        {
          ...overview.order_plans[1],
          id: "plan-pass",
          risk_status: "PASS",
          warn_reason: null,
        },
      ],
      data_quality_issues: [],
      pending_actions: [],
    };
    const submittedOverview = {
      ...passOverview,
      summary: {
        ...passOverview.summary,
        open_order_plan_count: 0,
        submitted_order_count: 2,
      },
      order_plans: [],
    };
    apiMocks.fetchTradingOverview
      .mockResolvedValueOnce(passOverview)
      .mockResolvedValueOnce(submittedOverview);
    apiMocks.approveOrderPlan.mockResolvedValue({
      ...overview.orders[0],
      id: "order-approved",
      order_plan_id: "plan-pass",
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(
        (screen.getByRole("button", { name: "批准 600000.SS" }) as HTMLButtonElement).disabled,
      ).toBe(false);
    });

    fireEvent.click(screen.getByRole("button", { name: "批准 600000.SS" }));

    await waitFor(() => {
      expect(sonnerMock.toast.success).toHaveBeenCalledWith("交易计划已确认并提交，请在订单执行中跟踪。", {
        duration: 5000,
      });
    });
    expect(apiMocks.fetchTradingOverview).toHaveBeenCalledTimes(2);
  });

  it("交易计划批准失败后提示原因并刷新交易概览", async () => {
    const passOverview = {
      ...overview,
      summary: {
        ...overview.summary,
        emergency_stop_active: false,
        open_data_quality_issue_count: 0,
        open_order_plan_count: 1,
        pending_risk_count: 0,
        pass_order_plan_count: 1,
        warn_order_plan_count: 0,
      },
      broker_status: {
        ...overview.broker_status,
        emergency_stop_active: false,
        safety_switches: [],
      },
      order_plans: [
        {
          ...overview.order_plans[1],
          id: "plan-pass",
          risk_status: "PASS",
          warn_reason: null,
        },
      ],
      data_quality_issues: [],
      pending_actions: [],
    };
    const blockedOverview = {
      ...passOverview,
      summary: {
        ...passOverview.summary,
        open_data_quality_issue_count: 1,
      },
      data_quality_issues: [
        {
          id: "quality-1",
          dataset: "daily_bar",
          market: "CN",
          symbol: "600000.SS",
          issue_type: "STALE_DATA",
          severity: "warning",
          status: "OPEN",
          description: "日 K 行情滞后。",
          created_at: "2026-05-17T08:30:00Z",
        },
      ],
    };
    apiMocks.fetchTradingOverview
      .mockResolvedValueOnce(passOverview)
      .mockResolvedValueOnce(blockedOverview);
    apiMocks.approveOrderPlan.mockRejectedValue(
      new Error("交易计划批准被数据质量问题阻断。"),
    );

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(
        (screen.getByRole("button", { name: "批准 600000.SS" }) as HTMLButtonElement).disabled,
      ).toBe(false);
    });

    fireEvent.click(screen.getByRole("button", { name: "批准 600000.SS" }));

    await waitFor(() => {
      expect(sonnerMock.toast.error).toHaveBeenCalledWith("交易计划批准被数据质量问题阻断。", {
        duration: 5000,
      });
    });
    await waitFor(() => {
      expect(apiMocks.fetchTradingOverview).toHaveBeenCalledTimes(2);
    });
    expect(screen.getByText("先处理数据质量问题")).toBeTruthy();
  });

  it("拒绝交易计划时提交用户填写的拒绝原因", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(screen.getByLabelText("拒绝原因 000001.SZ")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("拒绝原因 000001.SZ"), {
      target: { value: "价格已经脱离计划区间，等待下一次信号。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "拒绝 000001.SZ" }));

    await waitFor(() => {
      expect(apiMocks.rejectOrderPlan).toHaveBeenCalledWith("access-token", "plan-pending", {
        reason: "价格已经脱离计划区间，等待下一次信号。",
      });
    });
    expect(sonnerMock.toast.success).toHaveBeenCalledWith("交易计划已拒绝。", {
      duration: 5000,
    });
  });

  it("拒绝交易计划前必须填写拒绝原因，便于后续复盘追踪", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "拒绝 000001.SZ" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "拒绝 000001.SZ" }));

    expect(apiMocks.rejectOrderPlan).not.toHaveBeenCalled();
    expect(sonnerMock.toast.error).toHaveBeenCalledWith("请先填写拒绝原因，便于复盘追踪。", {
      duration: 5000,
    });
    expect(apiMocks.fetchTradingOverview).toHaveBeenCalledTimes(1);
  });

  it("订单执行页面只展示执行订单、执行连接和成交动作", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="execution" />);

    await waitFor(() => {
      expect(screen.getByText("订单执行")).toBeTruthy();
    });

    expect(screen.getByText("执行订单")).toBeTruthy();
    expect(screen.getByText("执行连接")).toBeTruthy();
    expect(screen.getByText("已提交")).toBeTruthy();
    expect(screen.getByText("Paper Sandbox")).toBeTruthy();
    expect(screen.getByText("本地模拟")).toBeTruthy();
    expect(screen.getByText("模拟券商 / 沙箱")).toBeTruthy();
    expect(screen.getByText("1,000")).toBeTruthy();
    expect(document.getElementById("order-order-1")).toBeTruthy();
    expect(screen.queryByText("1000.0000")).toBeNull();
    expect(screen.getByText("模拟成交")).toBeTruthy();
    expect(screen.queryByText("simulated")).toBeNull();
    expect(screen.queryByText("paper / 模拟")).toBeNull();
    expect(screen.queryByText("新建交易意图")).toBeNull();
    expect(screen.queryByText("交易前检查记录")).toBeNull();
  });

  it("非模拟券商订单不提供模拟成交动作，避免误导真实执行流程", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      orders: [
        {
          ...overview.orders[0],
          broker_type: "paper",
          id: "order-paper-1",
          status: "submitted",
          symbol: "000002.SZ",
        },
      ],
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="execution" />);

    await waitFor(() => {
      expect(screen.getByText("000002.SZ")).toBeTruthy();
    });

    expect(screen.queryByRole("button", { name: "模拟成交" })).toBeNull();
    expect(screen.getByText("等待券商回报")).toBeTruthy();
  });

  it("已成交模拟订单在执行页显示已完成而不是等待券商回报", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      orders: [
        {
          ...overview.orders[0],
          broker_type: "simulated",
          filled_at: "2026-05-17T09:36:00Z",
          id: "order-1",
          status: "filled",
          symbol: "600000.SS",
        },
      ],
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="execution" />);

    await waitFor(() => {
      expect(screen.getByText("600000.SS")).toBeTruthy();
    });

    expect(screen.queryByRole("button", { name: "模拟成交" })).toBeNull();
    expect(screen.getByRole("link", { name: "进入交易复盘" }).getAttribute("href")).toBe(
      "/reviews/trades?trade_id=trade-1",
    );
    expect(screen.queryByText("等待券商回报")).toBeNull();
  });

  it("成交记录页面展示成交明细和事件时间线", async () => {
    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="records" />);

    await waitFor(() => {
      expect(screen.getByText("成交记录")).toBeTruthy();
    });

    expect(screen.getByText("成交明细")).toBeTruthy();
    expect(screen.getByText("交易事件时间线")).toBeTruthy();
    expect(screen.getByText("exec-1")).toBeTruthy();
    expect(screen.getByText("1,000")).toBeTruthy();
    expect(screen.getByText("12.00")).toBeTruthy();
    expect(screen.getByText("12,000.00")).toBeTruthy();
    expect(screen.getByText("5.00")).toBeTruthy();
    expect(screen.queryByText("1000.0000")).toBeNull();
    expect(screen.queryByText("12000.0000")).toBeNull();
    expect(screen.getByRole("link", { name: "补充复盘" }).getAttribute("href")).toBe(
      "/reviews/trades?trade_id=trade-1",
    );
    expect(screen.getByRole("link", { name: "策略信号" }).getAttribute("href")).toBe(
      "/research/signal-desk?signal_id=signal-1",
    );
    expect(screen.getByText("600000.SS 成交")).toBeTruthy();
    expect(screen.getByText("成交事件")).toBeTruthy();
    expect(screen.queryByText("trade")).toBeNull();
  });

  it("交易核心页面没有记录时提供下一步操作入口", async () => {
    const emptyTradingOverview = {
      ...overview,
      accounts: [],
      positions: [],
      order_plans: [],
      orders: [],
      trades: [],
      risk_checks: [],
      data_quality_issues: [],
      pending_actions: [],
      timeline: [],
      context: {
        ...overview.context,
        account_id: null,
      },
      portfolio_summary: {
        ...overview.portfolio_summary,
        industry_exposure: {},
        market_exposure: {},
        position_count: 0,
      },
      summary: {
        ...overview.summary,
        account_count: 0,
        emergency_stop_active: false,
        filled_order_count: 0,
        open_data_quality_issue_count: 0,
        open_order_plan_count: 0,
        pass_order_plan_count: 0,
        pending_risk_count: 0,
        position_count: 0,
        risk_check_count: 0,
        submitted_order_count: 0,
        trade_count: 0,
        warn_order_plan_count: 0,
      },
      broker_status: {
        ...overview.broker_status,
        connections: [],
        emergency_stop_active: false,
        safety_switches: [],
      },
    };
    apiMocks.fetchTradingOverview.mockResolvedValue(emptyTradingOverview);

    const { rerender } = renderWithNotifications(
      <TradingCenter accessToken="access-token" workspace="positions" />,
    );

    await waitFor(() => {
      expect(
        screen.getByText(
          "暂无账户资金记录。先配置交易接入并同步账户资金，确认可用现金后再创建或审核交易计划。",
        ),
      ).toBeTruthy();
    });
    const emptyAccountState = screen
      .getByRole("heading", { name: "暂无账户资金记录" })
      .closest('[data-slot="empty"]');
    expect(emptyAccountState).toBeTruthy();
    expect(
      within(emptyAccountState as HTMLElement)
        .getByRole("link", { name: "配置交易接入" })
        .getAttribute("href"),
    ).toBe("/settings/trading-access");
    expect(
      within(emptyAccountState as HTMLElement)
        .getByRole("link", { name: "同步持仓数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      screen.getByText(
        "暂无持仓记录。先同步持仓数据确认可卖数量和成本，再根据研究信号创建低频交易计划。",
      ),
    ).toBeTruthy();
    const emptyPositionState = screen
      .getByRole("heading", { name: "暂无持仓记录" })
      .closest('[data-slot="empty"]');
    expect(emptyPositionState).toBeTruthy();
    expect(
      within(emptyPositionState as HTMLElement)
        .getByRole("link", { name: "创建交易计划" })
        .getAttribute("href"),
    ).toBe("/trading/plans");
    expect(
      within(emptyPositionState as HTMLElement)
        .getByRole("link", { name: "同步持仓数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      screen.getAllByText(
        "暂无暴露数据。先同步账户与持仓，形成市场和行业暴露后再检查交易计划是否会集中风险。",
      ).length,
    ).toBeGreaterThan(0);
    expect(
      screen.getAllByRole("link", { name: "同步持仓数据" }).map((link) => link.getAttribute("href")),
    ).toEqual(["/data/runs", "/data/runs", "/data/runs", "/data/runs"]);
    expect(
      screen.getAllByRole("link", { name: "查看交易计划" }).map((link) => link.getAttribute("href")),
    ).toEqual(["/trading/plans", "/trading/plans"]);

    rerender(<TradingCenter accessToken="access-token" workspace="plans" />);

    await waitFor(() => {
      expect(
        screen.getByText(
          "暂无待审核交易计划。先从研究信号或手工意图生成计划，补齐数量和限价后立即执行预检查。",
        ),
      ).toBeTruthy();
    });
    expect(screen.getByRole("link", { name: "填写交易意图" }).getAttribute("href")).toBe(
      "#trading-plan-symbol",
    );
    expect(screen.getByRole("link", { name: "查看研究信号" }).getAttribute("href")).toBe(
      "/research/signal-desk",
    );

    rerender(<TradingCenter accessToken="access-token" workspace="execution" />);

    await waitFor(() => {
      expect(
        screen.getByText(
          "暂无执行订单。先回到交易计划完成预检查和确认，通过后订单才会进入执行队列。",
        ),
      ).toBeTruthy();
    });
    const emptyExecutionOrderState = screen
      .getByRole("heading", { name: "暂无执行订单" })
      .closest('[data-slot="empty"]');
    expect(emptyExecutionOrderState).toBeTruthy();
    expect(
      within(emptyExecutionOrderState as HTMLElement)
        .getByRole("link", { name: "查看交易计划" })
        .getAttribute("href"),
    ).toBe("/trading/plans");
    expect(
      within(emptyExecutionOrderState as HTMLElement)
        .getByRole("link", { name: "查看风控与安全" })
        .getAttribute("href"),
    ).toBe("/trading/risk");
    expect(
      screen.getByText(
        "暂无执行连接。先配置模拟或实盘券商连接，并确认风控与安全开关允许提交订单。",
      ),
    ).toBeTruthy();
    const emptyExecutionConnectionState = screen
      .getByRole("heading", { name: "暂无执行连接" })
      .closest('[data-slot="empty"]');
    expect(emptyExecutionConnectionState).toBeTruthy();
    expect(
      within(emptyExecutionConnectionState as HTMLElement)
        .getByRole("link", { name: "配置执行连接" })
        .getAttribute("href"),
    ).toBe("/settings/trading-access");
    expect(
      within(emptyExecutionConnectionState as HTMLElement)
        .getByRole("link", { name: "查看风控与安全" })
        .getAttribute("href"),
    ).toBe("/trading/risk");

    rerender(<TradingCenter accessToken="access-token" workspace="records" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无成交记录" })).toBeTruthy();
    });
    const emptyTradeRecordState = screen
      .getByRole("heading", { name: "暂无成交记录" })
      .closest('[data-slot="empty"]');
    expect(emptyTradeRecordState).toBeTruthy();
    expect(
      within(emptyTradeRecordState as HTMLElement).getByText(
        "暂无成交记录。先确认订单执行结果，成交后再补充交易复盘并进入绩效归因。",
      ),
    ).toBeTruthy();
    const tradeRecordActions = within(emptyTradeRecordState as HTMLElement).getByRole("group", {
      name: "成交记录恢复路径",
    });
    expect(
      within(tradeRecordActions)
        .getByRole("link", { name: "查看订单执行" })
        .getAttribute("href"),
    ).toBe("/trading/execution");
    expect(
      within(tradeRecordActions)
        .getByRole("link", { name: "查看绩效分析" })
        .getAttribute("href"),
    ).toBe("/reviews/performance");
    expect(screen.getByRole("heading", { name: "暂无交易事件记录" })).toBeTruthy();
    const emptyTradeTimelineState = screen
      .getByRole("heading", { name: "暂无交易事件记录" })
      .closest('[data-slot="empty"]');
    expect(emptyTradeTimelineState).toBeTruthy();
    expect(
      within(emptyTradeTimelineState as HTMLElement).getByText(
        "暂无交易事件记录。先检查交易计划和订单执行链路，形成事件后再用于复盘追踪。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyTradeTimelineState as HTMLElement)
        .getByRole("link", { name: "查看交易计划" })
        .getAttribute("href"),
    ).toBe(
      "/trading/plans",
    );
    expect(
      within(emptyTradeTimelineState as HTMLElement)
        .getByRole("link", { name: "查看订单执行" })
        .getAttribute("href"),
    ).toBe(
      "/trading/execution",
    );
  });

  it("风控与安全页面统一为检查记录、数据影响和安全状态", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      summary: {
        ...overview.summary,
        open_data_quality_issue_count: 1,
      },
      data_quality_issues: [
        {
          id: "quality-1",
          dataset: "daily_bar",
          market: "CN",
          symbol: "600000.SS",
          issue_type: "STALE_DATA",
          severity: "warning",
          status: "OPEN",
          description: "日 K 数据滞后。",
          created_at: "2026-05-17T09:20:00Z",
          resolved_at: null,
        },
      ],
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="risk" />);

    await waitFor(() => {
      expect(screen.getByText("风控与安全")).toBeTruthy();
    });

    expect(screen.getByText("风控指标摘要")).toBeTruthy();
    expect(screen.getByText("交易前检查记录")).toBeTruthy();
    expect(screen.getByText("现金可用性检查")).toBeTruthy();
    expect(screen.getByText("单笔交易接近现金使用阈值。")).toBeTruthy();
    expect(screen.getByText("可用现金")).toBeTruthy();
    expect(screen.getByText("预计需要现金")).toBeTruthy();
    expect(screen.getByText("88,000.00")).toBeTruthy();
    expect(screen.getByText("12,000.00")).toBeTruthy();
    expect(screen.queryByText("88000.00")).toBeNull();
    expect(screen.getByText("数据质量影响")).toBeTruthy();
    expect(screen.getByText("数据滞后")).toBeTruthy();
    expect(screen.getByText("待处理 · 发现时间 2026/5/17 17:20:00")).toBeTruthy();
    expect(screen.getByRole("link", { name: "修复这个数据集" }).getAttribute("href")).toBe(
      "/data/items?dataset=daily_bar",
    );
    expect(screen.getByText("安全开关状态")).toBeTruthy();
    expect(screen.getByText("测试组合紧急停止。")).toBeTruthy();
    expect(screen.getByText("组合 · 全部券商 / 全部环境")).toBeTruthy();
    expect(screen.queryByText("warning")).toBeNull();
    expect(screen.queryByText("STALE_DATA")).toBeNull();
    expect(screen.queryByText("OPEN")).toBeNull();
    expect(screen.queryByText("portfolio · * / *")).toBeNull();
    expect(screen.queryByText("Paper Sandbox")).toBeNull();
  });

  it("交易前检查记录缺少证据时给出补齐依据的恢复入口", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      risk_checks: overview.risk_checks.map((check) => ({ ...check, evidence: {} })),
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="risk" />);

    await waitFor(() => {
      expect(screen.getByText("暂无风控证据")).toBeTruthy();
    });

    const emptyEvidenceState = screen.getByText("暂无风控证据").closest('[data-slot="empty"]');
    expect(emptyEvidenceState).toBeTruthy();
    expect(within(emptyEvidenceState as HTMLElement).getByText("暂无检查证据")).toBeTruthy();

    const evidenceActions = within(emptyEvidenceState as HTMLElement).getByRole("group", {
      name: "风控证据恢复路径",
    });
    expect(
      within(evidenceActions).getByRole("link", { name: "查看交易计划" }).getAttribute("href"),
    ).toBe("/trading/plans");
    expect(
      within(evidenceActions).getByRole("link", { name: "查看同步任务" }).getAttribute("href"),
    ).toBe("/data/runs");
  });

  it("风控与安全页面没有记录时给出下一步处理建议", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...overview,
      risk_checks: [],
      risk_summary: { PASS: 0, WARN: 0, BLOCK: 0 },
      data_quality_issues: [],
      summary: {
        ...overview.summary,
        emergency_stop_active: false,
        open_data_quality_issue_count: 0,
      },
      broker_status: {
        ...overview.broker_status,
        emergency_stop_active: false,
        safety_switches: [],
      },
    });

    renderWithNotifications(<TradingCenter accessToken="access-token" workspace="risk" />);

    await waitFor(() => {
      expect(screen.getByText("暂无交易前检查")).toBeTruthy();
    });

    const riskCheckState = screen.getByText("暂无交易前检查").closest('[data-slot="empty"]');
    expect(riskCheckState).toBeTruthy();
    expect(
      screen.getByText(
        "暂无交易前检查。先回到待审核交易计划运行预检查，确认通过、警告或阻断原因后再决定是否批准。",
      ),
    ).toBeTruthy();
    expect(screen.getByText("暂无交易数据质量问题")).toBeTruthy();
    const dataQualityState = screen.getByText("暂无交易数据质量问题").closest('[data-slot="empty"]');
    expect(dataQualityState).toBeTruthy();
    expect(
      screen.getByText(
        "暂无交易数据质量问题。继续核对行情、持仓和成交同步任务，避免用过期数据批准交易计划。",
      ),
    ).toBeTruthy();
    expect(screen.getByText("暂无安全开关")).toBeTruthy();
    const safetySwitchState = screen.getByText("暂无安全开关").closest('[data-slot="empty"]');
    expect(safetySwitchState).toBeTruthy();
    expect(
      screen.getByText(
        "暂无安全开关记录。实盘前仍需确认交易接入、紧急停止和风控检查结果，不能把空记录视为自动放行。",
      ),
    ).toBeTruthy();

    const riskCheckActions = within(riskCheckState as HTMLElement);
    expect(riskCheckActions.getByRole("link", { name: "查看交易计划" }).getAttribute("href")).toBe(
      "/trading/plans",
    );
    expect(riskCheckActions.getByRole("link", { name: "配置交易接入" }).getAttribute("href")).toBe(
      "/settings/trading-access",
    );

    const dataQualityActions = within(dataQualityState as HTMLElement);
    expect(dataQualityActions.getByRole("link", { name: "检查数据源" }).getAttribute("href")).toBe(
      "/data/sources",
    );
    expect(dataQualityActions.getByRole("link", { name: "查看同步任务" }).getAttribute("href")).toBe(
      "/data/runs",
    );

    const safetySwitchActions = within(safetySwitchState as HTMLElement);
    expect(safetySwitchActions.getByRole("link", { name: "配置交易接入" }).getAttribute("href")).toBe(
      "/settings/trading-access",
    );
    expect(safetySwitchActions.getByRole("link", { name: "查看订单执行" }).getAttribute("href")).toBe(
      "/trading/execution",
    );
    expect(screen.queryByText("暂无数据")).toBeNull();
  });

  it.each(["overview", "positions", "plans", "execution", "records", "risk"] as const)(
    "%s 页面把标题、上下文控件和内容统一收纳在同一张页面卡片中",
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

  it("交易页面区块标题使用统一层级和字号", async () => {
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
