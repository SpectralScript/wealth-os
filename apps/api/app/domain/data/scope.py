"""有界数据范围、逻辑分区和用途语义。"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from urllib.parse import quote

_DIMENSION_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_ENTITY_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]*")
MAX_PARTITION_DIMENSIONS = 16
MAX_PARTITION_VALUE_LENGTH = 256
MAX_SCOPE_ENTITY_IDS = 1_000
MAX_SCOPE_PARTITIONS = 1_000


class Purpose(StrEnum):
    """数据适用性评估的业务用途。"""

    RESEARCH = "research"
    BACKTEST = "backtest"
    RISK = "risk"
    PERFORMANCE = "performance"
    TRADING = "trading"


class ReleaseChannel(StrEnum):
    """可解析为不可变 Snapshot 的正式发布通道。"""

    RESEARCH = "research"
    PRODUCTION = "production"


def _aware_utc(value: datetime, *, field: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{field} 必须是 datetime。")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} 必须带明确时区。")
    return value.astimezone(UTC)


@dataclass(frozen=True, order=True, slots=True)
class TimeRange:
    """使用 `[start, end)` 语义的非空、有界时间范围。"""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        start = _aware_utc(self.start, field="start")
        end = _aware_utc(self.end, field="end")
        if start >= end:
            raise ValueError("time_range 必须满足 start < end，空范围和反向范围均无效。")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "start": self.start,
            "end": self.end,
        }


@dataclass(frozen=True, order=True, slots=True, init=False)
class PartitionKey:
    """由有限个稳定维度组成的逻辑分区键。"""

    dimensions: tuple[tuple[str, str], ...]

    def __init__(
        self,
        dimensions: Mapping[str, str] | Iterable[tuple[str, str]],
    ) -> None:
        pairs = list(dimensions.items() if isinstance(dimensions, Mapping) else dimensions)
        if not 1 <= len(pairs) <= MAX_PARTITION_DIMENSIONS:
            raise ValueError(f"partition_key 必须包含 1 到 {MAX_PARTITION_DIMENSIONS} 个维度。")
        names = [name for name, _ in pairs]
        if len(names) != len(set(names)):
            raise ValueError("partition_key 维度名称不能重复。")
        normalized: list[tuple[str, str]] = []
        for name, value in pairs:
            if not isinstance(name, str) or _DIMENSION_PATTERN.fullmatch(name) is None:
                raise ValueError(f"无效 partition 维度名：{name!r}。")
            if not isinstance(value, str):
                raise TypeError(f"partition 维度 {name} 的值必须是字符串。")
            if (
                not value
                or value != value.strip()
                or len(value) > MAX_PARTITION_VALUE_LENGTH
                or any(ord(character) < 32 for character in value)
            ):
                raise ValueError(f"partition 维度 {name} 的值为空、过长或包含控制字符。")
            normalized.append((name, value))
        object.__setattr__(self, "dimensions", tuple(sorted(normalized)))

    def __str__(self) -> str:
        return "/".join(f"{name}={quote(value, safe='-._~')}" for name, value in self.dimensions)

    def to_canonical_value(self) -> dict[str, str]:
        return dict(self.dimensions)


@dataclass(frozen=True, slots=True)
class DataScope:
    """一次运行或查询冻结的有界时间、分区和实体集合。"""

    time_range: TimeRange
    partitions: tuple[PartitionKey, ...] = ()
    entity_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.time_range, TimeRange):
            raise TypeError("data_scope 必须包含有界 TimeRange。")
        partitions = tuple(self.partitions)
        if len(partitions) > MAX_SCOPE_PARTITIONS:
            raise ValueError(f"data_scope 最多包含 {MAX_SCOPE_PARTITIONS} 个分区。")
        if any(not isinstance(item, PartitionKey) for item in partitions):
            raise TypeError("data_scope.partitions 只能包含 PartitionKey。")
        normalized_partitions = tuple(sorted(set(partitions), key=str))

        entity_ids = tuple(self.entity_ids)
        if len(entity_ids) > MAX_SCOPE_ENTITY_IDS:
            raise ValueError(f"data_scope 最多包含 {MAX_SCOPE_ENTITY_IDS} 个实体。")
        for entity_id in entity_ids:
            if (
                not isinstance(entity_id, str)
                or len(entity_id) > 256
                or _ENTITY_PATTERN.fullmatch(entity_id) is None
            ):
                raise ValueError(f"无效 data_scope entity_id：{entity_id!r}。")
        object.__setattr__(self, "partitions", normalized_partitions)
        object.__setattr__(self, "entity_ids", tuple(sorted(set(entity_ids))))

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "time_range": self.time_range,
            "partitions": self.partitions,
            "entity_ids": self.entity_ids,
        }
