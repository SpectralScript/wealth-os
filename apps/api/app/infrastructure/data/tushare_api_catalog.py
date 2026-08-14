"""TuShare Pro 文档与本地包公开函数组成的完整来源 API 目录。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from app.application.data import SourceApiGroupPresentation
from app.infrastructure.data.source_api_catalog import (
    load_source_api_groups,
)

_CATALOG_PATH = Path(__file__).with_name("catalogs") / "tushare_api_catalog.json"


@lru_cache(maxsize=1)
def tushare_api_groups() -> tuple[SourceApiGroupPresentation, ...]:
    """读取构建期目录；运行时不访问 TuShare 文档站点。"""

    return load_source_api_groups(_CATALOG_PATH, "TuShare")


@lru_cache(maxsize=1)
def tushare_supported_api_names() -> frozenset[str]:
    return frozenset(
        api_name
        for group in tushare_api_groups()
        for api_name in group.apis
    )


__all__ = ("tushare_api_groups", "tushare_supported_api_names")
