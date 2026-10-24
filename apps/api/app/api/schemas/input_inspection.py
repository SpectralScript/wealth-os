"""冻结输入检查的 HTTP 投影；未知指标保留 null，避免误报就绪。"""

from typing import Literal

from pydantic import BaseModel

from app.api.schemas.input_configuration import InputBlockerRead


class InputReadinessRead(BaseModel):
    status: Literal["not_evaluated"]
    ready: None
    coverage: None
    missing: None
    reason: str


class InputLineageVersionRead(BaseModel):
    version_id: str
    data_name: str
    kind: str
    declared_history_mode: str
    recipe_hash: str
    upstream_versions: list[str]
    source_snapshot_ids: list[str]


class InputLineageSourceRead(BaseModel):
    snapshot_id: str
    source_name: str
    data_name: str
    raw_version_id: str
    retrieved_at: str
    row_count: int


class InputSourceInspectionRead(BaseModel):
    version_id: str
    history_mode: str
    versions: list[InputLineageVersionRead]
    sources: list[InputLineageSourceRead]
    verified_rows: int
    verification_query_hash: str
    source_identity: str


class InputDependencyRead(BaseModel):
    kind: str
    definition: str
    asset: str
    status: Literal["selected_source_only", "not_bound"]


class InputAffectedConfigurationRead(BaseModel):
    id: str
    name: str
    configuration_hash: str


class InputProducerRunRead(BaseModel):
    run_id: str
    status: str


class InputImpactRead(BaseModel):
    scope: Literal["own_configurations_for_this_reference"]
    configurations: list[InputAffectedConfigurationRead]
    total_configurations: int
    next_cursor: str | None
    producer_run: InputProducerRunRead | None
    downstream_status: Literal["not_admitted"]
    reason: str


class InputRecoveryRead(BaseModel):
    can_prepare: bool
    can_freeze: bool
    preserves_old_references: Literal[True]
    notice: str


class InputInspectionRead(BaseModel):
    configuration_id: str
    configuration_hash: str
    execution_status: Literal["blocked"]
    readiness: InputReadinessRead
    blockers: list[InputBlockerRead]
    source: InputSourceInspectionRead
    integrity_scope: Literal["root_partitions_and_lineage_metadata"]
    history_notice: str
    dependencies: list[InputDependencyRead]
    impact: InputImpactRead
    recovery: InputRecoveryRead
