"""查询、受审导出与 typed lineage 的 HTTP 无关应用边界。"""

from __future__ import annotations

import base64
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from uuid import uuid4

from app.application.data.catalog_access import CatalogPrincipal
from app.application.data.commands.access_evidence import (
    AccessEvidenceError,
    LineageResolutionError,
    QueryReceiptContextError,
    QueryReceiptIdempotencyConflictError,
    QueryReceiptPersistenceError,
    ReceiptSignature,
    ReceiptSignatureError,
    SignedQueryReceipt,
    SnapshotLineageRead,
    SnapshotLineageRecorder,
)
from app.application.data.exports import (
    AssetExportError,
    AssetExportFormat,
    AssetExportPolicyError,
    AssetExportPort,
    AssetExportRequest,
    AssetExportStorageError,
)
from app.application.data.querying import (
    DataQueryError,
    DataQueryResult,
    QueryExecutionError,
    QueryPolicyError,
    SnapshotQueryMode,
    SnapshotQueryRequest,
    SnapshotResolutionError,
    SnapshotSelector,
    UnifiedDataQueryService,
)
from app.application.data.unit_of_work import (
    DataPersistenceError,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AssetKey,
    DataScope,
    LineageDatasetKind,
    LineageEvent,
    PartitionKey,
    Purpose,
    QueryReceipt,
    ReleaseChannel,
    TimeRange,
)

MAX_PREVIEW_ROWS = 1_000
DEFAULT_PREVIEW_ROWS = 100
MAX_PREVIEW_SCAN_BYTES = 256 * 1024 * 1024
DEFAULT_PREVIEW_SCAN_BYTES = 64 * 1024 * 1024
MAX_EXPORT_ROWS = 100_000
DEFAULT_EXPORT_ROWS = 10_000
MAX_EXPORT_BYTES = 512 * 1024 * 1024
DEFAULT_EXPORT_BYTES = 64 * 1024 * 1024
MAX_EXPORT_TTL_SECONDS = 86_400
DEFAULT_EXPORT_TTL_SECONDS = 3_600
MAX_LINEAGE_NODES = 500
DEFAULT_LINEAGE_NODES = 200
MAX_LINEAGE_EVENTS = 20
MAX_LINEAGE_RECEIPTS = 200
_REASON_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_VIEW_ROLES = frozenset({"viewer", "researcher", "operator", "trader", "admin"})
_EXPORT_ROLES = frozenset({"researcher", "operator", "trader", "admin"})
_BACKTEST_ROLES = frozenset({"researcher", "operator", "admin"})
_PRODUCTION_ROLES = frozenset({"trader", "operator", "admin"})
_IMPACT_ROLES = frozenset({"operator", "admin"})
_FORBIDDEN_PUBLIC_FIELD_FRAGMENTS = frozenset(
    {
        "file_path",
        "manifest_uri",
        "object_path",
        "object_uri",
        "raw_sql",
        "sql_text",
    }
)

type JsonValue = (
    None | bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"]
)


class DataAccessError(RuntimeError):
    """目标数据访问 API 的稳定应用错误基类。"""


class DataAccessValidationError(DataAccessError):
    """请求选择器、范围或预算无效。"""


class DataAccessPermissionDeniedError(DataAccessError):
    """当前主体无权执行目标访问。"""


class DataAccessNotFoundError(DataAccessError):
    """目标 Release、Snapshot 或完整 lineage 不存在。"""


class DataAccessConflictError(DataAccessError):
    """不可变访问身份发生冲突。"""


class DataAccessServiceUnavailableError(DataAccessError):
    """查询、导出或血缘运行时未配置或执行失败。"""


@dataclass(frozen=True, slots=True)
class DataScopeInput:
    start: datetime
    end: datetime
    partitions: tuple[Mapping[str, str], ...] = ()
    entity_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DataQueryInput:
    asset_key: str
    release_id: str | None
    snapshot_id: str | None
    release_channel: str | None
    mode: str
    purpose: str
    scope: DataScopeInput
    decision_time: datetime
    semantics: Mapping[str, object]
    selected_fields: tuple[str, ...]
    limit: int = DEFAULT_PREVIEW_ROWS
    max_scan_bytes: int = DEFAULT_PREVIEW_SCAN_BYTES


