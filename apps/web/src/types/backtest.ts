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
  parameters: Record<string, unknown>;
};

export type PythonBacktestParameterScanCreate = PythonBacktestCreate & {
  parameter_grid: Record<string, unknown[]>;
  sort_metric: string;
};

export type PythonBacktestEquityPointRead = {
  trade_date: string;
  cash: string | number;
  market_value: string | number;
  total_equity: string | number;
  daily_return: string | number;
  positions: Record<string, unknown>;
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
