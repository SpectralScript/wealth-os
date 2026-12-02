"""行情及研究指标历史的数据读取、日期对齐与分页。"""

from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import date, datetime, time, timedelta
from functools import partial
from math import isfinite
from typing import Literal

from pydantic import TypeAdapter
from wealth_quant.features.chart_bars import ChartBar
from wealth_quant.features.chart_indicators import (
    TrendChartSettings,
    macd_chart_indicators,
    trend_chart_indicators,
)
from wealth_quant.features.daily_observation import (
    daily_bar_returns,
    daily_price_observations,
    residual_observation,
)
from wealth_quant.features.targets.earnings_observation import (
    annual_earnings_observation,
    quarterly_earnings_history,
)
from wealth_quant.providers.tushare.instrument_details import instrument_indicator_history
from wealth_quant.providers.tushare.strategy_observation import (
    broker_annual_eps,
    preliminary_earnings_dates,
    recent_company_announcements,
    reported_eps,
)

from app.core.time import CHINA_TZ, now_china
from app.domain.financial_objects import FinancialMembershipRead
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.market_chart_adjustment import project_adjusted_market_series
from app.infrastructure.wealth_quant.market_monitor import (
    _enabled_source,
    _market_series,
    _Source,
    _wind_series,
    market_listing_date,
    observation_bars,
)
from app.infrastructure.wealth_quant.strategy_observations import (
    _read,
    read_peer_observation_history,
)
from app.schemas.market_monitor import MarketPriceAdjustment
from app.schemas.strategy_history import (
    StrategyHistoryPoint,
    StrategyHistoryRead,
    StrategyHistoryScope,
)
from app.schemas.strategy_observations import CompanyAnnouncementRead, ObservationStatus

_FIRST = date(1990, 1, 1)
_PAGE_DAYS = {
    "peers": 21,
    "theme": 21,
    "quarterly": 730,
    "annual": 1096,
    "reports": 365,
    "events": 90,
    "recovery": 98,
}
_BENCHMARK = "000300.SH"
_RESIDUAL_FIELDS = {
    "rm20": "momentum20",
    "rm5": "momentum5",
    "previousRm5": "previous_momentum5",
    "residualAcceleration": "daily_acceleration",
    "rr10": "reversal10",
}
_QUOTE_FIELDS = {
    "pe": "pe_ttm",
    "pb": "pb",
    "ps": "ps_ttm",
    "turnover": "turnover_rate",
    "volumeRatio": "volume_ratio",
}


def read_strategy_history(
    scope: StrategyHistoryScope,
    symbol: str,
    kind: Literal["stock", "fund", "index"],
    before: date | None,
    *,
    industry_at: Callable[[date], FinancialMembershipRead | None] | None = None,
    adjustment: MarketPriceAdjustment = "raw",
    adjustment_anchor: date | None = None,
) -> StrategyHistoryRead:
    now = now_china()
    cutoff = (
        now.date()
        if scope in {"annual", "quarterly", "events", "reports"}
        else market_data_cutoff()
    )
    if before and before <= _FIRST:
        return StrategyHistoryRead(scope=scope, status="empty", start=before, end=before)
    end = min(cutoff, before - timedelta(days=1)) if before else cutoff
    start = max(_FIRST, end - timedelta(days=_PAGE_DAYS.get(scope, 120) - 1))
    source = _enabled_source()
    if not source:
        return StrategyHistoryRead(scope=scope, status="unconfigured", start=start, end=end)
    if scope == "recovery":
        from app.infrastructure.wealth_quant.recovery_monitor import read_recovery_history

        return read_recovery_history(source, symbol, start, end)

    def load() -> StrategyHistoryRead:
        events: list[CompanyAnnouncementRead] = []
        if scope in {"price", "residual"}:
            points, status = _price(
                source,
                kind,
                symbol,
                start,
                end,
                industry_at if scope == "residual" else None,
                adjustment=adjustment,
                adjustment_anchor=adjustment_anchor,
            )
        elif scope == "quotes" or scope == "reports":
            points, status = _indicator_history(source, scope, kind, symbol, start, end)
        elif scope in ("annual", "quarterly", "events", "peers"):
            (points, events), status = _special(source, scope, symbol, start, end, now)
        else:
            from app.infrastructure.wealth_quant.strategy_history_context import (
                read_context_history,
            )

            points, status = read_context_history(source, scope, symbol, start, end)

        more = status in {"ok", "partial", "empty"} and not (
            adjustment != "raw" and status == "partial"
        )
        return StrategyHistoryRead(
            scope=scope,
            status="empty" if status == "ok" and not points and not events else status,
            start=start,
            end=end,
            next_before=start if start > _FIRST and more else None,
            points=points,
            events=events,
        )

    # 个股残差使用用户数据中的历史分类，分类修订后立即按当前可知口径读取。
    if scope == "residual":
        return load()
    version = "strategy-history:v3"
    if scope == "price":
        version = "strategy-history:price:v4"
    elif scope == "sector":
        version = "strategy-history:sector-recovery:v1"
    elif scope in {"market", "rotation", "theme"}:
        version = "strategy-history:market-indicators:v4"
    return cached_projection(
        version,
        (source.key, scope, symbol, kind, start, end, adjustment, adjustment_anchor),
        TypeAdapter(StrategyHistoryRead),
        load,
        ttl=300,
    )


