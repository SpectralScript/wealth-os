"""通过受管 TuShare 目录逐批更新主题指数行情和成分。"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date, datetime, timedelta

from pydantic import BaseModel, TypeAdapter
from wealth_quant.providers.tushare import TushareProviderError
from wealth_quant.providers.tushare.instrument_details import index_constituent_snapshot
from wealth_quant.providers.tushare.instrument_search import (
    INDEX_SEARCH_MARKETS,
    THEME_INDEX_CATEGORY,
)

from app.core.time import now_china
from app.infrastructure.managed_tushare import ManagedTushareSource as _Source
from app.infrastructure.managed_tushare import enabled_tushare_source as _enabled_source
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, read_cache_batch
from app.infrastructure.wealth_quant.market_directory_cache import market_directory_day
from app.infrastructure.wealth_quant.market_instrument_search import read_index_directory
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _market_series,
)

THEME_REFRESH_INTERVAL = 20
_THEME_REFRESH_BATCH = 8
_OBSERVATION_TTL = 172_800
_MEMBER_SCHEMA = TypeAdapter(tuple[date, dict[str, float]])


class ThemeIndexObservation(BaseModel):
    closes: dict[date, float]
    membership_date: date | None
    members: set[str]
    prior_members: set[str]
    retry_after: datetime | None = None


_OBSERVATION_SCHEMA = TypeAdapter(ThemeIndexObservation)


def read_theme_index_catalog(source: _Source, day: date) -> tuple[dict[str, str], bool]:
    """返回现行主题指数及各市场目录是否均已核对。"""
    names: dict[str, str] = {}
    complete = True
    version = market_directory_day()
    for market in INDEX_SEARCH_MARKETS:
        directory = read_index_directory(source, market, day, category=THEME_INDEX_CATEGORY)
        if directory is None:
            complete = False
            continue
        complete &= directory.day == version
        for row in directory.value:
            names.setdefault(row.symbol, row.name)
    return names, complete


def is_theme_index(symbol: str, day: date) -> bool:
    source = _enabled_source()
    if source is None:
        return False
    names, _ = read_theme_index_catalog(source, day)
    return symbol in names


def theme_membership_snapshot(
    source: _Source, code: str, day: date
) -> tuple[date, dict[str, float]] | None:
    key = f"{_SERIES_CACHE}:structure:members:{source.key}:{code}:{day}"
    result = _read_cache(key, _MEMBER_SCHEMA)
    if result is not None:
        return result
    with suppress(TushareProviderError, TypeError, ValueError, KeyError):
        result = index_constituent_snapshot(source.provider(), code, day)
        if result is not None:
            _write_cache(key, _MEMBER_SCHEMA.dump_json(result), 86_400)
    return result


def _observation_keys(source: _Source, day: date, codes: tuple[str, ...]) -> dict[str, str]:
    return {
        code: f"{_SERIES_CACHE}:theme-observation:v1:{source.key}:{day}:{code}" for code in codes
    }


def read_theme_observations(
    source: _Source, day: date, codes: tuple[str, ...]
) -> dict[str, ThemeIndexObservation]:
    keys = _observation_keys(source, day, codes)
    cached = read_cache_batch(list(keys.values()), _OBSERVATION_SCHEMA)
    return {code: cached[key] for code, key in keys.items() if key in cached}


def refresh_theme_observations(
    source: _Source,
    codes: tuple[str, ...],
    start: date,
    target: date,
    earlier: date,
) -> tuple[dict[str, ThemeIndexObservation], bool]:
    observations = read_theme_observations(source, target, codes)
    now = now_china()
    # 先覆盖尚未读取的指数，避免少数缺行情或成分的指数阻塞全量目录。
    pending = [code for code in codes if code not in observations]
    retry = [
        code
        for code, observation in observations.items()
        if observation.retry_after is not None and observation.retry_after <= now
    ]
    batch = (pending + retry)[:_THEME_REFRESH_BATCH]
    keys = _observation_keys(source, target, tuple(batch))

    def load(code: str) -> ThemeIndexObservation:
        series = _market_series(code, "index", start, target, source)
        current = theme_membership_snapshot(source, code, target)
        prior = current if current and current[0] <= earlier else None
        if current and prior is None:
            prior = theme_membership_snapshot(source, code, earlier)
        closes = {bar.trade_date: bar.close for bar in series.rows}
        previous = observations.get(code)
        # 重试遇到临时缺口时，继续使用当前观测日已验证的数据。
        if previous is not None:
            closes = previous.closes | closes
        membership_date, members = current or (
            (previous.membership_date, previous.members) if previous else (None, set())
        )
        prior_members = set(prior[1]) if prior else set()
        if not prior_members and previous and previous.membership_date == membership_date:
            prior_members = previous.prior_members
        return ThemeIndexObservation(
            closes=closes,
            membership_date=membership_date,
            members=set(members),
            prior_members=prior_members,
            retry_after=now
            + (timedelta(minutes=90) if target not in closes else timedelta(hours=6))
            if target not in closes or not members or not prior_members
            else None,
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        for code, observation in zip(batch, pool.map(load, batch), strict=True):
            _write_cache(keys[code], _OBSERVATION_SCHEMA.dump_json(observation), _OBSERVATION_TTL)
            observations[code] = observation
    return observations, len(pending) > len(batch)
