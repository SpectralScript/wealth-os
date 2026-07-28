export type BacktestReportRead = {
  id: string;
  backtest_run_id: string;
  metrics: Record<string, string | number>;
  summary: string;
  created_at: string;
};

export type BacktestRunRead = {
  id: string;
  strategy_version_id: string;
  strategy_code: string;
  strategy_version: string;
  name: string;
  status: string;
  market: string;
  universe: Record<string, unknown>;
  start_date: string;
  end_date: string;
  initial_cash: string | number;
  cash: string | number;
  holdings: Record<string, unknown>;
  parameters: Record<string, unknown>;
  fee_model: Record<string, unknown>;
  slippage_model: Record<string, unknown>;
  rule_snapshot: Record<string, unknown>;
  started_at: string;
  finished_at: string | null;
  message: string | null;
  created_at: string;
  report: BacktestReportRead | null;
};

export type BacktestCreate = {
  strategy_code: string;
  version: string;
  market: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  initial_cash: string;
  fee_model: Record<string, string>;
  slippage_model: Record<string, string>;
  corporate_action_dataset_snapshot_id?: string | null;
  corporate_action_dataset_release_alias?: "research";
};

export type PythonBacktestCreate = {
  name: string;
  code: string;
  market: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  initial_cash: string;
  data_items: string[];
  dataset_snapshot_id?: string | null;
  dataset_release_alias?: "research" | null;
  parameters: Record<string, unknown>;
};

export type PythonBacktestParameterScanCreate = PythonBacktestCreate & {
  parameter_grid: Record<string, unknown[]>;
  sort_metric: string;
};

export type PythonVectorizedParameterScanCreate =
  PythonBacktestParameterScanCreate & {
    shortlist_size: number;
  };

export type PythonStrategyValidationCreate =
  PythonBacktestParameterScanCreate & {
    training_days: number;
    test_days: number;
    step_days: number;
    minimum_folds: number;
    anchored_training: boolean;
    cost_multipliers: number[];
  };

export type QlibWorkflowSegmentCreate = {
  start_date: string;
  end_date: string;
};

export type QlibWorkflowCreate = {
  name: string;
  market: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  train: QlibWorkflowSegmentCreate;
  valid: QlibWorkflowSegmentCreate;
  test: QlibWorkflowSegmentCreate;
  model: "linear_ridge" | "lightgbm";
  model_parameters: Record<string, string | number | boolean>;
  feature_set: "wealthquant_price_volume_v1";
  label_horizon_sessions: number;
  purge_sessions: number;
  seed: number;
  data_items: ["cn_a_daily_bars"];
  dataset_snapshot_id?: string | null;
  dataset_release_alias?: "research" | null;
};

export type QlibWorkflowSegmentRead = {
  configured_start?: string;
  configured_end?: string;
  observed_start?: string;
  observed_end?: string;
  trading_date_count?: number;
  row_count?: number;
  required_sessions?: number;
  label_horizon_sessions?: number;
  train_valid_observed_sessions?: number;
  valid_test_observed_sessions?: number;
};

export type QlibWorkflowFindingRead = {
  rule_code: string;
  category: string;
  severity: "info" | "warning" | "blocking";
  status: "passed" | "warning" | "review" | "blocked";
  actual: unknown;
  threshold: unknown;
  message: string;
};

export type QlibWorkflowRead = {
  id: string;
  name: string;
  status: string;
  engine: "microsoft_qlib_native_v0.9.7";
  contract: "wealthquant.qlib-native-workflow.v1";
  market: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  data_items: string[];
  data_dependencies: PythonBacktestDataDependencyRead[];
  model: "linear_ridge" | "lightgbm";
  model_parameters: Record<string, unknown>;
  feature_set: "wealthquant_price_volume_v1";
  feature_definitions: Array<{
    code: string;
    name: string;
    formula: string;
  }>;
  label_definition: Record<string, unknown>;
  segments: Record<string, QlibWorkflowSegmentRead>;
  metrics: Record<string, unknown>;
  qlib_recorder: {
    experiment_id?: string;
    recorder_id?: string;
    experiment_name?: string;
    status?: string;
    artifacts?: string[];
    workflow_components?: string[];
    tracking_backend?: string;
    tracking_export?: string;
    qlib_version?: string;
  };
  model_state: Record<string, unknown>;
  records: PythonBacktestRecordRead[];
  findings: QlibWorkflowFindingRead[];
  promotion_eligible: false;
  summary: string;
  disclosure: string;
};

