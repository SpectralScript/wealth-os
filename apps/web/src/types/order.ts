import type { FeeBreakdownItem } from "./rebalance";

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
  dataset_snapshot_id?: string | null;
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

export type OrderCancelRequest = {
  reason: string;
};

export type SimulatedFillRequest = {
  quantity?: string | null;
};

export type OrderPlanRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  planned_account_id?: string | null;
  source_type: string;
  source_id: string | null;
  instrument_id: string | null;
  dataset_snapshot_id?: string | null;
  dataset_release_id?: string | null;
  dataset_read_mode?: string;
  dataset_query_summary?: Record<string, unknown>;
  market_state_dataset_refs?: Record<string, unknown>;
  market: string;
  symbol: string;
  side: OrderSide;
  order_type: OrderType;
  quantity: string;
  limit_price: string | null;
  estimated_amount: string;
  cost_model_version: string;
  cost_profile: Record<string, unknown>;
  ownership_allocation?: Array<Record<string, unknown>>;
  estimated_execution_price: string;
  estimated_gross_amount: string;
  estimated_commission: string;
  estimated_tax: string;
  estimated_fee: string;
  estimated_fee_breakdown?: FeeBreakdownItem[];
  estimated_slippage: string;
  estimated_net_cash_effect: string;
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
  environment?: string;
  client_order_id: string;
  idempotency_key: string;
  broker_order_id?: string | null;
  broker_status?: string | null;
  broker_last_event_at?: string | null;
  instrument_id: string | null;
  market: string;
  symbol: string;
  side: OrderSide;
  order_type: OrderType;
  quantity: string;
  filled_quantity: string;
  remaining_quantity: string;
  average_fill_price: string;
  limit_price: string | null;
  status: string;
  reserved_cash: string;
  reserved_quantity: string;
  reservation_status: string;
  reserved_at: string | null;
  reservation_released_at: string | null;
  submitted_at: string | null;
  filled_at: string | null;
  canceled_at: string | null;
  cancel_requested_at?: string | null;
  cancel_request_reason?: string | null;
  broker_cancel_request_id?: string | null;
  rejection_reason: string | null;
  submission_market_snapshot: Record<string, unknown>;
  submission_checked_at: string | null;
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
  instrument_id: string | null;
  market: string;
  symbol: string;
  side: OrderSide;
  quantity: string;
  reference_price: string;
  price: string;
  amount: string;
  gross_amount: string;
  commission: string;
  tax: string;
  fee: string;
  fee_breakdown?: FeeBreakdownItem[];
  slippage: string;
  net_cash_effect: string;
  cost_model_version: string;
  currency: string;
  traded_at: string;
  created_at: string;
};
