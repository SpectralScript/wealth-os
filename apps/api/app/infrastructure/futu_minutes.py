"""富途分钟行情的盘中准入、共享刷新与交易日持久化。"""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from math import isfinite
from typing import Literal
from zlib import compress, decompress
from zoneinfo import ZoneInfo

from pydantic import BaseModel, TypeAdapter
from wealth_quant.features.chart_intraday_volume_price import (
    MinuteReferences,
    analyze_minute_volume_price,
    minute_volume_price_references,
)
from wealth_quant.features.chart_volume_price import VolumePriceBar
from wealth_quant.features.intraday_turnover import (
    MinuteVolumeReference,
    local_minute,
    minute_amplitude,
    minute_volume_references,
    session_cumulative,
    traded_average_price,
    volume_change,
    volume_change_percentile,
)
from wealth_quant.providers.futu_openapi import (
    MAX_KLINE_BARS,
    FutuAdjustment,
    FutuDailyBar,
    FutuInstrument,
    FutuInstrumentKind,
    FutuOpenAPIError,
    FutuTradingDay,
    futu_instrument_candidate,
    futu_market_zone,
    futu_regular_sessions,
)

from app.db.session import SessionLocal
from app.infrastructure.managed_data import (
    DataReadAdmission,
    DataSourceNotAdmittedError,
    require_standard_data_admission,
)
from app.infrastructure.managed_futu import admitted_futu_provider
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_turnover import (
    project_turnover_averages,
    volume_price_bar,
)
from app.models.futu_minute_session import FutuMinuteSession
from app.schemas.futu_quotes import (
    FutuMinuteAvailability,
    FutuMinuteBarRead,
    FutuMinuteBarsRead,
    FutuMinuteChartBarRead,
    FutuMinuteVolumeAverageRead,
    FutuMinuteVolumeBaselineRead,
    FutuObservationMeta,
)
from app.schemas.market_intraday_volume_price import MinuteVolumePricePointRead
from app.schemas.market_trend import MarketTrendParameters
from app.schemas.market_turnover import ChartTurnoverAveragesRead

_ITEM = "futu_minute_bars"
_ROW_LIST = TypeAdapter(list[FutuMinuteBarRead])
_INSTRUMENT = TypeAdapter(tuple[FutuInstrument, ...])
_CALENDAR = TypeAdapter(tuple[FutuTradingDay, ...])
_BOOL = TypeAdapter(bool)
_RETRY_AT = TypeAdapter(datetime)
_MINUTE = timedelta(minutes=1)
_PERMISSION_RETRY = timedelta(minutes=5)
_CURRENT_PERMISSION_MESSAGE = "富途未授权读取实时分钟行情。"
_HISTORY_RETRY = timedelta(minutes=15)
_SETTLEMENT_DELAY = timedelta(minutes=15)
_VOLUME_LOOKBACK = 5
_VOLUME_RANK_LOOKBACK = 20
_VOLUME_HISTORY_BATCH = 5
SessionWindow = tuple[tuple[datetime, datetime], ...]
Endpoint = Literal["cur_kline", "history_kline"]


class _VolumeReferenceProfile(BaseModel):
    previous_trade_date: date | None
    sampled_dates: list[date]
    points: tuple[MinuteVolumeReference, ...]
    volume_price_references: MinuteReferences
    delayed: bool
    loading_history: bool


_VOLUME_PROFILE = TypeAdapter(_VolumeReferenceProfile)


def _now() -> datetime:
    return datetime.now(UTC)


def _admission(item_code: str = _ITEM) -> DataReadAdmission:
    with SessionLocal() as db:
        return require_standard_data_admission(item_code, db=db)


def _cache_prefix(bound: DataReadAdmission) -> str:
    return f"wealth-os:futu-minute:v1:{bound.source_id}:{bound.source_revision}"


def _reference[T](
    key: str,
    schema: TypeAdapter[T],
    fetch: Callable[[], T],
    ttl: int | Callable[[T], int],
    *,
    lease_seconds: int = 45,
) -> T:
    existing = _read_cache(key, schema)
    if existing is not None:
        return existing
    with refresh_lock(key, timeout=lease_seconds, allow_uncached=False) as acquired:
        existing = _read_cache(key, schema)
        if existing is not None:
            return existing
        if not acquired:
            raise FutuOpenAPIError("upstream", "富途行情缓存暂不可用，请稍后再试。")
        value = fetch()
        _write_cache(key, schema.dump_json(value), ttl(value) if callable(ttl) else ttl)
        return value


