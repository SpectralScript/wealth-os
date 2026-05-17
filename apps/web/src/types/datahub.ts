export type DataProviderHealthRead = {
  id: string;
  provider_code: string;
  status: string;
  message: string | null;
  checked_at: string;
  last_success_at: string | null;
  last_failure_at: string | null;
  failure_reason: string | null;
  latency_ms: number | null;
  details: Record<string, unknown>;
};

export type DataProviderWithHealthRead = {
  id: string;
  code: string;
  name: string;
  provider_type: string;
  config: Record<string, unknown>;
  is_active: boolean;
  health: DataProviderHealthRead | null;
};

export type DataJobRead = {
  id: string;
  job_code: string;
  provider_code: string;
  dataset: string;
  market: string | null;
  symbols: string[];
  job_type: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  records_fetched: number;
  records_inserted: number;
  records_updated: number;
  records_failed: number;
  error_message: string | null;
  params: Record<string, unknown>;
  lineage: Record<string, unknown>;
  created_at: string;
};

export type DataJobRunRequest = {
  job_code: string;
  provider_code: string;
  dataset: string;
  market: string | null;
  symbols: string[];
  job_type: string;
  execute_now: boolean;
  params: Record<string, unknown>;
};

export type DataQualityIssueRead = {
  id: string;
  dataset: string;
  provider_code: string | null;
  market: string | null;
  symbol: string | null;
  issue_type: string;
  severity: string;
  issue_date: string | null;
  description: string;
  evidence: Record<string, unknown>;
  status: string;
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
};
