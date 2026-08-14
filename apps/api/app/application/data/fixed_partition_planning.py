"""L1-L3 共用的固定自然分区规划。

分区负责回答“该向下层请求哪一块”，业务主键负责回答“这一块内哪些行重复”。
规划器只生成日/月/年或整项分区，不对任意高维范围做几何差集。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol
from zoneinfo import ZoneInfo

from app.domain.data import DataScope, PartitionKey, TimeRange, stable_hash

SNAPSHOT_RANGE_START = datetime(1900, 1, 1, tzinfo=UTC)
SNAPSHOT_RANGE_END = datetime(2200, 1, 1, tzinfo=UTC)
MAX_FIXED_PARTITION_DIMENSIONS = 3
MAX_FIXED_PARTITIONS_PER_DEMAND = 1000


class FixedPartitionGranularity(StrEnum):
    NONE = "none"
    DAY = "day"
    MONTH = "month"
    YEAR = "year"


class PartitionLoadMode(StrEnum):
    """固定分区的四种标准写入语义。"""

    SNAPSHOT_REPLACE = "snapshot_replace"
    APPEND_PARTITION = "append_partition"
    MUTABLE_WINDOW = "mutable_window"
    REVISION_APPEND = "revision_append"


@dataclass(frozen=True, order=True, slots=True)
class FixedDataPartition:
    key: str
    time_range: TimeRange
    partition_key: PartitionKey


class PartitionCoverage(Protocol):
    @property
    def scope(self) -> DataScope: ...

    @property
    def fresh_until(self) -> datetime: ...

    @property
    def recorded_at(self) -> datetime: ...


@dataclass(frozen=True, slots=True)
class FixedPartitionDemandPlan[CoverageT: PartitionCoverage]:
    requested_scope: DataScope
    required_scopes: tuple[DataScope, ...]
    reusable_evidence: tuple[CoverageT, ...]
    missing_scopes: tuple[DataScope, ...]

    @property
    def is_fully_covered(self) -> bool:
        return not self.missing_scopes


def plan_fixed_partitions(
    requested: TimeRange,
    granularity: FixedPartitionGranularity | str,
    *,
    partition_timezone: str = "UTC",
) -> tuple[FixedDataPartition, ...]:
    """按业务时区返回与请求相交的完整自然分区；首尾也不裁剪。"""

    granularity = FixedPartitionGranularity(granularity)
    if granularity is FixedPartitionGranularity.NONE:
        return (
            FixedDataPartition(
                key="snapshot=all",
                time_range=TimeRange(SNAPSHOT_RANGE_START, SNAPSHOT_RANGE_END),
                partition_key=PartitionKey({"snapshot": "all"}),
            ),
        )

    timezone = ZoneInfo(partition_timezone)
    cursor = _floor(requested.start, granularity, timezone)
    partitions: list[FixedDataPartition] = []
    while cursor < requested.end:
        end = _following_boundary(cursor, granularity)
        value = _value(cursor, granularity)
        key = f"{granularity.value}={value}"
        partitions.append(
            FixedDataPartition(
                key=key,
                time_range=TimeRange(cursor, end),
                partition_key=PartitionKey({granularity.value: value}),
            )
        )
        cursor = end
    return tuple(partitions)


def plan_fixed_partition_scopes(
    requested: DataScope,
    granularity: FixedPartitionGranularity | str,
    *,
    partition_timezone: str = "UTC",
) -> tuple[DataScope, ...]:
    """按实体与固定自然分区展开为原子 scope。"""

    entity_groups = tuple((value,) for value in requested.entity_ids) or ((),)
    base_partitions: tuple[PartitionKey | None, ...] = requested.partitions or (None,)
    natural_partitions = plan_fixed_partitions(
        requested.time_range,
        granularity,
        partition_timezone=partition_timezone,
    )
    partition_count = len(entity_groups) * len(base_partitions) * len(natural_partitions)
    if partition_count > MAX_FIXED_PARTITIONS_PER_DEMAND:
        raise ValueError(
            "单次固定分区请求最多展开 "
            f"{MAX_FIXED_PARTITIONS_PER_DEMAND} 个原子分区，当前为 {partition_count} 个。"
        )
    scopes: list[DataScope] = []
    for entity_ids in entity_groups:
        for base in base_partitions:
            for partition in natural_partitions:
                dimensions = {} if base is None else dict(base.dimensions)
                for name, value in partition.partition_key.dimensions:
                    existing = dimensions.get(name)
                    if existing is not None and existing != value:
                        raise ValueError(f"固定分区维度 {name} 同时出现不一致的值。")
                    dimensions[name] = value
                _validate_partition_dimension_count(dimensions)
                key = PartitionKey(dimensions)
                scopes.append(
                    DataScope(
                        time_range=partition.time_range,
                        partitions=(key,),
                        entity_ids=entity_ids,
                    )
                )
    return tuple(scopes)


def fixed_partition_key(scope: DataScope) -> str:
    """提取规划器写入 scope 的稳定分区键。"""

    for partition in reversed(scope.partitions):
        values = dict(partition.dimensions)
        for dimension in ("snapshot", "day", "month", "year"):
            if dimension in values:
                _validate_partition_dimension_count(values)
                return str(partition)
    raise ValueError("DataScope 未包含固定自然分区键。")


def plan_fixed_partition_demand[CoverageT: PartitionCoverage](
    requested: DataScope,
    *,
    granularity: FixedPartitionGranularity | str,
    candidates: tuple[CoverageT, ...],
    at: datetime,
    partition_timezone: str = "UTC",
) -> FixedPartitionDemandPlan[CoverageT]:
    """L1-L3 共用的 exact-key 查缺算法。"""

    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("固定分区查缺时点必须带明确时区。")
    required = plan_fixed_partition_scopes(
        requested,
        granularity,
        partition_timezone=partition_timezone,
    )
    reusable_by_scope = {
        stable_hash(evidence.scope): evidence
        for evidence in sorted(candidates, key=lambda value: value.recorded_at)
        if evidence.fresh_until > at
    }
    reusable = tuple(
        reusable_by_scope[stable_hash(scope)]
        for scope in required
        if stable_hash(scope) in reusable_by_scope
    )
    missing = tuple(scope for scope in required if stable_hash(scope) not in reusable_by_scope)
    return FixedPartitionDemandPlan(
        requested_scope=requested,
        required_scopes=required,
        reusable_evidence=reusable,
        missing_scopes=missing,
    )


def _floor(
    value: datetime,
    granularity: FixedPartitionGranularity,
    timezone: ZoneInfo,
) -> datetime:
    value = value.astimezone(timezone)
    if granularity is FixedPartitionGranularity.DAY:
        return datetime(value.year, value.month, value.day, tzinfo=timezone)
    if granularity is FixedPartitionGranularity.MONTH:
        return datetime(value.year, value.month, 1, tzinfo=timezone)
    return datetime(value.year, 1, 1, tzinfo=timezone)


def _following_boundary(
    value: datetime,
    granularity: FixedPartitionGranularity,
) -> datetime:
    if granularity is FixedPartitionGranularity.DAY:
        return value + timedelta(days=1)
    if granularity is FixedPartitionGranularity.MONTH:
        return datetime(
            value.year + (value.month == 12),
            1 if value.month == 12 else value.month + 1,
            1,
            tzinfo=value.tzinfo,
        )
    return datetime(value.year + 1, 1, 1, tzinfo=value.tzinfo)


def _value(value: datetime, granularity: FixedPartitionGranularity) -> str:
    if granularity is FixedPartitionGranularity.DAY:
        return value.strftime("%Y-%m-%d")
    if granularity is FixedPartitionGranularity.MONTH:
        return value.strftime("%Y-%m")
    return value.strftime("%Y")


def _validate_partition_dimension_count(dimensions: dict[str, str]) -> None:
    if not 1 <= len(dimensions) <= MAX_FIXED_PARTITION_DIMENSIONS:
        raise ValueError(
            "固定逻辑分区必须包含 1 到 "
            f"{MAX_FIXED_PARTITION_DIMENSIONS} 个维度，当前为 {len(dimensions)} 个。"
        )


__all__ = (
    "FixedDataPartition",
    "FixedPartitionDemandPlan",
    "FixedPartitionGranularity",
    "MAX_FIXED_PARTITION_DIMENSIONS",
    "MAX_FIXED_PARTITIONS_PER_DEMAND",
    "PartitionLoadMode",
    "SNAPSHOT_RANGE_END",
    "SNAPSHOT_RANGE_START",
    "fixed_partition_key",
    "plan_fixed_partition_scopes",
    "plan_fixed_partition_demand",
    "plan_fixed_partitions",
)
