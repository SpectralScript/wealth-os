"""来源包官方 API 静态目录的通用加载器。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import Any, cast

from app.application.data import (
    SourceApiGroupPresentation,
    SourceApiParameterPresentation,
    SourceApiPresentation,
)


@cache
def load_source_api_groups(
    catalog_path: Path,
    source_name: str,
) -> tuple[SourceApiGroupPresentation, ...]:
    """加载构建期生成的统一目录格式，运行时不访问来源包文档站点。"""

    payload = cast(dict[str, Any], json.loads(catalog_path.read_text(encoding="utf-8")))
    groups = payload.get("groups")
    if not isinstance(groups, list):
        raise RuntimeError(f"{source_name} API 目录缺少 groups。")
    seen: set[str] = set()
    return tuple(_group(item, source_name=source_name, seen=seen) for item in groups)


def _group(
    value: object,
    *,
    source_name: str,
    seen: set[str],
) -> SourceApiGroupPresentation:
    item = _mapping(value, "group", source_name=source_name)
    apis = item.get("apis")
    if not isinstance(apis, list):
        raise RuntimeError(f"{source_name} API 分组缺少 apis。")
    presentations: dict[str, SourceApiPresentation] = {}
    for raw_api in apis:
        api = _mapping(raw_api, "api", source_name=source_name)
        api_name = _text(api.get("api_name"), "api_name", source_name=source_name)
        if api_name in seen:
            raise RuntimeError(f"{source_name} API 目录包含重复接口：{api_name}")
        seen.add(api_name)
        category_path = api.get("category_path")
        parameters = api.get("parameters")
        if not isinstance(category_path, list) or not isinstance(parameters, list):
            raise RuntimeError(f"{source_name} API {api_name} 的目录层级或参数无效。")
        presentations[api_name] = SourceApiPresentation(
            display_name=_text(
                api.get("display_name"),
                "display_name",
                source_name=source_name,
            ),
            description=_text(
                api.get("description"),
                "description",
                source_name=source_name,
            ),
            documentation_url=_optional_text(
                api.get("documentation_url"),
                source_name=source_name,
            ),
            category_path=tuple(
                _text(item, "category_path", source_name=source_name)
                for item in category_path
            ),
            parameters=tuple(
                _parameter(item, source_name=source_name) for item in parameters
            ),
        )
    return SourceApiGroupPresentation(
        code=_text(item.get("code"), "code", source_name=source_name),
        title=_text(item.get("title"), "title", source_name=source_name),
        documentation_url=_optional_text(
            item.get("documentation_url"),
            source_name=source_name,
        ),
        apis=MappingProxyType(presentations),
    )


def _parameter(
    value: object,
    *,
    source_name: str,
) -> SourceApiParameterPresentation:
    item = _mapping(value, "parameter", source_name=source_name)
    return SourceApiParameterPresentation(
        name=_text(item.get("name"), "parameter.name", source_name=source_name),
        type=_text(item.get("type"), "parameter.type", source_name=source_name),
        description=_text(
            item.get("description"),
            "parameter.description",
            source_name=source_name,
        ),
    )


def _mapping(
    value: object,
    field: str,
    *,
    source_name: str,
) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise RuntimeError(f"{source_name} API 目录字段 {field} 必须是对象。")
    return cast(Mapping[str, object], value)


def _text(value: object, field: str, *, source_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RuntimeError(f"{source_name} API 目录字段 {field} 必须是非空文本。")
    return value.strip()


def _optional_text(value: object, *, source_name: str) -> str | None:
    if value is None:
        return None
    return _text(value, "documentation_url", source_name=source_name)


__all__ = ("load_source_api_groups",)
