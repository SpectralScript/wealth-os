export type PortfolioRead = {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  base_currency: string;
  status: string;
  created_at: string;
  updated_at: string;
};

export type PortfolioSetupCreate = {
  name: string;
  description?: string | null;
  account_name: string;
  base_currency: string;
  initial_cash: string;
};

export type PortfolioAccountRead = {
  id: string;
  portfolio_id: string;
  name: string;
  account_type: string;
  currency: string;
  cash_balance: string;
  available_cash: string;
  created_at: string;
  updated_at: string;
};

export type PortfolioAccountCreate = {
  name: string;
  currency: "CNY" | "HKD" | "USD";
  initial_cash: string;
};

export type PortfolioSetupRead = {
  portfolio: PortfolioRead;
  account: PortfolioAccountRead;
};

export type PortfolioSummaryRead = {
  portfolio_id: string;
  base_currency: string;
  cash_balance: string;
  available_cash: string;
  market_value: string;
  total_equity: string;
  position_count: number;
  market_exposure: Record<string, string>;
  industry_exposure: Record<string, string>;
};

export type PositionRead = {
  id: string;
  portfolio_id: string;
  account_id: string;
  instrument_id: string | null;
  market: string;
  symbol: string;
  quantity: string;
  available_quantity: string;
  average_cost: string;
  last_price: string;
  market_value: string;
  industry: string | null;
  updated_at: string;
  created_at: string;
};

export type PositionLotRead = {
  id: string;
  portfolio_id: string;
  account_id: string;
  instrument_id: string;
  opened_by_trade_id: string | null;
  source_type: string;
  source_id: string | null;
  strategy_id: string | null;
  strategy_version_id: string | null;
  strategy_run_id: string | null;
  strategy_code: string | null;
  strategy_version: string | null;
  opened_at: string;
  original_quantity: string;
  remaining_quantity: string;
  unit_cost: string;
  original_cost_basis: string;
  remaining_cost_basis: string;
  currency: string;
  status: string;
  provenance: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};
