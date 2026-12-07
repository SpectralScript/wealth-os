"""WealthOS 到 WealthQuant 的唯一应用端口。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Protocol

from app.domain.adjustment_proposals import AdjustmentInput, AdjustmentResult
from app.domain.fixed_backtest import (
    FixedBacktestCreate,
    FixedBacktestInput,
    FixedBacktestOverview,
    RealMarketSnapshot,
    RealMarketSource,
)
from app.domain.model_baseline import ModelBaselineInput
from app.domain.model_experiments import ModelExperimentPlan, ModelExperimentReceipt
from app.domain.model_validation import ModelValidationInput
from app.domain.portfolio_admission import AdmissionResult, AdmissionSource, AdmissionStudyRequest
from app.domain.portfolio_performance import PerformanceBenchmark, PerformanceFacts
from app.domain.portfolio_valuation import ValuationNative
from app.domain.strategy_applications import (
    PortfolioInput,
    StrategyPolicySnapshot,
    StrategyPortfolioSnapshot,
)
from app.domain.strategy_certification import (
    CertificationPlan,
    CertificationReport,
    CertificationSubmission,
)
from app.domain.strategy_comparison import StrategyRelativeReturns
from app.domain.strategy_runs import StrategyRunInput
from app.domain.trading_edge import (
    EarningsValuationRead,
    EarningsValuationScenario,
    ExpectancyRead,
    ExpectancyScenario,
    FundamentalRepricingRead,
    FundamentalRepricingScenario,
    ResidualReturnRead,
    ResidualReturnScenario,
)


class QuantGatewayError(RuntimeError):
    """WealthQuant 调用失败，且已在平台边界完成错误收敛。"""

    code = "quant_execution_failed"


class QuantGatewayIncompatibleError(QuantGatewayError):
    """已安装的 WealthQuant 版本、API 或能力与平台不兼容。"""

    code = "quant_operation_unavailable"


class QuantGatewayDependencyError(QuantGatewayError):
    """请求的可选量化运行时在当前部署中不可用。"""

    code = "quant_dependency_unavailable"


class QuantGatewayArtifactError(QuantGatewayError):
    """制品保存或回读失败，原始存储详情已在平台边界隐藏。"""

    code = "quant_artifact_invalid"


class QuantGatewayInputError(QuantGatewayError):
    """量化输入不满足已准入操作的公共契约。"""

    code = "quant_input_invalid"


class QuantDatasetNotReadyError(QuantGatewayInputError):
    """公共 Dataset 就绪门禁未通过，不允许派发依赖它的操作。"""

    code = "quant_dataset_not_ready"


class QuantFactorNoSamplesError(QuantGatewayInputError):
    """固定评估没有可用的完整样本或有效截面。"""


@dataclass(frozen=True, slots=True)
class QuantCompatibilityReport:
    package_version: str
    public_api_version: str
    capabilities: tuple[str, ...]
    schema_versions: Mapping[str, str]
    optional_dependencies: Mapping[str, bool]
    compatible: bool
    missing_capabilities: tuple[str, ...]
    broker_write_capability: bool
    automatic_model_adoption: bool


@dataclass(frozen=True, slots=True)
class QuantSourceField:
    name: str
    type: str
    nullable: bool
    unit: str | None


@dataclass(frozen=True, slots=True)
class QuantFactorCategory:
    code: str
    name: str
    group_code: str
    group_name: str
    description: str


FactorPublicationKind = Literal["study", "comparison", "monitoring"]


@dataclass(frozen=True, slots=True)
class QuantFactorSummary:
    name: str
    description: str
    definition_hash: str
    availability_reason: str | None
    category: QuantFactorCategory
    meaning: str | None = None


@dataclass(frozen=True, slots=True)
class QuantFactorCoverage:
    code: str
    name: str
    formula: str
    status: Literal["registered", "fixed_cross_section", "missing_dependencies"]
    field: str | None
    note: str
    usage_tags: tuple[Literal["predictor", "risk", "control"], ...] = ()


@dataclass(frozen=True, slots=True)
class QuantFactorConsolidation:
    previous: str
    preferred: str
    reason: str
    previous_category: QuantFactorCategory
    previous_code: str | None = None
    previous_label: str | None = None


QuantFactorObjectType = Literal[
    "stock", "etf", "market_board", "industry_board", "theme_board", "custom_board"
]


@dataclass(frozen=True, slots=True)
class QuantFactorCatalogEntry:
    category: QuantFactorCategory
    definition: QuantFactorSummary | None
    coverage: QuantFactorCoverage
    object_types: tuple[QuantFactorObjectType, ...]
    factor_id: str
    window: str | None
    value_transform: str | None
    is_default_definition: bool
    consolidated: tuple[QuantFactorConsolidation, ...] = ()


@dataclass(frozen=True, slots=True)
class QuantFactorWindowVariant:
    value: str
    label: str
    field: str
    code: str
    name: str


@dataclass(frozen=True, slots=True)
class QuantFactorWindowTemplate:
    key: str
    default_field: str
    variants: tuple[QuantFactorWindowVariant, ...]


@dataclass(frozen=True, slots=True)
class QuantFactorCatalog:
    source_identity: str
    categories: tuple[QuantFactorCategory, ...]
    research_card_counts: Mapping[str, int]
    entries: tuple[QuantFactorCatalogEntry, ...]
    window_templates: tuple[QuantFactorWindowTemplate, ...] = ()


@dataclass(frozen=True, slots=True)
class QuantFactorDependency:
    column: str
    sources: tuple[str, ...]
    frequency: str | None
    observation_lag_sessions: int | None


@dataclass(frozen=True, slots=True)
class QuantFactorReference:
    title: str
    url: str | None


@dataclass(frozen=True, slots=True)
class QuantFactorMetadata:
    factor_id: str
    description: str
    roles: tuple[str, ...]
    expected_direction: str
    candidate_horizons: tuple[int, ...]
    sources: tuple[QuantFactorReference, ...]
    research_status: str
    output_frequency: str | None
    native_frequency: str | None
    observation_timing: str | None
    availability_rule: str | None
    input_missing_policies: tuple[str, ...]
    requires_history_start: bool
    warmup_sessions: int | None
    intermediate_factors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QuantFactorParameterOption:
    definition_id: str
    label: str


@dataclass(frozen=True, slots=True)
class QuantFactorDetail:
    source_identity: str
    factor: QuantFactorSummary
    version: int
    calculation_id: str
    parameters: Mapping[str, object]
    output_column: str
    fields: tuple[QuantSourceField, ...]
    dependencies: tuple[QuantFactorDependency, ...]
    window_length: int
    window_unit: str
    minimum_observations: int
    window_end_lag: int
    calendar_id: str | None
    knowledge_time_field: str
    eligibility_lag_sessions: int
    adjustment: str
    hypothesis: str | None
    assumptions: tuple[str, ...]
    invalidation_conditions: tuple[str, ...]
    coverage: QuantFactorCoverage
    object_types: tuple[QuantFactorObjectType, ...]
    etf_dependencies: tuple[QuantFactorDependency, ...]
    metadata: QuantFactorMetadata
    consolidation: QuantFactorConsolidation | None = None
    window_template: QuantFactorWindowTemplate | None = None
    parameter_options: tuple[QuantFactorParameterOption, ...] = ()


@dataclass(frozen=True, slots=True)
class QuantInputDefinition:
    kind: str
    name: str
    definition_hash: str
    description: str
    fields: tuple[QuantSourceField, ...]
    declaration_reason: str | None
    input_assets: tuple[str, ...]
    evaluation_reason: str | None = None


@dataclass(frozen=True, slots=True)
class QuantInputDefinitions:
    source_identity: str
    items: tuple[QuantInputDefinition, ...]
    readiness_policies: Mapping[str, Mapping[str, float | int | bool]] = field(default_factory=dict)
    window_templates: tuple[QuantFactorWindowTemplate, ...] = ()


@dataclass(frozen=True, slots=True)
class QuantSourceDataCapability:
    name: str
    schema_hash: str
    history_mode: str
    fields: tuple[QuantSourceField, ...]


@dataclass(frozen=True, slots=True)
class QuantSourceCapability:
    connector_code: str
    dependency_installed: bool
    dependency_version: str | None
    data_types: tuple[QuantSourceDataCapability, ...]
    native_methods: tuple[str, ...]
    source_identity: str
    probe_supported: bool = False


@dataclass(frozen=True, slots=True)
class QuantFixedDataVersion:
    version_id: str
    data_name: str
    kind: str
    schema_hash: str
    history_mode: str
    fields: tuple[QuantSourceField, ...]
    primary_key: tuple[str, ...]
    business_time_fields: tuple[str, ...]
    known_at_field: str
    business_time_start: str | None
    business_time_end: str | None
    physical_rows: int
    encoded_bytes: int
    partition_count: int
    upstream_versions: tuple[str, ...]
    source_names: tuple[str, ...]
    recipe_hash: str
    source_identity: str


@dataclass(frozen=True, slots=True)
class QuantLineageVersion:
    version_id: str
    data_name: str
    kind: str
    declared_history_mode: str
    recipe_hash: str
    upstream_versions: tuple[str, ...]
    source_snapshot_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QuantLineageSource:
    snapshot_id: str
    source_name: str
    data_name: str
    raw_version_id: str
    retrieved_at: str
    row_count: int


@dataclass(frozen=True, slots=True)
class QuantFixedDataInspection:
    version_id: str
    history_mode: str
    versions: tuple[QuantLineageVersion, ...]
    sources: tuple[QuantLineageSource, ...]
    verified_rows: int
    verification_query_hash: str
    source_identity: str


@dataclass(frozen=True, slots=True)
class QuantFixedDataQuery:
    version_id: str
    range_field: str
    range_start: date
    range_end: date
    columns: tuple[str, ...]
    revision_view: str = "latest_within_version"
    symbol_field: str | None = None
    symbols: tuple[str, ...] = ()
    as_of: datetime | None = None
    workspace_key: str = ""
    expanded: bool = False


@dataclass(frozen=True, slots=True)
class QuantDataPreparationRequest:
    input_json: str


@dataclass(frozen=True, slots=True)
class QuantDatasetRequest:
    input_json: str


@dataclass(frozen=True, slots=True)
class QuantFactorEvaluationRequest:
    input_json: str


@dataclass(frozen=True, slots=True)
class QuantDatasetInspectionRequest:
    dataset_id: str
    workspace_key: str
    policy_json: str


@dataclass(frozen=True, slots=True)
class QuantFactorPage:
    """已认证请求的显示范围与同一固定读取的续页位置。"""

    start: date | None = None
    end: date | None = None
    symbols: tuple[str, ...] = ()
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class QuantFactorValuesRequest:
    dataset: QuantDatasetInspectionRequest
    factor: str
    definition_hash: str | None
    page: QuantFactorPage | None = None
    transform_json: str | None = None


@dataclass(frozen=True, slots=True)
class QuantFixedDataResult:
    version_id: str
    query_hash: str
    columns: tuple[str, ...]
    rows: tuple[Mapping[str, str | int | float | bool | None], ...]
    scanned_rows: int
    scanned_partitions: int
    source_identity: str


@dataclass(frozen=True, slots=True)
class QuantPortfolioValuationRequest:
    account_id: str
    valued_at: datetime
    base_currency: str
    price_version_id: str
    positions: Mapping[str, Decimal]
    cash: Mapping[str, Decimal]
    prices: Mapping[str, Decimal]
    business_input_hash: str
    source_identity: str


@dataclass(frozen=True, slots=True)
class QuantPortfolioValuationResult:
    state: dict[str, object]
    valuation: dict[str, object]


@dataclass(frozen=True, slots=True)
class QuantPortfolioPerformanceRequest:
    start: ValuationNative
    end: ValuationNative
    facts: PerformanceFacts
    benchmark: PerformanceBenchmark
    source_identity: str


@dataclass(frozen=True, slots=True)
class QuantArtifactReference:
    artifact_hash: str
    kind: str
    media_type: str
    byte_count: int
    locator: str
    manifest_hash: str


@dataclass(frozen=True, slots=True)
class QuantArtifactManifestResult:
    reference: QuantArtifactReference
    created_at: datetime
    metadata: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class QuantArtifactReadResult:
    reference: QuantArtifactReference
    value: object


@dataclass(frozen=True, slots=True)
class QuantDataCatalogRequest:
    layer: str | None = None
    asset_key: str | None = None
    as_of_lte: datetime | None = None
    include_quarantine: bool = False
    limit: int = 100


@dataclass(frozen=True, slots=True)
class QuantDataPartitionSummary:
    partition_key: Mapping[str, str]
    object_hash: str
    schema_hash: str
    row_count: int
    byte_count: int
    effective_start: datetime
    effective_end: datetime
    known_start: datetime
    known_end: datetime
    input_snapshot_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QuantDataSnapshotSummary:
    identity: QuantSnapshotIdentity
    disposition: str
    quality_status: str
    as_of: datetime
    created_at: datetime
    row_count: int
    partition_count: int
    byte_count: int = 0
    input_snapshot_ids: tuple[str, ...] = ()
    partitions: tuple[QuantDataPartitionSummary, ...] = ()


@dataclass(frozen=True, slots=True)
class QuantDataBuildRequest:
    snapshot_write: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class QuantDataBuildResult:
    snapshot: QuantDataSnapshotSummary
    reused_existing_manifest: bool


@dataclass(frozen=True, slots=True)
class QuantDataReadRequest:
    contract: Mapping[str, object]
    snapshot_id: str
    partition_keys: tuple[Mapping[str, str], ...]
    columns: tuple[str, ...] = ()
    effective_start: datetime | None = None
    effective_end: datetime | None = None
    known_at_lte: datetime | None = None
    ingested_at_lte: datetime | None = None
    max_rows: int = 100_000


@dataclass(frozen=True, slots=True)
class QuantDataReadResult:
    snapshot: QuantDataSnapshotSummary
    columns: tuple[str, ...]
    rows: tuple[Mapping[str, object], ...]
    candidate_row_count: int
    returned_row_count: int


@dataclass(frozen=True, slots=True)
class QuantCanonicalDataReadRequest:
    """按 WealthQuant catalog 选择最新 canonical Snapshot 并执行有界读取。"""

    asset_key: str
    columns: tuple[str, ...]
    effective_start: datetime
    effective_end: datetime
    known_at_lte: datetime
    max_rows: int = 100_000


@dataclass(frozen=True, slots=True)
class QuantCanonicalDataReadResult:
    snapshot: QuantDataSnapshotSummary
    columns: tuple[str, ...]
    rows: tuple[Mapping[str, object], ...]
    candidate_row_count: int
    returned_row_count: int


@dataclass(frozen=True, slots=True)
class QuantSourceProbeRequest:
    """一次不落库的来源连通性检查；secret 只存在于调用栈。"""

    connector_code: str
    credentials: Mapping[str, str] = field(repr=False)


@dataclass(frozen=True, slots=True)
class QuantSourceProbeResult:
    capability_code: str
    kind: str
    status: str
    latency_ms: int
    error_category: str | None = None
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class QuantExperimentDefinitionRequest:
    experiment_id: str
    name: str
    objective: str
    tags: tuple[str, ...]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class QuantExperimentDefinitionResult:
    experiment_id: str
    name: str
    objective: str
    tags: tuple[str, ...]
    created_at: datetime
    experiment_hash: str


@dataclass(frozen=True, slots=True)
class QuantMetricResult:
    name: str
    split: str
    value: float
    direction: str


@dataclass(frozen=True, slots=True)
class QuantResearchRunResult:
    run_id: str
    experiment_id: str
    dataset_snapshot_id: str
    status: str
    run_hash: str
    completed_at: datetime
    metrics: tuple[QuantMetricResult, ...]
    artifacts: tuple[QuantArtifactReference, ...]
    failure_code: str | None = None
    failure_message: str | None = None


@dataclass(frozen=True, slots=True)
class QuantModelTrainingRequest:
    training: Mapping[str, object]
    model_id: str | None = None
    model_version: str | None = None
    register_candidate: bool = True


@dataclass(frozen=True, slots=True)
class QuantModelTrainingResult:
    run: QuantResearchRunResult
    validation_status: str
    model_state_hash: str
    model_artifact: QuantArtifactReference
    prediction_artifact: QuantArtifactReference
    validation_artifact: QuantArtifactReference
    trials_artifact: QuantArtifactReference
    registration_hash: str | None = None
    registration_status: str | None = None


@dataclass(frozen=True, slots=True)
class QuantModelApproval:
    actor_ref: str
    purpose: str
    approved_at: datetime
    valid_until: datetime
    rollback_model_version: str | None = None


@dataclass(frozen=True, slots=True)
class QuantModelTransitionRequest:
    model_id: str
    model_version: str
    target: str
    created_at: datetime
    expected_registration_hash: str
    approval: QuantModelApproval | None = None


@dataclass(frozen=True, slots=True)
class QuantModelRegistrationResult:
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
    model_artifact: QuantArtifactReference
    validation_artifact: QuantArtifactReference
    dataset_snapshot: QuantSnapshotIdentity
    metrics: tuple[QuantMetricResult, ...]
    approval: QuantModelApproval | None = None


@dataclass(frozen=True, slots=True)
class QuantQlibWorkflowRequest:
    dataset: Mapping[str, object]
    workflow: Mapping[str, object]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class QuantQlibWorkflowResult:
    contract: str
    engine: str
    dataset_snapshot_id: str
    promotion_eligible: bool
    prediction_count: int
    result_hash: str
    artifact: QuantArtifactReference
    recorder: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class QuantRiskRequest:
    covariance: Mapping[str, Mapping[str, float]]
    weights: Mapping[str, float]
    annualization_factor: int = 252


@dataclass(frozen=True, slots=True)
class QuantCovarianceRequest:
    returns: Mapping[str, Sequence[float]]
    shrinkage: float = 0.10
    annualization_factor: int = 1
    minimum_observations: int = 60


@dataclass(frozen=True, slots=True)
class QuantCovarianceResult:
    assets: tuple[str, ...]
    covariance: Mapping[str, Mapping[str, float]]
    correlation: Mapping[str, Mapping[str, float]]
    observation_count: int
    shrinkage: float
    annualization_factor: int
    model_version: str


@dataclass(frozen=True, slots=True)
class QuantRiskResult:
    daily_variance: float
    annualized_volatility: float
    daily_var_95: float
    daily_expected_shortfall_95: float
    concentration_hhi: float
    variance_contributions: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class QuantTailRiskRequest:
    returns: Mapping[str, Sequence[float]]
    weights: Mapping[str, float]
    minimum_observations: int = 60
    scenario_count: int = 5


@dataclass(frozen=True, slots=True)
class QuantTailRiskResult:
    observation_count: int
    tail_observation_count: int
    historical_var_95: float
    historical_expected_shortfall_95: float
    worst_daily_loss: float
    maximum_drawdown: float
    worst_observation_index: int
    return_semantics: str


@dataclass(frozen=True, slots=True)
class QuantForwardRiskRequest:
    returns: Mapping[str, Sequence[float]]
    weights: Mapping[str, float]
    covariance: Mapping[str, Mapping[str, float]]
    total_equity: float
    minimum_observations: int = 60
    horizon_days: int = 20
    paths_per_engine: int = 10_000


@dataclass(frozen=True, slots=True)
class QuantForwardRiskResult:
    model_version: str
    horizon_days: int
    paths_per_engine: int
    total_path_count: int
    seed: int
    conservative: Mapping[str, float | str]


@dataclass(frozen=True, slots=True)
class QuantLinearConstraint:
    code: str
    label: str
    coefficients: Mapping[str, float]
    minimum: float | None = None
    maximum: float | None = None


class QuantOptimizationEngine(StrEnum):
    DETERMINISTIC = "deterministic"
    CVXPY = "cvxpy"


@dataclass(frozen=True, slots=True)
class QuantOptimizationRequest:
    covariance: Mapping[str, Mapping[str, float]]
    anchor_weights: Mapping[str, float]
    asset_bounds: Mapping[str, tuple[float, float]]
    max_turnover: float
    l2_gamma: float = 0.0
    linear_constraints: tuple[QuantLinearConstraint, ...] = ()
    engine: QuantOptimizationEngine = QuantOptimizationEngine.DETERMINISTIC
    solver: str | None = None


@dataclass(frozen=True, slots=True)
class QuantOptimizationResult:
    weights: Mapping[str, float]
    annualized_volatility: float
    turnover: float
    objective_value: float
    constraint_statuses: Mapping[str, str]
    optimizer: str


@dataclass(frozen=True, slots=True)
class QuantFactorRiskRequest:
    asset_returns: Mapping[str, Sequence[float]]
    factor_returns: Mapping[str, Sequence[float]]
    ridge: float = 1e-8
    minimum_observations: int = 30
    annualization_factor: int = 252


@dataclass(frozen=True, slots=True)
class QuantFactorRiskResult:
    assets: tuple[str, ...]
    factors: tuple[str, ...]
    exposures: Mapping[str, Mapping[str, float]]
    factor_covariance: Mapping[str, Mapping[str, float]]
    specific_variance: Mapping[str, float]
    asset_covariance: Mapping[str, Mapping[str, float]]
    r_squared: Mapping[str, float]
    observation_count: int
    annualization_factor: int
    model_version: str


@dataclass(frozen=True, slots=True)
class QuantVectorbtScreenRequest:
    close: Mapping[str, Sequence[float]]
    entries: Mapping[str, Sequence[bool]]
    exits: Mapping[str, Sequence[bool]]
    fees: float = 0.0
    frequency: str = "1D"


@dataclass(frozen=True, slots=True)
class QuantVectorbtScreenResult:
    contract: str
    engine_version: str
    metrics: Mapping[str, float]
    promotion_eligible: bool


@dataclass(frozen=True, slots=True)
class QuantSnapshotIdentity:
    snapshot_id: str
    asset_key: str
    layer: str
    contract_version: int
    contract_hash: str
    manifest_hash: str


@dataclass(frozen=True, slots=True)
class QuantBacktestSpec:
    backtest_id: str
    dataset: QuantSnapshotIdentity
    strategy_name: str
    strategy_version: str
    start_date: date
    end_date: date
    initial_cash: Decimal
    seed: int = 0


@dataclass(frozen=True, slots=True)
class QuantMarketBar:
    instrument_id: str
    trade_date: date
    open: Decimal
    close: Decimal
    volume: int
    suspended: bool = False
    upper_limit: Decimal | None = None
    lower_limit: Decimal | None = None
    split_factor: Decimal = Decimal("1")
    cash_dividend: Decimal = Decimal("0")


@dataclass(frozen=True, slots=True)
class QuantOrderIntent:
    order_id: str
    signal_id: str
    instrument_id: str
    side: str
    quantity: int
    generated_on: date
    execute_on: date


@dataclass(frozen=True, slots=True)
class QuantBacktestRequest:
    spec: QuantBacktestSpec
    bars: tuple[QuantMarketBar, ...]
    orders: tuple[QuantOrderIntent, ...]


@dataclass(frozen=True, slots=True)
class QuantBacktestResult:
    result_hash: str
    total_return: float
    maximum_drawdown: float
    turnover: float
    fill_count: int
    blocked_count: int
    final_equity: Decimal
    final_positions: Mapping[str, int]
    fill_reasons: tuple[str | None, ...]


@dataclass(frozen=True, slots=True)
class QuantSignalResult:
    signal_id: str
    instrument_id: str
    generated_on: date
    score: float


@dataclass(frozen=True, slots=True)
class QuantPITSignalBacktestRequest:
    workflow_id: str
    source_contract: Mapping[str, object]
    scope: Mapping[str, object]
    decision_time: datetime
    created_at: datetime
    execution_date: date
    bars: tuple[QuantMarketBar, ...]
    minimum_history: int = 2
    minimum_volume: int = 1
    signal_threshold: float = 0.0
    order_quantity: int = 100
    initial_cash: Decimal = Decimal("1000000")


@dataclass(frozen=True, slots=True)
class QuantPITSignalBacktestResult:
    universe: QuantDataSnapshotSummary
    feature: QuantDataSnapshotSummary
    dataset: QuantDataSnapshotSummary
    universe_reused: bool
    feature_reused: bool
    dataset_reused: bool
    universe_query_receipt_hash: str
    feature_query_receipt_hash: str
    signals: tuple[QuantSignalResult, ...]
    orders: tuple[QuantOrderIntent, ...]
    backtest: QuantBacktestResult
    fill_dates: tuple[date, ...]
    workflow_hash: str


class QuantGateway(Protocol):
    def certification_windows(self, plan: CertificationPlan) -> dict[str, tuple[date, ...]]: ...

    def evaluate_certification(
        self, plan: CertificationPlan, packet: CertificationSubmission
    ) -> tuple[CertificationReport, str]: ...

    def assess_portfolio_admission(
        self, request: AdmissionStudyRequest
    ) -> tuple[AdmissionResult, AdmissionSource]: ...

    def simulate_trade_expectancy(self, scenario: ExpectancyScenario) -> ExpectancyRead: ...

    def simulate_earnings_valuation(
        self, scenario: EarningsValuationScenario
    ) -> EarningsValuationRead: ...

    def simulate_residual_return(self, scenario: ResidualReturnScenario) -> ResidualReturnRead: ...

    def simulate_fundamental_repricing(
        self, scenario: FundamentalRepricingScenario
    ) -> FundamentalRepricingRead: ...

    def propose_adjustments(self, inputs: AdjustmentInput) -> AdjustmentResult: ...

    def describe_fixed_backtest(self, payload: Mapping[str, object]) -> FixedBacktestOverview: ...

    def compare_fixed_backtest_returns(
        self, baseline: Mapping[str, object], variant: Mapping[str, object]
    ) -> StrategyRelativeReturns: ...

    def read_fixed_backtest(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]: ...

    def save_fixed_backtest(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]: ...

    def run_fixed_backtest(
        self, inputs: FixedBacktestInput, *, source_store: Path, scratch: Path
    ) -> Mapping[str, object]: ...

    def run_model_validation(
        self, inputs: ModelValidationInput, *, source_store: Path, scratch: Path
    ) -> Mapping[str, object]: ...

    def save_model_validation(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]: ...

    def read_model_validation(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]: ...

    def run_model_baseline(
        self, inputs: ModelBaselineInput, *, scratch: Path
    ) -> Mapping[str, object]: ...

    def save_model_baseline(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]: ...

    def read_model_baseline(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]: ...

    def describe_model_experiment(
        self, plan: ModelExperimentPlan, *, workspace_key: str
    ) -> ModelExperimentReceipt: ...

    def prepare_fixed_backtest(
        self,
        native: Mapping[str, object],
        setup: FixedBacktestCreate,
        *,
        source_run_id: str,
        artifact_hash: str,
        strategy_name: str,
        strategy_version: str,
        market: RealMarketSnapshot | None = None,
    ) -> str: ...

    def freeze_backtest_market(
        self, source: RealMarketSource, *, workspace_key: str = ""
    ) -> RealMarketSnapshot: ...

    def run_strategy(
        self,
        entry: object,
        inputs: StrategyRunInput,
        *,
        scratch: Path,
        source_store: Path | None = None,
    ) -> Mapping[str, object]: ...

    def save_strategy_result(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]: ...

    def read_strategy_result(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]: ...

    def prepare_strategy_context(
        self, random_seed: int, logical_time: datetime, portfolio: PortfolioInput | None
    ) -> tuple[StrategyPolicySnapshot, StrategyPortfolioSnapshot | None]: ...

    def bind_strategy_entry(
        self,
        entry: object,
        *,
        name: str,
        version: str,
        parameters: Mapping[str, object],
        package_hash: str,
    ) -> tuple[str, Mapping[str, object]]: ...

    def list_factors(self) -> QuantFactorCatalog: ...

    def describe_factor(
        self, name: str, *, window: str | None = None, value_transform: str | None = None
    ) -> QuantFactorDetail | None: ...

    def describe_input_definitions(self) -> QuantInputDefinitions: ...

    def prepare_data(self, request: QuantDataPreparationRequest) -> Mapping[str, object]: ...

    def create_dataset(self, request: QuantDatasetRequest) -> Mapping[str, object]: ...

    def read_dataset(
        self,
        dataset_id: str,
        *,
        workspace_key: str,
        include_rows: bool = True,
        expanded: bool = False,
    ) -> Mapping[str, object]: ...

    def describe_prepared_dataset(
        self, dataset_id: str, *, workspace_key: str
    ) -> tuple[QuantInputDefinition, ...]: ...

    def inspect_dataset(self, request: QuantDatasetInspectionRequest) -> Mapping[str, object]: ...

    def read_factor_values(self, request: QuantFactorValuesRequest) -> Mapping[str, object]: ...

    def preview_factor(
        self, name: str, *, workspace_key: str, allowed_versions: tuple[str, ...],
        bounds: tuple[date, date] | None, authorized_symbols: tuple[str, ...],
        expanded: bool = False,
        closed_through: date | None = None,
        object_type: str | None = None,
        defer_market: bool = False,
        quick_market: bool = False,
        horizon: int | None = None,
    ) -> Mapping[str, object]: ...

    def model_publications(
        self, *, workspace_key: str, allowed_versions: tuple[str, ...], through: date,
        authorization: str, task: str | None = None, horizon: int | None = None,
        variant: str | None = None, publication_id: str | None = None,
        include_result: bool = False, limit: int = 100,
    ) -> list[dict[str, Any]]: ...

    def factor_input_readiness(
        self, sources: tuple[tuple[str, tuple[str, ...]], ...],
    ) -> dict[str, list[str]]: ...

    def factor_publications(
        self, kind: FactorPublicationKind, *, workspace_key: str,
        allowed_versions: tuple[str, ...], bounds: tuple[date, date] | None,
        authorized_symbols: tuple[str, ...], subject: str | None = None,
        identifier: str | None = None,
    ) -> Sequence[Mapping[str, object]]: ...

    def evaluate_factor(self, request: QuantFactorEvaluationRequest) -> Mapping[str, object]: ...

    def require_dataset_ready(
        self, request: QuantDatasetInspectionRequest
    ) -> Mapping[str, object]: ...
    def catalog_data_versions(self, data_name: str) -> tuple[str, ...]: ...

    def describe_data_version(
        self, version_id: str, *, workspace_key: str = "", expanded: bool = False
    ) -> QuantFixedDataVersion: ...

    def inspect_data_version(
        self, version_id: str, *, workspace_key: str = ""
    ) -> QuantFixedDataInspection: ...

    def query_data_version(self, request: QuantFixedDataQuery) -> QuantFixedDataResult: ...

    def value_portfolio(
        self, request: QuantPortfolioValuationRequest
    ) -> QuantPortfolioValuationResult: ...

    def evaluate_portfolio_performance(
        self, request: QuantPortfolioPerformanceRequest
    ) -> Mapping[str, object]: ...

    def compatibility(self) -> QuantCompatibilityReport: ...

    def describe_sources(self) -> tuple[QuantSourceCapability, ...]: ...

    def list_data_snapshots(
        self, request: QuantDataCatalogRequest
    ) -> tuple[QuantDataSnapshotSummary, ...]: ...

    def build_data_snapshot(self, request: QuantDataBuildRequest) -> QuantDataBuildResult: ...

    def read_data_snapshot(self, request: QuantDataReadRequest) -> QuantDataReadResult: ...

    def read_canonical_data(
        self, request: QuantCanonicalDataReadRequest
    ) -> QuantCanonicalDataReadResult: ...

    def probe_source(self, request: QuantSourceProbeRequest) -> QuantSourceProbeResult: ...

    def define_experiment(
        self, request: QuantExperimentDefinitionRequest
    ) -> QuantExperimentDefinitionResult: ...

    def get_research_run(self, experiment_id: str, run_id: str) -> QuantResearchRunResult: ...

    def list_research_runs(self, experiment_id: str) -> tuple[QuantResearchRunResult, ...]: ...

    def compare_research_runs(
        self,
        experiment_id: str,
        *,
        metric_name: str,
        split: str,
        minimize: bool,
    ) -> tuple[QuantResearchRunResult, ...]: ...

    def inspect_artifact(
        self, reference: QuantArtifactReference
    ) -> QuantArtifactManifestResult: ...

    def read_artifact_json(self, reference: QuantArtifactReference) -> QuantArtifactReadResult: ...

    def train_model(self, request: QuantModelTrainingRequest) -> QuantModelTrainingResult: ...

    def get_model_registration(
        self, model_id: str, model_version: str
    ) -> QuantModelRegistrationResult: ...

    def list_model_registration_history(
        self, model_id: str, model_version: str
    ) -> tuple[QuantModelRegistrationResult, ...]: ...

    def transition_model(
        self, request: QuantModelTransitionRequest
    ) -> QuantModelRegistrationResult: ...

    def run_qlib_workflow(self, request: QuantQlibWorkflowRequest) -> QuantQlibWorkflowResult: ...

    def estimate_close_covariance(
        self,
        closes: Mapping[str, tuple[float, ...]],
        *,
        cash_asset_id: str,
        minimum_observations: int,
        source_identity: str,
    ) -> Mapping[str, Mapping[str, float]]: ...

    def estimate_covariance(self, request: QuantCovarianceRequest) -> QuantCovarianceResult: ...

    def calculate_risk(self, request: QuantRiskRequest) -> QuantRiskResult: ...

    def save_risk_result(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]: ...

    def read_risk_result(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]: ...

    def save_factor_result(
        self,
        payload: Mapping[str, object],
        *,
        store_root: Path,
        created_at: datetime,
        metadata: Mapping[str, object],
    ) -> Mapping[str, object]: ...

    def read_factor_result(
        self, reference: Mapping[str, object], *, store_root: Path
    ) -> Mapping[str, object]: ...

    def calculate_tail_risk(self, request: QuantTailRiskRequest) -> QuantTailRiskResult: ...

    def calculate_forward_risk(
        self, request: QuantForwardRiskRequest
    ) -> QuantForwardRiskResult: ...

    def optimize(self, request: QuantOptimizationRequest) -> QuantOptimizationResult: ...

    def estimate_factor_risk(self, request: QuantFactorRiskRequest) -> QuantFactorRiskResult: ...

    def screen_vectorbt(self, request: QuantVectorbtScreenRequest) -> QuantVectorbtScreenResult: ...

    def run_backtest(self, request: QuantBacktestRequest) -> QuantBacktestResult: ...

    def run_pit_signal_backtest(
        self, request: QuantPITSignalBacktestRequest
    ) -> QuantPITSignalBacktestResult: ...


REQUIRED_PUBLIC_API_VERSION = "wealth-quant.public/v1"
REQUIRED_CAPABILITIES = (
    "runtime.facade",
    "data.l1_l4",
    "data.pit",
    "workflow.pit_signal_backtest",
    "experiment.local",
    "models.ridge",
    "models.registry",
    "backtest.event",
    "backtest.vectorbt_screen",
    "portfolio.optimization",
    "portfolio.cvxpy",
    "portfolio.paper",
    "risk.covariance",
    "risk.factor",
    "risk.tail",
)


def missing_capabilities(capabilities: Sequence[str]) -> tuple[str, ...]:
    available = set(capabilities)
    return tuple(item for item in REQUIRED_CAPABILITIES if item not in available)