def _instrument(
    candidate: str,
    kind: FutuInstrumentKind | None,
    bound: DataReadAdmission,
) -> FutuInstrument | None:
    def fetch() -> tuple[FutuInstrument, ...]:
        with admitted_futu_provider("futu_instrument_identity", bound=bound) as (provider, _):
            instrument = provider.instrument(candidate)
            return (instrument,) if instrument else ()

    cached = _reference(f"{_cache_prefix(bound)}:instrument:{candidate}", _INSTRUMENT, fetch, 21600)
    return cached[0] if cached and (kind is None or cached[0].kind == kind) else None


def minute_availability(
    symbol: str,
    kind: FutuInstrumentKind | None,
) -> FutuMinuteAvailability:
    candidate = futu_instrument_candidate(symbol, kind)
    if candidate is None:
        return FutuMinuteAvailability()
    try:
        bound = _admission()
        instrument = _instrument(candidate, kind, bound)
        market_open, next_session_change_at = None, None
        if instrument is not None:
            try:
                market_open, next_session_change_at = _market_session_status(
                    instrument.symbol, bound,
                )
            except (DataSourceNotAdmittedError, FutuOpenAPIError):
                pass
        if _admission() != bound:
            return FutuMinuteAvailability(status="source_unavailable")
    except DataSourceNotAdmittedError:
        return FutuMinuteAvailability(status="source_unavailable")
    if instrument is None:
        return FutuMinuteAvailability()
    return FutuMinuteAvailability(
        status="available",
        symbol=instrument.symbol,
        time_zone=futu_market_zone(instrument.symbol).key,
        kind=instrument.kind,
        market_open=market_open,
        next_session_change_at=next_session_change_at,
    )


def _trading_days(
    symbol: str,
    anchor: date,
    bound: DataReadAdmission,
) -> tuple[FutuTradingDay, ...]:
    month = anchor.replace(day=1)
    start = month - timedelta(days=65)
    end = (month + timedelta(days=40)).replace(day=1) + timedelta(days=7)
    market = symbol.split(".", 1)[0]

    def fetch() -> tuple[FutuTradingDay, ...]:
        with admitted_futu_provider("futu_trading_sessions", bound=bound) as (provider, _):
            return provider.trading_days(symbol, start, end)

    return _reference(
        f"{_cache_prefix(bound)}:calendar-v2:{market}:{month}",
        _CALENDAR,
        fetch,
        21600,
    )


def _market_session_status(
    symbol: str, bound: DataReadAdmission,
) -> tuple[bool | None, datetime | None]:
    now = _now()
    today = now.astimezone(futu_market_zone(symbol)).date()
    days = _trading_days(symbol, today, bound)
    for day in days:
        if day.day < today:
            continue
        for start, end in futu_regular_sessions(symbol, day):
            if now < start:
                return False, start
            if now < end:
                return True, end
    return (False if days else None), None


def _minute_floor(now: datetime) -> datetime:
    return now.replace(second=0, microsecond=0)


def _utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


def _session_key(
    bound: DataReadAdmission, stock_id: int, day: date, price_basis: str,
) -> tuple[str, int, int, date, str]:
    return bound.source_id, bound.source_revision, stock_id, day, price_basis


def _stored_rows(state: FutuMinuteSession) -> list[FutuMinuteBarRead]:
    return [
        row for row in _ROW_LIST.validate_json(decompress(state.rows))
        if row.endpoint != "history_kline" or row.bar_time <= row.received_at
    ]


def _cached_day(
    bound: DataReadAdmission,
    stock_id: int,
    day: date,
    price_basis: str = "raw",
) -> tuple[list[FutuMinuteBarRead], datetime | None, datetime | None, bool]:
    with SessionLocal() as db:
        state = db.get(FutuMinuteSession, _session_key(bound, stock_id, day, price_basis))
        if state is None:
            return [], None, None, False
        return (
            _stored_rows(state),
            _utc(state.live_checked_at),
            _utc(state.history_checked_at),
            state.history_final,
        )


