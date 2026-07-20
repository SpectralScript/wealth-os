export type BrokerScopeType = "global" | "portfolio" | "adapter";
export type BrokerSwitchCode = "emergency_stop" | "reconciliation_block";
export type BrokerSelector = "*" | "simulated" | "paper" | "live";
export type BrokerEnvironmentSelector = "*" | "sandbox" | "production";

export type BrokerConnectionRead = {
  id: string;
  broker_type: string;
  environment: string;
  display_name: string;
  status: string;
  capabilities: Record<string, unknown>;
  last_synced_at: string | null;
  created_at: string;
  updated_at: string;
};

export type BrokerCredentialRead = {
  id: string;
  connection_id: string;
  key_name: string;
  secret_hint: string;
  status: "active" | "revoked";
  encryption_version: string;
  key_version: string | null;
  secret_version: number;
  rotated_at: string | null;
  rewrapped_at: string | null;
  last_used_at: string | null;
  created_at: string;
  updated_at: string;
};

export type BrokerCredentialWrite = {
  key_name: string;
  secret_value: string;
};

export type BrokerCredentialRewrapRead = {
  rewrapped_count: number;
  key_version: string;
};

export type BrokerSafetySwitchRead = {
  id: string;
  portfolio_id: string | null;
  scope_type: BrokerScopeType;
  scope_id: string;
  broker_type: BrokerSelector;
  environment: BrokerEnvironmentSelector;
  switch_code: BrokerSwitchCode;
  is_active: boolean;
  reason: string | null;
  activated_at: string | null;
  deactivated_at: string | null;
  created_at: string;
  updated_at: string;
};

export type BrokerAccountBindingRead = {
  id: string;
  user_id: string;
  connection_id: string;
  portfolio_id: string;
  account_id: string;
  external_account_id: string;
  status: "active" | "paused";
  reconciliation_interval_minutes: number;
  snapshot_max_age_minutes: number;
  snapshot_as_of: string | null;
  snapshot_received_at: string | null;
  last_reconciled_at: string | null;
  next_reconcile_at: string;
  last_reconciliation_run_id: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
};

export type BrokerShadowObservationRead = {
  id: string;
  binding_id: string;
  reconciliation_run_id: string | null;
  observed_on: string;
  status: "passed" | "partial" | "failed";
  coverage: Record<string, unknown>;
  issue_count: number;
  blocking_issue_count: number;
  summary: Record<string, unknown>;
  observed_at: string;
  created_at: string;
};

export type BrokerShadowReadinessRead = {
  binding_id: string;
  market: "CN" | "HK" | "US";
  minimum_shadow_days: number;
  passed_shadow_days: number;
  expected_trade_dates: string[];
  passed_trade_dates: string[];
  missing_trade_dates: string[];
  failed_trade_dates: string[];
  partial_trade_dates: string[];
  latest_observed_on: string | null;
  ready: boolean;
  blockers: string[];
};

export type BrokerLiveAdmissionCreate = {
  binding_id: string;
  automation_level: "L2";
  market: "CN" | "HK" | "US";
  allowed_symbols: string[];
  allowed_strategy_version_ids: string[];
  max_order_notional: string;
  max_daily_notional: string;
  window_timezone: string;
  window_start: string;
  window_end: string;
  minimum_shadow_days: number;
  approval_reason: string;
  expires_at: string;
};

export type BrokerLiveAdmissionRead = {
  id: string;
  portfolio_id: string;
  account_id: string;
  binding_id: string;
  version: number;
  status: "active" | "revoked";
  automation_level: "L2";
  market: "CN" | "HK" | "US";
  allowed_symbols: string[];
  allowed_strategy_version_ids: string[];
  max_order_notional: string;
  max_daily_notional: string;
  window_timezone: string;
  window_start: string;
  window_end: string;
  requires_manual_confirmation: boolean;
  minimum_shadow_days: number;
  shadow_days_at_approval: number;
  approval_reason: string;
  approved_by_user_id: string;
  approved_at: string;
  expires_at: string;
  revoked_at: string | null;
  revoked_by_user_id: string | null;
  revocation_reason: string | null;
  created_at: string;
  updated_at: string;
};

export type BrokerStatusRead = {
  live_trading_enabled: boolean;
  emergency_stop_active: boolean;
  connections: BrokerConnectionRead[];
  safety_switches: BrokerSafetySwitchRead[];
  account_bindings?: BrokerAccountBindingRead[];
};

export type ReconciliationIssueRead = {
  id: string;
  run_id: string;
  order_id: string | null;
  issue_type: string;
  severity: string;
  status: "open" | "resolved" | "ignored";
  message: string;
  expected: Record<string, unknown>;
  actual: Record<string, unknown>;
  blocks_submission: boolean;
  resolved_at: string | null;
  resolution_note: string | null;
  created_at: string;
};

export type ReconciliationRunRead = {
  id: string;
  portfolio_id: string;
  account_id: string;
  binding_id: string | null;
  broker_type: string;
  environment: string;
  as_of: string;
  status: string;
  expected_snapshot: Record<string, unknown>;
  broker_snapshot: Record<string, unknown>;
  summary: Record<string, unknown>;
  started_at: string;
  completed_at: string | null;
  created_at: string;
  issues: ReconciliationIssueRead[];
};

export type ReconciliationIssueResolve = {
  status: "resolved" | "ignored";
  resolution_note: string;
};
