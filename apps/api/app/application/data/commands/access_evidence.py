"""Snapshot 血缘事件与签名 QueryReceipt 的应用内核。"""

from __future__ import annotations

import base64
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol
from uuid import UUID, uuid5

from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPersistenceError,
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data.canonical import (
    ContentHash,
    canonical_json_bytes,
    stable_hash,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.lineage import (
    LineageDatasetKind,
    LineageDatasetRef,
    LineageEvent,
    LineageEventType,
    QueryReceipt,
    lineage_job_name,
    validate_lineage_event_references,
    validate_query_receipt_references,
)
from app.domain.data.materialization_facts import (
    CanonicalInputKind,
    CanonicalPartition,
    ExtractionEvent,
    ExtractionResult,
    RawObject,
)
from app.domain.data.releases import (
    AssetRelease,
    DatasetSnapshot,
    validate_snapshot_references,
)
from app.domain.data.runs import DataRun
from app.domain.data.scope import DataScope, Purpose, ReleaseChannel
from app.domain.data.sources import Source, SourceStream

_KEY_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]*")
_SIGNATURE_PATTERN = re.compile(r"[A-Za-z0-9_-]{86}")
_OPENLINEAGE_SCHEMA_URL = "https://openlineage.io/spec/2-0-2/OpenLineage.json"
_PRODUCTION_PURPOSES = frozenset(
    {
        Purpose.RISK,
        Purpose.PERFORMANCE,
        Purpose.TRADING,
    }
)


class AccessEvidenceError(RuntimeError):
    """血缘和查询消费证据应用错误的稳定基类。"""


class LineageResolutionError(AccessEvidenceError):
    """Snapshot 血缘事实缺失、漂移、越界或形成循环。"""


class LineagePersistenceError(AccessEvidenceError):
    """LineageEvent 尚未形成数据库可见事实。"""


class QueryReceiptContextError(AccessEvidenceError):
    """查询结果与 Release、Snapshot 或消费上下文不一致。"""


class QueryReceiptPersistenceError(AccessEvidenceError):
    """正式 QueryReceipt 尚未形成数据库可见事实。"""


class QueryReceiptIdempotencyConflictError(AccessEvidenceError):
    """receipt_id 已被不同查询或消费结果占用。"""


class ReceiptSignatureError(AccessEvidenceError):
    """QueryReceipt 签名或验证失败。"""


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


def _manifest_hash(snapshot: DatasetSnapshot) -> ContentHash:
    if snapshot.manifest_hash is None:
        raise LineageResolutionError("DatasetSnapshot 缺少 manifest_hash。")
    return snapshot.manifest_hash


@dataclass(frozen=True, slots=True)
class SnapshotLineageRead:
    """一个 Snapshot 的有界、typed、可反查血缘摘要。"""

    snapshot_id: str
    target_run_id: str
    run_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    source_stream_ids: tuple[str, ...]
    extraction_event_ids: tuple[str, ...]
    raw_object_ids: tuple[str, ...]
    canonical_partition_ids: tuple[str, ...]
    input_snapshot_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RecordSnapshotLineageResult:
    lineage: SnapshotLineageRead
    event: LineageEvent
    idempotent_replay: bool


@dataclass(slots=True)
class _ResolvedLineage:
    root_snapshot: DatasetSnapshot
    target_run_id: str
    materialization_definition_id: str
    runs: dict[str, DataRun] = field(default_factory=dict)
    sources: dict[str, Source] = field(default_factory=dict)
    source_streams: dict[str, SourceStream] = field(default_factory=dict)
    extractions: dict[str, ExtractionEvent] = field(default_factory=dict)
    raw_objects: dict[str, RawObject] = field(default_factory=dict)
    canonical_partitions: dict[str, CanonicalPartition] = field(default_factory=dict)
    input_snapshots: dict[str, DatasetSnapshot] = field(default_factory=dict)
    root_partitions: tuple[CanonicalPartition, ...] = ()

    def read(self) -> SnapshotLineageRead:
        return SnapshotLineageRead(
            snapshot_id=self.root_snapshot.id,
            target_run_id=self.target_run_id,
            run_ids=tuple(sorted(self.runs)),
            source_ids=tuple(sorted(self.sources)),
            source_stream_ids=tuple(sorted(self.source_streams)),
            extraction_event_ids=tuple(sorted(self.extractions)),
            raw_object_ids=tuple(sorted(self.raw_objects)),
            canonical_partition_ids=tuple(sorted(self.canonical_partitions)),
            input_snapshot_ids=tuple(sorted(self.input_snapshots)),
        )


