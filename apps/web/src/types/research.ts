import type { BacktestRunRead } from "./backtest";
import type { InstrumentListResponse, MarketRead } from "./market";
import type { NewsArticleRead } from "./news";
import type { SignalRead, StrategyRead, StrategyRunRead } from "./strategy";
import type { WatchlistRead } from "./watchlist";

export type ResearchOverviewRead = {
  projection_version?: "v1";
  cache_key?: string;
  as_of: string;
  markets: MarketRead[];
  instruments: InstrumentListResponse;
  watchlists: WatchlistRead[];
  news_articles: NewsArticleRead[];
  strategies: StrategyRead[];
  signals: SignalRead[];
  strategy_runs: StrategyRunRead[];
  backtests: BacktestRunRead[];
  findings: string[];
};

export type ResearchEvidenceRecordRead = {
  record_id: string;
  data_item_code: string;
  provider_code: string;
  subject: string;
  period: string;
  values: Record<string, unknown>;
  value_field_count: number;
  values_truncated: boolean;
  effective_at: string;
  known_at: string;
  ingested_at: string;
  source_hash: string;
  revision_count: number;
};

export type ResearchDataContextRead = {
  as_of: string;
  symbol: string | null;
  macro_records: ResearchEvidenceRecordRead[];
  money_flow_records: ResearchEvidenceRecordRead[];
  open_quality_issue_count: number;
  findings: string[];
};

export type RunArtifactRead = {
  id: string;
  research_run_id: string;
  kind: string;
  storage_backend: string;
  media_type: string;
  content_encoding: string | null;
  size_bytes: number;
  sha256: string;
  row_count: number | null;
  metadata: Record<string, unknown>;
  created_at: string;
};

export type ResearchRunRead = {
  id: string;
  job_run_id: string;
  run_type: string;
  name: string;
  status: string;
  review_status: "pending" | "approved" | "rejected";
  review_version: number;
  review_note: string | null;
  reviewed_at: string | null;
  reviewed_by_user_id: string | null;
  quality_status: "unknown" | "ready" | "review" | "blocked";
  quality_findings: Array<{
    rule_code: string;
    category: string;
    severity: "info" | "warning" | "blocking";
    data_item_code?: string;
    status: string;
    record_count?: number;
    latest_observed_at?: string | null;
    actual?: string | number;
    threshold?: string | number;
    message: string;
  }>;
  quality_policy_version: string;
  quality_policy_snapshot: Record<string, unknown>;
  engine: string;
  market: string;
  universe: { symbols?: string[] };
  start_date: string;
  end_date: string;
  parameters: Record<string, unknown>;
  data_items: string[];
  metrics: Record<string, unknown>;
  summary: string;
  input_hash: string;
  code_hash: string;
  dataset_snapshot_hash: string;
  dataset_snapshot_id?: string | null;
  dataset_release_id?: string | null;
  dataset_read_mode?: string;
  dataset_query_summary?: Record<string, unknown>;
  environment_hash: string;
  result_hash: string;
  started_at: string;
  finished_at: string;
  created_at: string;
  artifacts: RunArtifactRead[];
};

export type ResearchRunReviewRequest = {
  review_status: ResearchRunRead["review_status"];
  note?: string;
  expected_review_version: number;
};

export type FactorModelReleaseCreate = {
  name: string;
  version: string;
  as_of?: string | null;
};

export type FactorModelReleaseRead = {
  id: string;
  owner_user_id: string;
  research_run_id: string;
  artifact_id: string;
  model_code: string;
  name: string;
  version: string;
  status: string;
  as_of: string;
  known_at: string;
  normalization: string;
  factor_definitions: Array<{
    code: string;
    name: string;
    formula: string;
    normalization: string;
    unit: string;
  }>;
  history_start: string;
  exposure_date_count: number;
  universe_size: number;
  factor_risk_status: string;
  factor_return_model_version: string | null;
  factor_covariance_model_version: string | null;
  factor_return_observation_count: number;
  factor_returns: Array<Record<string, unknown>>;
  annualized_expected_returns: Record<string, number>;
  annualized_factor_volatility: Record<string, number>;
  factor_covariance: Record<string, Record<string, number>>;
  factor_correlation: Record<string, Record<string, number>>;
  regression_weight_scheme: string | null;
  categorical_control_statuses: Record<string, string>;
  categorical_control_schemes: Record<string, string>;
  industry_control_status: "insufficient" | "ready";
  industry_classification_scheme: string | null;
  specific_risk_model_version: string | null;
  specific_risk_status: "insufficient" | "ready";
  annualized_specific_volatility: Record<string, number>;
  specific_risk_observation_counts: Record<string, number>;
  factor_risk_findings: Array<{
    code: string;
    severity: string;
    message: string;
    eligible_cross_section_count?: number;
  }>;
  source_hash: string;
  published_at: string;
  created_at: string;
};

export type ResearchHistoryItemRead = {
  id: string;
  source_type: "formal" | "legacy";
  job_run_id: string | null;
  run_type: string;
  name: string;
  status: string;
  review_status: ResearchRunRead["review_status"] | null;
  quality_status: ResearchRunRead["quality_status"];
  quality_policy_version: string | null;
  engine: string;
  market: string;
  universe: { symbols?: string[] };
  start_date: string;
  end_date: string;
  metrics: Record<string, unknown>;
  summary: string;
  environment_hash: string | null;
  dataset_snapshot_id?: string | null;
  dataset_read_mode?: string | null;
  artifact_count: number;
  review_supported: boolean;
  is_shared_legacy: boolean;
  created_at: string;
};