@dataclass(frozen=True, slots=True)
class DataExportInput:
    query: DataQueryInput
    format: str
    reason: str
    ttl_seconds: int = DEFAULT_EXPORT_TTL_SECONDS
    max_bytes: int = DEFAULT_EXPORT_BYTES


@dataclass(frozen=True, slots=True)
class QueryReceiptSignatureRead:
    algorithm: str
    key_id: str
    signed_payload_hash: str
    signed_at: datetime
    signature: str


@dataclass(frozen=True, slots=True)
class QueryReceiptRead:
    id: str
    consumer_type: str
    consumer_id: str
    purpose: str
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    snapshot_id: str
    release_id: str
    release_channel: str
    release_generation: int
    release_hash: str
    scope: dict[str, JsonValue]
    decision_time: datetime
    semantics: dict[str, JsonValue]
    selected_fields: tuple[str, ...]
    manifest_hash: str
    result_row_count: int
    result_truncated: bool
    result_hash: str
    quality_findings: tuple[dict[str, JsonValue], ...]
    degraded: bool
    fallback_details: dict[str, JsonValue]
    query_hash: str
    receipt_hash: str
    created_at: datetime
    persistence: str
    signature: QueryReceiptSignatureRead


@dataclass(frozen=True, slots=True)
class DataQueryRead:
    delivery_format: str
    columns: tuple[str, ...]
    rows: tuple[dict[str, JsonValue], ...]
    row_count: int
    truncated: bool
    scanned_bytes: int
    partition_count: int
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    snapshot_id: str
    release_id: str
    release_channel: str
    release_generation: int
    manifest_hash: str
    receipt: QueryReceiptRead


@dataclass(frozen=True, slots=True)
class DataExportRead:
    export_id: str
    artifact_ref: str
    format: str
    artifact_hash: str
    export_manifest_hash: str
    byte_size: int
    row_count: int
    created_at: datetime
    expires_at: datetime
    reused: bool
    receipt: QueryReceiptRead


@dataclass(frozen=True, slots=True)
class LineageNodeRead:
    id: str
    node_type: str
    label: str
    attributes: dict[str, JsonValue]


@dataclass(frozen=True, slots=True)
class LineageEdgeRead:
    id: str
    edge_type: str
    source_node_id: str
    target_node_id: str


@dataclass(frozen=True, slots=True)
class LineageGraphRead:
    root_node_id: str
    nodes: tuple[LineageNodeRead, ...]
    edges: tuple[LineageEdgeRead, ...]
    truncated: bool
    include_consumers: bool
    generated_at: datetime


