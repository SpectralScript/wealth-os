export type TargetPositionInput = {
  market: string;
  symbol: string;
  target_weight: string;
  rationale?: string | null;
};

export type TargetPortfolioCreate = {
  portfolio_id: string;
  name: string;
  as_of: string;
  source_type?: string;
  source_id?: string | null;
  cash_target_weight: string;
  rationale?: string | null;
  positions: TargetPositionInput[];
};

export type TargetPositionRead = {
  id: string;
  target_portfolio_id: string;
  instrument_id: string;
  market: string;
  symbol: string;
  currency: string | null;
  industry: string | null;
  industry_classification_scheme: string | null;
  industry_classification_record_id: string | null;
  industry_exposures: Record<string, string>;
  industry_lookthrough: Record<string, unknown>;
  target_weight: string;
  rationale: string | null;
  strategy_contributions: TargetStrategyContributionRead[];
  factor_exposures: TargetPositionFactorExposureRead[];
  created_at: string;
};

export type TargetPositionFactorExposureRead = {
  id: string;
  target_position_id: string;
  factor_exposure_record_id: string;
  factor_code: string;
  model_code: string;
  exposure: string;
  created_at: string;
};

export type TargetStrategyContributionRead = {
  id: string;
  target_portfolio_id: string;
  target_position_id: string;
  strategy_id: string;
  strategy_version_id: string;
  strategy_run_id: string | null;
  strategy_code: string;
  strategy_version: string;
  sleeve_weight: string;
  instrument_weight: string;
  contribution_weight: string;
  rationale: string | null;
  created_at: string;
};

export type TargetPortfolioRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  investment_policy_id: string | null;
  risk_budget_id: string | null;
  name: string;
  version: number;
  as_of: string;
  status: string;
  source_type: string;
  source_id: string | null;
  cash_target_weight: string;
  rationale: string | null;
  input_snapshot: Record<string, unknown>;
  positions: TargetPositionRead[];
  strategy_contributions: TargetStrategyContributionRead[];
  created_at: string;
  updated_at: string;
};

export type MultiStrategyTargetCreate = {
  portfolio_id: string;
  name: string;
  as_of: string;
  cash_target_weight: string;
  rationale?: string | null;
  sleeves: Array<{
    strategy_version_id: string;
    strategy_run_id?: string | null;
    allocation_weight: string;
    positions: Array<{
      market: string;
      symbol: string;
      instrument_weight: string;
      rationale?: string | null;
    }>;
  }>;
};

export type RebalanceCalculateRequest = {
  account_id?: string | null;
  account_ids: string[];
  dataset_snapshot_id?: string | null;
  min_trade_weight: string;
  expires_in_days: number;
};

export type RebalanceApproveRequest = {
  expected_review_version: number;
  note?: string | null;
};

export type RebalanceBatchApproveRequest = {
  items: Array<{
    proposal_id: string;
    expected_review_version: number;
    note?: string | null;
  }>;
};

export type RebalanceRejectRequest = {
  expected_review_version: number;
  reason: string;
};

export type RebalanceAdjustRequest = {
  expected_review_version: number;
  reason: string;
  legs: Array<{
    leg_id: string;
    suggested_quantity: string;
  }>;
};

export type RebalanceLegRead = {
  id: string;
  proposal_id: string;
  account_id?: string;
  instrument_id: string;
  order_plan_id: string | null;
  market: string;
  symbol: string;
  currency?: string;
  fx_rate?: string;
  side: string;
  status: string;
  current_quantity: string;
  available_quantity: string;
  recommended_quantity: string;
  suggested_quantity: string;
  recommendation_status: string;
  recommendation_reason: string | null;
  current_weight: string;
  target_weight: string;
  reference_price: string;
  current_value: string;
  target_value: string;
  delta_value: string;
  estimated_amount: string;
  estimated_execution_price: string;
  estimated_fee: string;
  estimated_fee_breakdown?: FeeBreakdownItem[];
  estimated_slippage: string;
  estimated_net_cash_effect: string;
  execution_constraints: Record<string, unknown>;
  lot_size: number;
  reason: string | null;
  created_at: string;
  updated_at: string;
};

export type RebalanceAdjustmentRead = {
  id: string;
  proposal_id: string;
  version: number;
  reason: string;
  changes: Array<Record<string, unknown>>;
  created_by_user_id: string;
  created_at: string;
};