def _mark_live_attempt(
    bound: DataReadAdmission,
    stock_id: int,
    day: date,
    now: datetime,
    price_basis: str,
) -> None:
    with SessionLocal.begin() as db:
        key = _session_key(bound, stock_id, day, price_basis)
        state = db.get(FutuMinuteSession, key)
        if state is None:
            state = FutuMinuteSession(
                source_id=bound.source_id,
                source_revision=bound.source_revision,
                stock_id=stock_id,
                trade_date=day,
                price_basis=price_basis,
                rows=compress(b"[]"),
            )
            db.add(state)
        state.live_checked_at = now


def _save_bars(
    bound: DataReadAdmission,
    stock_id: int,
    bars: tuple[FutuDailyBar, ...],
    endpoint: Endpoint,
    received_at: datetime,
    *,
    price_basis: str,
    history_day: date | None = None,
    finalized: bool = False,
) -> None:
    grouped: dict[date, list[FutuMinuteBarRead]] = defaultdict(list)
    for bar in bars:
        # 富途历史接口可能提前返回下一交易时段尚未形成的分钟线。
        if endpoint == "history_kline" and bar.bar_time > received_at:
            continue
        grouped[bar.trade_date].append(
            FutuMinuteBarRead(
                **asdict(bar),
                endpoint=endpoint,
                received_at=received_at,
            )
        )
    if history_day is not None:
        grouped.setdefault(history_day, [])
    with SessionLocal.begin() as db:
        for day, day_rows in grouped.items():
            key = _session_key(bound, stock_id, day, price_basis)
            state = db.get(FutuMinuteSession, key)
            if state is None:
                state = FutuMinuteSession(
                    source_id=bound.source_id,
                    source_revision=bound.source_revision,
                    stock_id=stock_id,
                    trade_date=day,
                    price_basis=price_basis,
                    rows=compress(b"[]"),
                )
                db.add(state)
            if state.history_final:
                continue
            rows = {row.bar_time: row for row in _stored_rows(state)}
            for row in day_rows:
                existing = rows.get(row.bar_time)
                if (
                    endpoint == "cur_kline"
                    and existing
                    and existing.endpoint == "history_kline"
                    and row.bar_time < received_at - 2 * _MINUTE
                ):
                    continue
                rows[row.bar_time] = row
            state.rows = compress(_ROW_LIST.dump_json([rows[at] for at in sorted(rows)]))
            if day == history_day:
                state.history_checked_at = received_at
                state.history_final = finalized


def _is_open(windows: SessionWindow, now: datetime) -> bool:
    return any(start <= now < end for start, end in windows)


def _latest_window(
    days: tuple[FutuTradingDay, ...],
    symbol: str,
    now: datetime,
    *,
    check_settlement: bool = True,
) -> tuple[FutuTradingDay | None, SessionWindow, datetime | None]:
    day = now.astimezone(futu_market_zone(symbol)).date()
    today = next((item for item in days if item.day == day), None)
    today_hours = futu_regular_sessions(symbol, today) if today else ()
    if _is_open(today_hours, now):
        return (
            today,
            today_hours,
            min(
                _minute_floor(now) + _MINUTE,
                next(end for start, end in today_hours if start <= now < end),
            ),
        )
    upcoming = next(
        (
            start
            for item in days
            if item.day >= day
            for start, _ in futu_regular_sessions(symbol, item)
            if start > now
        ),
        None,
    )
    if today and today_hours[0][0] <= now:
        settled = today_hours[-1][1] + _SETTLEMENT_DELAY
        if check_settlement and today_hours[-1][1] <= now < settled:
            upcoming = min(upcoming, settled) if upcoming else settled
        return today, today_hours, upcoming
    previous = next((item for item in reversed(days) if item.day < day), None)
    return previous, futu_regular_sessions(symbol, previous) if previous else (), upcoming


def _need_history(
    windows: SessionWindow,
    now: datetime,
    last_try: datetime | None,
    final: bool,
) -> bool:
    if final:
        return False
    if last_try is None:
        return True
    stable_from = windows[-1][1] + _SETTLEMENT_DELAY
    return last_try < stable_from <= now or last_try + _HISTORY_RETRY <= now


