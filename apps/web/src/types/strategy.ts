export type StrategyVersionRead = {
  id: string;
  strategy_id: string;
  version: string;
  parameters: Record<string, unknown>;
  description: string | null;
  language: string;
  source_code: string | null;
  runtime: string;
  data_items: string[];
  is_active: boolean;
  lifecycle_status: "active" | "paused" | "retired";
  lifecycle_version: number;
  lifecycle_reason: string | null;
  lifecycle_updated_at: string | null;
  health_status: "unknown" | "healthy" | "attention" | "blocked";
  health_policy_version: string;
  health_findings: Array<{
    code: string;
    severity: "warning" | "blocking" | string;
    message: string;
    actual?: unknown;
    threshold?: unknown;
  }>;
  health_checked_at: string | null;
  promotion_status: "not_promoted" | "promoted" | "revoked";
  promotion_id: string | null;
  exploration_research_run_id: string | null;
  validation_research_run_id: string | null;
  promotion_policy_version: string | null;
  promoted_at: string | null;
  created_at: string;
};

export type StrategyVersionLifecycleUpdate = {
  target_status: "active" | "paused" | "retired";
  reason: string;
  expected_version: number;
};

export type StrategyHealthCheckRead = {
  id: string;
  scan_run_id: string | null;
  strategy_version_id: string;
  policy_version: string;
  trigger:
    | "scheduled"
    | "manual"
    | "lifecycle_resume"
    | "live_admission"
    | "order_submission"
    | "system";
  status: "healthy" | "attention" | "blocked";
  findings: StrategyVersionRead["health_findings"];
  lifecycle_status_before: StrategyVersionRead["lifecycle_status"];
  lifecycle_status_after: StrategyVersionRead["lifecycle_status"];
  lifecycle_version: number;
  auto_action: "none" | "review_required" | "paused";
  checked_on: string;
  checked_at: string;
  created_at: string;
};

export type PythonStrategyCreate = {
  code: string;
  name: string;
  description: string | null;
  version: string;
  source_code: string;
  parameters: Record<string, unknown>;
  data_items: string[];
};

export type StrategyVersionPromotionCreate = {
  exploration_research_run_id: string;
  strategy_code: string;
  strategy_name: string;
  version: string;
  note: string;
};

export type StrategyVersionPromotionRead = {
  id: string;
  owner_user_id: string;
  strategy_version_id: string;
  exploration_research_run_id: string;
  validation_research_run_id: string;
  validation_review_version: number;
  status: "promoted" | "revoked";
  policy_version: string;
  code_hash: string;
  evidence: Record<string, unknown>;
  promoted_at: string;
  promoted_by_user_id: string;
  revoked_at: string | null;
  revocation_reason: string | null;
  created_at: string;
};

export type StrategyRead = {
  id: string;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
  current_version: StrategyVersionRead | null;
};

export type SignalRead = {
  id: string;
  strategy_version_id: string;
  strategy_run_id: string;
  strategy_code: string;
  strategy_version: string;
  market: string;
  symbol: string;
  signal_date: string;
  signal_type: string;
  direction: "buy" | "sell" | string;
  confidence: string | number;
  status: "active" | "expired" | "dismissed" | string;
  reason: string;
  expires_at: string | null;
  details: Record<string, unknown>;
  created_at: string;
};

export type StrategyRunRead = {
  id: string;
  strategy_version_id: string;
  strategy_code: string;
  strategy_version: string;
  run_type: string;
  status: string;
  universe: Record<string, unknown>;
  start_date: string | null;
  end_date: string | null;
  started_at: string;
  finished_at: string | null;
  message: string | null;
  created_at: string;
};
