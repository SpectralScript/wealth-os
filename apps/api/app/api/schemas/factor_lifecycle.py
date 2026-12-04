"""因子生命周期、研究报告和人工复核的接口。"""

from datetime import date, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.domain.factor_lifecycle import Action, EvidenceKind, Stage

Digest = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]
Identifier = Annotated[str, StringConstraints(pattern=r"^[0-9a-f-]{36}$")]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class FactorLifecycleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    study_id: Identifier
    reason: Reason


class FactorMonitoringPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    interval_days: int = Field(ge=1, le=365)
    max_rank_ic_drop: float = Field(ge=0, le=2)
    max_coverage_drop: float = Field(ge=0, le=1)
    max_iqr_shift: float = Field(ge=0, le=100)


class FactorLifecycleActionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Action
    expected_revision: int = Field(ge=1)
    reason: Reason
    evidence: dict[EvidenceKind, Digest] = Field(default_factory=dict)
    policy: FactorMonitoringPolicy | None = None
    study_id: Identifier | None = None


class FactorLifecycleStudyScopeRead(BaseModel):
    factor_id: str
    definition_id: str
    definition_version: int
    definition_hash: str
    object_type: str
    symbols: list[str]
    group_codes: list[str]
    group_kind: str | None
    group_known_at: datetime | None
    benchmark: str
    market_environment: str
    horizon: int
    direction: int
    bucket_count: int
    statement_use: str
    start: date
    end: date
    sample_start: date
    sample_end: date
    holdout_start: date | None
    sample_dates: list[date]
    standard_versions: dict[str, str]


class FactorLifecycleStudyRead(BaseModel):
    id: str
    evaluation_id: str
    created_at: datetime
    cutoff: datetime
    scope: FactorLifecycleStudyScopeRead
    metrics: dict[str, float | int | str | None]


class FactorLifecycleEventRead(BaseModel):
    revision: int
    action: str
    previous_stage: Stage | None
    stage: Stage
    reason: str
    actor_subject: str
    context: dict[str, Any]
    created_at: datetime


class FactorLifecycleRead(BaseModel):
    id: str
    stage: Stage
    revision: int
    definition_id: str
    scope_hash: str
    study: FactorLifecycleStudyRead | None
    events: list[FactorLifecycleEventRead]
    policy: FactorMonitoringPolicy | None
    next_review_at: datetime | None


class FactorLifecycleListRead(BaseModel):
    records: list[FactorLifecycleRead]
    studies: list[FactorLifecycleStudyRead]
