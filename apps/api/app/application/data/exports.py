"""绑定签名 QueryReceipt 的受审数据导出。"""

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
import pyarrow.parquet as pq

from app.application.data.commands.access_evidence import (
    QueryReceiptSignatureVerifier,
    SignedQueryReceipt,
)
from app.application.data.querying import (
    DataQueryResult,
    arrow_table_hash,
)
from app.domain.data import ContentHash, canonical_json_bytes
from app.domain.data.configuration import freeze_json_object

MAX_EXPORT_BYTES = 512 * 1024 * 1024
_ACTOR_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_REASON_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


class AssetExportError(RuntimeError):
    """受审导出的稳定错误基类。"""


class AssetExportPolicyError(AssetExportError):
    """导出范围、签名或审计上下文不满足政策。"""


class AssetExportStorageError(AssetExportError):
    """导出 artifact 未能安全写入受控存储。"""


class AssetExportFormat(StrEnum):
    ARROW_IPC = "arrow_ipc"
    PARQUET = "parquet"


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


@dataclass(frozen=True, slots=True)
class AssetExportRequest:
    export_id: str
    query_result: DataQueryResult = field(repr=False)
    format: AssetExportFormat
    requested_by: str
    reason: str
    expires_at: datetime
    max_bytes: int = MAX_EXPORT_BYTES

    def __post_init__(self) -> None:
        _validate_uuid(self.export_id, field_name="asset_export.export_id")
        if not isinstance(self.query_result, DataQueryResult):
            raise TypeError("asset_export.query_result 必须是 DataQueryResult。")
        if not isinstance(self.format, AssetExportFormat):
            raise TypeError("asset_export.format 必须是 AssetExportFormat。")
        if (
            not isinstance(self.requested_by, str)
            or len(self.requested_by) > 160
            or _ACTOR_PATTERN.fullmatch(self.requested_by) is None
        ):
            raise ValueError("asset_export.requested_by 必须是稳定主体引用。")
        if (
            not isinstance(self.reason, str)
            or len(self.reason) > 96
            or _REASON_PATTERN.fullmatch(self.reason) is None
        ):
            raise ValueError("asset_export.reason 必须是小写 snake_case 原因码。")
        _validate_aware(self.expires_at, field_name="asset_export.expires_at")
        if (
            isinstance(self.max_bytes, bool)
            or not isinstance(self.max_bytes, int)
            or not 1 <= self.max_bytes <= MAX_EXPORT_BYTES
        ):
            raise ValueError(f"asset_export.max_bytes 必须在 1 到 {MAX_EXPORT_BYTES} 之间。")


@dataclass(frozen=True, slots=True)
class AssetExportWrite:
    export_id: str
    snapshot_id: str
    format: AssetExportFormat
    artifact: bytes = field(repr=False)
    artifact_hash: ContentHash
    manifest: bytes = field(repr=False)
    manifest_hash: ContentHash


@dataclass(frozen=True, slots=True)
class CommittedAssetExport:
    object_uri: str
    manifest_uri: str
    reused: bool


class AssetExportStore(Protocol):
    def publish_immutable(self, write: AssetExportWrite) -> CommittedAssetExport: ...


@dataclass(frozen=True, slots=True)
class AssetExportResult:
    export_id: str
    object_uri: str
    manifest_uri: str
    format: AssetExportFormat
    artifact_hash: ContentHash
    manifest_hash: ContentHash
    byte_size: int
    row_count: int
    receipt_hash: ContentHash
    created_at: datetime
    expires_at: datetime
    reused: bool


class AssetExportPort(Protocol):
    def export(self, request: AssetExportRequest) -> AssetExportResult: ...


