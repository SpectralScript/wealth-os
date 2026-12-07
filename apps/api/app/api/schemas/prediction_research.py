"""预测任务目录与受管模型结果的研究投影。"""

from datetime import date, datetime
from math import isclose
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ModelPublicationRead(BaseModel):
    id: str
    task: str
    horizon: int
    sample_date: date
    variant: str
    published_at: datetime
    source_versions: tuple[str, ...]
    model_versions: tuple[str, ...]


class PublishedPredictionRead(BaseModel):
    publication: ModelPublicationRead | None = None
    versions: tuple[ModelPublicationRead, ...] = ()


class ParadigmUseRead(BaseModel):
    paradigm: Literal["time_series", "cross_section"]
    role: Literal["primary", "important", "supporting"]


class PredictionTaskRead(BaseModel):
    task_id: str
    code: Annotated[str, Field(pattern=r"^[MGFSOR][0-9]{2}$")]
    priority: Literal["P0", "P1", "P2"]
    research_level: Literal[1, 2, 3, 4, 5]
    name: str
    scope: Literal["market", "industry", "theme", "style", "stock", "etf", "security"]
    target: str
    factor_categories: tuple[str, ...]
    horizons: tuple[int, ...]
    stage: Literal["baseline", "research", "forecast"]
    preparation: str
    labels: tuple[str, ...]
    paradigms: tuple[ParadigmUseRead, ...]


class PredictionFamilyRead(BaseModel):
    code: Literal["M", "G", "F", "S", "O", "R"]
    name: str
    tasks: tuple[PredictionTaskRead, ...]


class RankedReturnForecastRead(BaseModel):
    entity_id: str
    expected_return: float
    expected_excess_return: float
    rank: int
    excess_rank: int


IndustryForecastModel = Literal[
    "ridge", "lightgbm", "baseline", "expanding_index",
    "enhanced_ridge", "enhanced_lightgbm", "restated_ridge",
    "historical_median", "market_only", "robust_direct", "layered", "adaptive_blend",
    "shrink_baseline", "shrink_expanding_index", "shrink_enhanced_ridge",
    "shrink_enhanced_lightgbm", "shrink_restated_ridge",
    "without_breadth", "without_turnover", "without_valuation", "momentum",
    "calibrated_robust", "market_residual",
]


class IndustryPortfolioProxyRead(BaseModel):
    rounds: int
    gross: float
    net: float
    hit: float


class IndustryRegimeScoreRead(BaseModel):
    sections: int
    mae: float
    zero_mae: float
    rank_ic: float | None


class IndustryWalkForwardScoreRead(BaseModel):
    horizon: Literal[1, 5, 20, 60]
    model: IndustryForecastModel
    target: Literal["absolute", "excess"]
    period: Literal["overall", "development", "holdout"]
    mae: float
    rmse: float
    zero_mae: float
    zero_interval: tuple[float, float] | None = None
    market_mae: float | None = None
    market_interval: tuple[float, float] | None = None
    portfolios: dict[int, IndustryPortfolioProxyRead] = Field(default_factory=dict)
    regimes: dict[str, IndustryRegimeScoreRead] = Field(default_factory=dict)
    mae_improvement_interval: tuple[float, float] | None = None
    rank_ic_improvement_interval: tuple[float, float] | None = None
    sign_accuracy: float
    rank_ic: float | None
    rank_icir: float | None
    top_bottom_spread: float
    samples: int
    sections: int
    rank_ic_sections: int
    folds: int
    first_day: date
    last_day: date
    industry_count: int


class IndustryWalkForwardRead(BaseModel):
    history_start: date
    history_end: date
    holdout_start: date
    refit_sessions: int
    legacy_industries: int
    current_industries: int
    recommendation: str
    constituent_note: str
    scores: tuple[IndustryWalkForwardScoreRead, ...]
    training: tuple["IndustryModelTrainingRead", ...]
    baseline_publications: dict[int, str]
    market_inputs: dict[int, str] = Field(default_factory=dict)
    protocol_note: str | None = None


class IndustryModelForecastRead(BaseModel):
    model: IndustryForecastModel
    rows: tuple[RankedReturnForecastRead, ...]


class IndustryModelScoreRead(BaseModel):
    model: Literal["ridge", "lightgbm"]
    target: Literal["absolute", "excess"]
    mae: float
    rmse: float
    rank_ic: float | None
    samples: int
    sections: int
    rank_ic_sections: int


class IndustryPanelFeatureRead(BaseModel):
    name: str
    label: str
    coverage: float
    scored_today: int
    used: bool


class IndustryModelTrainingRead(BaseModel):
    model: IndustryForecastModel
    training_start: date
    training_end: date
    training_dates: int
    training_rows: int
    last_label_end: date
    features: tuple[IndustryPanelFeatureRead, ...]


class IndustryForecastSectionRead(BaseModel):
    sample_date: date
    horizon: int
    training_dates: int
    training_rows: int
    last_label_end: date
    positive_count: int
    median_return: float
    model_hash: str
    rows: tuple[RankedReturnForecastRead, ...]
    models: tuple[IndustryModelForecastRead, ...]
    scores: tuple[IndustryModelScoreRead, ...]
    features: tuple[IndustryPanelFeatureRead, ...]
    validation_dates: tuple[date, ...]
    lightgbm_message: str | None


class IndustryExecutionAmplitudeRead(BaseModel):
    period: str
    target: Literal["absolute", "excess"]
    model: str
    sections: int
    mae: float
    gain_zero: float
    gain_market: float
    gain_frozen: float
    zero_interval: tuple[float, float] | None = None


class IndustryExecutionRankRead(BaseModel):
    period: str
    model: str
    top_k: Literal[3, 5]
    rounds: int
    gross: float
    turnover: float
    hit: float
    rank_ic: float
    rank_ic_interval: tuple[float, float] | None = None
    phases: int
    min_rounds: int
    max_rounds: int
    net_10: float
    net_20: float
    positive_phases_10: int
    positive_phases_20: int


class IndustryExecutionIntervalRead(BaseModel):
    period: str
    target: Literal["absolute", "excess"]
    model: Literal["scaled", "historical"]
    coverage: float
    width: float
    lower_breach: float
    upper_breach: float
    median_mae: float
    pinball: float
    sections: int


class IndustryExecutionRankSnapshotRead(BaseModel):
    rank: int
    sector: str
    score: float


class IndustryExecutionIntervalSnapshotRead(BaseModel):
    sector: str
    absolute_q10: float
    absolute_q50: float
    absolute_q90: float
    excess_q10: float
    excess_q50: float
    excess_q90: float


