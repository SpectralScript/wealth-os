import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  adoptPortfolioOptimization: vi.fn(),
  adjustRebalanceProposal: vi.fn(),
  approveFxConversionPlan: vi.fn(),
  approveRebalanceProposal: vi.fn(),
  batchApproveRebalanceProposals: vi.fn(),
  calculateRebalanceProposal: vi.fn(),
  confirmBrokerFxConversionSubmission: vi.fn(),
  convertRebalanceProposal: vi.fn(),
  createPortfolioOptimization: vi.fn(),
  createRebalanceFxConversionPlan: vi.fn(),
  createInvestmentPolicy: vi.fn(),
  createMultiStrategyTarget: vi.fn(),
  createRiskBudget: vi.fn(),
  createRiskSnapshot: vi.fn(),
  createTargetPortfolio: vi.fn(),
  fetchInvestmentPolicies: vi.fn(),
  fetchFactorModelReleases: vi.fn(),
  fetchFxConversionPlans: vi.fn(),
  fetchPortfolioOptimizations: vi.fn(),
  fetchRebalanceProposals: vi.fn(),
  fetchRiskBudgets: vi.fn(),
  fetchStrategies: vi.fn(),
  fetchTargetPortfolios: vi.fn(),
  executeFxConversionPlan: vi.fn(),
  rejectPortfolioOptimization: vi.fn(),
  rejectRebalanceProposal: vi.fn(),
  submitBrokerFxConversionPlan: vi.fn(),
}));

vi.mock("@/lib/api/fx-conversion", () => apiMocks);
vi.mock("@/lib/api/optimization", () => apiMocks);
vi.mock("@/lib/api/rebalance", () => apiMocks);
vi.mock("@/lib/api/research", () => apiMocks);
vi.mock("@/lib/api/risk", () => apiMocks);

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
import type { FxConversionPlanRead } from "@/types/fx-conversion";
import type { PortfolioOptimizationRunRead } from "@/types/optimization";
import type {
  RebalanceFxRequirementRead,
  RebalanceProposalRead,
  TargetPortfolioRead,
} from "@/types/rebalance";
import type { RiskSnapshotRead } from "@/types/risk";
import type { StrategyRead } from "@/types/strategy";
import type { TradingOverviewRead } from "@/types/trading";

import { TradingRebalancePanel } from "./trading-rebalance-panel";

const target: TargetPortfolioRead = {
  id: "target-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  investment_policy_id: "policy-1",
  risk_budget_id: "risk-budget-1",
  name: "核心目标组合",
  version: 1,
  as_of: "2026-07-18",
  status: "active",
  source_type: "manual",
  source_id: null,
  cash_target_weight: "0.10",
  rationale: "降低集中度。",
  input_snapshot: {},
  positions: [
    {
      id: "target-position-1",
      target_portfolio_id: "target-1",
      instrument_id: "instrument-1",
      market: "CN",
      symbol: "600000.SS",
      currency: "CNY",
      industry: "银行",
      industry_classification_scheme: "TUSHARE_INDUSTRY",
      industry_classification_record_id: "classification-1",
      industry_exposures: { 银行: "1.00000000" },
      industry_lookthrough: {
        method: "direct_classification",
        classification_record_id: "classification-1",
      },
      target_weight: "0.90",
      rationale: null,
      strategy_contributions: [],
      factor_exposures: [
        {
          id: "target-factor-1",
          target_position_id: "target-position-1",
          factor_exposure_record_id: "factor-record-1",
          factor_code: "realized_volatility_60d",
          model_code: "WEALTHQUANT_STYLE_RISK_V2",
          exposure: "0.18",
          created_at: "2026-07-18T08:00:00+08:00",
        },
      ],
      created_at: "2026-07-18T08:00:00+08:00",
    },
  ],
  strategy_contributions: [],
  created_at: "2026-07-18T08:00:00+08:00",
  updated_at: "2026-07-18T08:00:00+08:00",
};

const strategies: StrategyRead[] = [
  {
    id: "strategy-value",
    code: "value",
    name: "价值策略",
    description: null,
    is_active: true,
    created_at: "2026-07-18T08:00:00+08:00",
    current_version: {
      id: "strategy-version-value",
      strategy_id: "strategy-value",
      version: "v1",
      parameters: {},
      description: null,
      language: "builtin",
      source_code: null,
      runtime: "signal_engine_v1",
      data_items: ["cn_a_daily_bars"],
      is_active: true,
      lifecycle_status: "active",
      lifecycle_version: 0,
      lifecycle_reason: null,
      lifecycle_updated_at: null,
      health_status: "healthy",
      health_policy_version: "personal-strategy-health-v1",
      health_findings: [],
      health_checked_at: "2026-07-18T08:00:00+08:00",
      promotion_status: "not_promoted",
      promotion_id: null,
      exploration_research_run_id: null,
      validation_research_run_id: null,
      promotion_policy_version: null,
      promoted_at: null,
      created_at: "2026-07-18T08:00:00+08:00",
    },
  },
  {
    id: "strategy-momentum",
    code: "momentum",
    name: "动量策略",
    description: null,
    is_active: true,
    created_at: "2026-07-18T08:00:00+08:00",
    current_version: {
      id: "strategy-version-momentum",
      strategy_id: "strategy-momentum",
      version: "v2",
      parameters: {},
      description: null,
      language: "builtin",
      source_code: null,
      runtime: "signal_engine_v1",
      data_items: ["cn_a_daily_bars"],
      is_active: true,
      lifecycle_status: "active",
      lifecycle_version: 0,
      lifecycle_reason: null,
      lifecycle_updated_at: null,
      health_status: "healthy",
      health_policy_version: "personal-strategy-health-v1",
      health_findings: [],
      health_checked_at: "2026-07-18T08:00:00+08:00",
      promotion_status: "not_promoted",
      promotion_id: null,
      exploration_research_run_id: null,
      validation_research_run_id: null,
      promotion_policy_version: null,
      promoted_at: null,
      created_at: "2026-07-18T08:00:00+08:00",
    },
  },
];

const policy = {
  id: "policy-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  name: "个人中低频投资政策",
  version: 1,
  status: "active",
  effective_from: "2026-07-18",
  allowed_markets: ["CN", "HK", "US"],
  min_cash_weight: "0.05",
  max_cash_weight: "1",
  max_position_weight: "0.35",
  max_turnover: "0.25",
  min_trade_weight: "0.01",
  benchmark_instrument_id: null,
  benchmark_market: null,
  benchmark_symbol: null,
  transaction_costs: [
    {
      market: "CN",
      commission_bps: "2.5",
      min_commission: "5",
      buy_tax_bps: "0.1",
      sell_tax_bps: "5.1",
      slippage_bps: "5",
    },
    {
      market: "HK",
      commission_bps: "3",
      min_commission: "0",
      buy_tax_bps: "11.27",
      sell_tax_bps: "11.27",
      slippage_bps: "8",
    },
    {
      market: "US",
      commission_bps: "0",
      min_commission: "0",
      buy_tax_bps: "0",
      sell_tax_bps: "0.206",
      slippage_bps: "5",
    },
  ],
  rationale: "测试政策。",
  created_at: "2026-07-18T08:00:00+08:00",
  updated_at: "2026-07-18T08:00:00+08:00",
};

