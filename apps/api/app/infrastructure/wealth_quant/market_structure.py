"""板块监测的行业、主题、风格快照与更新。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date, timedelta
from typing import TYPE_CHECKING

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from redis.lock import Lock

from app.infrastructure.wealth_quant.market_activity import _activity_dates
from app.infrastructure.wealth_quant.market_breadth import (
    market_data_cutoff,
    read_equal_history,
    read_market_breadth,
    refresh_market_breadth,
)
from app.infrastructure.wealth_quant.market_cache import _cache, _read_cache, _write_cache
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _enabled_source,
    _market_series,
    read_cached_equity_sessions,
)
from app.infrastructure.wealth_quant.sector_memberships import shenwan_catalog, shenwan_history
from app.schemas.market_structure import (
    MarketStructureRead,
    MarketStyleRead,
    SectorComparisonRead,
    SectorCoverageRead,
    SectorGroupRead,
    SectorInternalsRead,
    SectorPersistenceRead,
    SectorStrengthRead,
    SectorStructureRead,
    StyleWindowRead,
)

if TYPE_CHECKING:
    from wealth_quant.features.market_structure import SectorInternals

    from app.infrastructure.wealth_quant.market_monitor import _Source

_MARKET = "000985.CSI"
_EQUAL = "CN-A-EW"
_THEMES = {
    "H30184.CSI": "半导体",
    "930713.CSI": "人工智能",
    "931087.CSI": "科技龙头",
    "931151.CSI": "光伏产业",
    "930997.CSI": "新能源汽车",
}
_STYLE_NAMES = {
    "932000.CSI": "中证 2000",
    "000852.SH": "中证 1000",
    "000300.SH": "沪深 300",
    "000918.CSI": "300 成长",
    "000919.CSI": "300 价值",
    "931087.CSI": "科技龙头",
    "000922.CSI": "中证红利",
    _EQUAL: "全市场等权",
    _MARKET: "中证全指",
}
_STYLES = (
    ("small_large", "小盘相对大盘", "932000.CSI", "000300.SH"),
    ("mid_small_large", "中小盘相对大盘", "000852.SH", "000300.SH"),
    ("growth_value", "成长相对价值", "000918.CSI", "000919.CSI"),
    ("technology_dividend", "科技相对红利", "931087.CSI", "000922.CSI"),
    ("equal_weighted", "等权相对市值加权", _EQUAL, _MARKET),
)
_INDUSTRY_TOP, _THEME_TOP = 5, 2
_INDUSTRY_COUNT = 31
_SCHEMA = TypeAdapter(MarketStructureRead)


def _blank(status: str) -> MarketStructureRead:
    return MarketStructureRead.model_validate(
        {
            "status": status,
            "reference_returns": {},
            "rank_dates": [],
            "industries": {"top_k": _INDUSTRY_TOP, "rows": []},
            "themes": {"top_k": _THEME_TOP, "rows": []},
            "styles": [],
        }
    )


def read_market_structure() -> tuple[MarketStructureRead, bool]:
    source = _enabled_source()
    if source is None:
        return _blank("unconfigured"), False
    key = f"{_SERIES_CACHE}:structure:v3:{source.key}"
    result = _read_cache(key, _SCHEMA)
    previous = result or _read_cache(f"{_SERIES_CACHE}:structure:v2:{source.key}", _SCHEMA)
    try:
        fresh = _cache().exists(f"{key}:fresh:{market_data_cutoff()}")
        running = _cache().exists(f"{key}:fill")
    except RedisError:
        return previous or _blank("unavailable"), False
    if result is not None and fresh:
        return result, False
    return (previous or _blank("loading")).model_copy(update={"status": "loading"}), not running


def refresh_market_structure() -> None:
    from wealth_quant.providers.tushare import TushareProviderError

    source = _enabled_source()
    if source is None:
        return
    end = market_data_cutoff()
    key = f"{_SERIES_CACHE}:structure:v3:{source.key}"
    fresh_key = f"{key}:fresh:{end}"
    lock = Lock(_cache(), f"{key}:fill", timeout=180, blocking_timeout=0)
    acquired = False
    try:
        acquired = lock.acquire()
        if not acquired or _cache().exists(fresh_key):
            return
        result = _load_structure(source, end)
        if result.trade_date is None:
            previous = _read_cache(key, _SCHEMA) or _read_cache(
                f"{_SERIES_CACHE}:structure:v2:{source.key}", _SCHEMA
            )
            if previous is not None and previous.trade_date is not None:
                result = previous.model_copy(update={"status": "incomplete"})
        _write_cache(key, result.model_dump_json(), 345_600)
        if result.status != "loading":
            _write_cache(fresh_key, "1", 86_400 if result.status == "ok" else 120)
    except (RedisError, TushareProviderError, TypeError, ValueError, KeyError):
        previous = _read_cache(key, _SCHEMA) or _read_cache(
            f"{_SERIES_CACHE}:structure:v2:{source.key}", _SCHEMA
        )
        fallback = (
            previous.model_copy(update={"status": "incomplete"})
            if previous
            else _blank("unavailable")
        )
        _write_cache(key, fallback.model_dump_json(), 345_600)
        _write_cache(fresh_key, "1", 90)
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()


def _load_structure(source: _Source, end: date) -> MarketStructureRead:
    from wealth_quant.features.market_structure import (
        BREADTH_CHANGE_PERIOD,
        PERIODS,
        PERSISTENCE_PERIOD,
        ROTATION_HISTORY_SESSIONS,
        SECTOR_MA_PERIOD,
        cumulative_return,
        index_return_series,
        sector_internals,
        style_spreads,
    )
    from wealth_quant.providers.tushare import TushareProviderError

    calendar = _activity_dates(source, end)
    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = [code for code in _STYLE_NAMES if code != _EQUAL]
        index_rows = dict(
            zip(
                codes,
                pool.map(
                    lambda code: _market_series(
                        code, "index", end - timedelta(days=420), end, source
                    ),
                    codes,
                ),
                strict=True,
            )
        )
    reference = index_rows[_MARKET]
    if not reference.rows:
        return _blank("unavailable")
    target = reference.rows[-1].trade_date
    days = tuple(day for day in calendar if day <= target)[
        -(max(PERIODS) + ROTATION_HISTORY_SESSIONS) :
    ]
    if not days or days[-1] != target:
        return _blank("incomplete")
    industry_names: dict[str, str] = {}
    with suppress(TushareProviderError, TypeError, ValueError, KeyError):
        industry_names = shenwan_catalog(source, target)
    separate = list(
        dict.fromkeys([*industry_names, *[code for code in _THEMES if code not in index_rows]])
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        index_rows.update(
            zip(
                separate,
                pool.map(
                    lambda code: _market_series(code, "index", days[0], target, source),
                    separate,
                ),
                strict=True,
            )
        )

    closes = {
        code: {bar.trade_date: bar.close for bar in series.rows}
        for code, series in index_rows.items()
    }
    returns = {code: index_return_series(days, prices) for code, prices in closes.items()}
    recent = days[-(SECTOR_MA_PERIOD + BREADTH_CHANGE_PERIOD) :]
    sessions = read_cached_equity_sessions(source, recent)
    history = read_equal_history(source.key)
    needs_history = len(sessions) < len(recent) or (
        history is None
        or not set(days[-max(PERIODS) :]).issubset({item.trade_date for item in history.samples})
    )
    warming = False
    if needs_history:
        breadth, refresh = read_market_breadth()
        warming = refresh or breadth.status == "loading"
        if refresh:
            refresh_market_breadth()
            sessions = read_cached_equity_sessions(source, recent)
            history = read_equal_history(source.key)
    returns[_EQUAL] = (
        {item.trade_date: item.return_ratio for item in history.samples} if history else {}
    )

    industry_internals: dict[str, SectorInternals] = {}
    theme_internals: dict[str, SectorInternals] = {}
    theme_dates: dict[str, date] = {}
    if sessions.get(target) is not None and len(recent) > BREADTH_CHANGE_PERIOD:
        earlier = recent[-BREADTH_CHANGE_PERIOD - 1]
        if industry_names:
            with suppress(TushareProviderError, TypeError, ValueError, KeyError):
                current, prior = _industry_members(source, target, earlier, industry_names)
                industry_internals = sector_internals(recent, sessions, current, prior)
        current, prior, theme_dates = _theme_members(source, target, earlier)
        theme_internals = sector_internals(recent, sessions, current, prior)

    observed = {
        code: next(
            (bar.trade_date for bar in reversed(values.rows) if bar.trade_date <= target), None
        )
        for code, values in index_rows.items()
    }
    market = returns[_MARKET]

    styles = [
        MarketStyleRead(
            key=key,
            name=name,
            first_symbol=first,
            second_symbol=second,
            first_name=_STYLE_NAMES[first],
            second_name=_STYLE_NAMES[second],
            windows={
                period: StyleWindowRead.model_validate(value)
                for period, value in style_spreads(days, returns[first], returns[second]).items()
            },
        )
        for key, name, first, second in _STYLES
    ]
    industry = _sector_group(
        days,
        industry_names,
        market,
        returns,
        closes,
        observed,
        industry_internals,
        {},
        _INDUSTRY_TOP,
        _INDUSTRY_COUNT,
    )
    themes = _sector_group(
        days,
        _THEMES,
        market,
        returns,
        closes,
        observed,
        theme_internals,
        theme_dates,
        _THEME_TOP,
        len(_THEMES),
    )
    complete = (
        len(industry.rows) == _INDUSTRY_COUNT
        and all(
            row.trade_date == target and row.internals is not None and row.slope20 is not None
            for row in industry.rows
        )
        and all(row.trade_date == target and row.internals is not None for row in themes.rows)
        and all(window.spread is not None for row in styles for window in row.windows.values())
    )
    return MarketStructureRead(
        status="ok" if complete else "loading" if warming else "incomplete",
        trade_date=target,
        reference_returns={period: cumulative_return(days, market, period) for period in PERIODS},
        rank_dates=list(days[-PERSISTENCE_PERIOD:]),
        comparison_dates=list(days[-ROTATION_HISTORY_SESSIONS:]),
        industries=industry,
        themes=themes,
        styles=styles,
    )


def _industry_members(
    source: _Source,
    target: date,
    earlier: date,
    names: dict[str, str],
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    from wealth_quant.features.market_activity import industry_assignments

    history = shenwan_history(source, target, names)

    def group(day: date) -> dict[str, set[str]]:
        result: dict[str, set[str]] = {code: set() for code in names}
        for symbol, code in industry_assignments(day, history).items():
            result[code].add(symbol)
        return result

    return group(target), group(earlier)


def _theme_members(
    source: _Source,
    target: date,
    earlier: date,
) -> tuple[dict[str, set[str]], dict[str, set[str]], dict[str, date]]:
    def load(
        code: str,
    ) -> tuple[str, tuple[date, dict[str, float]] | None, tuple[date, dict[str, float]] | None]:
        current = theme_membership_snapshot(source, code, target)
        prior = (
            current
            if current and current[0] <= earlier
            else theme_membership_snapshot(source, code, earlier)
        )
        return code, current, prior

    current_members: dict[str, set[str]] = {}
    prior_members: dict[str, set[str]] = {}
    dates: dict[str, date] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for code, current, prior in pool.map(load, _THEMES):
            if current is not None:
                dates[code] = current[0]
                current_members[code] = set(current[1])
            if prior is not None:
                prior_members[code] = set(prior[1])
    return current_members, prior_members, dates


def theme_membership_snapshot(
    source: _Source, code: str, day: date
) -> tuple[date, dict[str, float]] | None:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.instrument_details import index_constituent_snapshot

    schema = TypeAdapter(tuple[date, dict[str, float]])
    key = f"{_SERIES_CACHE}:structure:members:{source.key}:{code}:{day}"
    result = _read_cache(key, schema)
    if result is not None:
        return result
    with suppress(TushareProviderError, TypeError, ValueError, KeyError):
        result = index_constituent_snapshot(source.provider(), code, day)
        if result is not None:
            _write_cache(key, schema.dump_json(result), 86_400)
    return result


def theme_members_at(source: _Source, day: date) -> tuple[dict[str, set[str]], dict[str, date]]:
    """复用行情工作区的主题指数名单及当时可用成分快照。"""
    members, _, dates = _theme_members(source, day, day)
    return members, dates


def _sector_group(
    days: tuple[date, ...],
    names: dict[str, str],
    market: dict[date, float],
    returns: dict[str, dict[date, float]],
    closes: dict[str, dict[date, float]],
    observed: dict[str, date | None],
    internals: dict[str, SectorInternals],
    membership_dates: dict[str, date],
    top_k: int,
    expected: int,
) -> SectorGroupRead:
    from wealth_quant.features.market_environment import sector_slope20
    from wealth_quant.features.market_structure import (
        sector_persistence,
        sector_rotation_comparison,
        sector_strength,
    )

    cohort = {symbol: returns[symbol] for symbol in names}
    if not cohort:
        return SectorGroupRead(top_k=top_k, rows=[], expected=expected)
    persistence = sector_persistence(days, cohort, top_k)
    comparison = sector_rotation_comparison(days, cohort, market, expected=expected, top_k=top_k)
    rows = []
    for symbol, name in names.items():
        internals_value = internals.get(symbol)
        weakening = (
            returns[symbol].get(days[-1], 0) > 0
            and internals_value is not None
            and internals_value.above_ma20_change_5 is not None
            and internals_value.above_ma20_change_5 < 0
        )
        rows.append(
            SectorStructureRead(
                symbol=symbol,
                name=name,
                trade_date=observed[symbol],
                strengths={
                    key: SectorStrengthRead.model_validate(value)
                    for key, value in sector_strength(days, returns[symbol], market).items()
                },
                persistence=SectorPersistenceRead.model_validate(persistence[symbol]),
                internals=SectorInternalsRead.model_validate(internals_value)
                if internals_value
                else None,
                membership_date=membership_dates.get(symbol),
                breadth_weakening=weakening,
                slope20=sector_slope20(days, closes[symbol]),
                comparison=SectorComparisonRead.model_validate(comparison.series[symbol]),
            )
        )
    return SectorGroupRead(
        top_k=top_k,
        rows=rows,
        expected=expected,
        coverage={
            period: SectorCoverageRead.model_validate(value)
            for period, value in comparison.coverage.items()
        },
        top_k_retention5=comparison.top_k_retention5,
    )
