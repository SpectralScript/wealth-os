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
