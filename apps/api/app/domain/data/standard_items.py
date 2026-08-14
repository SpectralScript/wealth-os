"""L2 标准数据项的定义、物理存储与可复用覆盖契约。"""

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
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import AssetKey
from app.domain.data.materializations import (
    MaterializationDefinition,
    MaterializationInputKind,
    MaterializationJoinRole,
)
from app.domain.data.orchestration import MaterializationKind
from app.domain.data.releases import SnapshotInputRef
from app.domain.data.scope import DataScope
from app.domain.data.source_replicas import SourceReplicaDefinitionRegistry

_FIELD_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_MIN_FILE_SIZE = 8 * 1024 * 1024
_MAX_FILE_SIZE = 1024 * 1024 * 1024


class StandardDataShape(StrEnum):
    SMALL_SNAPSHOT = "small_snapshot"
    APPEND_TIMESERIES = "append_timeseries"
    MUTABLE_SERIES = "mutable_series"
    REVISIONED_FACTS = "revisioned_facts"
    EFFECTIVE_INTERVALS = "effective_intervals"
    SMALL_REVISIONED_SERIES = "small_revisioned_series"
    DOCUMENT_INDEX = "document_index"


class StandardDataPartitionGranularity(StrEnum):
    NONE = "none"
    DAY = "day"
    MONTH = "month"
    YEAR = "year"
    EXPLICIT = "explicit"


class StandardDataRefreshMode(StrEnum):
    CLOSED_IMMUTABLE = "closed_immutable"
    MUTABLE_WINDOW = "mutable_window"
    REVISIONED = "revisioned"
    SNAPSHOT_REPLACE = "snapshot_replace"


class StandardDataProjectionMode(StrEnum):
    NONE = "none"
    CURRENT = "current"
    EFFECTIVE_INTERVAL = "effective_interval"
    TIME_SERIES = "time_series"


class StandardDataProvenanceMode(StrEnum):
    PARTITION = "partition"
    ROW = "row"


class StandardDataCoverageStatus(StrEnum):
    COMPLETE = "complete"
    COMPLETE_EMPTY = "complete_empty"


def _field(value: str, *, name: str) -> str:
    if not isinstance(value, str) or len(value) > 128 or _FIELD_PATTERN.fullmatch(value) is None:
        raise ValueError(f"{name} 必须是长度不超过 128 的小写 snake_case。")
    return value


def _uuid(value: str, *, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} 必须是字符串。")
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{name} 必须是规范 UUID。")


def _aware(value: datetime | None, *, name: str) -> None:
    if value is not None and (
        not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None
    ):
        raise ValueError(f"{name} 必须为空或带明确时区。")


def standard_input_snapshot_hash(
    input_snapshot_refs: tuple[SnapshotInputRef, ...],
) -> ContentHash:
    """计算与输入顺序无关的 L1 Snapshot 集合身份。"""

    values = tuple(sorted(input_snapshot_refs))
    if not values or any(not isinstance(item, SnapshotInputRef) for item in values):
        raise ValueError("L2 转换必须冻结至少一个有效 SnapshotInputRef。")
    if len(values) != len({item.data_asset_id for item in values}):
        raise ValueError("每个 L1 DataAsset 只能绑定一个输入 Snapshot。")
    return stable_hash(values)


def standard_scope_identity_hash(scope: DataScope) -> ContentHash:
    """计算排除时间范围后的 L2 对象/分区身份，供重叠区间索引使用。"""

    if not isinstance(scope, DataScope):
        raise TypeError("scope 必须是 DataScope。")
    return stable_hash(
        {
            "partitions": scope.partitions,
            "entity_ids": scope.entity_ids,
        }
    )


def standard_materialization_fingerprint(
    *,
    definition: MaterializationDefinition,
    contract: DataContract,
    scope: DataScope,
    input_snapshot_refs: tuple[SnapshotInputRef, ...],
    parameters: Mapping[str, object],
) -> ContentHash:
    """冻结转换实现、契约、scope、参数和全部 L1 输入内容身份。"""

    if not isinstance(definition, MaterializationDefinition):
        raise TypeError("definition 必须是 MaterializationDefinition。")
    if definition.materialization_kind is not MaterializationKind.TRANSFORMATION:
        raise ValueError("L2 materialization fingerprint 只适用于 transformation。")
    if not isinstance(contract, DataContract) or definition.data_contract_id != contract.id:
        raise ValueError("definition 与 contract 上下文不一致。")
    if not isinstance(scope, DataScope):
        raise TypeError("scope 必须是 DataScope。")
    frozen_parameters = freeze_non_secret_json(parameters, field="standard.parameters")
    refs = tuple(sorted(input_snapshot_refs))
    input_hash = standard_input_snapshot_hash(refs)
    return stable_hash(
        {
            "version": 1,
            "data_contract_id": contract.id,
            "data_contract_version": contract.version,
            "data_contract_hash": contract.definition_hash,
            "materialization_definition_id": definition.id,
            "materialization_version": definition.version,
            "materialization_definition_hash": definition.definition_hash,
            "transform_ref": definition.transform_ref,
            "transform_version": definition.transform_version,
            "transform_code_hash": definition.code_hash,
            "scope": scope,
            "input_snapshot_refs": refs,
            "input_snapshot_hash": input_hash,
            "parameters": frozen_parameters,
        }
    )


