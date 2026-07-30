"""固定 Snapshot 的有界查询应用端口与协调服务。"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

import pyarrow as pa

from app.application.data.commands.access_evidence import (
    QueryConsumptionRecorder,
    RecordQueryConsumptionRequest,
    SignedQueryReceipt,
)
from app.application.data.unit_of_work import (
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AssetKey,
    AssetMaterialization,
    AssetRelease,
    CanonicalPartition,
    ContentHash,
    ContractVersion,
    DataAsset,
    DataContract,
    DataRun,
    DataScope,
    DatasetSnapshot,
    Purpose,
    ReleaseChannel,
    validate_release_references,
    validate_snapshot_references,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.state_machines import AssetMaterializationStatus

MAX_QUERY_FIELDS = 64
MAX_QUERY_ROWS = 100_000
MAX_QUERY_SCAN_BYTES = 1024 * 1024 * 1024
_CONSUMER_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")


class DataQueryError(RuntimeError):
    """数据平台查询内核的稳定错误基类。"""


class SnapshotResolutionError(DataQueryError):
    """Snapshot 或 Release 选择器无法闭合到不可变事实。"""


class QueryPolicyError(DataQueryError):
    """查询用途、范围、字段或预算不符合契约。"""


class QueryExecutionError(DataQueryError):
    """物理查询未能安全完成。"""


class SnapshotQueryMode(StrEnum):
    SNAPSHOT = "snapshot"
    POINT_IN_TIME = "point_in_time"


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        parsed = UUID(value)
    except (AttributeError, ValueError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _validate_aware(value: datetime, *, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")


def scope_within(required: DataScope, available: DataScope) -> bool:
    """判断 required 是否完全落在 available 内；空实体/分区表示未限制。"""

    if (
        required.time_range.start < available.time_range.start
        or required.time_range.end > available.time_range.end
    ):
        return False
    if available.partitions and not set(required.partitions) <= set(available.partitions):
        return False
    return not available.entity_ids or set(required.entity_ids) <= set(available.entity_ids)


def contract_field_definitions(contract: DataContract) -> Mapping[str, Mapping[str, object]]:
    raw_fields = contract.schema_definition.get("fields")
    if not isinstance(raw_fields, tuple):
        raise SnapshotResolutionError("DataContract schema_definition.fields 不是冻结数组。")
    result: dict[str, Mapping[str, object]] = {}
    for item in raw_fields:
        if not isinstance(item, Mapping) or not isinstance(item.get("name"), str):
            raise SnapshotResolutionError("DataContract schema 字段定义无效。")
        result[item["name"]] = item
    return result


@dataclass(frozen=True, slots=True)
class SnapshotSelector:
    asset_key: AssetKey
    release_id: str | None = None
    snapshot_id: str | None = None
    channel: ReleaseChannel | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("snapshot_selector.asset_key 必须是 AssetKey。")
        if self.release_id is not None:
            _validate_uuid(self.release_id, field_name="snapshot_selector.release_id")
            if self.snapshot_id is not None or self.channel is not None:
                raise ValueError("release_id 选择器不能同时声明 snapshot_id 或 channel。")
            return
        if self.channel is None:
            raise ValueError("未指定 release_id 时必须声明 release channel。")
        if not isinstance(self.channel, ReleaseChannel):
            raise TypeError("snapshot_selector.channel 必须是 ReleaseChannel。")
        if self.snapshot_id is not None:
            _validate_uuid(self.snapshot_id, field_name="snapshot_selector.snapshot_id")


@dataclass(frozen=True, slots=True)
class ResolvedSnapshot:
    asset: DataAsset
    contract: DataContract
    release: AssetRelease
    snapshot: DatasetSnapshot
    materialization: AssetMaterialization
    run: DataRun
    partitions: tuple[CanonicalPartition, ...] = field(repr=False)
    resolved_at: datetime

    def __post_init__(self) -> None:
        if self.asset.id != self.snapshot.data_asset_id:
            raise SnapshotResolutionError("ResolvedSnapshot 资产上下文不一致。")
        if self.contract.id != self.snapshot.data_contract_id:
            raise SnapshotResolutionError("ResolvedSnapshot 契约上下文不一致。")
        if self.release.snapshot_id != self.snapshot.id:
            raise SnapshotResolutionError("ResolvedSnapshot 发布上下文不一致。")
        _validate_aware(self.resolved_at, field_name="resolved_snapshot.resolved_at")
        partitions = tuple(self.partitions)
        if {item.id for item in partitions} != set(self.snapshot.canonical_partition_ids):
            raise SnapshotResolutionError("ResolvedSnapshot 分区清单不完整。")
        object.__setattr__(self, "partitions", tuple(sorted(partitions, key=lambda item: item.id)))


class SnapshotResolver(Protocol):
    def resolve(
        self,
        selector: SnapshotSelector,
        *,
        decision_time: datetime,
    ) -> ResolvedSnapshot: ...


class RepositorySnapshotResolver:
    """在一次短事务内解析并验证不可变 Release/Snapshot 上下文。"""

    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock or (lambda: datetime.now(UTC))

    def resolve(
        self,
        selector: SnapshotSelector,
        *,
        decision_time: datetime,
    ) -> ResolvedSnapshot:
        _validate_aware(decision_time, field_name="decision_time")
        with self._uow_factory() as uow:
            asset = uow.data_assets.get_by_key(selector.asset_key)
            if asset is None:
                raise SnapshotResolutionError("DataAsset 不存在。")
            release = self._resolve_release(
                uow=uow,
                selector=selector,
                data_asset_id=asset.id,
                decision_time=decision_time,
            )
            snapshot = uow.dataset_snapshots.get(release.snapshot_id)
            if snapshot is None:
                raise SnapshotResolutionError("AssetRelease 引用的 DatasetSnapshot 不存在。")
            if selector.snapshot_id is not None and snapshot.id != selector.snapshot_id:
                raise SnapshotResolutionError("解析结果不是选择器指定的 DatasetSnapshot。")
            contract = uow.data_contracts.get_revision(
                asset.asset_key,
                ContractVersion(snapshot.data_contract_version),
            )
            materialization = uow.asset_materializations.get(snapshot.asset_materialization_id)
            run = uow.data_runs.get(snapshot.created_by_run_id)
            partitions = tuple(
                partition
                for partition_id in snapshot.canonical_partition_ids
                if (partition := uow.canonical_partitions.get(partition_id)) is not None
            )
            previous_release = (
                None
                if release.previous_release_id is None
                else uow.asset_releases.get(release.previous_release_id)
            )
        if contract is None:
            raise SnapshotResolutionError("DatasetSnapshot 的 DataContract revision 不存在。")
        if materialization is None or run is None:
            raise SnapshotResolutionError("DatasetSnapshot 的 Run/Materialization 上下文缺失。")
        self._validate_context(
            asset=asset,
            contract=contract,
            release=release,
            snapshot=snapshot,
            materialization=materialization,
            run=run,
            partitions=partitions,
            previous_release=previous_release,
        )
        resolved_at = self._clock()
        _validate_aware(resolved_at, field_name="resolved_at")
        return ResolvedSnapshot(
            asset=asset,
            contract=contract,
            release=release,
            snapshot=snapshot,
            materialization=materialization,
            run=run,
            partitions=partitions,
            resolved_at=resolved_at,
        )

    @staticmethod
    def _resolve_release(
        *,
        uow: DataPlatformUnitOfWork,
        selector: SnapshotSelector,
        data_asset_id: str,
        decision_time: datetime,
    ) -> AssetRelease:
        if selector.release_id is not None:
            release = uow.asset_releases.get(selector.release_id)
        elif selector.snapshot_id is not None:
            assert selector.channel is not None
            release = uow.asset_releases.get_latest_for_snapshot(
                data_asset_id,
                selector.channel,
                selector.snapshot_id,
                published_at=decision_time,
            )
        else:
            assert selector.channel is not None
            head = uow.asset_release_heads.get(
                data_asset_id,
                selector.channel,
            )
            if head is not None and head.updated_at <= decision_time:
                release = uow.asset_releases.get(head.asset_release_id)
            else:
                release = uow.asset_releases.get_latest_at(
                    data_asset_id,
                    selector.channel,
                    published_at=decision_time,
                )
        if release is None:
            raise SnapshotResolutionError("决策时点没有可解析的 AssetRelease。")
        if release.data_asset_id != data_asset_id:
            raise SnapshotResolutionError("AssetRelease 不属于选择器指定资产。")
        if release.published_at > decision_time:
            raise SnapshotResolutionError("AssetRelease 在 decision_time 之后才发布。")
        return release

    @staticmethod
    def _validate_context(
        *,
        asset: DataAsset,
        contract: DataContract,
        release: AssetRelease,
        snapshot: DatasetSnapshot,
        materialization: AssetMaterialization,
        run: DataRun,
        partitions: tuple[CanonicalPartition, ...],
        previous_release: AssetRelease | None,
    ) -> None:
        if (
            snapshot.data_asset_id != asset.id
            or contract.data_asset_id != asset.id
            or int(contract.version) != snapshot.data_contract_version
            or contract.definition_hash != snapshot.data_contract_hash
        ):
            raise SnapshotResolutionError("Snapshot 与资产/契约内容身份不一致。")
        if materialization.status is not AssetMaterializationStatus.COMMITTED:
            raise SnapshotResolutionError("Snapshot 只能解析 committed Materialization。")
        try:
            validate_snapshot_references(
                snapshot,
                run=run,
                materialization=materialization,
                canonical_partition_ids=tuple(item.id for item in partitions),
            )
            validate_release_references(
                release,
                snapshot=snapshot,
                previous_release=previous_release,
            )
        except ValueError as error:
            raise SnapshotResolutionError("Release/Snapshot 引用闭合校验失败。") from error
        if (
            len(partitions) != snapshot.file_count
            or sum(item.row_count for item in partitions) != snapshot.row_count
            or sum(item.byte_size for item in partitions) != snapshot.byte_count
            or materialization.row_count != snapshot.row_count
            or materialization.byte_count != snapshot.byte_count
            or materialization.file_count != snapshot.file_count
            or materialization.schema_hash != snapshot.schema_hash
            or materialization.coverage != snapshot.coverage
            or any(
                item.data_asset_id != asset.id
                or item.data_contract_id != contract.id
                or item.asset_materialization_id != materialization.id
                or item.arrow_schema_hash != snapshot.schema_hash
                for item in partitions
            )
        ):
            raise SnapshotResolutionError("Snapshot 的分区统计、契约或 schema 已漂移。")


@dataclass(frozen=True, slots=True)
class SnapshotQueryRequest:
    receipt_id: str
    selector: SnapshotSelector
    mode: SnapshotQueryMode
    consumer_type: str
    consumer_id: str
    purpose: Purpose
    scope: DataScope
    decision_time: datetime
    semantics: Mapping[str, object]
    selected_fields: tuple[str, ...]
    limit: int
    max_scan_bytes: int = MAX_QUERY_SCAN_BYTES

    def __post_init__(self) -> None:
        _validate_uuid(self.receipt_id, field_name="snapshot_query.receipt_id")
        if not isinstance(self.selector, SnapshotSelector):
            raise TypeError("snapshot_query.selector 必须是 SnapshotSelector。")
        if not isinstance(self.mode, SnapshotQueryMode):
            raise TypeError("snapshot_query.mode 必须是 SnapshotQueryMode。")
        for field_name in ("consumer_type", "consumer_id"):
            value = getattr(self, field_name)
            if (
                not isinstance(value, str)
                or len(value) > (64 if field_name == "consumer_type" else 256)
                or _CONSUMER_PATTERN.fullmatch(value) is None
            ):
                raise ValueError(f"snapshot_query.{field_name} 必须是稳定消费者引用。")
        if not isinstance(self.purpose, Purpose):
            raise TypeError("snapshot_query.purpose 必须是 Purpose。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("snapshot_query.scope 必须是 DataScope。")
        _validate_aware(self.decision_time, field_name="snapshot_query.decision_time")
        semantics = freeze_non_secret_json(
            self.semantics,
            field="snapshot_query.semantics",
        )
        if not semantics:
            raise ValueError("snapshot_query.semantics 不能为空。")
        object.__setattr__(self, "semantics", semantics)
        fields = tuple(self.selected_fields)
        if (
            not fields
            or len(fields) > MAX_QUERY_FIELDS
            or len(fields) != len(set(fields))
            or any(
                not isinstance(name, str)
                or len(name) > 128
                or re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", name) is None
                for name in fields
            )
        ):
            raise ValueError("selected_fields 必须是 1..64 个无重复受控字段名。")
        object.__setattr__(self, "selected_fields", fields)
        if (
            isinstance(self.limit, bool)
            or not isinstance(self.limit, int)
            or not 1 <= self.limit <= MAX_QUERY_ROWS
        ):
            raise ValueError(f"limit 必须在 1 到 {MAX_QUERY_ROWS} 之间。")
        if (
            isinstance(self.max_scan_bytes, bool)
            or not isinstance(self.max_scan_bytes, int)
            or not 1 <= self.max_scan_bytes <= MAX_QUERY_SCAN_BYTES
        ):
            raise ValueError(f"max_scan_bytes 必须在 1 到 {MAX_QUERY_SCAN_BYTES} 之间。")


@dataclass(frozen=True, slots=True)
class SnapshotQueryData:
    table: pa.Table = field(repr=False)
    truncated: bool
    scanned_bytes: int
    partition_count: int
    findings: tuple[Mapping[str, object], ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.table, pa.Table):
            raise TypeError("snapshot_query_data.table 必须是 pyarrow.Table。")
        if not isinstance(self.truncated, bool):
            raise TypeError("snapshot_query_data.truncated 必须是 bool。")
        for field_name in ("scanned_bytes", "partition_count"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"snapshot_query_data.{field_name} 必须是非负整数。")
        object.__setattr__(
            self,
            "findings",
            tuple(
                freeze_non_secret_json(item, field="snapshot_query_data.findings")
                for item in self.findings
            ),
        )


class SnapshotQueryPort(Protocol):
    def query(
        self,
        resolved: ResolvedSnapshot,
        request: SnapshotQueryRequest,
    ) -> SnapshotQueryData: ...


class PointInTimeQueryPort(Protocol):
    def query(
        self,
        resolved: ResolvedSnapshot,
        request: SnapshotQueryRequest,
    ) -> SnapshotQueryData: ...


@dataclass(frozen=True, slots=True)
class ResolvedQueryVersion:
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    snapshot_id: str
    release_id: str
    release_channel: ReleaseChannel
    release_generation: int
    manifest_hash: ContentHash


@dataclass(frozen=True, slots=True)
class DataQueryResult:
    table: pa.Table = field(repr=False)
    version: ResolvedQueryVersion
    signed_receipt: SignedQueryReceipt
    scanned_bytes: int
    partition_count: int


def arrow_table_hash(table: pa.Table) -> ContentHash:
    """按无 schema metadata、合并 chunk 的 Arrow IPC 计算确定性结果摘要。"""

    canonical = table.combine_chunks().replace_schema_metadata(None)
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, canonical.schema) as writer:
        writer.write_table(canonical)
    return ContentHash(f"sha256:{hashlib.sha256(sink.getvalue().to_pybytes()).hexdigest()}")


class UnifiedDataQueryService:
    """解析一次固定版本，执行有界查询，并生成同一版本的签名消费凭据。"""

    def __init__(
        self,
        *,
        resolver: SnapshotResolver,
        snapshot_query_port: SnapshotQueryPort,
        point_in_time_query_port: PointInTimeQueryPort,
        consumption_recorder: QueryConsumptionRecorder,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._resolver = resolver
        self._snapshot_query_port = snapshot_query_port
        self._point_in_time_query_port = point_in_time_query_port
        self._consumption_recorder = consumption_recorder
        self._clock = clock or (lambda: datetime.now(UTC))

    def query(self, request: SnapshotQueryRequest) -> DataQueryResult:
        resolved = self._resolver.resolve(
            request.selector,
            decision_time=request.decision_time,
        )
        if (
            request.purpose in {Purpose.RISK, Purpose.PERFORMANCE, Purpose.TRADING}
            and resolved.release.channel is not ReleaseChannel.PRODUCTION
        ):
            raise QueryPolicyError("risk/performance/trading 查询只能读取 production Release。")
        if resolved.release.channel is ReleaseChannel.PRODUCTION and resolved.snapshot.degraded:
            raise QueryPolicyError("production 查询不能读取 degraded Snapshot。")
        port: SnapshotQueryPort | PointInTimeQueryPort = (
            self._point_in_time_query_port
            if request.mode is SnapshotQueryMode.POINT_IN_TIME
            else self._snapshot_query_port
        )
        data = port.query(resolved, request)
        if data.table.num_rows > request.limit:
            raise QueryExecutionError("查询端口返回行数超过已声明 limit。")
        completed_at = self._clock()
        _validate_aware(completed_at, field_name="query.completed_at")
        if completed_at < request.decision_time:
            raise QueryExecutionError("查询完成时间不能早于 decision_time。")
        result_hash = arrow_table_hash(data.table)
        recorded = self._consumption_recorder.record(
            RecordQueryConsumptionRequest(
                receipt_id=request.receipt_id,
                release_id=resolved.release.id,
                consumer_type=request.consumer_type,
                consumer_id=request.consumer_id,
                purpose=request.purpose,
                scope=request.scope,
                decision_time=request.decision_time,
                semantics={
                    **dict(request.semantics),
                    "query_mode": request.mode.value,
                },
                selected_fields=request.selected_fields,
                result_row_count=data.table.num_rows,
                result_truncated=data.truncated,
                result_hash=result_hash,
                quality_findings=data.findings,
                completed_at=completed_at,
            )
        )
        manifest_hash = resolved.snapshot.manifest_hash
        if manifest_hash is None:
            raise SnapshotResolutionError("DatasetSnapshot 缺少 manifest_hash。")
        return DataQueryResult(
            table=data.table,
            version=ResolvedQueryVersion(
                data_asset_id=resolved.asset.id,
                data_contract_id=resolved.contract.id,
                data_contract_version=int(resolved.contract.version),
                snapshot_id=resolved.snapshot.id,
                release_id=resolved.release.id,
                release_channel=resolved.release.channel,
                release_generation=resolved.release.generation,
                manifest_hash=manifest_hash,
            ),
            signed_receipt=recorded.signed_receipt,
            scanned_bytes=data.scanned_bytes,
            partition_count=data.partition_count,
        )
