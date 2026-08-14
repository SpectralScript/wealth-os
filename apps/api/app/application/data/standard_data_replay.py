"""把已发布的 L2 Snapshot 解析为可重复消费的回放计划。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.application.data.querying import (
    ResolvedSnapshot,
    SnapshotResolver,
    SnapshotSelector,
)
from app.domain.data import (
    ContentHash,
    DataLayer,
    SnapshotInputRef,
    StandardDataStorageProfile,
    stable_hash,
    standard_input_snapshot_hash,
)


class StandardDataReplayError(RuntimeError):
    """选择器没有闭合到符合 L2 存储契约的不可变 Snapshot。"""


@dataclass(frozen=True, slots=True)
class StandardDataReplayPlan:
    """L3 计算器或查询层读取 L2 时使用的固定版本与对象清单。"""

    resolved: ResolvedSnapshot = field(repr=False)
    storage_profile: StandardDataStorageProfile
    storage_policy_hash: ContentHash
    input_snapshot_refs: tuple[SnapshotInputRef, ...]
    input_snapshot_hash: ContentHash
    partition_ids: tuple[str, ...]
    object_uris: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.resolved.asset.data_layer is not DataLayer.STANDARD:
            raise StandardDataReplayError("回放计划只能引用 standard 资产。")
        if self.resolved.asset.asset_subtype != self.storage_profile.shape.value:
            raise StandardDataReplayError("L2 资产 subtype 与 storage profile 不一致。")
        expected_refs = tuple(sorted(self.resolved.snapshot.input_snapshot_refs))
        if self.input_snapshot_refs != expected_refs:
            raise StandardDataReplayError("回放计划的 L1 输入清单与 Snapshot 不一致。")
        if self.input_snapshot_hash != standard_input_snapshot_hash(expected_refs):
            raise StandardDataReplayError("回放计划的 input_snapshot_hash 不一致。")
        expected_partitions = tuple(item.id for item in self.resolved.partitions)
        expected_uris = tuple(item.object_uri for item in self.resolved.partitions)
        if self.partition_ids != expected_partitions or self.object_uris != expected_uris:
            raise StandardDataReplayError("回放计划的 Parquet 对象清单与 Snapshot 不一致。")
        if self.storage_policy_hash != stable_hash(self.resolved.contract.storage_policy):
            raise StandardDataReplayError("回放计划的 storage_policy_hash 不一致。")


class StandardDataReplayResolver:
    """复用通用 Snapshot 解析器，并额外锁定 L2 输入与物理存储语义。"""

    def __init__(self, resolver: SnapshotResolver) -> None:
        self._resolver = resolver

    def resolve(
        self,
        selector: SnapshotSelector,
        *,
        decision_time: datetime,
    ) -> StandardDataReplayPlan:
        resolved = self._resolver.resolve(selector, decision_time=decision_time)
        if resolved.asset.data_layer is not DataLayer.STANDARD:
            raise StandardDataReplayError("选择器解析到的资产不是 standard。")
        try:
            profile = StandardDataStorageProfile.from_contract(resolved.contract)
        except (KeyError, TypeError, ValueError) as error:
            raise StandardDataReplayError("L2 Snapshot 的 storage profile 无效。") from error
        if resolved.asset.asset_subtype != profile.shape.value:
            raise StandardDataReplayError("L2 资产 subtype 与 storage profile 不一致。")
        refs = tuple(sorted(resolved.snapshot.input_snapshot_refs))
        try:
            input_hash = standard_input_snapshot_hash(refs)
        except (TypeError, ValueError) as error:
            raise StandardDataReplayError("L2 Snapshot 缺少有效的 L1 输入清单。") from error
        return StandardDataReplayPlan(
            resolved=resolved,
            storage_profile=profile,
            storage_policy_hash=stable_hash(resolved.contract.storage_policy),
            input_snapshot_refs=refs,
            input_snapshot_hash=input_hash,
            partition_ids=tuple(item.id for item in resolved.partitions),
            object_uris=tuple(item.object_uri for item in resolved.partitions),
        )


__all__ = (
    "StandardDataReplayError",
    "StandardDataReplayPlan",
    "StandardDataReplayResolver",
)
