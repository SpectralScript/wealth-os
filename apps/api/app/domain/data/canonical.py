"""跨语言可复现的 canonical JSON 与内容哈希规范。"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from typing import Protocol, runtime_checkable

type CanonicalScalar = None | bool | int | float | str
type CanonicalValue = CanonicalScalar | list[CanonicalValue] | dict[str, CanonicalValue]

_SHA256_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")


@runtime_checkable
class CanonicalSerializable(Protocol):
    """显式声明稳定 JSON 表示的领域对象协议。"""

    def to_canonical_value(self) -> object: ...


@dataclass(frozen=True, order=True, slots=True)
class ContentHash:
    """带算法前缀的 SHA-256 内容哈希。"""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise TypeError("content_hash 必须是字符串。")
        if _SHA256_PATTERN.fullmatch(self.value) is None:
            raise ValueError("content_hash 必须使用 sha256:<64 位小写十六进制> 格式。")

    def __str__(self) -> str:
        return self.value

    def to_canonical_value(self) -> str:
        return self.value


def _canonical_datetime(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("canonical datetime 必须带明确时区。")
    normalized = value.astimezone(UTC)
    return normalized.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _canonical_decimal(value: Decimal) -> str:
    if not value.is_finite():
        raise ValueError("canonical Decimal 必须是有限数值。")
    if value.is_zero():
        return "0"
    return format(value.normalize(), "f")


def to_canonical_value(value: object) -> CanonicalValue:
    """把受支持对象转换为无歧义、可排序的 JSON 值。"""

    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("canonical float 必须是有限数值。")
        return value
    if isinstance(value, Decimal):
        return _canonical_decimal(value)
    if isinstance(value, datetime):
        return _canonical_datetime(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Enum):
        return to_canonical_value(value.value)
    if isinstance(value, CanonicalSerializable):
        return to_canonical_value(value.to_canonical_value())
    if isinstance(value, Mapping):
        result: dict[str, CanonicalValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("canonical JSON object 的 key 必须是字符串。")
            result[key] = to_canonical_value(item)
        return result
    if isinstance(value, (list, tuple)):
        return [to_canonical_value(item) for item in value]
    raise TypeError(f"不支持生成 canonical JSON 的类型：{type(value).__name__}。")


def canonical_json_bytes(value: object) -> bytes:
    """生成 UTF-8、key 排序、无多余空白且禁止 NaN 的 JSON。"""

    return json.dumps(
        to_canonical_value(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def canonical_json(value: object) -> str:
    return canonical_json_bytes(value).decode("utf-8")


def stable_hash(value: object) -> ContentHash:
    """对 canonical JSON 计算唯一受支持的 SHA-256 内容哈希。"""

    digest = hashlib.sha256(canonical_json_bytes(value)).hexdigest()
    return ContentHash(f"sha256:{digest}")
