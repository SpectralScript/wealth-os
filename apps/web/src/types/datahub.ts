import type { JobRunRead } from "./job";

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
  configured_secret_keys: string[];
  is_active: boolean;
  operational_status: string;
  next_action: string;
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

export type DataProviderCapabilityRead = {
  dataset: string;
  market: string | null;
  category: string;
  status: string;
  role: string;
  provider_api: string | null;
  execution_mode: string;
  notes: string | null;
};

export type DataProviderRawApiRead = {
  provider_api: string;
  name: string;
  category: string;
  market: string | null;
  status: string;
  execution_mode: string;
  permission_level: string;
  update_frequency: string;
  fields: string[];
  params: string[];
  notes: string | null;
};

export type DataProviderCatalogItemRead = {
  code: string;
  name: string;
  provider_type: string;
  homepage: string | null;
  auth_type: string;
  description: string;
  supported_datasets: string[];
  capabilities: DataProviderCapabilityRead[];
  raw_apis: DataProviderRawApiRead[];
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

export type GicsClassificationImportRequest = {
  source_package: "gics_direct" | "gics_history";
  scheme_version: string;
  source_reference: string;
  source_file_name: string;
  as_of: string;
  delivery_at: string;
  license_attested: true;
  csv_content: string;
};

export type GicsClassificationImportRead = {
  id: string;
  imported_by_user_id: string;
  provider_code: string;
  source_package: "gics_direct" | "gics_history";
  scheme_version: string;
  source_reference: string;
  source_file_name: string;
  file_hash: string;
  as_of: string;
  delivery_at: string;
  status: "completed" | "rejected";
  row_count: number;
  resolved_instrument_count: number;
  inserted_record_count: number;
  reused_record_count: number;
  findings: Array<Record<string, unknown>>;
  created_at: string;
};

export type EtfHoldingSourceType =
  | "daily_portfolio_holdings"
  | "periodic_portfolio_report"
  | "creation_redemption_basket";

export type EtfHoldingSnapshotImportRequest = {
  etf_identifier_type: "instrument_id" | "ticker" | "isin" | "cusip" | "sedol" | "figi";
  etf_identifier_value: string;
  etf_market_code: string | null;
  source_type: EtfHoldingSourceType;
  source_reference: string;
  source_document_id: string;
  source_file_name: string;
  as_of: string;
  published_at: string;
  official_source_attested: true;
  csv_content: string;
};

export type EtfHoldingSnapshotRead = {
  id: string;
  imported_by_user_id: string;
  etf_instrument_id: string;
  etf_market: string;
  etf_symbol: string;
  etf_name: string;
  provider_code: string;
  source_type: EtfHoldingSourceType;
  source_reference: string;
  source_document_id: string;
  source_file_name: string;
  file_hash: string;
  as_of: string;
  published_at: string;
  status: "completed" | "rejected";
  row_count: number;
  resolved_component_count: number;
  total_weight: string | null;
  resolved_weight_coverage: string | null;
  lookthrough_eligible: boolean;
  findings: Array<Record<string, unknown>>;
  created_at: string;
};

export type DataOverviewSummaryRead = {
  dataset_count: number;
  data_dimension_count: number;
  data_source_count: number;
  ready_dataset_count: number;
  degraded_dataset_count: number;
  stale_dataset_count: number;
  failed_dataset_count: number;
  open_quality_issue_count: number;
  running_job_count: number;
};

export type DataOverviewDatasetRead = {
  code: string;
  name: string;
  market: string | null;
  category: string;
  status: string;
  status_reason: string;
  primary_provider_code: string | null;
  primary_provider_name: string | null;
  fallback_provider_codes: string[];
  fallback_provider_names: string[];
  latest_job: DataJobRead | null;
  latest_success_at: string | null;
  latest_data_at: string | null;
  freshness_status: string;
  freshness_reason: string;
  sla_hours: number | null;
  stale_after_at: string | null;
  open_quality_issue_count: number;
  worst_quality_severity: string | null;
  quality_issue_types: string[];
};

export type DataDimensionSourceRead = {
  code: string;
  name: string;
  role: string;
  configured: boolean;
  health_status: string | null;
};

export type DataDimensionSchemaFieldRead = {
  key: string;
  label: string;
  data_type: string;
  nullable: boolean;
  description: string | null;
};

export type DataDimensionProviderMappingRead = {
  provider_code: string;
  provider_name: string;
  provider_api: string;
  status: string;
  field_map: Record<string, string>;
  notes: string | null;
};

export type DataDimensionQualitySummaryRead = {
  open_issue_count: number;
  worst_severity: string | null;
  issue_types: string[];
  affected_datasets: string[];
  affected_symbols: string[];
  latest_issue_at: string | null;
  suggested_action: string;
  blocking: boolean;
};

export type DataDimensionItemRead = {
  code: string;
  name: string;
  description: string;
  importance: string;
  cadence: string;
  status: string;
  status_reason: string;
  dataset_codes: string[];
  dataset_names: string[];
  primary_provider_code: string | null;
  primary_provider_name: string | null;
  fallback_provider_codes: string[];
  fallback_provider_names: string[];
  latest_job: DataJobRead | null;
  open_quality_issue_count: number;
  quality_summary: DataDimensionQualitySummaryRead;
  recommended_action: string;
  recommended_action_label: string;
  recommended_action_reason: string;
  can_sync: boolean;
  sync_disabled_reason: string | null;
  source_health_summary: string;
  latest_updated_at: string | null;
  update_trigger: string;
  update_frequency: string;
  schema_version: string;
  primary_key: string[];
  time_field: string | null;
  schema_fields: DataDimensionSchemaFieldRead[];
  provider_mappings: DataDimensionProviderMappingRead[];
  sources: DataDimensionSourceRead[];
};

export type DataDimensionCategoryRead = {
  code: string;
  name: string;
  description: string;
  items: DataDimensionItemRead[];
};

export type DataDimensionStatusCountsRead = {
  total: number;
  ready: number;
  attention: number;
  not_configured: number;
};

export type DataDimensionCatalogRead = {
  categories: DataDimensionCategoryRead[];
  total_count: number;
  filtered_count: number;
  status_counts: DataDimensionStatusCountsRead;
};

export type DataOverviewRead = {
  summary: DataOverviewSummaryRead;
  datasets: DataOverviewDatasetRead[];
  dimensions: DataDimensionCategoryRead[];
};

export type DataWorkspaceOverviewRead = {
  projection_version: "v1";
  cache_key: string;
  as_of: string;
  workspace: "items" | "sources" | "runs";
  findings: string[];
  overview: DataOverviewRead | null;
  providers: DataProviderWithHealthRead[];
  jobs: DataJobRead[];
  quality_issues: DataQualityIssueRead[];
  bootstrap: AshareBootstrapStatusRead | null;
  provider_catalog: DataProviderCatalogRead | null;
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

export type DataSourceSelectionBulkRead = {
  items: DataSourceSelectionRead[];
};

export type DataDimensionSourceSelectionUpdate = {
  provider_codes: string[];
};

export type DataJobRead = {
  id: string;
  pipeline_run_id: string | null;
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
  execution?: JobRunRead | null;
};

export type DataJobSummaryRead = {
  running_count: number;
  failed_count: number;
  queued_count: number;
  completed_count: number;
  latest_success_at: string | null;
};

export type DataJobWorkbenchRead = {
  items: DataJobRead[];
  total: number;
  summary: DataJobSummaryRead;
  limit: number;
  offset: number;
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

export type DataItemRecordRead = {
  id: string;
  data_item_code: string;
  provider_code: string;
  record_key: Record<string, unknown>;
  key_hash: string;
  values: Record<string, unknown>;
  lineage: Record<string, unknown>;
  source_hash: string;
  observed_at: string;
  effective_at: string;
  known_at: string;
  ingested_at: string;
  created_at: string;
  updated_at: string;
};

export type DataItemRecordListRead = {
  items: DataItemRecordRead[];
  total: number;
  limit: number;
  offset: number;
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
