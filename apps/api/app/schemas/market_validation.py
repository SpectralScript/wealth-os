from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

Code = Literal["A", "B", "C", "D", "E"]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Price = Annotated[FiniteFloat, Field(gt=0, le=1e6)]
Symbol = Annotated[str, Field(pattern=r"^(60[0135][0-9]{3}\.SH|(00[0123]|30[01])[0-9]{3}\.SZ)$")]


class _StudyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MarketValidationSources(_StudyInput):
    calendar: Digest
    universe: Digest
    environment: Digest
    targets: Digest
    execution: Digest
    corporate_actions: Digest
    lifecycle: Digest


class MarketValidationDecision(_StudyInput):
    trade_date: date
    known_at: datetime
    environment: dict[str, object]
    targets: dict[Code, dict[Symbol, FiniteFloat]]
    event_surprise: FiniteFloat | None = Field(default=None, ge=0, le=1)


class MarketValidationSecurity(_StudyInput):
    symbol: Symbol
    list_on: date
    delist_on: date | None

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.delist_on is not None and self.delist_on <= self.list_on:
            raise ValueError("退市日应晚于上市日。")
        return self


class MarketValidationQuote(_StudyInput):
    date: date
    symbol: Symbol
    open: Price | None
    close: Price | None
    volume_shares: Annotated[
        int, Field(ge=0, le=10_000_000_000, strict=True, description="开盘集合竞价成交股数。")
    ]
    up_limit: Price | None
    down_limit: Price | None
    buy_usable: bool = Field(strict=True)
    sell_usable: bool = Field(strict=True)
    mark_usable: bool = Field(strict=True)
    limit_rule: Literal["restricted", "unrestricted", "closed", "delisted"]

    @model_validator(mode="after")
    def validate_execution(self) -> Self:
        if self.limit_rule in ("closed", "delisted") and (self.buy_usable or self.sell_usable):
            raise ValueError("停牌或退市的证券不能提供可成交标记。")
        if self.limit_rule == "delisted" and self.mark_usable:
            raise ValueError("退市后使用固定处置证据结算，交易行情不得继续提供收盘估值。")
        if self.limit_rule == "restricted" and (
            self.up_limit is None or self.down_limit is None or self.up_limit < self.down_limit
        ):
            raise ValueError("限价证券须提供有效的涨跌停价格。")
        if self.limit_rule == "unrestricted" and (
            self.up_limit is not None or self.down_limit is not None
        ):
            raise ValueError("无限价证券的涨跌停价格应为空。")
        if (self.buy_usable or self.sell_usable) and self.open is None:
            raise ValueError("允许成交时须有未复权开盘价格。")
        if self.mark_usable and self.close is None:
            raise ValueError("允许估值时须有未复权收盘价格。")
        return self


class MarketValidationEntitlement(_StudyInput):
    event_id: str = Field(min_length=1, max_length=128)
    asset_id: Symbol
    record_date: date
    ex_date: date
    cash_per_share: Decimal = Field(ge=0, le=1e6)
    shares_per_share: Decimal = Field(ge=0, le=100)
    payment_date: date | None = None
    listing_date: date | None = None


class MarketValidationExit(_StudyInput):
    instruction_id: str = Field(min_length=1, max_length=128)
    asset_id: Symbol
    effective_on: date
    available_on: date
    action: Literal["cash_exchange", "cancel"]
    evidence: str = Field(min_length=1, max_length=512)
    cash_per_unit: Decimal = Field(default=Decimal(0), ge=0, le=1e6)
    payment_on: date | None = None


class MarketValidationInput(_StudyInput):
    schema_version: Literal["wealth-os.market-validation-input/v1"]
    sources: MarketValidationSources
    sessions: list[date] = Field(min_length=32, max_length=750)
    securities: list[MarketValidationSecurity] = Field(min_length=1, max_length=2500)
    decisions: list[MarketValidationDecision] = Field(min_length=31, max_length=749)
    execution: list[MarketValidationQuote] = Field(min_length=1, max_length=25000)
    corporate_actions: list[MarketValidationEntitlement] = Field(max_length=1500)
    exit_actions: list[MarketValidationExit] = Field(max_length=500)


class MarketValidationOptions(_StudyInput):
    baseline: Code = "A"
    train_sessions: int = Field(default=120, ge=20, le=400)
    test_sessions: int = Field(default=40, ge=10, le=250)
    gap_sessions: int = Field(default=1, ge=1, le=30)
    good_day_return: FiniteFloat = Field(default=0.01, gt=0, lt=1)
    initial_cash: FiniteFloat = Field(default=500000, ge=1000, le=1e9)
    commission_rate: FiniteFloat = Field(default=0.0003, ge=0, le=0.05)
    minimum_commission: FiniteFloat = Field(default=5, ge=0, le=100)
    sell_tax_rate: FiniteFloat = Field(default=0.0005, ge=0, le=0.05)
    slippage_bps: FiniteFloat = Field(default=5, ge=0, le=500)
    participation: FiniteFloat = Field(default=0.1, gt=0, le=1)


class MarketValidationRequest(MarketValidationOptions):
    evidence: MarketValidationInput


class _Read(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MarketValidationMetricsRead(_Read):
    net_return: FiniteFloat | None
    max_drawdown: FiniteFloat | None
    sharpe: FiniteFloat | None
    calmar: FiniteFloat | None
    longest_loss_streak: int | None
    switches: int
    switch_rate: FiniteFloat
    unfilled_rate: FiniteFloat | None
    unproductive_trade_rate: FiniteFloat | None
    missed_good_days: FiniteFloat | None
    average_cash: FiniteFloat
    return_per_exposure: FiniteFloat | None
    fees_cny: FiniteFloat
    attempts: int
    filled_orders: int
    unresolved_days: int


class MarketValidationWindowRead(_Read):
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    selected: int
    metrics: MarketValidationMetricsRead


class MarketValidationParameterRead(_Read):
    variant: int
    metrics: MarketValidationMetricsRead


class MarketValidationPointRead(_Read):
    trade_date: date
    net_value: FiniteFloat | None


class MarketValidationExperimentRead(_Read):
    code: Code
    metrics: MarketValidationMetricsRead
    windows: tuple[MarketValidationWindowRead, ...]
    sensitivity: tuple[MarketValidationParameterRead, ...]
    curve: tuple[MarketValidationPointRead, ...]
    improved_windows: int
    verdict: Literal["baseline", "insufficient", "unstable", "supported"]


class MarketValidationRead(_Read):
    version: str
    input_sha256: Digest
    sources: MarketValidationSources
    configuration: MarketValidationOptions
    excluded_tail: int
    risk_veto_days: int
    experiments: tuple[MarketValidationExperimentRead, ...]