class SnapshotLineageRecorder:
    """从权威事实重建完整 Snapshot 血缘并追加 COMPLETE LineageEvent。"""

    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        producer: str = "urn:wealth-quant:data-platform",
        job_namespace: str = "wealth-quant/data-platform",
        max_nodes: int = 10_000,
        clock: Callable[[], datetime],
    ) -> None:
        if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or max_nodes < 1:
            raise ValueError("max_nodes 必须是正整数。")
        self._uow_factory = uow_factory
        self._producer = producer
        self._job_namespace = job_namespace
        self._max_nodes = max_nodes
        self._clock = clock

    def inspect(self, snapshot_id: str) -> SnapshotLineageRead:
        _validate_uuid(snapshot_id, field_name="snapshot_id")
        with self._uow_factory() as uow:
            return self._resolve(uow, snapshot_id).read()

    def record(self, snapshot_id: str) -> RecordSnapshotLineageResult:
        _validate_uuid(snapshot_id, field_name="snapshot_id")
        event_id = str(uuid5(UUID(snapshot_id), "snapshot-lineage-complete-v1"))
        try:
            with self._uow_factory() as uow:
                resolved = self._resolve(uow, snapshot_id)
                event = self._build_event(resolved)
                existing = uow.lineage_events.get(event_id)
                if existing is not None:
                    if existing.event_hash != event.event_hash:
                        raise LineagePersistenceError("确定性 LineageEvent ID 已被不同内容占用。")
                    return RecordSnapshotLineageResult(
                        lineage=resolved.read(),
                        event=existing,
                        idempotent_replay=True,
                    )
                validate_lineage_event_references(
                    event,
                    run=resolved.runs[resolved.target_run_id],
                )
                uow.lineage_events.append(event)
                uow.commit()
            return RecordSnapshotLineageResult(
                lineage=resolved.read(),
                event=event,
                idempotent_replay=False,
            )
        except DataPersistenceError as error:
            replay = self._load_replay(event_id, snapshot_id)
            if replay is not None:
                return replay
            raise LineagePersistenceError(
                "LineageEvent 数据库事实尚不可见，可按同一 Snapshot 安全重试。"
            ) from error

    def _load_replay(
        self,
        event_id: str,
        snapshot_id: str,
    ) -> RecordSnapshotLineageResult | None:
        with self._uow_factory() as uow:
            existing = uow.lineage_events.get(event_id)
            if existing is None:
                return None
            resolved = self._resolve(uow, snapshot_id)
            expected = self._build_event(resolved)
        if existing.event_hash != expected.event_hash:
            raise LineagePersistenceError("确定性 LineageEvent ID 已被不同内容占用。")
        return RecordSnapshotLineageResult(
            lineage=resolved.read(),
            event=existing,
            idempotent_replay=True,
        )

    def _resolve(
        self,
        uow: DataPlatformUnitOfWork,
        snapshot_id: str,
    ) -> _ResolvedLineage:
        root = uow.dataset_snapshots.get(snapshot_id)
        if root is None:
            raise LineageResolutionError("DatasetSnapshot 不存在。")
        resolved = _ResolvedLineage(
            root_snapshot=root,
            target_run_id=root.created_by_run_id,
            materialization_definition_id=root.materialization_definition_id,
        )
        visiting: set[str] = set()
        visited: set[str] = set()
        self._visit_snapshot(
            uow=uow,
            snapshot=root,
            resolved=resolved,
            visiting=visiting,
            visited=visited,
            is_root=True,
        )
        return resolved

    def _visit_snapshot(
        self,
        *,
        uow: DataPlatformUnitOfWork,
        snapshot: DatasetSnapshot,
        resolved: _ResolvedLineage,
        visiting: set[str],
        visited: set[str],
        is_root: bool,
    ) -> None:
        if snapshot.id in visited:
            return
        if snapshot.id in visiting:
            raise LineageResolutionError("DatasetSnapshot 输入图形成循环。")
        visiting.add(snapshot.id)
        run = uow.data_runs.get(snapshot.created_by_run_id)
        materialization = uow.asset_materializations.get(snapshot.asset_materialization_id)
        if run is None or materialization is None:
            raise LineageResolutionError("Snapshot 引用的 Run 或 AssetMaterialization 不存在。")
        partitions: list[CanonicalPartition] = []
        for partition_id in snapshot.canonical_partition_ids:
            partition = uow.canonical_partitions.get(partition_id)
            if partition is None:
                raise LineageResolutionError("Snapshot manifest 引用的 CanonicalPartition 不存在。")
            partitions.append(partition)
            resolved.canonical_partitions[partition.id] = partition
            self._resolve_partition_inputs(
                uow=uow,
                partition=partition,
                resolved=resolved,
                visiting=visiting,
                visited=visited,
            )
        validate_snapshot_references(
            snapshot,
            run=run,
            materialization=materialization,
            canonical_partition_ids=tuple(item.id for item in partitions),
        )
        resolved.runs[run.id] = run
        if is_root:
            resolved.root_partitions = tuple(sorted(partitions, key=lambda item: item.id))
        visiting.remove(snapshot.id)
        visited.add(snapshot.id)
        self._enforce_budget(resolved)

    def _resolve_partition_inputs(
        self,
        *,
        uow: DataPlatformUnitOfWork,
        partition: CanonicalPartition,
        resolved: _ResolvedLineage,
        visiting: set[str],
        visited: set[str],
    ) -> None:
        provenance_pairs = self._resolve_provenance(uow, partition, resolved)
        for input_ref in partition.inputs:
            if input_ref.kind is CanonicalInputKind.RAW_OBJECT:
                raw_object = uow.raw_objects.get(input_ref.object_id)
                if raw_object is None or raw_object.sha256 != input_ref.content_hash:
                    raise LineageResolutionError(
                        "CanonicalPartition 引用的 RawObject 不存在或内容 hash 漂移。"
                    )
                events = tuple(
                    event
                    for event in uow.extraction_events.list_for_raw_object(raw_object.id)
                    if event.result is ExtractionResult.SUCCEEDED
                    and (event.source_id, event.source_stream_id) in provenance_pairs
                )
                if not events:
                    raise LineageResolutionError(
                        "RawObject 缺少与 canonical 来源一致的成功 ExtractionEvent。"
                    )
                resolved.raw_objects[raw_object.id] = raw_object
                for event in events:
                    resolved.extractions[event.id] = event
                continue
            upstream = uow.dataset_snapshots.get(input_ref.object_id)
            if upstream is None or _manifest_hash(upstream) != input_ref.content_hash:
                raise LineageResolutionError(
                    "CanonicalPartition 引用的上游 Snapshot 不存在或 hash 漂移。"
                )
            resolved.input_snapshots[upstream.id] = upstream
            self._visit_snapshot(
                uow=uow,
                snapshot=upstream,
                resolved=resolved,
                visiting=visiting,
                visited=visited,
                is_root=False,
            )
        self._enforce_budget(resolved)

    @staticmethod
    def _resolve_provenance(
        uow: DataPlatformUnitOfWork,
        partition: CanonicalPartition,
        resolved: _ResolvedLineage,
    ) -> set[tuple[str, str]]:
        pairs: set[tuple[str, str]] = set()
        for item in partition.source_provenance:
            source_id = item.get("source_id")
            source_stream_id = item.get("source_stream_id")
            connector_code = item.get("connector_code")
            connector_revision = item.get("connector_revision")
            if (
                not isinstance(source_id, str)
                or not isinstance(source_stream_id, str)
                or not isinstance(connector_code, str)
                or isinstance(connector_revision, bool)
                or not isinstance(connector_revision, int)
            ):
                raise LineageResolutionError(
                    "CanonicalPartition source_provenance 缺少 typed 来源身份。"
                )
            source = uow.sources.get(source_id)
            stream = uow.source_streams.get(source_stream_id)
            if (
                source is None
                or stream is None
                or stream.source_id != source.id
                or source.connector_code.value != connector_code
                or stream.connector_code.value != connector_code
                or source.connector_revision != connector_revision
                or stream.connector_revision != connector_revision
            ):
                raise LineageResolutionError(
                    "CanonicalPartition 来源身份未闭合到实际 Source/SourceStream。"
                )
            resolved.sources[source.id] = source
            resolved.source_streams[stream.id] = stream
            pairs.add((source.id, stream.id))
        if not pairs:
            raise LineageResolutionError("CanonicalPartition 缺少来源血缘。")
        return pairs

    def _enforce_budget(self, resolved: _ResolvedLineage) -> None:
        node_count = sum(
            len(values)
            for values in (
                resolved.runs,
                resolved.sources,
                resolved.source_streams,
                resolved.extractions,
                resolved.raw_objects,
                resolved.canonical_partitions,
                resolved.input_snapshots,
            )
        )
        if node_count > self._max_nodes:
            raise LineageResolutionError(f"Snapshot 血缘超过 {self._max_nodes} 个节点上限。")

    def _build_event(self, resolved: _ResolvedLineage) -> LineageEvent:
        snapshot = resolved.root_snapshot
        inputs = (
            *(
                self._source_stream_ref(stream, resolved)
                for stream in resolved.source_streams.values()
            ),
            *(self._raw_object_ref(raw, resolved) for raw in resolved.raw_objects.values()),
            *(self._snapshot_ref(item) for item in resolved.input_snapshots.values()),
        )
        outputs = (
            *(self._canonical_ref(item) for item in resolved.root_partitions),
            self._snapshot_ref(snapshot),
        )
        event = LineageEvent(
            id=str(
                uuid5(
                    UUID(snapshot.id),
                    "snapshot-lineage-complete-v1",
                )
            ),
            event_type=LineageEventType.COMPLETE,
            event_time=snapshot.created_at,
            producer=self._producer,
            schema_url=_OPENLINEAGE_SCHEMA_URL,
            job_namespace=self._job_namespace,
            job_name=lineage_job_name(
                snapshot.data_asset_id,
                snapshot.materialization_definition_id,
            ),
            run_id=snapshot.created_by_run_id,
            data_asset_id=snapshot.data_asset_id,
            data_contract_id=snapshot.data_contract_id,
            materialization_definition_id=snapshot.materialization_definition_id,
            inputs=tuple(inputs),
            outputs=tuple(outputs),
            job_facets={
                "jobType": {
                    "processingType": "BATCH",
                    "integration": "WEALTH_QUANT_DATA_PLATFORM",
                },
                "materialization": {
                    "code": snapshot.materialization_code.value,
                    "version": snapshot.materialization_version,
                    "definition_hash": snapshot.materialization_definition_hash,
                },
            },
            run_facets={
                "scope": {
                    "scope_hash": stable_hash(snapshot.coverage),
                },
                "snapshot": {
                    "snapshot_id": snapshot.id,
                    "manifest_hash": _manifest_hash(snapshot),
                    "degraded": snapshot.degraded,
                },
                "transitive_run_ids": tuple(sorted(resolved.runs)),
            },
            created_at=self._clock(),
        )
        if event.created_at < event.event_time:
            raise LineageResolutionError("LineageEvent 记录时间不能早于 Snapshot 创建时间。")
        return event

    @staticmethod
    def _source_stream_ref(
        stream: SourceStream,
        resolved: _ResolvedLineage,
    ) -> LineageDatasetRef:
        extraction_ids = tuple(
            sorted(
                event.id
                for event in resolved.extractions.values()
                if event.source_stream_id == stream.id
            )
        )
        return LineageDatasetRef(
            namespace="wealth-quant/data-platform",
            name=f"source_stream/{stream.id}",
            kind=LineageDatasetKind.SOURCE_STREAM,
            internal_id=stream.id,
            data_asset_id=None,
            facets={
                "source": {
                    "source_id": stream.source_id,
                    "source_key": stream.source_key.value,
                    "stream_key": stream.stream_key.value,
                    "connector_code": stream.connector_code.value,
                    "connector_revision": stream.connector_revision,
                },
                "extraction_event_ids": extraction_ids,
            },
        )

    @staticmethod
    def _raw_object_ref(
        raw: RawObject,
        resolved: _ResolvedLineage,
    ) -> LineageDatasetRef:
        extraction_ids = tuple(
            sorted(
                event.id for event in resolved.extractions.values() if event.raw_object_id == raw.id
            )
        )
        return LineageDatasetRef(
            namespace="wealth-quant/data-platform",
            name=f"raw_object/{raw.id}",
            kind=LineageDatasetKind.RAW_OBJECT,
            internal_id=raw.id,
            data_asset_id=None,
            facets={
                "content": {
                    "sha256": raw.sha256,
                    "media_type": raw.media_type,
                    "content_encoding": raw.content_encoding,
                    "byte_size": raw.byte_size,
                },
                "extraction_event_ids": extraction_ids,
            },
        )

    @staticmethod
    def _canonical_ref(partition: CanonicalPartition) -> LineageDatasetRef:
        return LineageDatasetRef(
            namespace="wealth-quant/data-platform",
            name=f"canonical_partition/{partition.id}",
            kind=LineageDatasetKind.CANONICAL_PARTITION,
            internal_id=partition.id,
            data_asset_id=partition.data_asset_id,
            facets={
                "schema": {"arrow_schema_hash": partition.arrow_schema_hash},
                "version": {
                    "file_hash": partition.file_hash,
                    "input_hash": partition.input_hash,
                },
                "statistics": {
                    "row_count": partition.row_count,
                    "byte_size": partition.byte_size,
                },
                "quality": partition.quality_summary,
            },
        )

    @staticmethod
    def _snapshot_ref(snapshot: DatasetSnapshot) -> LineageDatasetRef:
        return LineageDatasetRef(
            namespace="wealth-quant/data-platform",
            name=f"dataset_snapshot/{snapshot.id}",
            kind=LineageDatasetKind.DATASET_SNAPSHOT,
            internal_id=snapshot.id,
            data_asset_id=snapshot.data_asset_id,
            facets={
                "schema": {"schema_hash": snapshot.schema_hash},
                "version": {
                    "manifest_hash": _manifest_hash(snapshot),
                    "contract_version": snapshot.data_contract_version,
                },
                "statistics": {
                    "row_count": snapshot.row_count,
                    "byte_count": snapshot.byte_count,
                    "file_count": snapshot.file_count,
                },
                "quality": snapshot.quality_summary,
                "degraded": snapshot.degraded,
            },
        )


