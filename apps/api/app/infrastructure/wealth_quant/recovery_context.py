"""把同一收盘快照的市场与行业证据交给共用修复环境模型。"""

from dataclasses import asdict
from datetime import date, timedelta

from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.market_monitor import _market_series, read_market_calendar
from app.schemas.market_environment import MarketEnvironmentRead
from app.schemas.recovery_context import (
    IndustryRecoveryContextRead,
    RecoveryEnvironmentRuleRead,
    RecoveryMarketContextRead,
    RecoveryScenarioRead,
)


def _industry_residual(symbol: str, target: date) -> float | None:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.strategy.market_recovery.core_measurements import market_residual10_series

    source = enabled_tushare_source()
    if source is None:
        return None
    try:
        days = read_market_calendar(source, target - timedelta(days=230), target)[-131:]
        if len(days) < 131 or days[-1] != target:
            return None
        sector = _market_series(symbol, "index", days[0], target, source)
        market = _market_series("000985.CSI", "index", days[0], target, source)
    except TushareProviderError:
        return None
    if sector.status != "ok" or market.status != "ok":
        return None
    sector_close = {row.trade_date: row.close for row in sector.rows}
    market_close = {row.trade_date: row.close for row in market.rows}
    return market_residual10_series(
        [sector_close.get(day) for day in days], [market_close.get(day) for day in days]
    )[-1]


def project_recovery_context(
    data: MarketEnvironmentRead, industry: str | None = None
) -> RecoveryMarketContextRead:
    from wealth_quant.strategy.market_recovery.environment import (
        ENVIRONMENT_MATRIX,
        RecoveryMarketEnvironment,
        recovery_environment,
    )

    regime, target = data.regime_v5, data.trade_date
    evidence = regime.measurements if regime else None
    current = data.status in {"ok", "incomplete"}
    market = RecoveryMarketEnvironment(
        regime=regime.market if regime else None,
        confirmed=bool(
            target
            and regime
            and current
            and regime.transition in {"stable", "confirmed", "hysteresis"}
        ),
        risk=(
            regime.dimensions.risk
            if regime and regime.dimensions
            else data.state.risk
            if data.state
            else "unknown"
        ),
        trend5=evidence.trend_rate5 if evidence else None,
        trend20=evidence.trend_rate20 if evidence else None,
        trend60=evidence.trend_rate60 if evidence else None,
        drawdown=evidence.drawdown60 if evidence else None,
        prior_drawdown=evidence.prior_drawdown if evidence else None,
        breadth20=evidence.breadth[20].ratio if evidence and 20 in evidence.breadth else None,
        breadth_change5=evidence.breadth_change5 if evidence else None,
        new_low_change5=evidence.new_low_change5 if evidence else None,
    )
    return RecoveryMarketContextRead(
        market_date=target,
        market_status=data.status,
        market_regime=market.regime,
        market=RecoveryScenarioRead.model_validate(asdict(recovery_environment(market))),
        industries=tuple(
            IndustryRecoveryContextRead(
                state=row,
                decision=RecoveryScenarioRead.model_validate(
                    asdict(recovery_environment(market, industry_return20=row.absolute_return20))
                ),
                residual10=_industry_residual(row.symbol, target)
                if target and industry == row.symbol and current
                else None,
            )
            for row in regime.sectors
        )
        if target and regime
        else (),
        matrix=tuple(
            RecoveryEnvironmentRuleRead.model_validate(asdict(row)) for row in ENVIRONMENT_MATRIX
        ),
    )