@dataclass(frozen=True, slots=True)
class StandardDataStorageProfile:
    """描述 L2 权威 Parquet 的物理布局与失效语义。"""

    shape: StandardDataShape
    partition_granularity: StandardDataPartitionGranularity
    partition_time_field: str | None
    sort_fields: tuple[str, ...]
    refresh_mode: StandardDataRefreshMode
    projection_mode: StandardDataProjectionMode
    provenance_mode: StandardDataProvenanceMode
    target_file_size_bytes: int
    mutable_window_days: int | None
    negative_ttl_seconds: int
    retain_revisions: bool

    def __post_init__(self) -> None:
        for name, expected in (
            ("shape", StandardDataShape),
            ("partition_granularity", StandardDataPartitionGranularity),
            ("refresh_mode", StandardDataRefreshMode),
            ("projection_mode", StandardDataProjectionMode),
            ("provenance_mode", StandardDataProvenanceMode),
        ):
            if not isinstance(getattr(self, name), expected):
                raise TypeError(f"standard_data_profile.{name} 类型无效。")
        if self.partition_granularity is StandardDataPartitionGranularity.NONE:
            if self.partition_time_field is not None:
                raise ValueError("none 分区不能声明 partition_time_field。")
        elif self.partition_granularity is not StandardDataPartitionGranularity.EXPLICIT:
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
        if self.refresh_mode is StandardDataRefreshMode.MUTABLE_WINDOW:
            if (
                isinstance(self.mutable_window_days, bool)
                or not isinstance(self.mutable_window_days, int)
                or not 1 <= self.mutable_window_days <= 3660
            ):
                raise ValueError("mutable_window 模式必须声明有效 mutable_window_days。")
        elif self.mutable_window_days is not None:
            raise ValueError("只有 mutable_window 模式可以声明 mutable_window_days。")
        revisioned = {
            StandardDataShape.REVISIONED_FACTS,
            StandardDataShape.SMALL_REVISIONED_SERIES,
        }
        if self.shape in revisioned:
            if not self.retain_revisions:
                raise ValueError("revisioned 标准数据必须 retain_revisions。")
            if self.refresh_mode is not StandardDataRefreshMode.REVISIONED:
                raise ValueError("revisioned 标准数据必须使用 revisioned refresh_mode。")
        elif self.retain_revisions:
            raise ValueError("只有 revisioned 标准数据可以 retain_revisions。")
        if self.projection_mode is StandardDataProjectionMode.CURRENT and self.shape not in {
            StandardDataShape.SMALL_SNAPSHOT,
            StandardDataShape.EFFECTIVE_INTERVALS,
            StandardDataShape.DOCUMENT_INDEX,
        }:
            raise ValueError("current typed projection 只适用于小型快照、有效区间或文档索引。")
        if (
            self.projection_mode is StandardDataProjectionMode.EFFECTIVE_INTERVAL
            and self.shape is not StandardDataShape.EFFECTIVE_INTERVALS
        ):
            raise ValueError("effective_interval projection 只适用于有效区间数据。")
        if self.projection_mode is StandardDataProjectionMode.TIME_SERIES and self.shape not in {
            StandardDataShape.SMALL_REVISIONED_SERIES,
            StandardDataShape.MUTABLE_SERIES,
        }:
            raise ValueError("time_series projection 只适用于小型或可变时间序列。")

    def contract_partition_spec(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "fields": [] if self.partition_time_field is None else [self.partition_time_field],
                "transform": self.partition_granularity.value,
            }
        )

    def contract_freshness_policy(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "refresh_mode": self.refresh_mode.value,
                "mutable_window_days": self.mutable_window_days,
                "negative_ttl_seconds": self.negative_ttl_seconds,
                "invalidate_on_input_snapshot_change": True,
            }
        )

    def contract_storage_policy(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "format": "parquet",
                "compression": "zstd",
                "manifest": "canonical_v1",
                "standard_data": {
                    "version": 1,
                    "shape": self.shape.value,
                    "partition_granularity": self.partition_granularity.value,
                    "partition_time_field": self.partition_time_field,
                    "sort_fields": self.sort_fields,
                    "refresh_mode": self.refresh_mode.value,
                    "projection_mode": self.projection_mode.value,
                    "provenance_mode": self.provenance_mode.value,
                    "target_file_size_bytes": self.target_file_size_bytes,
                    "mutable_window_days": self.mutable_window_days,
                    "negative_ttl_seconds": self.negative_ttl_seconds,
                    "retain_revisions": self.retain_revisions,
                    "invalidate_on_input_snapshot_change": True,
                },
            }
        )

    @classmethod
    def from_contract(cls, contract: DataContract) -> StandardDataStorageProfile:
        policy = contract.storage_policy
        if (
            policy.get("format") != "parquet"
            or policy.get("compression") != "zstd"
            or policy.get("manifest") != "canonical_v1"
        ):
            raise ValueError("L2 结构化权威载荷必须使用 Parquet + Zstd + canonical manifest。")
        value = policy.get("standard_data")
        if not isinstance(value, Mapping) or value.get("version") != 1:
            raise ValueError("DataContract 缺少 standard_data storage profile v1。")
        if value.get("invalidate_on_input_snapshot_change") is not True:
            raise ValueError("L2 storage profile 必须按输入 Snapshot 变化失效。")
        sort_fields = value.get("sort_fields")
        if not isinstance(sort_fields, (list, tuple)):
            raise TypeError("standard_data.sort_fields 必须是数组。")
        return cls(
            shape=StandardDataShape(value["shape"]),
            partition_granularity=StandardDataPartitionGranularity(value["partition_granularity"]),
            partition_time_field=value.get("partition_time_field"),
            sort_fields=tuple(sort_fields),
            refresh_mode=StandardDataRefreshMode(value["refresh_mode"]),
            projection_mode=StandardDataProjectionMode(value["projection_mode"]),
            provenance_mode=StandardDataProvenanceMode(value["provenance_mode"]),
            target_file_size_bytes=value["target_file_size_bytes"],
            mutable_window_days=value.get("mutable_window_days"),
            negative_ttl_seconds=value["negative_ttl_seconds"],
            retain_revisions=value["retain_revisions"],
        )