def _covers_sessions(observed: set[datetime], windows: SessionWindow) -> bool:
    if not observed:
        return False
    # 兼容按区间起点或终点标记的分钟时点，要求每个时段的分钟连续完整。
    for start, end in windows:
        count = int((end - start) / _MINUTE)
        if not any(
            all(start + (offset + minute) * _MINUTE in observed for minute in range(count))
            for offset in (0, 1)
        ):
            return False
    return True


def _minute_rows(
    bound: DataReadAdmission,
    instrument: FutuInstrument,
    day: date,
    windows: SessionWindow,
    *,
    live: bool,
    latest_view: bool,
    adjustment: FutuAdjustment = "raw",
    adjustment_anchor: date | None = None,
) -> tuple[list[FutuMinuteBarRead], bool]:
    stock_id = instrument.stock_id
    price_basis = "raw" if adjustment == "raw" else f"{adjustment}:{adjustment_anchor}"
    now = _now()
    rows, live_at, history_at, final = _cached_day(bound, stock_id, day, price_basis)
    current_denial = f"{_cache_prefix(bound)}:minutes:{stock_id}:{day}:current-permission"

    def current_denied() -> bool:
        retry_at = _read_cache(current_denial, _RETRY_AT)
        return retry_at is not None and now < retry_at

    def should_fetch() -> bool:
        if live:
            if current_denied():
                raise FutuOpenAPIError("permission", _CURRENT_PERMISSION_MESSAGE)
            return live_at is None or live_at < _minute_floor(now)
        close = windows[-1][1]
        historical_day = day < now.astimezone(futu_market_zone(instrument.symbol)).date()
        if final or _covers_sessions(
            {row.bar_time for row in rows
             if (historical_day or row.endpoint == "history_kline") and row.received_at >= close},
            windows,
        ):
            return False
        if latest_view and now < close + _SETTLEMENT_DELAY and not _is_open(windows, now):
            elapsed = tuple(window for window in windows if window[1] <= now)
            if elapsed:
                completed_at = elapsed[-1][1]
                if history_at and history_at >= completed_at:
                    if now - history_at < _HISTORY_RETRY or any(
                        row.endpoint == "history_kline" and row.received_at >= completed_at
                        for row in rows
                    ):
                        return False
                # 盘中快照即使覆盖最后一分钟，也可能在该分钟结束前收到。
                return not _covers_sessions(
                    {row.bar_time for row in rows
                     if row.endpoint == "history_kline" and row.received_at >= completed_at},
                    elapsed,
                )
        return _need_history(windows, now, history_at, final)

    if not should_fetch():
        return rows, not rows and not final and history_at is None
    lock_key = f"{_cache_prefix(bound)}:minutes:{stock_id}:{price_basis}"
    with refresh_lock(lock_key, timeout=90, wait=3, allow_uncached=False) as acquired:
        if not acquired:
            return _cached_day(bound, stock_id, day, price_basis)[0], True
        rows, live_at, history_at, final = _cached_day(bound, stock_id, day, price_basis)
        now = _now()
        if live and not _is_open(windows, now):
            return rows, False
        if not should_fetch():
            return rows, not rows and not final and history_at is None
        current_limit = f"{_cache_prefix(bound)}:cooldown:cur-kline"
        history_limit = f"{_cache_prefix(bound)}:cooldown:history-kline"
        history_failure = f"{lock_key}:{day}:history-unavailable"
        limited = _read_cache(current_limit if live else history_limit, _BOOL)
        if limited or (not live and _read_cache(history_failure, _BOOL)):
            if rows:
                return rows, True
            raise FutuOpenAPIError(
                "limited" if limited else "upstream",
                "富途分钟行情暂不可读取，请稍后再试。",
            )

        def read_history(through: datetime | None = None) -> None:
            try:
                with admitted_futu_provider(_ITEM, bound=bound) as (provider, _):
                    bars = provider.historical_minutes(
                        instrument.symbol, day, adjustment=adjustment,
                    )
            except FutuOpenAPIError as exc:
                _write_cache(
                    history_limit if exc.kind == "limited" else history_failure, b"true", 90
                )
                raise
            received = _now()
            _save_bars(
                bound,
                stock_id,
                bars if through is None else tuple(bar for bar in bars if bar.bar_time <= through),
                "history_kline",
                received,
                price_basis=price_basis,
                history_day=day,
                finalized=now >= windows[-1][1] + _SETTLEMENT_DELAY,
            )

        try:
            if live:
                active_start = next(start for start, end in windows if start <= now < end)
                completed_at = next(
                    (end for _, end in reversed(windows) if end <= active_start), None,
                )
                history_through = _minute_floor(now) - 2 * _MINUTE
                missing_history = history_at is None and history_through > windows[0][0]
                missing_completed_session = completed_at is not None and (
                    history_at is None or history_at < completed_at
                )
                if (
                    (missing_history or missing_completed_session)
                    and not _read_cache(history_limit, _BOOL)
                    and not _read_cache(history_failure, _BOOL)
                ):
                    # 首次补齐当日较早时段，最近两分钟交给当前接口更新。
                    try:
                        read_history(history_through)
                    except FutuOpenAPIError:
                        pass
                    else:
                        rows, _, history_at, _ = _cached_day(bound, stock_id, day, price_basis)
                _mark_live_attempt(bound, stock_id, day, now, price_basis)
                latest = rows[-1].bar_time if rows else None
                needs_recent = latest is None or max(active_start, latest) < history_through
                count = MAX_KLINE_BARS if needs_recent else 3
                try:
                    with admitted_futu_provider(
                        _ITEM,
                        bound=bound,
                        guard_current=lambda: _is_open(windows, _now()),
                    ) as (provider, _):
                        bars = provider.current_minutes(
                            instrument.symbol, count, adjustment=adjustment,
                        )
                except FutuOpenAPIError as exc:
                    if exc.kind == "limited":
                        _write_cache(current_limit, b"true", 90)
                    if exc.kind == "permission" and _is_open(windows, _now()):
                        _write_cache(
                            current_denial, _RETRY_AT.dump_json(now + _PERMISSION_RETRY),
                            int(_PERMISSION_RETRY.total_seconds()),
                        )
                    raise
                received = _now()
                if any(bar.trade_date > day or bar.bar_time > received + _MINUTE for bar in bars):
                    raise FutuOpenAPIError("invalid_data", "富途当前分钟行情含未来时点。")
                _save_bars(bound, stock_id, bars, "cur_kline", received, price_basis=price_basis)
                # 美股全天超过 370 根，当前接口无法覆盖的开盘段须走历史接口。
                if (
                    len(bars) == MAX_KLINE_BARS
                    and bars[0].trade_date == day
                    and bars[0].bar_time > windows[0][0] + _MINUTE
                    and (not rows or rows[0].bar_time > windows[0][0] + _MINUTE)
                    and history_at is None
                    and not _read_cache(history_limit, _BOOL)
                    and not _read_cache(history_failure, _BOOL)
                ):
                    read_history()
            else:
                read_history()
        except FutuOpenAPIError as exc:
            if live and exc.kind == "permission" and current_denied():
                raise
            cached = _cached_day(bound, stock_id, day, price_basis)[0]
            if cached:
                return cached, True
            raise
        return _cached_day(bound, stock_id, day, price_basis)[0], False


