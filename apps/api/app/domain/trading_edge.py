"""数学演示的输入与输出口径。"""

from decimal import Decimal
from typing import Annotated

from pydantic import Field

from app.domain.strategy_applications import FixedFields

Percent = Annotated[Decimal, Field(ge=0, le=100, decimal_places=6)]
PositiveValue = Annotated[Decimal, Field(gt=0, le=1_000_000, decimal_places=6)]
NonnegativeValue = Annotated[Decimal, Field(ge=0, le=1_000_000, decimal_places=6)]


class ExpectancyScenario(FixedFields):
    win_rate_percent: Percent
    average_win_percent: Annotated[Decimal, Field(ge=0, le=10_000, decimal_places=6)]
    average_loss_percent: Percent
    round_trip_cost_percent: Percent


class LossRecovery(FixedFields):
    loss_percent: Percent
    required_return: Decimal | None


class ExpectancyRead(FixedFields):
    expected_net_return: Decimal
    break_even_win_rate: Decimal | None
    payoff_ratio: Decimal | None
    recovery: list[LossRecovery]


class EarningsValuationScenario(FixedFields):
    start_eps: PositiveValue
    end_eps: PositiveValue
    start_pe: PositiveValue
    end_pe: PositiveValue
    cash_dividend_per_share: NonnegativeValue


class EarningsValuationRead(FixedFields):
    price_log_return: Decimal
    earnings_log_return: Decimal
    valuation_log_return: Decimal
    price_return: Decimal
    cash_dividend_return: Decimal
    holding_return: Decimal


class FundamentalRepricingScenario(FixedFields):
    future_eps: PositiveValue
    pe: PositiveValue
    reference_price: PositiveValue
    current_eps: PositiveValue | None = None


class FundamentalRepricingRead(FixedFields):
    price: Decimal
    relative_change: Decimal
    implied_eps: Decimal
    implied_eps_growth: Decimal | None


class ResidualReturnScenario(FixedFields):
    market_percent: Annotated[Decimal, Field(ge=-500, le=500, decimal_places=6)]
    industry_percent: Annotated[Decimal, Field(ge=-500, le=500, decimal_places=6)]
    stock_percent: Annotated[Decimal, Field(ge=-500, le=500, decimal_places=6)]
    market_beta: Annotated[Decimal, Field(ge=-20, le=20, decimal_places=6)]
    industry_beta: Annotated[Decimal, Field(ge=-20, le=20, decimal_places=6)]


class ResidualReturnRead(FixedFields):
    common_return: Decimal
    residual_return: Decimal