class ReceiptSignatureAlgorithm(StrEnum):
    ED25519 = "Ed25519"


@dataclass(frozen=True, slots=True)
class ReceiptSignature:
    algorithm: ReceiptSignatureAlgorithm
    key_id: str
    signed_payload_hash: ContentHash
    signed_at: datetime
    signature: str

    def __post_init__(self) -> None:
        if not isinstance(self.algorithm, ReceiptSignatureAlgorithm):
            raise TypeError("algorithm 必须是 ReceiptSignatureAlgorithm。")
        if (
            not isinstance(self.key_id, str)
            or len(self.key_id) > 160
            or _KEY_ID_PATTERN.fullmatch(self.key_id) is None
        ):
            raise ValueError("key_id 必须是长度不超过 160 的稳定密钥引用。")
        if not isinstance(self.signed_payload_hash, ContentHash):
            raise TypeError("signed_payload_hash 必须是 ContentHash。")
        _validate_aware(self.signed_at, field_name="signed_at")
        if (
            not isinstance(self.signature, str)
            or _SIGNATURE_PATTERN.fullmatch(self.signature) is None
        ):
            raise ValueError("signature 必须是无 padding 的 Ed25519 base64url。")

    def payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "version": 1,
                "algorithm": self.algorithm,
                "key_id": self.key_id,
                "signed_payload_hash": self.signed_payload_hash,
                "signed_at": self.signed_at,
            }
        )


