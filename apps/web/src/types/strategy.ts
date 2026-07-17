export type StrategyVersionRead = {
  id: string;
  strategy_id: string;
  version: string;
  parameters: Record<string, unknown>;
  description: string | null;
  language: string;
  source_code: string | null;
  runtime: string;
  data_items: string[];
  is_active: boolean;
  created_at: string;
};

export type PythonStrategyCreate = {
  code: string;
  name: string;
  description: string | null;
  version: string;
  source_code: string;
  parameters: Record<string, unknown>;
  data_items: string[];
};

export type StrategyRead = {
  id: string;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
  current_version: StrategyVersionRead | null;
};

export type SignalRead = {
  id: string;
  strategy_version_id: string;
  strategy_run_id: string;
  strategy_code: string;
  strategy_version: string;
  market: string;
  symbol: string;
  signal_date: string;
  signal_type: string;
  direction: "buy" | "sell" | string;
  confidence: string | number;
  status: "active" | "expired" | "dismissed" | string;
  reason: string;
  expires_at: string | null;
  details: Record<string, unknown>;
  created_at: string;
};

export type StrategyRunRead = {
  id: string;
  strategy_version_id: string;
  strategy_code: string;
  strategy_version: string;
  run_type: string;
  status: string;
  universe: Record<string, unknown>;
  start_date: string | null;
  end_date: string | null;
  started_at: string;
  finished_at: string | null;
  message: string | null;
  created_at: string;
};