class DataAccessService:
    """把底层查询、导出和血缘内核收敛为一个受限应用门面。"""

    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        query_service: UnifiedDataQueryService | None = None,
        export_port: AssetExportPort | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._query_service = query_service
        self._export_port = export_port
        self._clock = clock or (lambda: datetime.now(UTC))

    def query(
        self,
        request: DataQueryInput,
        principal: CatalogPrincipal,
    ) -> DataQueryRead:
        self._authorize_query(request.purpose, principal)
        if request.limit > MAX_PREVIEW_ROWS:
            raise DataAccessValidationError(
                f"JSON preview limit 不能超过 {MAX_PREVIEW_ROWS}。"
            )
        if request.max_scan_bytes > MAX_PREVIEW_SCAN_BYTES:
            raise DataAccessValidationError(
                f"JSON preview max_scan_bytes 不能超过 {MAX_PREVIEW_SCAN_BYTES}。"
            )
        result = self._execute_query(
            request,
            principal=principal,
            consumer_type=(
                "data_preview" if request.purpose == Purpose.RESEARCH.value else "api_query"
            ),
        )
        return self._query_read(result)

    def export(
        self,
        request: DataExportInput,
        principal: CatalogPrincipal,
    ) -> DataExportRead:
        self._require_roles(principal, _EXPORT_ROLES, "创建受审数据导出")
        self._authorize_query(request.query.purpose, principal)
        if self._export_port is None:
            raise DataAccessServiceUnavailableError("受审导出运行时尚未配置。")
        if request.query.limit > MAX_EXPORT_ROWS:
            raise DataAccessValidationError(
                f"导出 query.limit 不能超过 {MAX_EXPORT_ROWS}。"
            )
        if request.query.max_scan_bytes > MAX_PREVIEW_SCAN_BYTES:
            raise DataAccessValidationError(
                f"导出 max_scan_bytes 不能超过 {MAX_PREVIEW_SCAN_BYTES}。"
            )
        if (
            isinstance(request.ttl_seconds, bool)
            or not 1 <= request.ttl_seconds <= MAX_EXPORT_TTL_SECONDS
        ):
            raise DataAccessValidationError(
                f"ttl_seconds 必须在 1 到 {MAX_EXPORT_TTL_SECONDS} 之间。"
            )
        if (
            isinstance(request.max_bytes, bool)
            or not 1 <= request.max_bytes <= MAX_EXPORT_BYTES
        ):
            raise DataAccessValidationError(
                f"max_bytes 必须在 1 到 {MAX_EXPORT_BYTES} 之间。"
            )
        if (
            not isinstance(request.reason, str)
            or len(request.reason) > 96
            or _REASON_PATTERN.fullmatch(request.reason) is None
        ):
            raise DataAccessValidationError("reason 必须是长度不超过 96 的小写 snake_case。")
        try:
            export_format = AssetExportFormat(request.format)
        except ValueError:
            raise DataAccessValidationError("format 必须是 arrow_ipc 或 parquet。") from None

        query_result = self._execute_query(
            request.query,
            principal=principal,
            consumer_type="data_export",
        )
        export_id = str(uuid4())
        try:
            result = self._export_port.export(
                AssetExportRequest(
                    export_id=export_id,
                    query_result=query_result,
                    format=export_format,
                    requested_by=principal.subject,
                    reason=request.reason,
                    expires_at=self._now() + timedelta(seconds=request.ttl_seconds),
                    max_bytes=request.max_bytes,
                )
            )
        except AssetExportPolicyError as exc:
            raise DataAccessValidationError(str(exc)) from exc
        except AssetExportStorageError as exc:
            raise DataAccessServiceUnavailableError(str(exc)) from exc
        except AssetExportError as exc:
            raise DataAccessServiceUnavailableError(str(exc)) from exc
        receipt = self._receipt_read(query_result.signed_receipt)
        return DataExportRead(
            export_id=result.export_id,
            artifact_ref=f"urn:wealth-quant:data-export:{result.export_id}",
            format=result.format.value,
            artifact_hash=result.artifact_hash.value,
            export_manifest_hash=result.manifest_hash.value,
            byte_size=result.byte_size,
            row_count=result.row_count,
            created_at=result.created_at,
            expires_at=result.expires_at,
            reused=result.reused,
            receipt=receipt,
        )

    def lineage(
        self,
        *,
        snapshot_id: str,
        include_consumers: bool,
        max_nodes: int,
        principal: CatalogPrincipal,
    ) -> LineageGraphRead:
        self._require_roles(principal, _VIEW_ROLES, "查看数据血缘")
        if include_consumers:
            self._require_roles(principal, _IMPACT_ROLES, "查看血缘下游消费者")
        if (
            isinstance(max_nodes, bool)
            or not 1 <= max_nodes <= MAX_LINEAGE_NODES
        ):
            raise DataAccessValidationError(
                f"max_nodes 必须在 1 到 {MAX_LINEAGE_NODES} 之间。"
            )
        recorder = SnapshotLineageRecorder(
            uow_factory=self._uow_factory,
            max_nodes=10_000,
            clock=self._clock,
        )
        try:
            summary = recorder.inspect(snapshot_id)
        except (TypeError, ValueError) as exc:
            raise DataAccessValidationError(str(exc)) from None
        except LineageResolutionError as exc:
            raise DataAccessNotFoundError(str(exc)) from exc
        except DataPersistenceError as exc:
            raise DataAccessServiceUnavailableError("血缘事实读取失败。") from exc
        try:
            with self._uow_factory() as uow:
                event_rows = tuple(
                    uow.lineage_events.list_for_run(
                        summary.target_run_id,
                        limit=MAX_LINEAGE_EVENTS + 1,
                    )
                )
                receipts = (
                    tuple(
                        uow.query_receipts.list_for_snapshot(
                            snapshot_id,
                            limit=MAX_LINEAGE_RECEIPTS + 1,
                        )
                    )
                    if include_consumers
                    else ()
                )
        except DataPersistenceError as exc:
            raise DataAccessServiceUnavailableError("血缘事实读取失败。") from exc
        return self._lineage_graph(
            summary=summary,
            events=event_rows[:MAX_LINEAGE_EVENTS],
            events_truncated=len(event_rows) > MAX_LINEAGE_EVENTS,
            receipts=receipts,
            include_consumers=include_consumers,
            max_nodes=max_nodes,
        )

    def _execute_query(
        self,
        request: DataQueryInput,
        *,
        principal: CatalogPrincipal,
        consumer_type: str,
    ) -> DataQueryResult:
        if self._query_service is None:
            raise DataAccessServiceUnavailableError("受控查询运行时尚未配置。")
        try:
            self._validate_public_fields(request.selected_fields)
            purpose = Purpose(request.purpose)
            mode = SnapshotQueryMode(request.mode)
            selector = self._selector(request)
            scope = self._scope(request.scope)
            query_request = SnapshotQueryRequest(
                receipt_id=str(uuid4()),
                selector=selector,
                mode=mode,
                consumer_type=consumer_type,
                consumer_id=principal.subject,
                purpose=purpose,
                scope=scope,
                decision_time=request.decision_time,
                semantics=request.semantics,
                selected_fields=request.selected_fields,
                limit=request.limit,
                max_scan_bytes=request.max_scan_bytes,
            )
            return self._query_service.query(query_request)
        except SnapshotResolutionError as exc:
            raise DataAccessNotFoundError(str(exc)) from exc
        except QueryPolicyError as exc:
            raise DataAccessValidationError(str(exc)) from exc
        except QueryExecutionError as exc:
            raise DataAccessServiceUnavailableError(str(exc)) from exc
        except QueryReceiptIdempotencyConflictError as exc:
            raise DataAccessConflictError(str(exc)) from exc
        except QueryReceiptContextError as exc:
            raise DataAccessValidationError(str(exc)) from exc
        except (QueryReceiptPersistenceError, ReceiptSignatureError) as exc:
            raise DataAccessServiceUnavailableError(str(exc)) from exc
        except AccessEvidenceError as exc:
            raise DataAccessServiceUnavailableError(str(exc)) from exc
        except DataQueryError as exc:
            raise DataAccessConflictError(str(exc)) from exc
        except (TypeError, ValueError) as exc:
            raise DataAccessValidationError(str(exc)) from None

    @staticmethod
    def _selector(request: DataQueryInput) -> SnapshotSelector:
        channel = (
            None
            if request.release_channel is None
            else ReleaseChannel(request.release_channel)
        )
        return SnapshotSelector(
            asset_key=AssetKey(request.asset_key),
            release_id=request.release_id,
            snapshot_id=request.snapshot_id,
            channel=channel,
        )

    @staticmethod
    def _scope(value: DataScopeInput) -> DataScope:
        return DataScope(
            time_range=TimeRange(value.start, value.end),
            partitions=tuple(PartitionKey(item) for item in value.partitions),
            entity_ids=value.entity_ids,
        )

    @staticmethod
    def _authorize_query(purpose_value: str, principal: CatalogPrincipal) -> None:
        try:
            purpose = Purpose(purpose_value)
        except ValueError:
            raise DataAccessValidationError("purpose 不是受支持的数据用途。") from None
        if purpose is Purpose.RESEARCH:
            roles = _VIEW_ROLES
        elif purpose is Purpose.BACKTEST:
            roles = _BACKTEST_ROLES
        else:
            roles = _PRODUCTION_ROLES
        DataAccessService._require_roles(principal, roles, f"执行 {purpose.value} 数据查询")

    @staticmethod
    def _validate_public_fields(fields: tuple[str, ...]) -> None:
        blocked = tuple(
            field
            for field in fields
            if any(
                fragment in field.lower()
                for fragment in _FORBIDDEN_PUBLIC_FIELD_FRAGMENTS
            )
        )
        if blocked:
            raise DataAccessValidationError(
                "selected_fields 包含禁止通过目标访问 API 返回的存储或 SQL 元数据字段。"
            )

    @staticmethod
    def _require_roles(
        principal: CatalogPrincipal,
        roles: frozenset[str],
        action: str,
    ) -> None:
        if not principal.roles & roles:
            raise DataAccessPermissionDeniedError(f"当前主体无权{action}。")

    def _query_read(self, result: DataQueryResult) -> DataQueryRead:
        receipt = self._receipt_read(result.signed_receipt)
        rows = tuple(
            {
                key: _json_value(value)
                for key, value in row.items()
            }
            for row in result.table.to_pylist()
        )
        return DataQueryRead(
            delivery_format="json_records",
            columns=tuple(result.table.column_names),
            rows=rows,
            row_count=result.table.num_rows,
            truncated=receipt.result_truncated,
            scanned_bytes=result.scanned_bytes,
            partition_count=result.partition_count,
            data_asset_id=result.version.data_asset_id,
            data_contract_id=result.version.data_contract_id,
            data_contract_version=result.version.data_contract_version,
            snapshot_id=result.version.snapshot_id,
            release_id=result.version.release_id,
            release_channel=result.version.release_channel.value,
            release_generation=result.version.release_generation,
            manifest_hash=result.version.manifest_hash.value,
            receipt=receipt,
        )

    @staticmethod
    def _receipt_read(signed: SignedQueryReceipt) -> QueryReceiptRead:
        receipt = signed.receipt
        _ensure_public_mapping(receipt.semantics)
        _ensure_public_mapping(receipt.fallback_details)
        for finding in receipt.quality_findings:
            _ensure_public_mapping(finding)
        return QueryReceiptRead(
            id=receipt.id,
            consumer_type=receipt.consumer_type,
            consumer_id=receipt.consumer_id,
            purpose=receipt.purpose.value,
            data_asset_id=receipt.data_asset_id,
            data_contract_id=receipt.data_contract_id,
            data_contract_version=receipt.data_contract_version,
            snapshot_id=receipt.snapshot_id,
            release_id=receipt.release_id,
            release_channel=receipt.release_channel.value,
            release_generation=receipt.release_generation,
            release_hash=receipt.release_hash.value,
            scope=_scope_json(receipt.scope),
            decision_time=receipt.decision_time,
            semantics=_json_object(receipt.semantics),
            selected_fields=receipt.selected_fields,
            manifest_hash=receipt.manifest_hash.value,
            result_row_count=receipt.result_row_count,
            result_truncated=receipt.result_truncated,
            result_hash=receipt.result_hash.value,
            quality_findings=tuple(
                _json_object(item) for item in receipt.quality_findings
            ),
            degraded=receipt.degraded,
            fallback_details=_json_object(receipt.fallback_details),
            query_hash=_required_hash(receipt.query_hash, "query_hash"),
            receipt_hash=_required_hash(receipt.receipt_hash, "receipt_hash"),
            created_at=receipt.created_at,
            persistence=(
                "ephemeral_preview"
                if receipt.consumer_type in {"data_preview", "agent_preview"}
                else "persisted"
            ),
            signature=_signature_read(signed.signature),
        )

    def _lineage_graph(
        self,
        *,
        summary: SnapshotLineageRead,
        events: tuple[LineageEvent, ...],
        events_truncated: bool,
        receipts: tuple[QueryReceipt, ...],
        include_consumers: bool,
        max_nodes: int,
    ) -> LineageGraphRead:
        nodes: dict[str, LineageNodeRead] = {}
        edges: dict[tuple[str, str, str], LineageEdgeRead] = {}

        def add_node(
            node_type: str,
            identity: str,
            *,
            label: str,
            attributes: Mapping[str, object] | None = None,
        ) -> str:
            node_id = f"{node_type}:{identity}"
            nodes.setdefault(
                node_id,
                LineageNodeRead(
                    id=node_id,
                    node_type=node_type,
                    label=label,
                    attributes=_json_object(attributes or {}),
                ),
            )
            return node_id

        def add_edge(edge_type: str, source: str, target: str) -> None:
            key = (edge_type, source, target)
            edges.setdefault(
                key,
                LineageEdgeRead(
                    id=f"{edge_type}:{len(edges) + 1}",
                    edge_type=edge_type,
                    source_node_id=source,
                    target_node_id=target,
                ),
            )

        root_id = add_node(
            "dataset_snapshot",
            summary.snapshot_id,
            label=f"DatasetSnapshot {summary.snapshot_id}",
        )
        target_run_id = add_node(
            "data_run",
            summary.target_run_id,
            label=f"DataRun {summary.target_run_id}",
        )
        add_edge("materialized_as", target_run_id, root_id)

        matching_events = tuple(
            event
            for event in events
            if any(
                item.kind is LineageDatasetKind.DATASET_SNAPSHOT
                and item.internal_id == summary.snapshot_id
                for item in event.outputs
            )
        )
        for event in matching_events:
            run_id = add_node(
                "data_run",
                event.run_id,
                label=f"DataRun {event.run_id}",
                attributes={
                    "event_type": event.event_type.value,
                    "event_hash": event.event_hash,
                },
            )
            job_id = add_node(
                "lineage_job",
                f"{event.job_namespace}/{event.job_name}",
                label=event.job_name,
                attributes={"namespace": event.job_namespace},
            )
            add_edge("executes", job_id, run_id)
            for dataset in event.inputs:
                dataset_id = add_node(
                    dataset.kind.value,
                    dataset.internal_id,
                    label=dataset.name,
                    attributes={"data_asset_id": dataset.data_asset_id},
                )
                add_edge("input_to", dataset_id, run_id)
                self._add_dataset_detail_nodes(
                    dataset=dataset,
                    dataset_id=dataset_id,
                    add_node=add_node,
                    add_edge=add_edge,
                )
            for dataset in event.outputs:
                dataset_id = add_node(
                    dataset.kind.value,
                    dataset.internal_id,
                    label=dataset.name,
                    attributes={"data_asset_id": dataset.data_asset_id},
                )
                add_edge("produces", run_id, dataset_id)

        if not matching_events:
            self._add_summary_nodes(
                summary=summary,
                root_id=root_id,
                target_run_id=target_run_id,
                add_node=add_node,
                add_edge=add_edge,
            )

        receipts_truncated = len(receipts) > MAX_LINEAGE_RECEIPTS
        for receipt in receipts[:MAX_LINEAGE_RECEIPTS]:
            receipt_id = add_node(
                "query_receipt",
                receipt.id,
                label=f"QueryReceipt {receipt.id}",
                attributes={
                    "purpose": receipt.purpose.value,
                    "result_row_count": receipt.result_row_count,
                    "result_truncated": receipt.result_truncated,
                    "degraded": receipt.degraded,
                    "query_hash": receipt.query_hash,
                    "receipt_hash": receipt.receipt_hash,
                    "created_at": receipt.created_at,
                },
            )
            consumer_id = add_node(
                "consumer",
                f"{receipt.consumer_type}/{receipt.consumer_id}",
                label=receipt.consumer_id,
                attributes={"consumer_type": receipt.consumer_type},
            )
            add_edge("queried_as", root_id, receipt_id)
            add_edge("consumed_by", receipt_id, consumer_id)

        all_nodes = tuple(nodes.values())
        selected_nodes = all_nodes[:max_nodes]
        selected_ids = {node.id for node in selected_nodes}
        selected_edges = tuple(
            edge
            for edge in edges.values()
            if edge.source_node_id in selected_ids
            and edge.target_node_id in selected_ids
        )
        return LineageGraphRead(
            root_node_id=root_id,
            nodes=selected_nodes,
            edges=selected_edges,
            truncated=(
                len(all_nodes) > max_nodes
                or events_truncated
                or receipts_truncated
            ),
            include_consumers=include_consumers,
            generated_at=self._now(),
        )

    @staticmethod
    def _add_dataset_detail_nodes(
        *,
        dataset: object,
        dataset_id: str,
        add_node: Callable[..., str],
        add_edge: Callable[[str, str, str], None],
    ) -> None:
        if not hasattr(dataset, "kind") or not hasattr(dataset, "facets"):
            return
        kind = dataset.kind
        facets = dataset.facets
        if kind is LineageDatasetKind.SOURCE_STREAM:
            source = facets.get("source")
            if isinstance(source, Mapping) and isinstance(source.get("source_id"), str):
                source_id = add_node(
                    "source",
                    source["source_id"],
                    label=f"Source {source['source_id']}",
                    attributes={
                        key: source[key]
                        for key in (
                            "source_key",
                            "connector_code",
                            "connector_revision",
                        )
                        if key in source
                    },
                )
                add_edge("contains_stream", source_id, dataset_id)
            extraction_ids = facets.get("extraction_event_ids")
            if isinstance(extraction_ids, tuple):
                for extraction_identity in extraction_ids:
                    if isinstance(extraction_identity, str):
                        extraction_id = add_node(
                            "extraction_event",
                            extraction_identity,
                            label=f"ExtractionEvent {extraction_identity}",
                        )
                        add_edge("extracts", dataset_id, extraction_id)
        if kind is LineageDatasetKind.RAW_OBJECT:
            extraction_ids = facets.get("extraction_event_ids")
            if isinstance(extraction_ids, tuple):
                for extraction_identity in extraction_ids:
                    if isinstance(extraction_identity, str):
                        extraction_id = add_node(
                            "extraction_event",
                            extraction_identity,
                            label=f"ExtractionEvent {extraction_identity}",
                        )
                        add_edge("produces_raw", extraction_id, dataset_id)

    @staticmethod
    def _add_summary_nodes(
        *,
        summary: SnapshotLineageRead,
        root_id: str,
        target_run_id: str,
        add_node: Callable[..., str],
        add_edge: Callable[[str, str, str], None],
    ) -> None:
        collections = (
            ("source", summary.source_ids),
            ("source_stream", summary.source_stream_ids),
            ("extraction_event", summary.extraction_event_ids),
            ("raw_object", summary.raw_object_ids),
            ("canonical_partition", summary.canonical_partition_ids),
            ("dataset_snapshot", summary.input_snapshot_ids),
        )
        for node_type, identities in collections:
            for identity in identities:
                node_id = add_node(
                    node_type,
                    identity,
                    label=f"{node_type} {identity}",
                )
                add_edge("contributes_to", node_id, target_run_id)
        for run_identity in summary.run_ids:
            run_id = add_node(
                "data_run",
                run_identity,
                label=f"DataRun {run_identity}",
            )
            if run_id != target_run_id:
                add_edge("upstream_run", run_id, target_run_id)
        add_edge("materialized_as", target_run_id, root_id)

    def _now(self) -> datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise DataAccessServiceUnavailableError("服务端时钟必须带明确时区。")
        return value.astimezone(UTC)


