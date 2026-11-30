"""适配 WealthQuant V5.0 状态和已核验收盘资料。"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import TYPE_CHECKING

from redis.exceptions import RedisError

from app.infrastructure.managed_tushare import enabled_tushare_source as _enabled_source
from app.infrastructure.wealth_quant.market_breadth import read_equal_history
from app.infrastructure.wealth_quant.market_monitor import (
    _market_series,
    read_cached_equity_sessions,
)
from app.schemas.market_breadth import MarketBreadthPointRead
from app.schemas.market_monitor import MarketMonitorBar
from app.schemas.market_regime_v5 import (
    LocalRegimeKind,
    LocalRegimeRead,
    MarketRegimeV5Read,
    ScopedRegimeRead,
)
from app.schemas.market_risk import MarketRiskPointRead, MarketRiskRulesRead

if TYPE_CHECKING:
    from wealth_quant.features.market_environment import EnvironmentEvidence, IndustryState
    from wealth_quant.features.market_regime_v5 import RegimeSnapshot


def project_risk_measurements(risk: MarketRiskPointRead | None) -> dict[str, float | None]:
    return {
        "limit_down_ratio": risk.stocks.limit_down_ratio if risk else None,
        "drawdown60": risk.index.drawdowns.get(60) if risk else None,
        "drawdown_percentile": risk.index.drawdown_percentile if risk else None,
        "volatility_percentile": risk.index.volatility_percentile if risk else None,
        "correlation20": risk.stocks.correlation20 if risk else None,
    }


def project_regime(
    result: RegimeSnapshot,
    evidence: EnvironmentEvidence,
    breadth: MarketBreadthPointRead | None,
    risk: MarketRiskPointRead | None,
    bars: dict[date, MarketMonitorBar],
    days: tuple[date, ...],
    themes: tuple[IndustryState, ...] = (),
    risk_rules: MarketRiskRulesRead | None = None,
    theme_top_k: int = 2,
) -> MarketRegimeV5Read:
    from wealth_quant.features.market_regime_indicators import (
        RETURN_COMPONENT_WINDOW,
        STRESS_PERCENTILE_BASELINE,
        TREND_FIT_BASELINE,
        aggregate_return_components,
        benchmark_return_components,
        interpret_market_indicators,
    )
    from wealth_quant.features.market_regime_v5 import log_trend_rate, sector_regime

    return_days = days[-(RETURN_COMPONENT_WINDOW + 1) :]
    returns = benchmark_return_components(
        return_days, {day: (bars[day].open, bars[day].close) for day in return_days if day in bars}
    )
    daily = returns.get(days[-1]) if days else None
    accumulated = aggregate_return_components(days, returns)
    lows = evidence.new_low_rates
    low, earlier = (lows[-1] if lows else None), (lows[-6] if len(lows) >= 6 else None)
    low_change = low - earlier if low is not None and earlier is not None else None
    trend = evidence.benchmark
    reference = evidence.weighted.return20 if evidence.weighted else None
    risk_values = project_risk_measurements(risk)
    new_lows = breadth.extremes.get(20) if breadth else None
    readings = interpret_market_indicators(
        trend,
        flat_band=result.thresholds.sideways_rate20,
        advance_ratio=breadth.advance_ratio if breadth else None,
        median_return=breadth.median_return if breadth else None,
        new_low_change=low_change,
        breadth_change=evidence.breadth_change5,
        volatility_percentile=risk_values["volatility_percentile"],
        drawdown_percentile=risk_values["drawdown_percentile"],
        daily_return=daily,
        period_return=accumulated,
    )
    return MarketRegimeV5Read.model_validate(
        {
            **asdict(result),
            "risk_rules": risk_rules,
            "thresholds": {
                **asdict(result.thresholds),
                "trend_fit": TREND_FIT_BASELINE,
                "stress_percentile": STRESS_PERCENTILE_BASELINE,
            },
            "indicator_readings": asdict(readings),
            "themes": [asdict(sector_regime(row, reference, top_k=theme_top_k)) for row in themes],
            "measurements": {
                "breadth": breadth.above_ma if breadth else {},
                "advance_ratio": breadth.advance_ratio if breadth else None,
                "advance_eligible": breadth.up + breadth.down + breadth.flat if breadth else None,
                "median_return": breadth.median_return if breadth else None,
                "breadth_change5": evidence.breadth_change5,
                "new_low_ratio20": low,
                "new_low_eligible20": new_lows.eligible if new_lows else None,
                "new_low_change5": low_change,
                "up_down_volume_ratio": breadth.up_down_volume_ratio if breadth else None,
                **risk_values,
                "drawdown60": evidence.drawdown60,
                "correlation20": evidence.correlation20,
                "prior_drawdown": trend.previous_drawdown,
                "log_slope20": log_trend_rate(trend.slope20),
                "log_slope60": log_trend_rate(trend.slope60),
                "trend_rate20": trend.slope20,
                "trend_rate60": trend.slope60,
                "trend_rate5": trend.slope5,
                "r2_20": trend.r2_20,
                "r2_60": trend.r2_60,
                "benchmark_overnight_return": daily.overnight if daily else None,
                "benchmark_intraday_return": daily.intraday if daily else None,
                "benchmark_close_return": daily.close_to_close if daily else None,
                "benchmark_overnight_return20": accumulated.overnight if accumulated else None,
                "benchmark_intraday_return20": accumulated.intraday if accumulated else None,
                "benchmark_close_return20": accumulated.close_to_close if accumulated else None,
            },
        }
    )


def read_local_regime(
    symbol: str,
    trade_date: date | None,
    *,
    kind: LocalRegimeKind = "stock",
) -> LocalRegimeRead:
    from wealth_quant.features.market_regime_rules import security_reference_returns
    from wealth_quant.features.market_regime_v5 import security_regime

    source = _enabled_source()
    if source is None:
        return LocalRegimeRead(trade_date=trade_date, kind=kind, status="unconfigured")
    if trade_date is None:
        return LocalRegimeRead(kind=kind, status="pending")
    try:
        history = read_equal_history(source.key)
        days = tuple(day for day in history.dates if day <= trade_date)[-82:] if history else ()
        if not days or days[-1] != trade_date:
            return LocalRegimeRead(trade_date=trade_date, kind=kind, status="pending")
        if kind == "fund":
            series = _market_series(symbol, kind, days[0], trade_date, source)
            returns = security_reference_returns(
                {row.trade_date: (row.close, row.previous_close) for row in series.rows}
            )
            if not returns and series.status in {"unavailable", "permission", "delayed"}:
                return LocalRegimeRead(trade_date=trade_date, kind=kind, status="unavailable")
        else:
            returns = {
                day: session.returns[symbol]
                for day, session in read_cached_equity_sessions(source, days).items()
                if symbol in session.returns
            }
    except RedisError:
        return LocalRegimeRead(trade_date=trade_date, kind=kind, status="unavailable")
    if trade_date not in returns:
        return LocalRegimeRead(trade_date=trade_date, kind=kind)
    state = ScopedRegimeRead.model_validate(asdict(security_regime(symbol, days, returns)))
    return LocalRegimeRead(trade_date=trade_date, state=state, kind=kind, status="ok")
