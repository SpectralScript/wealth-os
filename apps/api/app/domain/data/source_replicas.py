"""L1 来源副本的存储、刷新与覆盖证据契约。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from app.domain.data.asset_definitions import AssetDefinition
from app.domain.data.assets import DataContract, DataLayer
from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.identifiers import AssetKey
from app.domain.data.materializations import MaterializationInputKind
from app.domain.data.orchestration import MaterializationKind
from app.domain.data.scope import DataScope

_FIELD_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_MIN_FILE_SIZE = 8 * 1024 * 1024
_MAX_FILE_SIZE = 1024 * 1024 * 1024


class SourceReplicaShape(StrEnum):
    SMALL_SNAPSHOT = "small_snapshot"
    APPEND_TIMESERIES = "append_timeseries"
    MUTABLE_SERIES = "mutable_series"
    REVISIONED_FACTS = "revisioned_facts"
    EFFECTIVE_INTERVALS = "effective_intervals"
    SMALL_REVISIONED_SERIES = "small_revisioned_series"
    DOCUMENT_INDEX = "document_index"


class SourceReplicaPartitionGranularity(StrEnum):
    NONE = "none"
    DAY = "day"
    MONTH = "month"
    YEAR = "year"
    EXPLICIT = "explicit"


class SourceReplicaRefreshMode(StrEnum):
    CLOSED_IMMUTABLE = "closed_immutable"
    MUTABLE_WINDOW = "mutable_window"
    REVISIONED = "revisioned"
    SNAPSHOT_REPLACE = "snapshot_replace"


class SourceReplicaProjectionMode(StrEnum):
    NONE = "none"
    CURRENT = "current"
    EFFECTIVE_INTERVAL = "effective_interval"
    TIME_SERIES = "time_series"


class SourceReplicaCoverageStatus(StrEnum):
    COMPLETE = "complete"
    COMPLETE_EMPTY = "complete_empty"


@dataclass(frozen=True, slots=True)
class SourceReplicaDefinition:
    """把通用 AssetDefinition 收紧为只读取外部 SourceStream 的 L1 定义。"""

    asset_definition: AssetDefinition
    storage_profile: SourceReplicaStorageProfile

    def __post_init__(self) -> None:
        if not isinstance(self.asset_definition, AssetDefinition):
            raise TypeError("asset_definition 必须是 AssetDefinition。")
        if not isinstance(self.storage_profile, SourceReplicaStorageProfile):
            raise TypeError("storage_profile 必须是 SourceReplicaStorageProfile。")
        asset = self.asset_definition.asset
        contract = self.asset_definition.contract
        if asset.data_layer is not DataLayer.SOURCE_REPLICA:
            raise ValueError("L1 SourceReplicaDefinition 的 DataAsset 必须是 source_replica。")
        if asset.asset_subtype != self.storage_profile.shape.value:
            raise ValueError("L1 DataAsset.asset_subtype 必须与 storage profile shape 一致。")
        if SourceReplicaStorageProfile.from_contract(contract) != self.storage_profile:
            raise ValueError("DataContract.storage_policy 与 L1 storage profile 不一致。")
        if stable_hash(contract.partition_spec) != stable_hash(
            self.storage_profile.contract_partition_spec()
        ):
            raise ValueError("DataContract.partition_spec 与 L1 storage profile 不一致。")
        raw_sort_fields = contract.sort_spec.get("fields", ())
        if not isinstance(raw_sort_fields, (list, tuple)):
            raise TypeError("DataContract.sort_spec.fields 必须是数组。")
        if tuple(raw_sort_fields) != self.storage_profile.sort_fields:
            raise ValueError("DataContract.sort_spec 与 L1 storage profile 不一致。")
        schema_fields = contract.schema_definition.get("fields", ())
        if not isinstance(schema_fields, (list, tuple)):
            raise TypeError("DataContract.schema_definition.fields 必须是数组。")
        field_names = {item.get("name") for item in schema_fields if isinstance(item, Mapping)}
        primary_key_fields = tuple(contract.primary_key)
        if not primary_key_fields:
            raise ValueError("L1 DataContract 必须声明来源行的业务主键。")
        missing_primary_key = set(primary_key_fields) - field_names
        if missing_primary_key:
            raise ValueError(
                "L1 业务主键引用了 schema 中不存在的字段：" + ", ".join(sorted(missing_primary_key))
            )
        if (
            self.storage_profile.partition_time_field is not None
            and self.storage_profile.partition_time_field not in primary_key_fields
        ):
            raise ValueError("L1 时间分区字段必须进入业务主键，才能准确合并来源行。")
        required_fields = set(self.storage_profile.sort_fields)
        if self.storage_profile.partition_time_field is not None:
            required_fields.add(self.storage_profile.partition_time_field)
        missing = required_fields - field_names
        if missing:
            raise ValueError(
                "L1 storage profile 引用了 schema 中不存在的字段：" + ", ".join(sorted(missing))
            )
        allowed_kinds = {
            MaterializationKind.INGESTION,
            MaterializationKind.IMPORT,
            MaterializationKind.DOCUMENT,
        }
        for definition in self.asset_definition.materializations:
            if definition.materialization_kind not in allowed_kinds:
                raise ValueError("L1 物化只能使用 ingestion/import/document。")
            if any(
                item.input_kind is not MaterializationInputKind.SOURCE_STREAM
                for item in definition.inputs
            ):
                raise ValueError("L1 物化只能直接读取 SourceStream，不能依赖上游 Snapshot。")
            if len(definition.inputs) != 1:
                raise ValueError("L1 单次物化必须且只能绑定一个 SourceStream 输入。")

    @property
    def asset_key(self) -> AssetKey:
        return self.asset_definition.asset.asset_key


class SourceReplicaDefinitionRegistry:
    """具体 L1 数据项后续只需向这个确定性 registry 注册定义。"""

    def __init__(self, definitions: tuple[SourceReplicaDefinition, ...] = ()) -> None:
        values = tuple(definitions)
        if any(not isinstance(item, SourceReplicaDefinition) for item in values):
            raise TypeError("SourceReplicaDefinitionRegistry 只能注册 L1 定义。")
        keys = [item.asset_key for item in values]
        if len(keys) != len(set(keys)):
            raise ValueError("SourceReplicaDefinitionRegistry 的 asset_key 不能重复。")
        self._definitions = tuple(sorted(values, key=lambda item: item.asset_key.value))
        self._by_key = MappingProxyType({item.asset_key: item for item in self._definitions})

    def get(self, asset_key: AssetKey) -> SourceReplicaDefinition:
        try:
            return self._by_key[asset_key]
        except KeyError:
            raise KeyError(f"未注册 L1 来源副本：{asset_key.value}。") from None

    def list_all(self) -> tuple[SourceReplicaDefinition, ...]:
        return self._definitions

    def asset_definitions(self) -> tuple[AssetDefinition, ...]:
        return tuple(item.asset_definition for item in self._definitions)


def _field(value: str, *, name: str) -> str:
    if not isinstance(value, str) or len(value) > 128 or _FIELD_PATTERN.fullmatch(value) is None:
        raise ValueError(f"{name} 必须是长度不超过 128 的小写 snake_case。")
    return value


def _uuid(value: str, *, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} 必须是字符串。")
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{name} 必须是规范 UUID。") from None


def _aware(value: datetime | None, *, name: str) -> None:
    if value is not None and (
        not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None
    ):
        raise ValueError(f"{name} 必须为空或带明确时区。")


@dataclass(frozen=True, slots=True)
class SourceReplicaStorageProfile:
    """描述一个 L1 资产的物理布局；字段 schema 仍由 DataContract 负责。"""

    shape: SourceReplicaShape
    partition_granularity: SourceReplicaPartitionGranularity
    partition_time_field: str | None
    sort_fields: tuple[str, ...]
    refresh_mode: SourceReplicaRefreshMode
    projection_mode: SourceReplicaProjectionMode
    target_file_size_bytes: int
    mutable_window_days: int | None
    negative_ttl_seconds: int
    retain_revisions: bool

    def __post_init__(self) -> None:
        for name, expected in (
            ("shape", SourceReplicaShape),
            ("partition_granularity", SourceReplicaPartitionGranularity),
            ("refresh_mode", SourceReplicaRefreshMode),
            ("projection_mode", SourceReplicaProjectionMode),
        ):
            if not isinstance(getattr(self, name), expected):
                raise TypeError(f"source_replica_profile.{name} 类型无效。")
        if self.partition_granularity is SourceReplicaPartitionGranularity.NONE:
            if self.partition_time_field is not None:
                raise ValueError("none 分区不能声明 partition_time_field。")
        elif self.partition_granularity is not SourceReplicaPartitionGranularity.EXPLICIT:
            if self.partition_time_field is None:
                raise ValueError("日期分区必须声明 partition_time_field。")
            _field(self.partition_time_field, name="partition_time_field")
        elif self.partition_time_field is not None:
            _field(self.partition_time_field, name="partition_time_field")

        values = tuple(self.sort_fields)
        if not values or len(values) != len(set(values)):
            raise ValueError("sort_fields 必须非空且不能重复。")
        for value in values:
            _field(value, name="sort_fields")
        object.__setattr__(self, "sort_fields", values)

        if (
            isinstance(self.target_file_size_bytes, bool)
            or not _MIN_FILE_SIZE <= self.target_file_size_bytes <= _MAX_FILE_SIZE
        ):
            raise ValueError("target_file_size_bytes 必须在 8 MiB 到 1 GiB 之间。")
        if (
            isinstance(self.negative_ttl_seconds, bool)
            or not 60 <= self.negative_ttl_seconds <= 7 * 24 * 3600
        ):
            raise ValueError("negative_ttl_seconds 必须在 60 秒到 7 天之间。")
        if self.refresh_mode is SourceReplicaRefreshMode.MUTABLE_WINDOW:
            if (
                isinstance(self.mutable_window_days, bool)
                or not isinstance(self.mutable_window_days, int)
                or not 1 <= self.mutable_window_days <= 3660
            ):
                raise ValueError("mutable_window 模式必须声明有效 mutable_window_days。")
        elif self.mutable_window_days is not None:
            raise ValueError("只有 mutable_window 模式可以声明 mutable_window_days。")
        if self.shape in {
            SourceReplicaShape.REVISIONED_FACTS,
            SourceReplicaShape.SMALL_REVISIONED_SERIES,
        }:
            if not self.retain_revisions:
                raise ValueError("revisioned 数据必须 retain_revisions。")
            if self.refresh_mode is not SourceReplicaRefreshMode.REVISIONED:
                raise ValueError("revisioned 数据必须使用 revisioned refresh_mode。")
        elif self.retain_revisions:
            raise ValueError("只有 revisioned 数据可以 retain_revisions。")
        if self.projection_mode is SourceReplicaProjectionMode.CURRENT and self.shape not in {
            SourceReplicaShape.SMALL_SNAPSHOT,
            SourceReplicaShape.EFFECTIVE_INTERVALS,
            SourceReplicaShape.DOCUMENT_INDEX,
        }:
            raise ValueError("current typed projection 只适用于小型快照、有效区间或文档索引。")
        if (
            self.projection_mode is SourceReplicaProjectionMode.EFFECTIVE_INTERVAL
            and self.shape is not SourceReplicaShape.EFFECTIVE_INTERVALS
        ):
            raise ValueError("effective_interval typed projection 只适用于有效区间数据。")
        if self.projection_mode is SourceReplicaProjectionMode.TIME_SERIES and self.shape not in {
            SourceReplicaShape.SMALL_REVISIONED_SERIES,
            SourceReplicaShape.MUTABLE_SERIES,
        }:
            raise ValueError("time_series typed projection 只适用于小型或可变时间序列。")

    def contract_partition_spec(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "fields": (
                    [] if self.partition_time_field is None else [self.partition_time_field]
                ),
                "transform": self.partition_granularity.value,
            }
        )

    def contract_freshness_policy(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "refresh_mode": self.refresh_mode.value,
                "mutable_window_days": self.mutable_window_days,
                "negative_ttl_seconds": self.negative_ttl_seconds,
            }
        )

    def contract_storage_policy(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "format": "parquet",
                "compression": "zstd",
                "manifest": "canonical_v1",
                "source_replica": {
                    "version": 1,
                    "shape": self.shape.value,
                    "partition_granularity": self.partition_granularity.value,
                    "partition_time_field": self.partition_time_field,
                    "sort_fields": self.sort_fields,
                    "refresh_mode": self.refresh_mode.value,
                    "projection_mode": self.projection_mode.value,
                    "target_file_size_bytes": self.target_file_size_bytes,
                    "mutable_window_days": self.mutable_window_days,
                    "negative_ttl_seconds": self.negative_ttl_seconds,
                    "retain_revisions": self.retain_revisions,
                },
            }
        )

    @classmethod
    def from_contract(cls, contract: DataContract) -> SourceReplicaStorageProfile:
        policy = contract.storage_policy
        if (
            policy.get("format") != "parquet"
            or policy.get("compression") != "zstd"
            or policy.get("manifest") != "canonical_v1"
        ):
            raise ValueError("L1 结构化权威载荷必须使用 Parquet + Zstd + canonical manifest。")
        value = policy.get("source_replica")
        if not isinstance(value, Mapping) or value.get("version") != 1:
            raise ValueError("DataContract 缺少 source_replica storage profile v1。")
        sort_fields = value.get("sort_fields")
        if not isinstance(sort_fields, (list, tuple)):
            raise TypeError("source_replica.sort_fields 必须是数组。")
        return cls(
            shape=SourceReplicaShape(value["shape"]),
            partition_granularity=SourceReplicaPartitionGranularity(value["partition_granularity"]),
            partition_time_field=value.get("partition_time_field"),
            sort_fields=tuple(sort_fields),
            refresh_mode=SourceReplicaRefreshMode(value["refresh_mode"]),
            projection_mode=SourceReplicaProjectionMode(value["projection_mode"]),
            target_file_size_bytes=value["target_file_size_bytes"],
            mutable_window_days=value.get("mutable_window_days"),
            negative_ttl_seconds=value["negative_ttl_seconds"],
            retain_revisions=value["retain_revisions"],
        )


@dataclass(frozen=True, slots=True)
class SourceReplicaCoverageEvidence:
    """L1 精确 scope 的追加式覆盖证据，包含成功空结果。"""

    id: str
    data_asset_id: str
    data_contract_id: str
    source_id: str
    source_stream_id: str
    run_id: str
    run_partition_id: str
    scope: DataScope
    materialization_fingerprint: ContentHash
    status: SourceReplicaCoverageStatus
    canonical_partition_id: str | None
    row_count: int
    observed_watermark: datetime | None
    fresh_until: datetime
    recorded_at: datetime

    def __post_init__(self) -> None:
        for name in (
            "id",
            "data_asset_id",
            "data_contract_id",
            "source_id",
            "source_stream_id",
            "run_id",
            "run_partition_id",
        ):
            _uuid(getattr(self, name), name=f"coverage_evidence.{name}")
        if self.canonical_partition_id is not None:
            _uuid(
                self.canonical_partition_id,
                name="coverage_evidence.canonical_partition_id",
            )
        if not isinstance(self.scope, DataScope):
            raise TypeError("coverage_evidence.scope 必须是 DataScope。")
        if not isinstance(self.materialization_fingerprint, ContentHash):
            raise TypeError("materialization_fingerprint 必须是 ContentHash。")
        if not isinstance(self.status, SourceReplicaCoverageStatus):
            raise TypeError("coverage_evidence.status 类型无效。")
        if isinstance(self.row_count, bool) or not isinstance(self.row_count, int):
            raise TypeError("coverage_evidence.row_count 必须是整数。")
        if self.status is SourceReplicaCoverageStatus.COMPLETE:
            if self.row_count < 1 or self.canonical_partition_id is None:
                raise ValueError("complete 必须有正 row_count 和 canonical_partition_id。")
        elif self.row_count != 0 or self.canonical_partition_id is not None:
            raise ValueError("complete_empty 必须 row_count=0 且无 canonical_partition_id。")
        _aware(self.observed_watermark, name="coverage_evidence.observed_watermark")
        _aware(self.fresh_until, name="coverage_evidence.fresh_until")
        _aware(self.recorded_at, name="coverage_evidence.recorded_at")
        if self.fresh_until <= self.recorded_at:
            raise ValueError("fresh_until 必须晚于 recorded_at。")

    @property
    def scope_hash(self) -> ContentHash:
        return stable_hash(self.scope)

    def is_reusable(
        self,
        *,
        at: datetime,
        materialization_fingerprint: ContentHash | None = None,
    ) -> bool:
        _aware(at, name="at")
        return at < self.fresh_until and (
            materialization_fingerprint is None
            or self.materialization_fingerprint == materialization_fingerprint
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "id": self.id,
                "data_asset_id": self.data_asset_id,
                "data_contract_id": self.data_contract_id,
                "source_id": self.source_id,
                "source_stream_id": self.source_stream_id,
                "run_id": self.run_id,
                "run_partition_id": self.run_partition_id,
                "scope": self.scope,
                "scope_hash": self.scope_hash,
                "materialization_fingerprint": self.materialization_fingerprint,
                "status": self.status.value,
                "canonical_partition_id": self.canonical_partition_id,
                "row_count": self.row_count,
                "observed_watermark": self.observed_watermark,
                "fresh_until": self.fresh_until,
                "recorded_at": self.recorded_at,
            }
        )


@dataclass(frozen=True, slots=True)
class SourceReplicaCoverageExpectation:
    """一个 L1 原子分区在当前实现下的精确可复用身份。"""

    scope: DataScope
    materialization_fingerprint: ContentHash

    def __post_init__(self) -> None:
        if not isinstance(self.scope, DataScope):
            raise TypeError("source_replica_expectation.scope 必须是 DataScope。")
        if not isinstance(self.materialization_fingerprint, ContentHash):
            raise TypeError(
                "source_replica_expectation.materialization_fingerprint 必须是 ContentHash。"
            )

    @property
    def scope_hash(self) -> ContentHash:
        return stable_hash(self.scope)


__all__ = (
    "SourceReplicaDefinition",
    "SourceReplicaDefinitionRegistry",
    "SourceReplicaCoverageEvidence",
    "SourceReplicaCoverageExpectation",
    "SourceReplicaCoverageStatus",
    "SourceReplicaPartitionGranularity",
    "SourceReplicaProjectionMode",
    "SourceReplicaRefreshMode",
    "SourceReplicaShape",
    "SourceReplicaStorageProfile",
)