def _contains_forbidden_source_switch(value: object) -> bool:
    forbidden = ("fallback", "cross_check", "crosscheck", "validation", "supplement")
    if isinstance(value, str):
        normalized = value.casefold().replace("-", "_")
        return any(token in normalized for token in forbidden)
    if isinstance(value, Mapping):
        return any(
            _contains_forbidden_source_switch(key) or _contains_forbidden_source_switch(item)
            for key, item in value.items()
        )
    if isinstance(value, (list, tuple)):
        return any(_contains_forbidden_source_switch(item) for item in value)
    return False


@dataclass(frozen=True, slots=True)
class StandardDataDefinition:
    """把通用 AssetDefinition 收紧为只读取 L1 Snapshot 的 L2 定义。"""

    asset_definition: AssetDefinition
    storage_profile: StandardDataStorageProfile

    def __post_init__(self) -> None:
        if not isinstance(self.asset_definition, AssetDefinition):
            raise TypeError("asset_definition 必须是 AssetDefinition。")
        if not isinstance(self.storage_profile, StandardDataStorageProfile):
            raise TypeError("storage_profile 必须是 StandardDataStorageProfile。")
        asset = self.asset_definition.asset
        contract = self.asset_definition.contract
        if asset.data_layer is not DataLayer.STANDARD:
            raise ValueError("L2 StandardDataDefinition 的 DataAsset 必须是 standard。")
        if asset.asset_subtype != self.storage_profile.shape.value:
            raise ValueError("L2 DataAsset.asset_subtype 必须与 storage profile shape 一致。")
        if StandardDataStorageProfile.from_contract(contract) != self.storage_profile:
            raise ValueError("DataContract.storage_policy 与 L2 storage profile 不一致。")
        if stable_hash(contract.partition_spec) != stable_hash(
            self.storage_profile.contract_partition_spec()
        ):
            raise ValueError("DataContract.partition_spec 与 L2 storage profile 不一致。")
        raw_sort_fields = contract.sort_spec.get("fields", ())
        if not isinstance(raw_sort_fields, (list, tuple)):
            raise TypeError("DataContract.sort_spec.fields 必须是数组。")
        if tuple(raw_sort_fields) != self.storage_profile.sort_fields:
            raise ValueError("DataContract.sort_spec 与 L2 storage profile 不一致。")
        schema_fields = contract.schema_definition.get("fields", ())
        if not isinstance(schema_fields, (list, tuple)):
            raise TypeError("DataContract.schema_definition.fields 必须是数组。")
        field_names = {item.get("name") for item in schema_fields if isinstance(item, Mapping)}
        primary_key_fields = tuple(contract.primary_key)
        if not primary_key_fields:
            raise ValueError("L2 DataContract 必须声明业务主键。")
        missing_primary_key = set(primary_key_fields) - field_names
        if missing_primary_key:
            raise ValueError(
                "L2 业务主键引用了 schema 中不存在的字段：" + ", ".join(sorted(missing_primary_key))
            )
        if (
            self.storage_profile.partition_time_field is not None
            and self.storage_profile.partition_time_field not in primary_key_fields
        ):
            raise ValueError("L2 时间分区字段必须进入业务主键，才能准确合并部分物化结果。")
        required_fields = set(self.storage_profile.sort_fields)
        if self.storage_profile.partition_time_field is not None:
            required_fields.add(self.storage_profile.partition_time_field)
        missing = required_fields - field_names
        if missing:
            raise ValueError(
                "L2 storage profile 引用了 schema 中不存在的字段：" + ", ".join(sorted(missing))
            )
        for definition in self.asset_definition.materializations:
            if definition.materialization_kind is not MaterializationKind.TRANSFORMATION:
                raise ValueError("L2 物化只能使用 transformation。")
            if any(
                item.input_kind is not MaterializationInputKind.ASSET_SNAPSHOT
                for item in definition.inputs
            ):
                raise ValueError("L2 物化只能读取上游 L1 Snapshot。")
            if any(
                item.join_role is MaterializationJoinRole.CROSS_CHECK for item in definition.inputs
            ):
                raise ValueError("L2 标准数据不允许使用 cross_check 输入。")
            if any(
                _contains_forbidden_source_switch(item.selection_policy)
                for item in definition.inputs
            ):
                raise ValueError("L2 标准数据不允许声明 fallback 或交叉核验策略。")
            upstream_asset_keys = tuple(
                item.upstream_asset_key
                for item in definition.inputs
                if item.upstream_asset_key is not None
            )
            if len(upstream_asset_keys) != len(set(upstream_asset_keys)):
                raise ValueError("L2 单次物化中每个上游 L1 DataAsset 只能绑定一次。")

    @property
    def asset_key(self) -> AssetKey:
        return self.asset_definition.asset.asset_key


