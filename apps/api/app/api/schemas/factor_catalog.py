"""因子目录与公开定义的只读响应。"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.factor_daily import FactorDailySummary
from app.schemas.data_platform import SourceApiFieldRead

FACTOR_IDENTIFIER_PATTERN = r"^[a-z_][a-z0-9_]*(?:\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*)?$"
FACTOR_WINDOW_PATTERN = r"^[0-9a-z:/]{1,32}$"

FactorObjectType = Literal[
    "stock", "etf", "market_board", "industry_board", "theme_board", "custom_board"
]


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
    object_types: list[FactorObjectType]
    factor_id: str
    window: str | None
    value_transform: Literal["log", "log1p"] | None
    is_default_definition: bool
    consolidated: list[FactorConsolidationRead] = Field(default_factory=list)


class FactorWindowVariantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    value: str
    label: str
    field: str
    code: str
    name: str


class FactorWindowTemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    default_field: str
    variants: list[FactorWindowVariantRead]


class FactorCatalogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_identity: str
    categories: list[FactorCategoryRead]
    research_card_counts: dict[str, int]
    entries: list[FactorCatalogEntryRead]
    window_templates: list[FactorWindowTemplateRead] = Field(default_factory=list)
    daily_evaluations: dict[str, FactorDailySummary] = Field(default_factory=dict)
    evaluation_missing_inputs: dict[str, list[str]] = Field(default_factory=dict)


class FactorDependencyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    column: str
    sources: list[str]
    frequency: str | None
    observation_lag_sessions: int | None


class FactorReferenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    url: str | None


class FactorMetadataRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    factor_id: str
    description: str
    roles: list[
        Literal["alpha_candidate", "risk_exposure", "control", "environment", "trend_indicator"]
    ]
    expected_direction: Literal["positive", "negative", "conditional", "non_monotonic", "unknown"]
    candidate_horizons: list[int]
    sources: list[FactorReferenceRead]
    research_status: Literal["draft", "evaluated", "approved", "deprecated"]
    output_frequency: str | None
    native_frequency: str | None
    observation_timing: Literal["end_of_day", "market_open"] | None
    availability_rule: str | None
    input_missing_policies: list[Literal["error", "drop_output", "propagate", "constant"]]
    requires_history_start: bool
    warmup_sessions: int | None
    intermediate_factors: list[str]


class FactorParameterOptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    definition_id: str
    label: str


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
    object_types: list[FactorObjectType]
    etf_dependencies: list[FactorDependencyRead]
    metadata: FactorMetadataRead
    consolidation: FactorConsolidationRead | None = None
    window_template: FactorWindowTemplateRead | None = None
    parameter_options: list[FactorParameterOptionRead] = Field(default_factory=list)
