"""冻结输入检查的 HTTP 投影；质量只投影公共结论，未知指标保留 null。"""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.api.schemas.input_configuration import InputBlockerRead


class InputCoverageCheckRead(BaseModel):
    year: int
    feature: str
    expected: int
    available: int
    missing: int
    not_known: int
    duplicate: int
    coverage: float


class InputReadinessRead(BaseModel):
    status: Literal["not_evaluated", "evaluated"]
    ready: bool | None
    coverage: None
    missing: None
    reason: str
    checks: list[InputCoverageCheckRead] = Field(default_factory=list)
    exclusion_counts: dict[str, int] = Field(default_factory=dict)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    policy_hash: str | None = None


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


class DatasetComponentRead(BaseModel):
    component: str
    version_ids: list[str]
    rows: int


class DatasetInspectionRead(BaseModel):
    dataset_id: str
    snapshot_id: str
    source_identity: str
    policy: dict[str, Any]
    history_mode: str
    start: str
    end: str
    symbols: list[str]
    features: list[str]
    labels: list[str]
    readiness: InputReadinessRead
    components: list[DatasetComponentRead]
    label_samples: list[dict[str, Any]]
    versions: list[InputLineageVersionRead]
    sources: list[InputLineageSourceRead]


class InputDependencyRead(BaseModel):
    kind: str
    definition: str
    asset: str
    status: Literal["selected_source_only", "not_bound", "bound", "frozen_not_built"]
    version_id: str | None = None


class InputAffectedConfigurationRead(BaseModel):
    id: str
    name: str
    configuration_hash: str


class InputProducerRunRead(BaseModel):
    run_id: str
    status: str


class InputConsumerRunRead(InputProducerRunRead):
    configuration_id: str
    configuration_hash: str
    operation: Literal["dataset.create", "dataset.check"]
    dataset_id: str | None
    policy_hash: str | None


class InputImpactRead(BaseModel):
    scope: Literal[
        "own_configurations_for_this_reference",
        "own_configurations_and_runs_for_reference_or_dataset",
    ]
    configurations: list[InputAffectedConfigurationRead]
    total_configurations: int
    next_cursor: str | None
    producer_run: InputProducerRunRead | None
    downstream_status: Literal["not_admitted", "none", "recorded"]
    reason: str
    runs: list[InputConsumerRunRead] = Field(default_factory=list)
    total_runs: int = 0
    runs_next_cursor: str | None = None


class InputRecoveryRead(BaseModel):
    can_prepare: bool
    can_freeze: bool
    can_check: bool = False
    preserves_old_references: Literal[True]
    notice: str


class InputInspectionRead(BaseModel):
    configuration_id: str
    configuration_hash: str
    execution_status: Literal["blocked", "ready"]
    readiness: InputReadinessRead
    blockers: list[InputBlockerRead]
    source: InputSourceInspectionRead
    dataset: DatasetInspectionRead | None = None
    integrity_scope: Literal[
        "root_partitions_and_lineage_metadata",
        "dataset_components_and_root_partitions_and_lineage_metadata",
    ]
    history_notice: str
    dependencies: list[InputDependencyRead]
    impact: InputImpactRead
    recovery: InputRecoveryRead
