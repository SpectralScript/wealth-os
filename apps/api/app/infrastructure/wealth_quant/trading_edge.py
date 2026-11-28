"""将百分数与每股口径交给 WealthQuant 计算。"""

from dataclasses import asdict
from decimal import Decimal

from app.domain.trading_edge import (
    EarningsValuationRead,
    EarningsValuationScenario,
    ExpectancyRead,
    ExpectancyScenario,
    FundamentalRepricingRead,
    FundamentalRepricingScenario,
    LossRecovery,
    ResidualReturnRead,
    ResidualReturnScenario,
)


def simulate_expectancy(scenario: ExpectancyScenario) -> ExpectancyRead:
    from wealth_quant.strategy.trading_edge import required_recovery_return, trade_expectancy

    result = trade_expectancy(
        scenario.win_rate_percent.scaleb(-2),
        scenario.average_win_percent.scaleb(-2),
        scenario.average_loss_percent.scaleb(-2),
        scenario.round_trip_cost_percent.scaleb(-2),
    )
    recovery = [
        LossRecovery(
            loss_percent=Decimal(loss),
            required_return=required_recovery_return(Decimal(loss).scaleb(-2)),
        )
        for loss in (10, 20, 30, 40, 50, 60, 80)
    ]
    return ExpectancyRead(**asdict(result), recovery=recovery)


def simulate_earnings_valuation(scenario: EarningsValuationScenario) -> EarningsValuationRead:
    from wealth_quant.strategy.trading_edge import decompose_earnings_valuation

    result = decompose_earnings_valuation(
        scenario.start_eps,
        scenario.end_eps,
        scenario.start_pe,
        scenario.end_pe,
        scenario.cash_dividend_per_share,
    )
    return EarningsValuationRead(**asdict(result))


def simulate_fundamental_repricing(
    scenario: FundamentalRepricingScenario,
) -> FundamentalRepricingRead:
    from wealth_quant.strategy.trading_edge import repricing_scenario

    value = repricing_scenario(
        scenario.future_eps, scenario.pe, scenario.reference_price, scenario.current_eps
    )
    return FundamentalRepricingRead.model_validate(asdict(value))


def simulate_residual_return(scenario: ResidualReturnScenario) -> ResidualReturnRead:
    from wealth_quant.strategy.trading_edge import decompose_residual_return

    common, residual = decompose_residual_return(
        scenario.market_percent / 100,
        scenario.industry_percent / 100,
        scenario.stock_percent / 100,
        scenario.market_beta,
        scenario.industry_beta,
    )
    return ResidualReturnRead(common_return=common, residual_return=residual)
