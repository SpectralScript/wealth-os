"""数据平台 HTTP DTO。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from app.domain.data import ContentHash
from app.schemas.errors import ApiErrorDetailRead


class DataPlatformReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="before")
    @classmethod
    def serialize_content_hash(cls, value: object) -> object:
        """在 HTTP DTO 边界把领域哈希值对象转换为稳定字符串。"""

        return str(value) if isinstance(value, ContentHash) else value


class DataAssetRead(DataPlatformReadModel):
    id: str
    asset_key: str
    name: str
    description: str
    domain: str
    owner: str
    asset_kind: str
    data_layer: Literal["source_replica", "standard", "derived", "application_dataset"]
    asset_subtype: str | None
    classification: str
    visibility: str
    lifecycle_status: str
    created_at: datetime
    allowed_actions: tuple[str, ...]


class DataAssetPageRead(DataPlatformReadModel):
    items: tuple[DataAssetRead, ...]
    total: int
    next_cursor: str | None


class StandardDataValueOptionRead(DataPlatformReadModel):
    value: str | int | float | bool
    label: str
    description: str | None = None


class StandardDataFieldRead(DataPlatformReadModel):
    name: str
    display_name: str
    type: Literal["boolean", "date", "datetime", "decimal", "float", "integer", "string"]
    description: str
    nullable: bool
    unit: str | None
    format: str | None = None
    example: str | int | float | bool | None = None
    pattern: str | None = None
    allowed_values: tuple[StandardDataValueOptionRead, ...] = ()
    filter_operators: tuple[Literal["eq", "in", "contains", "gte", "lte"], ...] = ()


class StandardDataSourceBindingRead(DataPlatformReadModel):
    connector_code: str
    package_name: str
    api_name: str
    role: str
    description: str
    documentation_url: str
    provides_fields: tuple[str, ...]


class StandardDataExpirationPolicyRead(DataPlatformReadModel):
    mode: Literal["duration", "daily_cutoff", "weekly_cutoff", "monthly_cutoff"]
    duration_seconds: int | None
    cutoff_time: str | None
    timezone: str | None
    weekdays: tuple[int, ...]
    day_of_month: int | None


class StandardDataUpdatePolicyRead(DataPlatformReadModel):
    storage_mode: Literal["persisted", "live"]
    trigger: Literal["on_request_materialized", "on_request"]
    cadence: str
    description: str
    expiration_policy: StandardDataExpirationPolicyRead | None
    storage_scope: (
        Literal["global", "exchange", "instrument", "index", "fund", "market", "series"] | None
    )
    requires_object_ids: bool
    object_id_parameter: str | None


class StandardDataStorageStrategyRead(DataPlatformReadModel):
    shape: Literal[
        "small_snapshot",
        "append_timeseries",
        "mutable_series",
        "revisioned_facts",
        "effective_intervals",
        "small_revisioned_series",
        "document_index",
    ]
    write_mode: Literal["snapshot_replace", "upsert_by_primary_key", "append_revision"]
    load_mode: Literal[
        "snapshot_replace",
        "append_partition",
        "mutable_window",
        "revision_append",
    ]
    primary_key_fields: tuple[str, ...]
    entity_key_fields: tuple[str, ...]
    time_field: str | None
    partition_timezone: str
    partition_granularity: Literal["none", "month", "year"]
    coverage_mode: Literal["snapshot", "partition"]
    logical_partition_fields: tuple[str, ...]
    physical_partition_fields: tuple[str, ...]
    logical_partition_rule: str
    physical_partition_rule: str
    lookup_index_fields: tuple[str, ...]
    l1_request_scope: Literal[
        "global_snapshot",
        "market_snapshot",
        "entity_range",
        "series_range",
    ]
    duplicate_detection: str
    missing_range_rule: str


class StandardDataItemRead(DataPlatformReadModel):
    code: str
    name: str
    description: str
    category_path: tuple[str, ...]
    grain: str
    primary_key: tuple[str, ...]
    fields: tuple[StandardDataFieldRead, ...]
    sources: tuple[StandardDataSourceBindingRead, ...]
    update_policy: StandardDataUpdatePolicyRead
    storage_strategy: StandardDataStorageStrategyRead | None = None
    fusion_strategy: str
    converter_ref: str
    query_time_field: str | None = None


class StandardDataItemPageRead(DataPlatformReadModel):
    items: tuple[StandardDataItemRead, ...]
    total: int


class LiveStandardDataQueryCreate(BaseModel):
    limit: int = Field(default=500, ge=1, le=5_000)
    index_scope: Literal["沪深重要指数", "上证系列指数", "深证系列指数"] = "沪深重要指数"


class StandardDataFilterCreate(BaseModel):
    field: str = Field(min_length=1, max_length=96, pattern=r"^[a-z][a-z0-9_]*$")
    operator: Literal["eq", "in", "contains", "gte", "lte"]
    values: tuple[StrictBool | StrictInt | StrictFloat | StrictStr, ...] = Field(
        min_length=1,
        max_length=100,
    )

    model_config = ConfigDict(extra="forbid")


class StandardDataQueryCreate(BaseModel):
    object_ids: tuple[str, ...] = Field(default=(), max_length=100)
    start: datetime
    end: datetime
    refresh: Literal["if_missing_or_stale", "rematerialize", "stored_only"] = "if_missing_or_stale"
    limit: int = Field(default=5_000, ge=1, le=20_000)
    filters: tuple[StandardDataFilterCreate, ...] = Field(default=(), max_length=20)

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_range(self) -> StandardDataQueryCreate:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("start 和 end 必须使用包含时区的 RFC 3339 日期时间。")
        if self.start >= self.end:
            raise ValueError("start 必须早于 end。")
        return self


class StandardDataRead(DataPlatformReadModel):
    item_code: str
    materialization_status: Literal["reused", "partial_materialized", "materialized"]
    storage_scope: Literal["global", "exchange", "instrument", "index", "fund", "market", "series"]
    object_ids: tuple[str, ...]
    snapshot_id: str
    snapshot_hash: str
    partition_ids: tuple[str, ...]
    materialized_at: datetime
    fresh_until: datetime
    partition_row_count: int
    range_row_count: int
    matched_row_count: int
    empty_reason: Literal[
        "materialized_partitions_empty",
        "no_rows_in_range",
        "filters_excluded_all",
    ] | None
    rows: tuple[dict[str, object], ...]
    row_count: int
    truncated: bool


class StandardDataPartitionRead(DataPlatformReadModel):
    partition_id: str
    item_code: str
    scope_kind: str
    scope_identity: str
    partition_key: str
    input_hash: str
    converter_ref: str
    primary_key: tuple[str, ...]
    range_start: datetime
    range_end: datetime
    materialized_at: datetime
    fresh_until: datetime
    object_uri: str | None
    object_hash: str | None
    byte_size: int
    row_count: int
    source_partition_ids: tuple[str, ...]


class StandardDataPartitionOverviewRead(DataPlatformReadModel):
    item_code: str
    entries: tuple[StandardDataPartitionRead, ...]
    total: int
    fresh_count: int
    stale_count: int
    row_count: int


class LiveStandardDataRead(DataPlatformReadModel):
    item_code: str
    source_id: str
    connector_code: str
    api_name: str
    fetched_at: datetime
    rows: tuple[dict[str, object], ...]
    row_count: int
    truncated: bool


class DataAssetHealthFacetRead(DataPlatformReadModel):
    code: str
    status: str
    summary: str


class DataAssetHealthRead(DataPlatformReadModel):
    status: str
    facets: tuple[DataAssetHealthFacetRead, ...]
    evaluated_context: None = None


class DataContractRead(DataPlatformReadModel):
    id: str
    data_asset_id: str
    version: int
    lifecycle_status: str
    schema_definition: dict[str, object]
    primary_key: tuple[str, ...]
    entity_keys: tuple[str, ...]
    grain: dict[str, object]
    partition_spec: dict[str, object]
    sort_spec: dict[str, object]
    effective_time_field: str
    known_time_field: str
    ingested_time_field: str
    timezone: str
    frequency: str
    currency_semantics: dict[str, object]
    normalization_semantics: dict[str, object]
    contract_constraints: dict[str, object]
    freshness_policy: dict[str, object]
    retention_policy: dict[str, object]
    storage_policy: dict[str, object]
    preview_policy: dict[str, object]
    access_policy: dict[str, object]
    default_quality_policy_version_id: str | None
    compatibility: str | None
    created_by: str
    published_at: datetime | None
    created_at: datetime
    schema_hash: str | None
    definition_hash: str | None


class DataContractPageRead(DataPlatformReadModel):
    items: tuple[DataContractRead, ...]
    total: int
    next_cursor: str | None


class MaterializationInputRead(DataPlatformReadModel):
    input_name: str
    sequence: int
    input_kind: str
    stream_capability_code: str | None
    upstream_asset_key: str | None
    required: bool
    join_role: str
    request_mapping: dict[str, object]
    selection_policy: dict[str, object]
    required_schema_hash: str
    allow_empty: bool
    completeness_rule: dict[str, object]


class MaterializationDefinitionRead(DataPlatformReadModel):
    id: str
    data_contract_id: str
    code: str
    version: int
    lifecycle_status: str
    materialization_kind: str
    transform_ref: str
    transform_version: int
    code_hash: str
    parameter_schema: dict[str, object]
    default_parameters: dict[str, object]
    output_schema_hash: str
    resource_policy: dict[str, object]
    partition_planner_ref: str
    asset_check_codes: tuple[str, ...]
    deterministic: bool
    inputs: tuple[MaterializationInputRead, ...]
    created_by: str
    created_at: datetime
    activated_at: datetime | None
    definition_hash: str | None


class MaterializationDefinitionPageRead(DataPlatformReadModel):
    items: tuple[MaterializationDefinitionRead, ...]
    total: int
    next_cursor: str | None


class AssetMaterializationRead(DataPlatformReadModel):
    id: str
    run_id: str
    data_asset_id: str
    data_contract_id: str
    quality_policy_version_id: str
    materialization_definition_id: str
    status: str
    coverage: dict[str, object] | None
    partition_manifest_hash: str | None
    row_count: int
    byte_count: int
    file_count: int
    schema_hash: str | None
    input_hash: str | None
    final_check_summary: dict[str, object]
    created_at: datetime
    finalized_at: datetime | None
    lock_version: int


class AssetMaterializationPageRead(DataPlatformReadModel):
    items: tuple[AssetMaterializationRead, ...]
    total: int
    next_cursor: str | None


class DataAssetDetailRead(DataPlatformReadModel):
    asset: DataAssetRead
    active_contract: DataContractRead | None
    active_materialization_definitions: tuple[MaterializationDefinitionRead, ...]
    health: DataAssetHealthRead
    default_fitness: None = None
    default_fitness_context: None = None


class StreamDefinitionRead(DataPlatformReadModel):
    id: str
    stream_key: str
    revision: int
    display_name: str
    description: str
    documentation_url: str | None
    capability_code: str
    response_schema_hash: str
    pagination_mode: str
    page_limit: int | None
    supports_incremental: bool
    supports_backfill: bool
    lifecycle_status: str


class SourceApiParameterRead(DataPlatformReadModel):
    name: str
    type: str
    description: str


class SourceApiStandardDataReferenceRead(DataPlatformReadModel):
    item_code: str
    item_name: str


class SourceApiRead(DataPlatformReadModel):
    api_name: str
    display_name: str
    description: str
    documentation_url: str | None
    category_path: tuple[str, ...]
    parameters: tuple[SourceApiParameterRead, ...]
    referenced_by: tuple[SourceApiStandardDataReferenceRead, ...]
    source_replica_asset_keys: tuple[str, ...]


class SourceApiGroupRead(DataPlatformReadModel):
    code: str
    title: str
    documentation_url: str | None
    apis: tuple[SourceApiRead, ...]


class SourceConnectorRead(DataPlatformReadModel):
    code: str
    revision: int
    package_name: str
    access_mode: str
    package_documentation_url: str | None
    connector_version: str
    version_label: str
    version_source: str
    lifecycle_status: str
    capability_schema: dict[str, object]
    config_schema: dict[str, object]
    credential_field_names: tuple[str, ...]
    streams: tuple[StreamDefinitionRead, ...]
    api_count: int
    allowed_actions: tuple[str, ...]


class SourceConnectorApiCatalogRead(DataPlatformReadModel):
    connector_code: str
    connector_revision: int
    package_name: str
    package_version: str
    access_mode: str
    package_documentation_url: str | None
    groups: tuple[SourceApiGroupRead, ...]


class DataSourceRead(DataPlatformReadModel):
    id: str
    connector_code: str
    connector_revision: int
    source_key: str
    name: str
    environment: str
    credential_configured: bool
    config: dict[str, object]
    health_status: str
    last_checked_at: datetime | None
    health_check_interval_seconds: int
    quota_policy: dict[str, object]
    compliance_policy: dict[str, object]
    enabled: bool
    created_by: str
    updated_by: str
    lock_version: int


class DataSourceCatalogRead(DataPlatformReadModel):
    source: DataSourceRead
    allowed_actions: tuple[str, ...]


class DataSourcePageRead(DataPlatformReadModel):
    items: tuple[DataSourceCatalogRead, ...]
    total: int
    next_cursor: str | None


class DataSourceStreamRead(DataPlatformReadModel):
    id: str
    source_id: str
    stream_definition_id: str
    stream_key: str
    stream_revision: int
    enabled: bool
    rate_limit_override: dict[str, object]
    timeout_override: dict[str, object]
    coverage_constraints: dict[str, object]
    permission_evidence: dict[str, object]
    health_status: str
    last_schema_probe_at: datetime | None
    lock_version: int


class DataSourceStreamCatalogRead(DataPlatformReadModel):
    source_stream: DataSourceStreamRead
    allowed_actions: tuple[str, ...]
    dependent_asset_keys: tuple[str, ...]


class SourceHealthCheckRead(DataPlatformReadModel):
    id: str
    source_id: str
    source_stream_id: str
    kind: str
    status: str
    latency_ms: int
    error_category: str | None
    error_code: str | None
    error: ApiErrorDetailRead | None
    quota_summary: dict[str, object]
    observed_schema_hash: str | None
    checked_at: datetime


class SourceHealthCheckBatchRead(DataPlatformReadModel):
    source_id: str
    results: tuple[SourceHealthCheckRead, ...]


class SourceConnectionTestItemRead(DataPlatformReadModel):
    stream_key: str
    kind: str
    status: str
    latency_ms: int
    error_category: str | None
    error_code: str | None
    error: ApiErrorDetailRead | None


class SourceConnectionTestRead(DataPlatformReadModel):
    connector_code: str
    connector_revision: int
    results: tuple[SourceConnectionTestItemRead, ...]


class SourceConnectionTestCreate(BaseModel):
    connector_code: str = Field(min_length=1, max_length=96)
    connector_revision: int = Field(ge=1)
    credential_ref: str | None = Field(
        default=None,
        min_length=1,
        max_length=500,
        json_schema_extra={"writeOnly": True},
    )
    credentials: dict[str, SecretStr] | None = Field(
        default=None,
        json_schema_extra={"writeOnly": True},
    )
    config: dict[str, object] = Field(default_factory=dict)
    source_id: str | None = None

    model_config = ConfigDict(extra="forbid")


class DataSourceConfiguration(BaseModel):
    connector_revision: int = Field(ge=1)
    expected_lock_version: int | None = Field(default=None, ge=1)
    name: str = Field(min_length=1, max_length=160)
    environment: str
    credential_ref: str | None = Field(
        default=None,
        min_length=1,
        max_length=500,
        json_schema_extra={"writeOnly": True},
    )
    credentials: dict[str, SecretStr] | None = Field(
        default=None,
        json_schema_extra={"writeOnly": True},
    )
    config: dict[str, object] = Field(default_factory=dict)
    enabled: bool = False
    health_check_interval_seconds: int = Field(default=3600, ge=300, le=604800)
    quota_policy: dict[str, object] = Field(default_factory=dict)
    compliance_policy: dict[str, object] = Field(default_factory=dict)

    model_config = ConfigDict(extra="forbid")


class DataSourceEnabledUpdate(BaseModel):
    expected_lock_version: int = Field(ge=1)
    enabled: bool

    model_config = ConfigDict(extra="forbid")


class SourceHealthCheckCreate(BaseModel):
    source_stream_id: str | None = None

    model_config = ConfigDict(extra="forbid")


class AutomationPolicyCreate(BaseModel):
    policy_key: str = Field(min_length=1, max_length=160)
    asset_key: str = Field(min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=160)
    trigger_type: str
    trigger_config: dict[str, object]
    selection_mode: str
    run_target: str
    scope_template: dict[str, object]
    release_channel: str | None = None
    priority: int = Field(default=0, ge=-100, le=100)
    overlap_policy: str = "skip"
    catchup_mode: str = "skip"
    max_catchup_runs: int = Field(default=0, ge=0, le=1000)
    max_lookback_seconds: int = Field(default=0, ge=0, le=31_536_000)
    max_concurrent_runs: int = Field(default=1, ge=1, le=32)
    reason: str = Field(min_length=1, max_length=500)

    model_config = ConfigDict(extra="forbid")


class AutomationPolicyUpdate(BaseModel):
    expected_lock_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)
    status: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=160)
    trigger_type: str | None = None
    trigger_config: dict[str, object] | None = None
    selection_mode: str | None = None
    run_target: str | None = None
    scope_template: dict[str, object] | None = None
    release_channel: str | None = None
    priority: int | None = Field(default=None, ge=-100, le=100)
    overlap_policy: str | None = None
    catchup_mode: str | None = None
    max_catchup_runs: int | None = Field(default=None, ge=0, le=1000)
    max_lookback_seconds: int | None = Field(
        default=None,
        ge=0,
        le=31_536_000,
    )
    max_concurrent_runs: int | None = Field(default=None, ge=1, le=32)

    model_config = ConfigDict(extra="forbid")


class AutomationPolicyTrigger(BaseModel):
    reason: str = Field(min_length=1, max_length=500)

    model_config = ConfigDict(extra="forbid")


class DataRunScopeCreate(BaseModel):
    start: datetime
    end: datetime
    partitions: tuple[dict[str, str], ...] = ()
    entity_ids: tuple[str, ...] = ()

    model_config = ConfigDict(extra="forbid")


class DataRunCreate(BaseModel):
    selection_mode: str
    run_target: str
    scope: DataRunScopeCreate
    source_id: str | None = None
    frozen_input_refs: tuple[str, ...] = ()
    release_channel: str | None = None
    execution_budget: dict[str, object] = Field(default_factory=dict)
    reason: str = Field(min_length=1, max_length=500)

    model_config = ConfigDict(extra="forbid")


class DataRunCancel(BaseModel):
    reason: str = Field(min_length=1, max_length=500)

    model_config = ConfigDict(extra="forbid")


class DataRunRetry(BaseModel):
    reason: str = Field(min_length=1, max_length=500)

    model_config = ConfigDict(extra="forbid")


class ControlAuditRead(DataPlatformReadModel):
    id: str
    action: str
    actor: str
    reason: str
    changes: dict[str, object]
    occurred_at: datetime


class AutomationFiringRead(DataPlatformReadModel):
    id: str
    firing_key: str
    scheduled_for: datetime
    evaluated_at: datetime
    outcome: str
    reason_code: str
    run_id: str | None


class AutomationPolicyRead(DataPlatformReadModel):
    id: str
    policy_key: str
    revision: int
    asset_key: str
    name: str
    status: str
    trigger_type: str
    trigger_config: dict[str, object]
    selection_mode: str
    run_target: str
    scope_template: dict[str, object]
    release_channel: str | None
    priority: int
    overlap_policy: str
    catchup_mode: str
    max_catchup_runs: int
    max_lookback_seconds: int
    max_concurrent_runs: int
    next_fire_at: datetime | None
    last_fire_at: datetime | None
    lock_version: int
    created_by: str
    created_at: datetime
    updated_at: datetime
    allowed_actions: tuple[str, ...]
    recent_firings: tuple[AutomationFiringRead, ...] = ()
    recent_audits: tuple[ControlAuditRead, ...] = ()


class AutomationPolicyPageRead(DataPlatformReadModel):
    items: tuple[AutomationPolicyRead, ...]
    total: int
    next_cursor: str | None


class ExecutionAttemptRead(DataPlatformReadModel):
    id: str
    task_run_id: str
    attempt_number: int
    status: str
    queue_name: str
    worker_id: str
    lease_acquired_at: datetime
    lease_expires_at: datetime
    heartbeat_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    exit_code: int | None
    exit_reason: str | None
    error_code: str | None
    error_message: str | None
    resource_usage: dict[str, object]


class DataTaskRunRead(DataPlatformReadModel):
    id: str
    run_partition_id: str | None
    task_key: str
    task_kind: str
    sequence: int
    status: str
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    next_retry_at: datetime | None
    attempts: tuple[ExecutionAttemptRead, ...] = ()


class RunPartitionRead(DataPlatformReadModel):
    id: str
    logical_partition_key: str
    partition_key: dict[str, str]
    status: str
    source_id: str | None
    source_stream_id: str | None
    attempt_count: int
    raw_count: int
    row_count: int
    byte_count: int
    error_code: str | None
    error_message: str | None


class DataRunRead(DataPlatformReadModel):
    id: str
    asset_key: str
    trigger_origin: str
    selection_mode: str
    run_target: str
    status: str
    degraded: bool
    degradation_reasons: tuple[str, ...]
    scope: dict[str, object]
    parent_run_id: str | None
    automation_policy_id: str | None
    automation_policy_revision: int | None
    summary: dict[str, object]
    error_code: str | None
    error_message: str | None
    requested_by: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    lock_version: int
    allowed_actions: tuple[str, ...]


class DataRunPageRead(DataPlatformReadModel):
    items: tuple[DataRunRead, ...]
    total: int
    next_cursor: str | None


class DataRunDetailRead(DataPlatformReadModel):
    run: DataRunRead
    tasks: tuple[DataTaskRunRead, ...]
    partitions: tuple[RunPartitionRead, ...]
    recent_audits: tuple[ControlAuditRead, ...]


class AcceptedDataRunRead(DataPlatformReadModel):
    run: DataRunRead | None
    reused: bool
    firing: AutomationFiringRead | None = None


class AssetCheckResultRead(DataPlatformReadModel):
    id: str
    asset_check_definition_id: str
    quality_policy_version_id: str
    data_asset_id: str
    data_contract_id: str
    run_id: str
    asset_materialization_id: str
    partition_key: dict[str, str] | None
    status: str
    severity: str
    metrics: dict[str, object]
    findings: tuple[dict[str, object], ...]
    evidence_refs: tuple[dict[str, object], ...]
    result_message: str | None
    started_at: datetime
    completed_at: datetime
    result_hash: str


class AssetCheckResultPageRead(DataPlatformReadModel):
    items: tuple[AssetCheckResultRead, ...]
    total: int
    next_cursor: str | None


class QualityIssueRead(DataPlatformReadModel):
    id: str
    data_asset_id: str
    data_contract_id: str
    result_ids: tuple[str, ...]
    status: str
    title: str
    description: str
    owner: str | None
    resolution: str | None
    approved_by: str | None
    applicable_purposes: tuple[str, ...]
    waiver_expires_at: datetime | None
    created_by: str
    created_at: datetime
    updated_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    waived_at: datetime | None
    lock_version: int
    allowed_actions: tuple[str, ...]


class QualityIssuePageRead(DataPlatformReadModel):
    items: tuple[QualityIssueRead, ...]
    total: int
    next_cursor: str | None


class QualityIssueDisposition(BaseModel):
    action: Literal["acknowledge", "resolve", "waive", "reopen"]
    expected_lock_version: int = Field(ge=1)
    resolution: str | None = Field(default=None, min_length=1, max_length=8000)
    applicable_purposes: tuple[str, ...] = ()
    waiver_expires_at: datetime | None = None

    model_config = ConfigDict(extra="forbid")


class DatasetSnapshotRead(DataPlatformReadModel):
    id: str
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    materialization_definition_id: str
    asset_materialization_id: str
    created_by_run_id: str
    coverage: dict[str, object]
    row_count: int
    byte_count: int
    file_count: int
    schema_hash: str
    quality_summary: dict[str, object]
    degraded: bool
    degradation_reasons: tuple[str, ...]
    as_of: datetime
    manifest_hash: str
    created_at: datetime
    allowed_actions: tuple[str, ...]


class DatasetSnapshotPageRead(DataPlatformReadModel):
    items: tuple[DatasetSnapshotRead, ...]
    total: int
    next_cursor: str | None


class DataScopeCreate(BaseModel):
    start: datetime
    end: datetime
    partitions: tuple[dict[str, str], ...] = ()
    entity_ids: tuple[str, ...] = ()

    model_config = ConfigDict(extra="forbid")


class FitnessEvaluationCreate(BaseModel):
    snapshot_id: str
    purpose: str
    scope: DataScopeCreate
    decision_time: datetime
    requested_semantics: dict[str, object]

    model_config = ConfigDict(extra="forbid")


class FitnessFindingRead(DataPlatformReadModel):
    code: str
    severity: str
    message: str
    evidence: dict[str, object]


class FitnessEvaluationRead(DataPlatformReadModel):
    data_asset_id: str
    purpose: str
    required_scope: dict[str, object]
    decision_time: datetime
    requested_semantics: dict[str, object]
    decision: str
    findings: tuple[FitnessFindingRead, ...]
    snapshot_id: str
    release_id: str | None
    release_channel: str
    release_generation: int | None
    manifest_hash: str
    degraded: bool
    evaluated_at: datetime
    evaluation_hash: str


class AssetReleaseRead(DataPlatformReadModel):
    id: str
    data_asset_id: str
    snapshot_id: str
    channel: str
    generation: int
    previous_release_id: str | None
    previous_generation: int | None
    publication_reason: str
    fitness_evidence: dict[str, object]
    requested_by: str
    approved_by: str
    published_by: str
    published_at: datetime


class AssetReleasePageRead(DataPlatformReadModel):
    items: tuple[AssetReleaseRead, ...]
    total: int
    next_cursor: str | None


class AssetReleaseCreate(BaseModel):
    release_id: str | None = None
    channel: str
    expected_generation: int = Field(ge=0)
    expected_lock_version: int = Field(ge=0)
    publication_reason: str = Field(
        min_length=1,
        max_length=96,
        pattern=r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$",
    )
    confirmation: Literal["publish_production"] | None = None
    fitness: FitnessEvaluationCreate | None = None
    expected_fitness_evaluation_hash: str | None = None
    fitness_evaluated_at: datetime | None = None

    model_config = ConfigDict(extra="forbid")


class PublishedAssetReleaseRead(DataPlatformReadModel):
    release: AssetReleaseRead
    head_generation: int
    head_lock_version: int
    idempotent_replay: bool


class DataPlatformErrorDetail(ApiErrorDetailRead):
    pass


class DataPlatformErrorResponse(BaseModel):
    error: DataPlatformErrorDetail
    detail: DataPlatformErrorDetail


class DataAccessSelectorCreate(BaseModel):
    asset_key: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$",
    )
    release_id: str | None = None
    snapshot_id: str | None = None
    release_channel: Literal["research", "production"] | None = None

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_selector(self) -> DataAccessSelectorCreate:
        if self.release_id is not None:
            if self.snapshot_id is not None or self.release_channel is not None:
                raise ValueError("release_id 不能与 snapshot_id 或 release_channel 同时使用。")
        elif self.release_channel is None:
            raise ValueError("未指定 release_id 时必须提供 release_channel。")
        return self


class DataAccessQueryBaseCreate(BaseModel):
    selector: DataAccessSelectorCreate
    mode: Literal["snapshot", "point_in_time"] = "snapshot"
    purpose: Literal["research", "backtest", "risk", "performance", "trading"]
    scope: DataScopeCreate
    decision_time: datetime
    semantics: dict[str, object] = Field(min_length=1)
    selected_fields: tuple[str, ...] = Field(min_length=1, max_length=64)

    model_config = ConfigDict(extra="forbid")


class DataQueryCreate(DataAccessQueryBaseCreate):
    limit: int = Field(default=100, ge=1, le=1_000)
    max_scan_bytes: int = Field(
        default=64 * 1024 * 1024,
        ge=1,
        le=256 * 1024 * 1024,
    )


class DataExportQueryCreate(DataAccessQueryBaseCreate):
    limit: int = Field(default=10_000, ge=1, le=100_000)
    max_scan_bytes: int = Field(
        default=64 * 1024 * 1024,
        ge=1,
        le=256 * 1024 * 1024,
    )


class DataExportCreate(BaseModel):
    query: DataExportQueryCreate
    format: Literal["arrow_ipc", "parquet"] = "parquet"
    reason: str = Field(
        min_length=1,
        max_length=96,
        pattern=r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$",
    )
    ttl_seconds: int = Field(default=3_600, ge=1, le=86_400)
    max_bytes: int = Field(
        default=64 * 1024 * 1024,
        ge=1,
        le=512 * 1024 * 1024,
    )

    model_config = ConfigDict(extra="forbid")


class QueryReceiptSignatureRead(DataPlatformReadModel):
    algorithm: str
    key_id: str
    signed_payload_hash: str
    signed_at: datetime
    signature: str


class QueryReceiptRead(DataPlatformReadModel):
    id: str
    consumer_type: str
    consumer_id: str
    purpose: str
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    snapshot_id: str
    release_id: str
    release_channel: str
    release_generation: int
    release_hash: str
    scope: dict[str, object]
    decision_time: datetime
    semantics: dict[str, object]
    selected_fields: tuple[str, ...]
    manifest_hash: str
    result_row_count: int
    result_truncated: bool
    result_hash: str
    quality_findings: tuple[dict[str, object], ...]
    degraded: bool
    fallback_details: dict[str, object]
    query_hash: str
    receipt_hash: str
    created_at: datetime
    persistence: Literal["persisted", "ephemeral_preview"]
    signature: QueryReceiptSignatureRead


class DataQueryRead(DataPlatformReadModel):
    delivery_format: Literal["json_records"]
    columns: tuple[str, ...]
    rows: tuple[dict[str, object], ...]
    row_count: int
    truncated: bool
    scanned_bytes: int
    partition_count: int
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    snapshot_id: str
    release_id: str
    release_channel: str
    release_generation: int
    manifest_hash: str
    receipt: QueryReceiptRead


class DataExportRead(DataPlatformReadModel):
    export_id: str
    artifact_ref: str
    format: Literal["arrow_ipc", "parquet"]
    artifact_hash: str
    export_manifest_hash: str
    byte_size: int
    row_count: int
    created_at: datetime
    expires_at: datetime
    reused: bool
    receipt: QueryReceiptRead


class LineageNodeRead(DataPlatformReadModel):
    id: str
    node_type: Literal[
        "source",
        "source_stream",
        "extraction_event",
        "raw_object",
        "canonical_partition",
        "dataset_snapshot",
        "data_run",
        "lineage_job",
        "query_receipt",
        "consumer",
    ]
    label: str
    attributes: dict[str, object]


class LineageEdgeRead(DataPlatformReadModel):
    id: str
    edge_type: Literal[
        "contains_stream",
        "extracts",
        "produces_raw",
        "input_to",
        "executes",
        "produces",
        "materialized_as",
        "contributes_to",
        "upstream_run",
        "queried_as",
        "consumed_by",
    ]
    source_node_id: str
    target_node_id: str


class LineageGraphRead(DataPlatformReadModel):
    root_node_id: str
    nodes: tuple[LineageNodeRead, ...]
    edges: tuple[LineageEdgeRead, ...]
    truncated: bool
    include_consumers: bool
    generated_at: datetime
