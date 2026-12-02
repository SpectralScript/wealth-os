"""按历史交易日重建市场、板块和风格比较。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date, timedelta

from wealth_quant.features.market_activity import (
    IndustryMembership,
    industry_assignments,
    market_activity_series,
)
from wealth_quant.features.market_breadth import market_breadth_series
from wealth_quant.features.market_environment import IndustryState, equal_weight_environment
from wealth_quant.features.market_regime_indicators import (
    RETURN_COMPONENT_WINDOW,
    aggregate_return_components,
    benchmark_return_components,
)
from wealth_quant.features.market_regime_v5 import (
    log_trend_rate,
    relative_log_return,
    rotation_metrics,
)
from wealth_quant.features.market_risk import market_risk_series
from wealth_quant.features.market_sentiment import market_sentiment_series
from wealth_quant.features.market_structure import (
    RANK_PERIOD,
    cumulative_return,
    index_return_series,
    sector_internals,
    sector_persistence,
    sector_strength,
    style_returns,
    style_spreads,
)
from wealth_quant.strategy.market_recovery.core_measurements import market_residual10_series

from app.infrastructure.managed_tushare import ManagedTushareSource as _Source
from app.infrastructure.wealth_quant.market_activity import _activity_dates
from app.infrastructure.wealth_quant.market_breadth import read_equal_history, read_market_breadth
from app.infrastructure.wealth_quant.market_industry_directory import read_subindustries
from app.infrastructure.wealth_quant.market_monitor import (
    _market_series,
    read_cached_equity_sessions,
)
from app.infrastructure.wealth_quant.market_sentiment import read_cached_sentiment_sessions
from app.infrastructure.wealth_quant.market_structure import (
    _EQUAL,
    _INDUSTRY_TOP,
    _MARKET,
    _STYLES,
)
from app.infrastructure.wealth_quant.market_theme_indices import theme_membership_snapshot
from app.infrastructure.wealth_quant.sector_memberships import (
    read_shenwan_memberships,
    shenwan_catalog,
    shenwan_history,
)
from app.infrastructure.wealth_quant.strategy_observations import _read
from app.schemas.market_breadth import MarketBreadthPointRead
from app.schemas.strategy_history import StrategyHistoryPoint, StrategyHistoryScope
from app.schemas.strategy_observations import ObservationStatus


def read_context_history(
    source: _Source,
    scope: StrategyHistoryScope,
    symbol: str,
    start: date,
    end: date,
) -> tuple[list[StrategyHistoryPoint], ObservationStatus]:
    calendar, status = _read(lambda: _activity_dates(source, end))
    if not calendar:
        return [], status
    days = tuple(day for day in calendar if day <= end)
    if scope == "market":
        points, status = _read(lambda: _market_context(source, days, start, end))
    elif scope == "sentiment":
        points, status = _read(lambda: _sentiment(source, symbol, days, start))
    elif scope == "rotation":
        points, status = _read(lambda: _rotation(source, symbol, days, start, end))
    elif scope == "style":
        points, status = _read(lambda: _style(source, symbol, days, start, end))
    else:
        points, status = _read(
            lambda: _sector(source, symbol, days, start, end, theme=scope == "theme")
        )
    result = points or []
    if status == "ok" and any(any(v is None for v in row.values.values()) for row in result):
        status = "partial"
    return result, status


def _sentiment(
    source: _Source, group: str, days: tuple[date, ...], start: date
) -> list[StrategyHistoryPoint]:
    days = tuple(day for day in days if day >= start - timedelta(days=45))
    sessions = read_cached_sentiment_sessions(source, days)
    result = []
    for row in market_sentiment_series(days, sessions):
        if row.trade_date < start:
            continue
        counts = next((value for code, value in row.groups.items() if code == group), None)
        values: dict[str, float | None] = {}
        if counts is not None:
            values.update(
                {
                    "sealed": counts.sealed,
                    "eligible": counts.eligible,
                    "touched": counts.touched,
                    "failed": counts.failed,
                    "limit_down": counts.limit_down,
                    "touch_ratio": counts.touch_ratio,
                    "failure_ratio": counts.failure_ratio,
                    "promotion_ratio": counts.promotion_ratio,
                    "max_streak": counts.max_streak,
                    "premium": counts.sealed_return.mean
                    if counts.sealed_return and counts.sealed_return.eligible >= 10
                    else None,
                }
            )
            for key in ("sealed_return", "broken_return", "strong_return"):
                cohort = getattr(counts, key)
                if cohort is not None:
                    values.update(
                        {f"{key}.{field}": value for field, value in asdict(cohort).items()}
                    )
        result.append(
            StrategyHistoryPoint(
                date=row.trade_date,
                values=values,
                detail="连板高度为下限" if counts and counts.streak_lower_bound else None,
            )
        )
    return result


def _market_context(
    source: _Source, days: tuple[date, ...], start: date, end: date
) -> list[StrategyHistoryPoint]:
    selected = [day for day in days if day >= start]
    if not selected:
        return []
    snapshot, _ = read_market_breadth()
    breadth = {row.trade_date: row for row in snapshot.rows}
    eq = read_equal_history(source.key)
    equal_returns = {row.trade_date: row.return_ratio for row in eq.samples} if eq else {}
    benchmark = _market_series(_MARKET, "index", days[0], end, source)
    bars = {bar.trade_date: bar for bar in benchmark.rows}
    return_splits = benchmark_return_components(
        days, {day: (bar.open, bar.close) for day, bar in bars.items()}
    )
    equity = read_cached_equity_sessions(source, days)
    if equity and any(day not in breadth for day in selected):
        for row in market_breadth_series(days, equity):
            breadth.setdefault(row.trade_date, MarketBreadthPointRead.model_validate(row))
    sentiment = read_cached_sentiment_sessions(source, tuple(selected))
    activity = {
        row.trade_date: row
        for row in market_activity_series(
            days,
            equity,
            {
                day: bar.close / bar.previous_close - 1
                for day, bar in bars.items()
                if bar.previous_close is not None and bar.previous_close > 0
            },
        )
    }
    risks = {
        row.trade_date: row
        for row in market_risk_series(
            days,
            closes={day: bar.close for day, bar in bars.items()},
            highs={day: bar.high for day, bar in bars.items()},
            lows={day: bar.low for day, bar in bars.items()},
            sessions=equity,
            sentiment=sentiment,
            visible=len(selected),
        )
    }
    output = []
    for i, day in enumerate(days):
        if day < start:
            continue
        broad = breadth.get(day)
        old = breadth.get(days[i - 5]) if i >= 5 else None
        current_lows = broad.extremes.get(20) if broad else None
        old_lows = old.extremes.get(20) if old else None
        trend = equal_weight_environment(days[: i + 1], equal_returns)
        risk = risks.get(day)
        volume = activity.get(day)
        parts = return_splits.get(day)
        accumulated = aggregate_return_components(
            days[max(0, i - RETURN_COMPONENT_WINDOW + 1) : i + 1], return_splits
        )
        output.append(
            StrategyHistoryPoint(
                date=day,
                values={
                    **{
                        f"breadth{window}": broad.above_ma[window].ratio
                        if broad and window in broad.above_ma
                        else None
                        for window in (5, 20, 60, 120)
                    },
                    **{
                        f"{prefix}{window}": getattr(broad.above_ma[window], field)
                        for prefix, field in (
                            ("breadthCount", "count"),
                            ("breadthEligible", "eligible"),
                        )
                        for window in (5, 20, 60, 120)
                        if broad and window in broad.above_ma
                    },
                    **{
                        f"{prefix}{window}": getattr(broad.extremes[window], field)
                        for prefix, field in (
                            ("newHighCount", "high_count"),
                            ("newHighRatio", "high_ratio"),
                            ("newLowCount", "low_count"),
                            ("newLowRatio", "low_ratio"),
                            ("newExtremeBalance", "balance"),
                        )
                        for window in (20, 60)
                        if broad and window in broad.extremes
                    },
                    "breadthChange5": broad.breadth_change_20_5 if broad else None,
                    "advance": broad.advance_ratio if broad else None,
                    "up": broad.up if broad else None,
                    "flat": broad.flat if broad else None,
                    "down": broad.down if broad else None,
                    "advance5": broad.advance_ratio_5 if broad else None,
                    "medianReturn": broad.median_return if broad else None,
                    "volumeBalance": broad.up_down_volume_ratio if broad else None,
                    "newLow": current_lows.low_ratio if current_lows else None,
                    "newLowChange5": current_lows.low_ratio - old_lows.low_ratio
                    if current_lows and old_lows
                    else None,
                    "trend20": trend.slope20,
                    "trend5": trend.slope5,
                    "priorDrawdown": trend.previous_drawdown,
                    "trend60": trend.slope60,
                    "logTrend20": log_trend_rate(trend.slope20),
                    "logTrend60": log_trend_rate(trend.slope60),
                    "r2": trend.r2_20,
                    "r2_60": trend.r2_60,
                    "efficiency20": trend.er20,
                    "acceleration": trend.acc,
                    "ma20": trend.ma20,
                    "ma60": trend.ma60,
                    "overnight": parts.overnight if parts else None,
                    "intraday": parts.intraday if parts else None,
                    "closeReturn": parts.close_to_close if parts else None,
                    "overnight20": accumulated.overnight if accumulated else None,
                    "intraday20": accumulated.intraday if accumulated else None,
                    "closeReturn20": accumulated.close_to_close if accumulated else None,
                    "amount": volume.amount_cny if volume else None,
                    "meanAmount20": volume.mean_amount_20_cny if volume else None,
                    "vr20": volume.vr20 if volume else None,
                    "vr20Percentile": volume.vr20_percentile_60 if volume else None,
                    "indexReturn20": risk.index.return20 if risk else None,
                    "volatility20": risk.index.volatility20 if risk else None,
                    "volatilityBaseline": risk.index.volatility_baseline if risk else None,
                    "atr14Ratio": risk.index.atr14_ratio if risk else None,
                    "downsideVolatility20": risk.index.downside_volatility20 if risk else None,
                    "maximumDrawdown60": risk.index.maximum_drawdown60 if risk else None,
                    "drawdown": risk.index.drawdowns.get(60) if risk else None,
                    "drawdown20": risk.index.drawdowns.get(20) if risk else None,
                    "drawdown120": risk.index.drawdowns.get(120) if risk else None,
                    "drawdownPercentile": risk.index.drawdown_percentile if risk else None,
                    "volatilityPercentile": risk.index.volatility_percentile if risk else None,
                    "limitDown": risk.stocks.limit_down_ratio if risk else None,
                    "extremeDown": risk.stocks.extreme_down_ratio if risk else None,
                    "correlation20": risk.stocks.correlation20 if risk else None,
                    "gapDown": risk.stocks.gap_down_ratio if risk else None,
                    "gapP05": risk.stocks.gap_p05 if risk else None,
                    "gapMedian": risk.stocks.gap_median if risk else None,
                    "gapP95": risk.stocks.gap_p95 if risk else None,
                },
            )
        )
    return output


def _return_series(
    source: _Source, code: str, days: tuple[date, ...], end: date
) -> dict[date, float]:
    if code == _EQUAL:
        equal = read_equal_history(source.key)
        return {item.trade_date: item.return_ratio for item in equal.samples} if equal else {}
    series = _market_series(code, "index", days[0], end, source)
    return index_return_series(days, {row.trade_date: row.close for row in series.rows})


def _rotation(
    source: _Source, symbol: str, days: tuple[date, ...], start: date, end: date
) -> list[StrategyHistoryPoint]:
    names = shenwan_catalog(source)
    if len(names) < _INDUSTRY_TOP:
        return []
    if symbol != "all" and symbol not in names:
        return []
    first = next((i for i, day in enumerate(days) if day >= start), len(days))
    days = days[max(0, first - 25) :]
    with ThreadPoolExecutor(max_workers=4) as pool:
        returns = dict(
            zip(
                names,
                pool.map(lambda code: _return_series(source, code, days, end), names),
                strict=True,
            )
        )
    output = []
    for i, day in enumerate(days):
        if day < start:
            continue
        window = days[max(0, i - 25) : i + 1]
        ranks = sector_persistence(window, returns, _INDUSTRY_TOP)
        if symbol != "all":
            values = {"persistence": ranks[symbol].ratio, "rank": ranks[symbol].ranks[-1]}
        else:
            states = tuple(
                IndustryState(
                    code,
                    name,
                    sector_strength(window, returns[code], {})[20].absolute_return,
                    None,
                    ranks[code].ratio,
                    None,
                    ranks=ranks[code].ranks,
                    rank_returns5=(
                        cumulative_return(window[:-5], returns[code], RANK_PERIOD),
                        cumulative_return(window, returns[code], RANK_PERIOD),
                    ),
                )
                for code, name in names.items()
            )
            result = rotation_metrics(states, expected_count=31, top_k=_INDUSTRY_TOP)
            values = {
                "retention": result.top_k_retention,
                "dispersion": result.dispersion20,
                "rankCorrelation": result.rank_spearman,
                "positive": result.positive_ratio,
            }
        output.append(StrategyHistoryPoint(date=day, values=values))
    return output


def _style(
    source: _Source,
    symbol: str,
    days: tuple[date, ...],
    start: date,
    end: date,
) -> list[StrategyHistoryPoint]:
    _, _, first, second = next(item for item in _STYLES if item[0] == symbol)
    days = tuple(day for day in days if day >= start - timedelta(days=120))
    a, b = (_return_series(source, code, days, end) for code in (first, second))
    return [
        StrategyHistoryPoint(
            date=day,
            values={
                f"{key}{period}": value
                for period, row in style_spreads(days[max(0, i - 60) : i + 1], a, b).items()
                for key, value in (
                    ("first", row.first_return),
                    ("second", row.second_return),
                    ("spread", row.spread),
                )
            },
        )
        for i, day in enumerate(days)
        if day >= start
    ]


def _sector_membership_history(
    source: _Source, symbol: str, start: date, end: date
) -> tuple[IndustryMembership, ...]:
    if symbol in shenwan_catalog(source):
        return shenwan_history(source, end, {symbol: symbol}, from_date=start)
    directory = read_subindustries(source)
    group = directory.get(symbol)
    if group is None:
        return ()
    return tuple(
        IndustryMembership(row.symbol, child.code, row.effective_from, row.effective_to)
        for row in read_shenwan_memberships(source, group.parent_code)
        if row.level_two is not None
        and (child := directory.get(row.level_two)) is not None
        and child.parent_code == group.parent_code
    )


def _sector(
    source: _Source,
    symbol: str,
    days: tuple[date, ...],
    start: date,
    end: date,
    *,
    theme: bool,
) -> list[StrategyHistoryPoint]:
    price_days = tuple(day for day in days if day >= start - timedelta(days=120 if theme else 235))
    days = tuple(day for day in days if day >= start - timedelta(days=120))
    if not days:
        return []
    equity = read_cached_equity_sessions(source, days)
    industry_history, _ = (
        _read(lambda: _sector_membership_history(source, symbol, days[0], end))
        if not theme
        else (None, "ok")
    )
    sector_series = _market_series(symbol, "index", price_days[0], end, source)
    market_series = _market_series(_MARKET, "index", price_days[0], end, source)
    sector_closes = {row.trade_date: row.close for row in sector_series.rows}
    market_closes = {row.trade_date: row.close for row in market_series.rows}
    sector = index_return_series(days, sector_closes)
    benchmark = index_return_series(days, market_closes)
    residual = (
        dict(
            zip(
                price_days,
                market_residual10_series(
                    [sector_closes.get(day) for day in price_days],
                    [market_closes.get(day) for day in price_days],
                ),
                strict=True,
            )
        )
        if not theme and sector_series.status == market_series.status == "ok"
        else {}
    )
    equal = _return_series(source, _EQUAL, days, end) if not theme else {}
    output = []
    membership_cache: dict[date, set[str]] = {}

    def members(day: date) -> set[str]:
        if day not in membership_cache:
            if theme:
                snap = theme_membership_snapshot(source, symbol, day)
                membership_cache[day] = set(snap[1]) if snap else set()
            else:
                membership_cache[day] = {
                    member
                    for member, code in industry_assignments(day, industry_history or ()).items()
                    if code == symbol
                }
        return membership_cache[day]

    for i, day in enumerate(days):
        if day < start:
            continue
        window = days[max(0, i - 60) : i + 1]
        strengths = sector_strength(window, sector, benchmark)
        return_legs = style_returns(window, sector, benchmark)
        item = (
            sector_internals(
                days[max(0, i - 24) : i + 1],
                equity,
                {symbol: members(day)},
                {symbol: members(days[i - 5])} if i >= 5 else {},
            ).get(symbol)
            if day in equity and members(day)
            else None
        )
        output.append(
            StrategyHistoryPoint(
                date=day,
                values={
                    **{
                        f"{key}{period}": value
                        for period, strength in strengths.items()
                        for key, value in (
                            ("absolute", strength.absolute_return),
                            ("relative", strength.relative_return),
                        )
                    },
                    **{
                        f"relativeLog{period}": relative_log_return(absolute, market)
                        for period, (absolute, market) in return_legs.items()
                    },
                    "relativeEqual20": sector_strength(window, sector, equal)[20].relative_return
                    if not theme
                    else None,
                    "aboveMa20": item.above_ma20 if item else None,
                    "advance": item.advance_ratio if item else None,
                    "breadthChange5": item.above_ma20_change_5 if item else None,
                    **({"residual10": residual.get(day)} if not theme else {}),
                    "advanceEligible": item.advance_eligible if item else None,
                    "maEligible": item.ma20_eligible if item else None,
                    "amount": item.amount_cny if item else None,
                },
            )
        )
    return output
