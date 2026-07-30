"""DM-46B 事件/向量化回测与只读 Python sandbox 数据装配。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType

from app.application.data_consumers.foundation import (
    ConsumerArtifact,
    ConsumerArtifactRepository,
    ConsumerDataError,
    ConsumerDataQueryPort,
    ConsumerDataRequest,
    evidence_map,
    load_required_inputs,
)
from app.domain.data import ContentHash, Purpose, ReleaseChannel, stable_hash

_REQUIRED = (
    "daily_bars",
    "adjustment_factors",
    "corporate_actions",
    "trading_status",
)


@dataclass(frozen=True, slots=True)
class SandboxMount:
    name: str
    mount_path: str
    content_hash: ContentHash
    read_only: bool = True

    def __post_init__(self) -> None:
        if not self.mount_path.startswith("/data/inputs/") or ".." in self.mount_path:
            raise ValueError("sandbox mount_path 必须位于 /data/inputs。")
        if self.read_only is not True:
            raise ValueError("业务数据只能以只读方式挂载。")


@dataclass(frozen=True, slots=True)
class SandboxExecutionPolicy:
    mounts: tuple[SandboxMount, ...]
    denied_capabilities: tuple[str, ...] = (
        "database",
        "object_store_write",
        "network",
        "host_filesystem",
    )
    scratch_path: str = "/tmp/strategy"

    def __post_init__(self) -> None:
        mounts = tuple(self.mounts)
        if not mounts or len({item.name for item in mounts}) != len(mounts):
            raise ValueError("sandbox mounts 必须非空且名称唯一。")
        if set(self.denied_capabilities) != {
            "database",
            "object_store_write",
            "network",
            "host_filesystem",
        }:
            raise ValueError("sandbox 必须关闭数据库、对象写、网络和宿主文件系统。")
        if self.scratch_path != "/tmp/strategy":
            raise ValueError("sandbox 只能写入隔离 scratch 目录。")
        object.__setattr__(self, "mounts", mounts)


class BacktestDataConsumer:
    def __init__(
        self,
        *,
        query_port: ConsumerDataQueryPort,
        artifacts: ConsumerArtifactRepository,
        id_factory: Callable[[], str],
        clock: Callable[[], datetime],
    ) -> None:
        self._query_port = query_port
        self._artifacts = artifacts
        self._id_factory = id_factory
        self._clock = clock

    def create_run(
        self,
        *,
        owner_id: str,
        engine: str,
        decision_time: datetime,
        requests: Mapping[str, ConsumerDataRequest],
        strategy_code_hash: ContentHash,
        parameters: Mapping[str, object],
    ) -> tuple[ConsumerArtifact, SandboxExecutionPolicy]:
        if engine not in {"event_driven", "vectorized"}:
            raise ValueError("engine 必须是 event_driven 或 vectorized。")
        loaded = load_required_inputs(
            requests=requests,
            required=_REQUIRED,
            port=self._query_port,
            purpose=Purpose.BACKTEST,
            decision_time=decision_time,
            channel=ReleaseChannel.RESEARCH,
        )
        action_semantics = loaded["corporate_actions"].request.semantics
        if action_semantics.get("zero_event_coverage") != "explicit_partition":
            raise ConsumerDataError("公司行动输入必须证明显式零事件覆盖。")
        inputs = evidence_map(loaded)
        artifact = ConsumerArtifact(
            id=self._id_factory(),
            kind=f"{engine}_backtest_data_manifest",
            owner_id=owner_id,
            decision_time=decision_time,
            inputs=inputs,
            payload={
                "engine": engine,
                "strategy_code_hash": strategy_code_hash,
                "parameters_hash": stable_hash(parameters),
                "corporate_action_mode": "event_entitlement",
                "input_manifest_hash": stable_hash(inputs),
            },
            created_at=self._clock().astimezone(UTC),
        )
        mounts = tuple(
            SandboxMount(
                name=name,
                mount_path=f"/data/inputs/{name}.arrow",
                content_hash=dataset.receipt.result_hash,
            )
            for name, dataset in loaded.items()
        )
        policy = SandboxExecutionPolicy(mounts=mounts)
        self._artifacts.append(artifact)
        return artifact, policy

    @staticmethod
    def mounted_inputs(
        policy: SandboxExecutionPolicy,
    ) -> Mapping[str, str]:
        return MappingProxyType({mount.name: mount.mount_path for mount in policy.mounts})
