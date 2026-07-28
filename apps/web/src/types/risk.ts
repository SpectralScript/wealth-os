export type RiskCheckResultRead = {
  id: string;
  portfolio_id: string;
  risk_rule_id: string | null;
  check_type: string;
  status: string;
  severity: string;
  subject_type: string;
  subject_id: string | null;
  evidence: Record<string, unknown>;
  message: string;
  checked_at: string;
  created_at: string;
};

export type RiskSnapshotCreate = {
  portfolio_id: string;
  target_portfolio_id?: string | null;
  account_ids?: string[];
  dataset_snapshot_id?: string | null;
  as_of: string;
  lookback_days?: number;
  minimum_observations?: number;
};

export type RiskSnapshotContribution = {
  instrument_id: string;
  weight: string;
  annualized_volatility: string;
  variance_contribution: string;
};

export type RiskSnapshotFinding = {
  code: string;
  severity: string;
  message: string;
  instrument_id?: string;
  latest_trade_date?: string;
};

export type FactorRiskContribution = {
  factor_code: string;
  exposure: number;
  marginal_variance: number;
  variance_contribution: number;
};

export type SpecificRiskContribution = {
  instrument_id: string;
  market: string;
  symbol: string;
  weight: number;
  annualized_specific_volatility: number;
  annualized_specific_variance: number;
  specific_variance_contribution: number;
  modeled_variance_contribution: number;
};

export type HistoricalTailAssetContribution = {
  instrument_id: string;
  asset_return: number;
  portfolio_return_contribution: number;
  loss_contribution: number;
};

export type HistoricalTailScenario = {
  trade_date: string;
  portfolio_return: number;
  loss_amount: number;
  asset_contributions: HistoricalTailAssetContribution[];
};

export type HistoricalTailPortfolioRisk = {
  model_version: string;
  confidence_level: number;
  return_semantics: "fixed_weights_daily_rebalanced";
  observation_count: number;
  tail_observation_count: number;
  historical_var_95: number;
  historical_expected_shortfall_95: number;
  worst_daily_return: number;
  worst_daily_loss: number;
  worst_date: string;
  skewness: number | null;
  excess_kurtosis: number | null;
  maximum_drawdown: number;
  maximum_drawdown_loss: number;
  drawdown_peak_date: string;
  drawdown_trough_date: string;
  scenarios: HistoricalTailScenario[];
};

export type HistoricalTailRisk = {
  model_version: string;
  current: HistoricalTailPortfolioRisk;
  target: HistoricalTailPortfolioRisk | null;
};

export type ForwardScenarioPath = {
  scenario_type: "worst_terminal" | "worst_drawdown";
  path_id: number;
  engine: "student_t" | "moving_block_bootstrap";
  horizon_return: number;
  loss_amount: number;
  maximum_drawdown: number;
  daily_returns: number[];
  cumulative_returns: number[];
};

export type ForwardScenarioEngine = {
  engine: "student_t" | "moving_block_bootstrap";
  path_count: number;
  probability_of_loss: number;
  probability_of_loss_over_5_percent: number;
  probability_of_loss_over_10_percent: number;
  median_return: number;
  return_5_percentile: number;
  return_1_percentile: number;
  var_95: number;
  expected_shortfall_95: number;
  var_99: number;
  expected_shortfall_99: number;
  maximum_drawdown_95: number;
  maximum_drawdown_99: number;
  scenarios: ForwardScenarioPath[];
};

export type ForwardScenarioConservative = {
  var_95: number;
  expected_shortfall_95: number;
  var_99: number;
  expected_shortfall_99: number;
  var_95_ratio: number;
  expected_shortfall_95_ratio: number;
  var_99_ratio: number;
  expected_shortfall_99_ratio: number;
  probability_of_loss: number;
  probability_of_loss_over_5_percent: number;
  probability_of_loss_over_10_percent: number;
  maximum_drawdown_95: number;
  maximum_drawdown_99: number;
  selected_engine_95: ForwardScenarioEngine["engine"];
  selected_engine_99: ForwardScenarioEngine["engine"];
};

export type ForwardScenarioPortfolioRisk = {
  model_version: string;
  horizon_days: number;
  paths_per_engine: number;
  total_path_count: number;
  block_length: number;
  student_t_degrees_of_freedom: number;
  drift_assumption: "zero_daily_drift";
  return_semantics: "fixed_weights_daily_rebalanced";
  seed: number;
  engines: ForwardScenarioEngine[];
  conservative: ForwardScenarioConservative;
};

export type ForwardScenarioRisk = {
  model_version: string;
  current: ForwardScenarioPortfolioRisk;
  target: ForwardScenarioPortfolioRisk | null;
};

export type RiskSnapshotRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  target_portfolio_id: string | null;
  as_of: string;
  window_start: string;
  window_end: string;
  lookback_days: number;
  minimum_observations: number;
  observation_count: number;
  model_version: string;
  status: string;
  input_hash: string;
  dataset_snapshot_id?: string | null;
  dataset_release_id?: string | null;
  dataset_read_mode?: "dataset_snapshot" | "legacy_hot_projection";
  dataset_query_summary?: Record<string, unknown>;
  total_equity: string;
  annualized_volatility: string;
  daily_var_95: string;
  daily_expected_shortfall_95: string;
  concentration_hhi: string;
  factor_model_release_id: string | null;
  factor_model_code: string | null;
  factor_risk_status: "not_applicable" | "insufficient" | "ready";
  factor_regression_weight_scheme: string | null;
  factor_categorical_control_statuses: Record<string, string>;
  factor_categorical_control_schemes: Record<string, string>;
  factor_industry_control_status:
    | "not_applicable"
    | "insufficient"
    | "ready";
  factor_industry_classification_scheme: string | null;
  factor_return_observation_count: number;
  factor_annualized_volatility: string | null;
  factor_reference_annualized_volatility: string | null;
  factor_explained_variance_ratio: string | null;
  specific_risk_model_version: string | null;
  specific_risk_status: "not_applicable" | "insufficient" | "ready";
  specific_annualized_volatility: string | null;
  modeled_annualized_volatility: string | null;
  modeled_explained_variance_ratio: string | null;
  portfolio_factor_exposures: Record<string, number>;
  factor_contributions: FactorRiskContribution[];
  specific_contributions: SpecificRiskContribution[];
  factor_covariance: Record<string, Record<string, number>>;
  factor_correlation: Record<string, Record<string, number>>;
  holdings: Array<Record<string, unknown>>;
  contributions: RiskSnapshotContribution[];
  covariance: Record<string, Record<string, number>>;
  correlation: Record<string, Record<string, number>>;
  historical_tail_risk?: HistoricalTailRisk;
  forward_scenario_risk?: ForwardScenarioRisk;
  findings: RiskSnapshotFinding[];
  data_lineage: Record<string, unknown>;
  created_at: string;
};