def _signature_read(value: ReceiptSignature) -> QueryReceiptSignatureRead:
    return QueryReceiptSignatureRead(
        algorithm=value.algorithm.value,
        key_id=value.key_id,
        signed_payload_hash=value.signed_payload_hash.value,
        signed_at=value.signed_at,
        signature=value.signature,
    )


def _required_hash(value: object, field_name: str) -> str:
    if value is None or not hasattr(value, "value"):
        raise DataAccessServiceUnavailableError(f"QueryReceipt 缺少 {field_name}。")
    result = value.value
    if not isinstance(result, str):
        raise DataAccessServiceUnavailableError(f"QueryReceipt.{field_name} 无效。")
    return result


def _scope_json(scope: DataScope) -> dict[str, JsonValue]:
    return {
        "start": scope.time_range.start.isoformat(),
        "end": scope.time_range.end.isoformat(),
        "partitions": [
            {name: value for name, value in partition.dimensions}
            for partition in scope.partitions
        ],
        "entity_ids": list(scope.entity_ids),
    }


def _json_object(value: Mapping[str, object]) -> dict[str, JsonValue]:
    return {key: _json_value(item) for key, item in value.items()}


def _ensure_public_mapping(value: Mapping[str, object]) -> None:
    for key, item in value.items():
        normalized = key.lower()
        if any(
            fragment in normalized
            for fragment in _FORBIDDEN_PUBLIC_FIELD_FRAGMENTS
        ):
            raise DataAccessServiceUnavailableError(
                "QueryReceipt 包含禁止公开的存储或 SQL 元数据。"
            )
        if isinstance(item, Mapping):
            _ensure_public_mapping(item)
        elif isinstance(item, (tuple, list)):
            for child in item:
                if isinstance(child, Mapping):
                    _ensure_public_mapping(child)


def _json_value(value: object) -> JsonValue:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise DataAccessServiceUnavailableError("查询结果包含非有限浮点数。")
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise DataAccessServiceUnavailableError("查询结果包含非有限 Decimal。")
        return format(value, "f")
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise DataAccessServiceUnavailableError("查询结果包含无时区 datetime。")
        return value.astimezone(UTC).isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, bytes):
        return f"base64:{base64.urlsafe_b64encode(value).decode().rstrip('=')}"
    if isinstance(value, Enum):
        return _json_value(value.value)
    if hasattr(value, "to_canonical_value"):
        return _json_value(value.to_canonical_value())
    if isinstance(value, Mapping):
        return {
            key: _json_value(item)
            for key, item in value.items()
            if isinstance(key, str)
        }
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    raise DataAccessServiceUnavailableError(
        f"查询结果包含不支持的 JSON 类型：{type(value).__name__}。"
    )
