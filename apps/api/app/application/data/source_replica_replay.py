"""把已发布的 L1 Snapshot 解析为可重复消费的回放计划。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.application.data.querying import (
    ResolvedSnapshot,
    SnapshotResolver,
    SnapshotSelector,
)
from app.domain.data import ContentHash, DataLayer, SourceReplicaStorageProfile, stable_hash


class SourceReplicaReplayError(RuntimeError):
    """选择器没有闭合到符合 L1 存储契约的不可变 Snapshot。"""


@dataclass(frozen=True, slots=True)
class SourceReplicaReplayPlan:
    """L2 转换器读取 L1 时使用的固定版本与物理对象清单。"""

    resolved: ResolvedSnapshot = field(repr=False)
    storage_profile: SourceReplicaStorageProfile
    storage_policy_hash: ContentHash
    partition_ids: tuple[str, ...]
    object_uris: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.resolved.asset.data_layer is not DataLayer.SOURCE_REPLICA:
            raise SourceReplicaReplayError("回放计划只能引用 source_replica 资产。")
        if self.resolved.asset.asset_subtype != self.storage_profile.shape.value:
            raise SourceReplicaReplayError("L1 资产 subtype 与 storage profile 不一致。")
        expected_partitions = tuple(item.id for item in self.resolved.partitions)
        expected_uris = tuple(item.object_uri for item in self.resolved.partitions)
        if self.partition_ids != expected_partitions or self.object_uris != expected_uris:
            raise SourceReplicaReplayError("回放计划的 Parquet 对象清单与 Snapshot 不一致。")
        if self.storage_policy_hash != stable_hash(
            self.resolved.contract.storage_policy
        ):
            raise SourceReplicaReplayError("回放计划的 storage_policy_hash 不一致。")


class SourceReplicaReplayResolver:
    """复用通用 Snapshot 解析器，并额外锁定 L1 物理存储语义。"""

    def __init__(self, resolver: SnapshotResolver) -> None:
        self._resolver = resolver

    def resolve(
        self,
        selector: SnapshotSelector,
        *,
        decision_time: datetime,
    ) -> SourceReplicaReplayPlan:
        resolved = self._resolver.resolve(selector, decision_time=decision_time)
        if resolved.asset.data_layer is not DataLayer.SOURCE_REPLICA:
            raise SourceReplicaReplayError("选择器解析到的资产不是 source_replica。")
        try:
            profile = SourceReplicaStorageProfile.from_contract(resolved.contract)
        except (KeyError, TypeError, ValueError) as error:
            raise SourceReplicaReplayError("L1 Snapshot 的 storage profile 无效。") from error
        if resolved.asset.asset_subtype != profile.shape.value:
            raise SourceReplicaReplayError("L1 资产 subtype 与 storage profile 不一致。")
        return SourceReplicaReplayPlan(
            resolved=resolved,
            storage_profile=profile,
            storage_policy_hash=stable_hash(resolved.contract.storage_policy),
            partition_ids=tuple(item.id for item in resolved.partitions),
            object_uris=tuple(item.object_uri for item in resolved.partitions),
        )


__all__ = (
    "SourceReplicaReplayError",
    "SourceReplicaReplayPlan",
    "SourceReplicaReplayResolver",
)
