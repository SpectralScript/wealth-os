"""真实组合固定区间请求、账单投影及原生绩效展示契约。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StringConstraints

from app.domain.external_facts import FactRow
from app.domain.portfolio_opening import OpeningFields

BENCHMARK_ITEM = "cn_index_daily_bars"
Identity = Annotated[str, Field(min_length=1, max_length=36)]


class PerformanceQuery(OpeningFields):
    portfolio_id: Identity
    account_id: Identity
    start_valuation_id: Identity
    end_valuation_id: Identity
    benchmark_reference_id: Identity
    benchmark_symbol: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, to_upper=True, pattern=r"^[A-Z0-9][A-Z0-9._-]{0,39}$"
        ),
    ]


class PerformanceCashFlow(OpeningFields):
    row_number: int
    source_row_hash: str
    cash_flow_type: Literal["deposit", "withdrawal"]
    occurred_at: AwareDatetime
    amount: Decimal


class PerformanceTrade(OpeningFields):
    row_number: int
    source_row_hash: str
    instrument_id: str
    symbol: str
    side: Literal["buy", "sell"]
    traded_at: AwareDatetime
    quantity: Annotated[Decimal, Field(gt=0)]
    price: Annotated[Decimal, Field(gt=0)]
    gross_amount: Annotated[Decimal, Field(ge=0)]
    commission: Annotated[Decimal, Field(ge=0)]
    tax: Annotated[Decimal, Field(ge=0)]
    other_fee: Annotated[Decimal, Field(ge=0)]

    @classmethod
    def from_fact(cls, row: FactRow) -> "PerformanceTrade":
        if row.record_type != "trade":
            raise ValueError("请选择已确认账单中的成交行。")
        data = {name: row.normalized_data.get(name) for name in cls.model_fields}
        return cls.model_validate(
            {**data, "row_number": row.row_number, "source_row_hash": row.source_row_hash}
        )


class PerformanceDividend(OpeningFields):
    row_number: int
    source_row_hash: str
    instrument_id: str
    symbol: str
    recorded_on: date
    actual_gross_cash: Annotated[Decimal, Field(ge=0)]
    actual_tax: Annotated[Decimal, Field(ge=0)]


class PerformanceFacts(OpeningFields):
    batch_id: str
    posting_id: str
    statement_sha256: str
    cash_flows: list[PerformanceCashFlow]
    trades: list[PerformanceTrade]
    dividends: list[PerformanceDividend]
    cash_adjustment: Decimal = Field(default=Decimal(0), exclude_if=lambda v: not v)


class BenchmarkPoint(OpeningFields):
    symbol: str
    trade_date: date
    known_at: AwareDatetime
    close: Annotated[Decimal, Field(gt=0)]
    query_hash: str


class PerformanceBenchmark(OpeningFields):
    reference_id: str
    version_id: str
    start: BenchmarkPoint
    end: BenchmarkPoint


class PeriodPerformanceNative(OpeningFields):
    schema_version: Literal["wealth-quant.portfolio-period-performance/v1"]
    method: Literal["modified_dietz_elapsed_time"]
    start_valuation_hash: str
    end_valuation_hash: str
    start_at: AwareDatetime
    end_at: AwareDatetime
    base_currency: str
    start_equity: str
    end_equity: str
    net_external_flow: str
    weighted_capital: str
    net_pnl: str
    portfolio_return: str
    benchmark_price_return: str
    excess_return: str
    market_and_trade_pnl: dict[str, str]
    gross_dividend: str
    dividend_tax: str
    trading_commission: str
    trading_tax: str
    other_trading_fee: str
    cash_adjustment: str | None = Field(default=None, exclude_if=lambda v: v is None)
    input_hash: str
    performance_hash: str


class PerformanceRead(OpeningFields):
    query: PerformanceQuery
    facts: PerformanceFacts
    benchmark: PerformanceBenchmark
    source_identity: str
    instrument_labels: dict[str, str]
    start_at: datetime
    end_at: datetime
    result: PeriodPerformanceNative
