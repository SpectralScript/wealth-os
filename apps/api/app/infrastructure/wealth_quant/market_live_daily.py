"""用经准入的富途盘中 K 线更新当前周期，已发布行情优先使用 TuShare。"""

from contextlib import suppress
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, TypeAdapter
from wealth_quant.features.chart_bars import (
    ChartBar,
    ChartBarPeriod,
    aggregate_session_bars,
    chart_period_start,
)
from wealth_quant.features.intraday_turnover import (
    average_volume_progress,
    closing_volume_forecast,
    local_minute,
    session_volume_progress,
)
from wealth_quant.providers.futu_openapi import (
    FutuAdjustment,
    FutuInstrument,
    FutuOpenAPIError,
    FutuTradingDay,
    futu_instrument_candidate,
    futu_market_zone,
    futu_regular_sessions,
)

from app.infrastructure.futu_minutes import (
    _SETTLEMENT_DELAY,
    SessionWindow,
    _admission,
    _cache_prefix,
    _cached_day,
    _covers_sessions,
    _instrument,
    _is_open,
    _latest_window,
    _minute_floor,
    _minute_rows,
    _now,
    _reference,
    _regular_minutes,
    _trading_days,
)
from app.infrastructure.managed_data import (
    DataReadAdmission,
    DataSourceNotAdmittedError,
)
from app.infrastructure.managed_futu import admitted_futu_provider
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.schemas.futu_quotes import FutuDailyBarRead
from app.schemas.market_monitor import (
    MarketKind,
    MarketLiveDailyRead,
    MarketMonitorBar,
    MarketVolumeForecastRead,
)

NativeLongPeriod = Literal["week", "month", "quarter", "year"]
NativePeriod = Literal["day", "week", "month", "quarter", "year"]
NATIVE_LONG_PERIODS: dict[ChartBarPeriod, NativeLongPeriod] = {
    "week": "week", "month": "month", "quarter": "quarter", "year": "year",
}
_LIVE_ITEM = "futu_current_chart_bars"
_VOLUME_FORECAST_LOOKBACK = 20
_RECHECK_TUSHARE = timedelta(minutes=4)
_BOOL = TypeAdapter(bool)


class _ClosedBar(BaseModel):
    bar: FutuDailyBarRead | None
    observed_at: datetime


class CurrentChartBars(BaseModel):
    bars: tuple[FutuDailyBarRead, ...] = ()
    observed_at: datetime
    delayed: bool = False


class _VolumeProgressProfile(BaseModel):
    sampled_dates: tuple[date, ...] = ()
    progress: dict[int, float] = Field(default_factory=dict)


_CLOSED_BAR = TypeAdapter(_ClosedBar)
_CURRENT = TypeAdapter(CurrentChartBars)
_VOLUME_PROGRESS = TypeAdapter(_VolumeProgressProfile)


@dataclass(frozen=True, slots=True)
class LiveChartWindow:
    calendar_admission: DataReadAdmission
    instrument: FutuInstrument
    day: date
    previous: date | None
    windows: SessionWindow
    refresh_at: datetime
    market_open: bool
    forming: bool


@dataclass(frozen=True, slots=True)
class LiveDailyProjection:
    row: MarketMonitorBar | None = None
    observation: MarketLiveDailyRead | None = None


def _live_admission() -> DataReadAdmission:
    return _admission(_LIVE_ITEM)


def _historical_day(window: LiveChartWindow) -> _ClosedBar:
    bound, instrument, day = window.calendar_admission, window.instrument, window.day
    settled_at = window.windows[-1][1] + _SETTLEMENT_DELAY
    now = _now()
    stage = "paused" if window.forming else "closed" if now < settled_at else "settled"

    def fetch() -> _ClosedBar:
        try:
            with admitted_futu_provider("futu_daily_bars", bound=bound) as (provider, _):
                rows = provider.daily_bars(instrument.symbol, day, day)
        except FutuOpenAPIError:
            rows = ()
        return _ClosedBar(
            bar=FutuDailyBarRead.model_validate(rows[0]) if rows else None,
            observed_at=_now(),
        )

    return _reference(
        f"{_cache_prefix(bound)}:history-daily:v2:{instrument.stock_id}:{day}:{stage}",
        _CLOSED_BAR,
        fetch,
        lambda item: (
            7 * 86_400 if item.bar and stage == "settled"
            else 7200 if item.bar and stage == "paused"
            else 60 if item.bar else 90
        ),
    )


