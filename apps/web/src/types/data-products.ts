export type DataProductRead = {
  code: string;
  version: number;
  name: string;
  description: string;
  category: string;
  owner: string;
  status: string;
  market: string | null;
  frequency: string | null;
  timezone: string;
  storage_kind: string;
  schema_definition: Record<string, unknown>;
  primary_key: string[];
  entity_keys: string[];
  time_fields: string[];
  acquisition_modes: string[];
  provider_order: string[];
  latest_run_status: string | null;
  latest_snapshot_id: string | null;
  latest_snapshot_at: string | null;
  latest_release_alias: string | null;
  quality_status: string;
  readiness: string;
  row_count: number;
};

export type DataPipelineRunCreate = {
  mode: "incremental" | "backfill" | "replay" | "snapshot";
  provider_code?: "tushare" | "akshare" | null;
  start?: string | null;
  end?: string | null;
  symbols?: string[];
  raw_object_ids?: string[];
  release_alias?: "research" | "production" | null;
  release_reason: string;
};

export type DataPipelineRunRead = {
  id: string;
  job_run_id: string;
  product_code: string;
  mode: string;
  status: string;
  scope: Record<string, unknown>;
  release_alias: string | null;
  stats: Record<string, unknown>;
  error_code: string | null;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
};

export type DatasetSnapshotRead = {
  id: string;
  product_code: string;
  pipeline_run_id: string;
  status: string;
  as_of: string;
  quality_status: string;
  row_count: number;
  effective_start: string | null;
  effective_end: string | null;
  schema_hash: string;
  findings: Array<Record<string, unknown>>;
  created_at: string;
  release_aliases: string[];
};

export type DatasetReleaseRead = {
  id: string;
  product_code: string;
  alias: string;
  generation: number;
  snapshot_id: string;
  reason: string;
  created_at: string;
};

export type DataRawObjectRead = {
  id: string;
  provider_code: string;
  object_key: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  row_count: number | null;
  request_summary: Record<string, unknown>;
  complete: boolean;
  created_at: string;
};

export type CanonicalPartitionRead = {
  id: string;
  object_key: string;
  sha256: string;
  schema_hash: string;
  row_count: number;
  partition_key: Record<string, unknown>;
  effective_start: string | null;
  effective_end: string | null;
  status: string;
  raw_object_ids: string[];
};

export type DataSnapshotConsumerRead = {
  consumer_type: string;
  consumer_id: string;
  name: string;
  status: string;
  created_at: string;
};

export type DataPipelineLineageRead = {
  pipeline_run_id: string;
  product_code: string;
  raw_objects: DataRawObjectRead[];
  partitions: CanonicalPartitionRead[];
  snapshot_id: string | null;
  release_aliases: string[];
  consumers: DataSnapshotConsumerRead[];
};

export type DataProductWorkspaceRead = {
  products: DataProductRead[];
  runs: DataPipelineRunRead[];
  snapshots: DatasetSnapshotRead[];
  releases: DatasetReleaseRead[];
  summary: {
    product_count: number;
    ready_count: number;
    running_count: number;
    failed_count: number;
    snapshot_count: number;
    quality_failed_count: number;
  };
};
