export type RiskCheckCreate = {
  portfolio_id: string;
  check_type: string;
  market: string;
  symbol: string;
  side: string;
  quantity: number;
  price: string;
  trade_date: string;
};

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
