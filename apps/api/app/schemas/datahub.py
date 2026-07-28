from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.job import JobRunRead


class DataProviderHealthRead(BaseModel):
    id: str
    provider_code: str
    status: str
    message: str | None
    checked_at: datetime
    last_success_at: datetime | None
    last_failure_at: datetime | None
    failure_reason: str | None
    latency_ms: int | None
    details: dict[str, object]

    model_config = ConfigDict(from_attributes=True)


class DataProviderWithHealthRead(BaseModel):
    id: str
    code: str
    name: str
    provider_type: str
    config: dict[str, object]
    configured_secret_keys: list[str] = Field(default_factory=list)
    is_active: bool
    operational_status: str
    next_action: str
    health: DataProviderHealthRead | None

    model_config = ConfigDict(from_attributes=True)


class DataProviderCatalogFieldRead(BaseModel):
    key: str
    label: str
    field_type: str
    required: bool = False
    secret: bool = False
    default: object | None = None
    description: str | None = None


class DataProviderCapabilityRead(BaseModel):
    dataset: str
    market: str | None = None
    category: str
    status: str
    role: str
    provider_api: str | None = None
    execution_mode: str
    notes: str | None = None


class DataProviderRawApiRead(BaseModel):
    provider_api: str
    name: str
    category: str
    market: str | None = None
    status: str
    execution_mode: str
    permission_level: str
    update_frequency: str
    fields: list[str] = Field(default_factory=list)
    params: list[str] = Field(default_factory=list)
    notes: str | None = None


class DataProviderCatalogItemRead(BaseModel):
    code: str
    name: str
    provider_type: str
    homepage: str | None = None
    auth_type: str
    description: str
    supported_datasets: list[str]
    capabilities: list[DataProviderCapabilityRead] = Field(default_factory=list)
    raw_apis: list[DataProviderRawApiRead] = Field(default_factory=list)
    config_schema: list[DataProviderCatalogFieldRead]
    notes: str | None = None


class DataDatasetCatalogItemRead(BaseModel):
    code: str
    name: str
    market: str | None = None
    category: str
    description: str
    recommended_providers: list[str]


class DataProviderCatalogRead(BaseModel):
    providers: list[DataProviderCatalogItemRead]
    datasets: list[DataDatasetCatalogItemRead]


class DataOverviewSummaryRead(BaseModel):
    dataset_count: int
    data_dimension_count: int = 0
    data_source_count: int = 0
    ready_dataset_count: int
    degraded_dataset_count: int
    stale_dataset_count: int = 0
    failed_dataset_count: int
    open_quality_issue_count: int
    running_job_count: int


class DataOverviewDatasetRead(BaseModel):
    code: str
    name: str
    market: str | None
    category: str
    status: str
    status_reason: str
    primary_provider_code: str | None
    primary_provider_name: str | None
    fallback_provider_codes: list[str]
    fallback_provider_names: list[str]
    latest_job: "DataJobRead | None"
    latest_success_at: datetime | None
    latest_data_at: str | None
    freshness_status: str = "unknown"
    freshness_reason: str = "暂无成功同步记录。"
    sla_hours: int | None = None
    stale_after_at: datetime | None = None
    open_quality_issue_count: int
    worst_quality_severity: str | None
    quality_issue_types: list[str]


class DataDimensionSourceRead(BaseModel):
    code: str
    name: str
    role: str
    configured: bool
    health_status: str | None = None


class DataDimensionSchemaFieldRead(BaseModel):
    key: str
    label: str
    data_type: str
    nullable: bool = False
    description: str | None = None


class DataDimensionProviderMappingRead(BaseModel):
    provider_code: str
    provider_name: str
    provider_api: str
    status: str
    field_map: dict[str, str]
    notes: str | None = None


class DataDimensionQualitySummaryRead(BaseModel):
    open_issue_count: int = 0
    worst_severity: str | None = None
    issue_types: list[str] = Field(default_factory=list)
    affected_datasets: list[str] = Field(default_factory=list)
    affected_symbols: list[str] = Field(default_factory=list)
    latest_issue_at: date | None = None
    suggested_action: str = "none"
    blocking: bool = False