export type PythonBacktestEquityPointRead = {
  trade_date: string;
  cash: string | number;
  market_value: string | number;
  total_equity: string | number;
  daily_return: string | number;
  positions: Record<string, unknown>;
  cumulative_return?: string | number;
  drawdown?: string | number;
  benchmark_equity?: string | number | null;
  benchmark_cumulative_return?: string | number | null;
};

export type PythonBacktestTradeRead = {
  trade_date: string;
  market: string;
  symbol: string;
  side: "buy" | "sell" | string;
  price: string | number;
  quantity: number;
  gross_amount: string | number;
  commission: string | number;
  slippage_bps: string | number;
  reason: string;
};

export type PythonBacktestRecordRead = {
  trade_date: string;
  values: Record<string, unknown>;
};

export type PythonTargetWeightSignalRead = {
  decision_date: string;
  execution_date: string | null;
  market: string;
  symbol: string;
  target_weight: string | number;
  phase: string;
  reason: string;
};

export type PythonBacktestDataDependencyRead = {
  data_item_code: string;
  status: string;
  record_count: number;
  latest_observed_at: string | null;
  coverage: Record<string, unknown>;
  message: string;
};

export type PythonBacktestRunRead = {
  id: string;
  name: string;
  status: string;
  engine: string;
  market: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  initial_cash: string | number;
  final_cash: string | number;
  final_equity: string | number;
  parameters: Record<string, unknown>;
  data_items: string[];
  data_dependencies: PythonBacktestDataDependencyRead[];
  metrics: Record<string, string | number>;
  summary: string;
  equity: PythonBacktestEquityPointRead[];
  trades: PythonBacktestTradeRead[];
  records: PythonBacktestRecordRead[];
  target_weight_signals: PythonTargetWeightSignalRead[];
};

export type PythonBacktestParameterScanCandidateRead = {
  rank: number;
  parameters: Record<string, unknown>;
  metrics: Record<string, string | number>;
  summary: string;
  run: PythonBacktestRunRead;
};

export type PythonBacktestParameterScanRead = {
  id: string;
  name: string;
  status: string;
  sort_metric: string;
  candidate_count: number;
  best_parameters: Record<string, unknown>;
  data_items: string[];
  summary: string;
  results: PythonBacktestParameterScanCandidateRead[];
};

export type PythonStrategyValidationFindingRead = {
  rule_code: string;
  category: string;
  severity: "info" | "blocking";
  status: "passed" | "blocked";
  actual: string | number | null;
  threshold: string | number;
  message: string;
  policy_version: string;
};

export type PythonEngineComparisonFoldRead = {
  contract: string;
  status: "passed" | "blocked" | "unsupported";
  canonical_engine: string;
  candidate_engine: string;
  candidate_package: string;
  candidate_version: string;
  replay_mode: string;
  event_trade_count: number;
  candidate_order_count: number;
  event_final_equity: string | number;
  candidate_final_equity: string | number | null;
  differences: Record<string, string | number>;
  tolerances: Record<string, string | number>;
  checks: Record<string, boolean>;
  unsupported_reasons: string[];
  disclosure: string;
};

export type PythonVectorizedSignalComparisonRead = {
  contract: string;
  status: "passed" | "blocked";
  expected_signal_count: number;
  event_signal_count: number;
  matched_signal_count: number;
  maximum_absolute_weight_difference: string | number;
  missing_signals: string[];
  unexpected_signals: string[];
  invalid_phase_signals: string[];
  duplicate_signals: string[];
  tolerance: string | number;
  disclosure: string;
};

export type PythonPointInTimeAuditRead = {
  contract: string;
  status: "passed" | "blocked";
  audited_date_count: number;
  total_date_count: number;
  maximum_absolute_difference: string | number;
  mismatch_dates: string[];
  tolerance: string | number;
  disclosure: string;
};

export type PythonVectorizedParameterScanCandidateRead = {
  fast_rank: number;
  exact_rank: number | null;
  parameters: Record<string, unknown>;
  vector_metrics: Record<string, string | number>;
  event_metrics: Record<string, string | number> | null;
  event_run: PythonBacktestRunRead | null;
  signal_comparison: PythonVectorizedSignalComparisonRead | null;
};