@dataclass(frozen=True, slots=True)
class SignedQueryReceipt:
    receipt: QueryReceipt
    signature: ReceiptSignature

    def __post_init__(self) -> None:
        receipt_hash = self.receipt.receipt_hash
        if receipt_hash is None or self.signature.signed_payload_hash != receipt_hash:
            raise ReceiptSignatureError("签名 payload hash 与 QueryReceipt.receipt_hash 不一致。")


class QueryReceiptSignatureVerifier(Protocol):
    def verify(self, signed: SignedQueryReceipt) -> bool: ...


class QueryReceiptSigner(QueryReceiptSignatureVerifier, Protocol):
    def sign(
        self,
        receipt: QueryReceipt,
        *,
        signed_at: datetime,
    ) -> SignedQueryReceipt: ...


class QueryReceiptPersistence(StrEnum):
    PERSISTED = "persisted"
    EPHEMERAL_PREVIEW = "ephemeral_preview"


@dataclass(frozen=True, slots=True)
class QueryReceiptPersistencePolicy:
    preview_consumer_types: frozenset[str] = frozenset({"data_preview", "agent_preview"})

    def resolve(
        self,
        *,
        consumer_type: str,
        purpose: Purpose,
    ) -> QueryReceiptPersistence:
        if consumer_type in self.preview_consumer_types:
            if purpose is not Purpose.RESEARCH:
                raise QueryReceiptContextError("临时预览只允许 research purpose。")
            return QueryReceiptPersistence.EPHEMERAL_PREVIEW
        return QueryReceiptPersistence.PERSISTED