class DataDimensionItemRead(BaseModel):
    code: str
    name: str
    description: str
    importance: str
    cadence: str
    status: str = "not_configured"
    status_reason: str = "尚未选择主数据源。"
    dataset_codes: list[str] = Field(default_factory=list)
    dataset_names: list[str] = Field(default_factory=list)
    primary_provider_code: str | None = None
    primary_provider_name: str | None = None
    fallback_provider_codes: list[str] = Field(default_factory=list)
    fallback_provider_names: list[str] = Field(default_factory=list)
    latest_job: "DataJobRead | None" = None
    open_quality_issue_count: int = 0
    quality_summary: DataDimensionQualitySummaryRead = Field(
        default_factory=DataDimensionQualitySummaryRead
    )
    recommended_action: str = "none"
    recommended_action_label: str = "无需处理"
    recommended_action_reason: str = "当前数据项可用。"
    can_sync: bool = False
    sync_disabled_reason: str | None = "请先配置主数据源。"
    source_health_summary: str = "尚未配置主数据源。"
    latest_updated_at: datetime | None = None
    update_trigger: str
    update_frequency: str
    schema_version: str
    primary_key: list[str]
    time_field: str | None
    schema_fields: list[DataDimensionSchemaFieldRead]
    provider_mappings: list[DataDimensionProviderMappingRead]
    sources: list[DataDimensionSourceRead]


class DataDimensionCategoryRead(BaseModel):
    code: str
    name: str
    description: str
    items: list[DataDimensionItemRead]


class DataDimensionStatusCountsRead(BaseModel):
    total: int = 0
    ready: int = 0
    attention: int = 0
    not_configured: int = 0


class DataDimensionCatalogRead(BaseModel):
    categories: list[DataDimensionCategoryRead]
    total_count: int = 0
    filtered_count: int = 0
    status_counts: DataDimensionStatusCountsRead = Field(
        default_factory=DataDimensionStatusCountsRead
    )


class DataOverviewRead(BaseModel):
    summary: DataOverviewSummaryRead
    datasets: list[DataOverviewDatasetRead]
    dimensions: list[DataDimensionCategoryRead] = Field(default_factory=list)


class DataProviderConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    provider_type: str | None = Field(default=None, min_length=1, max_length=40)
    is_active: bool = True
    config: dict[str, object] = Field(default_factory=dict)


class DataSourceSelectionRead(BaseModel):
    id: str
    dataset: str
    market: str | None
    provider_code: str
    provider_name: str
    priority: int
    is_enabled: bool
    purpose: str
    config: dict[str, object]
    notes: str | None
    updated_at: datetime


class DataSourceSelectionBulkRead(BaseModel):
    items: list[DataSourceSelectionRead]


class DataDimensionSourceSelectionUpdate(BaseModel):
    provider_codes: list[str] = Field(min_length=1)


class DataJobRunRequest(BaseModel):
    job_code: str = Field(min_length=1, max_length=120)
    provider_code: str = Field(min_length=1, max_length=80)
    dataset: str = Field(min_length=1, max_length=120)
    market: str | None = Field(default=None, max_length=40)
    symbols: list[str] = Field(default_factory=list)
    job_type: str = Field(min_length=1, max_length=80)
    execute_now: bool = False
    params: dict[str, object] = Field(default_factory=dict)


class DataJobRead(BaseModel):
    id: str
    pipeline_run_id: str | None
    job_code: str
    provider_code: str
    dataset: str
    market: str | None
    symbols: list[str]
    job_type: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    records_fetched: int
    records_inserted: int
    records_updated: int
    records_failed: int
    error_message: str | None
    params: dict[str, object]
    lineage: dict[str, object]
    created_at: datetime
    execution: JobRunRead | None = None

    model_config = ConfigDict(from_attributes=True)


class DataJobSummaryRead(BaseModel):
    running_count: int
    failed_count: int
    queued_count: int
    completed_count: int
    latest_success_at: datetime | None


class DataJobWorkbenchRead(BaseModel):
    items: list[DataJobRead]
    total: int
    summary: DataJobSummaryRead
    limit: int
    offset: int


class DataItemRecordRead(BaseModel):
    id: str
    data_item_code: str
    provider_code: str
    record_key: dict[str, object]
    key_hash: str
    values: dict[str, object]
    lineage: dict[str, object]
    source_hash: str
    observed_at: datetime
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DataItemRecordListRead(BaseModel):
    items: list[DataItemRecordRead]
    total: int
    limit: int
    offset: int


class AshareBootstrapStepRead(BaseModel):
    step_code: str
    label: str
    dataset: str | None
    status: str
    job_id: str | None = None
    records_fetched: int = 0
    records_inserted: int = 0
    records_updated: int = 0
    message: str | None = None


