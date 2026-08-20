"""WealthOS 业务制品使用的稳定 canonical JSON 与内容哈希。"""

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
    def to_canonical_value(self) -> object: ...


@dataclass(frozen=True, order=True, slots=True)
class ContentHash:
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
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def to_canonical_value(value: object) -> CanonicalValue:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("canonical float 必须是有限数值。")
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("canonical Decimal 必须是有限数值。")
        return "0" if value.is_zero() else format(value.normalize(), "f")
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
    return json.dumps(
        to_canonical_value(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def stable_hash(value: object) -> ContentHash:
    digest = hashlib.sha256(canonical_json_bytes(value)).hexdigest()
    return ContentHash(f"sha256:{digest}")


__all__ = ("ContentHash", "canonical_json_bytes", "stable_hash", "to_canonical_value")
