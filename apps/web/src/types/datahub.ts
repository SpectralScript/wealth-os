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

export type DataProviderCatalogFieldRead = {
  key: string;
  label: string;
  field_type: string;
  required: boolean;
  secret: boolean;
  default: unknown | null;
  description: string | null;
};

export type DataProviderCatalogItemRead = {
  code: string;
  name: string;
  provider_type: string;
  region: string;
  homepage: string | null;
  auth_type: string;
  description: string;
  supported_datasets: string[];
  config_schema: DataProviderCatalogFieldRead[];
  notes: string | null;
};

export type DataDatasetCatalogItemRead = {
  code: string;
  name: string;
  market: string | null;
  category: string;
  description: string;
  recommended_providers: string[];
};

export type DataProviderCatalogRead = {
  providers: DataProviderCatalogItemRead[];
  datasets: DataDatasetCatalogItemRead[];
};

export type DataProviderConfigUpdate = {
  name: string;
  provider_type: string;
  is_active: boolean;
  config: Record<string, unknown>;
};

export type DataSourceSelectionRead = {
  id: string;
  dataset: string;
  market: string | null;
  provider_code: string;
  provider_name: string;
  priority: number;
  is_enabled: boolean;
  purpose: string;
  config: Record<string, unknown>;
  notes: string | null;
  updated_at: string;
};

export type DataSourceSelectionUpsert = {
  dataset: string;
  market: string | null;
  provider_code: string;
  priority: number;
  is_enabled: boolean;
  purpose: string;
  config: Record<string, unknown>;
  notes: string | null;
};

export type DataSourceSelectionBulkUpdate = {
  items: DataSourceSelectionUpsert[];
};

export type DataSourceSelectionBulkRead = {
  items: DataSourceSelectionRead[];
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

export type AshareBootstrapStepRead = {
  step_code: string;
  label: string;
  dataset: string | null;
  status: string;
  job_id: string | null;
  records_fetched: number;
  records_inserted: number;
  records_updated: number;
  message: string | null;
};

export type AshareBootstrapStatusRead = {
  provider_code: string;
  provider_registered: boolean;
  provider_active: boolean;
  provider_ready: boolean;
  tushare_token_configured: boolean;
  tushare_base_url: string;
  provider_health: DataProviderHealthRead | null;
  steps: AshareBootstrapStepRead[];
};

export type AshareBootstrapRunRequest = {
  symbols: string[];
  start: string;
  end: string;
};

export type AshareBootstrapRunRead = {
  provider_code: string;
  tushare_token_configured: boolean;
  provider_health: DataProviderHealthRead;
  steps: AshareBootstrapStepRead[];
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
