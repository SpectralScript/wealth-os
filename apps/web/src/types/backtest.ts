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