def _indicator_history(
    source: _Source,
    scope: Literal["quotes", "reports"],
    kind: Literal["stock", "fund", "index"],
    symbol: str,
    start: date,
    end: date,
) -> tuple[list[StrategyHistoryPoint], ObservationStatus]:
    section: Literal["metrics", "reports"] = "metrics" if scope == "quotes" else "reports"
    rows, status = _read(
        lambda: instrument_indicator_history(source.provider(), kind, symbol, section, start, end)
    )
    points = []
    for row in rows or ():
        day = row.published_date or row.observation_date
        if day is None:
            continue
        values: dict[str, float | None] = {
            field.code: field.value for field in row.fields if isinstance(field.value, float)
        }
        if scope == "quotes" and kind == "stock":
            values.update({key: values.get(field) for key, field in _QUOTE_FIELDS.items()})
        points.append(
            StrategyHistoryPoint(
                date=day,
                values=values,
                detail=f"数据所属日期 {row.observation_date}" if row.published_date else None,
            )
        )
    return points, status


def _price(
    source: _Source,
    kind: Literal["stock", "fund", "index"],
    symbol: str,
    start: date,
    end: date,
    industry_at: Callable[[date], FinancialMembershipRead | None] | None,
    *,
    adjustment: MarketPriceAdjustment = "raw",
    adjustment_anchor: date | None = None,
) -> tuple[list[StrategyHistoryPoint], ObservationStatus]:
    # MACD 的递归 EMA 需要足够的跨页预热，减少分页种子对可见值的影响。
    warmup = start - timedelta(days=260 if industry_at and kind != "index" else 420)
    series = (
        _wind_series(warmup, end)
        if kind == "index" and symbol == "881001.WI"
        else _market_series(symbol, kind, warmup, end, source)
    )
    if adjustment != "raw":
        series = project_adjusted_market_series(
            series,
            source,
            adjustment,
            adjustment_anchor,
            listing_date=market_listing_date,
            visible_start=start,
        )
    if not series.rows:
        if series.adjustment_status == "permission":
            return [], "permission"
        status: ObservationStatus = "empty" if series.status == "empty" else "unavailable"
        return [], status
    base = _market_series(_BENCHMARK, "index", warmup, end, source)
    bars = observation_bars(series.rows)
    base_bars = observation_bars(base.rows) if series.status == base.status == "ok" else []
    if industry_at:
        stock_returns, market_returns = daily_bar_returns(bars), daily_bar_returns(base_bars)
        sectors: dict[str, dict[date, float]] = {}
        points = []
        for bar in bars:
            day = bar.trade_date
            if day < start:
                continue
            membership = industry_at(day)
            code = membership.object.code if membership else None
            if code and membership and day in market_returns:
                if code not in sectors:
                    sector = _market_series(code, "index", warmup, end, source)
                    sectors[code] = (
                        daily_bar_returns(observation_bars(sector.rows))
                        if sector.status == "ok"
                        else {}
                    )
                # 保留基准中无有效昨收的日期，不能用更早的交易日填补模型窗口。
                window = [
                    item.trade_date
                    for item in base_bars
                    if membership.valid_from <= item.trade_date <= day
                ]
                native = residual_observation(window, stock_returns, market_returns, sectors[code])
                fields = asdict(native)
                values = {key: fields[field] for key, field in _RESIDUAL_FIELDS.items()}
            else:
                values = dict.fromkeys(_RESIDUAL_FIELDS)
            points.append(
                StrategyHistoryPoint(
                    date=day, values=values, detail=membership.object.name if membership else None
                )
            )
        return points, "ok" if any(
            any(v is not None for v in p.values.values()) for p in points
        ) else "partial"

    points = project_daily_price_history(bars, base_bars, start, extended=kind == "index")
    return points, "ok" if (
        series.status == base.status == "ok" and series.adjustment_status != "partial"
    ) else "partial"


