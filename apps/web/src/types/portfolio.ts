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

export type PortfolioSummaryRead = {
  portfolio_id: string;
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