def resolve_live_chart_window(
    symbol: str, kind: MarketKind, latest_tushare: date | None, now: datetime,
) -> tuple[LiveChartWindow | None, datetime | None]:
    candidate = futu_instrument_candidate(symbol, kind)
    if not candidate or not candidate.startswith(("SH.", "SZ.", "BJ.")):
        return None, None

    today = now.date()
    regular = futu_regular_sessions(candidate, FutuTradingDay(today, "WHOLE", 14400))
    refresh_at = _minute_floor(now) + timedelta(minutes=1) if _is_open(regular, now) else None
    try:
        bound = _admission()
        days = _trading_days(candidate, today, bound)
        expected, windows, schedule = _latest_window(
            days, candidate, now, check_settlement=latest_tushare != today,
        )
        retry_at = now + _RECHECK_TUSHARE
        refresh_at = min(schedule or retry_at, retry_at)
        if expected is None:
            return None, refresh_at
        day = expected.day
        if latest_tushare is not None and latest_tushare >= day:
            return None, schedule
        current = _is_open(windows, now)
        forming = day == today and now < windows[-1][1]
        if forming and schedule is not None:
            refresh_at = schedule
        instrument = _instrument(candidate, kind, bound)
        if not instrument or (instrument.listed_on is not None and day < instrument.listed_on):
            return None, schedule
        if _admission() != bound:
            return None, refresh_at
        previous = next((item.day for item in reversed(days) if item.day < day), None)
        return LiveChartWindow(
            bound, instrument, day, previous, windows, refresh_at, current, forming,
        ), refresh_at
    except (DataSourceNotAdmittedError, FutuOpenAPIError):
        return None, refresh_at


def defer_native_reconciliation(
    window: LiveChartWindow,
    period: NativeLongPeriod,
    adjustment: FutuAdjustment,
    anchor: date | None,
    *,
    record: bool = False,
) -> bool:
    """原生周期和已发布口径冲突时，短期复用动态日线并稍后重新核验。"""
    key = (
        f"{_cache_prefix(window.calendar_admission)}:native-reconciliation:v1:"
        f"{window.instrument.stock_id}:{window.day}:{period}:{adjustment}:{anchor}"
    )
    if record:
        _write_cache(key, b"true", 300)
        return True
    return _read_cache(key, _BOOL) is True