def project_daily_price_history(
    bars: Sequence[ChartBar], base_bars: Sequence[ChartBar], start: date, *, extended: bool
) -> list[StrategyHistoryPoint]:
    points = []
    by_day = {bar.trade_date: bar for bar in bars}
    macd = dict(zip(by_day, macd_chart_indicators([bar.close for bar in bars]), strict=True))
    extended_trend = (
        dict(
            zip(
                (bar.trade_date for bar in bars),
                trend_chart_indicators(
                    [bar.close for bar in bars],
                    TrendChartSettings(ma_windows=(5, 10, 20, 60, 120, 250)),
                ),
                strict=True,
            )
        )
        if extended
        else {}
    )
    for row in daily_price_observations(bars, base_bars, start=start):
        bar = by_day[row.trade_date]
        oscillator = macd[row.trade_date]
        values = {
            "close": row.close,
            "open": bar.open if bar.open is not None and isfinite(bar.open) else None,
            "previousClose": bar.previous_close
            if bar.previous_close is not None and isfinite(bar.previous_close)
            else None,
            "high": bar.high if bar.high is not None and isfinite(bar.high) else None,
            "low": bar.low if bar.low is not None and isfinite(bar.low) else None,
            "volume": bar.volume if bar.volume is not None and isfinite(bar.volume) else None,
            "change": row.latest_return,
            "amount": row.amount,
            "amountRatio": row.amount_ratio20,
            "gap": row.overnight_log_return,
            "intraday": row.intraday_log_return,
            "drawdown": row.peak_drawdown60,
            "maximumDrawdown": row.analytics.maximum_drawdown_60,
            "volatility": row.analytics.volatility_20,
            "rsi": row.analytics.rsi_20,
            "macdDif": oscillator.dif,
            "macdDea": oscillator.dea,
            "macdHistogram": oscillator.histogram,
            "ma20": row.trend.moving_averages[20],
            "fit20": row.trend.regression_r2[20],
            "acceleration": row.trend.acceleration,
            "atr20": row.atr20,
            "extension": row.extension_atr20,
            "high5": row.prior_high5,
            "high20": row.prior_high20,
            "breakout5": row.distance_to_high5,
            "breakout20": row.distance_to_high20,
        }
        for days in (5, 20, 60):
            values[f"slope{days}"] = row.trend.slopes[days]
            values[f"relative{days}"] = row.relative_log_returns[days]
        indicators = extended_trend.get(row.trade_date, row.trend)
        values.update({f"ma{days}": value for days, value in indicators.moving_averages.items()})
        values.update({f"fit{days}": value for days, value in indicators.regression_r2.items()})
        values.update(
            {f"efficiency{days}": value for days, value in indicators.efficiency_ratio.items()}
        )
        values.update(
            momentum5=row.analytics.momentum_5,
            momentum20=row.analytics.momentum_20,
            momentum60=row.analytics.momentum_60,
        )
        points.append(StrategyHistoryPoint(date=row.trade_date, values=values))
    return points