class IndustryExecutionStudyRead(BaseModel):
    horizon: Literal[1, 5, 20, 60]
    replay_start: date
    as_of: date
    next_open: date
    sealed_at: datetime
    seal_id: str
    source_market: str
    policy: str
    amplitude: tuple[IndustryExecutionAmplitudeRead, ...]
    ranking: tuple[IndustryExecutionRankRead, ...]
    intervals: tuple[IndustryExecutionIntervalRead, ...]
    latest_rank: tuple[IndustryExecutionRankSnapshotRead, ...]
    latest_intervals: tuple[IndustryExecutionIntervalSnapshotRead, ...]


class IndustryCostPortfolioRead(BaseModel):
    period: str
    model: Literal["frozen_tree", "incremental"]
    top_k: Literal[3, 5]
    cost_bps: Literal[10, 20]
    rounds: int
    net: float
    gross: float
    turnover: float
    phases: int
    positive_phases: int
    delta_interval: tuple[float, float] | None = None


class IndustryCostAmplitudeRead(IndustryExecutionAmplitudeRead):
    delta_interval: tuple[float, float] | None = None


class IndustryCostIntervalRead(BaseModel):
    period: str
    target: Literal["absolute", "excess"]
    model: Literal["frozen_scaled", "rolling_quantiles", "calibrated_quantiles"]
    coverage: float
    width: float
    pinball: float
    sections: int


class IndustryAmplitudeWeightsRead(BaseModel):
    market_weight: float
    industry_weight: float
    mature_dates: int
    last_label_end: date


class IndustryCostCalibrationRead(BaseModel):
    horizon: Literal[1, 5, 20, 60]
    replay_start: date
    as_of: date
    next_open: date
    sealed_at: datetime
    seal_id: str
    portfolios: tuple[IndustryCostPortfolioRead, ...]
    amplitude: tuple[IndustryCostAmplitudeRead, ...]
    intervals: tuple[IndustryCostIntervalRead, ...]
    amplitude_weights: IndustryAmplitudeWeightsRead | None = None
    latest_forecast: tuple[RankedReturnForecastRead, ...]
    latest_intervals: tuple[IndustryExecutionIntervalSnapshotRead, ...]


class IndustryForecastRead(PublishedPredictionRead):
    calibration_study: IndustryCostCalibrationRead | None = None
    execution_study: IndustryExecutionStudyRead | None = None
    walk_forward: IndustryWalkForwardRead | None = None
    state: Literal["available", "no_data"]
    message: str | None = None
    forecast: IndustryForecastSectionRead | None = None
    universe_count: int | None = None
    benchmark: str | None = None
    input_messages: tuple[str, ...] = ()
    source_versions: tuple[str, ...] = ()


IndustryRankingModel = Literal["momentum", "ridge", "ranker"]


class IndustryRankRead(BaseModel):
    entity_id: str
    rank: int
    score: float


class IndustryRankModelRead(BaseModel):
    model: IndustryRankingModel
    rows: tuple[IndustryRankRead, ...]


class IndustryRankingScoreRead(BaseModel):
    model: IndustryRankingModel
    rank_ic: float | None
    ndcg_3: float | None
    ndcg_5: float | None
    rank_ic_dates: int
    ndcg_dates: int


class IndustryTopPortfolioRead(BaseModel):
    model: IndustryRankingModel
    top_k: Literal[1, 3, 5]
    rounds: int
    mean_gross_return: float
    mean_net_return: float
    mean_net_excess: float
    cumulative_net_return: float


class IndustryOpportunityRowRead(BaseModel):
    entity_id: str
    absolute_return: float
    relative_to_market_forecast: float


class IndustryHorizonComparisonRead(BaseModel):
    horizon: int
    market_expected_return: float | None
    rows: tuple[IndustryOpportunityRowRead, ...]
    message: str | None


class IndustryRankingForecastRead(BaseModel):
    models: tuple[IndustryRankModelRead, ...]
    scores: tuple[IndustryRankingScoreRead, ...]
    portfolios: tuple[IndustryTopPortfolioRead, ...]
    validation_dates: tuple[date, ...]
    simulation_dates: tuple[date, ...]
    ranker_training_dates: int
    ranker_last_label_end: date | None
    ranker_message: str | None


class IndustryRankingReportRead(BaseModel):
    sample_date: date
    horizon: int
    round_trip_cost_bps: float
    comparisons: tuple[IndustryHorizonComparisonRead, ...]
    forecast: IndustryRankingForecastRead | None
    message: str | None


class IndustryRankingRead(PublishedPredictionRead):
    state: Literal["available", "no_data"]
    message: str | None = None
    report: IndustryRankingReportRead | None = None
    universe_count: int | None = None
    benchmark: str | None = None
    input_messages: tuple[str, ...] = ()
    source_versions: tuple[str, ...] = ()


StockRankingModel = Literal["momentum", "regressor", "ranker"]


class StockRankingRowRead(BaseModel):
    entity_id: str
    rank: int
    score: float
    industry_code: str | None = None


class StockRankingModelRead(BaseModel):
    model: StockRankingModel
    rows: tuple[StockRankingRowRead, ...]


class StockRankingMetricRead(BaseModel):
    model: StockRankingModel
    rank_ic: float | None
    valid_dates: int
    pairs: int
    top_quintile_excess: float | None
    bottom_quintile_excess: float | None
    valid_groups: int = 0


class StockRankingFeatureRead(BaseModel):
    name: str
    label: str
    training_coverage: float
    scored_today: int
    used: bool


class StockRankingForecastRead(BaseModel):
    sample_date: date
    horizon: int
    eligible_today: int
    training_rows: int
    training_dates: int
    training_groups: int = 0
    last_training_label_end: date
    validation_fit_date: date | None
    validation_dates: tuple[date, ...]
    features: tuple[StockRankingFeatureRead, ...]
    models: tuple[StockRankingModelRead, ...]
    scores: tuple[StockRankingMetricRead, ...]
    model_message: str | None


class StockSelectionCandidateRead(BaseModel):
    model: Literal["regressor", "ranker"]
    months: int
    depth: int
    leaves: int
    min_leaf: int
    l2: float


class StockSelectionTrialRead(BaseModel):
    candidate: StockSelectionCandidateRead
    screening_rank_ic: float | None
    validation_rank_ic: float | None


class StockSelectionRefitRead(BaseModel):
    model: StockRankingModel
    first_prediction: date
    last_prediction: date
    first_training: date
    last_training: date
    last_label_end: date
    training_rows: int
    training_dates: int
    features: int


class StockSelectionPhaseRead(BaseModel):
    first_date: date
    last_date: date
    dates: int
    scores: tuple[StockRankingMetricRead, ...]
    refits: tuple[StockSelectionRefitRead, ...]


class StockSelectionWindowRead(BaseModel):
    first_date: date
    last_date: date
    last_label_end: date
    dates: int
    scores: tuple[StockRankingMetricRead, ...]


