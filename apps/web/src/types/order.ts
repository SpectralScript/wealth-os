export type OrderSide = "buy" | "sell";
export type OrderType = "limit" | "market";
export type OrderBrokerType = "simulated" | "paper";
export type OrderEnvironment = "sandbox" | "production";

export type OrderPlanCreate = {
  portfolio_id: string;
  source_type: string;
  source_id?: string | null;
  market: string;
  symbol: string;
  side: OrderSide;
  order_type: OrderType;
  quantity: string;
  limit_price?: string | null;
};

export type OrderPlanRiskCheckRequest = {
  trade_date: string;
};

export type OrderPlanApproveRequest = {
  account_id: string;
  idempotency_key: string;
  warn_reason?: string | null;
  broker_type?: OrderBrokerType;
  environment?: OrderEnvironment;
};

export type OrderPlanRejectRequest = {
  reason: string;
};

export type OrderPlanRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  source_type: string;
  source_id: string | null;
  market: string;
  symbol: string;
  side: OrderSide;
  order_type: OrderType;
  quantity: string;
  limit_price: string | null;
  estimated_amount: string;
  status: string;
  risk_status: string;
  risk_result_id: string | null;
  warn_reason: string | null;
  submitted_at: string | null;
  approved_at: string | null;
  rejected_at: string | null;
  created_at: string;
  updated_at: string;
};

export type OrderRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  account_id: string;
  order_plan_id: string;
  broker_type: string;
  client_order_id: string;
  idempotency_key: string;
  market: string;
  symbol: string;
  side: OrderSide;
  order_type: OrderType;
  quantity: string;
  limit_price: string | null;
  status: string;
  submitted_at: string | null;
  filled_at: string | null;
  canceled_at: string | null;
  rejection_reason: string | null;
  created_at: string;
  updated_at: string;
};

export type TradeRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  account_id: string;
  order_id: string;
  order_plan_id?: string;
  source_type?: string;
  source_id?: string | null;
  broker_type: string;
  execution_id: string;
  market: string;
  symbol: string;
  side: OrderSide;
  quantity: string;
  price: string;
  amount: string;
  fee: string;
  currency: string;
  traded_at: string;
  created_at: string;
};
