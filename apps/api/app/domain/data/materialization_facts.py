"""提取证据、内容寻址对象与不可变 canonical 物化事实。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from urllib.parse import urlsplit
from uuid import UUID

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import ConnectorCode, DefinitionCode
from app.domain.data.runs import (
    DataRun,
    DataTaskKind,
    DataTaskRun,
    RunErrorCode,
    RunPartition,
)
from app.domain.data.scope import DataScope, PartitionKey, TimeRange
from app.domain.data.state_machines import (
    AssetMaterializationState,
    AssetMaterializationStatus,
)

_MEDIA_TYPE_PATTERN = re.compile(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+(?:;[a-z0-9=._ -]+)*")
_ENCODING_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]*")
_REFERENCE_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/#?=&%+-]*")
_SAFE_OBJECT_SCHEMES = frozenset({"s3", "gs", "az", "https"})


class RawRetentionClass(StrEnum):
    """对象正文的保留与去重边界。"""

    TRANSIENT = "transient"
    STANDARD = "standard"
    REGULATED = "regulated"
    ARCHIVE = "archive"


class ExtractionResult(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ExtractionCompleteness(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    EMPTY = "empty"
    UNKNOWN = "unknown"


class CanonicalInputKind(StrEnum):
    SOURCE_RESPONSE = "source_response"
    # 仅用于读取历史标准分区；新拉取不再写入 RawObject。
    RAW_OBJECT = "raw_object"
    DATASET_SNAPSHOT = "dataset_snapshot"


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _validate_positive_int(value: int, *, field_name: str, allow_zero: bool = False) -> None:
    minimum = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        qualifier = "非负" if allow_zero else "正"
        raise ValueError(f"{field_name} 必须是{qualifier}整数。")


def _aware(value: datetime | None, *, field_name: str, required: bool = True) -> None:
    if value is None:
        if required:
            raise ValueError(f"{field_name} 不能为空。")
        return
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")


def _validate_reference(
    value: str | None,
    *,
    field_name: str,
    max_length: int,
    required: bool = True,
) -> None:
    if value is None:
        if required:
            raise ValueError(f"{field_name} 不能为空。")
        return
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= max_length
        or _REFERENCE_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 {max_length} 的稳定引用。")


def _validate_object_uri(value: str, *, field_name: str) -> None:
    if not isinstance(value, str) or len(value) > 2000:
        raise ValueError(f"{field_name} 必须是不超过 2000 字符的对象存储 URI。")
    parsed = urlsplit(value)
    if (
        parsed.scheme not in _SAFE_OBJECT_SCHEMES
        or not parsed.netloc
        or not parsed.path
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            f"{field_name} 必须使用 s3/gs/az/https，且不能包含凭证、query 或 fragment。"
        )


@dataclass(frozen=True, slots=True)
class RawObject:
    """跨 Run 去重的内容寻址对象；不承载请求或来源语义。"""

    id: str
    sha256: ContentHash
    uri: str
    media_type: str
    content_encoding: str
    byte_size: int
    retention_class: RawRetentionClass
    schema_fingerprint: ContentHash | None
    encryption_key_ref: str | None
    retention_until: datetime | None
    legal_hold: bool
    created_at: datetime

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="raw_object.id")
        if not isinstance(self.sha256, ContentHash):
            raise TypeError("raw_object.sha256 必须是 ContentHash。")
        _validate_object_uri(self.uri, field_name="raw_object.uri")
        if (
            not isinstance(self.media_type, str)
            or len(self.media_type) > 255
            or _MEDIA_TYPE_PATTERN.fullmatch(self.media_type) is None
        ):
            raise ValueError("raw_object.media_type 必须是规范的小写 IANA media type。")
        if (
            not isinstance(self.content_encoding, str)
            or len(self.content_encoding) > 40
            or _ENCODING_PATTERN.fullmatch(self.content_encoding) is None
        ):
            raise ValueError("raw_object.content_encoding 格式无效。")
        _validate_positive_int(
            self.byte_size,
            field_name="raw_object.byte_size",
            allow_zero=True,
        )
        if not isinstance(self.retention_class, RawRetentionClass):
            raise TypeError("raw_object.retention_class 必须是 RawRetentionClass。")
        if self.schema_fingerprint is not None and not isinstance(
            self.schema_fingerprint,
            ContentHash,
        ):
            raise TypeError("raw_object.schema_fingerprint 必须为空或 ContentHash。")
        if self.encryption_key_ref is not None:
            if not self.encryption_key_ref.startswith(("kms://", "vault://")):
                raise ValueError("encryption_key_ref 只能引用 kms:// 或 vault://。")
            _validate_reference(
                self.encryption_key_ref,
                field_name="raw_object.encryption_key_ref",
                max_length=500,
            )
        _aware(
            self.retention_until,
            field_name="raw_object.retention_until",
            required=False,
        )
        if not isinstance(self.legal_hold, bool):
            raise TypeError("raw_object.legal_hold 必须是 bool。")
        _aware(self.created_at, field_name="raw_object.created_at")
        if self.retention_until is not None and self.retention_until <= self.created_at:
            raise ValueError("retention_until 必须晚于 RawObject 创建时间。")

    @property
    def content_identity(self) -> tuple[str, str, str, str]:
        return (
            str(self.sha256),
            self.media_type,
            self.content_encoding,
            self.retention_class.value,
        )


@dataclass(frozen=True, slots=True)
class ExtractionEvent:
    """一次外部请求或文件交付的不可变审计事实。"""

    id: str
    run_id: str
    task_run_id: str
    run_partition_id: str
    event_sequence: int
    source_id: str
    source_stream_id: str
    raw_object_id: str | None
    request_fingerprint: ContentHash
    request_summary: Mapping[str, object]
    source_request_id: str | None
    page_cursor: Mapping[str, object]
    requested_at: datetime
    responded_at: datetime
    source_event_at: datetime | None
    protocol_status: str | None
    completeness: ExtractionCompleteness
    row_count: int | None
    quota_evidence: Mapping[str, object]
    rate_limit_evidence: Mapping[str, object]
    result: ExtractionResult
    error_code: RunErrorCode | None
    connector_code: ConnectorCode
    connector_revision: int
    created_at: datetime

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "run_id",
            "task_run_id",
            "run_partition_id",
            "source_id",
            "source_stream_id",
        ):
            _validate_uuid(getattr(self, field_name), field_name=f"extraction_event.{field_name}")
        if self.raw_object_id is not None:
            _validate_uuid(
                self.raw_object_id,
                field_name="extraction_event.raw_object_id",
            )
        _validate_positive_int(
            self.event_sequence,
            field_name="extraction_event.event_sequence",
        )
        if not isinstance(self.request_fingerprint, ContentHash):
            raise TypeError("request_fingerprint 必须是 ContentHash。")
        object.__setattr__(
            self,
            "request_summary",
            freeze_non_secret_json(
                self.request_summary,
                field="extraction_event.request_summary",
            ),
        )
        object.__setattr__(
            self,
            "page_cursor",
            freeze_non_secret_json(self.page_cursor, field="extraction_event.page_cursor"),
        )
        object.__setattr__(
            self,
            "quota_evidence",
            freeze_non_secret_json(
                self.quota_evidence,
                field="extraction_event.quota_evidence",
            ),
        )
        object.__setattr__(
            self,
            "rate_limit_evidence",
            freeze_non_secret_json(
                self.rate_limit_evidence,
                field="extraction_event.rate_limit_evidence",
            ),
        )
        _validate_reference(
            self.source_request_id,
            field_name="extraction_event.source_request_id",
            max_length=256,
            required=False,
        )
        for name in ("requested_at", "responded_at", "created_at"):
            _aware(getattr(self, name), field_name=f"extraction_event.{name}")
        _aware(
            self.source_event_at,
            field_name="extraction_event.source_event_at",
            required=False,
        )
        if self.responded_at < self.requested_at:
            raise ValueError("responded_at 不能早于 requested_at。")
        if self.created_at < self.responded_at:
            raise ValueError("created_at 不能早于 responded_at。")
        if self.protocol_status is not None and (
            not self.protocol_status
            or self.protocol_status != self.protocol_status.strip()
            or len(self.protocol_status) > 64
        ):
            raise ValueError("protocol_status 格式无效。")
        if not isinstance(self.completeness, ExtractionCompleteness):
            raise TypeError("completeness 必须是 ExtractionCompleteness。")
        if self.row_count is not None:
            _validate_positive_int(
                self.row_count,
                field_name="extraction_event.row_count",
                allow_zero=True,
            )
        if not isinstance(self.result, ExtractionResult):
            raise TypeError("result 必须是 ExtractionResult。")
        if self.result is ExtractionResult.SUCCEEDED:
            if self.error_code is not None:
                raise ValueError("成功 ExtractionEvent 不能声明 error_code。")
            if self.completeness is ExtractionCompleteness.UNKNOWN:
                raise ValueError("成功 ExtractionEvent 必须声明明确 completeness。")
            if self.completeness is ExtractionCompleteness.EMPTY and self.row_count not in {
                None,
                0,
            }:
                raise ValueError("empty ExtractionEvent 的 row_count 必须为空或零。")
        elif self.error_code is None or self.completeness is not ExtractionCompleteness.UNKNOWN:
            raise ValueError("失败 ExtractionEvent 必须声明 error_code 且 completeness=unknown。")
        if not isinstance(self.connector_code, ConnectorCode):
            raise TypeError("extraction_event.connector_code 必须是 ConnectorCode。")
        _validate_positive_int(
            self.connector_revision,
            field_name="extraction_event.connector_revision",
        )


@dataclass(frozen=True, order=True, slots=True)
class CanonicalInputRef:
    kind: CanonicalInputKind
    object_id: str
    content_hash: ContentHash

    def __post_init__(self) -> None:
        if not isinstance(self.kind, CanonicalInputKind):
            raise TypeError("canonical_input.kind 必须是 CanonicalInputKind。")
        _validate_uuid(self.object_id, field_name="canonical_input.object_id")
        if not isinstance(self.content_hash, ContentHash):
            raise TypeError("canonical_input.content_hash 必须是 ContentHash。")

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "kind": self.kind,
                "object_id": self.object_id,
                "content_hash": self.content_hash,
            }
        )


@dataclass(frozen=True, slots=True)
class CanonicalPartition:
    """满足契约、由冻结输入可复现的不可变物理分区。"""

    id: str
    asset_materialization_id: str
    run_id: str
    run_partition_id: str
    created_by_task_run_id: str
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    data_contract_hash: ContentHash
    materialization_definition_id: str
    materialization_code: DefinitionCode
    materialization_version: int
    materialization_definition_hash: ContentHash
    transform_code_hash: ContentHash
    inputs: tuple[CanonicalInputRef, ...]
    partition_key: PartitionKey
    coverage: DataScope
    statistics: Mapping[str, object]
    arrow_schema_hash: ContentHash
    file_hash: ContentHash
    object_uri: str
    row_count: int
    byte_size: int
    effective_time_range: TimeRange
    known_time_range: TimeRange
    ingested_time_range: TimeRange
    source_provenance: tuple[Mapping[str, object], ...]
    quality_summary: Mapping[str, object]
    created_at: datetime
    input_hash: ContentHash | None = field(default=None)
    partition_key_hash: ContentHash | None = field(default=None)
    coverage_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "asset_materialization_id",
            "run_id",
            "run_partition_id",
            "created_by_task_run_id",
            "data_asset_id",
            "data_contract_id",
            "materialization_definition_id",
        ):
            _validate_uuid(getattr(self, field_name), field_name=f"canonical.{field_name}")
        for field_name in ("data_contract_version", "materialization_version"):
            _validate_positive_int(getattr(self, field_name), field_name=f"canonical.{field_name}")
        for field_name in (
            "data_contract_hash",
            "materialization_definition_hash",
            "transform_code_hash",
            "arrow_schema_hash",
            "file_hash",
        ):
            if not isinstance(getattr(self, field_name), ContentHash):
                raise TypeError(f"canonical.{field_name} 必须是 ContentHash。")
        if not isinstance(self.materialization_code, DefinitionCode):
            raise TypeError("materialization_code 必须是 DefinitionCode。")
        inputs = tuple(self.inputs)
        if not inputs or any(not isinstance(item, CanonicalInputRef) for item in inputs):
            raise ValueError("CanonicalPartition 必须冻结至少一个 typed input。")
        if len(inputs) != len({(item.kind, item.object_id) for item in inputs}):
            raise ValueError("CanonicalPartition inputs 不能重复。")
        object.__setattr__(self, "inputs", tuple(sorted(inputs)))
        if not isinstance(self.partition_key, PartitionKey):
            raise TypeError("partition_key 必须是 PartitionKey。")
        if not isinstance(self.coverage, DataScope):
            raise TypeError("coverage 必须是 DataScope。")
        object.__setattr__(
            self,
            "statistics",
            freeze_non_secret_json(self.statistics, field="canonical.statistics"),
        )
        _validate_object_uri(self.object_uri, field_name="canonical.object_uri")
        _validate_positive_int(
            self.row_count,
            field_name="canonical.row_count",
            allow_zero=True,
        )
        _validate_positive_int(self.byte_size, field_name="canonical.byte_size")
        for field_name in (
            "effective_time_range",
            "known_time_range",
            "ingested_time_range",
        ):
            if not isinstance(getattr(self, field_name), TimeRange):
                raise TypeError(f"canonical.{field_name} 必须是 TimeRange。")
        provenance = tuple(
            freeze_non_secret_json(
                item,
                field="canonical.source_provenance",
            )
            for item in self.source_provenance
        )
        if not provenance:
            raise ValueError("CanonicalPartition 必须冻结 source provenance。")
        object.__setattr__(self, "source_provenance", provenance)
        object.__setattr__(
            self,
            "quality_summary",
            freeze_non_secret_json(
                self.quality_summary,
                field="canonical.quality_summary",
            ),
        )
        _aware(self.created_at, field_name="canonical.created_at")
        expected_input_hash = stable_hash(inputs)
        expected_partition_hash = stable_hash(self.partition_key)
        expected_coverage_hash = stable_hash(self.coverage)
        for field_name, actual, expected in (
            ("input_hash", self.input_hash, expected_input_hash),
            ("partition_key_hash", self.partition_key_hash, expected_partition_hash),
            ("coverage_hash", self.coverage_hash, expected_coverage_hash),
        ):
            if actual is not None and actual != expected:
                raise ValueError(f"{field_name} 与 canonical 内容不一致。")
            object.__setattr__(self, field_name, expected)


@dataclass(frozen=True, slots=True)
class AssetMaterialization:
    """单个 Run 和定义的产出聚合；输出证据进入 validating 后冻结。"""

    id: str
    run_id: str
    data_asset_id: str
    data_contract_id: str
    quality_policy_version_id: str
    materialization_definition_id: str
    status: AssetMaterializationStatus
    coverage: DataScope | None
    partition_manifest_uri: str | None
    partition_manifest_hash: ContentHash | None
    row_count: int
    byte_count: int
    file_count: int
    schema_hash: ContentHash | None
    input_hash: ContentHash | None
    final_check_summary: Mapping[str, object]
    created_at: datetime
    finalized_at: datetime | None
    lock_version: int

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "run_id",
            "data_asset_id",
            "data_contract_id",
            "quality_policy_version_id",
            "materialization_definition_id",
        ):
            _validate_uuid(
                getattr(self, field_name),
                field_name=f"asset_materialization.{field_name}",
            )
        state = AssetMaterializationState(self.status)
        for field_name in ("row_count", "byte_count", "file_count"):
            _validate_positive_int(
                getattr(self, field_name),
                field_name=f"asset_materialization.{field_name}",
                allow_zero=True,
            )
        if self.coverage is not None and not isinstance(self.coverage, DataScope):
            raise TypeError("asset_materialization.coverage 必须为空或 DataScope。")
        if self.partition_manifest_uri is not None:
            _validate_object_uri(
                self.partition_manifest_uri,
                field_name="asset_materialization.partition_manifest_uri",
            )
        if (self.partition_manifest_uri is None) != (self.partition_manifest_hash is None):
            raise ValueError("partition manifest URI 和 hash 必须同时存在或同时为空。")
        for field_name in ("partition_manifest_hash", "schema_hash", "input_hash"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, ContentHash):
                raise TypeError(f"asset_materialization.{field_name} 必须为空或 ContentHash。")
        summary = freeze_non_secret_json(
            self.final_check_summary,
            field="asset_materialization.final_check_summary",
        )
        object.__setattr__(self, "final_check_summary", summary)
        _aware(self.created_at, field_name="asset_materialization.created_at")
        _aware(
            self.finalized_at,
            field_name="asset_materialization.finalized_at",
            required=False,
        )
        outputs_complete = (
            self.coverage is not None
            and self.partition_manifest_hash is not None
            and self.schema_hash is not None
            and self.input_hash is not None
            and self.file_count > 0
            and self.byte_count > 0
        )
        if (
            self.status
            in {
                AssetMaterializationStatus.VALIDATING,
                AssetMaterializationStatus.COMMITTED,
                AssetMaterializationStatus.QUARANTINED,
            }
            and not outputs_complete
        ):
            raise ValueError("validating 及其后续状态必须冻结完整 canonical 输出证据。")
        if state.terminal:
            if self.finalized_at is None:
                raise ValueError("终态 AssetMaterialization 必须声明 finalized_at。")
            if self.finalized_at < self.created_at:
                raise ValueError("finalized_at 不能早于 created_at。")
        elif self.finalized_at is not None:
            raise ValueError("活动 AssetMaterialization 不能预填 finalized_at。")
        if (
            self.status
            in {
                AssetMaterializationStatus.COMMITTED,
                AssetMaterializationStatus.QUARANTINED,
            }
            and not summary
        ):
            raise ValueError("质量终态必须冻结 final_check_summary。")
        _validate_positive_int(self.lock_version, field_name="lock_version")

    def transition(
        self,
        target: AssetMaterializationStatus,
        *,
        occurred_at: datetime,
        coverage: DataScope | None = None,
        partition_manifest_uri: str | None = None,
        partition_manifest_hash: ContentHash | None = None,
        row_count: int | None = None,
        byte_count: int | None = None,
        file_count: int | None = None,
        schema_hash: ContentHash | None = None,
        input_hash: ContentHash | None = None,
        final_check_summary: Mapping[str, object] | None = None,
    ) -> AssetMaterialization:
        state = AssetMaterializationState(self.status).transition(target)
        _aware(occurred_at, field_name="occurred_at")
        if self.status is AssetMaterializationStatus.WRITING:
            output_values = {
                "coverage": coverage,
                "partition_manifest_uri": partition_manifest_uri,
                "partition_manifest_hash": partition_manifest_hash,
                "row_count": row_count,
                "byte_count": byte_count,
                "file_count": file_count,
                "schema_hash": schema_hash,
                "input_hash": input_hash,
            }
            if target is AssetMaterializationStatus.VALIDATING and any(
                value is None for value in output_values.values()
            ):
                raise ValueError("进入 validating 必须一次性提交全部 canonical 输出证据。")
        elif any(
            value is not None
            for value in (
                coverage,
                partition_manifest_uri,
                partition_manifest_hash,
                row_count,
                byte_count,
                file_count,
                schema_hash,
                input_hash,
            )
        ):
            raise ValueError("canonical 输出证据只能在 writing -> validating 时冻结。")
        return replace(
            self,
            status=state.status,
            coverage=coverage if coverage is not None else self.coverage,
            partition_manifest_uri=(
                partition_manifest_uri
                if partition_manifest_uri is not None
                else self.partition_manifest_uri
            ),
            partition_manifest_hash=(
                partition_manifest_hash
                if partition_manifest_hash is not None
                else self.partition_manifest_hash
            ),
            row_count=row_count if row_count is not None else self.row_count,
            byte_count=byte_count if byte_count is not None else self.byte_count,
            file_count=file_count if file_count is not None else self.file_count,
            schema_hash=schema_hash if schema_hash is not None else self.schema_hash,
            input_hash=input_hash if input_hash is not None else self.input_hash,
            final_check_summary=(
                final_check_summary if final_check_summary is not None else self.final_check_summary
            ),
            finalized_at=occurred_at if state.terminal else None,
            lock_version=self.lock_version + 1,
        )


def validate_extraction_event_references(
    event: ExtractionEvent,
    *,
    run: DataRun,
    task: DataTaskRun,
    partition: RunPartition,
    raw_object: RawObject | None,
) -> None:
    if (
        event.run_id != run.id
        or event.task_run_id != task.id
        or task.run_id != run.id
        or event.run_partition_id != partition.id
        or partition.run_id != run.id
    ):
        raise ValueError("ExtractionEvent 的 Run、TaskRun 与 RunPartition 上下文不一致。")
    if task.task_kind not in {DataTaskKind.EXTRACT_RAW, DataTaskKind.COMMIT_RAW}:
        raise ValueError("ExtractionEvent 只能由 extract_raw 或 commit_raw TaskRun 产生。")
    if (
        event.source_id != partition.source_id
        or event.source_stream_id != partition.source_stream_id
    ):
        raise ValueError("ExtractionEvent 来源必须与 RunPartition 解析结果一致。")
    if event.raw_object_id is None:
        if raw_object is not None:
            raise ValueError("未声明 raw_object_id 时不能注入 RawObject。")
    elif raw_object is None or raw_object.id != event.raw_object_id:
        raise ValueError("ExtractionEvent.raw_object_id 未解析到实际 RawObject。")


def validate_asset_materialization_references(
    materialization: AssetMaterialization,
    *,
    run: DataRun,
) -> None:
    frozen_ids = {item.id for item in run.frozen_materializations}
    if (
        materialization.run_id != run.id
        or materialization.data_asset_id != run.data_asset_id
        or materialization.data_contract_id != run.data_contract_id
        or materialization.quality_policy_version_id != run.quality_policy_version_id
        or materialization.materialization_definition_id not in frozen_ids
    ):
        raise ValueError("AssetMaterialization 必须引用 Run 冻结的资产、契约、政策和定义。")


def validate_canonical_partition_references(
    partition: CanonicalPartition,
    *,
    materialization: AssetMaterialization,
    run_partition: RunPartition,
    task: DataTaskRun,
) -> None:
    if (
        partition.asset_materialization_id != materialization.id
        or partition.run_id != materialization.run_id
        or partition.data_asset_id != materialization.data_asset_id
        or partition.data_contract_id != materialization.data_contract_id
        or partition.materialization_definition_id != materialization.materialization_definition_id
        or partition.run_partition_id != run_partition.id
        or run_partition.run_id != materialization.run_id
        or partition.created_by_task_run_id != task.id
        or task.run_id != materialization.run_id
        or task.task_kind not in {DataTaskKind.TRANSFORM, DataTaskKind.COMMIT_CANONICAL}
    ):
        raise ValueError("CanonicalPartition 的物化、分区、任务与 Run 上下文不一致。")