def minute_bars(
    symbol: str,
    kind: FutuInstrumentKind | None,
    before: date | None,
    *,
    live: bool,
    adjustment: FutuAdjustment = "raw",
    trend: MarketTrendParameters | None = None,
) -> FutuMinuteBarsRead:
    candidate = futu_instrument_candidate(symbol, kind)
    if candidate is None:
        raise FutuOpenAPIError("input", "该标的没有可核验的富途证券代码。")
    bound = _admission()
    instrument = _instrument(candidate, kind, bound)
    if instrument is None:
        raise FutuOpenAPIError("input", "该标的没有可核验的富途证券代码。")
    if instrument.kind == "index":
        adjustment = "raw"
    zone = futu_market_zone(instrument.symbol)
    now = _now()
    today = now.astimezone(zone).date()
    if before and not date(2, 1, 1) <= before <= today:
        raise FutuOpenAPIError("input", "富途历史分钟行情游标超出范围。")
    days = tuple(
        item
        for item in _trading_days(candidate, before or today, bound)
        if instrument.listed_on is None or item.day >= instrument.listed_on
    )
    anchor = None
    if adjustment != "raw":
        current_days = days if before is None else _trading_days(candidate, today, bound)
        anchor = next(
            (session.day for session in reversed(current_days) if session.day <= today), today,
        )
    if before is None:
        day, windows, refresh_at = _latest_window(days, candidate, now)
        market_open = _is_open(windows, now)
    else:
        day = next((item for item in reversed(days) if item.day < before), None)
        windows = futu_regular_sessions(candidate, day) if day else ()
        refresh_at, market_open = None, False

    # 前复权基准日的价格等于原价，可与动态日 K 和成交观察共用同一分片。
    read_adjustment = (
        "raw" if adjustment == "forward_adjusted" and day and day.day == anchor else adjustment
    )
    rows: list[FutuMinuteBarRead] = []
    delayed = live_permission_denied = False
    if day:
        try:
            rows, delayed = _minute_rows(
                bound, instrument, day.day, windows, live=live and market_open,
                latest_view=before is None, adjustment=read_adjustment, adjustment_anchor=anchor,
            )
        except FutuOpenAPIError as exc:
            if exc.kind != "permission" or not (live and market_open):
                raise
            live_permission_denied = True
            delayed = True
            price_basis = "raw" if read_adjustment == "raw" else f"{read_adjustment}:{anchor}"
            rows = _cached_day(bound, instrument.stock_id, day.day, price_basis)[0]
            previous = next((item for item in reversed(days) if item.day < day.day), None)
            if previous and not _regular_minutes(rows, windows):
                previous_windows = futu_regular_sessions(candidate, previous)
                try:
                    previous_rows, _ = _minute_rows(
                        bound, instrument, previous.day, previous_windows, live=False,
                        latest_view=False, adjustment=adjustment, adjustment_anchor=anchor,
                    )
                except FutuOpenAPIError:
                    previous_rows = []
                if _regular_minutes(previous_rows, previous_windows):
                    day, windows, rows = previous, previous_windows, previous_rows
                    read_adjustment = adjustment
    visible = _regular_minutes(rows, windows)
    if read_adjustment != "raw" and day and visible:
        try:
            raw_rows, raw_delayed = _minute_rows(
                bound, instrument, day.day, windows,
                live=live and market_open, latest_view=before is None,
            )
        except FutuOpenAPIError:
            raw_rows, raw_delayed = [], True
        # 富途复权记录在拆股前可能改变成交量额，量价数据只按相同分钟时点拼合。
        raw_by_time = {row.bar_time: row for row in raw_rows}
        for index, row in enumerate(visible):
            raw = raw_by_time.get(row.bar_time)
            visible[index] = row.model_copy(update={
                "amount": raw.amount if raw else None,
                "volume": raw.volume if raw else None,
            })
        delayed = delayed or raw_delayed
    warmup: list[FutuMinuteBarRead] = []
    warmup_windows: SessionWindow = ()
    if day and visible:
        previous = next((item for item in reversed(days) if item.day < day.day), None)
        if previous:
            warmup_windows = futu_regular_sessions(candidate, previous)
            previous_rows, _, _, _ = _cached_day(bound, instrument.stock_id, previous.day)
            warmup = _regular_minutes(previous_rows, warmup_windows)[-19:]
    if _admission() != bound:
        raise DataSourceNotAdmittedError("富途来源配置已变更，请重新读取。")
    amount = session_cumulative(((row.bar_time, row.amount) for row in visible), windows)
    volume = session_cumulative(((row.bar_time, row.volume) for row in visible), windows)
    averages = _minute_moving_averages(visible, trend)
    turnover = _minute_turnover_averages([*warmup, *visible], warmup_windows + windows)
    next_before = (
        day.day
        if day and (instrument.listed_on is None or day.day > instrument.listed_on)
        else None
    )
    return FutuMinuteBarsRead(
        observation=FutuObservationMeta(**asdict(bound), received_at=now),
        symbol=instrument.symbol,
        trade_date=day.day if day else None,
        time_zone=zone.key,
        adjustment=adjustment,
        adjustment_anchor=anchor,
        rows=[
            FutuMinuteChartBarRead(
                **row.model_dump(),
                minute_of_day=local_minute(row.bar_time, zone),
                cumulative_amount=total_amount,
                cumulative_volume=total_volume,
                traded_average_price=traded_average_price(total_amount, total_volume)
                if instrument.kind != "index" else None,
                amplitude=minute_amplitude(row.high, row.low, row.open),
                moving_averages=means,
                turnover_averages=turnover_means,
            )
            for row, total_amount, total_volume, means, turnover_means in zip(
                visible, amount, volume, averages, turnover[len(warmup):], strict=True,
            )
        ],
        next_before=next_before,
        refresh_at=refresh_at if live else None,
        market_open=market_open,
        delayed=delayed,
        live_permission_denied=live_permission_denied,
    )


