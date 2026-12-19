"""因子研究只接收业务范围，数据授权和版本归数据平台。"""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.api.schemas.factor_correlations import MatrixObject

FactorPredictionHorizon = Literal[1, 5, 20, 60]


class FactorPreviewSelectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    object_type: MatrixObject | None = None
    horizon: FactorPredictionHorizon | None = None
    view: Literal["complete", "report", "values"] = "complete"


class FactorResearchScopeRead(BaseModel):
    object_type: MatrixObject
    start: date
    end: date
    symbols: list[str] = Field(default_factory=list)
    market_wide: bool = False
    group_codes: list[str] = Field(default_factory=list)
    benchmark: str | None = None
    horizon: int | None = None
    direction: int = 1
    market_environment: Literal["all", "benchmark_up", "benchmark_flat", "benchmark_down"] = "all"
    holdout_start: date | None = None


class FactorResearchRowRead(BaseModel):
    sample_date: date
    entity_id: str
    value: float | None


class FactorResearchGroupRead(BaseModel):
    sample_date: str
    returns: dict[str, float]
    excess_returns: dict[str, float] | None = None
    long_short_return: float | None = None


class FactorResearchICRead(BaseModel):
    cross_section: date
    ic: float
    rank_ic: float
    observation_count: int


class FactorResearchHorizonRead(BaseModel):
    horizon: int
    paired_count: int
    ic: float | None = None
    rank_ic: float | None = None
    pearson_icir: float | None = None
    rank_icir: float | None = None
    ic_section_count: int = 0
    ic_positive_ratio: float | None = None
    rank_ic_positive_ratio: float | None = None
    rank_ic_interval: list[float] | None = Field(default=None, min_length=2, max_length=2)
    rank_ic_p_value: float | None = None
    rank_ic_q_value: float | None = None
    long_short_return: float | None = None


class FactorResearchCoverageRead(BaseModel):
    expected_count: int
    valid_count: int
    covered_entity_count: int | None = None
    coverage_rate: float | None
    late_count: int
    missing_timestamp_count: int
    missing_count: int | None = None
    missing_rate: float | None = None
    abnormal_count: int | None = None
    abnormal_rate: float | None = None
    decision_timing: Literal["market_open", "end_of_day"] = "end_of_day"
    timing_status: Literal["passed", "excluded", "not_checked"]


class FactorResearchChecksRead(BaseModel):
    market_applicability: Literal["pending"]
    net_of_costs: Literal["pending"]


class FactorResearchEconomicsRead(BaseModel):
    top_bucket_target_turnover: float | None = None
    turnover_transition_count: int = 0


class FactorResearchIndependenceRead(BaseModel):
    reference_definition: str
    rank_correlation: float | None = None
    residual_variance_share: float | None = None
    cross_section_count: int


class FactorResearchMarketConditionRead(BaseModel):
    condition: Literal["up", "flat", "down"]
    benchmark: str
    rank_ic: float
    cross_section_count: int


class FactorResearchMarketSegmentRead(BaseModel):
    axis: Literal["industry", "size"]
    group: str
    rank_ic: float
    cross_section_count: int
    paired_count: int


class FactorParameterSamplesRead(BaseModel):
    horizon: int
    paired_count: int


class FactorParameterVariantRead(BaseModel):
    definition_id: str
    label: str
    status: Literal["available", "no_data", "no_labels", "no_variation", "unsupported"]
    coverage_rate: float | None = None
    message: str | None = None
    metrics: list[FactorResearchHorizonRead] = Field(default_factory=list)


class FactorParameterComparisonRead(BaseModel):
    registered_count: int
    selected_definition: str
    mode: Literal["cross_section", "time_series"]
    horizons: list[int]
    common_samples: list[FactorParameterSamplesRead]
    variants: list[FactorParameterVariantRead]
    sample_start: date | None = None


class FactorResearchCoveragePointRead(BaseModel):
    date: date
    valid_count: int
    expected_count: int
    mature_count: int


class FactorResearchHistogramBinRead(BaseModel):
    lower: float
    upper: float
    count: int


class FactorResearchRollingPointRead(BaseModel):
    date: date
    rank_ic: float


class FactorResearchPairRead(BaseModel):
    date: date
    entity_id: str
    value: float
    forward_return: float
    percentile: float | None = None


class FactorResearchChartsRead(BaseModel):
    coverage: list[FactorResearchCoveragePointRead]
    rank_ic_histogram: list[FactorResearchHistogramBinRead]
    rank_ic_rolling: list[FactorResearchRollingPointRead]
    rolling_sections: int
    paired_count: int
    latest_pair_date: date | None
    scatter: list[FactorResearchPairRead]


class FactorResearchEvaluationRead(FactorResearchHorizonRead):
    mode: Literal["cross_section", "time_series"] | None = None
    monotonicity: float | None = None
    ic_series: list[FactorResearchICRead] = Field(default_factory=list)
    group_returns: list[FactorResearchGroupRead] = Field(default_factory=list)
    evaluation_id: str | None = None
    sample_start: date | None = None
    sample_end: date | None = None
    holdout_start: date | None = None
    cutoff: AwareDatetime | None = None
    coverage: FactorResearchCoverageRead | None = None
    checks: FactorResearchChecksRead | None = None
    economics: FactorResearchEconomicsRead | None = None
    independence: FactorResearchIndependenceRead | None = None
    market_conditions: list[FactorResearchMarketConditionRead] = Field(default_factory=list)
    market_segments: list[FactorResearchMarketSegmentRead] = Field(default_factory=list)
    comparison_sample: Literal["common", "per_horizon"] = "common"
    horizon_comparison: list[FactorResearchHorizonRead] = Field(default_factory=list)
    parameter_comparison: FactorParameterComparisonRead | None = None
    parameter_comparison_message: str | None = None
    charts: FactorResearchChartsRead | None = None


class FactorResearchFeasibilityRead(BaseModel):
    standard_source_count: int | None = None
    elapsed_seconds: float | None = None


class FactorResearchSampleGapRead(BaseModel):
    object_type: MatrixObject
    missing_inputs: list[str]
    message: str | None = None


class FactorResearchRead(BaseModel):
    expansion: Literal["running", "retry"] | None = None
    state: Literal["available", "no_data", "unsupported", "pending"]
    rows: list[FactorResearchRowRead]
    message: str | None = None
    evaluation: FactorResearchEvaluationRead | None = None
    horizon_views: list[FactorResearchEvaluationRead] = Field(default_factory=list)
    evaluation_message: str | None = None
    scope: FactorResearchScopeRead | None = None
    feasibility: FactorResearchFeasibilityRead | None = None
    definition_hash: str | None = None
    value_rows_total: int | None = None
    evaluated_at: AwareDatetime | None = None
    sample_profile: Literal["recent", "expanded", "sampled"] | None = None
    closed_through: date | None = None
    sample_gaps: list[FactorResearchSampleGapRead] = Field(default_factory=list)
