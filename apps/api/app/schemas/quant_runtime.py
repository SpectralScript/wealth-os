"""WealthQuant development 权威 API 契约。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.jobs.types import NATIVE_QUANT_JOB_TYPES, JobType


class QuantCapabilityAuthorityRead(BaseModel):
    capability: str
    selected_backend: str
    ready: bool
    blockers: list[str]
    required_public_capability: str
    required_optional_dependencies: list[str]


class QuantAuthorityRead(BaseModel):
    schema_version: str
    environment: str
    enabled: bool
    decision_reference: str | None
    evidence_hash: str | None
    package_version: str
    public_api_version: str
    compatible: bool
    capabilities: list[QuantCapabilityAuthorityRead]
    excluded_platform_responsibilities: list[str]


class QuantSnapshotIdentityRead(BaseModel):
    snapshot_id: str
    asset_key: str
    layer: str
    contract_version: int
    contract_hash: str
    manifest_hash: str

    model_config = ConfigDict(from_attributes=True)


class QuantDataPartitionRead(BaseModel):
    partition_key: dict[str, str]
    object_hash: str
    schema_hash: str
    row_count: int
    byte_count: int
    effective_start: datetime
    effective_end: datetime
    known_start: datetime
    known_end: datetime
    input_snapshot_ids: list[str]

    model_config = ConfigDict(from_attributes=True)


class QuantDataSnapshotRead(BaseModel):
    identity: QuantSnapshotIdentityRead
    disposition: str
    quality_status: str
    as_of: datetime
    created_at: datetime
    row_count: int
    partition_count: int
    byte_count: int
    input_snapshot_ids: list[str]
    partitions: list[QuantDataPartitionRead]

    model_config = ConfigDict(from_attributes=True)


class QuantDataReadCreate(BaseModel):
    contract: dict[str, object]
    snapshot_id: str = Field(min_length=1, max_length=256)
    partition_keys: list[dict[str, str]] = Field(min_length=1, max_length=1_000)
    columns: list[str] = Field(default_factory=list, max_length=256)
    effective_start: datetime | None = None
    effective_end: datetime | None = None
    known_at_lte: datetime | None = None
    ingested_at_lte: datetime | None = None
    max_rows: int = Field(default=100_000, ge=1, le=100_000)

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_time_range(self) -> QuantDataReadCreate:
        if (self.effective_start is None) != (self.effective_end is None):
            raise ValueError("effective_start 与 effective_end 必须同时提供。")
        if (
            self.effective_start is not None
            and self.effective_end is not None
            and self.effective_start > self.effective_end
        ):
            raise ValueError("effective_start 不能晚于 effective_end。")
        return self


class QuantDataReadResponse(BaseModel):
    snapshot: QuantDataSnapshotRead
    columns: list[str]
    rows: list[dict[str, Any]]
    candidate_row_count: int
    returned_row_count: int

    model_config = ConfigDict(from_attributes=True)


class QuantExperimentCreate(BaseModel):
    experiment_id: str = Field(min_length=1, max_length=256)
    name: str = Field(min_length=1, max_length=256)
    objective: str = Field(min_length=1, max_length=2_000)
    tags: list[str] = Field(default_factory=list, max_length=100)
    created_at: datetime

    model_config = ConfigDict(extra="forbid")


class QuantExperimentRead(BaseModel):
    experiment_id: str
    name: str
    objective: str
    tags: list[str]
    created_at: datetime
    experiment_hash: str

    model_config = ConfigDict(from_attributes=True)


class QuantResearchRunRead(BaseModel):
    run_id: str
    experiment_id: str
    dataset_snapshot_id: str
    status: str
    run_hash: str
    completed_at: datetime
    metrics: list[dict[str, Any]]
    artifacts: list[dict[str, Any]]
    failure_code: str | None
    failure_message: str | None


class QuantArtifactReferenceCreate(BaseModel):
    artifact_hash: str
    kind: str
    media_type: str
    byte_count: int = Field(ge=0)
    locator: str
    manifest_hash: str

    model_config = ConfigDict(extra="forbid", from_attributes=True)


class QuantArtifactManifestRead(BaseModel):
    reference: dict[str, Any]
    created_at: datetime
    metadata: dict[str, Any]


class QuantArtifactValueRead(BaseModel):
    reference: dict[str, Any]
    value: Any


class QuantRiskCreate(BaseModel):
    covariance: dict[str, dict[str, float]]
    weights: dict[str, float]

    model_config = ConfigDict(extra="forbid")


class QuantRiskRead(BaseModel):
    daily_variance: float
    annualized_volatility: float
    daily_var_95: float
    daily_expected_shortfall_95: float
    concentration_hhi: float
    variance_contributions: dict[str, float]

    model_config = ConfigDict(from_attributes=True)


class QuantFactorRiskCreate(BaseModel):
    asset_returns: dict[str, list[float]]
    factor_returns: dict[str, list[float]]
    ridge: float = Field(default=1e-8, ge=0)
    minimum_observations: int = Field(default=30, ge=2)
    annualization_factor: int = Field(default=252, ge=1)

    model_config = ConfigDict(extra="forbid")


class QuantFactorRiskRead(BaseModel):
    assets: list[str]
    factors: list[str]
    exposures: dict[str, dict[str, float]]
    factor_covariance: dict[str, dict[str, float]]
    specific_variance: dict[str, float]
    asset_covariance: dict[str, dict[str, float]]
    r_squared: dict[str, float]
    observation_count: int
    annualization_factor: int
    model_version: str

    model_config = ConfigDict(from_attributes=True)


class QuantLinearConstraintCreate(BaseModel):
    code: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=256)
    coefficients: dict[str, float]
    minimum: float | None = None
    maximum: float | None = None

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_bounds(self) -> QuantLinearConstraintCreate:
        if self.minimum is None and self.maximum is None:
            raise ValueError("组合约束必须提供 minimum 或 maximum。")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("组合约束 minimum 不能大于 maximum。")
        return self


class QuantOptimizationCreate(BaseModel):
    covariance: dict[str, dict[str, float]]
    anchor_weights: dict[str, float]
    asset_bounds: dict[str, tuple[float, float]]
    max_turnover: float = Field(gt=0, le=2)
    l2_gamma: float = Field(default=0, ge=0)
    linear_constraints: list[QuantLinearConstraintCreate] = Field(
        default_factory=list,
        max_length=200,
    )
    engine: Literal["deterministic", "cvxpy"] = "deterministic"
    solver: str | None = Field(default=None, min_length=1, max_length=64)

    model_config = ConfigDict(extra="forbid")


class QuantOptimizationRead(BaseModel):
    weights: dict[str, float]
    annualized_volatility: float
    turnover: float
    objective_value: float
    constraint_statuses: dict[str, str]
    optimizer: str

    model_config = ConfigDict(from_attributes=True)


class QuantModelTransitionCreate(BaseModel):
    target: Literal["validated", "approved", "rejected", "superseded"]
    created_at: datetime
    expected_registration_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    purpose: str | None = Field(default=None, min_length=5, max_length=2_000)
    valid_until: datetime | None = None
    rollback_model_version: str | None = Field(default=None, min_length=1, max_length=128)

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_approval(self) -> QuantModelTransitionCreate:
        approval_fields = (self.purpose, self.valid_until, self.rollback_model_version)
        if self.target == "approved":
            if self.purpose is None or self.valid_until is None:
                raise ValueError("approved 必须提供 purpose 与 valid_until。")
            if self.valid_until <= self.created_at:
                raise ValueError("valid_until 必须晚于 created_at。")
        elif any(value is not None for value in approval_fields):
            raise ValueError("只有 approved transition 可以携带人工批准信息。")
        return self


class QuantModelRegistrationRead(BaseModel):
    model_id: str
    model_version: str
    status: str
    role: str
    validation_status: str
    research_run_id: str
    research_run_hash: str
    registration_hash: str
    previous_registration_hash: str | None
    created_at: datetime
    model_artifact: QuantArtifactReferenceCreate
    validation_artifact: QuantArtifactReferenceCreate
    dataset_snapshot: QuantSnapshotIdentityRead
    metrics: list[QuantMetricRead]
    approval: QuantModelApprovalRead | None

    model_config = ConfigDict(from_attributes=True)


class QuantMetricRead(BaseModel):
    name: str
    split: str
    value: float
    direction: str

    model_config = ConfigDict(from_attributes=True)


class QuantModelApprovalRead(BaseModel):
    actor_ref: str
    purpose: str
    approved_at: datetime
    valid_until: datetime
    rollback_model_version: str | None

    model_config = ConfigDict(from_attributes=True)


QuantModelRegistrationRead.model_rebuild()


class QuantVectorbtScreenCreate(BaseModel):
    close: dict[str, list[float]]
    entries: dict[str, list[bool]]
    exits: dict[str, list[bool]]
    fees: float = Field(default=0.0, ge=0)
    frequency: str = Field(default="1D", min_length=1, max_length=32)

    model_config = ConfigDict(extra="forbid")


class QuantVectorbtScreenRead(BaseModel):
    contract: str
    engine_version: str
    metrics: dict[str, float]
    promotion_eligible: bool

    model_config = ConfigDict(from_attributes=True)


class QuantJobCreate(BaseModel):
    job_type: JobType
    payload: dict[str, Any]

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_native_job_type(self) -> QuantJobCreate:
        if self.job_type not in NATIVE_QUANT_JOB_TYPES:
            raise ValueError("只允许提交 WealthQuant 原生任务类型。")
        return self
