"""适配 WealthQuant V5.0 状态和已核验收盘资料。"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import TYPE_CHECKING

from redis.exceptions import RedisError

from app.infrastructure.wealth_quant.market_breadth import read_equal_history
from app.infrastructure.wealth_quant.market_monitor import (
    _enabled_source,
    read_cached_equity_sessions,
)
from app.schemas.market_breadth import MarketBreadthPointRead
from app.schemas.market_monitor import MarketMonitorBar
from app.schemas.market_regime_v5 import LocalRegimeRead, MarketRegimeV5Read, ScopedRegimeRead
from app.schemas.market_risk import MarketRiskPointRead

if TYPE_CHECKING:
    from wealth_quant.features.market_environment import EnvironmentEvidence, IndustryState
    from wealth_quant.features.market_regime_v5 import RegimeSnapshot


def project_regime(
    result: RegimeSnapshot,
    evidence: EnvironmentEvidence,
    breadth: MarketBreadthPointRead | None,
    risk: MarketRiskPointRead | None,
    bars: dict[date, MarketMonitorBar],
    days: tuple[date, ...],
    themes: tuple[IndustryState, ...] = (),
) -> MarketRegimeV5Read:
    from wealth_quant.features.market_regime_v5 import (
        log_trend_rate,
        return_components,
        sector_regime,
    )

    latest = bars.get(days[-1]) if days else None
    prior = bars.get(days[-2]) if len(days) >= 2 else None
    split = return_components(latest.open, latest.close, prior.close) if latest and prior else None
    lows = evidence.new_low_rates
    low, earlier = (lows[-1] if lows else None), (lows[-6] if len(lows) >= 6 else None)
    trend = evidence.benchmark
    reference = evidence.weighted.return20 if evidence.weighted else None
    return MarketRegimeV5Read.model_validate(
        {
            **asdict(result),
            "themes": [asdict(sector_regime(row, reference)) for row in themes],
            "measurements": {
                "breadth": breadth.above_ma if breadth else {},
                "advance_ratio": breadth.advance_ratio if breadth else None,
                "median_return": breadth.median_return if breadth else None,
                "breadth_change5": evidence.breadth_change5,
                "new_low_ratio20": low,
                "new_low_change5": low - earlier
                if low is not None and earlier is not None
                else None,
                "up_down_volume_ratio": breadth.up_down_volume_ratio if breadth else None,
                "limit_down_ratio": risk.stocks.limit_down_ratio if risk else None,
                "drawdown60": evidence.drawdown60,
                "drawdown_percentile": risk.index.drawdown_percentile if risk else None,
                "volatility_percentile": risk.index.volatility_percentile if risk else None,
                "log_slope20": log_trend_rate(trend.slope20),
                "log_slope60": log_trend_rate(trend.slope60),
                "trend_rate20": trend.slope20,
                "trend_rate60": trend.slope60,
                "r2_20": trend.r2_20,
                "benchmark_overnight_return": split[0] if split else None,
                "benchmark_intraday_return": split[1] if split else None,
            },
        }
    )


def read_local_regime(symbol: str, trade_date: date | None) -> LocalRegimeRead:
    from wealth_quant.features.market_regime_v5 import security_regime

    source = _enabled_source()
    if source is None or trade_date is None:
        return LocalRegimeRead(trade_date=trade_date)
    try:
        history = read_equal_history(source.key)
        days = tuple(day for day in history.dates if day <= trade_date)[-82:] if history else ()
        if not days or days[-1] != trade_date:
            return LocalRegimeRead(trade_date=trade_date)
        sessions = read_cached_equity_sessions(source, days)
    except RedisError:
        return LocalRegimeRead(trade_date=trade_date)
    returns = {
        day: item.returns[symbol] for day, item in sessions.items() if symbol in item.returns
    }
    if trade_date not in returns:
        return LocalRegimeRead(trade_date=trade_date)
    state = ScopedRegimeRead.model_validate(security_regime(symbol, days, returns))
    return LocalRegimeRead(trade_date=trade_date, state=state)
