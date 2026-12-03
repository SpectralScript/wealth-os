"""因子目录与公开定义的只读响应。"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.data_platform import SourceApiFieldRead


class FactorCategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    group_code: str
    group_name: str
    description: str


class FactorSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    description: str
    definition_hash: str
    availability_reason: str | None
    category: FactorCategoryRead
    meaning: str | None = None


class FactorCoverageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    formula: str
    status: Literal["registered", "fixed_cross_section", "missing_dependencies"]
    field: str | None
    note: str
    usage_tags: list[Literal["predictor", "risk", "control"]] = Field(default_factory=list)


class ValuationFactorRead(FactorCoverageRead):
    pass


class FactorConsolidationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    previous: str
    preferred: str
    reason: str
    previous_category: FactorCategoryRead
    previous_code: str | None
    previous_label: str | None


class FactorCatalogEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category: FactorCategoryRead
    definition: FactorSummaryRead | None
    coverage: FactorCoverageRead
    consolidated: list[FactorConsolidationRead] = Field(default_factory=list)


class FactorCatalogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_identity: str
    items: list[FactorSummaryRead]
    categories: list[FactorCategoryRead]
    research_card_counts: dict[str, int]
    valuation_factors: list[ValuationFactorRead]
    quality_factors: list[FactorCoverageRead]
    entries: list[FactorCatalogEntryRead]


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
    coverage: FactorCoverageRead
    consolidation: FactorConsolidationRead | None = None
