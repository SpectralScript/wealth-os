"""不可变 DatasetSnapshot、追加式 AssetRelease 与发布头投影。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from types import MappingProxyType
from uuid import UUID

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import DefinitionCode
from app.domain.data.materialization_facts import AssetMaterialization
from app.domain.data.runs import DataRun
from app.domain.data.scope import DataScope, ReleaseChannel, TimeRange
from app.domain.data.state_machines import AssetMaterializationStatus

_ACTOR_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_REASON_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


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


def _validate_revision(value: int, *, field_name: str) -> None:
    _validate_positive_int(value, field_name=field_name)
    if value > 2_147_483_647:
        raise ValueError(f"{field_name} 不能超过 2147483647。")


def _aware(value: datetime, *, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")


def _validate_actor(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 160
        or _ACTOR_REF_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 160 的稳定主体引用。")


def _validate_reason_code(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) > 96
        or _REASON_CODE_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 96 的小写 snake_case。")


def _freeze_mapping_tuple(
    values: tuple[Mapping[str, object], ...],
    *,
    field_name: str,
    allow_empty: bool,
) -> tuple[Mapping[str, object], ...]:
    frozen = tuple(freeze_non_secret_json(value, field=field_name) for value in tuple(values))
    if not allow_empty and not frozen:
        raise ValueError(f"{field_name} 不能为空。")
    return frozen


@dataclass(frozen=True, order=True, slots=True)
class SnapshotInputRef:
    """上游 Snapshot 的稳定内容引用，不解析 release head。"""

    snapshot_id: str
    data_asset_id: str
    manifest_hash: ContentHash

    def __post_init__(self) -> None:
        _validate_uuid(self.snapshot_id, field_name="snapshot_input.snapshot_id")
        _validate_uuid(self.data_asset_id, field_name="snapshot_input.data_asset_id")
        if not isinstance(self.manifest_hash, ContentHash):
            raise TypeError("snapshot_input.manifest_hash 必须是 ContentHash。")

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "snapshot_id": self.snapshot_id,
                "data_asset_id": self.data_asset_id,
                "manifest_hash": self.manifest_hash,
            }
        )


@dataclass(frozen=True, slots=True)
class DatasetSnapshot:
    """一个可复现、永久不可变的 canonical 分区清单。"""

    id: str
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    data_contract_hash: ContentHash
    materialization_definition_id: str
    materialization_code: DefinitionCode
    materialization_version: int
    materialization_definition_hash: ContentHash
    asset_materialization_id: str
    created_by_run_id: str
    source_selection_policy_id: str
    quality_policy_version_id: str
    automation_policy_id: str | None
    automation_policy_revision: int | None
    canonical_partition_ids: tuple[str, ...]
    coverage: DataScope
    effective_time_range: TimeRange
    known_time_range: TimeRange
    ingested_time_range: TimeRange
    row_count: int
    byte_count: int
    file_count: int
    schema_hash: ContentHash
    input_snapshot_refs: tuple[SnapshotInputRef, ...]
    source_provenance: tuple[Mapping[str, object], ...]
    watermark_before: Mapping[str, object]
    watermark_after: Mapping[str, object]
    quality_summary: Mapping[str, object]
    degraded: bool
    degradation_reasons: tuple[str, ...]
    fallback_details: Mapping[str, object]
    as_of: datetime
    creation_reason: str
    manifest_uri: str
    created_at: datetime
    manifest_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "data_asset_id",
            "data_contract_id",
            "materialization_definition_id",
            "asset_materialization_id",
            "created_by_run_id",
            "source_selection_policy_id",
            "quality_policy_version_id",
        ):
            _validate_uuid(
                getattr(self, field_name),
                field_name=f"dataset_snapshot.{field_name}",
            )
        _validate_revision(
            self.data_contract_version,
            field_name="dataset_snapshot.data_contract_version",
        )
        _validate_revision(
            self.materialization_version,
            field_name="dataset_snapshot.materialization_version",
        )
        for field_name in (
            "data_contract_hash",
            "materialization_definition_hash",
            "schema_hash",
        ):
            if not isinstance(getattr(self, field_name), ContentHash):
                raise TypeError(f"dataset_snapshot.{field_name} 必须是 ContentHash。")
        if not isinstance(self.materialization_code, DefinitionCode):
            raise TypeError("dataset_snapshot.materialization_code 必须是 DefinitionCode。")
        if (self.automation_policy_id is None) != (self.automation_policy_revision is None):
            raise ValueError("automation_policy_id 与 revision 必须同时存在或同时为空。")
        if self.automation_policy_id is not None:
            _validate_uuid(
                self.automation_policy_id,
                field_name="dataset_snapshot.automation_policy_id",
            )
            assert self.automation_policy_revision is not None
            _validate_revision(
                self.automation_policy_revision,
                field_name="dataset_snapshot.automation_policy_revision",
            )
        partition_ids = tuple(self.canonical_partition_ids)
        if not partition_ids:
            raise ValueError("DatasetSnapshot 必须包含至少一个 CanonicalPartition。")
        if len(partition_ids) != len(set(partition_ids)):
            raise ValueError("canonical_partition_ids 不能重复。")
        for partition_id in partition_ids:
            _validate_uuid(
                partition_id,
                field_name="dataset_snapshot.canonical_partition_id",
            )
        object.__setattr__(self, "canonical_partition_ids", tuple(sorted(partition_ids)))
        if not isinstance(self.coverage, DataScope):
            raise TypeError("dataset_snapshot.coverage 必须是 DataScope。")
        for field_name in (
            "effective_time_range",
            "known_time_range",
            "ingested_time_range",
        ):
            if not isinstance(getattr(self, field_name), TimeRange):
                raise TypeError(f"dataset_snapshot.{field_name} 必须是 TimeRange。")
        for field_name in ("row_count", "byte_count", "file_count"):
            _validate_positive_int(
                getattr(self, field_name),
                field_name=f"dataset_snapshot.{field_name}",
                allow_zero=field_name == "row_count",
            )
        if self.file_count != len(partition_ids):
            raise ValueError("file_count 必须与 canonical_partition_ids 数量一致。")
        upstream = tuple(sorted(self.input_snapshot_refs))
        if any(not isinstance(item, SnapshotInputRef) for item in upstream):
            raise TypeError("input_snapshot_refs 只能包含 SnapshotInputRef。")
        if len(upstream) != len({item.snapshot_id for item in upstream}):
            raise ValueError("input_snapshot_refs 不能重复 snapshot_id。")
        if self.id in {item.snapshot_id for item in upstream}:
            raise ValueError("DatasetSnapshot 不能引用自身作为上游。")
        object.__setattr__(self, "input_snapshot_refs", upstream)
        object.__setattr__(
            self,
            "source_provenance",
            _freeze_mapping_tuple(
                self.source_provenance,
                field_name="dataset_snapshot.source_provenance",
                allow_empty=False,
            ),
        )
        for field_name in (
            "watermark_before",
            "watermark_after",
            "quality_summary",
            "fallback_details",
        ):
            object.__setattr__(
                self,
                field_name,
                freeze_non_secret_json(
                    getattr(self, field_name),
                    field=f"dataset_snapshot.{field_name}",
                ),
            )
        if not self.quality_summary:
            raise ValueError("DatasetSnapshot 必须冻结非空 quality_summary。")
        if not isinstance(self.degraded, bool):
            raise TypeError("dataset_snapshot.degraded 必须是 bool。")
        reasons = tuple(dict.fromkeys(self.degradation_reasons))
        if any(
            not isinstance(reason, str)
            or not reason
            or reason != reason.strip()
            or len(reason) > 500
            for reason in reasons
        ):
            raise ValueError("degradation_reasons 必须非空、无首尾空白且不超过 500 字符。")
        if self.degraded:
            if not reasons or not self.fallback_details:
                raise ValueError("degraded Snapshot 必须冻结原因与 fallback_details。")
        elif reasons or self.fallback_details:
            raise ValueError("非 degraded Snapshot 不能保存降级证据。")
        object.__setattr__(self, "degradation_reasons", reasons)
        for field_name in ("as_of", "created_at"):
            _aware(getattr(self, field_name), field_name=f"dataset_snapshot.{field_name}")
        if self.created_at < self.as_of:
            raise ValueError("Snapshot.created_at 不能早于 as_of。")
        _validate_reason_code(
            self.creation_reason,
            field_name="dataset_snapshot.creation_reason",
        )
        from app.domain.data.materialization_facts import _validate_object_uri

        _validate_object_uri(
            self.manifest_uri,
            field_name="dataset_snapshot.manifest_uri",
        )
        expected_hash = stable_hash(self.manifest_payload())
        if self.manifest_hash is not None and self.manifest_hash != expected_hash:
            raise ValueError("manifest_hash 与 canonical Snapshot manifest 不一致。")
        object.__setattr__(self, "manifest_hash", expected_hash)

    def manifest_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "data_asset_id": self.data_asset_id,
                "data_contract_id": self.data_contract_id,
                "data_contract_version": self.data_contract_version,
                "data_contract_hash": self.data_contract_hash,
                "materialization_definition_id": self.materialization_definition_id,
                "materialization_code": self.materialization_code,
                "materialization_version": self.materialization_version,
                "materialization_definition_hash": self.materialization_definition_hash,
                "asset_materialization_id": self.asset_materialization_id,
                "created_by_run_id": self.created_by_run_id,
                "source_selection_policy_id": self.source_selection_policy_id,
                "quality_policy_version_id": self.quality_policy_version_id,
                "automation_policy_id": self.automation_policy_id,
                "automation_policy_revision": self.automation_policy_revision,
                "canonical_partition_ids": self.canonical_partition_ids,
                "coverage": self.coverage,
                "effective_time_range": self.effective_time_range,
                "known_time_range": self.known_time_range,
                "ingested_time_range": self.ingested_time_range,
                "row_count": self.row_count,
                "byte_count": self.byte_count,
                "file_count": self.file_count,
                "schema_hash": self.schema_hash,
                "input_snapshot_refs": self.input_snapshot_refs,
                "source_provenance": self.source_provenance,
                "watermark_before": self.watermark_before,
                "watermark_after": self.watermark_after,
                "quality_summary": self.quality_summary,
                "degraded": self.degraded,
                "degradation_reasons": self.degradation_reasons,
                "fallback_details": self.fallback_details,
                "as_of": self.as_of,
                "creation_reason": self.creation_reason,
            }
        )


@dataclass(frozen=True, slots=True)
class AssetRelease:
    """将一个不可变 Snapshot 发布到用途通道的追加事件。"""

    id: str
    data_asset_id: str
    snapshot_id: str
    channel: ReleaseChannel
    generation: int
    previous_release_id: str | None
    previous_generation: int | None
    publication_reason: str
    fitness_evidence: Mapping[str, object]
    requested_by: str
    approved_by: str
    published_by: str
    published_at: datetime
    release_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in ("id", "data_asset_id", "snapshot_id"):
            _validate_uuid(
                getattr(self, field_name),
                field_name=f"asset_release.{field_name}",
            )
        if not isinstance(self.channel, ReleaseChannel):
            raise TypeError("asset_release.channel 必须是 ReleaseChannel。")
        _validate_revision(self.generation, field_name="asset_release.generation")
        if self.generation == 1:
            if self.previous_release_id is not None or self.previous_generation is not None:
                raise ValueError("首个 AssetRelease 不能声明前一 release。")
        else:
            if self.previous_release_id is None:
                raise ValueError("第二代及后续 AssetRelease 必须链接前一 release。")
            _validate_uuid(
                self.previous_release_id,
                field_name="asset_release.previous_release_id",
            )
            if self.previous_generation != self.generation - 1:
                raise ValueError("previous_generation 必须等于 generation - 1。")
        _validate_reason_code(
            self.publication_reason,
            field_name="asset_release.publication_reason",
        )
        evidence = freeze_non_secret_json(
            self.fitness_evidence,
            field="asset_release.fitness_evidence",
        )
        if not evidence:
            raise ValueError("AssetRelease 必须冻结非空 fitness_evidence。")
        object.__setattr__(self, "fitness_evidence", evidence)
        for field_name in ("requested_by", "approved_by", "published_by"):
            _validate_actor(
                getattr(self, field_name),
                field_name=f"asset_release.{field_name}",
            )
        _aware(self.published_at, field_name="asset_release.published_at")
        expected_hash = stable_hash(self.release_payload())
        if self.release_hash is not None and self.release_hash != expected_hash:
            raise ValueError("release_hash 与 canonical AssetRelease 不一致。")
        object.__setattr__(self, "release_hash", expected_hash)

    def release_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "data_asset_id": self.data_asset_id,
                "snapshot_id": self.snapshot_id,
                "channel": self.channel,
                "generation": self.generation,
                "previous_release_id": self.previous_release_id,
                "previous_generation": self.previous_generation,
                "publication_reason": self.publication_reason,
                "fitness_evidence": self.fitness_evidence,
                "requested_by": self.requested_by,
                "approved_by": self.approved_by,
                "published_by": self.published_by,
                "published_at": self.published_at,
            }
        )


@dataclass(frozen=True, slots=True)
class AssetReleaseHead:
    """每个资产与通道的当前发布投影，使用双版本 compare-and-swap。"""

    data_asset_id: str
    channel: ReleaseChannel
    asset_release_id: str
    snapshot_id: str
    generation: int
    updated_at: datetime
    lock_version: int

    def __post_init__(self) -> None:
        for field_name in ("data_asset_id", "asset_release_id", "snapshot_id"):
            _validate_uuid(
                getattr(self, field_name),
                field_name=f"asset_release_head.{field_name}",
            )
        if not isinstance(self.channel, ReleaseChannel):
            raise TypeError("asset_release_head.channel 必须是 ReleaseChannel。")
        _validate_revision(self.generation, field_name="asset_release_head.generation")
        _validate_revision(self.lock_version, field_name="asset_release_head.lock_version")
        _aware(self.updated_at, field_name="asset_release_head.updated_at")

    @classmethod
    def initialize(cls, release: AssetRelease) -> AssetReleaseHead:
        if release.generation != 1:
            raise ValueError("AssetReleaseHead 只能由 generation=1 初始化。")
        return cls(
            data_asset_id=release.data_asset_id,
            channel=release.channel,
            asset_release_id=release.id,
            snapshot_id=release.snapshot_id,
            generation=release.generation,
            updated_at=release.published_at,
            lock_version=1,
        )

    def advance(self, release: AssetRelease) -> AssetReleaseHead:
        if (
            release.data_asset_id != self.data_asset_id
            or release.channel is not self.channel
            or release.previous_release_id != self.asset_release_id
            or release.previous_generation != self.generation
            or release.generation != self.generation + 1
        ):
            raise ValueError("AssetRelease 不构成当前 Head 的严格后继。")
        if release.published_at <= self.updated_at:
            raise ValueError("后继 AssetRelease.published_at 必须严格前进。")
        return replace(
            self,
            asset_release_id=release.id,
            snapshot_id=release.snapshot_id,
            generation=release.generation,
            updated_at=release.published_at,
            lock_version=self.lock_version + 1,
        )


def validate_snapshot_references(
    snapshot: DatasetSnapshot,
    *,
    run: DataRun,
    materialization: AssetMaterialization,
    canonical_partition_ids: tuple[str, ...],
) -> None:
    frozen_definitions = {item.id: item for item in run.frozen_materializations}
    definition = frozen_definitions.get(snapshot.materialization_definition_id)
    if (
        snapshot.created_by_run_id != run.id
        or snapshot.data_asset_id != run.data_asset_id
        or snapshot.data_contract_id != run.data_contract_id
        or snapshot.source_selection_policy_id != run.source_selection_policy_id
        or snapshot.quality_policy_version_id != run.quality_policy_version_id
        or snapshot.automation_policy_id != run.automation_policy_id
        or snapshot.automation_policy_revision != run.automation_policy_revision
        or definition is None
        or snapshot.materialization_code != definition.code
        or snapshot.materialization_version != definition.version
        or snapshot.materialization_definition_hash != definition.definition_hash
    ):
        raise ValueError("DatasetSnapshot 与 Run 冻结上下文不一致。")
    if (
        materialization.id != snapshot.asset_materialization_id
        or materialization.run_id != run.id
        or materialization.data_asset_id != snapshot.data_asset_id
        or materialization.data_contract_id != snapshot.data_contract_id
        or materialization.materialization_definition_id != snapshot.materialization_definition_id
        or materialization.status is not AssetMaterializationStatus.COMMITTED
    ):
        raise ValueError("DatasetSnapshot 只能引用同一 Run 的 committed AssetMaterialization。")
    actual_partitions = tuple(sorted(canonical_partition_ids))
    if actual_partitions != snapshot.canonical_partition_ids:
        raise ValueError("DatasetSnapshot manifest 与实际 CanonicalPartition 清单不一致。")


def validate_release_references(
    release: AssetRelease,
    *,
    snapshot: DatasetSnapshot,
    previous_release: AssetRelease | None,
) -> None:
    if release.snapshot_id != snapshot.id or release.data_asset_id != snapshot.data_asset_id:
        raise ValueError("AssetRelease 必须发布同一 DataAsset 的实际 DatasetSnapshot。")
    if release.generation == 1:
        if previous_release is not None:
            raise ValueError("首个 AssetRelease 不接受 previous_release。")
        return
    if (
        previous_release is None
        or release.previous_release_id != previous_release.id
        or release.previous_generation != previous_release.generation
        or release.data_asset_id != previous_release.data_asset_id
        or release.channel is not previous_release.channel
        or release.generation != previous_release.generation + 1
    ):
        raise ValueError("AssetRelease 必须链接同一资产与通道的严格前一 generation。")