class AuditedAssetExporter(AssetExportPort):
    """导出不可变 Arrow/Parquet，并把审计与签名回执写入配套 manifest。"""

    def __init__(
        self,
        *,
        store: AssetExportStore,
        signature_verifier: QueryReceiptSignatureVerifier,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._store = store
        self._signature_verifier = signature_verifier
        self._clock = clock or (lambda: datetime.now(UTC))

    def export(self, request: AssetExportRequest) -> AssetExportResult:
        result = request.query_result
        signed = result.signed_receipt
        self._validate_query_result(result=result, signed=signed)
        if not self._signature_verifier.verify(signed):
            raise AssetExportPolicyError("QueryReceipt 签名验签失败，禁止导出。")
        created_at = self._clock()
        _validate_aware(created_at, field_name="asset_export.created_at")
        if request.expires_at <= created_at:
            raise AssetExportPolicyError("expires_at 必须晚于导出创建时间。")
        artifact = self._serialize(result.table, request.format)
        if len(artifact) > request.max_bytes:
            raise AssetExportPolicyError("导出 artifact 超过请求的 max_bytes。")
        artifact_hash = ContentHash(f"sha256:{hashlib.sha256(artifact).hexdigest()}")
        receipt_hash = signed.receipt.receipt_hash
        if receipt_hash is None:
            raise AssetExportPolicyError("QueryReceipt 缺少 receipt_hash。")
        manifest_payload: Mapping[str, object] = {
            "version": 1,
            "export_id": request.export_id,
            "requested_by": request.requested_by,
            "reason": request.reason,
            "format": request.format,
            "artifact_hash": artifact_hash,
            "byte_size": len(artifact),
            "row_count": result.table.num_rows,
            "snapshot_id": result.version.snapshot_id,
            "release_id": result.version.release_id,
            "release_channel": result.version.release_channel,
            "release_generation": result.version.release_generation,
            "manifest_hash": result.version.manifest_hash,
            "query_receipt": {
                "receipt_hash": receipt_hash,
                "signature": signed.signature.payload(),
                "signature_value": signed.signature.signature,
            },
            "created_at": created_at,
            "expires_at": request.expires_at,
        }
        # Ed25519 signature 是公开完整性证明而不是凭证；manifest 内容全部由本服务构造。
        frozen_manifest = freeze_json_object(
            manifest_payload,
            field="asset_export.manifest",
        )
        manifest = canonical_json_bytes(frozen_manifest)
        manifest_hash = ContentHash(f"sha256:{hashlib.sha256(manifest).hexdigest()}")
        committed = self._store.publish_immutable(
            AssetExportWrite(
                export_id=request.export_id,
                snapshot_id=result.version.snapshot_id,
                format=request.format,
                artifact=artifact,
                artifact_hash=artifact_hash,
                manifest=manifest,
                manifest_hash=manifest_hash,
            )
        )
        return AssetExportResult(
            export_id=request.export_id,
            object_uri=committed.object_uri,
            manifest_uri=committed.manifest_uri,
            format=request.format,
            artifact_hash=artifact_hash,
            manifest_hash=manifest_hash,
            byte_size=len(artifact),
            row_count=result.table.num_rows,
            receipt_hash=receipt_hash,
            created_at=created_at,
            expires_at=request.expires_at,
            reused=committed.reused,
        )

    @staticmethod
    def _validate_query_result(
        *,
        result: DataQueryResult,
        signed: SignedQueryReceipt,
    ) -> None:
        receipt = signed.receipt
        if (
            receipt.snapshot_id != result.version.snapshot_id
            or receipt.release_id != result.version.release_id
            or receipt.release_generation != result.version.release_generation
            or receipt.manifest_hash != result.version.manifest_hash
            or receipt.result_row_count != result.table.num_rows
            or receipt.result_hash != arrow_table_hash(result.table)
        ):
            raise AssetExportPolicyError("导出数据与 QueryReceipt 的版本、行数或结果 hash 不一致。")

    @staticmethod
    def _serialize(table: pa.Table, format: AssetExportFormat) -> bytes:
        canonical = table.combine_chunks().replace_schema_metadata(None)
        sink = pa.BufferOutputStream()
        if format is AssetExportFormat.ARROW_IPC:
            with pa.ipc.new_file(sink, canonical.schema) as writer:
                writer.write_table(canonical)
        else:
            pq.write_table(
                canonical,
                sink,
                compression="zstd",
                use_dictionary=False,
                write_statistics=True,
                version="2.6",
            )
        return bytes(sink.getvalue())