const riskBudget = {
  id: "risk-budget-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  name: "个人中低频风险预算",
  version: 1,
  status: "active",
  effective_from: "2026-07-18",
  max_portfolio_stress_loss: "0.25",
  max_position_stress_contribution: "0.20",
  enforce_covariance_risk: true,
  max_annualized_volatility: "0.30",
  max_daily_var_ratio: "0.03",
  max_concentration_hhi: "0.30",
  enforce_exposure_limits: true,
  max_industry_weight: "0.40",
  max_currency_weight: "1",
  industry_classification_scheme: "TUSHARE_INDUSTRY",
  enforce_factor_limits: true,
  factor_model_code: "WEALTHQUANT_STYLE_RISK_V2",
  factor_exposure_max_age_days: 7,
  factor_limits: [
    {
      factor_code: "realized_volatility_60d",
      minimum: null,
      maximum: "0.50",
    },
    {
      factor_code: "momentum_12_1",
      minimum: "-0.20",
      maximum: null,
    },
    {
      factor_code: "market_beta_252d",
      minimum: null,
      maximum: "1.30",
    },
  ],
  enforce_liquidity: true,
  liquidity_lookback_days: 20,
  max_daily_participation: "0.10",
  max_position_exit_days: "5",
  market_shocks: [
    { market: "CN", shock: "-0.20" },
    { market: "HK", shock: "-0.25" },
    { market: "US", shock: "-0.25" },
  ],
  rationale: "测试风险预算。",
  created_at: "2026-07-18T08:00:00+08:00",
  updated_at: "2026-07-18T08:00:00+08:00",
};

const factorRiskSnapshot: RiskSnapshotRead = {
  id: "risk-snapshot-target",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  target_portfolio_id: "target-1",
  as_of: "2026-07-18",
  window_start: "2025-07-18",
  window_end: "2026-07-18",
  lookback_days: 252,
  minimum_observations: 120,
  observation_count: 252,
  model_version: "pypfopt-ledoit-wolf-base-currency-v2",
  status: "ready",
  input_hash: "a".repeat(64),
  dataset_snapshot_id: "snapshot-target-risk",
  dataset_release_id: "release-production-1",
  dataset_read_mode: "dataset_snapshot",
  dataset_query_summary: {
    release_alias: "production",
  },
  total_equity: "100000",
  annualized_volatility: "0.18",
  daily_var_95: "1865",
  daily_expected_shortfall_95: "2339",
  concentration_hhi: "0.25",
  factor_model_release_id: "factor-release-1",
  factor_model_code: "WQ_RESEARCH_20260718_ABCDEF123456",
  factor_risk_status: "ready",
  factor_regression_weight_scheme: "sqrt-trailing-20-session-amount-v1",
  factor_categorical_control_statuses: {
    industry: "ready",
    country: "not_applicable",
    fundamental_profitability: "ready",
    fundamental_leverage: "ready",
  },
  factor_categorical_control_schemes: {
    industry: "TUSHARE_INDUSTRY",
    country: "ISO_3166_1_ALPHA2_MARKET_MASTER_V1",
    fundamental_profitability: "POINT_IN_TIME_ROE_BUCKETS_V1",
    fundamental_leverage: "POINT_IN_TIME_DEBT_TO_ASSETS_BUCKETS_V1",
  },
  factor_industry_control_status: "ready",
  factor_industry_classification_scheme: "TUSHARE_INDUSTRY",
  factor_return_observation_count: 29,
  factor_annualized_volatility: "0.08",
  factor_reference_annualized_volatility: "0.16",
  factor_explained_variance_ratio: "0.25",
  specific_risk_model_version: "bayesian-shrunk-residual-volatility-v1",
  specific_risk_status: "ready",
  specific_annualized_volatility: "0.04",
  modeled_annualized_volatility: "0.0894427191",
  modeled_explained_variance_ratio: "0.3125",
  portfolio_factor_exposures: {
    realized_volatility_60d: 0.35,
  },
  factor_contributions: [
    {
      factor_code: "realized_volatility_60d",
      exposure: 0.35,
      marginal_variance: 0.02,
      variance_contribution: 1,
    },
  ],
  specific_contributions: [
    {
      instrument_id: "instrument-1",
      market: "CN",
      symbol: "600000.SH",
      weight: 0.4,
      annualized_specific_volatility: 0.1,
      annualized_specific_variance: 0.0016,
      specific_variance_contribution: 1,
      modeled_variance_contribution: 0.2,
    },
  ],
  factor_covariance: {
    realized_volatility_60d: { realized_volatility_60d: 0.04 },
  },
  factor_correlation: {
    realized_volatility_60d: { realized_volatility_60d: 1 },
  },
  holdings: [],
  contributions: [],
  covariance: {},
  correlation: {},
  historical_tail_risk: {
    model_version: "fixed-weight-historical-simulation-95-v1",
    current: {
      model_version: "fixed-weight-historical-simulation-95-v1",
      confidence_level: 0.95,
      return_semantics: "fixed_weights_daily_rebalanced",
      observation_count: 252,
      tail_observation_count: 13,
      historical_var_95: 1750,
      historical_expected_shortfall_95: 2280,
      worst_daily_return: -0.048,
      worst_daily_loss: 4800,
      worst_date: "2025-04-07",
      skewness: -0.8,
      excess_kurtosis: 2.4,
      maximum_drawdown: 0.16,
      maximum_drawdown_loss: 16000,
      drawdown_peak_date: "2025-02-10",
      drawdown_trough_date: "2025-04-08",
      scenarios: [],
    },
    target: {
      model_version: "fixed-weight-historical-simulation-95-v1",
      confidence_level: 0.95,
      return_semantics: "fixed_weights_daily_rebalanced",
      observation_count: 252,
      tail_observation_count: 13,
      historical_var_95: 1680,
      historical_expected_shortfall_95: 2140,
      worst_daily_return: -0.042,
      worst_daily_loss: 4200,
      worst_date: "2025-04-07",
      skewness: -0.7,
      excess_kurtosis: 2.1,
      maximum_drawdown: 0.14,
      maximum_drawdown_loss: 14000,
      drawdown_peak_date: "2025-02-10",
      drawdown_trough_date: "2025-04-08",
      scenarios: [],
    },
  },
  findings: [],
  data_lineage: {},
  created_at: "2026-07-19T09:00:00+08:00",
};