class StockSelectionDiagnosticDayRead(BaseModel):
    sample_date: date
    model: StockRankingModel
    eligible: int
    pairs: int
    rank_ic: float | None
    top_hit: float
    bottom_hit: float
    quintiles: tuple[float, ...]
    top_coverage: float


class StockSelectionDiagnosticMetricRead(BaseModel):
    model: StockRankingModel
    segment: str
    dates: int
    pairs: int
    rank_ic: float | None
    rank_icir: float | None
    positive_share: float | None
    top_hit: float
    bottom_hit: float
    quintiles: tuple[float, ...]
    top_minus_bottom: float
    monotonic_share: float


class StockSelectionInferenceRead(BaseModel):
    model: StockRankingModel
    reference: StockRankingModel
    rank_ic_low: float | None
    rank_ic_high: float | None
    delta: float | None
    delta_low: float | None
    delta_high: float | None
    offsets: int
    min_offset_dates: int
    max_offset_dates: int
    min_offset_rank_ic: float | None
    max_offset_rank_ic: float | None


class StockSelectionCostSensitivityRead(BaseModel):
    model: StockRankingModel
    price_basis: Literal["close", "next_open"]
    cost_bps: int
    dates: int
    priced_dates: int
    traded_weight: float
    observed_weight: float
    gross_excess: float
    net_excess: float
    net_positive_share: float
    net_p10_excess: float


class StockSelectionDiagnosticsRead(BaseModel):
    horizon: int
    hac_lags: int
    min_hac_dates: int
    metrics: tuple[StockSelectionDiagnosticMetricRead, ...]
    inference: tuple[StockSelectionInferenceRead, ...]
    costs: tuple[StockSelectionCostSensitivityRead, ...]
    daily: tuple[StockSelectionDiagnosticDayRead, ...]


class StockSelectionStudyRead(BaseModel):
    history_start: date
    history_end: date
    initial_training_years: int
    candidate_features: int
    rows: int
    securities: int
    sessions: int
    trials: tuple[StockSelectionTrialRead, ...]
    selected: tuple[StockSelectionCandidateRead, ...]
    primary_model: Literal["regressor", "ranker"]
    validation: StockSelectionPhaseRead
    validation_windows: tuple[StockSelectionWindowRead, ...] = ()
    test: StockSelectionPhaseRead
    test_diagnostics: StockSelectionDiagnosticsRead | None = None


class StockSelectionForwardRankingRead(BaseModel):
    model: str
    rank_ic: float | None
    dates: int
    pairs: int


class StockSelectionForwardAccountRead(BaseModel):
    model: str
    net_return: float
    max_drawdown: float
    fees: float
    filled_orders: int
    blocked_orders: int
    valuation_complete: bool
    capacity_basis: Literal["opening_auction", "lagged_adv_stress"]


class StockSelectionForwardReportRead(BaseModel):
    frozen_through: date
    as_of: date
    horizon: int
    verified_securities: int
    observations: int
    paired_ranking_dates: int
    ranking: tuple[StockSelectionForwardRankingRead, ...]
    account: tuple[StockSelectionForwardAccountRead, ...]
    readiness: Literal["collecting", "execution_unverified", "review", "no_increment"]
    blockers: tuple[str, ...]


class StockSelectionForwardRead(BaseModel):
    state: Literal["available", "no_data", "pending", "failed"]
    report: StockSelectionForwardReportRead | None = None
    message: str | None = None


class StockSelectionAblationVersionRead(BaseModel):
    model: Literal["frozen", "deduplicated", "head_labels", "industry"]
    features: int
    top60_precision: float
    top60_quintile_rate: float
    top60_quote_coverage: float
    weak_top60_precision: float
    rank_ic: float
    net_return: float
    weak_net_return: float
    net_delta: float
    drawdown: float
    fees: float
    exposure_gap: float
    model_hashes: tuple[str, ...]


class StockSelectionAblationRead(BaseModel):
    first_date: date
    last_date: date
    account_end: date
    sections: int
    pairs: int
    weak_sections: int
    weak_account_days: int
    rebalances: int
    freeze_hash: str
    exposure_tolerance: float
    conclusion: str
    evidence_notes: tuple[str, ...]
    versions: tuple[StockSelectionAblationVersionRead, ...]


class StockSelectionExposureRead(BaseModel):
    model: Literal["frozen", "deduplicated", "relative_amount", "grouped_rank"]
    rank_ic: float
    top60_precision: float
    small_cap_share: float
    low_vol_large_rank_ic: float | None
    dividend_rank_ic: float | None
    trend_rank_ic: float | None
    net_return: float
    weak_net_return: float
    max_drawdown: float
    weak_max_drawdown: float
    exposure_gap: float


class StockSelectionHorizonScoreRead(BaseModel):
    model: Literal[
        "momentum", "ridge_trend", "ridge_value_dividend", "trees_value_dividend", "ridge_quality"
    ]
    rank_ic: float
    common_rank_ic: float
    low_vol_large_rank_ic: float | None
    dividend_rank_ic: float | None
    trend_rank_ic: float | None
    weak_rank_ic: float | None
    other_rank_ic: float | None
    below_p10_rate: float | None
    nonoverlap_periods: int
    top60_excess_after_cost: float | None


class StockSelectionHorizonSecurityRead(BaseModel):
    symbol: str
    name: str | None = None
    rank: int
    expected_return: float
    return_p10: float
    short_rank: int | None = None


class StockSelectionHorizonRead(BaseModel):
    horizon: Literal[60, 120, 250]
    last_formation_date: date
    sections: int
    pairs: int
    forecasts: int
    reference_model: Literal["ridge_value_dividend", "ridge_quality"]
    scores: tuple[StockSelectionHorizonScoreRead, ...]
    ranked: tuple[StockSelectionHorizonSecurityRead, ...]
    examples: tuple[StockSelectionHorizonSecurityRead, ...]


class StockSelectionOptimizationRead(BaseModel):
    first_test_date: date
    last_test_date: date
    long_first_date: date
    common_long_last_date: date
    sections: int
    pairs: int
    rebalances: int
    conclusion: str
    evidence_notes: tuple[str, ...]
    short_models: tuple[StockSelectionExposureRead, ...]
    horizons: tuple[StockSelectionHorizonRead, ...]


class StockRankingRead(PublishedPredictionRead):
    state: Literal["available", "no_data", "pending", "failed"]
    industry_history: Literal["observed", "restated"] | None = None
    message: str | None = None
    benchmark: str | None = None
    forecast: StockRankingForecastRead | None = None
    study: StockSelectionStudyRead | None = None
    forward: StockSelectionForwardRead | None = None
    round_one: StockSelectionAblationRead | None = None
    optimization: StockSelectionOptimizationRead | None = None
    source_versions: tuple[str, ...] = ()
    input_messages: tuple[str, ...] = ()


