"""AKShare 官方文档与本地包公开函数组成的完整来源 API 目录。"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from importlib import import_module
from pathlib import Path
from types import MappingProxyType
from typing import cast

from app.application.data import SourceApiGroupPresentation
from app.infrastructure.data.source_api_catalog import (
    load_source_api_groups,
)

_CATALOG_PATH = Path(__file__).with_name("catalogs") / "akshare_api_catalog.json"
_COMPATIBILITY_ALIASES = MappingProxyType(
    {
        "stock_zh_a_tick_tx": (
            "akshare.stock.stock_zh_a_tick_tx",
            "stock_zh_a_tick_tx_js",
        ),
    }
)


@lru_cache(maxsize=1)
def akshare_api_groups() -> tuple[SourceApiGroupPresentation, ...]:
    """读取构建期生成的能力目录；运行时不依赖 AKShare 文档站点。"""

    return load_source_api_groups(_CATALOG_PATH, "AKShare")


@lru_cache(maxsize=1)
def akshare_supported_api_names() -> frozenset[str]:
    return frozenset(
        api_name
        for group in akshare_api_groups()
        for api_name in group.apis
    )


def resolve_akshare_api(client: object, api_name: str) -> Callable[..., object]:
    """用官方接口名解析本地函数，并收敛少量上游导出名称差异。"""

    if api_name not in akshare_supported_api_names():
        raise ValueError(f"AKShare 官方能力目录不包含接口：{api_name}")
    function = getattr(client, api_name, None)
    if callable(function):
        return cast(Callable[..., object], function)
    alias = _COMPATIBILITY_ALIASES.get(api_name)
    if alias is not None:
        module_name, function_name = alias
        aliased = getattr(import_module(module_name), function_name, None)
        if callable(aliased):
            return cast(Callable[..., object], aliased)
    raise RuntimeError(f"本地 AKShare SDK 缺少官方接口：{api_name}")


__all__ = (
    "akshare_api_groups",
    "akshare_supported_api_names",
    "resolve_akshare_api",
)
