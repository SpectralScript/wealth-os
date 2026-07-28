from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class DataProductRead(BaseModel):
    code: str
    version: int
    name: str
    description: str
    category: str
    owner: str
    status: str
    market: str | None
    frequency: str | None
    timezone: str
    storage_kind: str
    schema_definition: dict[str, Any]
    primary_key: list[str]
    entity_keys: list[str]
    time_fields: list[str]
    acquisition_modes: list[str]
    provider_order: list[str]
    latest_run_status: str | None
    latest_snapshot_id: str | None
    latest_snapshot_at: datetime | None
    latest_release_alias: str | None
    quality_status: str
    readiness: str
    row_count: int


class DataPipelineRunCreate(BaseModel):
    mode: Literal["incremental", "backfill", "replay", "snapshot"] = "snapshot"
    provider_code: Literal["tushare", "akshare"] | None = None
    start: date | None = None
    end: date | None = None
    symbols: list[str] = Field(default_factory=list, max_length=500)
    raw_object_ids: list[str] = Field(default_factory=list, max_length=500)
    release_alias: Literal["research", "production"] | None = "research"
    release_reason: str = Field(default="生成可复现的数据快照", min_length=1, max_length=500)


class DataPipelineRunRead(BaseModel):
    id: str
    job_run_id: str
    product_code: str
    mode: str
    status: str
    scope: dict[str, Any]
    release_alias: str | None
    stats: dict[str, Any]
    error_code: str | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class DatasetSnapshotRead(BaseModel):
    id: str
    product_code: str
    pipeline_run_id: str
    status: str
    as_of: datetime
    quality_status: str
    row_count: int
    effective_start: date | None
    effective_end: date | None
    schema_hash: str
    findings: list[dict[str, Any]]
    created_at: datetime
    release_aliases: list[str] = Field(default_factory=list)


class DatasetReleaseRead(BaseModel):
    id: str
    product_code: str
    alias: str
    generation: int
    snapshot_id: str
    reason: str
    created_at: datetime


class DataSnapshotPreviewRead(BaseModel):
    snapshot_id: str
    product_code: str
    total_rows: int
    limit: int
    rows: list[dict[str, Any]]


class DataSnapshotQueryRead(DataSnapshotPreviewRead):
    query_engine: str
    filters: dict[str, Any]


class DataRawObjectRead(BaseModel):
    id: str
    provider_code: str
    object_key: str
    media_type: str
    size_bytes: int
    sha256: str
    row_count: int | None
    request_summary: dict[str, Any]
    complete: bool
    created_at: datetime


class CanonicalPartitionRead(BaseModel):
    id: str
    object_key: str
    sha256: str
    schema_hash: str
    row_count: int
    partition_key: dict[str, Any]
    effective_start: date | None
    effective_end: date | None
    status: str
    raw_object_ids: list[str] = Field(default_factory=list)


class DataSnapshotConsumerRead(BaseModel):
    consumer_type: str
    consumer_id: str
    name: str
    status: str
    created_at: datetime


class DataPipelineLineageRead(BaseModel):
    pipeline_run_id: str
    product_code: str
    raw_objects: list[DataRawObjectRead]
    partitions: list[CanonicalPartitionRead]
    snapshot_id: str | None
    release_aliases: list[str] = Field(default_factory=list)
    consumers: list[DataSnapshotConsumerRead] = Field(default_factory=list)


class ProductionDataGateRead(BaseModel):
    product_code: str
    allowed: bool
    reason: str
    release_id: str | None
    release_generation: int | None
    snapshot_id: str | None
    quality_status: str | None
    effective_end: date | None
    required_through: date


class DataProductWorkspaceRead(BaseModel):
    products: list[DataProductRead]
    runs: list[DataPipelineRunRead]
    snapshots: list[DatasetSnapshotRead]
    releases: list[DatasetReleaseRead]
    summary: dict[str, int]
