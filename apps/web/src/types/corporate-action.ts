export type CorporateActionLotAllocationRead = {
  id: string;
  position_lot_id: string;
  quantity_delta: string;
  before_original_quantity: string;
  after_original_quantity: string;
  before_remaining_quantity: string;
  after_remaining_quantity: string;
  before_unit_cost: string;
  after_unit_cost: string;
  cost_basis_released: string;
  cash_proceeds: string;
  realized_pnl: string;
  evidence: Record<string, unknown>;
};

export type CorporateActionLedgerEventRead = {
  id: string;
  event_type: string;
  effective_date: string;
  quantity_delta: string;
  cash_delta: string;
  input_hash: string;
  evidence: Record<string, unknown>;
  applied_at: string | null;
  created_at: string;
  lot_allocations: CorporateActionLotAllocationRead[];
};

export type CorporateActionBrokerSettlementRead = {
  id: string;
  statement_import_id: string;
  statement_entry_id: string;
  broker_type: string;
  external_event_id: string;
  settlement_date: string;
  currency: string;
  actual_gross_cash: string;
  actual_tax: string;
  actual_cash_in_lieu: string;
  actual_net_cash: string;
  actual_share_quantity: string;
  match_status: "matched" | "difference";
  review_status: "not_required" | "open" | "resolved";
  review_version: number;
  differences: Record<string, unknown>[];
  evidence: Record<string, unknown>;
  materialized_cash_movement_id: string | null;
  resolution_note: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
};

export type CorporateActionBrokerSettlementResolve = {
  expected_review_version: number;
  resolution: "accepted_actual" | "broker_correction_pending";
  reason: string;
};

export type CorporateActionTerminalSettlementCreate = {
  market: string;
  symbol: string;
  action_reason:
    | "cash_merger"
    | "compulsory_redemption"
    | "delisting_cash_settlement";
  record_date: string;
  effective_date: string;
  settlement_date: string;
  currency: string;
  gross_cash_per_share: string;
  net_cash_per_share: string;
  source_authority: string;
  source_document_id: string;
  source_reference: string;
  source_published_at: string;
  confirm_authoritative_terms: true;
};

export type CorporateActionSymbolChangeCreate = {
  market: string;
  current_symbol: string;
  new_symbol: string;
  effective_date: string;
  source_authority: string;
  source_document_id: string;
  source_reference: string;
  source_published_at: string;
  confirm_authoritative_terms: true;
};

export type InstrumentLifecycleEventApplicationRead = {
  id: string;
  corporate_action_id: string;
  instrument_id: string;
  event_type: "symbol_change";
  effective_date: string;
  status: "scheduled" | "blocked" | "applied";
  input_hash: string;
  attempt_count: number;
  last_error: string | null;
  evidence: Record<string, unknown>;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
  corporate_action: CorporateActionRead;
};

export type CorporateActionEntitlementRead = {
  id: string;
  portfolio_id: string;
  account_id: string;
  corporate_action_id: string;
  instrument_id: string;
  provider_code: string;
  source_event_id: string;
  source_hash: string;
  action_type: string;
  record_date: string;
  ex_date: string;
  payable_date: string | null;
  share_delivery_date: string | null;
  currency: string;
  execution_mode: string;
  status:
    | "awaiting_accrual"
    | "accrued"
    | "settled"
    | "awaiting_broker"
    | "reconciliation_required"
    | "superseded"
    | string;
  quantity_basis: string;
  gross_cash_amount: string;
  estimated_tax_amount: string;
  net_cash_amount: string;
  share_quantity: string;
  price_adjustment_policy: string;
  input_hash: string;
  terms: Record<string, unknown>;
  evidence: Record<string, unknown>;
  accrued_at: string | null;
  settled_at: string | null;
  created_at: string;
  updated_at: string;
  events: CorporateActionLedgerEventRead[];
  broker_settlements?: CorporateActionBrokerSettlementRead[];
};
import type { CorporateActionRead } from "@/types/market";
