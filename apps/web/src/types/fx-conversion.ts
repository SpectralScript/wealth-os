export type FxConversionExecutionRead = {
  id: string;
  plan_id: string;
  user_id: string;
  settlement_date: string;
  execution_mode: "simulated" | "broker";
  sell_amount: string;
  execution_rate: string;
  fee_amount: string;
  source_debit: string;
  destination_credit: string;
  source_cash_movement_id: string | null;
  destination_cash_movement_id: string | null;
  idempotency_key: string;
  settlement_evidence: Record<string, unknown>;
  created_at: string;
};

export type FxConversionBrokerEventRead = {
  id: string;
  submission_id: string;
  source_event_id: string;
  event_type: string;
  evidence: Record<string, unknown>;
  occurred_at: string;
  received_at: string;
  applied_at: string | null;
};

export type FxConversionSubmissionRead = {
  id: string;
  plan_id: string;
  connection_id: string;
  source_binding_id: string;
  destination_binding_id: string;
  external_account_id: string;
  broker_type: string;
  environment: "paper" | "production" | string;
  client_order_id: string;
  reserved_source_cash: string;
  reservation_status: string;
  status:
    | "pending_submission"
    | "submission_unknown"
    | "confirmation_required"
    | "confirmation_pending"
    | "submitted"
    | "awaiting_settlement"
    | "reconciliation_required"
    | "settled"
    | "failed";
  broker_order_id: string | null;
  broker_status: string | null;
  confirmation_id: string | null;
  confirmation_message: string | null;
  baseline_ledger: Record<string, unknown>;
  latest_ledger: Record<string, unknown>;
  execution_evidence: Record<string, unknown>;
  error: string | null;
  submitted_at: string | null;
  confirmed_at: string | null;
  last_checked_at: string | null;
  settled_at: string | null;
  reservation_released_at: string | null;
  created_at: string;
  updated_at: string;
  events: FxConversionBrokerEventRead[];
};

export type FxConversionPlanRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  source_account_id: string;
  destination_account_id: string;
  source_currency: string;
  destination_currency: string;
  sell_amount: string;
  reference_rate: string;
  spread_bps: string;
  estimated_execution_rate: string;
  fee_amount: string;
  estimated_source_debit: string;
  estimated_destination_credit: string;
  fx_rate_record_id: string;
  rebalance_proposal_id: string | null;
  rebalance_fx_requirement_id: string | null;
  pricing_date: string;
  quote_expires_at: string;
  cost_policy_version: string;
  execution_mode: "simulated" | "broker";
  rate_evidence: Record<string, unknown>;
  status:
    | "draft"
    | "approved"
    | "pending_submission"
    | "submission_unknown"
    | "confirmation_required"
    | "confirmation_pending"
    | "submitted"
    | "awaiting_settlement"
    | "reconciliation_required"
    | "failed"
    | "executed"
    | "cancelled";
  review_version: number;
  reason: string;
  approval_reason: string | null;
  cancellation_reason: string | null;
  idempotency_key: string;
  approved_at: string | null;
  executed_at: string | null;
  cancelled_at: string | null;
  created_at: string;
  updated_at: string;
  execution: FxConversionExecutionRead | null;
  submission: FxConversionSubmissionRead | null;
};

export type FxConversionExecutionResult = {
  plan: FxConversionPlanRead;
  execution: FxConversionExecutionRead;
};
