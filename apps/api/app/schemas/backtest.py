from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BacktestCreateRequest(BaseModel):
    strategy_code: str
    version: str = "v1"
    market: str
    symbols: list[str] = Field(min_length=1)
    start_date: date
    end_date: date
    initial_cash: Decimal
    fee_model: dict[str, object] = Field(default_factory=dict)
    slippage_model: dict[str, object] = Field(default_factory=dict)
    price_adjustment_mode: Literal["raw"] = "raw"
    daily_bar_dataset_snapshot_id: str | None = Field(default=None, max_length=36)
    corporate_action_dataset_snapshot_id: str | None = Field(
        default=None,
        max_length=36,
    )
    corporate_action_dataset_release_alias: Literal["research"] = "research"


class PythonBacktestCreateRequest(BaseModel):
    name: str = "Python 策略验证"
    code: str
    market: str
    symbols: list[str] = Field(min_length=1)
    start_date: date
    end_date: date
    initial_cash: Decimal
    data_items: list[str] = Field(default_factory=lambda: ["cn_a_daily_bars"])
    dataset_snapshot_id: str | None = Field(default=None, max_length=36)
    dataset_release_alias: Literal["research"] | None = "research"
    parameters: dict[str, Any] = Field(default_factory=dict)


class PythonBacktestParameterScanRequest(PythonBacktestCreateRequest):
    parameter_grid: dict[str, list[Any]] = Field(min_length=1)
    sort_metric: str = "sharpe_ratio"


class PythonVectorizedParameterScanRequest(PythonBacktestParameterScanRequest):
    shortlist_size: int = Field(default=5, ge=1, le=20)

    @model_validator(mode="after")
    def validate_vectorized_parameter_scan_request(
        self,
    ) -> "PythonVectorizedParameterScanRequest":
        candidate_count = 1
        for values in self.parameter_grid.values():
            if not values:
                raise ValueError("参数扫描网格中的每个参数都至少需要一个候选值。")
            candidate_count *= len(values)
        if candidate_count > 100:
            raise ValueError("向量化快速扫描最多允许 100 组参数候选。")
        self.shortlist_size = min(self.shortlist_size, candidate_count)
        return self


class PythonStrategyValidationRequest(PythonBacktestParameterScanRequest):
    training_days: int = Field(default=252, ge=60, le=1260)
    test_days: int = Field(default=63, ge=20, le=252)
    step_days: int = Field(default=63, ge=20, le=252)
    minimum_folds: int = Field(default=3, ge=3, le=20)
    anchored_training: bool = False
    cost_multipliers: list[Decimal] = Field(
        default_factory=lambda: [Decimal("1"), Decimal("1.5"), Decimal("2")],
        min_length=3,
        max_length=5,
    )

    @model_validator(mode="after")
    def validate_strategy_validation_request(self) -> "PythonStrategyValidationRequest":
        candidate_count = 1
        for values in self.parameter_grid.values():
            if not values:
                raise ValueError("参数扫描网格中的每个参数都至少需要一个候选值。")
            candidate_count *= len(values)
        if candidate_count > 100:
            raise ValueError("策略验证最多允许 100 组参数候选。")
        normalized_multipliers = sorted(set(self.cost_multipliers))
        if normalized_multipliers[0] != Decimal("1"):
            raise ValueError("成本压力倍数必须包含 1 倍基准成本。")
        if normalized_multipliers[-1] < Decimal("2"):
            raise ValueError("成本压力倍数必须至少覆盖 2 倍成本。")
        if any(value < Decimal("1") or value > Decimal("5") for value in normalized_multipliers):
            raise ValueError("成本压力倍数必须位于 1 到 5 之间。")
        self.cost_multipliers = normalized_multipliers
        return self


class QlibWorkflowSegmentRequest(BaseModel):
    start_date: date
    end_date: date

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_date_order(self) -> "QlibWorkflowSegmentRequest":
        if self.start_date > self.end_date:
            raise ValueError("Qlib 样本分段的开始日期不能晚于结束日期。")
        return self


