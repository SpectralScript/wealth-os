export type DailyReviewCreate = {
  portfolio_id: string;
  review_date: string;
  market_summary?: string | null;
  discipline_score?: number | null;
  mood_score?: number | null;
  key_decisions?: string[] | null;
  action_items?: string[] | null;
};

export type DailyReviewRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  review_date: string;
  market_summary: string | null;
  discipline_score: number | null;
  mood_score: number | null;
  key_decisions: string[];
  action_items: string[];
  created_at: string;
  updated_at: string;
};

export type TradeReviewCreate = {
  trade_id: string;
  review_date: string;
  thesis?: string | null;
  execution_notes?: string | null;
  outcome: string;
  lessons?: string[] | null;
};

export type TradeReviewRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  trade_id: string;
  review_date: string;
  thesis: string | null;
  execution_notes: string | null;
  outcome: string;
  lessons: string[];
  created_at: string;
  updated_at: string;
};

export type MistakeReviewCreate = {
  portfolio_id: string;
  trade_review_id?: string | null;
  mistake_type: string;
  severity: string;
  description: string;
  root_cause?: string | null;
  prevention?: string | null;
  occurred_on: string;
};

export type PerformanceDailyRead = {
  id: string;
  portfolio_id: string;
  performance_date: string;
  attribution_type: string;
  status: string;
  model_version: string;
  input_hash: string;
  dataset_snapshot_id: string | null;
  dataset_release_id: string | null;
  dataset_read_mode: "dataset_snapshot" | "data_platform_release";
  dataset_query_summary: Record<string, unknown>;
  generation: number;
  beginning_equity: string;
  ending_equity: string;
  cash_flow: string;
  realized_pnl: string;
  unrealized_pnl: string;
  fee: string;
  return_rate: string;
  attribution: Record<string, unknown>;
  data_lineage: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type PerformanceDailyRebuild = {
  portfolio_id: string;
  performance_date: string;
  dataset_snapshot_id?: string | null;
};

export type LedgerSnapshotRead = {
  id: string;
  portfolio_id: string;
  snapshot_date: string;
  status: string;
  model_version: string;
  input_hash: string;
  generation: number;
  base_currency: string;
  account_count: number;
  position_count: number;
  lot_count: number;
  fx_rate_count: number;
  data_lineage: Record<string, unknown>;
  created_at: string;
};

export type LedgerSnapshotCapture = {
  portfolio_id: string;
  snapshot_date: string;
};

export type PerformanceAnalyticsPoint = {
  performance_date: string;
  ending_equity: string;
  cash_flow: string;
  net_pnl: string;
  daily_return: string;
  cumulative_return: string;
  drawdown: string;
  benchmark_close: string | null;
  benchmark_daily_return: string | null;
  benchmark_cumulative_return: string | null;
  excess_cumulative_return: string | null;
};

export type PerformanceMonthlyReturn = {
  year: number;
  month: number;
  observation_count: number;
  return_rate: string;
  net_pnl: string;
  cash_flow: string;
};

export type PerformanceDimensionAttribution = {
  key: string;
  net_pnl: string;
  fee: string;
  gross_pnl: string;
  gross_pnl_share: string | null;
  observation_count: number;
  instrument_count: number;
};

export type PerformanceFactorModelRelease = {
  id: string;
  model_code: string;
  name: string;
  version: string;
  known_at: string;
  source_hash: string;
  factor_return_model_version: string | null;
  industry_control_status: string;
  categorical_control_statuses: Record<string, string>;
  used: boolean;
};

export type PerformanceFactorContribution = {
  code: string;
  name: string;
  return_contribution: string;
  activity_share: string | null;
  observation_count: number;
};

export type PerformanceCategoricalControlContribution =
  PerformanceFactorContribution & {
    control_code: string;
    control_name: string;
    category_code: string;
    category_name: string;
  };

export type PerformanceFactorDailyPoint = {
  performance_date: string;
  status: string;
  release_id: string | null;
  release_model_code: string | null;
  total_return: string;
  factor_return_contribution: string;
  industry_return_contribution: string;
  categorical_control_return_contribution: string;
  intercept_return_contribution: string;
  residual_return_contribution: string;
  instrument_coverage_ratio: string;
};

export type PerformanceFactorAttribution = {
  status: "ready" | "partial" | "insufficient" | "not_configured" | "empty";
  findings: string[];
  model_version: string;
  attribution_mode: string;
  methodology: string;
  observation_count: number;
  configured_observation_count: number;
  covered_observation_count: number;
  uncovered_observation_count: number;
  coverage_ratio: string;
  average_instrument_coverage_ratio: string | null;
  model_releases: PerformanceFactorModelRelease[];
  factor_contributions: PerformanceFactorContribution[];
  industry_contributions: PerformanceFactorContribution[];
  categorical_control_contributions: PerformanceCategoricalControlContribution[];
  intercept_contribution: string | null;
  residual_contribution: string | null;
  total_linked_return: string | null;
  reconciliation_difference: string | null;
  daily_points: PerformanceFactorDailyPoint[];
};

export type PerformanceBrinsonIndustryContribution = {
  industry: string;
  allocation_effect: string;
  selection_effect: string;
  interaction_effect: string;
  total_effect: string;
  observation_count: number;
};

export type PerformanceBrinsonDailyPoint = {
  performance_date: string;
  status: string;
  composition_date: string | null;
  portfolio_return: string;
  benchmark_return: string | null;
  active_return: string | null;
  allocation_effect: string;
  selection_effect: string;
  interaction_effect: string;
  residual_effect: string;
  portfolio_weight_coverage: string;
  benchmark_weight_coverage: string;
  industries: Record<string, Record<string, string>>;
};

export type PerformanceBrinsonAttribution = {
  status: "ready" | "partial" | "insufficient" | "not_configured" | "empty";
  findings: string[];
  model_version: string;
  methodology: string;
  classification_scheme: string;
  benchmark_symbol: string | null;
  observation_count: number;
  covered_observation_count: number;
  coverage_ratio: string;
  portfolio_return: string | null;
  benchmark_return: string | null;
  active_return: string | null;
  allocation_effect: string | null;
  selection_effect: string | null;
  interaction_effect: string | null;
  residual_effect: string | null;
  reconciliation_difference: string | null;
  industry_contributions: PerformanceBrinsonIndustryContribution[];
  daily_points: PerformanceBrinsonDailyPoint[];
  data_lineage: Record<string, unknown>;
};

export type PerformanceXirrCashFlow = {
  event_type: "opening_valuation" | "external_cash_flow" | "closing_valuation";
  occurred_at: string;
  amount_base: string;
  movement_id: string | null;
  movement_type: string | null;
  currency: string;
  original_amount: string | null;
  timing_source: "valuation_boundary" | "occurred_at" | "date_midpoint_assumption";
  fx_rate: string;
  fx_rate_record_id: string | null;
};

export type PerformanceXirrAnalysis = {
  status: "ready" | "estimated" | "insufficient" | "no_solution" | "multiple_solutions" | "empty";
  findings: string[];
  model_version: string;
  annualized_return: string | null;
  root_count: number;
  start_at: string | null;
  end_at: string | null;
  period_days: string;
  external_cash_flow_count: number;
  precise_time_count: number;
  assumed_time_count: number;
  closing_fx_estimate_count: number;
  timing_coverage_ratio: string | null;
  cash_flows: PerformanceXirrCashFlow[];
};

export type PerformanceAnalyticsRead = {
  portfolio_id: string;
  start: string;
  end: string;
  status: "ready" | "partial" | "empty";
  findings: string[];
  model_version: string;
  observation_count: number;
  excluded_observation_count: number;
  twr_return: string;
  annualized_return: string | null;
  annualized_volatility: string | null;
  maximum_drawdown: string;
  current_drawdown: string;
  drawdown_peak_date: string | null;
  drawdown_trough_date: string | null;
  drawdown_recovery_date: string | null;
  drawdown_recovery_days: number | null;
  current_drawdown_duration_days: number;
  money_weighted_return: string | null;
  money_weighted_method: string;
  net_external_cash_flow: string;
  xirr: PerformanceXirrAnalysis;
  best_day_return: string | null;
  worst_day_return: string | null;
  positive_day_ratio: string | null;
  top_5_positive_return_concentration: string | null;
  benchmark_policy_id: string | null;
  benchmark_policy_version: number | null;
  benchmark_instrument_id: string | null;
  benchmark_market: string | null;
  benchmark_symbol: string | null;
  benchmark_return: string | null;
  excess_return: string | null;
  tracking_error: string | null;
  information_ratio: string | null;
  benchmark_observation_count: number;
  monthly_returns: PerformanceMonthlyReturn[];
  market_attribution: PerformanceDimensionAttribution[];
  industry_attribution: PerformanceDimensionAttribution[];
  currency_attribution: PerformanceDimensionAttribution[];
  brinson_attribution: PerformanceBrinsonAttribution;
  factor_attribution: PerformanceFactorAttribution;
  points: PerformanceAnalyticsPoint[];
};

export type MistakeReviewRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  trade_review_id: string | null;
  mistake_type: string;
  severity: string;
  description: string;
  root_cause: string | null;
  prevention: string | null;
  occurred_on: string;
  created_at: string;
  updated_at: string;
};

