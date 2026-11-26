"""固定因子值与覆盖的有界 HTTP 投影。"""

from datetime import date, datetime

from pydantic import BaseModel, Field, FiniteFloat

from app.api.schemas.input_inspection import InputCoverageCheckRead


class FactorValueRowRead(BaseModel):
    sample_date: date
    entity_id: str
    value: FiniteFloat | None
    feature_status: str | None
    feature_known_at: datetime | None
    dataset_eligible: bool
    exclusion_reasons: list[str]


class FactorPriceOverlayRead(BaseModel):
    name: str
    definition_hash: str
    unit: str
    feature_versions: list[str] = Field(max_length=64)
    rows: list[FactorValueRowRead] = Field(max_length=62)


class FactorCompanionRead(BaseModel):
    name: str
    definition_hash: str
    unit: str | None
    values: list[FiniteFloat | None] = Field(max_length=62)


class FactorPageRead(BaseModel):
    start: date
    end: date
    symbols: list[str] = Field(max_length=20)
    next_cursor: str | None
    observed_through: datetime
    source_retrieved_at: datetime | None


class FactorValuesRead(BaseModel):
    configuration_id: str
    configuration_hash: str
    dataset_id: str
    snapshot_id: str
    source_identity: str
    policy_hash: str
    history_mode: str
    start: date
    end: date
    symbols: list[str]
    factor: str
    definition_hash: str
    feature_versions: list[str] = Field(max_length=64)
    unit: str | None
    coverage: list[InputCoverageCheckRead]
    dataset_ready: bool
    readiness_blockers: list[str]
    readiness_warnings: list[str]
    rows: list[FactorValueRowRead] = Field(max_length=62)
    overlay: FactorPriceOverlayRead | None = None
    companions: list[FactorCompanionRead] = Field(default_factory=list, max_length=2)
    page: FactorPageRead | None = None
