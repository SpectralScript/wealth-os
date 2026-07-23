import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  applyBrokerStatementImport: vi.fn(),
  approveBrokerLiveAdmission: vi.fn(),
  createBrokerStatementImport: vi.fn(),
  createFutuOpenDCashDividendImport: vi.fn(),
  createIbkrFlexCorporateActionImport: vi.fn(),
  createFxRate: vi.fn(),
  createPortfolioAccount: vi.fn(),
  createPortfolioSetup: vi.fn(),
  fetchBrokerCredentials: vi.fn(),
  fetchCorporateActionEntitlements: vi.fn(),
  fetchBrokerStatementImport: vi.fn(),
  fetchBrokerStatementImports: vi.fn(),
  fetchBrokerStatementTemplate: vi.fn(),
  fetchBrokerLiveAdmissions: vi.fn(),
  fetchBrokerShadowReadiness: vi.fn(),
  fetchFxRates: vi.fn(),
  fetchSettingsOverview: vi.fn(),
  fetchStrategies: vi.fn(),
  previewFutuOpenDCashFlow: vi.fn(),
  rewrapBrokerCredentials: vi.fn(),
  rejectBrokerStatementImport: vi.fn(),
  revokeBrokerCredential: vi.fn(),
  revokeBrokerLiveAdmission: vi.fn(),
  revokeSession: vi.fn(),
  saveBrokerCredential: vi.fn(),
  syncFxRates: vi.fn(),
}));

const sessionMocks = vi.hoisted(() => ({
  currentRefreshTokenHint: "abcd1234",
  signOut: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
  }),
}));

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    accessToken: "access-token",
    currentRefreshTokenHint: sessionMocks.currentRefreshTokenHint,
    signOut: sessionMocks.signOut,
    user: {
      id: "user-1",
      email: "settings@example.com",
      display_name: "设置管理员",
      is_active: true,
      roles: ["admin"],
      role_names: ["管理员"],
    },
  }),
}));

vi.mock("@/lib/api/auth", () => apiMocks);
vi.mock("@/lib/api/broker", () => apiMocks);
vi.mock("@/lib/api/broker-statements", () => apiMocks);
vi.mock("@/lib/api/corporate-actions", () => apiMocks);
vi.mock("@/lib/api/market-data", () => apiMocks);
vi.mock("@/lib/api/portfolio", () => apiMocks);
vi.mock("@/lib/api/research", () => apiMocks);
vi.mock("@/lib/api/settings", () => apiMocks);

import { NotificationProvider } from "@/components/ui/notification";

import { SettingsCenter } from "./settings-center";

function renderWithNotifications(ui: Parameters<typeof render>[0]) {
  return render(ui, { wrapper: NotificationProvider });
}

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
  });
}

const settingsOverview = {
  user: {
    id: "user-1",
    email: "settings@example.com",
    display_name: "设置管理员",
    is_active: true,
    roles: ["admin"],
    role_names: ["管理员"],
  },
  summary: {
    active_account_count: 1,
    broker_connection_count: 1,
    active_session_count: 1,
    system_issue_count: 1,
    emergency_stop_active: false,
    live_trading_enabled: false,
  },
  accounts: [
    {
      id: "account-1",
      portfolio_id: "portfolio-1",
      portfolio_name: "稳健组合",
      name: "A 股现金账户",
      account_type: "cash",
      currency: "CNY",
      cash_balance: "120000.0000",
      available_cash: "80000.0000",
      created_at: "2026-05-18T08:00:00Z",
      updated_at: "2026-05-18T08:00:00Z",
    },
  ],
  broker_status: {
    live_trading_enabled: false,
    emergency_stop_active: false,
    connections: [
      {
        id: "broker-1",
        broker_type: "paper",
        environment: "sandbox",
        display_name: "Paper Sandbox",
        status: "connected",
        capabilities: { place_order: true },
        last_synced_at: "2026-05-18T08:30:00Z",
        created_at: "2026-05-18T08:00:00Z",
        updated_at: "2026-05-18T08:30:00Z",
      },
    ],
    safety_switches: [],
  },
  sessions: [
    {
      id: "session-1",
      refresh_token_hint: "abcd1234",
      user_agent: "SettingsBrowser/1.0",
      ip_address: "127.0.0.1",
      created_at: "2026-05-18T08:00:00Z",
      last_used_at: "2026-05-18T08:20:00Z",
      expires_at: "2099-05-18T08:00:00Z",
      revoked_at: null,
    },
  ],
  system_status: {
    service: "WealthQuant API",
    version: "0.13.0",
    environment: "development",
    checked_at: "2026-05-18T08:30:00Z",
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
    strategy_health_alerting: {
      status: "unknown",
      status_text: "未启用",
      message: "尚未启用连续策略健康失败的签名 webhook 告警。",
    },
  },
};

