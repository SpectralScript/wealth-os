"""按已核验成分屏蔽纯北交所板块，保留混合成分。"""

from collections import Counter
from datetime import date
from typing import Literal

from pydantic import TypeAdapter

from app.domain.financial_objects import has_only_beijing_stocks, is_beijing_stock
from app.infrastructure.managed_tushare import ManagedTushareSource
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache
from app.infrastructure.wealth_quant.market_industry_directory import (
    directory_members,
    read_industry_directory,
)
from app.infrastructure.wealth_quant.market_stock_themes import read_stock_theme_directory
from app.schemas.market_industry_directory import MarketIndustryDirectoryRead
from app.schemas.market_stock_themes import MarketStockThemeDirectoryRead

_CODES = TypeAdapter(set[str])


def beijing_only_themes(directory: MarketStockThemeDirectoryRead) -> set[str]:
    counts = Counter(
        theme
        for symbol, themes in directory.by_stock.items()
        if is_beijing_stock(symbol)
        for theme in set(themes)
    )
    return {
        code
        for code, row in directory.themes.items()
        if row.member_count > 0 and counts[code] == row.member_count
    }


def beijing_only_industries(directory: MarketIndustryDirectoryRead) -> set[str]:
    if directory.status != "ok":
        return set()
    levels: tuple[Literal[1, 2], ...] = (1, 2)
    return {
        code
        for level in levels
        for code, members in directory_members(directory, level=level).items()
        if has_only_beijing_stocks(members)
    }


def beijing_only_boards(source: ManagedTushareSource, day: date | None = None) -> set[str]:
    key = f"wealth-os:market:beijing-only-boards:v1:{source.key}:{day or 'latest'}"
    cached = _read_cache(key, _CODES)
    if cached is not None:
        return cached
    theme = read_stock_theme_directory(source)
    industry = read_industry_directory(source, day)
    excluded = (
        beijing_only_themes(theme) if day is None or day == theme.as_of else set()
    ) | beijing_only_industries(industry)
    _write_cache(key, _CODES.dump_json(excluded), 120)
    return excluded