class QlibWorkflowCreateRequest(BaseModel):
    name: str = Field(default="Qlib 原生因子研究", min_length=1, max_length=160)
    market: str = Field(min_length=1, max_length=16)
    symbols: list[str] = Field(min_length=2, max_length=500)
    start_date: date
    end_date: date
    train: QlibWorkflowSegmentRequest
    valid: QlibWorkflowSegmentRequest
    test: QlibWorkflowSegmentRequest
    model: Literal["linear_ridge", "lightgbm"] = "linear_ridge"
    model_parameters: dict[str, Any] = Field(default_factory=dict)
    feature_set: Literal["wealthquant_price_volume_v1"] = "wealthquant_price_volume_v1"
    label_horizon_sessions: int = Field(default=1, ge=1, le=20)
    purge_sessions: int = Field(default=1, ge=1, le=60)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    data_items: list[str] = Field(default_factory=lambda: ["cn_a_daily_bars"])
    dataset_snapshot_id: str | None = Field(default=None, max_length=36)
    dataset_release_alias: Literal["research"] | None = "research"

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_workflow_contract(self) -> "QlibWorkflowCreateRequest":
        if self.start_date >= self.end_date:
            raise ValueError("Qlib 研究开始日期必须早于结束日期。")
        if len(set(self.symbols)) != len(self.symbols):
            raise ValueError("Qlib 研究标的不能重复。")
        if any(not symbol.strip() for symbol in self.symbols):
            raise ValueError("Qlib 研究标的不能包含空证券代码。")
        if not (
            self.start_date
            <= self.train.start_date
            <= self.train.end_date
            < self.valid.start_date
            <= self.valid.end_date
            < self.test.start_date
            <= self.test.end_date
            <= self.end_date
        ):
            raise ValueError(
                "Qlib train、valid、test 必须按时间严格递增、互不重叠且位于研究区间内。"
            )
        if self.purge_sessions < self.label_horizon_sessions:
            raise ValueError("purge_sessions 不能小于 label_horizon_sessions。")
        if "cn_a_daily_bars" not in self.data_items:
            raise ValueError("Qlib 原生工作流必须依赖 cn_a_daily_bars。")
        self.model_parameters = validate_qlib_model_parameters(
            self.model,
            self.model_parameters,
        )
        return self


def validate_qlib_model_parameters(
    model: Literal["linear_ridge", "lightgbm"],
    parameters: dict[str, Any],
) -> dict[str, Any]:
    allowed = (
        {"alpha", "fit_intercept"}
        if model == "linear_ridge"
        else {
            "learning_rate",
            "num_leaves",
            "max_depth",
            "min_data_in_leaf",
            "feature_fraction",
            "bagging_fraction",
            "bagging_freq",
            "lambda_l1",
            "lambda_l2",
            "num_boost_round",
            "early_stopping_rounds",
        }
    )
    unexpected = sorted(set(parameters) - allowed)
    if unexpected:
        raise ValueError(f"Qlib {model} 不支持参数：{','.join(unexpected)}。")
    normalized = dict(parameters)
    if model == "linear_ridge":
        alpha = float(normalized.get("alpha", 1.0))
        fit_intercept = normalized.get("fit_intercept", False)
        if not 0 <= alpha <= 1_000_000:
            raise ValueError("linear_ridge.alpha 必须位于 0 到 1000000 之间。")
        if not isinstance(fit_intercept, bool):
            raise ValueError("linear_ridge.fit_intercept 必须是布尔值。")
        return {"alpha": alpha, "fit_intercept": fit_intercept}

    integer_ranges = {
        "num_leaves": (2, 512, 31),
        "max_depth": (-1, 32, -1),
        "min_data_in_leaf": (1, 10_000, 20),
        "bagging_freq": (0, 100, 0),
        "num_boost_round": (10, 5_000, 300),
        "early_stopping_rounds": (1, 500, 50),
    }
    float_ranges = {
        "learning_rate": (0.0001, 1.0, 0.05),
        "feature_fraction": (0.1, 1.0, 0.9),
        "bagging_fraction": (0.1, 1.0, 0.9),
        "lambda_l1": (0.0, 1_000_000.0, 0.0),
        "lambda_l2": (0.0, 1_000_000.0, 1.0),
    }
    validated: dict[str, Any] = {}
    for key, (minimum, maximum, default) in integer_ranges.items():
        raw_value = normalized.get(key, default)
        if isinstance(raw_value, bool):
            raise ValueError(f"lightgbm.{key} 必须是整数。")
        value = int(raw_value)
        if value != raw_value or not minimum <= value <= maximum:
            raise ValueError(f"lightgbm.{key} 必须位于 {minimum} 到 {maximum} 之间。")
        validated[key] = value
    for key, (
        float_minimum,
        float_maximum,
        float_default,
    ) in float_ranges.items():
        float_value = float(normalized.get(key, float_default))
        if not float_minimum <= float_value <= float_maximum:
            raise ValueError(f"lightgbm.{key} 必须位于 {float_minimum} 到 {float_maximum} 之间。")
        validated[key] = float_value
    return validated


