"""OpenLineage 对齐的追加血缘事件与不可变查询凭据。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from urllib.parse import urlsplit
from uuid import UUID

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.releases import AssetRelease, DatasetSnapshot
from app.domain.data.runs import DataRun
from app.domain.data.scope import DataScope, Purpose, ReleaseChannel

_STABLE_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_FIELD_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
_JOB_NAMESPACE_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]*")
_DATASET_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")


class LineageEventType(StrEnum):
    """与 OpenLineage RunEvent.eventType 对齐的运行事件类型。"""

    START = "START"
    RUNNING = "RUNNING"
    COMPLETE = "COMPLETE"
    ABORT = "ABORT"
    FAIL = "FAIL"


class LineageDatasetKind(StrEnum):
    """内部权威 Dataset 引用的有限类型。"""

    SOURCE_STREAM = "source_stream"
    RAW_OBJECT = "raw_object"
    CANONICAL_PARTITION = "canonical_partition"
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


def _validate_positive_int(
    value: int,
    *,
    field_name: str,
    allow_zero: bool = False,
) -> None:
    minimum = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        qualifier = "非负" if allow_zero else "正"
        raise ValueError(f"{field_name} 必须是{qualifier}整数。")


def _validate_aware(value: datetime, *, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")


def _validate_stable_ref(
    value: str,
    *,
    field_name: str,
    max_length: int,
    pattern: re.Pattern[str] = _STABLE_REF_PATTERN,
) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= max_length
        or pattern.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 {max_length} 的稳定引用。")


def _validate_uri(
    value: str,
    *,
    field_name: str,
    allowed_schemes: frozenset[str],
) -> None:
    if not isinstance(value, str) or not 1 <= len(value) <= 1000:
        raise ValueError(f"{field_name} 必须是长度不超过 1000 的 URI。")
    parsed = urlsplit(value)
    if (
        parsed.scheme not in allowed_schemes
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f"{field_name} 必须是无凭证、query 和 fragment 的受控 URI。")
    if parsed.scheme == "https" and not parsed.netloc:
        raise ValueError(f"{field_name} 的 HTTPS URI 必须包含 host。")
    if parsed.scheme == "urn" and not parsed.path:
        raise ValueError(f"{field_name} 的 URN 必须包含稳定名称。")


def lineage_job_name(
    data_asset_id: str,
    materialization_definition_id: str,
) -> str:
    """从内部稳定身份派生唯一 Job name，不依赖可变显示名称。"""

    _validate_uuid(data_asset_id, field_name="lineage_job.data_asset_id")
    _validate_uuid(
        materialization_definition_id,
        field_name="lineage_job.materialization_definition_id",
    )
    return f"data_asset/{data_asset_id}/materialization_definition/{materialization_definition_id}"


@dataclass(frozen=True, slots=True)
class LineageDatasetRef:
    """OpenLineage Dataset 身份及内部权威事实引用。"""

    namespace: str
    name: str
    kind: LineageDatasetKind
    internal_id: str
    data_asset_id: str | None
    facets: Mapping[str, object]

    def __post_init__(self) -> None:
        _validate_stable_ref(
            self.namespace,
            field_name="lineage_dataset.namespace",
            max_length=255,
            pattern=_JOB_NAMESPACE_PATTERN,
        )
        _validate_stable_ref(
            self.name,
            field_name="lineage_dataset.name",
            max_length=512,
            pattern=_DATASET_NAME_PATTERN,
        )
        if not isinstance(self.kind, LineageDatasetKind):
            raise TypeError("lineage_dataset.kind 必须是 LineageDatasetKind。")
        _validate_uuid(self.internal_id, field_name="lineage_dataset.internal_id")
        if self.data_asset_id is not None:
            _validate_uuid(
                self.data_asset_id,
                field_name="lineage_dataset.data_asset_id",
            )
        if (
            self.kind
            in {
                LineageDatasetKind.CANONICAL_PARTITION,
                LineageDatasetKind.DATASET_SNAPSHOT,
            }
            and self.data_asset_id is None
        ):
            raise ValueError("canonical_partition 和 dataset_snapshot 必须冻结 data_asset_id。")
        object.__setattr__(
            self,
            "facets",
            freeze_non_secret_json(
                self.facets,
                field="lineage_dataset.facets",
            ),
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "namespace": self.namespace,
                "name": self.name,
                "kind": self.kind,
                "internal_id": self.internal_id,
                "data_asset_id": self.data_asset_id,
                "facets": self.facets,
            }
        )


def _dataset_sort_key(
    dataset: LineageDatasetRef,
) -> tuple[str, str, str, str]:
    return (
        dataset.namespace,
        dataset.name,
        dataset.kind.value,
        dataset.internal_id,
    )


def _freeze_datasets(
    datasets: tuple[LineageDatasetRef, ...],
    *,
    field_name: str,
) -> tuple[LineageDatasetRef, ...]:
    values = tuple(datasets)
    if any(not isinstance(item, LineageDatasetRef) for item in values):
        raise TypeError(f"{field_name} 只能包含 LineageDatasetRef。")
    identities = {(item.namespace, item.name, item.kind, item.internal_id) for item in values}
    if len(identities) != len(values):
        raise ValueError(f"{field_name} 不能包含重复 Dataset。")
    return tuple(sorted(values, key=_dataset_sort_key))


@dataclass(frozen=True, slots=True)
class LineageEvent:
    """只追加、可导出为 OpenLineage RunEvent 的内部血缘事实。"""

    id: str
    event_type: LineageEventType
    event_time: datetime
    producer: str
    schema_url: str
    job_namespace: str
    job_name: str
    run_id: str
    data_asset_id: str
    data_contract_id: str
    materialization_definition_id: str
    inputs: tuple[LineageDatasetRef, ...]
    outputs: tuple[LineageDatasetRef, ...]
    job_facets: Mapping[str, object]
    run_facets: Mapping[str, object]
    created_at: datetime
    event_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "run_id",
            "data_asset_id",
            "data_contract_id",
            "materialization_definition_id",
        ):
            _validate_uuid(
                getattr(self, field_name),
                field_name=f"lineage_event.{field_name}",
            )
        if not isinstance(self.event_type, LineageEventType):
            raise TypeError("lineage_event.event_type 必须是 LineageEventType。")
        for field_name in ("event_time", "created_at"):
            _validate_aware(
                getattr(self, field_name),
                field_name=f"lineage_event.{field_name}",
            )
        if self.created_at < self.event_time:
            raise ValueError("LineageEvent.created_at 不能早于 event_time。")
        _validate_uri(
            self.producer,
            field_name="lineage_event.producer",
            allowed_schemes=frozenset({"https", "urn"}),
        )
        _validate_uri(
            self.schema_url,
            field_name="lineage_event.schema_url",
            allowed_schemes=frozenset({"https"}),
        )
        _validate_stable_ref(
            self.job_namespace,
            field_name="lineage_event.job_namespace",
            max_length=255,
            pattern=_JOB_NAMESPACE_PATTERN,
        )
        expected_job_name = lineage_job_name(
            self.data_asset_id,
            self.materialization_definition_id,
        )
        if self.job_name != expected_job_name:
            raise ValueError("lineage_event.job_name 必须由资产与物化定义稳定派生。")
        inputs = _freeze_datasets(self.inputs, field_name="lineage_event.inputs")
        outputs = _freeze_datasets(self.outputs, field_name="lineage_event.outputs")
        if not inputs and not outputs:
            raise ValueError("LineageEvent 必须至少包含一个 input 或 output Dataset。")
        if self.event_type is LineageEventType.COMPLETE and not outputs:
            raise ValueError("COMPLETE LineageEvent 必须包含 output Dataset。")
        object.__setattr__(self, "inputs", inputs)
        object.__setattr__(self, "outputs", outputs)
        for field_name in ("job_facets", "run_facets"):
            object.__setattr__(
                self,
                field_name,
                freeze_non_secret_json(
                    getattr(self, field_name),
                    field=f"lineage_event.{field_name}",
                ),
            )
        expected_hash = stable_hash(self.event_payload())
        if self.event_hash is not None and self.event_hash != expected_hash:
            raise ValueError("event_hash 与 canonical LineageEvent 不一致。")
        object.__setattr__(self, "event_hash", expected_hash)

    def event_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "event_type": self.event_type,
                "event_time": self.event_time,
                "producer": self.producer,
                "schema_url": self.schema_url,
                "job_namespace": self.job_namespace,
                "job_name": self.job_name,
                "run_id": self.run_id,
                "data_asset_id": self.data_asset_id,
                "data_contract_id": self.data_contract_id,
                "materialization_definition_id": self.materialization_definition_id,
                "inputs": self.inputs,
                "outputs": self.outputs,
                "job_facets": self.job_facets,
                "run_facets": self.run_facets,
            }
        )


@dataclass(frozen=True, slots=True)
class QueryReceipt:
    """正式消费者一次有界查询的不可变、可复现访问凭据。"""

    id: str
    consumer_type: str
    consumer_id: str
    purpose: Purpose
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    snapshot_id: str
    release_id: str
    release_channel: ReleaseChannel
    release_generation: int
    release_hash: ContentHash
    scope: DataScope
    decision_time: datetime
    semantics: Mapping[str, object]
    selected_fields: tuple[str, ...]
    manifest_hash: ContentHash
    result_row_count: int
    result_truncated: bool
    result_hash: ContentHash
    quality_findings: tuple[Mapping[str, object], ...]
    degraded: bool
    fallback_details: Mapping[str, object]
    created_at: datetime
    query_hash: ContentHash | None = field(default=None)
    receipt_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "data_asset_id",
            "data_contract_id",
            "snapshot_id",
            "release_id",
        ):
            _validate_uuid(
                getattr(self, field_name),
                field_name=f"query_receipt.{field_name}",
            )
        _validate_stable_ref(
            self.consumer_type,
            field_name="query_receipt.consumer_type",
            max_length=64,
            pattern=_CODE_PATTERN,
        )
        _validate_stable_ref(
            self.consumer_id,
            field_name="query_receipt.consumer_id",
            max_length=256,
        )
        if not isinstance(self.purpose, Purpose):
            raise TypeError("query_receipt.purpose 必须是 Purpose。")
        _validate_positive_int(
            self.data_contract_version,
            field_name="query_receipt.data_contract_version",
        )
        if not isinstance(self.release_channel, ReleaseChannel):
            raise TypeError("query_receipt.release_channel 必须是 ReleaseChannel。")
        _validate_positive_int(
            self.release_generation,
            field_name="query_receipt.release_generation",
        )
        for field_name in ("release_hash", "manifest_hash", "result_hash"):
            if not isinstance(getattr(self, field_name), ContentHash):
                raise TypeError(f"query_receipt.{field_name} 必须是 ContentHash。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("query_receipt.scope 必须是 DataScope。")
        for field_name in ("decision_time", "created_at"):
            _validate_aware(
                getattr(self, field_name),
                field_name=f"query_receipt.{field_name}",
            )
        if self.created_at < self.decision_time:
            raise ValueError("QueryReceipt.created_at 不能早于 decision_time。")
        semantics = freeze_non_secret_json(
            self.semantics,
            field="query_receipt.semantics",
        )
        if not semantics:
            raise ValueError("QueryReceipt 必须冻结非空 semantics。")
        object.__setattr__(self, "semantics", semantics)
        fields = tuple(self.selected_fields)
        if (
            not fields
            or len(fields) != len(set(fields))
            or any(
                not isinstance(item, str)
                or len(item) > 128
                or _FIELD_PATTERN.fullmatch(item) is None
                for item in fields
            )
        ):
            raise ValueError("selected_fields 必须是非空、无重复的受控字段名。")
        object.__setattr__(self, "selected_fields", fields)
        _validate_positive_int(
            self.result_row_count,
            field_name="query_receipt.result_row_count",
            allow_zero=True,
        )
        if not isinstance(self.result_truncated, bool):
            raise TypeError("query_receipt.result_truncated 必须是 bool。")
        findings = tuple(
            freeze_non_secret_json(
                value,
                field="query_receipt.quality_findings",
            )
            for value in tuple(self.quality_findings)
        )
        object.__setattr__(self, "quality_findings", findings)
        if not isinstance(self.degraded, bool):
            raise TypeError("query_receipt.degraded 必须是 bool。")
        fallback = freeze_non_secret_json(
            self.fallback_details,
            field="query_receipt.fallback_details",
        )
        if self.degraded != bool(fallback):
            raise ValueError("degraded 与 fallback_details 必须同时存在或同时为空。")
        object.__setattr__(self, "fallback_details", fallback)
        expected_query_hash = stable_hash(self.query_payload())
        if self.query_hash is not None and self.query_hash != expected_query_hash:
            raise ValueError("query_hash 与 canonical 查询上下文不一致。")
        object.__setattr__(self, "query_hash", expected_query_hash)
        expected_receipt_hash = stable_hash(self.receipt_payload())
        if self.receipt_hash is not None and self.receipt_hash != expected_receipt_hash:
            raise ValueError("receipt_hash 与 canonical QueryReceipt 不一致。")
        object.__setattr__(self, "receipt_hash", expected_receipt_hash)

    def query_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "data_asset_id": self.data_asset_id,
                "data_contract_id": self.data_contract_id,
                "data_contract_version": self.data_contract_version,
                "snapshot_id": self.snapshot_id,
                "release_id": self.release_id,
                "release_channel": self.release_channel,
                "release_generation": self.release_generation,
                "scope": self.scope,
                "decision_time": self.decision_time,
                "semantics": self.semantics,
                "selected_fields": self.selected_fields,
            }
        )

    def receipt_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "id": self.id,
                "consumer_type": self.consumer_type,
                "consumer_id": self.consumer_id,
                "purpose": self.purpose,
                "query_hash": self.query_hash,
                "manifest_hash": self.manifest_hash,
                "release_hash": self.release_hash,
                "result_row_count": self.result_row_count,
                "result_truncated": self.result_truncated,
                "result_hash": self.result_hash,
                "quality_findings": self.quality_findings,
                "degraded": self.degraded,
                "fallback_details": self.fallback_details,
                "created_at": self.created_at,
            }
        )


def validate_lineage_event_references(
    event: LineageEvent,
    *,
    run: DataRun,
) -> None:
    definitions = {item.id for item in run.frozen_materializations}
    if (
        event.run_id != run.id
        or event.data_asset_id != run.data_asset_id
        or event.data_contract_id != run.data_contract_id
        or event.materialization_definition_id not in definitions
        or event.job_name
        != lineage_job_name(
            run.data_asset_id,
            event.materialization_definition_id,
        )
    ):
        raise ValueError("LineageEvent 必须引用 Run 冻结的资产、契约与物化定义。")


def validate_query_receipt_references(
    receipt: QueryReceipt,
    *,
    snapshot: DatasetSnapshot,
    release: AssetRelease,
) -> None:
    if (
        receipt.data_asset_id != snapshot.data_asset_id
        or receipt.data_contract_id != snapshot.data_contract_id
        or receipt.data_contract_version != snapshot.data_contract_version
        or receipt.snapshot_id != snapshot.id
        or receipt.manifest_hash != snapshot.manifest_hash
    ):
        raise ValueError("QueryReceipt 必须冻结实际 DatasetSnapshot 的契约与 manifest。")
    if (
        receipt.release_id != release.id
        or receipt.release_channel is not release.channel
        or receipt.release_generation != release.generation
        or receipt.release_hash != release.release_hash
        or receipt.snapshot_id != release.snapshot_id
        or receipt.data_asset_id != release.data_asset_id
    ):
        raise ValueError("QueryReceipt 必须冻结实际 AssetRelease 及其 generation。")