class StandardDataDefinitionRegistry:
    """L2 注册表；注册时验证所有直接上游都已登记为 L1。"""

    def __init__(
        self,
        definitions: tuple[StandardDataDefinition, ...] = (),
        *,
        source_replica_registry: SourceReplicaDefinitionRegistry | None = None,
    ) -> None:
        values = tuple(definitions)
        if any(not isinstance(item, StandardDataDefinition) for item in values):
            raise TypeError("StandardDataDefinitionRegistry 只能注册 L2 定义。")
        keys = [item.asset_key for item in values]
        if len(keys) != len(set(keys)):
            raise ValueError("StandardDataDefinitionRegistry 的 asset_key 不能重复。")
        l1_registry = source_replica_registry or SourceReplicaDefinitionRegistry()
        available_l1 = {item.asset_key for item in l1_registry.list_all()}
        for item in values:
            missing = set(item.asset_definition.upstream_asset_keys) - available_l1
            if missing:
                raise ValueError(
                    "L2 只能直接依赖已注册的 L1 来源副本："
                    + ", ".join(sorted(key.value for key in missing))
                )
        self._definitions = tuple(sorted(values, key=lambda item: item.asset_key.value))
        self._by_key = MappingProxyType({item.asset_key: item for item in self._definitions})

    def get(self, asset_key: AssetKey) -> StandardDataDefinition:
        try:
            return self._by_key[asset_key]
        except KeyError:
            raise KeyError(f"未注册 L2 标准数据项：{asset_key.value}。") from None

    def list_all(self) -> tuple[StandardDataDefinition, ...]:
        return self._definitions

    def asset_definitions(self) -> tuple[AssetDefinition, ...]:
        return tuple(item.asset_definition for item in self._definitions)


