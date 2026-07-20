export type BrokerStatementImportCreate = {
  portfolio_id: string;
  account_id: string;
  broker_type: string;
  environment?: string;
  external_account_id?: string | null;
  source_format?: "wealthquant-broker-history-csv-v1";
  source_file_name: string;
  csv_content: string;
  idempotency_key: string;
};

export type IbkrFlexCorporateActionImportCreate = {
  portfolio_id: string;
  account_id: string;
  market: string;
  environment?: "paper" | "live" | "historical_import";
  external_account_id?: string | null;
  entitlement_id?: string | null;
  content_format: "xml" | "csv";
  source_file_name: string;
  content: string;
  idempotency_key: string;
};

export type FutuOpenDCashFlowPreviewCreate = {
  content: string;
};

export type FutuOpenDCashFlowPreviewRowRead = {
  row_number: number;
  cashflow_id: string;
  clearing_date: string;
  settlement_date: string;
  currency: string;
  cashflow_type: string;
  cashflow_direction: string;
  cashflow_amount: string;
  cashflow_remark: string;
};

export type FutuOpenDCashFlowPreviewRead = {
  adapter_version: string;
  source_sha256: string;
  source_row_count: number;
  rows: FutuOpenDCashFlowPreviewRowRead[];
};

export type FutuOpenDCashDividendImportCreate = {
  portfolio_id: string;
  account_id: string;
  environment?: "live" | "historical_import";
  external_account_id: string;
  entitlement_id: string;
  source_file_name: string;
  content: string;
  gross_cashflow_ids: string[];
  tax_cashflow_ids: string[];
  idempotency_key: string;
};

export type BrokerStatementImportDecision = {
  expected_review_version: number;
  reason: string;
};

export type BrokerStatementFinding = {
  code: string;
  severity: "blocking" | "warning";
  row_number: number | null;
  message: string;
};

export type BrokerStatementEntryRead = {
  id: string;
  row_number: number;
  record_type:
    | "balance"
    | "position"
    | "trade"
    | "cash_flow"
    | "corporate_action";
  record_date: string;
  source_row_hash: string;
  raw_data: Record<string, unknown>;
  normalized_data: Record<string, unknown>;
  findings: BrokerStatementFinding[];
  materialized_order_plan_id: string | null;
  materialized_order_id: string | null;
  materialized_trade_id: string | null;
  materialized_cash_movement_id: string | null;
  materialized_corporate_action_settlement_id?: string | null;
  created_at: string;
};

export type BrokerStatementImportRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  account_id: string;
  broker_type: string;
  environment: string;
  external_account_id: string | null;
  source_format: string;
  source_file_name: string;
  source_sha256: string;
  idempotency_key: string;
  status: "blocked" | "review" | "applied" | "rejected";
  review_version: number;
  period_start: string | null;
  period_end: string | null;
  currency: string;
  row_count: number;
  snapshot_count: number;
  trade_count: number;
  cash_flow_count: number;
  corporate_action_count?: number;
  summary: Record<string, unknown>;
  findings: BrokerStatementFinding[];
  applied_snapshot_ids: string[];
  decision_reason: string | null;
  decided_at: string | null;
  created_at: string;
  updated_at: string;
};

export type BrokerStatementImportDetailRead = BrokerStatementImportRead & {
  entries: BrokerStatementEntryRead[];
};

export type BrokerStatementTemplateRead = {
  source_format: string;
  file_name: string;
  csv_content: string;
  instructions: string[];
};
