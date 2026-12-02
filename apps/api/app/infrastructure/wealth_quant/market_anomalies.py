"""用受管日线和限价生成盘后异动快照，页面只读取计算结果。"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, TypeAdapter
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from wealth_quant.data.market.equity_session import EquityMarketSession
from wealth_quant.features.index_anomalies import (
    INDEX_MIN_CLOSES,
    IndexBreadth,
    measure_index_breadth,
    scan_index_anomalies,
)
from wealth_quant.features.market_anomalies import (
    AMOUNT_WINDOW,
    BASELINE_RULE,
    LIMIT_LOOKBACK,
    MIN_PRICE_CLOSES,
    PRICE_CLOSES,
    RULE_VERSION,
    RULES,
    VOLATILITY_CLOSES,
    AnomalyBar,
    AnomalyCode,
    PriceAnomaly,
    first_limit_anomaly,
    limit_streak_anomaly,
    scan_equity_anomalies,
)
from wealth_quant.features.market_sentiment import SentimentSession
from wealth_quant.providers.tushare import TushareProviderError
from wealth_quant.providers.tushare.instrument_details import stock_session_quotes
from wealth_quant.providers.tushare.market_monitor import EquityListing, chain_equal_weight

from app.core.time import now_china
from app.db.session import SessionLocal
from app.domain.financial_objects import (
    has_only_beijing_stocks,
    is_beijing_exchange_index,
    is_sh_sz_a_stock,
)
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_board_index import project_board_index
from app.infrastructure.wealth_quant.market_board_scope import beijing_only_boards
from app.infrastructure.wealth_quant.market_breadth import read_equal_history
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_equity_snapshot import _read_dataset
from app.infrastructure.wealth_quant.market_industry_directory import (
    directory_members,
    read_industry_directory,
)
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    BROAD_BENCHMARKS,
    _market_series,
    _wind_series,
    read_cached_equity_sessions,
    read_equity_session,
    read_market_calendar,
    read_market_listings,
)
from app.infrastructure.wealth_quant.market_sentiment import (
    read_cached_sentiment_sessions,
    read_or_load_sentiment_session,
)
from app.infrastructure.wealth_quant.market_theme_indices import (
    read_theme_index_catalog,
    read_theme_observations,
)
from app.infrastructure.wealth_quant.sector_memberships import (
    read_shenwan_level_two,
    shenwan_catalog,
)
from app.models.watchlist import Watchlist
from app.schemas.market_anomalies import (
    AnomalyScope,
    AnomalyScopeFilter,
    MarketAnomaliesRead,
    MarketAnomalyCoverage,
    MarketAnomalyRead,
    MarketAnomalyRuleRead,
)
from app.services.watchlist import list_watchlists, watchlist_stock_symbol

_BATCH = 36
_HISTORY_BATCH = 8
_RETAIN_SECONDS = 90 * 86_400
_ERRORS = (TushareProviderError, RedisError, KeyError, TypeError, ValueError)
_RULES = [
    MarketAnomalyRuleRead(
        **(asdict(rule) | {"description": rule.description.replace("全市场等权", "沪深 A 股等权")})
        if rule.profiles == ("stock",)
        else asdict(rule)
    )
    for rule in RULES
]
_BASELINE = BASELINE_RULE.replace("其他有效 A 股", "其他有效沪深 A 股").replace(
    "且全市场等权日收益", "且沪深 A 股等权日收益"
)
_RULE_ORDER = {rule.code: index for index, rule in enumerate(RULES)}


class _Target(BaseModel):
    symbol: str
    name: str
    scope: AnomalyScope
    target: Literal["stock", "index", "equal-weight", "industry", "theme", "stock-group"]
    calculated: bool = False


class _Scan(BaseModel):
    trade_date: date
    updated_at: datetime
    sh_sz_stocks: bool = False
    catalog: dict[str, _Target] = Field(default_factory=dict)
    catalog_complete: bool = False
    boards: dict[str, bool] = Field(default_factory=dict)
    board_attempts: dict[str, int] = Field(default_factory=dict)
    board_market_returns: dict[date, float] = Field(default_factory=dict)
    equity_attempts: dict[date, int] = Field(default_factory=dict)
    limit_attempts: dict[date, int] = Field(default_factory=dict)
    equity_done: bool = False
    stock_done: bool = False
    limits_done: bool = False
    custom_done: bool = False
    stock_eligible: int = 0
    stock_analyzed: int = 0
    stock_session_analyzed: int = 0
    stock_amount_analyzed: int = 0
    stock_volatility_analyzed: int = 0
    stock_rounding_analyzed: int = 0
    stock_quote_attempts: int = 0
    limit_days: int = 0
    limit_eligible: int = 0
    limit_analyzed: int = 0
    items: list[MarketAnomalyRead] = Field(default_factory=list)

    def with_sh_sz_stocks(self) -> _Scan:
        if self.sh_sz_stocks:
            return self
        # 保留已核验的板块进度，只清空旧个股口径的统计和重试状态。
        defaults = _Scan(trade_date=self.trade_date, updated_at=self.updated_at, sh_sz_stocks=True)
        fields = {
            key
            for key in _Scan.model_fields
            if key.startswith(("stock_", "limit_", "equity_")) or key == "sh_sz_stocks"
        }
        return self.model_copy(
            update=defaults.model_dump(include=fields)
            | {
                "items": [row for row in self.items if row.scope != "stock"],
            }
        )


class _Custom(BaseModel):
    coverage: MarketAnomalyCoverage
    items: list[MarketAnomalyRead]


_STATE = TypeAdapter(_Scan)
_CUSTOM = TypeAdapter(_Custom)
_DATES = TypeAdapter(list[date])


def _exclude_boards(state: _Scan, excluded: set[str]) -> None:
    for symbol in state.catalog.keys() & excluded:
        state.catalog.pop(symbol)
        state.boards.pop(symbol, None)
        state.board_attempts.pop(symbol, None)
    state.items = [
        row
        for row in state.items
        if row.scope == "stock"
        or (not is_beijing_exchange_index(row.symbol) and row.symbol not in excluded)
    ]


def _key(source: ManagedTushareSource) -> str:
    return f"{_SERIES_CACHE}:anomalies:v{RULE_VERSION}:{source.key}"


def _state_key(source: ManagedTushareSource, day: date) -> str:
    return f"{_key(source)}:{day}"


def _event_rows(target: _Target, events: tuple[PriceAnomaly, ...]) -> list[MarketAnomalyRead]:
    return [
        MarketAnomalyRead(
            symbol=target.symbol,
            name=target.name,
            scope=target.scope,
            target=target.target,
            **asdict(event),
        )
        for event in events
    ]


def _append(state: _Scan, rows: list[MarketAnomalyRead]) -> None:
    # 任务重试只更新该标的和事件，不累积重复行。
    known = {(row.scope, row.symbol, row.code): row for row in state.items}
    known.update({(row.scope, row.symbol, row.code): row for row in rows})
    state.items = list(known.values())


def _coverage(state: _Scan) -> dict[AnomalyScope, MarketAnomalyCoverage]:
    result: dict[AnomalyScope, MarketAnomalyCoverage] = {
        "market": MarketAnomalyCoverage(),
        "industry": MarketAnomalyCoverage(),
        "theme": MarketAnomalyCoverage(),
    }
    for code, target in state.catalog.items():
        group = result[target.scope]
        group.eligible += 1
        group.analyzed += state.boards.get(code, False)
        group.pending += code not in state.boards
    return {
        **result,
        "stock": MarketAnomalyCoverage(
            eligible=state.stock_eligible,
            analyzed=state.stock_analyzed,
            pending=0 if state.stock_done else max(0, state.stock_eligible - state.stock_analyzed),
        ),
    }


def read_market_anomalies(
    day: date | None,
    scope: AnomalyScopeFilter | None,
    code: AnomalyCode | None,
    keyword: str | None,
    offset: int,
    limit: int,
    user_id: str,
) -> MarketAnomaliesRead:
    source = enabled_tushare_source()
    if source is None:
        return MarketAnomaliesRead(status="unconfigured", rules=_RULES, baseline_rule=_BASELINE)
    dates = _read_cache(f"{_key(source)}:days", _DATES) or []
    target = day or (dates[0] if dates else None)
    state = _read_cache(_state_key(source, target), _STATE) if target else None
    if state is None:
        return MarketAnomaliesRead(
            status="unavailable" if day and day not in dates else "waiting",
            trade_date=target,
            trading_days=dates,
            rules=_RULES,
            baseline_rule=_BASELINE,
        )
    state = state.with_sh_sz_stocks()
    excluded = beijing_only_boards(source, state.trade_date)
    visible = state.model_copy(
        update={
            "catalog": {
                code: row
                for code, row in state.catalog.items()
                if code not in excluded and not is_beijing_exchange_index(code)
            },
        },
    )
    coverage = _coverage(visible)
    custom = _read_cache(f"{_state_key(source, state.trade_date)}:user:{user_id}", _CUSTOM)
    if custom is not None and custom.items:
        with SessionLocal() as db:
            excluded |= {
                group.id
                for group in list_watchlists(db, user_id)
                if not group.is_default
                and has_only_beijing_stocks(
                    stock_code for item in group.items
                    if (stock_code := watchlist_stock_symbol(item))
                )
            }
    if custom is not None and all(row.symbol not in excluded for row in custom.items):
        coverage["custom"] = custom.coverage
    running = (
        not state.stock_done
        or not state.limits_done
        or not state.custom_done
        or not state.catalog_complete
        or any(group.pending for group in coverage.values())
    )
    # 未处理完的历史快照保留截至当时的结果与覆盖。
    partial = (
        running
        or state.limit_days < LIMIT_LOOKBACK + 1
        or state.limit_analyzed < state.limit_eligible
        or any(group.analyzed < group.eligible for group in coverage.values())
    )
    query = (keyword or "").strip().upper()
    events = [*state.items, *(custom.items if custom else ())]
    filtered = [
        row
        for row in events
        if (scope is None or row.scope == scope or (scope == "index" and row.scope != "stock"))
        and (
            row.scope == "stock"
            or (not is_beijing_exchange_index(row.symbol) and row.symbol not in excluded)
        )
        and (row.scope != "stock" or is_sh_sz_a_stock(row.symbol))
        and (code is None or row.code == code)
        and (not query or query in row.symbol.upper() or query in row.name.upper())
    ]
    filtered.sort(
        key=lambda row: (
            _RULE_ORDER[row.code],
            row.market_breadth is not None and row.market_residual is None,
            -(row.volatility_multiple or 0),
            -abs(row.move or 0),
            row.symbol,
        )
    )
    now = now_china()
    current_target = state.trade_date == now.date() and now.hour >= 17
    return MarketAnomaliesRead(
        status="running" if running and current_target else "partial" if partial else "ready",
        trade_date=state.trade_date,
        trading_days=dates,
        updated_at=state.updated_at,
        coverage=coverage,
        limit_days=state.limit_days,
        limit_eligible=state.limit_eligible,
        limit_analyzed=state.limit_analyzed,
        stock_session_analyzed=state.stock_session_analyzed,
        stock_amount_analyzed=state.stock_amount_analyzed,
        stock_volatility_analyzed=state.stock_volatility_analyzed,
        stock_rounding_analyzed=state.stock_rounding_analyzed,
        board_benchmark_days=len(state.board_market_returns),
        catalog_complete=state.catalog_complete,
        items=filtered[offset : offset + limit],
        total=len(filtered),
        rules=_RULES,
        baseline_rule=_BASELINE,
    )


def _fetch_days[T](
    days: tuple[date, ...],
    cached: dict[date, T],
    attempts: dict[date, int],
    load: Callable[[date], T],
) -> bool:
    def can_retry(day: date) -> bool:
        return day not in cached and attempts.get(day, 0) < (12 if day == days[-1] else 3)

    remaining = [day for day in reversed(days) if can_retry(day)]

    def fetch(day: date) -> T | None:
        with suppress(*_ERRORS):
            return load(day)
        return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        batch = remaining[:_HISTORY_BATCH]
        for day, item in zip(batch, pool.map(fetch, batch), strict=True):
            if item is None:
                attempts[day] = attempts.get(day, 0) + 1
            else:
                cached[day] = item
    return not any(map(can_retry, days))


def _stock_rows(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    listings: tuple[EquityListing, ...],
    equity: dict[date, EquityMarketSession],
) -> None:
    day = state.trade_date
    namespace = f"{_SERIES_CACHE}:equal:{source.key}"
    if not state.equity_done:
        state.stock_eligible = sum(
            is_sh_sz_a_stock(row.symbol)
            and row.listed_on <= day
            and (row.delisted_on is None or day < row.delisted_on)
            for row in listings
        )
        state.equity_done = _fetch_days(
            days[1:],
            equity,
            state.equity_attempts,
            lambda stamp: read_equity_session(namespace, stamp, source.provider(), listings),
        )
    names = {row.symbol: row.name or row.symbol for row in listings}

    def target(symbol: str) -> _Target:
        return _Target(symbol=symbol, name=names.get(symbol, symbol), scope="stock", target="stock")

    if state.equity_done and not state.stock_done:
        _scan_stock_prices(state, source, days, equity, target)

    limit_days = days[-(LIMIT_LOOKBACK + 1) :]
    available_days = tuple(stamp for stamp in limit_days if stamp in equity)
    if not state.limits_done and available_days:
        limits = read_cached_sentiment_sessions(source, available_days)
        exhausted = _fetch_days(
            available_days,
            limits,
            state.limit_attempts,
            lambda stamp: read_or_load_sentiment_session(source, equity[stamp]),
        )
        state.limit_days = len(limits)
        state.limits_done = exhausted and (
            len(available_days) == len(limit_days) or state.equity_done
        )
        if current := limits.get(day):
            _limit_rows(state, limit_days, limits, current, target)
    elif state.equity_done and not available_days:
        state.limits_done = True


def _scan_stock_prices(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
    target: Callable[[str], _Target],
) -> None:
    if state.trade_date not in equity:
        state.stock_done = True
        return
    daily = _read_dataset(source, state.trade_date, "daily", stock_session_quotes)
    if daily.status in {"empty", "unavailable"} and state.stock_quote_attempts < 3:
        state.stock_quote_attempts += 1
        return
    fields = ("open", "high", "low", "close", "previous_close")
    bars = {
        symbol: AnomalyBar(*(row[field] for field in fields))
        for symbol, row in daily.rows.items()
        if is_sh_sz_a_stock(symbol) and all(field in row for field in fields)
    }
    amounts = [
        {
            symbol: value
            for symbol, value in (equity[day].amounts_cny or {}).items()
            if is_sh_sz_a_stock(symbol)
        }
        if day in equity
        else {}
        for day in days[-(AMOUNT_WINDOW + 2) :]
    ]
    returns = [
        {symbol: value for symbol, value in equity[day].returns.items() if is_sh_sz_a_stock(symbol)}
        if day in equity
        else {}
        for day in days[1:]
    ]
    events = scan_equity_anomalies(returns, bars=bars, amounts=amounts)

    state.stock_done = True
    included = set(returns[-1])
    for count, session in enumerate(reversed(returns), 2):
        included.intersection_update(session)
        if count == MIN_PRICE_CLOSES:
            state.stock_analyzed = len(included)
            state.stock_session_analyzed = len(included & bars.keys())
        if count == VOLATILITY_CLOSES:
            state.stock_volatility_analyzed = len(included)
        if count == PRICE_CLOSES:
            state.stock_rounding_analyzed = len(included)
    state.stock_amount_analyzed = sum(
        amounts[-1][symbol] > 0
        and sum(stamp.get(symbol, 0) > 0 for stamp in amounts[-(AMOUNT_WINDOW + 1) : -1]) >= 16
        for symbol in returns[-1].keys() & amounts[-1].keys()
    )
    _append(
        state,
        [row for symbol, found in events.items() for row in _event_rows(target(symbol), found)],
    )


def _limit_rows(
    state: _Scan,
    dates: tuple[date, ...],
    limits: dict[date, SentimentSession],
    current: SentimentSession,
    target: Callable[[str], _Target],
) -> None:
    quotes = {symbol: row for symbol, row in current.quotes.items() if is_sh_sz_a_stock(symbol)}
    state.limit_eligible = len(quotes) + sum(is_sh_sz_a_stock(symbol) for symbol in current.unknown)
    prior = [limits[day].quotes if day in limits else {} for day in dates[:-1]]
    state.limit_analyzed = sum(all(symbol in session for session in prior) for symbol in quotes)
    found = []
    for symbol, quote in quotes.items():
        for up, hit, attr in (
            (True, quote.sealed, "sealed"),
            (False, quote.limit_down, "limit_down"),
        ):
            if not hit:
                continue
            history = [
                getattr(session[symbol], attr) if symbol in session else None for session in prior
            ]
            event = first_limit_anomaly(hit, history, up=up, move=quote.close_return)
            if event is not None:
                found.extend(_event_rows(target(symbol), (event,)))
            if len(history) >= 3 and history[-3:] == [False, True, True]:
                moves = [prior_day[symbol].close_return for prior_day in prior[-2:]]
                streak = limit_streak_anomaly(
                    [*history[-3:], hit], [*moves, quote.close_return], up=up
                )
                if streak is not None:
                    found.extend(_event_rows(target(symbol), (streak,)))
    _append(state, found)


def _fill_catalog(source: ManagedTushareSource, state: _Scan) -> None:
    if state.catalog_complete:
        return
    targets = {
        row.symbol: _Target(symbol=row.symbol, name=row.name, scope="market", target="index")
        for row in BROAD_BENCHMARKS
    }
    targets["CN-A-EW"] = _Target(
        symbol="CN-A-EW",
        name="全市场等权指数",
        scope="market",
        target="equal-weight",
        calculated=True,
    )
    industries_complete = False
    with suppress(*_ERRORS):
        level_one = shenwan_catalog(source)
        level_two = read_shenwan_level_two(source)
        for symbol, name in level_one.items():
            targets[symbol] = _Target(symbol=symbol, name=name, scope="industry", target="industry")
        for child in level_two:
            targets[child.code] = _Target(
                symbol=child.code,
                name=child.name,
                scope="industry",
                target="industry",
                calculated=not child.index_published,
            )
        industries_complete = bool(level_one and level_two)
    themes, themes_complete = read_theme_index_catalog(source, state.trade_date)
    for symbol, name in themes.items():
        targets.setdefault(symbol, _Target(symbol=symbol, name=name, scope="theme", target="theme"))
    state.catalog = state.catalog | targets
    state.catalog_complete = industries_complete and themes_complete


def _published_board(
    source: ManagedTushareSource,
    target: _Target,
    days: tuple[date, ...],
    *,
    benchmark: tuple[float | None, ...] = (),
    breadth: IndexBreadth | None = None,
) -> tuple[bool, list[MarketAnomalyRead]]:
    series = (
        _wind_series(days[0], days[-1])
        if target.symbol == "881001.WI"
        else _market_series(target.symbol, "index", days[0], days[-1], source)
    )
    indexed = {bar.trade_date: bar for bar in series.rows}
    if days[-1] not in indexed:
        return False, []
    complete = all(day in indexed for day in days[-INDEX_MIN_CLOSES:])
    current = indexed[days[-1]]
    previous_close = current.previous_close
    bar = (
        AnomalyBar(current.open, current.high, current.low, current.close, previous_close)
        if previous_close is not None
        else None
    )
    return complete, _event_rows(
        target,
        scan_index_anomalies(
            [indexed[day].close if day in indexed else float("nan") for day in days],
            bar=bar,
            amounts=[indexed[day].amount if day in indexed else None for day in days],
            benchmark=benchmark,
            breadth=breadth,
        ),
    )


def _member_breadth(
    session: EquityMarketSession | None,
    members: set[str] | frozenset[str],
) -> IndexBreadth | None:
    if session is None:
        return None
    return measure_index_breadth(
        (session.returns[symbol] for symbol in members.intersection(session.returns)), len(members)
    )


def _calculated_board(
    target: _Target,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
    members: frozenset[str] | None,
    *,
    benchmark: tuple[float | None, ...] = (),
) -> tuple[bool, list[MarketAnomalyRead]]:
    if target.target == "equal-weight":
        if any(day not in equity for day in days[1:]):
            return False, []
        points = chain_equal_weight(equity[day].equal_weight() for day in days[1:])
        closes = [points[0].previous_close, *(row.close for row in points)]
        breadth = measure_index_breadth(equity[days[-1]].returns.values(), points[-1].constituents)
        benchmark = ()
    else:
        if not members:
            return False, []
        market = project_board_index(days, equity, members, days[-1], "equal")
        if market.status != "ok" or market.trade_date != days[-1] or market.base_level is None:
            return False, []
        closes = [market.base_level, *(row.close for row in market.rows)]
        breadth = _member_breadth(equity.get(days[-1]), members)
    return True, _event_rows(
        target,
        scan_index_anomalies(closes, benchmark=benchmark, breadth=breadth),
    )


def _board_rows(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
    benchmark: tuple[float | None, ...],
) -> None:
    _fill_catalog(source, state)
    excluded = beijing_only_boards(source, state.trade_date) | {
        code for code in state.catalog if is_beijing_exchange_index(code)
    }
    _exclude_boards(state, excluded)
    catalog = state.catalog
    reference_ready = state.equity_done or all(x is not None for x in benchmark)
    pending = [
        code
        for code, target in catalog.items()
        if reference_ready and code not in state.boards and not target.calculated
    ]
    directory = None
    if pending:
        pending.sort(key=lambda code: state.board_attempts.get(code, 0))

        batch = pending[:_BATCH]
        day = state.trade_date
        session = equity.get(day)
        if session is None and any(catalog[code].scope != "market" for code in batch):
            session = read_cached_equity_sessions(source, (day,)).get(day)
        published_members: dict[str, set[str]] = {}
        if session is not None and any(catalog[code].scope == "industry" for code in batch):
            directory = read_industry_directory(source, day)
            if directory.status == "ok" and directory.as_of == day:
                published_members.update(directory_members(directory, level=1))
                published_members.update(directory_members(directory, level=2))
        if session is not None:
            themes = tuple(code for code in batch if catalog[code].scope == "theme")
            if themes:
                for code, observation in read_theme_observations(source, day, themes).items():
                    stamp = observation.membership_date
                    if stamp is not None and day - timedelta(days=45) <= stamp <= day:
                        published_members[code] = observation.members

        def load(code: str) -> tuple[bool, list[MarketAnomalyRead]]:
            with suppress(*_ERRORS):
                return _published_board(
                    source,
                    catalog[code],
                    days,
                    benchmark=benchmark,
                    breadth=(
                        _member_breadth(session, published_members[code])
                        if code in published_members
                        else None
                    ),
                )
            return False, []

        rows = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            for code, (ready, found) in zip(batch, pool.map(load, batch), strict=True):
                attempts = state.board_attempts.get(code, 0) + 1
                if ready or attempts >= 2:
                    state.boards[code] = ready
                state.board_attempts[code] = attempts
                rows.extend(found)
        _append(state, rows)
    if not state.equity_done:
        return
    calculated = [
        target for code, target in catalog.items() if target.calculated and code not in state.boards
    ]
    if not calculated:
        return
    directory = directory or read_industry_directory(source, state.trade_date)
    for target in calculated:
        if target.target == "industry" and (
            directory.status != "ok" or directory.as_of != state.trade_date
        ):
            continue
        members = (
            frozenset(
                code for code, row in directory.stocks.items() if row.level_two == target.symbol
            )
            if target.target == "industry"
            else None
        )
        ready, found = _calculated_board(target, days, equity, members, benchmark=benchmark)
        state.boards[target.symbol] = ready
        _append(state, found)


def _custom_rows(
    source: ManagedTushareSource,
    day: date,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
    benchmark: tuple[float | None, ...],
) -> None:
    with SessionLocal() as db:
        groups = db.scalars(
            select(Watchlist)
            .where(Watchlist.strategy_code.is_(None))
            .options(selectinload(Watchlist.items))
        ).all()
        work = [
            (
                group.user_id,
                group.id,
                group.name,
                frozenset(
                    symbol for item in group.items if (symbol := watchlist_stock_symbol(item))
                ),
            )
            for group in groups
            if not group.is_default
        ]

    by_owner: dict[str, _Custom] = {}
    for user_id, symbol, name, members in work:
        if has_only_beijing_stocks(members):
            continue
        account = by_owner.setdefault(user_id, _Custom(coverage=MarketAnomalyCoverage(), items=[]))
        target = _Target(symbol=symbol, name=name, scope="custom", target="stock-group")
        ready, rows = _calculated_board(target, days, equity, members, benchmark=benchmark)
        account.coverage.eligible += 1
        account.coverage.analyzed += ready
        account.items.extend(rows)
    for user_id, account in by_owner.items():
        _write_cache(
            f"{_state_key(source, day)}:user:{user_id}", _CUSTOM.dump_json(account), _RETAIN_SECONDS
        )


def refresh_market_anomalies() -> None:
    now = now_china()
    source = enabled_tushare_source()
    if source is None or now.hour < 17:
        return
    with suppress(*_ERRORS):
        calendar = read_market_calendar(source, now.date() - timedelta(days=215), now.date())
        if not calendar or calendar[-1] != now.date() or len(calendar) < PRICE_CLOSES:
            return
        _refresh_session(source, now, calendar[-PRICE_CLOSES:])
        _refresh_stock_history(source, now, calendar)


def _refresh_stock_history(
    source: ManagedTushareSource,
    now: datetime,
    calendar: tuple[date, ...],
) -> None:
    key = f"{_key(source)}:sh-sz-history"
    checked = _read_cache(key, _DATES) or []
    saved = _read_cache(f"{_key(source)}:days", _DATES) or []
    done, saved_days = set(checked), set(saved)
    for index in range(len(calendar) - 2, PRICE_CLOSES - 2, -1):
        day = calendar[index]
        if day not in saved_days or day in done:
            continue
        if _refresh_session(
            source,
            now,
            calendar[index - PRICE_CLOSES + 1 : index + 1],
            stocks_only=True,
        ):
            _write_cache(
                key, _DATES.dump_json(sorted((done | {day}) & saved_days)), _RETAIN_SECONDS
            )
        break


def _index_reference_returns(
    source: ManagedTushareSource,
    state: _Scan,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
) -> tuple[float | None, ...]:
    if not state.board_market_returns:
        history = read_equal_history(source.key)
        if history is not None:
            requested = set(days[1:])
            state.board_market_returns.update(
                (sample.trade_date, sample.return_ratio)
                for sample in history.samples
                if sample.trade_date in requested
            )
    for day in days[1:]:
        if (
            day not in state.board_market_returns
            and (session := equity.get(day))
            and session.returns
        ):
            state.board_market_returns[day] = session.equal_weight().return_ratio
    return tuple(state.board_market_returns.get(day) for day in days[1:])


def _refresh_session(
    source: ManagedTushareSource,
    now: datetime,
    days: tuple[date, ...],
    *,
    stocks_only: bool = False,
) -> bool:
    day = days[-1]
    key = _state_key(source, day)
    with refresh_lock(key, timeout=600, wait=0, allow_uncached=False) as acquired:
        if not acquired:
            return False
        saved = _read_cache(key, _STATE)
        if stocks_only and saved is None:
            return True
        state = (saved or _Scan(trade_date=day, updated_at=now)).with_sh_sz_stocks()
        if (
            state.stock_done
            and state.limits_done
            and (
                stocks_only
                or (
                    state.catalog_complete
                    and state.custom_done
                    and len(state.boards) == len(state.catalog)
                )
            )
        ):
            return True
        dates_key = f"{_key(source)}:days"
        recent = _read_cache(dates_key, _DATES) or []
        if day not in recent:
            _write_cache(key, _STATE.dump_json(state), _RETAIN_SECONDS)
            _write_cache(
                dates_key,
                _DATES.dump_json(sorted(set(recent) | {day}, reverse=True)[:45]),
                _RETAIN_SECONDS,
            )
        needs_equity = (
            not state.stock_done
            or not state.limits_done
            or not state.custom_done
            or any(
                target.calculated and code not in state.boards
                for code, target in state.catalog.items()
            )
        )
        equity = read_cached_equity_sessions(source, days[1:]) if needs_equity else {}
        if not state.stock_done or not state.limits_done:
            with suppress(*_ERRORS):
                _stock_rows(state, source, days, read_market_listings(source), equity)
        if not stocks_only:
            benchmark = _index_reference_returns(source, state, days, equity)
            with suppress(*_ERRORS):
                _board_rows(state, source, days, equity, benchmark)
            if state.equity_done and not state.custom_done:
                _custom_rows(source, day, days, equity, benchmark)
                state.custom_done = True
        state.updated_at = now_china()
        _write_cache(key, _STATE.dump_json(state), _RETAIN_SECONDS)
        return state.stock_done and state.limits_done
