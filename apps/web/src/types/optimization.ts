export type OptimizationExposureConstraint = {
  code: string;
  minimum?: string | null;
  maximum?: string | null;
};

export type PortfolioOptimizationCreate = {
  portfolio_id: string;
  source_target_portfolio_id: string;
  risk_snapshot_id: string;
  max_turnover: string;
  max_asset_weight?: string | null;
  l2_gamma: string;
  preserve_industry_exposure: boolean;
  industry_tolerance: string;
  preserve_factor_exposure: boolean;
  factor_tolerance: string;
  industry_constraints?: OptimizationExposureConstraint[];
  factor_constraints?: OptimizationExposureConstraint[];
  idempotency_key: string;
};

export type PortfolioOptimizationCandidateWeight = {
  instrument_id: string;
  market: string;
  symbol: string;
  industry: string | null;
  currency: string | null;
  before_weight: number;
  candidate_weight: number;
  weight_change: number;
};

export type PortfolioOptimizationConstraintEvidence = {
  code: string;
  label: string;
  source: string;
  before: number;
  after: number;
  minimum: number | null;
  maximum: number | null;
  lower_slack: number | null;
  upper_slack: number | null;
  status: "passed" | "breached";
};

export type PortfolioOptimizationRunRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  source_target_portfolio_id: string;
  risk_snapshot_id: string;
  investment_policy_id: string;
  risk_budget_id: string;
  adopted_target_portfolio_id: string | null;
  as_of: string;
  objective: string;
  model_version: string;
  solver: string;
  solver_status: string;
  status: "ready" | "infeasible";
  decision_status: "pending" | "adopted" | "rejected";
  review_version: number;
  cash_target_weight: string;
  max_turnover: string;
  max_asset_weight: string;
  l2_gamma: string;
  account_ids: string[];
  constraints: Array<Record<string, unknown>>;
  input_snapshot: Record<string, unknown>;
  candidate_weights: PortfolioOptimizationCandidateWeight[];
  metrics: {
    before_annualized_volatility?: number;
    after_annualized_volatility?: number;
    volatility_change?: number;
    estimated_turnover?: number;
    before_concentration_hhi?: number;
    after_concentration_hhi?: number;
    constraint_evidence?: PortfolioOptimizationConstraintEvidence[];
  };
  diagnostics: {
    code?: string;
    message?: string;
    actual?: number;
    maximum?: number;
  };
  input_hash: string;
  idempotency_key: string;
  decision_reason: string | null;
  decided_at: string | null;
  created_at: string;
  updated_at: string;
};

export type PortfolioOptimizationAdoptRequest = {
  expected_review_version: number;
  target_name: string;
  reason: string;
};

export type PortfolioOptimizationRejectRequest = {
  expected_review_version: number;
  reason: string;
};
