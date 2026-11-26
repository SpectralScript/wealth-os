"""因子目录与公开定义的只读响应。"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.data_platform import SourceApiFieldRead


class FactorSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    description: str
    definition_hash: str
    availability_reason: str | None


class FactorCatalogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_identity: str
    items: list[FactorSummaryRead]


class FactorDependencyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    column: str
    sources: list[str]
    frequency: str | None
    observation_lag_sessions: int | None


class FactorDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_identity: str
    factor: FactorSummaryRead
    version: int
    calculation_id: str
    parameters: dict[str, Any]
    output_column: str
    fields: list[SourceApiFieldRead]
    dependencies: list[FactorDependencyRead]
    dependency_reason: str | None
    evaluation_frequency: Literal["daily"] | None
    window_length: int
    window_unit: str
    minimum_observations: int
    window_end_lag: int
    calendar_id: str | None
    knowledge_time_field: str
    eligibility_lag_sessions: int
    adjustment: str
    hypothesis: str | None
    assumptions: list[str]
    invalidation_conditions: list[str]
