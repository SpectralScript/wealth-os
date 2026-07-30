"""业务消费者只读数据端口与不可变证据。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Protocol
from uuid import UUID

import pyarrow as pa

from app.application.data.querying import arrow_table_hash
from app.domain.data import (
    AssetKey,
    AssetRelease,
    ContentHash,
    DataScope,
    DatasetSnapshot,
    Purpose,
    QueryReceipt,
    ReleaseChannel,
    stable_hash,
)
from app.domain.data.configuration import freeze_non_secret_json

_NAME = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_CONSUMER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")


class ConsumerDataError(RuntimeError):
    """冻结输入不完整、漂移或不适用于消费者。"""


def _uuid(value: str, *, field_name: str) -> None:
    try:
        parsed = UUID(value)
    except (AttributeError, TypeError, ValueError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _aware(value: datetime, *, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
    return value.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class ConsumerDataRequest:
    """只能选择固定 Snapshot 和固定 Release，不能表达 channel head。"""

    input_name: str
    asset_key: AssetKey
    snapshot_id: str
    release_id: str
    purpose: Purpose
    scope: DataScope
    decision_time: datetime
    semantics: Mapping[str, object]
    selected_fields: tuple[str, ...]

    def __post_init__(self) -> None:
        if _NAME.fullmatch(self.input_name) is None:
            raise ValueError("input_name 必须是小写 snake_case。")
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("asset_key 必须是 AssetKey。")
        _uuid(self.snapshot_id, field_name="snapshot_id")
        _uuid(self.release_id, field_name="release_id")
        if not isinstance(self.purpose, Purpose):
            raise TypeError("purpose 必须是 Purpose。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("scope 必须是 DataScope。")
        object.__setattr__(
            self,
            "decision_time",
            _aware(self.decision_time, field_name="decision_time"),
        )
        semantics = freeze_non_secret_json(
            self.semantics,
            field="consumer_request.semantics",
        )
        if not semantics:
            raise ValueError("消费者必须显式冻结非空 semantics。")
        object.__setattr__(self, "semantics", semantics)
        fields = tuple(self.selected_fields)
        if not fields or len(fields) != len(set(fields)):
            raise ValueError("selected_fields 必须非空且不能重复。")
        object.__setattr__(self, "selected_fields", fields)

    @property
    def request_hash(self) -> ContentHash:
        return stable_hash(
            {
                "input_name": self.input_name,
                "asset_key": self.asset_key,
                "snapshot_id": self.snapshot_id,
                "release_id": self.release_id,
                "purpose": self.purpose,
                "scope": self.scope,
                "decision_time": self.decision_time,
                "semantics": self.semantics,
                "selected_fields": self.selected_fields,
            }
        )


@dataclass(frozen=True, slots=True)
class FrozenConsumerDataset:
    """一次已经执行并闭合全部版本证据的消费者输入。"""

    request: ConsumerDataRequest
    snapshot: DatasetSnapshot
    release: AssetRelease
    receipt: QueryReceipt
    table: pa.Table = field(repr=False)
    source_ids: tuple[str, ...] = ()
    check_result_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.request, ConsumerDataRequest):
            raise TypeError("request 必须是 ConsumerDataRequest。")
        if not isinstance(self.snapshot, DatasetSnapshot):
            raise TypeError("snapshot 必须是 DatasetSnapshot。")
        if not isinstance(self.release, AssetRelease):
            raise TypeError("release 必须是 AssetRelease。")
        if not isinstance(self.receipt, QueryReceipt):
            raise TypeError("receipt 必须是 QueryReceipt。")
        if not isinstance(self.table, pa.Table):
            raise TypeError("table 必须是 pyarrow.Table。")
        for field_name in ("source_ids", "check_result_ids"):
            values = tuple(getattr(self, field_name))
            if len(values) != len(set(values)):
                raise ValueError(f"{field_name} 不能重复。")
            for value in values:
                _uuid(value, field_name=field_name)
            object.__setattr__(self, field_name, tuple(sorted(values)))
        self._validate_closed_evidence()

    def _validate_closed_evidence(self) -> None:
        request = self.request
        snapshot = self.snapshot
        release = self.release
        receipt = self.receipt
        if (
            snapshot.id != request.snapshot_id
            or release.id != request.release_id
            or release.snapshot_id != snapshot.id
            or release.data_asset_id != snapshot.data_asset_id
            or receipt.snapshot_id != snapshot.id
            or receipt.release_id != release.id
            or receipt.data_asset_id != snapshot.data_asset_id
            or receipt.data_contract_id != snapshot.data_contract_id
            or receipt.data_contract_version != snapshot.data_contract_version
        ):
            raise ConsumerDataError("Snapshot、Release 与 QueryReceipt 身份不闭合。")
        if (
            receipt.release_channel is not release.channel
            or receipt.release_generation != release.generation
            or receipt.release_hash != release.release_hash
            or receipt.manifest_hash != snapshot.manifest_hash
        ):
            raise ConsumerDataError("Release generation/hash 或 manifest hash 漂移。")
        if (
            receipt.purpose is not request.purpose
            or receipt.scope != request.scope
            or receipt.decision_time != request.decision_time
            or receipt.semantics != request.semantics
            or receipt.selected_fields != request.selected_fields
        ):
            raise ConsumerDataError("QueryReceipt 未冻结消费者请求的完整上下文。")
        if receipt.result_truncated:
            raise ConsumerDataError("正式业务消费者禁止使用截断结果。")
        if receipt.result_row_count != self.table.num_rows:
            raise ConsumerDataError("QueryReceipt 行数与 Arrow 结果不一致。")
        if receipt.result_hash != arrow_table_hash(self.table):
            raise ConsumerDataError("QueryReceipt 结果 hash 与 Arrow 数据不一致。")
        if receipt.degraded or snapshot.degraded:
            raise ConsumerDataError("业务消费者禁止使用 degraded 输入。")

    @property
    def evidence_hash(self) -> ContentHash:
        assert self.snapshot.manifest_hash is not None
        assert self.release.release_hash is not None
        assert self.receipt.receipt_hash is not None
        return stable_hash(
            {
                "request_hash": self.request.request_hash,
                "snapshot_id": self.snapshot.id,
                "manifest_hash": self.snapshot.manifest_hash,
                "release_id": self.release.id,
                "release_hash": self.release.release_hash,
                "receipt_id": self.receipt.id,
                "receipt_hash": self.receipt.receipt_hash,
                "query_hash": self.receipt.query_hash,
                "result_hash": self.receipt.result_hash,
                "source_ids": self.source_ids,
                "check_result_ids": self.check_result_ids,
            }
        )

    def to_evidence(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "asset_key": self.request.asset_key.value,
                "snapshot_id": self.snapshot.id,
                "manifest_hash": self.snapshot.manifest_hash,
                "release_id": self.release.id,
                "release_channel": self.release.channel.value,
                "release_generation": self.release.generation,
                "release_hash": self.release.release_hash,
                "receipt_id": self.receipt.id,
                "receipt_hash": self.receipt.receipt_hash,
                "query_hash": self.receipt.query_hash,
                "result_hash": self.receipt.result_hash,
                "scope": self.receipt.scope,
                "decision_time": self.receipt.decision_time,
                "semantics": self.receipt.semantics,
                "selected_fields": self.receipt.selected_fields,
                "source_ids": self.source_ids,
                "check_result_ids": self.check_result_ids,
                "evidence_hash": self.evidence_hash,
            }
        )


class ConsumerDataQueryPort(Protocol):
    def query(self, request: ConsumerDataRequest) -> FrozenConsumerDataset: ...


@dataclass(frozen=True, slots=True)
class ConsumerArtifact:
    id: str
    kind: str
    owner_id: str
    decision_time: datetime
    inputs: Mapping[str, Mapping[str, object]]
    payload: Mapping[str, object]
    created_at: datetime
    artifact_hash: ContentHash | None = None

    def __post_init__(self) -> None:
        _uuid(self.id, field_name="artifact.id")
        if _NAME.fullmatch(self.kind) is None:
            raise ValueError("artifact.kind 必须是小写 snake_case。")
        if _CONSUMER.fullmatch(self.owner_id) is None:
            raise ValueError("artifact.owner_id 必须是稳定引用。")
        decision = _aware(self.decision_time, field_name="artifact.decision_time")
        created = _aware(self.created_at, field_name="artifact.created_at")
        if created < decision:
            raise ValueError("artifact.created_at 不能早于 decision_time。")
        object.__setattr__(self, "decision_time", decision)
        object.__setattr__(self, "created_at", created)
        inputs = freeze_non_secret_json(self.inputs, field="artifact.inputs")
        payload = freeze_non_secret_json(self.payload, field="artifact.payload")
        if not inputs or not payload:
            raise ValueError("ConsumerArtifact 必须冻结输入证据和业务 payload。")
        object.__setattr__(self, "inputs", inputs)
        object.__setattr__(self, "payload", payload)
        expected = stable_hash(
            {
                "id": self.id,
                "kind": self.kind,
                "owner_id": self.owner_id,
                "decision_time": self.decision_time,
                "inputs": self.inputs,
                "payload": self.payload,
                "created_at": self.created_at,
            }
        )
        if self.artifact_hash is not None and self.artifact_hash != expected:
            raise ValueError("artifact_hash 与消费者制品不一致。")
        object.__setattr__(self, "artifact_hash", expected)


class ConsumerArtifactRepository(Protocol):
    def append(self, artifact: ConsumerArtifact) -> None: ...


def load_required_inputs(
    *,
    requests: Mapping[str, ConsumerDataRequest],
    required: tuple[str, ...],
    port: ConsumerDataQueryPort,
    purpose: Purpose,
    decision_time: datetime,
    channel: ReleaseChannel | None = None,
) -> Mapping[str, FrozenConsumerDataset]:
    if set(requests) != set(required):
        missing = sorted(set(required) - set(requests))
        extra = sorted(set(requests) - set(required))
        raise ConsumerDataError(f"消费者输入集合不完整：missing={missing}, extra={extra}。")
    loaded = {name: port.query(requests[name]) for name in required}
    for name, dataset in loaded.items():
        if dataset.request.input_name != name:
            raise ConsumerDataError(f"输入 {name} 返回了错误的 input_name。")
        if dataset.request.purpose is not purpose:
            raise ConsumerDataError(f"输入 {name} 必须使用 {purpose.value} purpose。")
        if dataset.request.decision_time != _aware(
            decision_time,
            field_name="decision_time",
        ):
            raise ConsumerDataError(f"输入 {name} 的决策时钟与业务制品不一致。")
        if channel is not None and dataset.release.channel is not channel:
            raise ConsumerDataError(f"输入 {name} 必须使用 {channel.value} Release。")
    return MappingProxyType(loaded)


def evidence_map(
    datasets: Mapping[str, FrozenConsumerDataset],
) -> Mapping[str, Mapping[str, object]]:
    return MappingProxyType(
        {name: dataset.to_evidence() for name, dataset in sorted(datasets.items())}
    )
