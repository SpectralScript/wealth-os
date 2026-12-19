"""按已核验交易时段读取富途盘口和逐笔成交，每项共享一分钟观测。"""

from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import BaseModel, TypeAdapter

from app.infrastructure import futu_minutes
from app.infrastructure.managed_data import DataReadAdmission, DataSourceNotAdmittedError
from app.infrastructure.managed_futu import admitted_futu_provider
from app.infrastructure.wealth_quant.contracts.futu import (
    FutuInstrumentKind,
    FutuOpenAPIError,
    FutuQuoteProvider,
    futu_instrument_candidate,
    futu_market_zone,
    futu_regular_sessions,
)
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.schemas.futu_market_depth import (
    FutuDepthPart,
    FutuDepthStatus,
    FutuMarketDepthRead,
    FutuOrderBookRead,
    FutuTickRead,
)

_BOOK_ITEM = "futu_order_books"
_TICKS_ITEM = "futu_recent_ticks"
_BOOK_LEVELS = 5
_TRADE_LIMIT = 40
_KEEP_LAST_SECONDS = 7 * 86400
_FAILURES: dict[str, tuple[FutuDepthStatus, int]] = {
    "permission": ("permission", 300),
    "limited": ("limited", 120),
    "input": ("unavailable", 300),
}


def _now() -> datetime:
    return futu_minutes._now()


class _CachedPart[T](BaseModel):
    observed: FutuDepthPart[T]
    next_attempt_at: datetime


_BOOK_CACHE = TypeAdapter(_CachedPart[FutuOrderBookRead])
_TICKS_CACHE = TypeAdapter(_CachedPart[FutuTickRead])
_COOLDOWN = TypeAdapter(datetime)


def _retained_snapshot[T](part: FutuDepthPart[T]) -> FutuDepthPart[T]:
    return part.model_copy(update={"status": "ready" if part.rows else "not_loaded"})


def _read_part[T](
    item: str,
    identity: DataReadAdmission,
    stock_id: int,
    in_session: Callable[[], bool],
    reader: Callable[[FutuQuoteProvider], tuple[T, ...]],
    schema: TypeAdapter[_CachedPart[T]],
) -> FutuDepthPart[T]:
    try:
        access = futu_minutes._admission(item)
    except DataSourceNotAdmittedError:
        return FutuDepthPart(status="unavailable")
    if (access.source_id, access.source_revision) != (identity.source_id, identity.source_revision):
        return FutuDepthPart(status="unavailable")
    prefix = f"{futu_minutes._cache_prefix(access)}:depth:{access.converter_ref}"
    key = f"{prefix}:{stock_id}"
    blocked_key = f"{prefix}:rate-limit"
    cached = _read_cache(key, schema)
    if not in_session():
        return _retained_snapshot(cached.observed) if cached else FutuDepthPart()
    if cached and cached.next_attempt_at > _now():
        return cached.observed

    with refresh_lock(key, timeout=35, wait=2, allow_uncached=False) as acquired:
        cached = _read_cache(key, schema)
        last = cached.observed if cached else FutuDepthPart[T]()
        now = _now()
        if not in_session():
            return _retained_snapshot(last)
        if cached and cached.next_attempt_at > now:
            return last
        if not acquired:
            return _retained_snapshot(last)
        retry_at = futu_minutes._minute_floor(now) + timedelta(minutes=1)
        limit = _read_cache(blocked_key, _COOLDOWN)
        if limit and limit > now:
            return last.model_copy(update={"status": "limited"})
        try:
            with admitted_futu_provider(
                item, bound=access, guard_current=in_session,
            ) as (provider, _):
                rows = reader(provider)
        except DataSourceNotAdmittedError:
            return FutuDepthPart(status="unavailable")
        except FutuOpenAPIError as exc:
            if not in_session():
                return _retained_snapshot(last)
            status, wait = _FAILURES.get(exc.kind, ("unavailable", 0))
            retry_at = max(retry_at, now + timedelta(seconds=wait))
            if status == "limited":
                _write_cache(blocked_key, _COOLDOWN.dump_json(retry_at), wait)
            observed = last.model_copy(update={
                "status": status, "source_id": access.source_id,
                "source_revision": access.source_revision,
            })
        else:
            observed = FutuDepthPart(
                status="ready", source_id=access.source_id, source_revision=access.source_revision,
                rows=rows, received_at=_now(),
            )
        _write_cache(
            key, schema.dump_json(_CachedPart(observed=observed, next_attempt_at=retry_at)),
            _KEEP_LAST_SECONDS,
        )
        return observed


def market_depth(symbol: str, kind: FutuInstrumentKind | None) -> FutuMarketDepthRead:
    candidate = futu_instrument_candidate(symbol, kind)
    if candidate is None:
        raise FutuOpenAPIError("input", "该标的没有可核验的富途证券代码。")
    identity = futu_minutes._admission("futu_instrument_identity")
    instrument = futu_minutes._instrument(candidate, kind, identity)
    if instrument is None:
        raise FutuOpenAPIError("input", "该标的没有可核验的富途证券代码。")

    now = _now()
    zone = futu_market_zone(instrument.symbol)
    today = now.astimezone(zone).date()
    calendar = futu_minutes._trading_days(instrument.symbol, today, identity)
    day = next((day for day in calendar if day.day == today), None)
    windows = futu_regular_sessions(instrument.symbol, day) if day is not None else ()

    def in_session() -> bool:
        return futu_minutes._is_open(windows, _now())

    def known_time(at: datetime) -> bool:
        latest = _now() + timedelta(seconds=5)
        return at <= latest and any(start <= at <= end for start, end in windows)

    def order_book(provider: FutuQuoteProvider) -> tuple[FutuOrderBookRead, ...]:
        return tuple(
            FutuOrderBookRead.model_validate(book)
            for book in provider.order_book(instrument.symbol, _BOOK_LEVELS)
            if (book.bids or book.asks)
            and (book.observed_at is None or known_time(book.observed_at))
        )

    def recent_ticks(provider: FutuQuoteProvider) -> tuple[FutuTickRead, ...]:
        return tuple(
            FutuTickRead.model_validate(tick)
            for tick in provider.recent_ticks(instrument.symbol, _TRADE_LIMIT)
            if known_time(tick.traded_at)
        )

    books = (
        FutuDepthPart[FutuOrderBookRead](status="unsupported")
        if instrument.kind == "index"
        else _read_part(
            _BOOK_ITEM, identity, instrument.stock_id, in_session, order_book, _BOOK_CACHE,
        )
    )
    ticks = _read_part(
        _TICKS_ITEM, identity, instrument.stock_id, in_session, recent_ticks, _TICKS_CACHE,
    )
    market_open = in_session()
    if futu_minutes._admission("futu_instrument_identity") != identity:
        raise DataSourceNotAdmittedError("富途来源配置已变更，请重新读取。")
    refresh_at = futu_minutes._minute_floor(now) + timedelta(minutes=1) if market_open else None
    return FutuMarketDepthRead(
        symbol=instrument.symbol,
        time_zone=zone.key,
        market_open=market_open,
        refresh_at=refresh_at,
        order_book=books,
        recent_trades=ticks,
    )