def _minute_turnover_averages(
    rows: list[FutuMinuteBarRead], windows: SessionWindow,
) -> list[ChartTurnoverAveragesRead]:
    samples: list[FutuMinuteBarRead | None] = []
    positions: list[int] = []
    ends = tuple(end for _, end in windows)
    for index, row in enumerate(rows):
        if index:
            previous = rows[index - 1].bar_time
            previous_window = bisect_left(ends, previous)
            current_window = bisect_left(ends, row.bar_time)
            # 休市时段不计入窗口。仅当两侧都覆盖相邻交易时段边界时接续均线。
            consecutive = (
                row.bar_time - previous == _MINUTE
                if previous_window == current_window
                else current_window == previous_window + 1
                and ends[previous_window] - previous <= _MINUTE
                and row.bar_time - windows[current_window][0] <= _MINUTE
            )
            if not consecutive:
                samples.append(None)
        positions.append(len(samples))
        samples.append(row)
    means = project_turnover_averages(samples)
    return [means[position] for position in positions]


def _minute_moving_averages(
    rows: list[FutuMinuteBarRead], trend: MarketTrendParameters | None,
) -> list[dict[int, float | None] | None]:
    if not trend or not rows:
        return [None] * len(rows)
    import pandas as pd  # type: ignore[import-untyped]
    from wealth_quant.features.computation.technical_indicators import rolling_close_mean

    positions: list[int] = []
    closes: list[float | None] = []
    previous = rows[0].bar_time
    for row in rows:
        if row.bar_time - previous > _MINUTE:
            closes.append(None)
        positions.append(len(closes))
        closes.append(row.close)
        previous = row.bar_time
    series = pd.Series(closes, dtype=float)
    series = series.where(series.gt(0))
    means = {window: rolling_close_mean(series, window).tolist() for window in trend.ma_windows}
    return [
        {
            window: values[position] if isfinite(values[position]) else None
            for window, values in means.items()
        }
        for position in positions
    ]


