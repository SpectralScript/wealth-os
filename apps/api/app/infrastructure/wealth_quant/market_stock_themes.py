"""从已核验的主题指数成分生成个股题材归属。"""

from __future__ import annotations

from collections.abc import Container, Mapping
from datetime import date
from re import compile
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache
from app.infrastructure.wealth_quant.market_directory_cache import market_directory_day
from app.schemas.market_stock_themes import (
    MarketStockThemeDirectoryRead,
    StockThemeMembershipsRead,
    StockThemeRead,
)
from app.schemas.market_structure import SectorGroupRead

if TYPE_CHECKING:
    from app.infrastructure.wealth_quant.market_theme_indices import ThemeIndexObservation

_STOCK_SYMBOL = compile(r"(?!900\d{3}\.SH$|2\d{5}\.SZ$)\d{6}\.(SH|SZ|BJ)")
_SCHEMA = TypeAdapter(MarketStockThemeDirectoryRead)
_TTL = 345_600


def _key(source: ManagedTushareSource) -> str:
    return f"wealth-os:market-stock-themes:v1:{source.key}"


def build_stock_theme_directory(
    trade_date: date,
    group: SectorGroupRead,
    observations: Mapping[str, ThemeIndexObservation],
    *,
    stock_codes: Container[str] | None = None,
    directory_date: date | None = None,
) -> MarketStockThemeDirectoryRead:
    themes: dict[str, StockThemeRead] = {}
    by_stock: dict[str, list[str]] = {}
    for row in sorted(group.rows, key=lambda item: item.symbol):
        observation = observations.get(row.symbol)
        if (
            observation is None
            or not observation.members
            or row.membership_date is None
            or observation.membership_date != row.membership_date
            or row.membership_date > trade_date
        ):
            continue
        themes[row.symbol] = StockThemeRead(
            symbol=row.symbol,
            name=row.name,
            membership_date=row.membership_date,
            member_count=len(observation.members),
        )
        for member in observation.members:
            is_stock = (
                member in stock_codes
                if stock_codes is not None
                else _STOCK_SYMBOL.fullmatch(member)
            )
            if is_stock:
                by_stock.setdefault(member, []).append(row.symbol)
    return MarketStockThemeDirectoryRead(
        status="ok" if group.catalog_complete and len(themes) == len(group.rows) else "partial",
        as_of=trade_date,
        directory_date=directory_date or market_directory_day(),
        checked_themes=len(themes),
        configured_themes=len(group.rows),
        themes=themes,
        by_stock=by_stock,
    )


def publish_stock_theme_directory(
    source: ManagedTushareSource,
    trade_date: date,
    group: SectorGroupRead,
    observations: Mapping[str, ThemeIndexObservation],
    *,
    stock_codes: Container[str] | None,
    directory_date: date | None = None,
) -> None:
    key = _key(source)
    current = _read_cache(key, _SCHEMA)
    if current is not None and current.as_of is not None and current.as_of > trade_date:
        return
    if not group.rows and current is not None:
        return
    directory = build_stock_theme_directory(
        trade_date, group, observations, stock_codes=stock_codes, directory_date=directory_date
    )
    _write_cache(key, _SCHEMA.dump_json(directory), _TTL)


def read_stock_theme_directory(source: ManagedTushareSource) -> MarketStockThemeDirectoryRead:
    result = _read_cache(_key(source), _SCHEMA)
    if result is None:
        return MarketStockThemeDirectoryRead(status="loading")
    if result.directory_date != market_directory_day():
        return result.model_copy(update={"status": "partial"})
    return result


def read_market_stock_theme_directory() -> MarketStockThemeDirectoryRead:
    source = enabled_tushare_source()
    return (
        read_stock_theme_directory(source)
        if source is not None
        else MarketStockThemeDirectoryRead(status="unconfigured")
    )


def stock_theme_memberships(
    directory: MarketStockThemeDirectoryRead, symbol: str
) -> StockThemeMembershipsRead:
    return StockThemeMembershipsRead(
        status=directory.status,
        as_of=directory.as_of,
        configured_themes=directory.configured_themes,
        checked_themes=directory.checked_themes,
        items=[directory.themes[code] for code in directory.by_stock.get(symbol, ())],
    )