export type ReviewOverviewRead = {
  portfolio_id: string;
  start: string;
  end: string;
  daily_review_count: number;
  trade_count: number;
  trade_review_count: number;
  mistake_count: number;
  open_action_item_count: number;
  latest_performance_date: string | null;
  latest_return_rate: string;
  total_return_rate: string;
  total_realized_pnl: string;
  total_unrealized_pnl: string;
  total_fee: string;
  net_pnl: string;
};

export type MonthlyReviewGenerate = {
  portfolio_id: string;
  year: number;
  month: number;
};

export type MonthlyReviewRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  year: number;
  month: number;
  summary: string | null;
  performance_summary: Record<string, unknown>;
  attribution_summary: Record<string, unknown>;
  mistake_summary: Record<string, unknown>;
  action_items: string[];
  created_at: string;
  updated_at: string;
};

export type ReviewWorkspaceOverviewRead = {
  projection_version: "v1";
  cache_key: string;
  as_of: string;
  workspace: "overview" | "journal" | "trades" | "performance";
  findings: string[];
  selected_portfolio_id: string | null;
  portfolios: PortfolioRead[];
  overview: ReviewOverviewRead | null;
  daily_reviews: DailyReviewRead[];
  trades: TradeRead[];
  trade_reviews: TradeReviewRead[];
  mistake_reviews: MistakeReviewRead[];
  performance_items: PerformanceDailyRead[];
  monthly_reviews: MonthlyReviewRead[];
  performance_analytics: PerformanceAnalyticsRead | null;
  ledger_snapshots: LedgerSnapshotRead[];
};
import type { TradeRead } from "./order";
import type { PortfolioRead } from "./portfolio";