class StockReturnPredictionRead(BaseModel):
    entity_id: str
    industry_code: str | None
    direct: float
    hierarchical: float | None
    market_return: float | None
    industry_excess: float | None
    stock_excess: float | None


class StockReturnMetricRead(BaseModel):
    model: Literal["direct", "hierarchical", "zero"]
    mae: float
    rmse: float
    direction_accuracy: float
    mean_error: float
    pairs: int
    dates: int


class StockReturnComparisonRead(BaseModel):
    training_cutoff: date
    latest_training_label_end: date
    dates: tuple[date, ...]
    scores: tuple[StockReturnMetricRead, ...]


class StockReturnForecastRead(BaseModel):
    sample_date: date
    horizon: int
    eligible_today: int
    training_rows: int
    training_dates: int
    last_training_label_end: date
    hierarchy_training_rows: int
    hierarchy_training_dates: int
    hierarchy_last_training_label_end: date | None
    rows: tuple[StockReturnPredictionRead, ...]
    direct_validation: StockReturnComparisonRead | None
    matched_validation: StockReturnComparisonRead | None
    hierarchy_message: str | None


class StockReturnRead(PublishedPredictionRead):
    state: Literal["available", "no_data", "pending", "failed"]
    message: str | None = None
    industry_history: Literal["observed", "restated"] | None = None
    benchmark: str | None = None
    forecast: StockReturnForecastRead | None = None
    source_versions: tuple[str, ...] = ()


class StockRiskPredictionRead(BaseModel):
    entity_id: str
    volatility: float | None
    volatility_ewma: float | None
    loss_probability: float | None
    loss_logistic: float | None
    maximum_adverse_excursion: float | None
    p05: float | None
    p10: float | None
    limit_down_probability: float | None
    uncertainty_low: float | None
    uncertainty_high: float | None
    p05_calibrated: float | None
    p10_calibrated: float | None
    loss_probability_calibrated: float | None
    limit_down_calibrated: float | None


class StockRiskMetricRead(BaseModel):
    model: str
    statistic: Literal["mae", "brier", "pinball"]
    score: float
    pairs: int
    dates: int
    observed: float
    predicted_mean: float


class StockRiskCalibrationRead(BaseModel):
    nominal_coverage: float
    error_p05: float
    error_p95: float
    residual_pairs: int
    dates: tuple[date, ...]
    evaluation_pairs: int
    evaluation_dates: tuple[date, ...]
    observed_coverage: float


class StockRiskFoldRead(BaseModel):
    training_start: date
    training_label_end: date
    training_dates: int
    training_pairs: int
    reference_training_dates: int
    reference_training_pairs: int
    validation_dates: tuple[date, ...]


class StockRiskForecastRead(BaseModel):
    sample_date: date
    horizon: int
    loss_threshold: float
    eligible_today: int
    training_dates: int
    training_pairs: int
    training_label_end: date
    training_start: date
    reference_training_dates: int
    reference_training_pairs: int
    validation_dates: tuple[date, ...]
    validation_training_label_end: date | None
    limit_training_pairs: int
    limit_training_events: int
    calibration: StockRiskCalibrationRead | None
    scores: tuple[StockRiskMetricRead, ...]
    calibration_scores: tuple[StockRiskMetricRead, ...]
    validation_folds: tuple[StockRiskFoldRead, ...]
    rows: tuple[StockRiskPredictionRead, ...]


class StockRiskRead(PublishedPredictionRead):
    state: Literal["available", "no_data", "pending", "failed"]
    message: str | None = None
    forecast: StockRiskForecastRead | None = None
    source_versions: tuple[str, ...] = ()


class MarketReturnModelRead(BaseModel):
    model: Literal["expanding_mean", "rolling_mean", "ewma", "ridge", "elastic_net", "lightgbm"]
    prediction: float
    mae: float | None
    rmse: float | None
    direction_accuracy: float | None
    r2_oos: float | None


class MarketReturnFeatureRead(BaseModel):
    name: str
    label: str
    training_coverage: float
    available_today: bool
    used: bool


class MarketReturnValidationRead(BaseModel):
    sample_date: date
    label_end: date
    realized_return: float
    forecasts: dict[str, float]


class MarketReturnForecastRead(BaseModel):
    sample_date: date
    horizon: int
    training_dates: int
    last_training_label_end: date
    features: tuple[MarketReturnFeatureRead, ...]
    models: tuple[MarketReturnModelRead, ...]
    validation: tuple[MarketReturnValidationRead, ...]
    lightgbm_message: str | None
    result_hash: str


class MarketCandidateRead(BaseModel):
    model: Literal["ridge", "lightgbm", "logistic"]
    cadence_months: int
    penalty: float | None
    max_depth: int | None
    num_leaves: int | None
    min_child_samples: int | None


class MarketTrialRead(BaseModel):
    candidate: MarketCandidateRead
    metric: Literal["rmse", "brier"]
    score: float
    samples: int


class MarketRefitRead(BaseModel):
    model: Literal["ridge", "lightgbm", "logistic"]
    cadence_months: int
    first_prediction: date
    last_prediction: date
    first_training: date
    last_training: date
    last_label_end: date
    samples: int
    features: int


class MarketPhaseReturnScoreRead(BaseModel):
    model: str
    mae: float | None
    rmse: float | None
    direction_accuracy: float | None
    r2_oos: float | None


class MarketProbabilityScoreRead(BaseModel):
    model: Literal["logistic", "historical_rate"]
    probability: float
    brier: float
    log_loss: float
    accuracy: float
    observed_rate: float


class MarketStudyPhaseRead(BaseModel):
    name: Literal["validation", "test"]
    first_date: date
    last_date: date
    last_label_end: date
    samples: int
    return_metrics: tuple[MarketPhaseReturnScoreRead, ...]
    probability_metrics: tuple[MarketProbabilityScoreRead, ...]
    refits: tuple[MarketRefitRead, ...]


class MarketWalkForwardStudyRead(BaseModel):
    history_start: date
    history_end: date
    sessions: int
    initial_training_years: int
    validation_boundary: date
    test_boundary: date
    search_budget: int
    trials: tuple[MarketTrialRead, ...]
    primary_return: Literal["ridge", "lightgbm"]
    selected: tuple[MarketCandidateRead, ...]
    validation: MarketStudyPhaseRead
    test: MarketStudyPhaseRead


class MarketExpandingScoreRead(MarketPhaseReturnScoreRead):
    samples: int
    dates: int


class MarketExpandingIndexRead(BaseModel):
    symbol: str
    name: str
    family: str
    launch: date
    provider_code: str | None
    first_quote: date | None
    first_sample: date | None
    observations: int
    train_before_test: int
    test_samples: int