class QlibWorkflowRead(BaseModel):
    id: str
    name: str
    status: str
    engine: str
    contract: str
    market: str
    symbols: list[str]
    start_date: date
    end_date: date
    data_items: list[str]
    data_dependencies: list["PythonBacktestDataDependencyRead"]
    model: str
    model_parameters: dict[str, Any]
    feature_set: str
    feature_definitions: list[dict[str, Any]]
    label_definition: dict[str, Any]
    segments: dict[str, dict[str, Any]]
    metrics: dict[str, Any]
    qlib_recorder: dict[str, Any]
    model_state: dict[str, Any]
    records: list["PythonBacktestRecordRead"]
    findings: list[dict[str, Any]]
    promotion_eligible: bool
    summary: str
    disclosure: str

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestEquityPointRead(BaseModel):
    trade_date: date
    cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    daily_return: Decimal
    positions: dict[str, Any]
    cumulative_return: Decimal = Decimal("0")
    drawdown: Decimal = Decimal("0")
    benchmark_equity: Decimal | None = None
    benchmark_cumulative_return: Decimal | None = None

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestTradeRead(BaseModel):
    trade_date: date
    market: str
    symbol: str
    side: str
    price: Decimal
    quantity: int
    gross_amount: Decimal
    commission: Decimal
    slippage_bps: Decimal
    reason: str

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestRecordRead(BaseModel):
    trade_date: date
    values: dict[str, Any]

    model_config = ConfigDict(from_attributes=True)


class PythonTargetWeightSignalRead(BaseModel):
    decision_date: date
    execution_date: date | None
    market: str
    symbol: str
    target_weight: Decimal
    phase: str
    reason: str

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestDataDependencyRead(BaseModel):
    data_item_code: str
    status: str
    record_count: int
    latest_observed_at: str | None
    coverage: dict[str, Any]
    message: str

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestRunRead(BaseModel):
    id: str
    name: str
    status: str
    engine: str
    market: str
    symbols: list[str]
    start_date: date
    end_date: date
    initial_cash: Decimal
    final_cash: Decimal
    final_equity: Decimal
    parameters: dict[str, Any]
    data_items: list[str]
    data_dependencies: list[PythonBacktestDataDependencyRead]
    metrics: dict[str, Any]
    summary: str
    equity: list[PythonBacktestEquityPointRead]
    trades: list[PythonBacktestTradeRead]
    records: list[PythonBacktestRecordRead]
    target_weight_signals: list[PythonTargetWeightSignalRead] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestParameterScanCandidateRead(BaseModel):
    rank: int
    parameters: dict[str, Any]
    metrics: dict[str, Any]
    summary: str
    run: PythonBacktestRunRead

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestParameterScanRead(BaseModel):
    id: str
    name: str
    status: str
    sort_metric: str
    candidate_count: int
    best_parameters: dict[str, Any]
    data_items: list[str]
    summary: str
    results: list[PythonBacktestParameterScanCandidateRead]

    model_config = ConfigDict(from_attributes=True)


class PythonEngineComparisonFoldRead(BaseModel):
    contract: str
    status: str
    canonical_engine: str
    candidate_engine: str
    candidate_package: str
    candidate_version: str
    replay_mode: str
    event_trade_count: int
    candidate_order_count: int
    event_final_equity: Decimal
    candidate_final_equity: Decimal | None
    differences: dict[str, Any]
    tolerances: dict[str, Any]
    checks: dict[str, bool]
    unsupported_reasons: list[str]
    disclosure: str

    model_config = ConfigDict(from_attributes=True)


class PythonVectorizedTargetWeightPointRead(BaseModel):
    signal_date: date
    weights: dict[str, Decimal | None]


class PythonPointInTimeAuditRead(BaseModel):
    contract: str
    status: str
    audited_date_count: int
    total_date_count: int
    maximum_absolute_difference: Decimal
    mismatch_dates: list[date]
    tolerance: Decimal
    disclosure: str


class PythonVectorizedSignalComparisonRead(BaseModel):
    contract: str
    status: str
    expected_signal_count: int
    event_signal_count: int
    matched_signal_count: int
    maximum_absolute_weight_difference: Decimal
    missing_signals: list[str]
    unexpected_signals: list[str]
    invalid_phase_signals: list[str]
    duplicate_signals: list[str]
    tolerance: Decimal
    disclosure: str