@dataclass(frozen=True, slots=True)
class StandardDataCoverageEvidence:
    """精确绑定 L1 输入内容的 L2 追加式覆盖证据。"""

    id: str
    data_asset_id: str
    data_contract_id: str
    run_id: str
    run_partition_id: str
    scope: DataScope
    input_snapshot_refs: tuple[SnapshotInputRef, ...]
    input_snapshot_hash: ContentHash
    materialization_fingerprint: ContentHash
    status: StandardDataCoverageStatus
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
            "run_id",
            "run_partition_id",
        ):
            _uuid(getattr(self, name), name=f"standard_coverage.{name}")
        if self.canonical_partition_id is not None:
            _uuid(self.canonical_partition_id, name="standard_coverage.canonical_partition_id")
        if not isinstance(self.scope, DataScope):
            raise TypeError("standard_coverage.scope 必须是 DataScope。")
        refs = tuple(sorted(self.input_snapshot_refs))
        expected_input_hash = standard_input_snapshot_hash(refs)
        if self.input_snapshot_hash != expected_input_hash:
            raise ValueError("input_snapshot_hash 与输入 Snapshot 集合不一致。")
        object.__setattr__(self, "input_snapshot_refs", refs)
        if not isinstance(self.materialization_fingerprint, ContentHash):
            raise TypeError("materialization_fingerprint 必须是 ContentHash。")
        if not isinstance(self.status, StandardDataCoverageStatus):
            raise TypeError("standard_coverage.status 类型无效。")
        if isinstance(self.row_count, bool) or not isinstance(self.row_count, int):
            raise TypeError("standard_coverage.row_count 必须是整数。")
        if self.status is StandardDataCoverageStatus.COMPLETE:
            if self.row_count < 1 or self.canonical_partition_id is None:
                raise ValueError("complete 必须有正 row_count 和 canonical_partition_id。")
        elif self.row_count != 0 or self.canonical_partition_id is not None:
            raise ValueError("complete_empty 必须 row_count=0 且无 canonical_partition_id。")
        _aware(self.observed_watermark, name="standard_coverage.observed_watermark")
        _aware(self.fresh_until, name="standard_coverage.fresh_until")
        _aware(self.recorded_at, name="standard_coverage.recorded_at")
        if self.fresh_until <= self.recorded_at:
            raise ValueError("fresh_until 必须晚于 recorded_at。")

    @property
    def scope_hash(self) -> ContentHash:
        return stable_hash(self.scope)

    @property
    def scope_identity_hash(self) -> ContentHash:
        return standard_scope_identity_hash(self.scope)

    def is_reusable(
        self,
        *,
        at: datetime,
        input_snapshot_refs: tuple[SnapshotInputRef, ...],
        materialization_fingerprint: ContentHash | None = None,
    ) -> bool:
        _aware(at, name="at")
        return (
            at < self.fresh_until
            and self.input_snapshot_hash == standard_input_snapshot_hash(input_snapshot_refs)
            and (
                materialization_fingerprint is None
                or self.materialization_fingerprint == materialization_fingerprint
            )
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "id": self.id,
                "data_asset_id": self.data_asset_id,
                "data_contract_id": self.data_contract_id,
                "run_id": self.run_id,
                "run_partition_id": self.run_partition_id,
                "scope": self.scope,
                "scope_hash": self.scope_hash,
                "input_snapshot_refs": self.input_snapshot_refs,
                "input_snapshot_hash": self.input_snapshot_hash,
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
class StandardDataCoverageExpectation:
    """一个 L2 原子分区与当前 L1 输入、转换实现的精确可复用身份。"""

    scope: DataScope
    input_snapshot_refs: tuple[SnapshotInputRef, ...]
    materialization_fingerprint: ContentHash

    def __post_init__(self) -> None:
        if not isinstance(self.scope, DataScope):
            raise TypeError("standard_data_expectation.scope 必须是 DataScope。")
        refs = tuple(sorted(self.input_snapshot_refs))
        standard_input_snapshot_hash(refs)
        object.__setattr__(self, "input_snapshot_refs", refs)
        if not isinstance(self.materialization_fingerprint, ContentHash):
            raise TypeError(
                "standard_data_expectation.materialization_fingerprint 必须是 ContentHash。"
            )

    @property
    def scope_hash(self) -> ContentHash:
        return stable_hash(self.scope)

    @property
    def input_snapshot_hash(self) -> ContentHash:
        return standard_input_snapshot_hash(self.input_snapshot_refs)


__all__ = (
    "StandardDataCoverageEvidence",
    "StandardDataCoverageExpectation",
    "StandardDataCoverageStatus",
    "StandardDataDefinition",
    "StandardDataDefinitionRegistry",
    "StandardDataPartitionGranularity",
    "StandardDataProjectionMode",
    "StandardDataProvenanceMode",
    "StandardDataRefreshMode",
    "StandardDataShape",
    "StandardDataStorageProfile",
    "standard_input_snapshot_hash",
    "standard_materialization_fingerprint",
    "standard_scope_identity_hash",
)
