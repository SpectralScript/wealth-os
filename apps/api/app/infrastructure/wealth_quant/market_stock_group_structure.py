"""按当前成分和统一市场日历构建个人股票分组的轮动观察。"""

from dataclasses import replace
from datetime import date, timedelta

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from wealth_quant.features.market_structure import (
    BREADTH_CHANGE_PERIOD,
    PERIODS,
    PERSISTENCE_PERIOD,
    ROTATION_HISTORY_SESSIONS,
    SECTOR_MA_PERIOD,
    cumulative_return,
    index_return_series,
    sector_internals,
)
from wealth_quant.providers.tushare import TushareProviderError
from wealth_quant.providers.tushare.stock_group import build_stock_group_index

from app.core.canonical import stable_hash
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_monitor import (
    _market_series,
    read_cached_equity_sessions,
    read_market_calendar,
    read_market_listings,
)
from app.infrastructure.wealth_quant.market_stock_group import read_stock_group_bars
from app.infrastructure.wealth_quant.market_structure import project_sector_group
from app.schemas.market_stock_group import StockGroupStatus, StockGroupStructureRead
from app.schemas.market_structure import SectorGroupRead

StockGroupSpec = tuple[str, str, tuple[str, ...]]
_TOP = 2
_SCHEMA = TypeAdapter(StockGroupStructureRead)


def _load(source: ManagedTushareSource, end: date, groups: tuple[StockGroupSpec, ...]):
    start = end - timedelta(days=420)
    reference = _market_series("000985.CSI", "index", start, end, source)
    if not reference.rows:
        return _blank("unavailable", groups)
    target = reference.rows[-1].trade_date
    days = read_market_calendar(source, start, target)[
        -(max(PERIODS) + ROTATION_HISTORY_SESSIONS) :
    ]
    if not days or days[-1] != target:
        return _blank("unavailable", groups)

    symbols = {symbol for _, _, members in groups for symbol in members}
    listings = {
        item.symbol: item for item in read_market_listings(source) if item.symbol in symbols
    }
    bars, missing = read_stock_group_bars(source, days, listings)
    market = index_return_series(days, {row.trade_date: row.close for row in reference.rows})
    names = {code: name for code, name, _ in groups}
    members_by_group = {code: set(members) & listings.keys() for code, _, members in groups}
    closes: dict[str, dict[date, float]] = {}
    returns: dict[str, dict[date, float]] = {}
    observed: dict[str, date | None] = {}
    for code, members in members_by_group.items():
        index = build_stock_group_index(
            days,
            {stock: bars[stock] for stock in members},
            {stock: listings[stock].listed_on for stock in members},
        )
        closes[code] = {row.trade_date: row.close for row in index.rows}
        returns[code] = {row.trade_date: row.return_ratio for row in index.rows}
        observed[code] = index.rows[-1].trade_date if index.rows else None

    comparison_days = days[-ROTATION_HISTORY_SESSIONS:]
    breadth_days = days[
        -(ROTATION_HISTORY_SESSIONS + SECTOR_MA_PERIOD + BREADTH_CHANGE_PERIOD - 1) :
    ]
    equity = {
        day: replace(
            sample,
            returns={
                code: sample.returns[code] for code in listings.keys() & sample.returns.keys()
            },
            amounts_cny={
                code: sample.amounts_cny[code]
                for code in listings.keys() & sample.amounts_cny.keys()
            }
            if sample.amounts_cny is not None
            else None,
        )
        for day, sample in read_cached_equity_sessions(source, breadth_days).items()
    }
    active_members = {code: members for code, members in members_by_group.items() if members}
    breadth: dict[str, dict[date, dict[str, float | None]]] = {code: {} for code in active_members}
    latest = {}
    for i, day in enumerate(breadth_days, start=1):
        if day < comparison_days[0] or not active_members:
            continue
        metrics = sector_internals(
            breadth_days[max(0, i - SECTOR_MA_PERIOD - BREADTH_CHANGE_PERIOD) : i],
            equity,
            active_members,
            active_members,
        )
        for code, item in metrics.items():
            breadth[code][day] = {
                "advance": item.advance_ratio,
                "aboveMa20": item.above_ma20,
                "breadthChange5": item.above_ma20_change_5,
                "amount": item.amount_cny,
            }
        if day == target:
            latest = metrics

    active_names = {code: names[code] for code in active_members}
    group = project_sector_group(
        days, active_names, market, returns, closes, observed, latest, {}, _TOP, len(active_names)
    )
    empty = _blank("empty", tuple(spec for spec in groups if spec[0] not in active_members))
    group.rows.extend(empty.group.rows)
    complete = not missing and all(
        day == target for code, day in observed.items() if code in active_members
    )
    return StockGroupStructureRead(
        status="ok" if complete and (target in equity or not active_members) else "incomplete",
        trade_date=target,
        group=group,
        breadth_history=breadth,
        reference_returns={period: cumulative_return(days, market, period) for period in PERIODS},
        rank_dates=list(days[-PERSISTENCE_PERIOD:]),
        comparison_dates=list(comparison_days),
    )


def _blank(status: StockGroupStatus, groups: tuple[StockGroupSpec, ...]) -> StockGroupStructureRead:
    from app.schemas.market_structure import SectorPersistenceRead, SectorStructureRead

    return StockGroupStructureRead(
        status=status,
        group=SectorGroupRead(
            top_k=_TOP,
            expected=0,
            rows=[
                SectorStructureRead(
                    symbol=code,
                    name=name,
                    trade_date=None,
                    strengths={},
                    internals=None,
                    persistence=SectorPersistenceRead(ranks=(), ratio=None),
                )
                for code, name, _ in groups
            ],
        ),
    )


def read_stock_group_structure(groups: tuple[StockGroupSpec, ...]) -> StockGroupStructureRead:
    if not any(members for _, _, members in groups):
        return _blank("empty", groups)
    source = enabled_tushare_source()
    if source is None:
        return _blank("unconfigured", groups)
    end = market_data_cutoff()
    key = f"wealth-os:stock-group-structure:v1:{stable_hash((source.key, end, groups))}"
    try:
        if (cached := _read_cache(key, _SCHEMA)) is not None:
            return cached
        with refresh_lock(key, timeout=120, wait=8) as acquired:
            if (cached := _read_cache(key, _SCHEMA)) is not None:
                return cached
            if not acquired:
                return _blank("unavailable", groups)
            result = _load(source, end, groups)
            _write_cache(key, _SCHEMA.dump_json(result), 300 if result.status == "ok" else 60)
            return result
    except (RedisError, TushareProviderError, TypeError, ValueError, KeyError):
        return _blank("unavailable", groups)
