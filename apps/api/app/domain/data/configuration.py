"""运行配置 JSON 的不可变与敏感字段边界。"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from app.domain.data.canonical import canonical_json

SENSITIVE_FIELD_FRAGMENTS = frozenset(
    {
        "api_key",
        "authorization",
        "cookie",
        "credential",
        "password",
        "private_key",
        "secret",
        "signature",
        "token",
    }
)


def freeze_json_object(value: Mapping[str, object], *, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{field} 必须是 JSON object。")
    canonical_json(value)

    def freeze(item: object) -> object:
        if isinstance(item, Mapping):
            return MappingProxyType({key: freeze(child) for key, child in item.items()})
        if isinstance(item, (list, tuple)):
            return tuple(freeze(child) for child in item)
        return item

    result = freeze(value)
    assert isinstance(result, Mapping)
    return result


def sensitive_field_paths(value: object, *, prefix: str = "") -> tuple[str, ...]:
    paths: list[str] = []
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("运行配置 JSON object 的 key 必须是字符串。")
            path = f"{prefix}.{key}" if prefix else key
            normalized = key.lower()
            if any(fragment in normalized for fragment in SENSITIVE_FIELD_FRAGMENTS):
                paths.append(path)
            paths.extend(sensitive_field_paths(item, prefix=path))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            path = f"{prefix}[{index}]"
            paths.extend(sensitive_field_paths(item, prefix=path))
    return tuple(paths)


def freeze_non_secret_json(
    value: Mapping[str, object],
    *,
    field: str,
) -> Mapping[str, object]:
    frozen = freeze_json_object(value, field=field)
    paths = sensitive_field_paths(frozen)
    if paths:
        raise ValueError(f"{field} 不得包含敏感字段；凭证只能通过 credential_ref 引用 vault。")
    return frozen