def read_current_chart_bars(
    window: LiveChartWindow,
    period: NativePeriod,
    adjustment: FutuAdjustment = "raw",
) -> tuple[CurrentChartBars, DataReadAdmission] | None:
    day, instrument = window.day, window.instrument
    try:
        bound = _live_admission()
        calendar = window.calendar_admission
        if (bound.source_id, bound.source_revision) != (
            calendar.source_id, calendar.source_revision,
        ):
            return None
        key = (
            f"{_cache_prefix(bound)}:native-current:v1:"
            f"{instrument.stock_id}:{day}:{period}:{adjustment}"
        )
        limit = f"{_cache_prefix(bound)}:cooldown:cur-kline"
        now = _now()
        prior = _read_cache(f"{key}:last", _CURRENT)
        if not window.market_open or not _is_open(window.windows, now):
            return (prior, bound) if prior is not None and _live_admission() == bound else None

        floor = _minute_floor(now)

        def fetch() -> CurrentChartBars:
            with refresh_lock(
                f"{key}:serial", timeout=30, wait=3, allow_uncached=False,
            ) as acquired:
                last = _read_cache(f"{key}:last", _CURRENT)
                fallback = (
                    last.model_copy(update={"delayed": True})
                    if last else CurrentChartBars(observed_at=now, delayed=True)
                )
                if (
                    not acquired or _read_cache(limit, _BOOL)
                    or not _is_open(window.windows, _now()) or _minute_floor(_now()) != floor
                ):
                    return fallback
                count = 1 if adjustment == "raw" else 2
                try:
                    with admitted_futu_provider(
                        _LIVE_ITEM, bound=bound,
                        guard_current=lambda: _is_open(window.windows, _now()),
                    ) as (provider, _):
                        bars = provider.current_kline(
                            instrument.symbol, period, count, adjustment=adjustment,
                        )
                except FutuOpenAPIError as exc:
                    if exc.kind == "limited":
                        _write_cache(limit, b"true", 90)
                    return fallback
                if (
                    not bars
                    or chart_period_start(bars[-1].trade_date, period)
                    != chart_period_start(day, period)
                ):
                    return fallback
                result = CurrentChartBars(
                    bars=tuple(FutuDailyBarRead.model_validate(bar) for bar in bars),
                    observed_at=_now(),
                )
                _write_cache(f"{key}:last", _CURRENT.dump_json(result), 24 * 3600)
                return result

        bucket = floor.isoformat()
        result = _reference(f"{key}:{bucket}", _CURRENT, fetch, 95)
        if not result.bars or _live_admission() != bound:
            return None
        return result, bound
    except (FutuOpenAPIError, DataSourceNotAdmittedError):
        return None


def _daily_result(
    window: LiveChartWindow,
    raw: MarketMonitorBar,
    observed_at: datetime,
    method: Literal["futu_minutes", "futu_current_daily", "futu_daily"],
    delayed: bool = False,
) -> LiveDailyProjection:
    if _admission() != window.calendar_admission:
        return LiveDailyProjection()
    return LiveDailyProjection(
        raw,
        MarketLiveDailyRead(
            trade_date=window.day, previous_trade_date=window.previous, method=method,
            source_id=window.calendar_admission.source_id,
            source_revision=window.calendar_admission.source_revision,
            observed_at=observed_at, market_open=window.market_open, raw_bar=raw, delayed=delayed,
        ),
    )


def _daily_from_minutes(window: LiveChartWindow, *, history_only: bool) -> LiveDailyProjection:
    cached = _cached_day(window.calendar_admission, window.instrument.stock_id, window.day)[0]
    minutes = [
        row for row in cached
        if (not history_only or row.endpoint == "history_kline")
        and any(start <= row.bar_time <= end for start, end in window.windows)
    ]
    now = _now()
    completed = tuple((start, end) for start, end in window.windows if end <= now)
    if history_only and not _covers_sessions({row.bar_time for row in minutes}, completed):
        return LiveDailyProjection()
    bar = aggregate_session_bars([
        ChartBar(row.trade_date, row.open, row.high, row.low, row.close,
                 volume=row.volume, amount=row.amount)
        for row in minutes
    ])
    if bar is None:
        return LiveDailyProjection()
    references = {row.previous_close for row in minutes if row.previous_close is not None}
    raw = MarketMonitorBar.model_validate(bar)
    if len(references) == 1:
        raw.previous_close = references.pop()
    return _daily_result(window, raw, minutes[-1].received_at, "futu_minutes", not history_only)


def read_live_daily(window: LiveChartWindow) -> LiveDailyProjection:
    try:
        if not window.market_open:
            published = _historical_day(window)
            if published.bar is not None:
                return _daily_result(
                    window, MarketMonitorBar.model_validate(published.bar),
                    published.observed_at, "futu_daily",
                )
            with suppress(FutuOpenAPIError):
                _minute_rows(
                    window.calendar_admission, window.instrument, window.day,
                    window.windows, live=False, latest_view=True,
                )
            historical_minutes = _daily_from_minutes(window, history_only=True)
            if historical_minutes.row is not None:
                return historical_minutes
        current = read_current_chart_bars(window, "day")
        if current is not None and current[0].bars[-1].trade_date == window.day:
            observation, _ = current
            return _daily_result(
                window, MarketMonitorBar.model_validate(observation.bars[-1]),
                observation.observed_at, "futu_current_daily",
                observation.delayed or not window.market_open,
            )
        return _daily_from_minutes(window, history_only=False)
    except (DataSourceNotAdmittedError, FutuOpenAPIError):
        return LiveDailyProjection()


