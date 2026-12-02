"""按受管成分快照构建板块等权指数，复用全市场交易日截面。"""

from dataclasses import replace
from datetime import date
from typing import TYPE_CHECKING, Literal

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from wealth_quant.providers.tushare import TushareProviderError
from wealth_quant.providers.tushare.market_monitor import EqualWeightSample, chain_equal_weight
from wealth_quant.providers.tushare.stock_group import STOCK_GROUP_BASE

from app.core.canonical import stable_hash
from app.core.time import now_china
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_breadth import (
    market_data_cutoff,
    read_equal_history,
)
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_industry_directory import (
    read_industry_directory,
    stock_industry,
)
from app.infrastructure.wealth_quant.market_instrument_search import (
    listing_board_index,
    listing_board_members,
)
from app.infrastructure.wealth_quant.market_monitor import (
    market_instrument_detail,
    read_cached_equity_sessions,
)
from app.infrastructure.wealth_quant.market_theme_indices import read_theme_index_catalog
from app.infrastructure.wealth_quant.stock_listing import stock_listing_board
from app.schemas.instrument_market_details import (
    BoardConstituentsRead,
    InstrumentMarketConstituentRead,
)
from app.schemas.market_stock_group import (
    BoardIndexWeighting,
    StockGroupMarketRead,
    StockGroupPointRead,
)
from app.schemas.market_structure import BoardIndexRead
from app.schemas.stock_listing import StockListingBoard

if TYPE_CHECKING:
    from wealth_quant.providers.tushare.market_monitor import EquityMarketSession

CalculatedBoardKind = Literal["listing", "industry"]
SectorBoardKind = Literal["industry", "theme"]
_SCHEMA = TypeAdapter(StockGroupMarketRead)


def sector_board_index(
    symbol: str,
    name: str,
    *,
    published: bool,
    defines_membership: bool = False,
) -> BoardIndexRead:
    if published:
        return BoardIndexRead(
            kind="published",
            symbol=symbol,
            name=name if "指数" in name else f"{name}指数",
            relationship="defines_membership" if defines_membership else "measures_board",
        )
    return BoardIndexRead(
        kind="calculated", symbol=f"BOARD-INDUSTRY-{symbol}", name=f"{name}自编指数"
    )


def _industry_board(
    source: ManagedTushareSource,
    symbol: str,
) -> BoardConstituentsRead:
    directory = read_industry_directory(source)
    child = directory.level_two.get(symbol)
    name = child.name if child else directory.level_one.get(symbol)
    if not name:
        status = (
            directory.status
            if directory.status in {"unconfigured", "permission"}
            else ("empty" if directory.status == "ok" else "unavailable")
        )
        return BoardConstituentsRead(status=status)
    members = [
        InstrumentMarketConstituentRead(
            symbol=code,
            name=row.name,
            weight=None,
            listing_board=stock_listing_board(code),
            industry=stock_industry(directory, code),
        )
        for code, row in sorted(directory.stocks.items())
        if (row.level_two if child else row.level_one) == symbol
    ]
    return BoardConstituentsRead(
        status="ok" if members else "empty",
        observation_date=directory.as_of,
        constituents=members,
        constituent_count=len(members),
        constituent_basis="industry_membership",
        board_index=sector_board_index(
            symbol, name, published=child is None or child.index_published
        ),
    )


def read_sector_board(kind: SectorBoardKind, symbol: str) -> BoardConstituentsRead:
    source = enabled_tushare_source()
    if source is None:
        return BoardConstituentsRead(status="unconfigured")
    if kind == "industry":
        return _industry_board(source, symbol)
    names, complete = read_theme_index_catalog(source, now_china().date())
    if symbol not in names:
        return BoardConstituentsRead(status="empty" if complete else "unavailable")
    detail = market_instrument_detail(symbol, "index", "reports")
    return BoardConstituentsRead(
        status=detail.status,
        source=detail.source,
        observation_date=detail.observation_date,
        constituent_count=detail.constituent_count,
        constituents=[member.model_copy(update={"weight": None}) for member in detail.constituents],
        board_index=sector_board_index(
            symbol, names[symbol], published=True, defines_membership=True
        ),
    )