export type PythonVectorizedParameterScanRead = {
  id: string;
  name: string;
  status: string;
  engine: "vectorbt-target-weight-scan-v1";
  contract: "wealthquant-vectorized-target-weights-v1";
  market: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  initial_cash: string | number;
  data_items: string[];
  data_dependencies: PythonBacktestDataDependencyRead[];
  parameters: Record<string, unknown>;
  parameter_grid: Record<string, unknown[]>;
  sort_metric: string;
  shortlist_size: number;
  candidate_count: number;
  exact_candidate_count: number;
  best_parameters: Record<string, unknown>;
  cost_model: {
    fast_stage: Record<string, string | number>;
    exact_stage: Record<string, string | number>;
  };
  point_in_time_audit: PythonPointInTimeAuditRead;
  signal_comparison: PythonVectorizedSignalComparisonRead;
  order_replay: PythonEngineComparisonFoldRead;
  contract_status: "passed" | "blocked";
  promotion_eligible: false;
  findings: Array<{
    code: string;
    severity: "info" | "warning" | "blocking";
    message: string;
  }>;
  selected_target_weights: Array<{
    signal_date: string;
    weights: Record<string, string | number | null>;
  }>;
  results: PythonVectorizedParameterScanCandidateRead[];
  summary: string;
  disclosure: string;
};

export type PythonEngineComparisonRead = {
  contract: string;
  status: "passed" | "blocked";
  canonical_engine: string;
  candidate_engine: string;
  candidate_package: string;
  candidate_version: string;
  replay_mode: string;
  fold_count: number;
  compared_fold_count: number;
  passed_fold_count: number;
  blocked_fold_count: number;
  event_trade_count: number;
  candidate_order_count: number;
  maximum_differences: Record<string, string | number>;
  tolerances: Record<string, string | number>;
  unsupported_reasons: string[];
  folds: PythonEngineComparisonFoldRead[];
  disclosure: string;
};

export type PythonStrategyValidationFoldRead = {
  fold: number;
  training_start: string;
  training_end: string;
  test_start: string;
  test_end: string;
  selected_parameters: Record<string, unknown>;
  training_metrics: Record<string, string | number>;
  test_metrics: Record<string, string | number>;
  cost_stress_metrics: Record<
    string,
    Record<string, string | number>
  >;
  engine_comparison: PythonEngineComparisonFoldRead;
};

export type PythonStrategyValidationRead = {
  id: string;
  name: string;
  status: string;
  engine:
    | "wealthquant-walk-forward-validation-v1"
    | "wealthquant-walk-forward-validation-v2";
  market: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  initial_cash: string | number;
  data_items: string[];
  data_dependencies: PythonBacktestDataDependencyRead[];
  parameters: Record<string, unknown>;
  parameter_grid: Record<string, unknown[]>;
  sort_metric: string;
  training_days: number;
  test_days: number;
  step_days: number;
  minimum_folds: number;
  anchored_training: boolean;
  cost_multipliers: Array<string | number>;
  fold_count: number;
  aggregate_metrics: Record<string, string | number | null>;
  cost_stress: Array<{
    multiplier: string;
    label: string;
    metrics: Record<string, string | number | null>;
  }>;
  parameter_stability: {
    model_version: string;
    score: string | number;
    fold_count: number;
    parameters: Array<{
      parameter: string;
      selected_values: unknown[];
      mode: unknown;
      mode_share: string | number;
      unique_count: number;
    }>;
  };
  engine_comparison: PythonEngineComparisonRead;
  acceptance_status: "ready" | "blocked";
  findings: PythonStrategyValidationFindingRead[];
  folds: PythonStrategyValidationFoldRead[];
  summary: string;
};

export type BacktestEquityPointRead = {
  id: string;
  backtest_run_id: string;
  trade_date: string;
  cash: string | number;
  market_value: string | number;
  total_equity: string | number;
  daily_return: string | number;
  drawdown: string | number;
  positions: Record<string, unknown>;
  created_at: string;
};

export type BacktestTradeRead = {
  id: string;
  backtest_run_id: string;
  market: string;
  symbol: string;
  side: "buy" | "sell" | string;
  trade_date: string;
  price: string | number;
  quantity: number;
  gross_amount: string | number;
  fee: string | number;
  slippage: string | number;
  net_amount: string | number;
  reason: string;
  signal_id: string | null;
  created_at: string;
};