def _load_volume_profile(window: LiveChartWindow) -> _VolumeProgressProfile:
    bound, instrument, day = window.calendar_admission, window.instrument, window.day
    zone = futu_market_zone(instrument.symbol)
    days = _trading_days(instrument.symbol, day, bound)
    preceding = [item for item in days if item.day < day][-_VOLUME_FORECAST_LOOKBACK:]
    if len(preceding) != _VOLUME_FORECAST_LOOKBACK or (
        instrument.listed_on is not None and preceding[0].day < instrument.listed_on
    ):
        return _VolumeProgressProfile()
    current_slots = [(local_minute(start, zone), local_minute(end, zone))
                     for start, end in window.windows]
    profiles = []
    for session in preceding:
        windows = futu_regular_sessions(instrument.symbol, session)
        slots = [(local_minute(start, zone), local_minute(end, zone)) for start, end in windows]
        if slots != current_slots:
            return _VolumeProgressProfile()
        rows, pending = _minute_rows(
            bound, instrument, session.day, windows, live=False, latest_view=False,
        )
        observations = [
            (row.bar_time, row.volume) for row in _regular_minutes(rows, windows)
            if row.received_at >= windows[-1][1]
        ]
        progress = session_volume_progress(observations, windows, zone)
        if pending or not progress:
            return _VolumeProgressProfile()
        profiles.append(progress)
    return _VolumeProgressProfile(
        sampled_dates=tuple(item.day for item in preceding),
        progress=average_volume_progress(profiles),
    )


def read_closing_volume_forecast(
    window: LiveChartWindow, observation: MarketLiveDailyRead,
) -> MarketVolumeForecastRead | None:
    """按富途最新日 K 累计量和已归档分钟量估算今日收盘成交量。"""
    volume = observation.raw_bar.volume
    if (
        not window.forming or observation.delayed or volume is None or volume <= 0
        or observation.observed_at < window.windows[0][0] + timedelta(minutes=1)
        or _now() >= window.windows[-1][1]
    ):
        return None
    bound = window.calendar_admission
    zone = futu_market_zone(window.instrument.symbol)
    key = f"{_cache_prefix(bound)}:volume-progress:v2:{window.instrument.stock_id}:{window.day}"
    try:
        if _admission() != bound:
            return None
        profile = _reference(
            key, _VOLUME_PROGRESS, lambda: _load_volume_profile(window),
            lambda cached: 86_400 if cached.progress else 300,
            lease_seconds=120,
        )
        projection = closing_volume_forecast(
            volume, local_minute(observation.observed_at, zone), profile.progress,
        )
        if projection is None or _admission() != bound or _now() >= window.windows[-1][1]:
            return None
        estimate, progress = projection
        return MarketVolumeForecastRead(
            trade_date=window.day, observed_at=observation.observed_at,
            closes_at=window.windows[-1][1],
            estimated_close_volume=estimate, expected_progress=progress,
            sampled_dates=profile.sampled_dates,
        )
    except (DataSourceNotAdmittedError, FutuOpenAPIError):
        return None


def intraday_projection_scope(symbol: str, kind: MarketKind, now: datetime) -> str | None:
    """同一分钟内的展示投影复用相同的日历、交易时段和盘中 K 线准入。"""
    candidate = futu_instrument_candidate(symbol, kind)
    if not candidate or not candidate.startswith(("SH.", "SZ.", "BJ.")):
        return None
    windows = futu_regular_sessions(candidate, FutuTradingDay(now.date(), "WHOLE", 14400))
    if not _is_open(windows, now):
        return None
    try:
        return f"{_admission().cache_key}:{_live_admission().cache_key}"
    except DataSourceNotAdmittedError:
        return None