const optimizationRun: PortfolioOptimizationRunRead = {
  id: "optimization-run-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  source_target_portfolio_id: "target-1",
  risk_snapshot_id: "risk-snapshot-target",
  investment_policy_id: "policy-1",
  risk_budget_id: "risk-budget-1",
  adopted_target_portfolio_id: null,
  as_of: "2026-07-18",
  objective: "minimum_variance",
  model_version: "pypfopt-constrained-minimum-variance-v1",
  solver: "CLARABEL",
  solver_status: "optimal",
  status: "ready",
  decision_status: "pending",
  review_version: 0,
  cash_target_weight: "0.10",
  max_turnover: "0.15",
  max_asset_weight: "0.35",
  l2_gamma: "0.10",
  account_ids: ["account-1"],
  constraints: [],
  input_snapshot: {},
  candidate_weights: [
    {
      instrument_id: "instrument-1",
      market: "CN",
      symbol: "600000.SS",
      industry: "银行",
      currency: "CNY",
      before_weight: 0.9,
      candidate_weight: 0.9,
      weight_change: 0,
    },
  ],
  metrics: {
    before_annualized_volatility: 0.18,
    after_annualized_volatility: 0.16,
    volatility_change: -0.02,
    estimated_turnover: 0,
    before_concentration_hhi: 0.82,
    after_concentration_hhi: 0.82,
    constraint_evidence: [
      {
        code: "factor_neutrality:realized_volatility_60d",
        label: "因子中性：realized_volatility_60d",
        source: "request_relative_to_source_target",
        before: 0.162,
        after: 0.162,
        minimum: 0.062,
        maximum: 0.262,
        lower_slack: 0.1,
        upper_slack: 0.1,
        status: "passed",
      },
    ],
  },
  diagnostics: {},
  input_hash: "b".repeat(64),
  idempotency_key: "optimization-case-001",
  decision_reason: null,
  decided_at: null,
  created_at: "2026-07-19T10:00:00+08:00",
  updated_at: "2026-07-19T10:00:00+08:00",
};

const proposal: RebalanceProposalRead = {
  id: "proposal-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  account_id: "account-1",
  target_portfolio_id: "target-1",
  investment_policy_id: "policy-1",
  risk_budget_id: "risk-budget-1",
  dataset_snapshot_id: "snapshot-production-12345678",
  dataset_release_id: "release-production-1",
  dataset_read_mode: "dataset_snapshot",
  dataset_query_summary: { release_alias: "production" },
  market_state_dataset_refs: {
    cn_a_trade_calendar: {
      snapshot_id: "calendar-production-12345678",
    },
    cn_a_trading_statuses: {
      snapshot_id: "status-production-12345678",
    },
  },
  as_of: "2026-07-18",
  status: "calculated",
  review_version: 0,
  generation: 1,
  min_trade_weight: "0.01",
  total_equity: "100000.0000",
  available_cash: "50000.0000",
  gross_buy_amount: "40000.0000",
  gross_sell_amount: "0.0000",
  estimated_fee_amount: "15.0000",
  estimated_slippage_amount: "20.0000",
  estimated_net_cash_change: "-40035.0000",
  current_stress_loss: "0.10",
  target_stress_loss: "0.18",
  max_position_stress_contribution: "0.18",
  estimated_turnover: "0.20000000",
  blocking_reason: null,
  approval_note: null,
  rejection_reason: null,
  input_hash: "input-hash",
  input_snapshot: {},
  expires_at: "2026-07-25T08:00:00+08:00",
  approved_at: null,
  rejected_at: null,
  converted_at: null,
  legs: [
    {
      id: "leg-1",
      proposal_id: "proposal-1",
      instrument_id: "instrument-1",
      order_plan_id: null,
      market: "CN",
      symbol: "600000.SS",
      side: "buy",
      status: "ready",
      current_quantity: "500.0000",
      available_quantity: "500.0000",
      recommended_quantity: "400.0000",
      suggested_quantity: "400.0000",
      recommendation_status: "ready",
      recommendation_reason: null,
      current_weight: "0.50",
      target_weight: "0.90",
      reference_price: "100.0000",
      current_value: "50000.0000",
      target_value: "90000.0000",
      delta_value: "40000.0000",
      estimated_amount: "40000.0000",
      estimated_execution_price: "100.0500",
      estimated_fee: "15.0000",
      estimated_slippage: "20.0000",
      estimated_net_cash_effect: "-40035.0000",
      execution_constraints: {
        valuation: {
          source: "daily_close",
          trade_date: "2026-07-18",
          reference_price: "100.0000",
        },
        calendar: {
          status: "open",
          trade_date: "2026-07-18",
        },
        market_rules: [],
        price_limit: null,
        pending_order_netting: {
          book_quantity: "400.0000",
          pending_buy_quantity: "100.0000",
          pending_sell_quantity: "0.0000",
          projected_quantity: "500.0000",
          reservation_order_ids: ["order-1"],
        },
      },
      lot_size: 100,
      reason: null,
      created_at: "2026-07-18T08:00:00+08:00",
      updated_at: "2026-07-18T08:00:00+08:00",
    },
  ],
  adjustments: [],
  created_at: "2026-07-18T08:00:00+08:00",
  updated_at: "2026-07-18T08:00:00+08:00",
};

const overview = {
  context: {
    portfolio_id: "portfolio-1",
    account_id: "account-1",
    trade_date: "2026-07-18",
    broker_type: "simulated",
    environment: "sandbox",
  },
  accounts: [
    {
      id: "account-1",
      portfolio_id: "portfolio-1",
      name: "模拟账户",
      account_type: "simulated",
      currency: "CNY",
      cash_balance: "50000.0000",
      available_cash: "50000.0000",
      created_at: "2026-07-18T08:00:00+08:00",
      updated_at: "2026-07-18T08:00:00+08:00",
    },
  ],
  positions: [
    {
      id: "position-1",
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      instrument_id: "instrument-1",
      market: "CN",
      symbol: "600000.SS",
      quantity: "500.0000",
      available_quantity: "500.0000",
      average_cost: "80.0000",
      last_price: "100.0000",
      market_value: "50000.0000",
      industry: "银行",
      created_at: "2026-07-18T08:00:00+08:00",
      updated_at: "2026-07-18T08:00:00+08:00",
    },
  ],
} as TradingOverviewRead;

function createTestFxRequirement(): RebalanceFxRequirementRead {
  return {
    id: "fx-requirement-1",
    proposal_id: proposal.id,
    source_account_id: "account-1",
    destination_account_id: "account-usd",
    source_currency: "CNY",
    destination_currency: "USD",
    required_destination_amount: "1000.0000",
    estimated_source_sell_amount: "7300.0000",
    reference_rate: "0.1370000000",
    fx_rate_record_id: "fx-rate-1",
    status: "planned",
    fx_conversion_plan_id: "fx-plan-1",
    evidence: { source_cash_sufficient: true },
    created_at: "2026-07-18T08:00:00+08:00",
    updated_at: "2026-07-18T08:00:00+08:00",
  };
}

function createTestFxPlan(
  requirement: RebalanceFxRequirementRead,
  executionMode: "simulated" | "broker" = "simulated",
): FxConversionPlanRead {
  return {
    id: "fx-plan-1",
    user_id: "user-1",
    portfolio_id: "portfolio-1",
    source_account_id: "account-1",
    destination_account_id: "account-usd",
    source_currency: "CNY",
    destination_currency: "USD",
    sell_amount: "7300.0000",
    reference_rate: "0.1370000000",
    spread_bps: "15.0000",
    estimated_execution_rate: "0.1367945000",
    fee_amount: "5.0000",
    estimated_source_debit: "7305.0000",
    estimated_destination_credit: "998.6000",
    fx_rate_record_id: "fx-rate-1",
    rebalance_proposal_id: proposal.id,
    rebalance_fx_requirement_id: requirement.id,
    pricing_date: "2026-07-18",
    quote_expires_at: "2026-07-18T09:30:00+08:00",
    cost_policy_version: "personal-simulated-fx-v1",
    execution_mode: executionMode,
    rate_evidence: {},
    status: "draft",
    review_version: 1,
    reason: "为再平衡补足 USD 结算现金。",
    approval_reason: null,
    cancellation_reason: null,
    idempotency_key: "rebalance-fx-plan-fx-requirement-1",
    approved_at: null,
    executed_at: null,
    cancelled_at: null,
    created_at: "2026-07-18T09:00:00+08:00",
    updated_at: "2026-07-18T09:00:00+08:00",
    execution: null,
    submission: null,
  };
}

