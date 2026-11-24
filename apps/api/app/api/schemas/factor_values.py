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