def _regular_minutes(
    rows: list[FutuMinuteBarRead], windows: SessionWindow
) -> list[FutuMinuteBarRead]:
    return [row for row in rows if any(start <= row.bar_time <= end for start, end in windows)]


def _cumulative_volume_by_minute(
    rows: list[FutuMinuteBarRead], windows: SessionWindow, zone: ZoneInfo,
) -> dict[int, float]:
    visible = _regular_minutes(rows, windows)
    totals = session_cumulative(((row.bar_time, row.volume) for row in visible), windows)
    return {
        local_minute(row.bar_time, zone): total
        for row, total in zip(visible, totals, strict=True)
        if total is not None
    }


def minute_volume_baseline(
    symbol: str,
    kind: FutuInstrumentKind | None,
    day: date,
) -> FutuMinuteVolumeBaselineRead:
    candidate = futu_instrument_candidate(symbol, kind)
    if candidate is None:
        raise FutuOpenAPIError("input", "该标的没有可核验的富途证券代码。")
    bound = _admission()
    instrument = _instrument(candidate, kind, bound)
    if instrument is None:
        raise FutuOpenAPIError("input", "该标的没有可核验的富途证券代码。")
    zone = futu_market_zone(instrument.symbol)
    if not date(2, 1, 1) <= day <= _now().astimezone(zone).date():
        raise FutuOpenAPIError("input", "成交对比日期超出可查询范围。")

    sessions = _trading_days(instrument.symbol, day, bound)
    current_session = next((item for item in sessions if item.day == day), None)
    if current_session is None:
        raise FutuOpenAPIError("input", "请按该标的的交易日查看成交对比。")

    def fetch() -> _VolumeReferenceProfile:
        preceding = [item for item in sessions if item.day < day][
            -(_VOLUME_LOOKBACK + _VOLUME_RANK_LOOKBACK):
        ]
        by_day: dict[date, dict[int, float]] = {}
        intraday: dict[date, tuple[list[tuple[datetime, VolumePriceBar]], SessionWindow]] = {}
        delayed = False
        loading_history = False
        reads = 0
        for session in reversed(preceding):
            if instrument.listed_on is not None and session.day < instrument.listed_on:
                continue
            windows = futu_regular_sessions(instrument.symbol, session)
            rows, _, _, finalized = _cached_day(bound, instrument.stock_id, session.day)
            if not finalized and not _covers_sessions(
                {row.bar_time for row in rows if row.received_at >= windows[-1][1]}, windows,
            ):
                if reads >= _VOLUME_HISTORY_BATCH:
                    loading_history = True
                    continue
                reads += 1
                try:
                    rows, pending = _minute_rows(
                        bound, instrument, session.day, windows, live=False, latest_view=False,
                    )
                except FutuOpenAPIError:
                    delayed = True
                    continue
                if pending:
                    delayed = True
                    continue
            by_day[session.day] = _cumulative_volume_by_minute(rows, windows, zone)
            intraday[session.day] = (
                [(row.bar_time, volume_price_bar(row)) for row in _regular_minutes(rows, windows)],
                windows,
            )
        return _VolumeReferenceProfile(
            previous_trade_date=preceding[-1].day if preceding else None,
            sampled_dates=[
                item.day for item in preceding[-_VOLUME_LOOKBACK:] if by_day.get(item.day)
            ],
            points=minute_volume_references(
                [by_day.get(item.day, {}) for item in preceding],
                average_days=_VOLUME_LOOKBACK, rank_days=_VOLUME_RANK_LOOKBACK,
            ),
            volume_price_references=minute_volume_price_references(
                (intraday.get(item.day, ([], ())) for item in preceding), zone,
            ),
            delayed=delayed,
            loading_history=loading_history,
        )

    profile = _reference(
        f"{_cache_prefix(bound)}:volume-baseline-v6:{instrument.stock_id}:{day}",
        _VOLUME_PROFILE,
        fetch,
        lambda item: 90 if item.delayed else 5 if item.loading_history else 7 * 86_400,
        lease_seconds=120,
    )
    windows = futu_regular_sessions(instrument.symbol, current_session)
    raw = _cached_day(bound, instrument.stock_id, day)[0]
    current = _cumulative_volume_by_minute(raw, windows, zone)
    now = _now()
    visible = _regular_minutes(raw, windows)
    volume_price = analyze_minute_volume_price(
        [(row.bar_time, volume_price_bar(row)) for row in visible], windows, zone,
        profile.volume_price_references, as_of=now, estimate_vwap=instrument.kind != "index",
    )
    points = []
    for point in profile.points:
        observed = current.get(point.minute)
        change = volume_change(observed, point.average_cumulative_volume)
        points.append(FutuMinuteVolumeAverageRead(
            minute=point.minute,
            sample_count=point.sample_count,
            average_cumulative_volume=point.average_cumulative_volume,
            previous_cumulative_volume=point.previous_cumulative_volume,
            change_vs_previous=volume_change(observed, point.previous_cumulative_volume),
            change_vs_ma5=change,
            percentile_sample_count=len(point.historical_ma_changes),
            ma5_change_percentile=volume_change_percentile(
                change, point.historical_ma_changes, history=_VOLUME_RANK_LOOKBACK,
            ),
        ))
    if _admission() != bound:
        raise DataSourceNotAdmittedError("富途来源配置已变更，请重新读取。")
    return FutuMinuteVolumeBaselineRead(
        source_id=bound.source_id,
        source_revision=bound.source_revision,
        trade_date=day,
        lookback=_VOLUME_LOOKBACK,
        minimum_samples=_VOLUME_LOOKBACK,
        percentile_lookback=_VOLUME_RANK_LOOKBACK,
        previous_trade_date=profile.previous_trade_date,
        sampled_dates=profile.sampled_dates,
        points=points,
        intraday_volume_price={
            minute: MinuteVolumePricePointRead.model_validate(point)
            for minute, point in volume_price.items()
        },
        delayed=profile.delayed,
        loading_history=profile.loading_history,
    )