function renderPanel(
  inputOverview: TradingOverviewRead = overview,
  onOverviewRefresh?: () => Promise<void>,
) {
  return render(
    <NotificationProvider>
      <TradingRebalancePanel
        accessToken="access-token"
        onOverviewRefresh={onOverviewRefresh}
        overview={inputOverview}
      />
    </NotificationProvider>,
  );
}

function openSelect(name: string, index = 0) {
  fireEvent.pointerDown(screen.getAllByRole("combobox", { name })[index], {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
}

describe("目标组合与再平衡", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchInvestmentPolicies.mockResolvedValue([]);
    apiMocks.fetchFactorModelReleases.mockResolvedValue([]);
    apiMocks.fetchFxConversionPlans.mockResolvedValue([]);
    apiMocks.fetchPortfolioOptimizations.mockResolvedValue([]);
    apiMocks.fetchRiskBudgets.mockResolvedValue([]);
    apiMocks.fetchTargetPortfolios.mockResolvedValue([]);
    apiMocks.fetchRebalanceProposals.mockResolvedValue([]);
    apiMocks.fetchStrategies.mockResolvedValue([]);
    apiMocks.createRiskSnapshot.mockResolvedValue(factorRiskSnapshot);
  });

  it("可从当前账户载入权重并保存不可变目标版本", async () => {
    apiMocks.createTargetPortfolio.mockResolvedValue(target);
    renderPanel();

    expect(await screen.findByText("尚无目标组合")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "从当前持仓载入" }));
    expect((screen.getByLabelText("现金权重（%）") as HTMLInputElement).value).toBe("50");
    expect((screen.getByLabelText("证券代码") as HTMLInputElement).value).toBe("600000.SS");
    expect((screen.getByLabelText("目标权重（%）") as HTMLInputElement).value).toBe("50");
    expect(screen.getByText("权重合计 100.0000%")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("调整理由"), {
      target: { value: "恢复目标配置。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存目标版本" }));

    await waitFor(() =>
      expect(apiMocks.createTargetPortfolio).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        name: "核心目标组合",
        as_of: "2026-07-18",
        source_type: "manual",
        cash_target_weight: "0.5",
        rationale: "恢复目标配置。",
        positions: [
          {
            market: "CN",
            symbol: "600000.SS",
            target_weight: "0.5",
          },
        ],
      }),
    );
  });

  it("可按策略资金袖套合并目标并保留版本贡献", async () => {
    const multiTarget: TargetPortfolioRead = {
      ...target,
      id: "target-multi",
      source_type: "multi_strategy",
      source_id: "composition-hash",
      rationale: "按独立资金袖套组合。",
      positions: [
        {
          ...target.positions[0],
          id: "target-position-value",
          target_weight: "0.50",
          strategy_contributions: [
            {
              id: "contribution-value",
              target_portfolio_id: "target-multi",
              target_position_id: "target-position-value",
              strategy_id: "strategy-value",
              strategy_version_id: "strategy-version-value",
              strategy_run_id: null,
              strategy_code: "value",
              strategy_version: "v1",
              sleeve_weight: "0.50",
              instrument_weight: "1",
              contribution_weight: "0.50",
              rationale: null,
              created_at: "2026-07-18T08:00:00+08:00",
            },
          ],
        },
        {
          ...target.positions[0],
          id: "target-position-momentum",
          symbol: "600001.SS",
          target_weight: "0.40",
          strategy_contributions: [
            {
              id: "contribution-momentum",
              target_portfolio_id: "target-multi",
              target_position_id: "target-position-momentum",
              strategy_id: "strategy-momentum",
              strategy_version_id: "strategy-version-momentum",
              strategy_run_id: null,
              strategy_code: "momentum",
              strategy_version: "v2",
              sleeve_weight: "0.40",
              instrument_weight: "1",
              contribution_weight: "0.40",
              rationale: null,
              created_at: "2026-07-18T08:00:00+08:00",
            },
          ],
        },
      ],
      strategy_contributions: [],
    };
    apiMocks.fetchStrategies.mockResolvedValue(strategies);
    apiMocks.createMultiStrategyTarget.mockResolvedValue(multiTarget);
    renderPanel();

    expect(await screen.findByText("尚无目标组合")).toBeTruthy();
    openSelect("目标来源");
    fireEvent.click(screen.getByRole("option", { name: "多策略资金袖套" }));

    openSelect("策略版本", 0);
    fireEvent.click(screen.getByRole("option", { name: "价值策略 · v1" }));
    openSelect("策略版本", 1);
    fireEvent.click(screen.getByRole("option", { name: "动量策略 · v2" }));

    const sleeveWeights = screen.getAllByLabelText("袖套资金（%）");
    fireEvent.change(sleeveWeights[0], { target: { value: "50" } });
    fireEvent.change(sleeveWeights[1], { target: { value: "40" } });
    const symbols = screen.getAllByLabelText("证券代码");
    fireEvent.change(symbols[0], { target: { value: "600000.SS" } });
    fireEvent.change(symbols[1], { target: { value: "600001.SS" } });
    const positionWeights = screen.getAllByLabelText("袖套内权重（%）");
    fireEvent.change(positionWeights[0], { target: { value: "100" } });
    fireEvent.change(positionWeights[1], { target: { value: "100" } });
    fireEvent.change(screen.getByLabelText("调整理由"), {
      target: { value: "按独立资金袖套组合。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存目标版本" }));

    await waitFor(() =>
      expect(apiMocks.createMultiStrategyTarget).toHaveBeenCalledWith(
        "access-token",
        {
          portfolio_id: "portfolio-1",
          name: "核心目标组合",
          as_of: "2026-07-18",
          cash_target_weight: "0.1",
          rationale: "按独立资金袖套组合。",
          sleeves: [
            {
              strategy_version_id: "strategy-version-value",
              allocation_weight: "0.5",
              positions: [
                {
                  market: "CN",
                  symbol: "600000.SS",
                  instrument_weight: "1",
                },
              ],
            },
            {
              strategy_version_id: "strategy-version-momentum",
              allocation_weight: "0.4",
              positions: [
                {
                  market: "CN",
                  symbol: "600001.SS",
                  instrument_weight: "1",
                },
              ],
            },
          ],
        },
      ),
    );
  });

  it("可保存组合级投资政策新版本", async () => {
    apiMocks.createInvestmentPolicy.mockResolvedValue(policy);
    renderPanel();

    expect(await screen.findByText("尚未建立投资政策")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "保存政策新版本" }));

    await waitFor(() =>
      expect(apiMocks.createInvestmentPolicy).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        name: "个人中低频投资政策",
        effective_from: "2026-07-18",
        allowed_markets: ["CN", "HK", "US"],
        min_cash_weight: "0.05",
        max_cash_weight: "1",
        max_position_weight: "0.35",
        max_turnover: "0.25",
        min_trade_weight: "0.01",
        benchmark_market: null,
        benchmark_symbol: null,
        transaction_costs: expect.arrayContaining([
          expect.objectContaining({
            market: "CN",
            model_version: "transaction-cost-v2",
            currency: "CNY",
            commission_bps: "2.5",
            min_commission: "5",
            fee_components: expect.arrayContaining([
              expect.objectContaining({ code: "cn_transfer_fee", rate: "0.1" }),
              expect.objectContaining({ code: "cn_stamp_duty", rate: "5" }),
            ]),
          }),
          expect.objectContaining({
            market: "HK",
            model_version: "transaction-cost-v2",
            fee_components: expect.arrayContaining([
              expect.objectContaining({
                code: "hk_stamp_duty",
                rounding_mode: "ceiling",
              }),
            ]),
          }),
          expect.objectContaining({
            market: "US",
            model_version: "transaction-cost-v2",
            fee_components: expect.arrayContaining([
              expect.objectContaining({
                code: "us_finra_taf",
                basis: "quantity",
                maximum: "9.79",
              }),
            ]),
          }),
        ]),
        rationale: "由再平衡工作台维护的组合级风险与交易成本边界。",
      }),
    );
  });

  it("可保存含行业、币种与因子硬门禁的风险预算", async () => {
    apiMocks.createRiskBudget.mockResolvedValue(riskBudget);
    renderPanel();

    expect(await screen.findByText("尚未建立风险预算")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("启用行业与币种硬门禁"));
    fireEvent.change(screen.getByLabelText("单一行业上限（%）"), {
      target: { value: "35" },
    });
    fireEvent.change(screen.getByLabelText("单一币种上限（%）"), {
      target: { value: "70" },
    });
    fireEvent.click(screen.getByLabelText("启用因子暴露硬门禁"));
    fireEvent.change(screen.getByLabelText("60 日波动率上限（%）"), {
      target: { value: "45" },
    });
    fireEvent.change(screen.getByLabelText("12-1 动量下限（%）"), {
      target: { value: "-10" },
    });
    fireEvent.change(screen.getByLabelText("最大陈旧天数"), {
      target: { value: "3" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存风险预算新版本" }));

    await waitFor(() =>
      expect(apiMocks.createRiskBudget).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        name: "个人中低频风险预算",
        effective_from: "2026-07-18",
        max_portfolio_stress_loss: "0.25",
        max_position_stress_contribution: "0.1",
        enforce_covariance_risk: true,
        max_annualized_volatility: "0.3",
        max_daily_var_ratio: "0.03",
        max_concentration_hhi: "0.3",
        enforce_exposure_limits: true,
        max_industry_weight: "0.35",
        max_currency_weight: "0.7",
        industry_classification_scheme: "TUSHARE_INDUSTRY",
        enforce_factor_limits: true,
        factor_model_code: "WEALTHQUANT_STYLE_RISK_V2",
        factor_exposure_max_age_days: 3,
        factor_limits: [
          {
            factor_code: "realized_volatility_60d",
            minimum: null,
            maximum: "0.45",
          },
          {
            factor_code: "momentum_12_1",
            minimum: "-0.1",
            maximum: null,
          },
          {
            factor_code: "market_beta_252d",
            minimum: null,
            maximum: "1.3",
          },
        ],
        enforce_liquidity: true,
        liquidity_lookback_days: 20,
        max_daily_participation: "0.1",
        max_position_exit_days: "5",
        market_shocks: riskBudget.market_shocks,
        rationale: "用确定性市场冲击约束个人组合的压力损失与集中贡献。",
      }),
    );
  });

  it("可增删支持目录中的因子限制", async () => {
    apiMocks.fetchRiskBudgets.mockResolvedValue([riskBudget]);
    renderPanel();

    expect(
      await screen.findByText(/252 日市场 Beta ≤ 1\.30倍/),
    ).toBeTruthy();
    expect(
      await screen.findByLabelText("252 日市场 Beta上限（倍）"),
    ).toBeTruthy();
    fireEvent.click(
      screen.getByRole("button", {
        name: "删除 252 日市场 Beta 限制",
      }),
    );
    expect(
      screen.queryByLabelText("252 日市场 Beta上限（倍）"),
    ).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "添加限制" }));
    expect(screen.getByLabelText("252 日市场 Beta上限（倍）")).toBeTruthy();
  });

  it("可选择已发布研究因子模型并保存 zscore 门禁", async () => {
    apiMocks.fetchFactorModelReleases.mockResolvedValue([
      {
        id: "factor-release-1",
        owner_user_id: "user-1",
        research_run_id: "research-run-1",
        artifact_id: "artifact-factor-1",
        model_code: "WQ_RESEARCH_20260718_ABCDEF123456",
        name: "质量横截面模型",
        version: "v1",
        status: "published",
        as_of: "2026-07-18",
        known_at: "2026-07-19T09:00:00+08:00",
        normalization: "zscore",
        factor_definitions: [
          {
            code: "quality_zscore",
            name: "质量 Z 分数",
            formula: "zscore(roe - debt_to_assets)",
            normalization: "zscore",
            unit: "sigma",
          },
        ],
        history_start: "2026-06-19",
        exposure_date_count: 30,
        universe_size: 30,
        factor_risk_status: "ready",
        factor_return_model_version: "categorical-controlled-wls-next-session-v3",
        factor_covariance_model_version: "ledoit-wolf-factor-returns-v1",
        factor_return_observation_count: 29,
        factor_returns: [],
        annualized_expected_returns: { quality_zscore: 0.08 },
        annualized_factor_volatility: { quality_zscore: 0.12 },
        factor_covariance: { quality_zscore: { quality_zscore: 0.0144 } },
        factor_correlation: { quality_zscore: { quality_zscore: 1 } },
        regression_weight_scheme: "sqrt-trailing-20-session-amount-v1",
        industry_control_status: "ready",
        industry_classification_scheme: "TUSHARE_INDUSTRY",
        categorical_control_statuses: {
          industry: "ready",
          country: "not_applicable",
          fundamental_profitability: "ready",
          fundamental_leverage: "ready",
        },
        categorical_control_schemes: {
          industry: "TUSHARE_INDUSTRY",
          country: "ISO_3166_1_ALPHA2_MARKET_MASTER_V1",
          fundamental_profitability: "POINT_IN_TIME_ROE_BUCKETS_V1",
          fundamental_leverage: "POINT_IN_TIME_DEBT_TO_ASSETS_BUCKETS_V1",
        },
        specific_risk_model_version:
          "bayesian-shrunk-residual-volatility-v1",
        specific_risk_status: "ready",
        annualized_specific_volatility: {},
        specific_risk_observation_counts: {},
        factor_risk_findings: [],
        source_hash: "a".repeat(64),
        published_at: "2026-07-19T09:00:00+08:00",
        created_at: "2026-07-19T09:00:00+08:00",
      },
    ]);
    apiMocks.createRiskBudget.mockResolvedValue(riskBudget);
    renderPanel();

    await screen.findByRole("combobox", { name: "因子模型" });
    openSelect("因子模型");
    fireEvent.click(
      screen.getAllByText("质量横截面模型 · v1 · 2026-07-18").at(-1)!,
    );
    expect(screen.getByLabelText("质量 Z 分数下限（σ）")).toBeTruthy();
    expect(screen.getByLabelText("质量 Z 分数上限（σ）")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("启用因子暴露硬门禁"));
    fireEvent.click(
      screen.getByRole("button", { name: "保存风险预算新版本" }),
    );

    await waitFor(() => {
      expect(apiMocks.createRiskBudget).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          enforce_factor_limits: true,
          factor_model_code: "WQ_RESEARCH_20260718_ABCDEF123456",
          factor_limits: [
            {
              factor_code: "quality_zscore",
              minimum: "-1",
              maximum: "1",
            },
          ],
        }),
      );
    });
  });

  it("为活动目标生成专属风险快照后再计算建议", async () => {
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    apiMocks.createRiskSnapshot.mockResolvedValue(factorRiskSnapshot);
    renderPanel();

    fireEvent.click(
      await screen.findByRole("button", { name: "生成目标风险快照" }),
    );

    await waitFor(() =>
      expect(apiMocks.createRiskSnapshot).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        target_portfolio_id: "target-1",
        account_ids: ["account-1"],
        as_of: "2026-07-18",
        lookback_days: 252,
        minimum_observations: 120,
      }),
    );
    expect(sonnerMock.toast.success).toHaveBeenCalledWith(
      "目标专属风险快照已生成，可计算再平衡建议。",
      { duration: 5000 },
    );
    expect(await screen.findByText("目标风险快照")).toBeTruthy();
    expect(screen.getByText("因子风险就绪")).toBeTruthy();
    expect(screen.getByText("数据 Snapshot snapshot")).toBeTruthy();
    expect(screen.getByText("29 期")).toBeTruthy();
    expect(screen.getByText("因子方差贡献")).toBeTruthy();
    expect(screen.getByText("特异风险贡献前五")).toBeTruthy();
    expect(screen.getAllByText("100.00%")).toHaveLength(2);
    expect(screen.getByText("行业控制已启用")).toBeTruthy();
    expect(screen.getByText(/国家\/地区 · 单一类别/)).toBeTruthy();
    expect(screen.getByText(/盈利能力 · 已启用/)).toBeTruthy();
    expect(screen.getByText(/杠杆 · 已启用/)).toBeTruthy();
    expect(screen.getByText("特异风险已覆盖")).toBeTruthy();
    expect(screen.getByText("目标权重历史尾部")).toBeTruthy();
    expect(screen.getByText("1,680.00")).toBeTruthy();
    expect(screen.getByText(/正态与历史模拟 95% VaR 的较大值/)).toBeTruthy();
  });

  it("重新进入页面时恢复当前目标最近的风险快照", async () => {
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    renderPanel({
      ...overview,
      risk_snapshots: [factorRiskSnapshot],
    });

    expect(await screen.findByText("目标风险快照")).toBeTruthy();
    expect(screen.getByText("行业控制已启用")).toBeTruthy();
    expect(screen.getByText("特异风险已覆盖")).toBeTruthy();
    expect(screen.getByText("特异风险贡献前五")).toBeTruthy();
    expect(apiMocks.createRiskSnapshot).not.toHaveBeenCalled();
  });

  it("生成可解释优化候选并经人工采纳创建新目标", async () => {
    const onOverviewRefresh = vi.fn().mockResolvedValue(undefined);
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    apiMocks.createPortfolioOptimization.mockResolvedValue(optimizationRun);
    apiMocks.adoptPortfolioOptimization.mockResolvedValue({
      ...optimizationRun,
      adopted_target_portfolio_id: "target-optimized",
      decision_status: "adopted",
      decision_reason: "波动率下降且行业与因子约束全部通过。",
      review_version: 1,
    });
    renderPanel(
      {
        ...overview,
        risk_snapshots: [factorRiskSnapshot],
      },
      onOverviewRefresh,
    );

    fireEvent.click(
      await screen.findByRole("button", { name: "生成优化候选" }),
    );

    await waitFor(() =>
      expect(apiMocks.createPortfolioOptimization).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          portfolio_id: "portfolio-1",
          source_target_portfolio_id: "target-1",
          risk_snapshot_id: "risk-snapshot-target",
          max_turnover: "0.15",
          max_asset_weight: "0.35",
          preserve_industry_exposure: true,
          preserve_factor_exposure: true,
          idempotency_key: expect.stringMatching(
            /^portfolio-optimization-.{8,}$/,
          ),
        }),
      ),
    );
    const createPayload =
      apiMocks.createPortfolioOptimization.mock.calls[0]?.[1];
    expect(createPayload?.idempotency_key.length).toBeLessThanOrEqual(120);
    expect(await screen.findByText("候选权重变化")).toBeTruthy();
    expect(screen.getByText("约束解释")).toBeTruthy();
    expect(screen.getByText("18.00% → 16.00%")).toBeTruthy();

    fireEvent.click(
      screen.getByRole("button", { name: "采纳并创建新目标" }),
    );
    fireEvent.change(screen.getByLabelText("采纳理由"), {
      target: { value: "波动率下降且行业与因子约束全部通过。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "确认采纳" }));

    await waitFor(() =>
      expect(apiMocks.adoptPortfolioOptimization).toHaveBeenCalledWith(
        "access-token",
        "optimization-run-1",
        {
          expected_review_version: 0,
          target_name: "核心目标组合",
          reason: "波动率下降且行业与因子约束全部通过。",
        },
      ),
    );
    await waitFor(() => expect(onOverviewRefresh).toHaveBeenCalled());
  });

  it("默认选择组合全部账户并让风险快照与再平衡共用账户集合", async () => {
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    const multiAccountOverview: TradingOverviewRead = {
      ...overview,
      accounts: [
        ...overview.accounts,
        {
          ...overview.accounts[0],
          id: "account-2",
          name: "长期账户",
          available_cash: "30000.0000",
        },
        {
          ...overview.accounts[0],
          id: "account-usd",
          name: "美元账户",
          currency: "USD",
        },
      ],
    };
    renderPanel(multiAccountOverview);

    expect(
      (await screen.findByLabelText("模拟账户")).getAttribute("data-state"),
    ).toBe("checked");
    expect(screen.getByLabelText("长期账户").getAttribute("data-state")).toBe(
      "checked",
    );
    expect(screen.getByLabelText("美元账户").getAttribute("data-state")).toBe(
      "checked",
    );
    expect(screen.getByText("已启用跨币种资金检查")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "生成目标风险快照" }));
    await waitFor(() =>
      expect(apiMocks.createRiskSnapshot).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          account_ids: ["account-1", "account-2", "account-usd"],
        }),
      ),
    );

    fireEvent.click(screen.getByRole("button", { name: "计算再平衡建议" }));
    await waitFor(() =>
      expect(apiMocks.calculateRebalanceProposal).toHaveBeenCalledWith(
        "access-token",
        "target-1",
        expect.objectContaining({
          account_id: "account-1",
          account_ids: ["account-1", "account-2", "account-usd"],
        }),
      ),
    );
  });

  it("展示跨币种资金缺口并在批准结算后刷新账户总览", async () => {
    const fxRequirement = createTestFxRequirement();
    const fxPlan = createTestFxPlan(fxRequirement);
    const crossCurrencyProposal: RebalanceProposalRead = {
      ...proposal,
      status: "blocked",
      blocking_reason: "需先完成跨币种资金转换。",
      fx_requirements: [fxRequirement],
    };
    const crossCurrencyOverview: TradingOverviewRead = {
      ...overview,
      accounts: [
        ...overview.accounts,
        {
          ...overview.accounts[0],
          id: "account-usd",
          name: "美元结算账户",
          currency: "USD",
          cash_balance: "0.0000",
          available_cash: "0.0000",
        },
      ],
    };
    let currentFxPlan = fxPlan;
    const refreshOverview = vi.fn().mockResolvedValue(undefined);
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    apiMocks.fetchRebalanceProposals.mockResolvedValue([crossCurrencyProposal]);
    apiMocks.fetchFxConversionPlans.mockImplementation(() =>
      Promise.resolve([currentFxPlan]),
    );
    apiMocks.approveFxConversionPlan.mockImplementation(() => {
      currentFxPlan = {
        ...fxPlan,
        status: "approved",
        review_version: 2,
      };
      return Promise.resolve(currentFxPlan);
    });
    apiMocks.executeFxConversionPlan.mockImplementation(() => {
      currentFxPlan = {
        ...currentFxPlan,
        status: "executed",
        review_version: 3,
        executed_at: "2026-07-18T09:05:00+08:00",
      };
      return Promise.resolve({
        plan: currentFxPlan,
        execution: {
          id: "fx-execution-1",
          plan_id: currentFxPlan.id,
          user_id: "user-1",
          settlement_date: "2026-07-18",
          execution_mode: "simulated",
          sell_amount: currentFxPlan.sell_amount,
          execution_rate: currentFxPlan.estimated_execution_rate,
          fee_amount: currentFxPlan.fee_amount,
          source_debit: currentFxPlan.estimated_source_debit,
          destination_credit: currentFxPlan.estimated_destination_credit,
          source_cash_movement_id: "cash-movement-cny",
          destination_cash_movement_id: "cash-movement-usd",
          idempotency_key: "rebalance-fx-execution-fx-plan-1",
          settlement_evidence: {},
          created_at: "2026-07-18T09:05:00+08:00",
        },
      });
    });

    renderPanel(crossCurrencyOverview, refreshOverview);

    expect(await screen.findByText("先补足目标币种现金")).toBeTruthy();
    expect(screen.getByText("CNY → USD")).toBeTruthy();
    expect(screen.getByText("点差 15.0000 bps · 费用 5.00 CNY")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "核对并批准" }));

    await waitFor(() =>
      expect(apiMocks.approveFxConversionPlan).toHaveBeenCalledWith(
        "access-token",
        "portfolio-1",
        "fx-plan-1",
        {
          expected_version: 1,
          reason: "已在再平衡工作台核对账户、汇率证据和保守成本。",
        },
      ),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "执行模拟换汇" }),
    );

    await waitFor(() =>
      expect(apiMocks.executeFxConversionPlan).toHaveBeenCalledWith(
        "access-token",
        "portfolio-1",
        "fx-plan-1",
        {
          expected_version: 2,
          idempotency_key: "rebalance-fx-execution-fx-plan-1",
        },
      ),
    );
    expect(refreshOverview).toHaveBeenCalledTimes(1);
  });

  it("券商换汇提交后展示 IBKR 警告，并按当前 reply ID 显式确认", async () => {
    const fxRequirement = createTestFxRequirement();
    let currentFxPlan: FxConversionPlanRead = {
      ...createTestFxPlan(fxRequirement, "broker"),
      status: "approved",
      review_version: 2,
      approved_at: "2026-07-18T09:01:00+08:00",
    };
    const crossCurrencyProposal: RebalanceProposalRead = {
      ...proposal,
      status: "blocked",
      blocking_reason: "需先完成跨币种资金转换。",
      fx_requirements: [fxRequirement],
    };
    const crossCurrencyOverview: TradingOverviewRead = {
      ...overview,
      accounts: [
        ...overview.accounts,
        {
          ...overview.accounts[0],
          id: "account-usd",
          name: "IBKR 美元结算账户",
          account_type: "paper",
          currency: "USD",
          cash_balance: "0.0000",
          available_cash: "0.0000",
        },
      ],
    };
    const submission = {
      id: "fx-submission-1",
      plan_id: currentFxPlan.id,
      connection_id: "connection-1",
      source_binding_id: "binding-cny",
      destination_binding_id: "binding-usd",
      external_account_id: "DU123456",
      broker_type: "ibkr",
      environment: "paper",
      client_order_id: "wqfx-plan-1",
      reserved_source_cash: currentFxPlan.estimated_source_debit,
      reservation_status: "reserved",
      status: "confirmation_required" as const,
      broker_order_id: null,
      broker_status: null,
      confirmation_id: "reply-1",
      confirmation_message: "This order will be treated as a currency conversion.",
      baseline_ledger: {},
      latest_ledger: {},
      execution_evidence: {},
      error: null,
      submitted_at: null,
      confirmed_at: null,
      last_checked_at: "2026-07-18T09:02:00+08:00",
      settled_at: null,
      reservation_released_at: null,
      created_at: "2026-07-18T09:02:00+08:00",
      updated_at: "2026-07-18T09:02:00+08:00",
      events: [],
    };
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    apiMocks.fetchRebalanceProposals.mockResolvedValue([
      crossCurrencyProposal,
    ]);
    apiMocks.fetchFxConversionPlans.mockImplementation(() =>
      Promise.resolve([currentFxPlan]),
    );
    apiMocks.submitBrokerFxConversionPlan.mockImplementation(() => {
      currentFxPlan = {
        ...currentFxPlan,
        status: "confirmation_required",
        review_version: 3,
        submission,
      };
      return Promise.resolve(submission);
    });
    apiMocks.confirmBrokerFxConversionSubmission.mockResolvedValue({
      ...submission,
      status: "confirmation_pending",
    });

    renderPanel(crossCurrencyOverview);

    fireEvent.click(
      await screen.findByRole("button", { name: "提交 IBKR 换汇" }),
    );
    await waitFor(() =>
      expect(apiMocks.submitBrokerFxConversionPlan).toHaveBeenCalledWith(
        "access-token",
        "portfolio-1",
        "fx-plan-1",
        {
          expected_version: 2,
          idempotency_key: "rebalance-broker-fx-fx-plan-1",
        },
      ),
    );
    expect(await screen.findByText("IBKR 要求人工确认")).toBeTruthy();
    expect(
      screen.getByText(/此确认仅适用于当前 reply ID/),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "确认并继续" }));

    await waitFor(() =>
      expect(
        apiMocks.confirmBrokerFxConversionSubmission,
      ).toHaveBeenCalledWith(
        "access-token",
        "portfolio-1",
        "fx-submission-1",
        {
          expected_version: 3,
          confirmation_id: "reply-1",
          confirmed: true,
        },
      ),
    );
  });

  it("按账户计算建议，并以审查版本批准后生成订单草稿", async () => {
    let currentProposal = proposal;
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    apiMocks.fetchRebalanceProposals.mockImplementation(() =>
      Promise.resolve([currentProposal]),
    );
    apiMocks.calculateRebalanceProposal.mockResolvedValue(proposal);
    apiMocks.approveRebalanceProposal.mockImplementation(() => {
      currentProposal = {
        ...proposal,
        status: "approved",
        review_version: 1,
        approved_at: "2026-07-18T09:00:00+08:00",
      };
      return Promise.resolve(currentProposal);
    });
    apiMocks.convertRebalanceProposal.mockImplementation(() => {
      currentProposal = {
        ...currentProposal,
        status: "converted",
        converted_at: "2026-07-18T09:01:00+08:00",
      };
      return Promise.resolve(currentProposal);
    });
    renderPanel();

    expect(await screen.findByText("预计换手")).toBeTruthy();
    expect(screen.getByText("交易 Snapshot snapshot")).toBeTruthy();
    expect(screen.getByText("交易日历 calendar")).toBeTruthy();
    expect(screen.getByText("交易状态 status-p")).toBeTruthy();
    expect(screen.getByText("production Release")).toBeTruthy();
    expect(
      screen.getByText(/活动订单净额：待买 100 \/ 待卖 0/),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "计算再平衡建议" }));
    await waitFor(() =>
      expect(apiMocks.calculateRebalanceProposal).toHaveBeenCalledWith(
        "access-token",
        "target-1",
        {
          account_id: "account-1",
          account_ids: ["account-1"],
          min_trade_weight: "0.01",
          expires_in_days: 7,
        },
      ),
    );

    fireEvent.change(screen.getByLabelText("审查说明"), {
      target: { value: "确认按目标配置执行。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "批准建议" }));
    await waitFor(() =>
      expect(apiMocks.approveRebalanceProposal).toHaveBeenCalledWith(
        "access-token",
        "proposal-1",
        {
          expected_review_version: 0,
          note: "确认按目标配置执行。",
        },
      ),
    );

    fireEvent.click(await screen.findByRole("button", { name: "生成订单草稿" }));
    await waitFor(() =>
      expect(apiMocks.convertRebalanceProposal).toHaveBeenCalledWith(
        "access-token",
        "proposal-1",
      ),
    );
    expect(
      (await screen.findByRole("link", { name: "进入交易计划" })).getAttribute("href"),
    ).toBe("/trading/plans");
  });

  it("可逐项填写说明并原子批量批准多条建议", async () => {
    const secondProposal: RebalanceProposalRead = {
      ...proposal,
      id: "second-2222",
      target_portfolio_id: "target-2",
      status: "review",
      legs: proposal.legs.map((leg) => ({
        ...leg,
        id: `second-${leg.id}`,
        proposal_id: "second-2222",
        status: "warning",
      })),
    };
    let currentProposals = [proposal, secondProposal];
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    apiMocks.fetchRebalanceProposals.mockImplementation(() =>
      Promise.resolve(currentProposals),
    );
    apiMocks.batchApproveRebalanceProposals.mockImplementation(() => {
      currentProposals = currentProposals.map((item) => ({
        ...item,
        status: "approved",
        review_version: item.review_version + 1,
      }));
      return Promise.resolve(currentProposals);
    });
    renderPanel();

    expect(await screen.findByText("批量审批队列")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("选择建议 proposal"));
    fireEvent.click(screen.getByLabelText("选择建议 second-2"));
    fireEvent.change(screen.getByLabelText("建议 proposal 批准说明"), {
      target: { value: "组合 A 已复核。" },
    });
    fireEvent.change(screen.getByLabelText("建议 second-2 批准说明"), {
      target: { value: "接受组合 B 的行情需关注项。" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "批量批准已选 2 条" }),
    );

    await waitFor(() =>
      expect(apiMocks.batchApproveRebalanceProposals).toHaveBeenCalledWith(
        "access-token",
        {
          items: [
            {
              proposal_id: "proposal-1",
              expected_review_version: 0,
              note: "组合 A 已复核。",
            },
            {
              proposal_id: "second-2222",
              expected_review_version: 0,
              note: "接受组合 B 的行情需关注项。",
            },
          ],
        },
      ),
    );
  });

  it("可按整手下调建议并展示不可变调整记录", async () => {
    let currentProposal = proposal;
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    apiMocks.fetchRebalanceProposals.mockImplementation(() =>
      Promise.resolve([currentProposal]),
    );
    apiMocks.adjustRebalanceProposal.mockImplementation(() => {
      currentProposal = {
        ...proposal,
        status: "review",
        review_version: 1,
        gross_buy_amount: "20000.0000",
        estimated_turnover: "0.10000000",
        legs: [
          {
            ...proposal.legs[0],
            status: "warning",
            suggested_quantity: "200.0000",
            estimated_amount: "20000.0000",
            reason: "人工由算法建议 400 下调为 200；详见调整记录 v1。",
          },
        ],
        adjustments: [
          {
            id: "adjustment-1",
            proposal_id: "proposal-1",
            version: 1,
            reason: "分批建仓，先执行一半。",
            changes: [{ leg_id: "leg-1" }],
            created_by_user_id: "user-1",
            created_at: "2026-07-18T09:00:00+08:00",
          },
        ],
      };
      return Promise.resolve(currentProposal);
    });
    renderPanel();

    const quantityInput = await screen.findByLabelText("600000.SS 调整数量");
    expect((quantityInput as HTMLInputElement).value).toBe("400.0000");
    fireEvent.change(quantityInput, { target: { value: "200" } });
    fireEvent.change(screen.getByLabelText("建议调整原因"), {
      target: { value: "分批建仓，先执行一半。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存建议调整" }));

    await waitFor(() =>
      expect(apiMocks.adjustRebalanceProposal).toHaveBeenCalledWith(
        "access-token",
        "proposal-1",
        {
          expected_review_version: 0,
          reason: "分批建仓，先执行一半。",
          legs: [{ leg_id: "leg-1", suggested_quantity: "200" }],
        },
      ),
    );
    expect(await screen.findByText("人工调整记录")).toBeTruthy();
    expect(screen.getByText("v1 · 分批建仓，先执行一半。")).toBeTruthy();
    expect(screen.getByText(/算法原始 400/)).toBeTruthy();
  });

  it("拒绝建议时要求并保存审查原因", async () => {
    let currentProposal = proposal;
    apiMocks.fetchInvestmentPolicies.mockResolvedValue([policy]);
    apiMocks.fetchTargetPortfolios.mockResolvedValue([target]);
    apiMocks.fetchRebalanceProposals.mockImplementation(() =>
      Promise.resolve([currentProposal]),
    );
    apiMocks.rejectRebalanceProposal.mockImplementation(() => {
      currentProposal = {
        ...proposal,
        status: "rejected",
        review_version: 1,
        rejection_reason: "已有未完成计划，拒绝本轮建议。",
        rejected_at: "2026-07-18T09:00:00+08:00",
      };
      return Promise.resolve(currentProposal);
    });
    renderPanel();

    expect(await screen.findByRole("button", { name: "拒绝建议" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("审查说明"), {
      target: { value: "已有未完成计划，拒绝本轮建议。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "拒绝建议" }));

    await waitFor(() =>
      expect(apiMocks.rejectRebalanceProposal).toHaveBeenCalledWith(
        "access-token",
        "proposal-1",
        {
          expected_review_version: 0,
          reason: "已有未完成计划，拒绝本轮建议。",
        },
      ),
    );
    expect(await screen.findByText("建议已拒绝")).toBeTruthy();
  });
});
