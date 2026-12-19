"""固定模拟回测的宿主输入与结果投影。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    model_validator,
)

from app.domain.execution_identity import canonical
from app.domain.strategy_runs import StrategyRunSubmission

OPERATION = "backtest.fixed"
RESULT_CONTRACT = "wealth-os.fixed-backtest-result/v1"
ARTIFACT_KIND = "backtest_report"
NATIVE_LIMIT = 24 * 1024
REAL_MARKET_ITEM = "strategy_execution_market"
REAL_MARKET_POLICY: Final = "archived_sse_main_v1"
Digest = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]
SseMainAsset = Annotated[str, StringConstraints(pattern=r"^60[0135][0-9]{3}\.SH$")]


def positive_decimal(value: str) -> str:
    amount = Decimal(value)
    if amount <= 0:
        raise ValueError("金额和价格须大于零。")
    return format(amount.normalize(), "f")


Price = Annotated[
    str,
    StringConstraints(pattern=r"^(?:[1-9][0-9]{0,5}(?:\.[0-9]{1,4})?|0\.[0-9]{1,4})$"),
    AfterValidator(positive_decimal),
]


class FixedMarketBar(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trade_date: date
    open: Price
    close: Price
    lower_limit: Price
    upper_limit: Price
    volume: Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]

    @model_validator(mode="after")
    def require_price_range(self) -> "FixedMarketBar":
        lower, upper = Decimal(self.lower_limit), Decimal(self.upper_limit)
        if lower >= upper or any(
            not lower <= Decimal(price) <= upper for price in (self.open, self.close)
        ):
            raise ValueError("开盘价和收盘价须位于有效涨跌停区间内。")
        return self


class RealMarketSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    asset_id: SseMainAsset
    start: date
    end: date
    dataset_id: Digest
    prices: Digest
    execution: Digest
    trading: Digest
    calendar: Digest

    @model_validator(mode="after")
    def require_short_window(self) -> "RealMarketSource":
        if not 1 <= (self.end - self.start).days <= 7:
            raise ValueError("真实行情须固定一个不超过七个自然日的半开区间。")
        return self


class RealMarketOption(BaseModel):
    reference_id: UUID
    label: str
    asset_id: SseMainAsset
    start: date
    end: date


class RealMarketSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source: RealMarketSource
    dataset_name: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    bars: Annotated[tuple[FixedMarketBar, ...], Field(min_length=1, max_length=3)]
    execution: Annotated[tuple[dict[str, JsonValue], ...], Field(min_length=1, max_length=3)]
    trading: Annotated[tuple[dict[str, JsonValue], ...], Field(min_length=1, max_length=3)]
    session_rule_hash: Digest
    calendar_known_at: datetime
    open_time: Annotated[str, StringConstraints(pattern=r"^[0-9]{2}:[0-9]{2}:[0-9]{2}$")]


class FixedBacktestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_record_hash: Digest
    signal_id: Digest
    asset_id: SseMainAsset
    initial_cash: Price
    additional_delay_sessions: Literal[0, 1]
    bars: Annotated[tuple[FixedMarketBar, ...], Field(max_length=3)] = ()
    market_reference_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def require_ordered_sessions(self) -> "FixedBacktestCreate":
        if self.market_reference_id is not None:
            if self.bars or self.additional_delay_sessions:
                raise ValueError("归档行情验收规格只支持首个会话执行，且不接收合成报价。")
            return self
        days = [bar.trade_date for bar in self.bars]
        if days != sorted(set(days)) or len(days) <= self.additional_delay_sessions:
            raise ValueError("行情须按交易日期递增且不得重复，并覆盖所选延迟。")
        return self


class FixedBacktestInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_run_id: UUID
    technical_run_id: Digest
    source_reference: dict[str, Any]
    strategy_name: str
    strategy_version: str
    source_identity: Digest
    market_policy: Literal["synthetic_sse_main_v1", "archived_sse_main_v1"] = (
        "synthetic_sse_main_v1"
    )
    setup: FixedBacktestCreate
    request_hash: Digest
    market: RealMarketSnapshot | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def require_matching_market(self) -> "FixedBacktestInput":
        has_market = self.market is not None
        if (
            has_market != (self.setup.market_reference_id is not None)
            or has_market != (self.market_policy == REAL_MARKET_POLICY)
            or (self.market is not None and self.market.source.asset_id != self.setup.asset_id)
        ):
            raise ValueError("行情来源与冻结回测规格不一致。")
        return self

    @classmethod
    def from_json(cls, body: str) -> "FixedBacktestInput":
        value = cls.model_validate_json(body)
        maximum = 16384 if value.market is not None else 8192
        if canonical(value.model_dump(mode="json")) != body or len(body.encode()) > maximum:
            raise ValueError("固定回测输入非规范编码或超出容量。")
        return value


class FixedBacktestSubmission(StrategyRunSubmission):
    operation = OPERATION

    def __post_init__(self) -> None:
        FixedBacktestInput.from_json(self.input_json)
        self.validate_identity()


def validate_backtest_result(value: Any, inputs: FixedBacktestInput) -> None:
    if (
        not isinstance(value, dict)
        or len(canonical(value).encode()) > NATIVE_LIMIT
        or value.get("schema_version") != "wealth-quant.backtest-result/v3"
        or value.get("request_hash") != inputs.request_hash
    ):
        raise ValueError("回测结果未绑定冻结请求或超出容量。")


def backtest_result_view(value: dict[str, Any]) -> dict[str, Any]:
    parameters = value["spec"]["parameters"]
    return {
        "contract": RESULT_CONTRACT,
        "result_hash": value["result_hash"],
        "request_hash": value["request_hash"],
        "source_run_id": parameters["source_run_id"],
        "signal_id": parameters["signal_id"],
        "market_snapshot_hash": parameters["market_snapshot_hash"],
        **(
            {"archived_market": parameters["archived_market"]}
            if "archived_market" in parameters
            else {}
        ),
        "additional_delay_sessions": value["execution_policy"]["scenario"][
            "additional_delay_sessions"
        ],
        "initial_cash": value["spec"]["initial_cash"],
        "final_cash": value["equity_curve"][-1]["cash"],
        "final_equity": value["performance"]["final_equity"],
        "final_positions": value["final_positions"],
        "fills": [
            {
                key: fill[key]
                for key in (
                    "asset_id",
                    "trade_date",
                    "side",
                    "filled_quantity",
                    "price",
                    "status",
                    "reason",
                    "commission",
                    "tax",
                )
            }
            for fill in value["fills"]
        ],
    }


class BacktestOverviewPoint(BaseModel):
    trade_date: date
    total_equity: Decimal
    return_rate: Decimal


class BacktestDrawdownEpisode(BaseModel):
    peak_date: date | None
    trough_date: date
    recovery_date: date | None


class BacktestRiskSummary(BaseModel):
    annualized_volatility: Decimal
    periods_per_year: int
    observation_count: int
    report_hash: Digest
    policy_hash: Digest
    drawdown_episode: BacktestDrawdownEpisode | None


class BacktestReturnSummary(BaseModel):
    observations: int
    mean_net_return: Decimal
    mean_excess_return: Decimal | None
    mean_log_growth: Decimal | None


class FixedBacktestOverview(BaseModel):
    request_hash: Digest
    result_hash: Digest
    performance_hash: Digest
    currency: Literal["CNY"]
    benchmark_status: Literal["not_bound"] = "not_bound"
    total_return: Decimal
    maximum_drawdown: Decimal
    return_summary: BacktestReturnSummary | None = None
    risk: BacktestRiskSummary | None
    points: Annotated[tuple[BacktestOverviewPoint, ...], Field(max_length=3)]


class FixedBacktestOverviewRead(BaseModel):
    artifact_hash: Digest
    overview: FixedBacktestOverview