class PythonVectorizedParameterScanCandidateRead(BaseModel):
    fast_rank: int
    exact_rank: int | None
    parameters: dict[str, Any]
    vector_metrics: dict[str, Any]
    event_metrics: dict[str, Any] | None
    event_run: PythonBacktestRunRead | None
    signal_comparison: PythonVectorizedSignalComparisonRead | None


class PythonVectorizedParameterScanRead(BaseModel):
    id: str
    name: str
    status: str
    engine: str
    contract: str
    market: str
    symbols: list[str]
    start_date: date
    end_date: date
    initial_cash: Decimal
    data_items: list[str]
    data_dependencies: list[PythonBacktestDataDependencyRead]
    parameters: dict[str, Any]
    parameter_grid: dict[str, list[Any]]
    sort_metric: str
    shortlist_size: int
    candidate_count: int
    exact_candidate_count: int
    best_parameters: dict[str, Any]
    cost_model: dict[str, Any]
    point_in_time_audit: PythonPointInTimeAuditRead
    signal_comparison: PythonVectorizedSignalComparisonRead
    order_replay: PythonEngineComparisonFoldRead
    contract_status: str
    promotion_eligible: bool
    findings: list[dict[str, Any]]
    selected_target_weights: list[PythonVectorizedTargetWeightPointRead]
    results: list[PythonVectorizedParameterScanCandidateRead]
    summary: str
    disclosure: str


class PythonEngineComparisonRead(BaseModel):
    contract: str
    status: str
    canonical_engine: str
    candidate_engine: str
    candidate_package: str
    candidate_version: str
    replay_mode: str
    fold_count: int
    compared_fold_count: int
    passed_fold_count: int
    blocked_fold_count: int
    event_trade_count: int
    candidate_order_count: int
    maximum_differences: dict[str, Any]
    tolerances: dict[str, Any]
    unsupported_reasons: list[str]
    folds: list[PythonEngineComparisonFoldRead]
    disclosure: str

    model_config = ConfigDict(from_attributes=True)


class PythonStrategyValidationFoldRead(BaseModel):
    fold: int
    training_start: date
    training_end: date
    test_start: date
    test_end: date
    selected_parameters: dict[str, Any]
    training_metrics: dict[str, Any]
    test_metrics: dict[str, Any]
    cost_stress_metrics: dict[str, dict[str, Any]]
    engine_comparison: PythonEngineComparisonFoldRead

    model_config = ConfigDict(from_attributes=True)


class PythonStrategyValidationRead(BaseModel):
    id: str
    name: str
    status: str
    engine: str
    market: str
    symbols: list[str]
    start_date: date
    end_date: date
    initial_cash: Decimal
    data_items: list[str]
    data_dependencies: list[PythonBacktestDataDependencyRead]
    parameters: dict[str, Any]
    parameter_grid: dict[str, list[Any]]
    sort_metric: str
    training_days: int
    test_days: int
    step_days: int
    minimum_folds: int
    anchored_training: bool
    cost_multipliers: list[Decimal]
    fold_count: int
    aggregate_metrics: dict[str, Any]
    cost_stress: list[dict[str, Any]]
    parameter_stability: dict[str, Any]
    engine_comparison: PythonEngineComparisonRead
    acceptance_status: str
    findings: list[dict[str, Any]]
    folds: list[PythonStrategyValidationFoldRead]
    summary: str

    model_config = ConfigDict(from_attributes=True)


class BacktestReportRead(BaseModel):
    id: str
    backtest_run_id: str
    metrics: dict[str, Any]
    summary: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BacktestRunRead(BaseModel):
    id: str
    strategy_version_id: str
    strategy_code: str
    strategy_version: str
    name: str
    status: str
    market: str
    universe: dict[str, Any]
    start_date: date
    end_date: date
    initial_cash: Decimal
    cash: Decimal
    holdings: dict[str, Any]
    parameters: dict[str, Any]
    fee_model: dict[str, Any]
    slippage_model: dict[str, Any]
    rule_snapshot: dict[str, Any]
    started_at: datetime
    finished_at: datetime | None
    message: str | None
    created_at: datetime
    report: BacktestReportRead | None = None


class BacktestEquityPointRead(BaseModel):
    id: str
    backtest_run_id: str
    trade_date: date
    cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    daily_return: Decimal
    drawdown: Decimal
    positions: dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BacktestTradeRead(BaseModel):
    id: str
    backtest_run_id: str
    market: str
    symbol: str
    side: str
    trade_date: date
    price: Decimal
    quantity: int
    gross_amount: Decimal
    fee: Decimal
    slippage: Decimal
    net_amount: Decimal
    reason: str
    signal_id: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
