"""因子比较的有界投影与业务视图契约。"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.time import ensure_china_timezone

Hash = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]


class FactorComparisonFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_group: Literal["all", "predictive", "returns"]
    available_only: bool
    judgment: Literal["watch", "shortlist_left", "shortlist_right", "defer"]
    note: str = Field(max_length=1000)


class FactorComparisonSave(FactorComparisonFilter):
    left_manifest_hash: Hash
    right_manifest_hash: Hash


class FactorComparisonViewRead(FactorComparisonSave):
    model_config = ConfigDict(from_attributes=True)

    left_run_id: str
    right_run_id: str
    updated_at: datetime

    @field_validator("updated_at")
    @classmethod
    def localize_updated_at(cls, value: datetime) -> datetime:
        return ensure_china_timezone(value)


class FactorComparisonRunRead(BaseModel):
    run_id: str
    factor: str
    feature_definition_hash: Hash
    dataset_id: Hash
    snapshot_id: Hash
    symbols: list[str]
    start: str
    end: str
    horizon: int
    direction: Literal[-1, 1]
    groups: int
    label: str
    history_mode: str
    artifact_hash: Hash
    manifest_hash: Hash


class FactorComparisonMetrics(BaseModel):
    ic: float | None
    rank_ic: float | None
    icir: float | None
    rank_icir: float | None
    ic_section_count: int
    paired_count: int
    long_short_return: float | None
    monotonicity: float | None
    group_section_count: int
    monotonicity_section_count: int


class FactorComparisonRead(BaseModel):
    left: FactorComparisonRunRead
    right: FactorComparisonRunRead
    differences: list[str]
    left_metrics: FactorComparisonMetrics | None
    right_metrics: FactorComparisonMetrics | None
    saved_view: FactorComparisonViewRead | None
    saved_view_stale: bool