class MarketExpandingPredictionRead(BaseModel):
    symbol: str
    name: str
    predictions: dict[str, float]
    test_scores: tuple[MarketExpandingScoreRead, ...]
    panel_test_scores: tuple[MarketExpandingScoreRead, ...]


class MarketExpandingCandidateRead(BaseModel):
    key: str
    model: Literal["ridge", "elastic_net", "lightgbm"]
    months: int
    feature_count: int
    penalty: float
    scope: Literal["single", "local", "panel"]


class MarketExpandingRefitRead(BaseModel):
    model: str
    scope: str
    first_prediction: date
    last_prediction: date
    first_training: date
    last_training: date
    last_label_end: date
    dates: int
    samples: int
    fields: tuple[str, ...]
    schedule: int


class MarketExpandingYearRead(BaseModel):
    year: int
    scores: tuple[MarketExpandingScoreRead, ...]


class MarketExpandingDiagnosticRead(BaseModel):
    model: str
    block_days: int
    replications: int
    lower: float
    upper: float


class MarketExpandingStudyRead(BaseModel):
    history_start: date
    history_end: date
    history_sessions: int
    validation_from: date
    validation_through: date
    test_from: date
    test_through: date
    preferred_model: str
    preferred_passes: bool
    validation: tuple[MarketExpandingScoreRead, ...]
    test: tuple[MarketExpandingScoreRead, ...]
    index_coverage: tuple[MarketExpandingIndexRead, ...]
    index_results: tuple[MarketExpandingPredictionRead, ...]
    candidates: tuple[MarketExpandingCandidateRead, ...]
    refits: tuple[MarketExpandingRefitRead, ...]
    test_years: tuple[MarketExpandingYearRead, ...]
    legacy_overlap: tuple[MarketExpandingScoreRead, ...] = ()
    diagnostic: MarketExpandingDiagnosticRead | None = None
    notes: tuple[str, ...]


class MarketStructureFeatureRead(BaseModel):
    key: str
    label: str
    first: date | None
    days: int
    latest: float | None
    selected_refits: int
    used_latest: bool


class MarketStructureScoreGroupRead(BaseModel):
    key: str
    label: str
    scores: tuple[MarketExpandingScoreRead, ...]


class MarketStructureYearRead(BaseModel):
    year: int
    rmse_change: float
    days: int


class MarketStructureStudyRead(BaseModel):
    as_of: date
    status: Literal["improved", "worse", "inconclusive"]
    stock_history_start: date
    stock_days: int
    candidate: str
    index_only_candidate: str
    refits: int
    features: tuple[MarketStructureFeatureRead, ...]
    snapshot: dict[str, float | None]
    groups: tuple[MarketStructureScoreGroupRead, ...]
    validation: tuple[MarketExpandingScoreRead, ...]
    interval: MarketExpandingDiagnosticRead
    yearly: tuple[MarketStructureYearRead, ...]
    latest: dict[str, float]
    notes: tuple[str, ...]


class MarketForecastRead(PublishedPredictionRead):
    state: Literal["available", "no_data"]
    message: str | None = None
    benchmark: str | None = None
    forecast: MarketReturnForecastRead | None = None
    study: MarketWalkForwardStudyRead | None = None
    expanding: MarketExpandingStudyRead | None = None
    structure: MarketStructureStudyRead | None = None
    source_versions: tuple[str, ...] = ()


MarketDirectionHorizon = Literal[1, 5, 20, 60]
MarketDirectionVerdict = Literal["advantage", "underperforms", "inconclusive"]
Probability = Annotated[float, Field(ge=0, le=1)]