describe("SettingsCenter", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.createPortfolioSetup.mockResolvedValue({
      account: { id: "account-new", name: "模拟现金账户" },
      portfolio: { id: "portfolio-new", name: "我的投资组合" },
    });
    apiMocks.createPortfolioAccount.mockResolvedValue({
      id: "account-usd",
      name: "美元模拟账户",
      currency: "USD",
    });
    apiMocks.createFxRate.mockResolvedValue({
      id: "fx-new",
      base_currency: "USD",
      quote_currency: "CNY",
      rate_date: "2026-07-19",
      rate: "7.1200000000",
    });
    apiMocks.syncFxRates.mockResolvedValue({
      job: {
        id: "data-job-fx-1",
        job_code: "fred-h10-fx-20260719120000",
        provider_code: "fred_h10",
        dataset: "global_fx_rates",
        market: "FX",
        symbols: ["USD/CNY", "USD/HKD", "HKD/CNY"],
        job_type: "sync_fx_rates",
        status: "completed",
        started_at: "2026-07-19T12:00:00+08:00",
        finished_at: "2026-07-19T12:00:01+08:00",
        records_fetched: 1500,
        records_inserted: 1490,
        records_updated: 0,
        records_failed: 0,
        error_message: null,
        params: {},
        lineage: {},
        created_at: "2026-07-19T12:00:00+08:00",
      },
      records_fetched: 1500,
      records_inserted: 1490,
      records_reused: 10,
      quality_issue_count: 0,
    });
    apiMocks.fetchFxRates.mockResolvedValue([
      {
        id: "fx-2",
        provider_id: "provider-fx",
        base_currency: "USD",
        quote_currency: "CNY",
        rate_date: "2026-07-19",
        rate: "7.1200000000",
        source_reference: "中国外汇交易中心公开收盘价",
        source_hash: "b".repeat(64),
        known_at: "2026-07-19T16:00:00+08:00",
        ingested_at: "2026-07-19T16:01:00+08:00",
        created_at: "2026-07-19T16:01:00+08:00",
        provider: {
          id: "provider-fx",
          code: "manual_fx",
          name: "人工录入 FX 汇率",
          provider_type: "manual",
          is_active: true,
        },
      },
      {
        id: "fx-1",
        provider_id: "provider-fx",
        base_currency: "USD",
        quote_currency: "CNY",
        rate_date: "2026-07-18",
        rate: "7.1000000000",
        source_reference: "中国外汇交易中心公开收盘价",
        source_hash: "a".repeat(64),
        known_at: "2026-07-18T16:00:00+08:00",
        ingested_at: "2026-07-18T16:01:00+08:00",
        created_at: "2026-07-18T16:01:00+08:00",
        provider: {
          id: "provider-fx",
          code: "manual_fx",
          name: "人工录入 FX 汇率",
          provider_type: "manual",
          is_active: true,
        },
      },
    ]);
    apiMocks.fetchSettingsOverview.mockResolvedValue(settingsOverview);
    apiMocks.fetchBrokerCredentials.mockResolvedValue([]);
    apiMocks.fetchCorporateActionEntitlements.mockResolvedValue([]);
    apiMocks.fetchBrokerStatementImports.mockResolvedValue([]);
    apiMocks.fetchBrokerStatementTemplate.mockResolvedValue({
      source_format: "wealthquant-broker-history-csv-v1",
      file_name: "wealthquant-broker-history-template.csv",
      csv_content: "record_type,record_date,currency\n",
      instructions: [],
    });
    apiMocks.fetchBrokerLiveAdmissions.mockResolvedValue([]);
    apiMocks.fetchBrokerShadowReadiness.mockResolvedValue({
      binding_id: "binding-1",
      market: "US",
      minimum_shadow_days: 20,
      passed_shadow_days: 20,
      expected_trade_dates: [],
      passed_trade_dates: [],
      missing_trade_dates: [],
      failed_trade_dates: [],
      partial_trade_dates: [],
      latest_observed_on: "2026-07-17",
      ready: true,
      blockers: [],
    });
    apiMocks.fetchStrategies.mockResolvedValue([
      {
        id: "strategy-1",
        code: "quality-momentum",
        name: "质量动量",
        description: "用于有限实盘验证的已冻结策略。",
        is_active: true,
        created_at: "2026-06-01T00:00:00Z",
        current_version: {
          id: "strategy-version-1",
          strategy_id: "strategy-1",
          version: "1.0.0",
          parameters: {},
          description: null,
          language: "python",
          source_code: null,
          runtime: "python",
          data_items: ["us_daily_bars"],
          is_active: true,
          lifecycle_status: "active",
          lifecycle_version: 0,
          lifecycle_reason: null,
          lifecycle_updated_at: null,
          health_status: "healthy",
          health_policy_version: "personal-strategy-health-v1",
          health_findings: [],
          health_checked_at: "2026-06-02T00:00:00Z",
          promotion_status: "promoted",
          promotion_id: "promotion-1",
          exploration_research_run_id: "exploration-run-1",
          validation_research_run_id: "validation-run-1",
          promotion_policy_version:
            "personal-medium-low-frequency-validation-v2",
          promoted_at: "2026-06-02T00:00:00Z",
          created_at: "2026-06-01T00:00:00Z",
        },
      },
    ]);
    apiMocks.rewrapBrokerCredentials.mockResolvedValue({
      rewrapped_count: 0,
      key_version: "2026-07",
    });
    apiMocks.revokeBrokerCredential.mockResolvedValue(undefined);
    apiMocks.saveBrokerCredential.mockResolvedValue({
      id: "credential-1",
      connection_id: "broker-1",
      key_name: "api_secret",
      secret_hint: "••••7890",
      status: "active",
      encryption_version: "envelope-aes256-gcm-v1",
      key_version: "2026-07",
      secret_version: 1,
      rotated_at: null,
      rewrapped_at: null,
      last_used_at: null,
      created_at: "2026-07-18T09:00:00Z",
      updated_at: "2026-07-18T09:00:00Z",
    });
  });

  it("默认展示设置概览并聚合账户安全、交易接入和系统运行状态", async () => {
    renderWithNotifications(<SettingsCenter accessToken="access-token" workspace="overview" />);

    await waitFor(() => {
      expect(apiMocks.fetchSettingsOverview).toHaveBeenCalledWith("access-token");
    });

    expect(screen.getByRole("heading", { name: "设置概览" })).toBeTruthy();
    expect(screen.getByText("设置管理员")).toBeTruthy();
    expect(screen.getByText("A 股现金账户")).toBeTruthy();
    expect(screen.getByText("Paper Sandbox")).toBeTruthy();
    expect(screen.getByText("已连接 · 模拟券商 · 沙箱")).toBeTruthy();
    expect(screen.queryByText("已连接 · paper · sandbox")).toBeNull();
    expect(screen.getByText("1 个活跃会话")).toBeTruthy();
    expect(screen.getAllByText("1 个运行事项").length).toBeGreaterThan(0);
  });

  it("设置概览展示安全动作并指向对应处理入口", async () => {
    renderWithNotifications(<SettingsCenter accessToken="access-token" workspace="overview" />);

    expect(await screen.findByRole("heading", { name: "安全动作" })).toBeTruthy();
    const action = screen.getByText("系统运行事项需要确认").closest("a");

    expect(action?.getAttribute("href")).toBe("/settings/system");
    expect(
      screen.getByText(
        "1 个运行组件存在待处理状态，先检查数据保存、备份保护、服务可用性和策略健康告警。",
      ),
    ).toBeTruthy();
  });

  it("设置概览缺少账本账户时提示先核对账户边界", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      accounts: [],
      summary: {
        ...settingsOverview.summary,
        active_account_count: 0,
        system_issue_count: 0,
      },
    });

    renderWithNotifications(<SettingsCenter accessToken="access-token" workspace="overview" />);

    expect(await screen.findByRole("heading", { name: "安全动作" })).toBeTruthy();
    const action = screen.getByRole("link", { name: /尚未建立账本账户/ });

    expect(action.getAttribute("href")).toBe("/settings/trading-access");
    expect(
      screen.getByText("缺少可用于下单前核对现金、持仓和账户边界的账本账户，先补齐账户与持仓证据。"),
    ).toBeTruthy();
  });

  it("系统设置页面用中文展示运行环境", async () => {
    renderWithNotifications(<SettingsCenter accessToken="access-token" workspace="system" />);

    expect(await screen.findByRole("heading", { name: "系统运行" })).toBeTruthy();
    expect(screen.getByText("开发环境")).toBeTruthy();
    expect(screen.getByText("策略健康告警")).toBeTruthy();
    expect(screen.getByText("未启用")).toBeTruthy();
    expect(screen.queryByText("development")).toBeNull();
  });

  it("交易接入页面合并展示账本账户、券商连接和交易保护", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      broker_status: {
        ...settingsOverview.broker_status,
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
            activated_at: "2026-05-18T08:35:00Z",
            deactivated_at: null,
            created_at: "2026-05-18T08:35:00Z",
            updated_at: "2026-05-18T08:35:00Z",
          },
        ],
      },
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    expect(await screen.findByRole("heading", { name: "交易接入" })).toBeTruthy();
    await waitFor(() => {
      expect(screen.getByText("稳健组合")).toBeTruthy();
    });
    expect(screen.getByText("120,000.00")).toBeTruthy();
    expect(screen.getByText("80,000.00")).toBeTruthy();
    expect(screen.queryByText("120000.0000")).toBeNull();
    expect(screen.queryByText("80000.0000")).toBeNull();
    expect(screen.getByText("券商连接")).toBeTruthy();
    expect(screen.getByText("模拟券商 · 沙箱")).toBeTruthy();
    expect(screen.getByText("交易保护")).toBeTruthy();
    expect(screen.getByText("组合 · 紧急停止")).toBeTruthy();
    expect(screen.getByText("全部券商 · 全部环境")).toBeTruthy();
    expect(screen.queryByText("paper · 沙箱")).toBeNull();
    expect(screen.queryByText("* · *")).toBeNull();
  });

  it("交易接入页面可录入正式 FX 并新增外币账本账户", async () => {
    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    expect((await screen.findAllByText("USD/CNY")).length).toBe(2);
    fireEvent.click(screen.getByRole("button", { name: "录入正式汇率" }));
    fireEvent.change(screen.getByLabelText("汇率"), {
      target: { value: "7.13" },
    });
    fireEvent.change(screen.getByLabelText("来源说明"), {
      target: { value: "中国外汇交易中心公开收盘价" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存不可变版本" }));

    await waitFor(() => {
      expect(apiMocks.createFxRate).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          provider_code: "manual_fx",
          base_currency: "USD",
          quote_currency: "CNY",
          rate: "7.13",
          source_reference: "中国外汇交易中心公开收盘价",
        }),
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "新增币种账户" }));
    fireEvent.change(screen.getByLabelText("账户名称"), {
      target: { value: "美元长期账户" },
    });
    fireEvent.change(screen.getByLabelText("初始资金"), {
      target: { value: "5000" },
    });
    fireEvent.click(screen.getByRole("button", { name: "确认创建账户" }));

    await waitFor(() => {
      expect(apiMocks.createPortfolioAccount).toHaveBeenCalledWith(
        "access-token",
        "portfolio-1",
        {
          name: "美元长期账户",
          currency: "USD",
          initial_cash: "5000",
        },
      );
    });
  });

  it("交易接入页面可核对并应用历史券商账单", async () => {
    const statementImport = {
      id: "statement-import-1",
      user_id: "user-1",
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      broker_type: "ibkr",
      environment: "historical_import",
      external_account_id: "U1234567",
      source_format: "wealthquant-broker-history-csv-v1",
      source_file_name: "2025-历史账单.csv",
      source_sha256: "a".repeat(64),
      idempotency_key: "broker-history-test-001",
      status: "review",
      review_version: 0,
      period_start: "2025-01-02",
      period_end: "2025-01-03",
      currency: "CNY",
      row_count: 3,
      snapshot_count: 2,
      trade_count: 1,
      cash_flow_count: 0,
      summary: {
        current_account_mutation: false,
        strategy_attribution: "unassigned_import",
      },
      findings: [],
      applied_snapshot_ids: [],
      decision_reason: null,
      decided_at: null,
      created_at: "2026-07-19T10:00:00+08:00",
      updated_at: "2026-07-19T10:00:00+08:00",
    };
    apiMocks.fetchBrokerStatementImports.mockResolvedValue([statementImport]);
    apiMocks.fetchBrokerStatementImport.mockResolvedValue({
      ...statementImport,
      entries: [
        {
          id: "statement-entry-1",
          row_number: 2,
          record_type: "balance",
          record_date: "2025-01-02",
          source_row_hash: "b".repeat(64),
          raw_data: { cash_balance: "10000" },
          normalized_data: { cash_balance: "10000.0000" },
          findings: [],
          materialized_order_plan_id: null,
          materialized_order_id: null,
          materialized_trade_id: null,
          materialized_cash_movement_id: null,
          created_at: "2026-07-19T10:00:00+08:00",
        },
      ],
    });
    apiMocks.applyBrokerStatementImport.mockResolvedValue({
      ...statementImport,
      status: "applied",
      review_version: 1,
      applied_snapshot_ids: ["ledger-1", "ledger-2"],
      decision_reason: "已与券商原始日结单逐项核对并确认守恒。",
      decided_at: "2026-07-19T10:10:00+08:00",
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    expect((await screen.findAllByText("2025-历史账单.csv")).length).toBe(2);
    fireEvent.click(screen.getAllByRole("button", { name: "查看证据" })[0]);
    expect(await screen.findByText("逐日守恒校验通过")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("审查理由"), {
      target: { value: "已与券商原始日结单逐项核对并确认守恒。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "应用到历史账本" }));

    await waitFor(() => {
      expect(apiMocks.applyBrokerStatementImport).toHaveBeenCalledWith(
        "access-token",
        "statement-import-1",
        {
          expected_review_version: 0,
          reason: "已与券商原始日结单逐项核对并确认守恒。",
        },
      );
    });
    expect(await screen.findByText("已记录的审查结论")).toBeTruthy();
    expect(
      screen.getByText("已与券商原始日结单逐项核对并确认守恒。"),
    ).toBeTruthy();
  });

  it("交易接入页面可直接解析 IBKR Flex XML 公司行动", async () => {
    const flexContent =
      '<FlexQueryResponse><FlexStatements count="1"></FlexStatements></FlexQueryResponse>';
    apiMocks.createIbkrFlexCorporateActionImport.mockResolvedValue({
      id: "statement-import-ibkr-flex-1",
      user_id: "user-1",
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      broker_type: "ibkr",
      environment: "historical_import",
      external_account_id: "U1234567",
      source_format: "ibkr-flex-corporate-actions-v1",
      source_file_name: "手工粘贴 IBKR Flex.xml",
      source_sha256: "c".repeat(64),
      idempotency_key: "ibkr-flex-test",
      status: "review",
      review_version: 0,
      period_start: "2026-06-15",
      period_end: "2026-06-15",
      currency: "USD",
      row_count: 1,
      snapshot_count: 0,
      trade_count: 0,
      cash_flow_count: 0,
      corporate_action_count: 1,
      summary: {
        current_account_mutation: false,
        source_adapter: {
          adapter_version: "ibkr-flex-corporate-actions-v1",
          content_format: "xml",
        },
      },
      findings: [],
      applied_snapshot_ids: [],
      decision_reason: null,
      decided_at: null,
      created_at: "2026-07-20T10:00:00+08:00",
      updated_at: "2026-07-20T10:00:00+08:00",
      entries: [],
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    fireEvent.click(
      await screen.findByRole("button", { name: "导入券商账单" }),
    );
    openSelect("导入格式");
    fireEvent.click(screen.getByRole("option", { name: "IBKR Flex 原生 XML" }));
    fireEvent.change(screen.getByLabelText("券商账户号"), {
      target: { value: "U1234567" },
    });
    fireEvent.change(screen.getByLabelText("或直接粘贴账单内容"), {
      target: { value: flexContent },
    });
    fireEvent.click(screen.getByRole("button", { name: "校验并生成预览" }));

    await waitFor(() => {
      expect(apiMocks.createIbkrFlexCorporateActionImport).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          portfolio_id: "portfolio-1",
          account_id: "account-1",
          market: "US",
          environment: "historical_import",
          external_account_id: "U1234567",
          entitlement_id: null,
          content_format: "xml",
          source_file_name: "手工粘贴 IBKR Flex.xml",
          content: flexContent,
          idempotency_key: expect.stringMatching(/^ibkr-flex-/),
        }),
      );
    });
    expect(
      await screen.findByText(
        "账单校验通过，请核对日期、金额、股份和原始行后再应用。",
      ),
    ).toBeTruthy();
    expect(await screen.findByText("公司行动结算校验通过")).toBeTruthy();
  });

  it("交易接入页面先预览富途 OpenD 流水再显式标记股息和预扣税", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      accounts: [
        {
          ...settingsOverview.accounts[0],
          name: "富途美元账户",
          currency: "USD",
        },
      ],
    });
    apiMocks.fetchCorporateActionEntitlements.mockResolvedValue([
      {
        id: "entitlement-futu-1",
        portfolio_id: "portfolio-1",
        account_id: "account-1",
        corporate_action_id: "corporate-action-1",
        instrument_id: "instrument-aapl",
        provider_code: "fixture",
        source_event_id: "AAPL-dividend",
        source_hash: "d".repeat(64),
        action_type: "cash_dividend",
        record_date: "2026-06-13",
        ex_date: "2026-06-14",
        payable_date: "2026-06-15",
        share_delivery_date: "2026-06-15",
        currency: "USD",
        execution_mode: "broker_expected",
        status: "awaiting_broker",
        quantity_basis: "100.0000",
        gross_cash_amount: "100.0000",
        estimated_tax_amount: "20.0000",
        net_cash_amount: "80.0000",
        share_quantity: "0.0000",
        price_adjustment_policy: "raw-corporate-action-ledger-v1",
        input_hash: "e".repeat(64),
        terms: {},
        evidence: {},
        accrued_at: null,
        settled_at: null,
        created_at: "2026-06-14T08:00:00+08:00",
        updated_at: "2026-06-14T08:00:00+08:00",
        events: [],
        broker_settlements: [],
      },
    ]);
    const futuContent =
      "cashflow_id,clearing_date,settlement_date,currency,cashflow_type," +
      "cashflow_direction,cashflow_amount,cashflow_remark\n" +
      "910001,2026-06-15,2026-06-15,USD,Dividend,IN,100.00,Cash Dividend\n" +
      "910002,2026-06-15,2026-06-15,USD,Withholding Tax,OUT,-20.00,Tax\n";
    apiMocks.previewFutuOpenDCashFlow.mockResolvedValue({
      adapter_version: "futu-opend-cash-flow-v1",
      source_sha256: "f".repeat(64),
      source_row_count: 2,
      rows: [
        {
          row_number: 2,
          cashflow_id: "910001",
          clearing_date: "2026-06-15",
          settlement_date: "2026-06-15",
          currency: "USD",
          cashflow_type: "Dividend",
          cashflow_direction: "IN",
          cashflow_amount: "100.00",
          cashflow_remark: "Cash Dividend",
        },
        {
          row_number: 3,
          cashflow_id: "910002",
          clearing_date: "2026-06-15",
          settlement_date: "2026-06-15",
          currency: "USD",
          cashflow_type: "Withholding Tax",
          cashflow_direction: "OUT",
          cashflow_amount: "-20.00",
          cashflow_remark: "Tax",
        },
      ],
    });
    apiMocks.createFutuOpenDCashDividendImport.mockResolvedValue({
      id: "statement-import-futu-1",
      user_id: "user-1",
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      broker_type: "futu",
      environment: "historical_import",
      external_account_id: "281756457888247915",
      source_format: "futu-opend-cash-flow-v1",
      source_file_name: "手工粘贴富途 OpenD 资金流水.csv",
      source_sha256: "f".repeat(64),
      idempotency_key: "futu-test",
      status: "review",
      review_version: 0,
      period_start: "2026-06-15",
      period_end: "2026-06-15",
      currency: "USD",
      row_count: 1,
      snapshot_count: 0,
      trade_count: 0,
      cash_flow_count: 0,
      corporate_action_count: 1,
      summary: {
        current_account_mutation: false,
        source_adapter: {
          adapter_version: "futu-opend-cash-flow-v1",
          content_format: "csv",
        },
      },
      findings: [],
      applied_snapshot_ids: [],
      decision_reason: null,
      decided_at: null,
      created_at: "2026-07-20T10:00:00+08:00",
      updated_at: "2026-07-20T10:00:00+08:00",
      entries: [],
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "导入券商账单" }),
    );
    openSelect("导入格式");
    fireEvent.click(
      screen.getByRole("option", { name: "富途 OpenD 资金流水 CSV" }),
    );
    await waitFor(() => {
      expect(apiMocks.fetchCorporateActionEntitlements).toHaveBeenCalled();
    });
    openSelect("待结算现金股息");
    fireEvent.click(
      screen.getByRole("option", {
        name: /2026-06-15 · 税前 100.0000 USD/,
      }),
    );
    fireEvent.change(screen.getByLabelText("券商账户号"), {
      target: { value: "281756457888247915" },
    });
    fireEvent.change(screen.getByLabelText("或直接粘贴账单内容"), {
      target: { value: futuContent },
    });
    fireEvent.click(screen.getByRole("button", { name: "读取原始资金流水" }));

    await waitFor(() => {
      expect(apiMocks.previewFutuOpenDCashFlow).toHaveBeenCalledWith(
        "access-token",
        { content: futuContent },
      );
    });
    const grossRow = (await screen.findByText(/#910001/)).closest("article");
    const taxRow = screen.getByText(/#910002/).closest("article");
    expect(grossRow).toBeTruthy();
    expect(taxRow).toBeTruthy();
    fireEvent.click(
      within(grossRow as HTMLElement).getByRole("radio", {
        name: "税前股息",
      }),
    );
    fireEvent.click(
      within(taxRow as HTMLElement).getByRole("radio", { name: "预扣税" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "校验并生成预览" }));

    await waitFor(() => {
      expect(apiMocks.createFutuOpenDCashDividendImport).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          portfolio_id: "portfolio-1",
          account_id: "account-1",
          external_account_id: "281756457888247915",
          entitlement_id: "entitlement-futu-1",
          content: futuContent,
          gross_cashflow_ids: ["910001"],
          tax_cashflow_ids: ["910002"],
          idempotency_key: expect.stringMatching(/^futu-opend-/),
        }),
      );
    });
    expect(await screen.findByText("公司行动结算校验通过")).toBeTruthy();
  });

  it("交易接入页面可一键同步官方 FX 历史并展示任务结果", async () => {
    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    expect(await screen.findByRole("button", { name: "同步官方历史" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "同步官方历史" }));

    expect(
      screen.getByRole("heading", { name: "同步 Federal Reserve H.10 汇率" }),
    ).toBeTruthy();
    expect(screen.getByText("USD/HKD")).toBeTruthy();
    expect(screen.getByText("HKD/CNY")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "开始同步" }));

    await waitFor(() => {
      expect(apiMocks.syncFxRates).toHaveBeenCalledWith("access-token", {
        start: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
        end: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
        pairs: ["USD/CNY", "USD/HKD", "HKD/CNY"],
      });
    });
    expect(await screen.findByText("最近一次官方同步已完成")).toBeTruthy();
    expect(
      screen.getByText(/新增 1490 条，复用 10 条，未发现新的数据质量问题/),
    ).toBeTruthy();
  });

  it("交易接入页面没有记录时提供配置和交易回路入口", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      accounts: [],
      broker_status: {
        ...settingsOverview.broker_status,
        connections: [],
        safety_switches: [],
      },
      summary: {
        ...settingsOverview.summary,
        active_account_count: 0,
        broker_connection_count: 0,
      },
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    expect(await screen.findByRole("heading", { name: "暂无账本账户" })).toBeTruthy();
    const emptyAccountState = screen
      .getByRole("heading", { name: "暂无账本账户" })
      .closest('[data-slot="empty"]');
    expect(emptyAccountState).toBeTruthy();
    expect(
      within(emptyAccountState as HTMLElement).getByText(
        "暂无账本账户。先创建模拟组合和现金账户，再进入持仓、计划、风控与复盘流程。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyAccountState as HTMLElement).getByRole("button", { name: "创建模拟账本" }),
    ).toBeTruthy();
    expect(
      within(emptyAccountState as HTMLElement)
        .getByRole("link", { name: "查看账户与持仓" })
        .getAttribute("href"),
    ).toBe("/trading/positions");
    expect(
      within(emptyAccountState as HTMLElement)
        .getByRole("link", { name: "查看交易计划" })
        .getAttribute("href"),
    ).toBe("/trading/plans");

    expect(screen.getByRole("heading", { name: "暂无券商连接" })).toBeTruthy();
    const emptyBrokerState = screen
      .getByRole("heading", { name: "暂无券商连接" })
      .closest('[data-slot="empty"]');
    expect(emptyBrokerState).toBeTruthy();
    expect(
      within(emptyBrokerState as HTMLElement).getByText(
        "暂无券商连接。先确认执行连接，再用风控与安全检查是否允许提交订单。",
      ),
    ).toBeTruthy();
    const brokerActions = within(emptyBrokerState as HTMLElement).getByRole("group", {
      name: "券商连接恢复路径",
    });
    expect(
      within(brokerActions)
        .getByRole("link", { name: "查看订单执行" })
        .getAttribute("href"),
    ).toBe("/trading/execution");
    expect(
      within(brokerActions)
        .getByRole("link", { name: "检查风控与安全" })
        .getAttribute("href"),
    ).toBe("/trading/risk");

    expect(screen.getByRole("heading", { name: "暂无交易保护记录" })).toBeTruthy();
    const emptyProtectionState = screen
      .getByRole("heading", { name: "暂无交易保护记录" })
      .closest('[data-slot="empty"]');
    expect(emptyProtectionState).toBeTruthy();
    expect(
      within(emptyProtectionState as HTMLElement).getByText(
        "暂无交易保护记录。实盘前应确认安全开关和订单执行路径，避免缺少阻断证据。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyProtectionState as HTMLElement)
        .getByRole("link", { name: "查看风控与安全" })
        .getAttribute("href"),
    ).toBe("/trading/risk");
    expect(
      within(emptyProtectionState as HTMLElement)
        .getByRole("link", { name: "查看订单执行" })
        .getAttribute("href"),
    ).toBe("/trading/execution");
    expect(screen.queryByText("暂无数据")).toBeNull();
  });

  it("交易接入页面安全保存、轮换和清空券商凭证输入", async () => {
    const credential = {
      id: "credential-1",
      connection_id: "broker-1",
      key_name: "api_secret",
      secret_hint: "••••7890",
      status: "active",
      encryption_version: "envelope-aes256-gcm-v1",
      key_version: "2026-07",
      secret_version: 1,
      rotated_at: null,
      rewrapped_at: null,
      last_used_at: null,
      created_at: "2026-07-18T09:00:00Z",
      updated_at: "2026-07-18T09:00:00Z",
    };
    apiMocks.fetchBrokerCredentials
      .mockResolvedValueOnce([])
      .mockResolvedValue([credential]);

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    fireEvent.click(await screen.findByRole("button", { name: "管理凭证" }));
    await waitFor(() => {
      expect(apiMocks.fetchBrokerCredentials).toHaveBeenCalledWith(
        "access-token",
        "broker-1",
      );
    });
    expect(screen.getByText("该连接尚未保存凭证。接入实盘前应按 connector 要求补齐最小权限凭证。")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("凭证名称"), {
      target: { value: "api_secret" },
    });
    const secretInput = screen.getByLabelText("新凭证值") as HTMLInputElement;
    fireEvent.change(secretInput, {
      target: { value: "not-visible-after-submit-7890" },
    });
    fireEvent.click(screen.getByRole("button", { name: "加密保存" }));

    await waitFor(() => {
      expect(apiMocks.saveBrokerCredential).toHaveBeenCalledWith(
        "access-token",
        "broker-1",
        {
          key_name: "api_secret",
          secret_value: "not-visible-after-submit-7890",
        },
      );
    });
    await waitFor(() => {
      expect(secretInput.value).toBe("");
    });
    expect(await screen.findByText("••••7890")).toBeTruthy();
    expect(screen.queryByText("not-visible-after-submit-7890")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "轮换" }));
    expect((screen.getByLabelText("凭证名称") as HTMLInputElement).value).toBe(
      "api_secret",
    );
  });

  it("券商凭证主密钥切换和吊销都需要显式动作", async () => {
    const credential = {
      id: "credential-1",
      connection_id: "broker-1",
      key_name: "api_secret",
      secret_hint: "••••7890",
      status: "active",
      encryption_version: "envelope-aes256-gcm-v1",
      key_version: "previous",
      secret_version: 1,
      rotated_at: null,
      rewrapped_at: null,
      last_used_at: null,
      created_at: "2026-07-18T09:00:00Z",
      updated_at: "2026-07-18T09:00:00Z",
    };
    apiMocks.fetchBrokerCredentials.mockResolvedValue([credential]);

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    fireEvent.click(await screen.findByRole("button", { name: "管理凭证" }));
    expect(await screen.findByText("••••7890")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "应用当前主密钥" }));
    await waitFor(() => {
      expect(apiMocks.rewrapBrokerCredentials).toHaveBeenCalledWith(
        "access-token",
        "broker-1",
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "吊销" }));
    expect(
      screen.getByText("吊销会立即清除本地密文，且无法恢复；继续前请确认 connector 已停用旧凭证。"),
    ).toBeTruthy();
    expect(apiMocks.revokeBrokerCredential).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "确认吊销" }));
    await waitFor(() => {
      expect(apiMocks.revokeBrokerCredential).toHaveBeenCalledWith(
        "access-token",
        "broker-1",
        "credential-1",
      );
    });
  });

  it("production 连接只在影子证据完备后提交账户级 L2 准入", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      broker_status: {
        ...settingsOverview.broker_status,
        account_bindings: [
          {
            id: "binding-1",
            user_id: "user-1",
            connection_id: "broker-production-1",
            portfolio_id: "portfolio-1",
            account_id: "account-1",
            external_account_id: "U1234567",
            status: "active",
            reconciliation_interval_minutes: 1440,
            snapshot_max_age_minutes: 2160,
            snapshot_as_of: "2026-07-17T20:00:00Z",
            snapshot_received_at: "2026-07-17T20:00:02Z",
            last_reconciled_at: "2026-07-17T20:00:03Z",
            next_reconcile_at: "2026-07-18T20:00:03Z",
            last_reconciliation_run_id: "run-20",
            last_error: null,
            created_at: "2026-06-18T00:00:00Z",
            updated_at: "2026-07-17T20:00:03Z",
          },
        ],
        connections: [
          {
            id: "broker-production-1",
            broker_type: "ibkr",
            environment: "production",
            display_name: "IBKR 只读影子连接",
            status: "connected",
            capabilities: {
              account_snapshot_pull: true,
              shadow_mode: true,
              submit_order: true,
            },
            last_synced_at: "2026-07-17T20:00:03Z",
            created_at: "2026-06-18T00:00:00Z",
            updated_at: "2026-07-17T20:00:03Z",
          },
        ],
      },
    });
    apiMocks.approveBrokerLiveAdmission.mockResolvedValue({
      id: "admission-1",
      binding_id: "binding-1",
      version: 1,
      status: "active",
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    fireEvent.click(await screen.findByRole("button", { name: "实盘准入" }));
    expect(await screen.findByText("20 / 20 日")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("质量动量 · 1.0.0"));
    fireEvent.change(screen.getByLabelText("标的白名单"), {
      target: { value: "aapl, spy" },
    });
    fireEvent.change(screen.getByLabelText("批准依据"), {
      target: { value: "已完成二十个正式交易日影子运行、对账和紧急停止演练。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "批准 L2 有限实盘" }));

    await waitFor(() => {
      expect(apiMocks.approveBrokerLiveAdmission).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          binding_id: "binding-1",
          automation_level: "L2",
          market: "US",
          allowed_symbols: ["AAPL", "SPY"],
          allowed_strategy_version_ids: ["strategy-version-1"],
          max_order_notional: "1000",
          max_daily_notional: "2000",
          minimum_shadow_days: 20,
        }),
      );
    });
    expect((screen.getByLabelText("标的白名单") as HTMLInputElement).value).toBe("");
    expect(
      (screen.getByLabelText("批准依据") as HTMLTextAreaElement).value,
    ).toBe("");
    expect(
      screen.getByLabelText("质量动量 · 1.0.0").getAttribute("data-state"),
    ).toBe("unchecked");
  });

  it("账户安全页面可以撤销非当前会话并刷新设置快照", async () => {
    apiMocks.fetchSettingsOverview
      .mockResolvedValueOnce({
        ...settingsOverview,
        sessions: [
          ...settingsOverview.sessions,
          {
            ...settingsOverview.sessions[0],
            id: "session-2",
            refresh_token_hint: "efgh5678",
            user_agent: "UnknownBrowser/1.0",
          },
        ],
      })
      .mockResolvedValue(settingsOverview);
    apiMocks.revokeSession.mockResolvedValue(undefined);

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="account-security" />,
    );

    fireEvent.click(await screen.findByRole("button", { name: "撤销" }));

    await waitFor(() => {
      expect(apiMocks.revokeSession).toHaveBeenCalledWith("access-token", "session-2");
    });
    expect(apiMocks.fetchSettingsOverview).toHaveBeenCalledTimes(2);
  });

  it("账户安全页面用统一证据列表展示会话设备和有效期", async () => {
    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="account-security" />,
    );

    expect(await screen.findByRole("heading", { name: "登录会话" })).toBeTruthy();

    const sessionFacts = screen.getByText("设备").closest("dl");
    expect(sessionFacts?.className).toContain("xl:grid-cols-5");
    expect(screen.getByText("过期时间").closest("dl")).toBe(sessionFacts);
  });

  it("账户安全页面没有登录会话时提供重新检查和安全入口", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      sessions: [],
      summary: {
        ...settingsOverview.summary,
        active_session_count: 0,
      },
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="account-security" />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无登录会话" })).toBeTruthy();
    });

    const emptySessionState = screen
      .getByRole("heading", { name: "暂无登录会话" })
      .closest('[data-slot="empty"]');
    expect(emptySessionState).toBeTruthy();
    expect(within(emptySessionState as HTMLElement).getByText("当前账号暂无登录会话。")).toBeTruthy();
    expect(
      within(emptySessionState as HTMLElement)
        .getByRole("link", { name: "查看账户安全" })
        .getAttribute("href"),
    ).toBe("/settings/account-security");

    fireEvent.click(
      within(emptySessionState as HTMLElement).getByRole("button", { name: "重新检查会话" }),
    );

    await waitFor(() => {
      expect(apiMocks.fetchSettingsOverview).toHaveBeenCalledTimes(2);
    });
    expect(screen.queryByText("暂无数据")).toBeNull();
  });
});