def project_board_index(
    days: tuple[date, ...],
    sessions: dict[date, "EquityMarketSession"],
    members: frozenset[str],
    membership_date: date,
    weighting: BoardIndexWeighting,
) -> StockGroupMarketRead:
    weighted_samples = _price_weighted_samples(sessions, members) if weighting == "price" else {}
    samples = []
    base_date = None
    for previous, day in reversed(tuple(zip(days, days[1:], strict=False))):
        session = sessions.get(day)
        returns = (
            {symbol: session.returns[symbol] for symbol in members.intersection(session.returns)}
            if weighting == "equal" and session is not None
            else {}
        )
        sample = weighted_samples.get(day)
        if session is not None and returns:
            sample = replace(session, returns=returns, suspended=0).equal_weight()
        if sample is None:
            if samples:
                break
            continue
        base_date = previous
        samples.append(sample)

    # 历史点位只覆盖最新连续样本，缺失交易日之后重新从基点起算。
    points = chain_equal_weight(reversed(samples))
    return StockGroupMarketRead(
        status="ok"
        if len(points) == len(days) - 1 and points
        else "incomplete"
        if points
        else "unavailable",
        trade_date=points[-1].trade_date if points else None,
        base_date=base_date,
        base_level=STOCK_GROUP_BASE if points else None,
        membership_date=membership_date,
        member_count=len(members),
        weighting=weighting,
        valid_members=points[-1].constituents if points else 0,
        rows=[StockGroupPointRead.model_validate(point) for point in points],
    )


def _price_weighted_samples(
    sessions: dict[date, "EquityMarketSession"],
    members: frozenset[str],
) -> dict[date, EqualWeightSample]:
    import pandas as pd
    from wealth_quant.features.computation.market_proxy import available_weight_market_proxy

    rows = []
    for day, session in sessions.items():
        closes = session.closes or {}
        for symbol in members:
            close, ret = closes.get(symbol), session.returns.get(symbol)
            # 还原同一行情行里的除权参考昨收，作为开盘前已确定的价格权重。
            weight = (
                close / (1 + ret) if close is not None and ret is not None and ret > -1 else None
            )
            rows.append((day, symbol, weight, ret))
    if not rows:
        return {}
    frame = pd.DataFrame.from_records(
        rows, columns=["date", "symbol", "previous_weight", "return_1d"]
    )
    proxy = available_weight_market_proxy(frame)
    return {
        day: EqualWeightSample(day, row.market_return, int(row.valid_members), 0)
        for day, row in zip(proxy.index, proxy.itertuples(index=False), strict=True)
        if row.valid_members > 0
    }


def read_calculated_board_index(
    kind: CalculatedBoardKind,
    symbol: str,
    as_of: date | None,
    weighting: BoardIndexWeighting,
) -> StockGroupMarketRead:
    source = enabled_tushare_source()
    if source is None:
        return StockGroupMarketRead(status="unconfigured")
    try:
        if kind == "listing":
            board = StockListingBoard(symbol)
            if listing_board_index(board).kind == "published":
                return StockGroupMarketRead(status="empty", weighting=weighting)
            snapshot = listing_board_members(source, board)
            if snapshot is None:
                return StockGroupMarketRead(status="unavailable")
            membership_date = snapshot.day
            members = frozenset(row.symbol for row in snapshot.value)
        else:
            directory = read_industry_directory(source)
            child = directory.level_two.get(symbol)
            if directory.status != "ok" or directory.as_of is None:
                return StockGroupMarketRead(status="unavailable")
            if child is None or child.index_published:
                return StockGroupMarketRead(status="empty")
            membership_date = directory.as_of
            members = frozenset(
                code for code, row in directory.stocks.items() if row.level_two == symbol
            )
        return read_board_snapshot_index(source, members, membership_date, as_of, weighting)
    except (RedisError, TushareProviderError, ValueError, TypeError, KeyError):
        return StockGroupMarketRead(status="unavailable", weighting=weighting)


def read_board_snapshot_index(
    source: ManagedTushareSource,
    members: frozenset[str],
    membership_date: date,
    as_of: date | None,
    weighting: BoardIndexWeighting,
) -> StockGroupMarketRead:
    try:
        if not members:
            return StockGroupMarketRead(
                status="empty", membership_date=membership_date, member_count=0
            )
        history = read_equal_history(source.key)
        if history is None:
            return StockGroupMarketRead(status="unavailable", membership_date=membership_date)
        end = min(as_of, market_data_cutoff()) if as_of else market_data_cutoff()
        days = tuple(day for day in history.dates if day <= end)
        key = f"wealth-os:board-index:v1:{
            stable_hash(
                (
                    source.key,
                    membership_date,
                    sorted(members),
                    days,
                    weighting,
                    tuple(
                        sample.trade_date for sample in history.samples if sample.trade_date <= end
                    ),
                )
            )
        }"
        cached = _read_cache(key, _SCHEMA)
        if cached is not None:
            return cached
        with refresh_lock(key) as acquired:
            cached = _read_cache(key, _SCHEMA)
            if cached is not None:
                return cached
            if not acquired:
                return StockGroupMarketRead(status="unavailable", membership_date=membership_date)
            result = project_board_index(
                days,
                read_cached_equity_sessions(source, days),
                members,
                membership_date,
                weighting,
            )
            _write_cache(key, result.model_dump_json(), 900 if result.status == "ok" else 60)
            return result
    except (RedisError, TushareProviderError, ValueError, TypeError, KeyError):
        return StockGroupMarketRead(status="unavailable", weighting=weighting)