def _special(
    source: _Source,
    scope: Literal["annual", "quarterly", "quotes", "events", "peers"],
    symbol: str,
    start: date,
    end: date,
    now: datetime,
) -> tuple[tuple[list[StrategyHistoryPoint], list[CompanyAnnouncementRead]], ObservationStatus]:
    if scope == "peers":
        rows, status = read_peer_observation_history(source, symbol, start, end)
        return (
            [
                StrategyHistoryPoint(
                    date=row.trade_date,
                    detail=row.industry_name,
                    values={
                        "momentumRank": row.momentum.rank if row.momentum else None,
                        "reversalRank": row.reversal.rank if row.reversal else None,
                        "momentumScore": row.momentum.score if row.momentum else None,
                        "reversalScore": row.reversal.score if row.reversal else None,
                        "momentumSamples": row.momentum.sample_size if row.momentum else None,
                        "reversalSamples": row.reversal.sample_size if row.reversal else None,
                        "verifiedSessions": row.verified_sessions,
                        "members": row.member_count,
                        "eligibleMembers": row.eligible_members,
                    },
                )
                for row in rows
                if row.trade_date
            ],
            [],
        ), status

    provider = source.provider()

    as_of = min(now, datetime.combine(end + timedelta(days=1), time.min, CHINA_TZ))
    if scope == "events":
        items, status = _read(
            lambda: recent_company_announcements(
                provider, symbol, min(now, datetime.combine(end, time.max, CHINA_TZ)), start=start
            )
        )
        events = [CompanyAnnouncementRead.model_validate(row) for row in items or ()]
        totals: dict[date, int] = {}
        for event in events:
            day = event.published_at.astimezone(CHINA_TZ).date()
            totals[day] = totals.get(day, 0) + 1
        return (
            [
                StrategyHistoryPoint(date=day, values={"announcements": count})
                for day, count in sorted(totals.items())
            ],
            events,
        ), status

    reports, status = _read(
        lambda: reported_eps(
            provider,
            symbol,
            annual=scope == "annual",
            today=as_of.date(),
            start=start - timedelta(days=365 * 5) if scope == "quarterly" else start,
        )
    )
    if scope == "quarterly":
        quarters = quarterly_earnings_history(reports or (), start=start, as_of=as_of)
        return (
            [
                StrategyHistoryPoint(
                    date=row.published_on,
                    detail=str(row.period),
                    values={
                        "quarterEps": float(row.actual_eps) if row.actual_eps is not None else None,
                        "sue": float(row.sue) if row.sue is not None else None,
                        "sueSamples": row.sue_samples,
                    },
                )
                for row in quarters
            ],
            [],
        ), status

    points = []
    for period in sorted({report.period for report in reports or ()}):
        group = [report for report in reports or () if report.period == period]
        annual = annual_earnings_observation(group, (), None, as_of=as_of)
        if annual is None or annual.published_on < start:
            continue
        early, early_status = _read(partial(preliminary_earnings_dates, provider, symbol, period))
        if early is not None:
            cutoff = min((annual.published_on, *early))
            forecasts, early_status = _read(partial(broker_annual_eps, provider, symbol, cutoff))
            annual = (
                annual_earnings_observation(group, forecasts or (), early, as_of=as_of) or annual
            )
        if early_status != "ok" or annual.surprise is None:
            status = "partial"
        points.append(
            StrategyHistoryPoint(
                date=annual.published_on,
                detail=str(annual.period),
                values={
                    "annualEps": float(annual.actual_eps)
                    if annual.actual_eps is not None
                    else None,
                    "expectedEps": float(annual.expected_eps)
                    if annual.expected_eps is not None
                    else None,
                    "institutions": annual.institutions,
                    "surprise": float(annual.surprise) if annual.surprise is not None else None,
                },
            )
        )
    return (points, []), status
