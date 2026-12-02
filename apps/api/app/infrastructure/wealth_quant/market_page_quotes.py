"""按可见列表读取盘中快照，确认当日收盘行情后切回 TuShare。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from pydantic import BaseModel, TypeAdapter
from redis.exceptions import RedisError
from wealth_quant.providers.futu_openapi import (
    FutuOpenAPIError,
    FutuSnapshot,
    FutuTradingDay,
    futu_instrument_candidate,
)
from wealth_quant.providers.tushare import TushareProviderError
from wealth_quant.providers.tushare.instrument_details import (
    fund_session_quotes,
    stock_session_quotes,
)

from app.core.time import now_china
from app.infrastructure.futu_minutes import (
    SessionWindow,
    _admission,
    _is_open,
    _latest_window,
    _minute_floor,
    _trading_days,
)
from app.infrastructure.managed_data import DataReadAdmission, DataSourceNotAdmittedError
from app.infrastructure.managed_futu import admitted_futu_provider
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_cache import (
    _read_cache,
    _write_cache,
    read_cache_batch,
    refresh_lock,
)
from app.infrastructure.wealth_quant.market_equity_snapshot import _read_dataset
from app.infrastructure.wealth_quant.market_monitor import _market_series, read_market_calendar
from app.schemas.market_page_quotes import (
    MarketPageQuoteRead,
    MarketPageQuotesRead,
    MarketPageQuotesRequest,
    MarketPageQuoteTarget,
)

_ITEM = "futu_market_snapshots"
_MARKET = "SH.000001"
_MINUTE = timedelta(minutes=1)


class _CachedQuote(BaseModel):
    row: FutuSnapshot | None = None


_CACHE_ROW = TypeAdapter(_CachedQuote)
_BOOL = TypeAdapter(bool)


@dataclass(frozen=True, slots=True)
class _Session:
    day: date
    previous: date | None
    windows: SessionWindow
    next_change: datetime | None


def _session(
    now: datetime, bound: DataReadAdmission | None, source: ManagedTushareSource | None
) -> _Session | None:
    days: tuple[FutuTradingDay, ...] = ()
    if bound is not None:
        try:
            days = _trading_days(_MARKET, now.date(), bound)
        except (FutuOpenAPIError, DataSourceNotAdmittedError):
            pass
    if not days and source is not None:
        try:
            dates = read_market_calendar(
                source,
                now.date() - timedelta(days=20),
                now.date() + timedelta(days=15),
            )
            days = tuple(FutuTradingDay(day, "WHOLE", 14400) for day in dates)
        except (TushareProviderError, RedisError, TypeError, ValueError, KeyError):
            return None
    expected, windows, next_change = _latest_window(days, _MARKET, now, check_settlement=False)
    if expected is None or not windows:
        return None
    previous = next((row.day for row in reversed(days) if row.day < expected.day), None)
    return _Session(expected.day, previous, windows, next_change)


def _quote_slot(now: datetime, session: _Session) -> tuple[datetime, int]:
    if _is_open(session.windows, now):
        return _minute_floor(now), 110
    ended = max(end for _, end in session.windows if end <= now)
    # 休市边界先接收一次更新，下一分钟再归档该时段快照。
    settled = min(_minute_floor(now), ended + _MINUTE)
    return settled, 110 if settled == ended else 86_400


def _last_snapshot_rows(scope: str, day: date, codes: list[str]) -> dict[str, FutuSnapshot]:
    cached = read_cache_batch([f"{scope}:last:{day}:{code}" for code in codes], _CACHE_ROW)
    return {entry.row.symbol: entry.row for entry in cached.values() if entry.row is not None}


def _snapshot_rows(
    scope: str,
    bound: DataReadAdmission,
    codes: tuple[str, ...],
    session: _Session,
    now: datetime,
) -> dict[str, FutuSnapshot]:
    cooldown = f"{scope}:limited"
    slot, ttl = _quote_slot(now, session)
    keys = {code: f"{scope}:{slot.isoformat()}:{code}" for code in codes}
    cached = read_cache_batch(list(keys.values()), _CACHE_ROW)
    if len(cached) != len(keys):
        with refresh_lock(scope, timeout=20, wait=3, allow_uncached=False) as acquired:
            cached = read_cache_batch(list(keys.values()), _CACHE_ROW)
            missing = [code for code, key in keys.items() if key not in cached]
            if (
                acquired
                and missing
                and _quote_slot(now_china(), session)[0] == slot
                and not _read_cache(cooldown, _BOOL)
            ):
                try:
                    with admitted_futu_provider(_ITEM, bound=bound) as (provider, _):
                        fetched = provider.snapshots(missing)
                except FutuOpenAPIError as exc:
                    if exc.kind == "limited":
                        _write_cache(cooldown, b"true", 90)
                    fetched = ()
                valid = {
                    row.symbol: row
                    for row in fetched
                    if row.trade_date == session.day
                    and row.last is not None
                    and row.open is not None
                    and session.windows[0][0] <= row.observed_at <= now_china() + _MINUTE
                }
                for code in missing:
                    row = valid.get(code)
                    entry = _CachedQuote(row=row)
                    cached[keys[code]] = entry
                    payload = _CACHE_ROW.dump_json(entry)
                    _write_cache(keys[code], payload, ttl if row is not None else min(ttl, 300))
                    if row is not None:
                        _write_cache(f"{scope}:last:{session.day}:{code}", payload, 7 * 86_400)
    rows = {entry.row.symbol: entry.row for entry in cached.values() if entry.row is not None}
    rows.update(
        _last_snapshot_rows(scope, session.day, [code for code in codes if code not in rows])
    )
    return rows


def _futu_quote(row: FutuSnapshot, bound: DataReadAdmission) -> MarketPageQuoteRead:
    last, previous = row.last, row.previous_close
    change = last - previous if last is not None and previous is not None else None
    return MarketPageQuoteRead(
        source="Futu",
        trade_date=row.trade_date,
        observed_at=row.observed_at,
        source_id=bound.source_id,
        source_revision=bound.source_revision,
        close=last,
        open=row.open,
        high=row.high,
        low=row.low,
        previous_close=previous,
        change_cny=change,
        return_ratio=change / previous if change is not None and previous else None,
        amplitude=(row.high - row.low) / previous
        if row.high is not None and row.low is not None and previous
        else None,
        volume_shares=row.volume,
        amount_cny=row.amount,
    )


def _official_quotes(
    source: ManagedTushareSource | None,
    day: date | None,
    targets: dict[str, MarketPageQuoteTarget],
    *,
    allow_indexes: bool,
) -> dict[str, MarketPageQuoteRead]:
    if source is None or day is None or not targets:
        return {}
    result = {}
    metadata = dict(source_id=source.source_id, source_revision=source.source_revision)
    for kind, dataset, fetch in (
        ("stock", "daily", stock_session_quotes),
        ("fund", "fund-daily", fund_session_quotes),
    ):
        members = {key: target.symbol for key, target in targets.items() if target.kind == kind}
        if members:
            rows = _read_dataset(source, day, dataset, fetch).rows
            result.update(
                {
                    key: MarketPageQuoteRead.model_validate(
                        {
                            **values,
                            **metadata,
                            "source": "TuShare",
                            "trade_date": day,
                        }
                    )
                    for key, symbol in members.items()
                    if (values := rows.get(symbol, {})).get("close") is not None
                }
            )
    if allow_indexes:
        indexes = [
            (key, target.symbol) for key, target in targets.items() if target.kind == "index"
        ]

        def index_quote(symbol: str) -> MarketPageQuoteRead | None:
            rows = _market_series(symbol, "index", day, day, source).rows
            if not rows or rows[-1].trade_date != day:
                return None
            row = rows[-1]
            previous = row.previous_close
            return MarketPageQuoteRead(
                source="TuShare",
                trade_date=day,
                source_id=source.source_id,
                source_revision=source.source_revision,
                close=row.close,
                open=row.open,
                high=row.high,
                low=row.low,
                previous_close=previous,
                change_cny=row.close - previous if previous else None,
                return_ratio=row.close / previous - 1 if previous else None,
                volume_shares=row.volume,
                amount_cny=row.amount,
            )

        if indexes:
            with ThreadPoolExecutor(max_workers=4) as pool:
                quotes = pool.map(index_quote, (symbol for _, symbol in indexes))
                result.update(
                    (key, quote)
                    for (key, _), quote in zip(indexes, quotes, strict=True)
                    if quote is not None
                )
    return result


def read_market_page_quotes(request: MarketPageQuotesRequest) -> MarketPageQuotesRead:
    now = now_china()
    source = enabled_tushare_source()
    try:
        bound = _admission(_ITEM)
    except DataSourceNotAdmittedError:
        bound = None
    session = _session(now, bound, source)
    if session is None:
        return MarketPageQuotesRead(refresh_at=now + _MINUTE)
    targets = {
        f"{target.kind}:{target.symbol}": target
        for target in request.targets
        if target.symbol.endswith((".SH", ".SZ", ".BJ", ".CSI", ".CNI", ".SI"))
    }
    started_today = session.day == now.date() and session.windows[0][0] <= now
    forming = started_today and now < session.windows[-1][1]
    items = {} if forming else _official_quotes(source, session.day, targets, allow_indexes=True)
    candidates = {
        key: code
        for key, target in targets.items()
        if key not in items
        and (code := futu_instrument_candidate(target.symbol, target.kind)) is not None
        and code.startswith(("SH.", "SZ.", "BJ."))
    }
    if bound is not None and candidates:
        try:
            scope = f"wealth-os:page-quotes:v1:{bound.cache_key}"
            codes = list(dict.fromkeys(candidates.values()))
            snapshots = (
                _snapshot_rows(scope, bound, tuple(codes), session, now)
                if started_today
                else (_last_snapshot_rows(scope, session.day, codes))
            )
            if _admission(_ITEM) == bound:
                items.update(
                    {
                        key: _futu_quote(snapshots[code], bound)
                        for key, code in candidates.items()
                        if code in snapshots
                    }
                )
        except DataSourceNotAdmittedError:
            pass
    if started_today and len(items) < len(targets):
        items.update(
            _official_quotes(
                source,
                session.previous,
                {key: target for key, target in targets.items() if key not in items},
                allow_indexes=False,
            )
        )
    refresh_at = session.next_change
    settling = any(end <= now < end + _MINUTE for _, end in session.windows)
    if started_today and (
        _is_open(session.windows, now) or settling or (not forming and candidates)
    ):
        minute = _minute_floor(now) + _MINUTE
        refresh_at = min(refresh_at, minute) if refresh_at else minute
    return MarketPageQuotesRead(
        items=items,
        market_open=started_today and _is_open(session.windows, now),
        refresh_at=refresh_at,
    )