export type RebalanceFxRequirementRead = {
  id: string;
  proposal_id: string;
  source_account_id: string;
  destination_account_id: string;
  source_currency: string;
  destination_currency: string;
  required_destination_amount: string;
  estimated_source_sell_amount: string;
  reference_rate: string;
  fx_rate_record_id: string;
  status: "required" | "planned" | "settled";
  fx_conversion_plan_id: string | null;
  evidence: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type RebalanceProposalRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  account_id: string;
  account_ids?: string[];
  target_portfolio_id: string;
  investment_policy_id: string | null;
  risk_budget_id: string | null;
  dataset_snapshot_id?: string | null;
  dataset_release_id?: string | null;
  dataset_read_mode?: string;
  dataset_query_summary?: Record<string, unknown>;
  market_state_dataset_refs?: Record<string, unknown>;
  as_of: string;
  base_currency?: string;
  status: string;
  review_version: number;
  generation: number;
  min_trade_weight: string;
  total_equity: string;
  available_cash: string;
  gross_buy_amount: string;
  gross_sell_amount: string;
  estimated_fee_amount: string;
  estimated_slippage_amount: string;
  estimated_net_cash_change: string;
  current_stress_loss: string;
  target_stress_loss: string;
  max_position_stress_contribution: string;
  estimated_turnover: string;
  blocking_reason: string | null;
  approval_note: string | null;
  rejection_reason: string | null;
  input_hash: string;
  input_snapshot: Record<string, unknown>;
  expires_at: string;
  approved_at: string | null;
  rejected_at: string | null;
  converted_at: string | null;
  legs: RebalanceLegRead[];
  adjustments: RebalanceAdjustmentRead[];
  fx_requirements?: RebalanceFxRequirementRead[];
  created_at: string;
  updated_at: string;
};

export type FeeBreakdownItem = {
  code: string;
  name: string;
  category: "commission" | "tax";
  basis: string;
  amount: string;
};

export type TransactionFeeComponent = {
  code: string;
  name: string;
  category: "commission" | "tax";
  sides: Array<"buy" | "sell">;
  basis: "notional" | "quantity";
  rate: string;
  minimum: string;
  maximum: string;
  rounding_increment: string;
  rounding_mode: "half_up" | "ceiling";
};

export type TransactionCostProfile = {
  market: string;
  model_version?: "transaction-cost-v1" | "transaction-cost-v2" | null;
  currency?: string | null;
  commission_bps: string;
  min_commission: string;
  commission_per_unit?: string;
  max_commission?: string;
  commission_rounding_increment?: string;
  commission_rounding_mode?: "half_up" | "ceiling";
  buy_tax_bps: string;
  sell_tax_bps: string;
  slippage_bps: string;
  effective_from?: string | null;
  source_as_of?: string | null;
  source_urls?: string[];
  fee_components?: TransactionFeeComponent[] | null;
};

export type InvestmentPolicyCreate = {
  portfolio_id: string;
  name: string;
  effective_from: string;
  allowed_markets: string[];
  min_cash_weight: string;
  max_cash_weight: string;
  max_position_weight: string;
  max_turnover: string;
  min_trade_weight: string;
  benchmark_market?: string | null;
  benchmark_symbol?: string | null;
  transaction_costs: TransactionCostProfile[];
  rationale?: string | null;
};

export type InvestmentPolicyRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  name: string;
  version: number;
  status: string;
  effective_from: string;
  allowed_markets: string[];
  min_cash_weight: string;
  max_cash_weight: string;
  max_position_weight: string;
  max_turnover: string;
  min_trade_weight: string;
  benchmark_instrument_id: string | null;
  benchmark_market: string | null;
  benchmark_symbol: string | null;
  transaction_costs: TransactionCostProfile[];
  rationale: string | null;
  created_at: string;
  updated_at: string;
};

export type MarketShock = {
  market: string;
  shock: string;
};

export type FactorLimit = {
  factor_code: string;
  minimum: string | null;
  maximum: string | null;
};

export type RiskBudgetCreate = {
  portfolio_id: string;
  name: string;
  effective_from: string;
  max_portfolio_stress_loss: string;
  max_position_stress_contribution: string;
  enforce_covariance_risk: boolean;
  max_annualized_volatility: string;
  max_daily_var_ratio: string;
  max_concentration_hhi: string;
  enforce_exposure_limits: boolean;
  max_industry_weight: string;
  max_currency_weight: string;
  industry_classification_scheme: string;
  enforce_factor_limits: boolean;
  factor_model_code: string;
  factor_exposure_max_age_days: number;
  factor_limits: FactorLimit[];
  enforce_liquidity: boolean;
  liquidity_lookback_days: number;
  max_daily_participation: string;
  max_position_exit_days: string;
  market_shocks: MarketShock[];
  rationale?: string | null;
};

export type RiskBudgetRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  name: string;
  version: number;
  status: string;
  effective_from: string;
  max_portfolio_stress_loss: string;
  max_position_stress_contribution: string;
  enforce_covariance_risk: boolean;
  max_annualized_volatility: string;
  max_daily_var_ratio: string;
  max_concentration_hhi: string;
  enforce_exposure_limits: boolean;
  max_industry_weight: string;
  max_currency_weight: string;
  industry_classification_scheme: string;
  enforce_factor_limits: boolean;
  factor_model_code: string;
  factor_exposure_max_age_days: number;
  factor_limits: FactorLimit[];
  enforce_liquidity: boolean;
  liquidity_lookback_days: number;
  max_daily_participation: string;
  max_position_exit_days: string;
  market_shocks: MarketShock[];
  rationale: string | null;
  created_at: string;
  updated_at: string;
};