@dataclass(frozen=True, slots=True)
class RecordQueryConsumptionRequest:
    receipt_id: str
    release_id: str
    consumer_type: str
    consumer_id: str
    purpose: Purpose
    scope: DataScope
    decision_time: datetime
    semantics: Mapping[str, object]
    selected_fields: tuple[str, ...]
    result_row_count: int
    result_truncated: bool
    result_hash: ContentHash
    quality_findings: tuple[Mapping[str, object], ...]
    completed_at: datetime

    def __post_init__(self) -> None:
        _validate_uuid(self.receipt_id, field_name="receipt_id")
        _validate_uuid(self.release_id, field_name="release_id")
        if not isinstance(self.purpose, Purpose):
            raise TypeError("purpose 必须是 Purpose。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("scope 必须是 DataScope。")
        _validate_aware(self.decision_time, field_name="decision_time")
        _validate_aware(self.completed_at, field_name="completed_at")
        if self.completed_at < self.decision_time:
            raise ValueError("completed_at 不能早于 decision_time。")
        if (
            isinstance(self.result_row_count, bool)
            or not isinstance(self.result_row_count, int)
            or self.result_row_count < 0
        ):
            raise ValueError("result_row_count 必须是非负整数。")
        if not isinstance(self.result_truncated, bool):
            raise TypeError("result_truncated 必须是 bool。")
        if not isinstance(self.result_hash, ContentHash):
            raise TypeError("result_hash 必须是 ContentHash。")
        object.__setattr__(
            self,
            "semantics",
            freeze_non_secret_json(
                self.semantics,
                field="query_consumption.semantics",
            ),
        )
        object.__setattr__(
            self,
            "quality_findings",
            tuple(
                freeze_non_secret_json(
                    item,
                    field="query_consumption.quality_findings",
                )
                for item in self.quality_findings
            ),
        )


@dataclass(frozen=True, slots=True)
class RecordQueryConsumptionResult:
    signed_receipt: SignedQueryReceipt
    persistence: QueryReceiptPersistence
    idempotent_replay: bool


class QueryConsumptionRecorder:
    """从实际 Release/Snapshot 构造、签名并按政策追加 QueryReceipt。"""

    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        signer: QueryReceiptSigner,
        persistence_policy: QueryReceiptPersistencePolicy | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._signer = signer
        self._persistence_policy = persistence_policy or QueryReceiptPersistencePolicy()

    def record(
        self,
        request: RecordQueryConsumptionRequest,
    ) -> RecordQueryConsumptionResult:
        persistence = self._persistence_policy.resolve(
            consumer_type=request.consumer_type,
            purpose=request.purpose,
        )
        try:
            with self._uow_factory() as uow:
                existing = uow.query_receipts.get(request.receipt_id)
                release = uow.asset_releases.get(request.release_id)
                if release is None:
                    raise QueryReceiptContextError("AssetRelease 不存在。")
                snapshot = uow.dataset_snapshots.get(release.snapshot_id)
                if snapshot is None:
                    raise QueryReceiptContextError("AssetRelease 引用的 Snapshot 不存在。")
                receipt = self._build_receipt(
                    request=request,
                    snapshot=snapshot,
                    release=release,
                )
                if existing is not None:
                    if existing != receipt:
                        raise QueryReceiptIdempotencyConflictError(
                            "receipt_id 已被不同查询或结果占用。"
                        )
                    signed = self._signer.sign(
                        existing,
                        signed_at=request.completed_at,
                    )
                    return RecordQueryConsumptionResult(
                        signed_receipt=signed,
                        persistence=QueryReceiptPersistence.PERSISTED,
                        idempotent_replay=True,
                    )
                if persistence is QueryReceiptPersistence.PERSISTED:
                    uow.query_receipts.append(receipt)
                    uow.commit()
            signed = self._signer.sign(
                receipt,
                signed_at=request.completed_at,
            )
            return RecordQueryConsumptionResult(
                signed_receipt=signed,
                persistence=persistence,
                idempotent_replay=False,
            )
        except QueryReceiptIdempotencyConflictError:
            raise
        except DataConcurrencyError as error:
            replay = self._load_replay(request)
            if replay is not None:
                return replay
            raise QueryReceiptIdempotencyConflictError(
                "QueryReceipt 内容身份已被并发查询占用。"
            ) from error
        except DataPersistenceError as error:
            replay = self._load_replay(request)
            if replay is not None:
                return replay
            raise QueryReceiptPersistenceError(
                "正式 QueryReceipt 尚不可见，可按同一 receipt_id 安全重试。"
            ) from error

    def _load_replay(
        self,
        request: RecordQueryConsumptionRequest,
    ) -> RecordQueryConsumptionResult | None:
        with self._uow_factory() as uow:
            existing = uow.query_receipts.get(request.receipt_id)
            if existing is None:
                return None
            release = uow.asset_releases.get(request.release_id)
            snapshot = None if release is None else uow.dataset_snapshots.get(release.snapshot_id)
        if release is None or snapshot is None:
            raise QueryReceiptContextError("已持久化 QueryReceipt 的 Release/Snapshot 上下文缺失。")
        expected = self._build_receipt(
            request=request,
            snapshot=snapshot,
            release=release,
        )
        if existing != expected:
            raise QueryReceiptIdempotencyConflictError("receipt_id 已被不同查询或结果占用。")
        return RecordQueryConsumptionResult(
            signed_receipt=self._signer.sign(
                existing,
                signed_at=request.completed_at,
            ),
            persistence=QueryReceiptPersistence.PERSISTED,
            idempotent_replay=True,
        )

    @staticmethod
    def _build_receipt(
        *,
        request: RecordQueryConsumptionRequest,
        snapshot: DatasetSnapshot,
        release: AssetRelease,
    ) -> QueryReceipt:
        if request.decision_time < release.published_at:
            raise QueryReceiptContextError("decision_time 不能早于 AssetRelease 发布时间。")
        if (
            request.purpose in _PRODUCTION_PURPOSES
            and release.channel is not ReleaseChannel.PRODUCTION
        ):
            raise QueryReceiptContextError("risk/performance/trading 必须冻结 production Release。")
        if release.channel is ReleaseChannel.PRODUCTION and snapshot.degraded:
            raise QueryReceiptContextError("production QueryReceipt 不能引用 degraded Snapshot。")
        if not QueryConsumptionRecorder._scope_within(
            request.scope,
            snapshot.coverage,
        ):
            raise QueryReceiptContextError("查询 scope 超出 DatasetSnapshot coverage。")
        manifest_hash = _manifest_hash(snapshot)
        if release.release_hash is None:
            raise QueryReceiptContextError("AssetRelease 缺少 release_hash。")
        receipt = QueryReceipt(
            id=request.receipt_id,
            consumer_type=request.consumer_type,
            consumer_id=request.consumer_id,
            purpose=request.purpose,
            data_asset_id=snapshot.data_asset_id,
            data_contract_id=snapshot.data_contract_id,
            data_contract_version=snapshot.data_contract_version,
            snapshot_id=snapshot.id,
            release_id=release.id,
            release_channel=release.channel,
            release_generation=release.generation,
            release_hash=release.release_hash,
            scope=request.scope,
            decision_time=request.decision_time,
            semantics=request.semantics,
            selected_fields=request.selected_fields,
            manifest_hash=manifest_hash,
            result_row_count=request.result_row_count,
            result_truncated=request.result_truncated,
            result_hash=request.result_hash,
            quality_findings=(
                {
                    "kind": "snapshot_quality_summary",
                    "summary": snapshot.quality_summary,
                },
                *request.quality_findings,
            ),
            degraded=snapshot.degraded,
            fallback_details=snapshot.fallback_details,
            created_at=request.completed_at,
        )
        validate_query_receipt_references(
            receipt,
            snapshot=snapshot,
            release=release,
        )
        return receipt

    @staticmethod
    def _scope_within(requested: DataScope, available: DataScope) -> bool:
        if (
            requested.time_range.start < available.time_range.start
            or requested.time_range.end > available.time_range.end
        ):
            return False
        if available.partitions and not set(requested.partitions).issubset(available.partitions):
            return False
        if available.entity_ids and not set(requested.entity_ids).issubset(available.entity_ids):
            return False
        return True


def receipt_signature_payload(
    *,
    receipt_hash: ContentHash,
    algorithm: ReceiptSignatureAlgorithm,
    key_id: str,
    signed_at: datetime,
) -> bytes:
    """跨实现统一的 QueryReceipt 签名正文。"""

    return canonical_json_bytes(
        {
            "version": 1,
            "algorithm": algorithm,
            "key_id": key_id,
            "signed_payload_hash": receipt_hash,
            "signed_at": signed_at,
        }
    )


def encode_ed25519_signature(value: bytes) -> str:
    """输出无 padding base64url；64-byte Ed25519 signature 固定为 86 字符。"""

    if len(value) != 64:
        raise ReceiptSignatureError("Ed25519 signature 必须是 64 bytes。")
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")