class MarketDirectionProbabilitiesRead(BaseModel):
    up: Probability
    down: Probability
    flat: Probability

    @model_validator(mode="after")
    def check_total(self) -> "MarketDirectionProbabilitiesRead":
        if not isclose(self.up + self.down + self.flat, 1.0, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("上涨、下跌与平盘概率之和必须为 1。")
        return self


class MarketDirectionScoreRead(BaseModel):
    model: str
    samples: int
    dates: int
    brier: float
    log_loss: float
    accuracy: Probability | None
    auc: Probability | None
    confident_accuracy: Probability | None
    confident_coverage: Probability | None
    decision_coverage: Probability | None = None
    threshold: Probability | None = None
    balanced_accuracy: Probability | None = None
    up_recall: Probability | None = None
    not_up_recall: Probability | None = None


class MarketDirectionIntervalRead(BaseModel):
    mean: float
    lower: float
    upper: float
    block_days: int
    replications: int


class MarketDirectionBinaryCalibrationRead(BaseModel):
    lower: Probability
    upper: Probability
    mean_probability: Probability
    observed_frequency: Probability
    samples: int


class MarketDirectionCalibrationRead(MarketDirectionBinaryCalibrationRead):
    direction: Literal["up", "down"]


class MarketDirectionBreakdownRead(BaseModel):
    label: str
    days: int
    before_accuracy: Probability
    after_accuracy: Probability
    before_brier: float
    after_brier: float


class MarketDirectionSelectionRead(BaseModel):
    model: str
    threshold: Probability
    score: Probability
    eligible: bool
    panel_accuracy: Probability
    benchmark_accuracy: Probability
    panel_brier: float
    benchmark_brier: float


class MarketDirectionOptimizationRead(BaseModel):
    threshold: Probability
    baseline_threshold: Probability
    validation_trials: tuple[MarketDirectionSelectionRead, ...]
    direction_comparison: MarketDirectionIntervalRead
    breakdown: tuple[MarketDirectionBreakdownRead, ...]


class MarketDirectionIndexRead(BaseModel):
    symbol: str
    name: str
    trained: MarketDirectionProbabilitiesRead
    reference: MarketDirectionProbabilitiesRead
    scores: tuple[MarketDirectionScoreRead, ...]
    interval: MarketDirectionIntervalRead
    calibration: tuple[MarketDirectionCalibrationRead, ...]


class MarketDirectionOverviewRead(BaseModel):
    horizon: MarketDirectionHorizon
    trained: MarketDirectionProbabilitiesRead
    reference: MarketDirectionProbabilitiesRead
    verdict: MarketDirectionVerdict


class MarketDirectionBinaryIndexRead(BaseModel):
    symbol: str
    name: str
    probability_up: Probability
    baseline_probability_up: Probability
    observed_frequency: Probability
    scores: tuple[MarketDirectionScoreRead, ...]
    interval: MarketDirectionIntervalRead
    calibration: tuple[MarketDirectionBinaryCalibrationRead, ...]
    direction_comparison: MarketDirectionIntervalRead | None = None
    breakdown: tuple[MarketDirectionBreakdownRead, ...] = ()


class MarketDirectionBinaryOverviewRead(BaseModel):
    horizon: MarketDirectionHorizon
    probability_up: Probability
    verdict: MarketDirectionVerdict
    threshold: Probability | None = None
    accuracy: Probability | None = None
    baseline_accuracy: Probability | None = None
    model: str | None = None


class MarketDirectionFeatureRead(BaseModel):
    key: str
    label: str


class MarketDirectionRefitRead(BaseModel):
    model: str
    first_prediction: date
    last_prediction: date
    first_training: date
    last_label_end: date
    dates: int
    samples: int
    fields: tuple[str, ...]


class MarketDirectionForecastBaseRead(BaseModel):
    sample_date: date
    horizon: MarketDirectionHorizon
    benchmark: str
    candidate: str
    baseline: str
    verdict: MarketDirectionVerdict
    history_start: date
    history_end: date
    validation_from: date
    validation_through: date
    test_from: date
    test_through: date
    test_label_through: date
    training_dates: int
    training_pairs: int
    last_training_label_end: date
    features: tuple[MarketDirectionFeatureRead, ...]
    validation: tuple[MarketDirectionScoreRead, ...]
    test: tuple[MarketDirectionScoreRead, ...]
    interval: MarketDirectionIntervalRead
    refits: tuple[MarketDirectionRefitRead, ...]
    notes: tuple[str, ...]


class MarketDirectionExperimentPairRead(BaseModel):
    baseline: MarketDirectionScoreRead
    candidate: MarketDirectionScoreRead
    accuracy_delta: MarketDirectionIntervalRead | None = None
    brier_delta: MarketDirectionIntervalRead | None = None


class MarketDirectionExperimentYearRead(MarketDirectionExperimentPairRead):
    year: int


class MarketDirectionExperimentRead(BaseModel):
    model: Literal["direction_selection", "regime_interactions", "weak_market"]
    benchmark: MarketDirectionExperimentPairRead
    panel: MarketDirectionExperimentPairRead
    validation: MarketDirectionExperimentPairRead
    weak_breadth: MarketDirectionExperimentPairRead | None = None
    years: tuple[MarketDirectionExperimentYearRead, ...]
    latest_probability: Probability
    latest_baseline_probability: Probability
    fields_added: tuple[MarketDirectionFeatureRead, ...]
    fields_removed: tuple[MarketDirectionFeatureRead, ...]


class MarketDirectionExperimentsRead(BaseModel):
    frozen_through: date
    threshold: Probability
    benchmark: str
    index_count: int
    forward_mature_dates: int
    test_from: date
    test_through: date
    validation_from: date
    validation_through: date
    comparisons: tuple[MarketDirectionExperimentRead, ...]


class MarketDirectionNaiveScoresRead(BaseModel):
    up: Probability
    not_up: Probability
    random: Probability


class MarketDirectionRefinementSourceRead(BaseModel):
    name: str
    state: Literal["available", "unavailable", "proxy"]
    description: str


class MarketDirectionRefinementTrialRead(BaseModel):
    model: str
    name: str
    benchmark: MarketDirectionExperimentPairRead
    panel: MarketDirectionExperimentPairRead
    validation: MarketDirectionExperimentPairRead
    weak_breadth: MarketDirectionExperimentPairRead | None = None
    years: tuple[MarketDirectionExperimentYearRead, ...]
    latest_probability: Probability
    fields_added: tuple[MarketDirectionFeatureRead, ...]
    active_folds: int


class MarketDirectionRefinementRead(BaseModel):
    frozen_through: date
    threshold: Probability
    benchmark: str
    index_count: int
    test_from: date
    test_through: date
    forward_mature_dates: int
    baselines: MarketDirectionNaiveScoresRead
    panel_baselines: MarketDirectionNaiveScoresRead
    data_sources: tuple[MarketDirectionRefinementSourceRead, ...]
    comparisons: tuple[MarketDirectionRefinementTrialRead, ...]


class MarketDirectionBasisTailRead(BaseModel):
    samples: int
    recall: Probability


class MarketDirectionBasisCalibrationBinRead(BaseModel):
    label: str
    count: int
    probability: Probability
    actual: Probability


class MarketDirectionBasisCalibrationRead(BaseModel):
    high_count: int
    high_probability: Probability | None
    high_actual: Probability | None
    matched_high_count: int
    matched_high_probability: Probability | None
    matched_high_actual: Probability | None
    matched_high_brier: float | None
    bins: tuple[MarketDirectionBasisCalibrationBinRead, ...]


class MarketDirectionBasisPhaseRead(BaseModel):
    offset: int
    dates: int
    delta: float


class MarketDirectionBasisTrialRead(BaseModel):
    model: str
    name: str
    benchmark: MarketDirectionExperimentPairRead
    panel: MarketDirectionExperimentPairRead
    validation: MarketDirectionExperimentPairRead
    without_2025: MarketDirectionExperimentPairRead
    panel_without_2025: MarketDirectionExperimentPairRead
    roll_window: MarketDirectionExperimentPairRead
    roll_free: MarketDirectionExperimentPairRead
    weak_breadth: MarketDirectionExperimentPairRead
    tail_2: MarketDirectionBasisTailRead | None
    tail_5: MarketDirectionBasisTailRead | None
    calibration: MarketDirectionBasisCalibrationRead
    phases: tuple[MarketDirectionBasisPhaseRead, ...]
    years: tuple[MarketDirectionExperimentYearRead, ...]
    active_folds: int
    latest_probability: Probability


class MarketDirectionBasisAuditRead(BaseModel):
    standard_quotes: int
    actual_contracts: int
    mapped_sessions: int
    comparable_sessions: int
    price_match_sessions: int
    price_mismatch_sessions: int
    mapping_change_sessions: int
    same_contract_sessions: int
    fixed_maturity_sessions: int
    valid_fixed_change_sessions: int


class MarketDirectionBasisReviewRead(BaseModel):
    as_of: date
    threshold: Probability
    index_count: int
    benchmark: str
    test_from: date
    test_through: date
    forward_mature_dates: int
    audit: MarketDirectionBasisAuditRead
    comparisons: tuple[MarketDirectionBasisTrialRead, ...]
    baselines: MarketDirectionNaiveScoresRead
    panel_baselines: MarketDirectionNaiveScoresRead


class MarketDirectionFrequencyMetricsRead(BaseModel):
    dates: int
    samples: int
    accuracy: Probability
    balanced_accuracy: Probability | None
    up_recall: Probability | None
    not_up_recall: Probability | None
    auc: Probability | None
    brier: Probability
    log_loss: float


class MarketDirectionFrequencyScopesRead(BaseModel):
    common: MarketDirectionFrequencyMetricsRead
    native: MarketDirectionFrequencyMetricsRead
    panel: MarketDirectionFrequencyMetricsRead
    validation: MarketDirectionFrequencyMetricsRead
    weak: MarketDirectionFrequencyMetricsRead
    without_2025: MarketDirectionFrequencyMetricsRead
    roll_free: MarketDirectionFrequencyMetricsRead


class MarketDirectionFrequencyTrialRead(BaseModel):
    model: str
    name: str
    scopes: MarketDirectionFrequencyScopesRead
    interval: MarketDirectionIntervalRead


class MarketDirectionFrequencyNaiveRead(BaseModel):
    always_up: Probability
    always_not_up: Probability
    random: Probability


class MarketDirectionFrequencyHorizonRead(BaseModel):
    horizon: Literal[1, 5, 20, 60]
    threshold: Probability
    test_from: date
    test_through: date
    native_through: date
    baseline: MarketDirectionFrequencyNaiveRead
    validation_candidate: str
    comparisons: tuple[MarketDirectionFrequencyTrialRead, ...]


class MarketDirectionTimeFrequencyRead(BaseModel):
    as_of: date
    benchmark: str
    index_count: int
    history_start: date
    history_end: date
    forward_mature_dates: int
    folds: int
    horizons: tuple[MarketDirectionFrequencyHorizonRead, ...]


class MarketDirectionValidationIntervalsRead(BaseModel):
    accuracy: MarketDirectionIntervalRead
    brier: MarketDirectionIntervalRead


class MarketDirectionValidationScopesRead(BaseModel):
    common: MarketDirectionFrequencyMetricsRead
    panel: MarketDirectionFrequencyMetricsRead
    native: MarketDirectionFrequencyMetricsRead
    validation: MarketDirectionFrequencyMetricsRead
    weak: MarketDirectionFrequencyMetricsRead
    without_2025: MarketDirectionFrequencyMetricsRead


class MarketDirectionValidationYearRead(MarketDirectionFrequencyMetricsRead):
    year: int


class MarketDirectionValidationTrialRead(BaseModel):
    model: str
    name: str
    scopes: MarketDirectionValidationScopesRead
    intervals: MarketDirectionValidationIntervalsRead
    against_ridge: MarketDirectionValidationIntervalsRead | None = None
    weak_intervals: MarketDirectionValidationIntervalsRead | None = None
    tail_5: MarketDirectionBasisTailRead
    positive_phases: int
    years: tuple[MarketDirectionValidationYearRead, ...]


class MarketDirectionValidationCohortRead(BaseModel):
    dimension: str
    label: str
    metrics: dict[str, MarketDirectionFrequencyMetricsRead]


class MarketDirectionValidationHorizonRead(BaseModel):
    horizon: Literal[1, 5, 20, 60]
    threshold: Probability
    test_from: date
    test_through: date
    native_through: date
    models: tuple[MarketDirectionValidationTrialRead, ...]
    prospective_models: tuple[str, ...]
    naive: MarketDirectionFrequencyNaiveRead
    diagnostics: tuple[MarketDirectionValidationCohortRead, ...] = ()


class MarketDirectionDisagreementRead(BaseModel):
    samples: int
    disagreements: int
    candidate_correct: int
    reference_correct: int
    net_correct: int
    switched_up: int
    switched_not_up: int
    disagreement_days: int


class MarketDirectionProspectiveHorizonRead(BaseModel):
    horizon: Literal[1, 5, 20, 60]
    pending_dates: int
    mature_dates: int
    pending_predictions: int
    mature_predictions: int
    metrics: dict[str, MarketDirectionFrequencyMetricsRead] = Field(default_factory=dict)
    benchmark_disagreement: dict[str, MarketDirectionDisagreementRead] = Field(default_factory=dict)


class MarketDirectionProspectiveProgressRead(BaseModel):
    first_recorded_at: datetime | None = None
    through: date | None = None
    periods: tuple[MarketDirectionProspectiveHorizonRead, ...]


class MarketDirectionValidationRead(BaseModel):
    frozen_through: date
    benchmark: str
    index_count: int
    study_id: str
    forward: MarketDirectionProspectiveProgressRead
    horizons: tuple[MarketDirectionValidationHorizonRead, ...]


class MarketDirectionConditionPhaseRead(BaseModel):
    offset: int
    dates: int
    accuracy: Probability
    brier: Probability


class MarketDirectionConditionScopeRead(BaseModel):
    key: Literal["main", "panel", "decline", "q2_2024", "decline_2024", "weak"]
    dates: int
    samples: int


class MarketDirectionConditionGateRead(BaseModel):
    active_dates: int
    panel_active_rows: int
    width: Probability | None


class MarketDirectionConditionTrialRead(BaseModel):
    model: str
    name: str
    scores: dict[str, MarketDirectionFrequencyMetricsRead]
    disagreement: MarketDirectionDisagreementRead
    reference_disagreement: MarketDirectionDisagreementRead
    panel_disagreement: MarketDirectionDisagreementRead
    intervals: MarketDirectionValidationIntervalsRead
    tail_5_samples: int
    tail_5_recall: Probability
    phases: tuple[MarketDirectionConditionPhaseRead, ...]


class MarketDirectionConditionHorizonRead(BaseModel):
    horizon: Literal[1, 5, 20, 60]
    reference: str
    threshold: Probability
    test_from: date
    test_through: date
    scopes: tuple[MarketDirectionConditionScopeRead, ...]
    gate: MarketDirectionConditionGateRead
    trials: tuple[MarketDirectionConditionTrialRead, ...]


class MarketDirectionConditionRead(BaseModel):
    as_of: date
    benchmark: str
    index_count: int
    study_id: str
    base_study_id: str
    forward: MarketDirectionProspectiveProgressRead
    horizons: tuple[MarketDirectionConditionHorizonRead, ...]


class MarketDirectionTransferTrialRead(BaseModel):
    model: Literal["published", "market_ridge", "aggregate_ridge", "transfer_ridge"]
    name: str
    scopes: dict[
        Literal["common", "panel", "native", "validation"], MarketDirectionFrequencyMetricsRead
    ]
    years: tuple[MarketDirectionValidationYearRead, ...]


class MarketDirectionTransferHorizonRead(BaseModel):
    horizon: Literal[1, 5, 20, 60]
    threshold: Probability
    first: date
    last: date
    trials: tuple[MarketDirectionTransferTrialRead, ...]
    transfer_effect: dict[Literal["main", "panel"], MarketDirectionValidationIntervalsRead]


class MarketDirectionTransferStockRead(BaseModel):
    rows: int
    stocks: int
    dates: int
    start: date
    through: date


class MarketDirectionTransferFitRead(BaseModel):
    stock_folds: int
    stock_rows_5: int
    stock_rows_20: int


class MarketDirectionTransferMembershipRead(BaseModel):
    index: str
    snapshot_date: date
    known_at: datetime
    members: int
    scored: int
    scored_weight: Probability
    probability_5: Probability | None
    probability_20: Probability | None


class MarketDirectionStockTransferRead(BaseModel):
    as_of: date
    scope: str
    stock: MarketDirectionTransferStockRead
    latest: MarketDirectionTransferFitRead
    earliest_oof: date
    index_count: int
    membership: tuple[MarketDirectionTransferMembershipRead, ...]
    study_id: str
    base_study_id: str
    forward: MarketDirectionProspectiveProgressRead
    horizons: tuple[MarketDirectionTransferHorizonRead, ...]


class MarketDirectionFactorGroupScoresRead(BaseModel):
    baseline: MarketDirectionFrequencyMetricsRead
    candidate: MarketDirectionFrequencyMetricsRead
    active_days: int
    active_samples: int
    active_baseline: MarketDirectionFrequencyMetricsRead | None
    active_candidate: MarketDirectionFrequencyMetricsRead | None
    intervals: MarketDirectionValidationIntervalsRead
    disagreement: MarketDirectionDisagreementRead


class MarketDirectionFactorGroupYearRead(BaseModel):
    year: int
    baseline: MarketDirectionFrequencyMetricsRead
    candidate: MarketDirectionFrequencyMetricsRead
    active_days: int


class MarketDirectionFactorGroupTrialRead(BaseModel):
    key: Literal["risk_tail", "crowding", "limit_sentiment", "valuation"]
    name: str
    fields: tuple[str, ...]
    scores: dict[Literal["main", "panel", "native"], MarketDirectionFactorGroupScoresRead]
    verdict: Literal["insufficient", "promising", "inconclusive"]
    years: tuple[MarketDirectionFactorGroupYearRead, ...]


class MarketDirectionFactorGroupHorizonRead(BaseModel):
    horizon: Literal[1, 5, 20, 60]
    threshold: Probability
    reference: str
    reference_key: str
    first: date
    last: date
    trials: tuple[MarketDirectionFactorGroupTrialRead, ...]


class MarketDirectionFactorGroupCoverageRead(BaseModel):
    key: str
    name: str
    first: date | None
    last: date | None
    dates: int
    description: str


class MarketDirectionFactorGroupRead(BaseModel):
    as_of: date
    study_id: str
    base_study_id: str
    index_count: int
    coverage: tuple[MarketDirectionFactorGroupCoverageRead, ...]
    gaps: tuple[str, ...]
    forward: MarketDirectionProspectiveProgressRead
    horizons: tuple[MarketDirectionFactorGroupHorizonRead, ...]


class MarketDirectionDefaultReleaseRead(BaseModel):
    approved_on: date
    study_id: str
    selection: Literal["historical_direction_accuracy"]
    reference_report: str


class MarketDirectionBinaryForecastRead(MarketDirectionForecastBaseRead):
    target: Literal["return_positive"]
    overview: tuple[MarketDirectionBinaryOverviewRead, ...]
    indices: tuple[MarketDirectionBinaryIndexRead, ...]
    direction_optimization: MarketDirectionOptimizationRead | None = None
    direction_experiments: MarketDirectionExperimentsRead | None = None
    direction_refinement: MarketDirectionRefinementRead | None = None
    direction_basis_review: MarketDirectionBasisReviewRead | None = None
    direction_time_frequency: MarketDirectionTimeFrequencyRead | None = None
    direction_validation: MarketDirectionValidationRead | None = None
    direction_condition: MarketDirectionConditionRead | None = None
    direction_stock_transfer: MarketDirectionStockTransferRead | None = None
    direction_factor_groups: MarketDirectionFactorGroupRead | None = None
    default_release: MarketDirectionDefaultReleaseRead | None = None


class MarketDirectionForecastRead(MarketDirectionForecastBaseRead):
    """三类口径用于读取已经发布的历史研究制品。"""

    overview: tuple[MarketDirectionOverviewRead, ...]
    indices: tuple[MarketDirectionIndexRead, ...]


class MarketDirectionResearchRead(PublishedPredictionRead):
    state: Literal["available", "no_data"]
    message: str | None = None
    forecast: MarketDirectionBinaryForecastRead | MarketDirectionForecastRead | None = None
    source_versions: tuple[str, ...] = ()


class MarketRiskScoreRead(BaseModel):
    task: Literal[
        "expected_return", "volatility", "quantiles", "historical_quantiles",
        "loss_probability", "up_probability",
        "adverse_excursion", "maximum_drawdown",
    ]
    model: str
    prediction: float
    metric: Literal["mae", "pinball", "brier"]
    score: float | None
    samples: int


class MarketRiskValidationRead(BaseModel):
    sample_date: date
    label_end: date
    realized_return: float
    realized_volatility: float
    adverse_excursion: float | None
    maximum_drawdown: float
    forecasts: dict[str, dict[str, float]]


class MarketRiskForecastRead(BaseModel):
    sample_date: date
    horizon: int
    loss_threshold: float
    training_dates: int
    training_loss_events: int
    last_training_label_end: date
    feature_count: int
    scores: tuple[MarketRiskScoreRead, ...]
    validation: tuple[MarketRiskValidationRead, ...]
    observed_loss_rate: float | None
    mean_predicted_loss_rate: float | None
    quantile_interval_coverage: float | None
    observed_p10_rate: float | None
    messages: tuple[str, ...]
    result_hash: str


class MarketRiskPredictionRead(PublishedPredictionRead):
    state: Literal["available", "no_data"]
    message: str | None = None
    benchmark: str | None = None
    forecast: MarketRiskForecastRead | None = None
    source_versions: tuple[str, ...] = ()


class PredictionReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    run_ids: Annotated[list[UUID], Field(min_length=2, max_length=8)]
    sample_date: date
    round_trip_cost_bps: Annotated[float, Field(strict=True, ge=0, le=10000)]
    max_positions: Annotated[int, Field(strict=True, ge=1, le=64)]

    @field_validator("run_ids")
    @classmethod
    def distinct_runs(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("请提供不同的运行编号。")
        return value


class SecurityForecastReviewRead(BaseModel):
    entity_id: str
    gross_return: float
    net_return: float
    member_low: float
    member_high: float
    member_disagreement: float


class SimulatedForecastWeightRead(BaseModel):
    entity_id: str
    weight: float


class PredictionReviewRead(BaseModel):
    sample_date: date
    horizon: int
    round_trip_cost_bps: float
    dataset_id: str
    prediction_hashes: tuple[str, ...]
    rows: tuple[SecurityForecastReviewRead, ...]
    simulated_weights: tuple[SimulatedForecastWeightRead, ...]
    cash_weight: float
    portfolio_net_return: float
    portfolio_member_low: float
    portfolio_member_high: float
    portfolio_scenarios: tuple[float, ...]
    result_hash: str