class AshareBootstrapStatusRead(BaseModel):
    provider_code: str
    provider_registered: bool
    provider_active: bool
    provider_ready: bool
    tushare_token_configured: bool
    tushare_base_url: str
    provider_health: DataProviderHealthRead | None
    steps: list[AshareBootstrapStepRead]


class AshareBootstrapRunRequest(BaseModel):
    symbols: list[str] = Field(min_length=1)
    start: date
    end: date


class AshareBootstrapRunRead(BaseModel):
    provider_code: str
    tushare_token_configured: bool
    provider_health: DataProviderHealthRead
    steps: list[AshareBootstrapStepRead]


class DataQualityIssueRead(BaseModel):
    id: str
    dataset: str
    provider_code: str | None
    market: str | None
    symbol: str | None
    issue_type: str
    severity: str
    issue_date: date | None
    description: str
    evidence: dict[str, object]
    status: str
    resolved_by: str | None
    resolved_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DataLineageEventRead(BaseModel):
    id: str
    job_id: str | None
    dataset: str
    source_provider: str
    source_ref: dict[str, object]
    target_table: str
    target_ref: dict[str, object]
    transform_version: str
    input_hash: str | None
    output_hash: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GicsClassificationImportRequest(BaseModel):
    source_package: Literal["gics_direct", "gics_history"]
    scheme_version: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    source_reference: str = Field(min_length=3, max_length=500)
    source_file_name: str = Field(min_length=1, max_length=255)
    as_of: date
    delivery_at: datetime
    license_attested: Literal[True]
    csv_content: str = Field(min_length=1, max_length=10 * 1024 * 1024)


class GicsClassificationImportRead(BaseModel):
    id: str
    imported_by_user_id: str
    provider_code: str
    source_package: Literal["gics_direct", "gics_history"]
    scheme_version: str
    source_reference: str
    source_file_name: str
    file_hash: str
    as_of: date
    delivery_at: datetime
    status: Literal["completed", "rejected"]
    row_count: int
    resolved_instrument_count: int
    inserted_record_count: int
    reused_record_count: int
    findings: list[dict[str, object]]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EtfHoldingSnapshotImportRequest(BaseModel):
    etf_identifier_type: Literal[
        "instrument_id",
        "ticker",
        "isin",
        "cusip",
        "sedol",
        "figi",
    ]
    etf_identifier_value: str = Field(min_length=1, max_length=120)
    etf_market_code: str | None = Field(default=None, min_length=1, max_length=40)
    source_type: Literal[
        "daily_portfolio_holdings",
        "periodic_portfolio_report",
        "creation_redemption_basket",
    ]
    source_reference: str = Field(min_length=8, max_length=500)
    source_document_id: str = Field(min_length=1, max_length=160)
    source_file_name: str = Field(min_length=1, max_length=255)
    as_of: date
    published_at: datetime
    official_source_attested: Literal[True]
    csv_content: str = Field(min_length=1, max_length=10 * 1024 * 1024)


class EtfHoldingSnapshotRead(BaseModel):
    id: str
    imported_by_user_id: str
    etf_instrument_id: str
    etf_market: str
    etf_symbol: str
    etf_name: str
    provider_code: str
    source_type: Literal[
        "daily_portfolio_holdings",
        "periodic_portfolio_report",
        "creation_redemption_basket",
    ]
    source_reference: str
    source_document_id: str
    source_file_name: str
    file_hash: str
    as_of: date
    published_at: datetime
    status: Literal["completed", "rejected"]
    row_count: int
    resolved_component_count: int
    total_weight: Decimal | None
    resolved_weight_coverage: Decimal | None
    lookthrough_eligible: bool
    findings: list[dict[str, object]]
    created_at: datetime


class DataWorkspaceOverviewRead(BaseModel):
    projection_version: Literal["v1"] = "v1"
    cache_key: str
    as_of: datetime
    workspace: Literal["items", "sources", "runs"]
    findings: list[str] = Field(default_factory=list)
    overview: DataOverviewRead | None = None
    providers: list[DataProviderWithHealthRead] = Field(default_factory=list)
    jobs: list[DataJobRead] = Field(default_factory=list)
    quality_issues: list[DataQualityIssueRead] = Field(default_factory=list)
    bootstrap: AshareBootstrapStatusRead | None = None
    provider_catalog: DataProviderCatalogRead | None = None
