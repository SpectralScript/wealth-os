"""与来源无关的数据资产身份和版本化数据契约。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import AssetKey, ContractVersion
from app.domain.data.state_machines import (
    DefinitionLifecycle,
    DefinitionStatus,
    DefinitionValidationMode,
)

_FIELD_NAME_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_ACTOR_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_FORBIDDEN_SOURCE_FIELD_KEYS = frozenset(
    {
        "original_field",
        "provider_field",
        "raw_field",
        "source_field",
    }
)


class AssetKind(StrEnum):
    REFERENCE = "reference"
    TIMESERIES = "timeseries"
    EVENT = "event"
    DOCUMENT = "document"
    DERIVED = "derived"


class DataLayer(StrEnum):
    SOURCE_REPLICA = "source_replica"
    STANDARD = "standard"
    DERIVED = "derived"
    APPLICATION_DATASET = "application_dataset"


class DataClassification(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class AssetVisibility(StrEnum):
    PRIVATE = "private"
    DOMAIN = "domain"
    ORGANIZATION = "organization"
    PUBLIC = "public"


class AssetStatus(StrEnum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    RETIRED = "retired"


class ContractCompatibility(StrEnum):
    BACKWARD = "backward"
    FORWARD = "forward"
    BREAKING = "breaking"


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None


def _validate_aware_datetime(value: datetime | None, *, field_name: str) -> None:
    if value is not None and (
        not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None
    ):
        raise ValueError(f"{field_name} 必须为空或带明确时区。")


def _validate_text(
    value: str,
    *,
    field_name: str,
    max_length: int,
    allow_empty: bool = False,
) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    if value != value.strip() or len(value) > max_length or (not allow_empty and not value):
        qualifier = "可为空、无首尾空白" if allow_empty else "非空、无首尾空白"
        raise ValueError(f"{field_name} 必须{qualifier}且不超过 {max_length} 字符。")


def _validate_actor_ref(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 160
        or _ACTOR_REF_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 160 的稳定主体引用。")


def _validate_field_name(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) > 128
        or _FIELD_NAME_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 128 的小写 snake_case。")


def _schema_fields(schema_definition: Mapping[str, object]) -> dict[str, Mapping[str, object]]:
    fields = schema_definition.get("fields")
    if not isinstance(fields, (list, tuple)) or not fields:
        raise ValueError("schema_definition.fields 必须是非空数组。")
    result: dict[str, Mapping[str, object]] = {}
    for index, raw_field in enumerate(fields):
        if not isinstance(raw_field, Mapping):
            raise TypeError(f"schema_definition.fields[{index}] 必须是 object。")
        missing = {"name", "type", "unit", "nullable", "description"} - set(raw_field)
        if missing:
            raise ValueError(
                f"schema_definition.fields[{index}] 缺少必填属性：{', '.join(sorted(missing))}。"
            )
        forbidden = _FORBIDDEN_SOURCE_FIELD_KEYS & set(raw_field)
        if forbidden:
            raise ValueError(
                "公共 schema 不能保存来源原始字段映射；"
                f"请放入 MaterializationDefinition：{', '.join(sorted(forbidden))}。"
            )
        name = raw_field["name"]
        _validate_field_name(name, field_name=f"schema_definition.fields[{index}].name")
        if name in result:
            raise ValueError(f"schema_definition.fields 中存在重复字段：{name}。")
        field_type = raw_field["type"]
        _validate_text(
            field_type,
            field_name=f"schema_definition.fields[{index}].type",
            max_length=96,
        )
        unit = raw_field["unit"]
        if unit is not None:
            _validate_text(
                unit,
                field_name=f"schema_definition.fields[{index}].unit",
                max_length=96,
            )
        if not isinstance(raw_field["nullable"], bool):
            raise TypeError(f"schema_definition.fields[{index}].nullable 必须是 bool。")
        _validate_text(
            raw_field["description"],
            field_name=f"schema_definition.fields[{index}].description",
            max_length=1000,
        )
        result[name] = raw_field
    return result


def _freeze_string_tuple(
    values: tuple[str, ...],
    *,
    field_name: str,
    allow_empty: bool,
) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise TypeError(f"{field_name} 必须是 tuple。")
    if not allow_empty and not values:
        raise ValueError(f"{field_name} 不能为空。")
    if len(values) != len(set(values)):
        raise ValueError(f"{field_name} 不能包含重复字段。")
    for value in values:
        _validate_field_name(value, field_name=field_name)
    return values


@dataclass(frozen=True, slots=True)
class DataAsset:
    """不绑定来源、物理表或物化方式的稳定目录身份。"""

    id: str
    asset_key: AssetKey
    name: str
    description: str
    domain: str
    owner: str
    asset_kind: AssetKind
    classification: DataClassification
    visibility: AssetVisibility
    status: AssetStatus
    created_at: datetime
    data_layer: DataLayer = DataLayer.STANDARD
    asset_subtype: str | None = None

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="data_asset.id")
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("data_asset.asset_key 必须是 AssetKey。")
        _validate_text(self.name, field_name="data_asset.name", max_length=160)
        _validate_text(
            self.description,
            field_name="data_asset.description",
            max_length=4000,
            allow_empty=True,
        )
        _validate_text(self.domain, field_name="data_asset.domain", max_length=96)
        _validate_actor_ref(self.owner, field_name="data_asset.owner")
        if not isinstance(self.asset_kind, AssetKind):
            raise TypeError("data_asset.asset_kind 必须是 AssetKind。")
        if not isinstance(self.data_layer, DataLayer):
            raise TypeError("data_asset.data_layer 必须是 DataLayer。")
        if self.asset_subtype is not None:
            _validate_field_name(self.asset_subtype, field_name="data_asset.asset_subtype")
        if not isinstance(self.classification, DataClassification):
            raise TypeError("data_asset.classification 必须是 DataClassification。")
        if not isinstance(self.visibility, AssetVisibility):
            raise TypeError("data_asset.visibility 必须是 AssetVisibility。")
        if not isinstance(self.status, AssetStatus):
            raise TypeError("data_asset.status 必须是 AssetStatus。")
        if self.created_at is None:
            raise ValueError("data_asset.created_at 必须带明确时区。")
        _validate_aware_datetime(self.created_at, field_name="data_asset.created_at")

    def deprecate(self) -> DataAsset:
        if self.status is not AssetStatus.ACTIVE:
            raise ValueError("只有 active DataAsset 可以进入 deprecated。")
        return replace(self, status=AssetStatus.DEPRECATED)

    def retire(self) -> DataAsset:
        if self.status is not AssetStatus.DEPRECATED:
            raise ValueError("只有 deprecated DataAsset 可以进入 retired。")
        return replace(self, status=AssetStatus.RETIRED)


@dataclass(frozen=True, slots=True)
class DataContract:
    """资产某个版本的结构、时间、存储和访问契约。"""

    id: str
    data_asset_id: str
    version: ContractVersion
    status: DefinitionStatus
    schema_definition: Mapping[str, object]
    primary_key: tuple[str, ...]
    entity_keys: tuple[str, ...]
    grain: Mapping[str, object]
    partition_spec: Mapping[str, object]
    sort_spec: Mapping[str, object]
    effective_time_field: str
    known_time_field: str
    ingested_time_field: str
    timezone: str
    frequency: str
    currency_semantics: Mapping[str, object]
    normalization_semantics: Mapping[str, object]
    contract_constraints: Mapping[str, object]
    freshness_policy: Mapping[str, object]
    retention_policy: Mapping[str, object]
    storage_policy: Mapping[str, object]
    preview_policy: Mapping[str, object]
    access_policy: Mapping[str, object]
    default_quality_policy_version_id: str | None
    compatibility: ContractCompatibility | None
    created_by: str
    published_at: datetime | None
    created_at: datetime
    schema_hash: ContentHash | None = field(default=None)
    definition_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="data_contract.id")
        _validate_uuid(self.data_asset_id, field_name="data_contract.data_asset_id")
        if not isinstance(self.version, ContractVersion):
            raise TypeError("data_contract.version 必须是 ContractVersion。")
        if not isinstance(self.status, DefinitionStatus):
            raise TypeError("data_contract.status 必须是 DefinitionStatus。")
        DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=self.status,
        )
        if self.default_quality_policy_version_id is not None:
            _validate_uuid(
                self.default_quality_policy_version_id,
                field_name="default_quality_policy_version_id",
            )
        if int(self.version) == 1:
            if self.compatibility is not None:
                raise ValueError("首个 DataContract 版本没有前序版本，compatibility 必须为空。")
        elif not isinstance(self.compatibility, ContractCompatibility):
            raise ValueError("第二版及后续 DataContract 必须声明相对前版的 compatibility。")
        _validate_actor_ref(self.created_by, field_name="data_contract.created_by")
        _validate_aware_datetime(self.published_at, field_name="data_contract.published_at")
        if self.created_at is None:
            raise ValueError("data_contract.created_at 必须带明确时区。")
        _validate_aware_datetime(self.created_at, field_name="data_contract.created_at")
        if self.status in {
            DefinitionStatus.ACTIVE,
            DefinitionStatus.DEPRECATED,
            DefinitionStatus.RETIRED,
        }:
            if self.published_at is None:
                raise ValueError("已发布 DataContract 必须保存 published_at。")
        elif self.published_at is not None:
            raise ValueError("尚未 active 的 DataContract 不能保存 published_at。")

        schema_definition = freeze_non_secret_json(
            self.schema_definition,
            field="data_contract.schema_definition",
        )
        schema_fields = _schema_fields(schema_definition)
        primary_key = _freeze_string_tuple(
            self.primary_key,
            field_name="primary_key",
            allow_empty=False,
        )
        entity_keys = _freeze_string_tuple(
            self.entity_keys,
            field_name="entity_keys",
            allow_empty=True,
        )
        time_fields = (
            self.effective_time_field,
            self.known_time_field,
            self.ingested_time_field,
        )
        for field_name, value in zip(
            ("effective_time_field", "known_time_field", "ingested_time_field"),
            time_fields,
            strict=True,
        ):
            _validate_field_name(value, field_name=field_name)
        if len(set(time_fields)) != 3:
            raise ValueError("effective、known、ingested 三时态必须使用三个不同字段。")
        referenced_fields = set(primary_key) | set(entity_keys) | set(time_fields)
        missing_fields = referenced_fields - set(schema_fields)
        if missing_fields:
            raise ValueError(
                f"键和三时态引用了 schema 中不存在的字段：{', '.join(sorted(missing_fields))}。"
            )
        nullable_keys = {
            name for name in referenced_fields if schema_fields[name]["nullable"] is True
        }
        if nullable_keys:
            raise ValueError(
                f"主键、实体键和三时态字段不能 nullable：{', '.join(sorted(nullable_keys))}。"
            )
        _validate_text(self.timezone, field_name="timezone", max_length=64)
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError:
            raise ValueError(f"timezone 不是有效 IANA 时区：{self.timezone}。") from None
        _validate_text(self.frequency, field_name="frequency", max_length=64)

        frozen_policies: dict[str, Mapping[str, object]] = {}
        for field_name in (
            "grain",
            "partition_spec",
            "sort_spec",
            "currency_semantics",
            "normalization_semantics",
            "contract_constraints",
            "freshness_policy",
            "retention_policy",
            "storage_policy",
            "preview_policy",
            "access_policy",
        ):
            frozen_policies[field_name] = freeze_non_secret_json(
                getattr(self, field_name),
                field=f"data_contract.{field_name}",
            )

        object.__setattr__(self, "schema_definition", schema_definition)
        object.__setattr__(self, "primary_key", primary_key)
        object.__setattr__(self, "entity_keys", entity_keys)
        for policy_name, policy_value in frozen_policies.items():
            object.__setattr__(self, policy_name, policy_value)

        expected_schema_hash = stable_hash(schema_definition)
        if self.schema_hash is not None and self.schema_hash != expected_schema_hash:
            raise ValueError("schema_hash 与 canonical schema_definition 不一致。")
        object.__setattr__(self, "schema_hash", expected_schema_hash)

        expected_definition_hash = stable_hash(self.definition_payload())
        if self.definition_hash is not None and self.definition_hash != expected_definition_hash:
            raise ValueError("definition_hash 与 canonical DataContract 定义不一致。")
        object.__setattr__(self, "definition_hash", expected_definition_hash)

    def definition_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "data_asset_id": self.data_asset_id,
                "version": int(self.version),
                "schema_definition": self.schema_definition,
                "primary_key": self.primary_key,
                "entity_keys": self.entity_keys,
                "grain": self.grain,
                "partition_spec": self.partition_spec,
                "sort_spec": self.sort_spec,
                "effective_time_field": self.effective_time_field,
                "known_time_field": self.known_time_field,
                "ingested_time_field": self.ingested_time_field,
                "timezone": self.timezone,
                "frequency": self.frequency,
                "currency_semantics": self.currency_semantics,
                "normalization_semantics": self.normalization_semantics,
                "contract_constraints": self.contract_constraints,
                "freshness_policy": self.freshness_policy,
                "retention_policy": self.retention_policy,
                "storage_policy": self.storage_policy,
                "preview_policy": self.preview_policy,
                "access_policy": self.access_policy,
                "default_quality_policy_version_id": self.default_quality_policy_version_id,
                "compatibility": (
                    self.compatibility.value if self.compatibility is not None else None
                ),
            }
        )

    def transition(self, target: DefinitionStatus, *, occurred_at: datetime) -> DataContract:
        if occurred_at is None:
            raise ValueError("occurred_at 必须带明确时区。")
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        lifecycle = DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=self.status,
        ).transition(target)
        published_at = self.published_at
        if lifecycle.status is DefinitionStatus.ACTIVE:
            published_at = occurred_at
        return replace(self, status=lifecycle.status, published_at=published_at)


def assess_contract_compatibility(
    previous: DataContract,
    candidate: DataContract,
) -> ContractCompatibility:
    """以消费者安全为中心判断相邻 schema 版本的兼容性。"""

    if previous.data_asset_id != candidate.data_asset_id:
        raise ValueError("只能比较同一 DataAsset 的 DataContract。")
    if int(candidate.version) != int(previous.version) + 1:
        raise ValueError("DataContract compatibility 只能比较严格相邻版本。")

    structural_attributes = (
        "primary_key",
        "entity_keys",
        "effective_time_field",
        "known_time_field",
        "ingested_time_field",
        "timezone",
        "frequency",
        "currency_semantics",
        "normalization_semantics",
    )
    if any(getattr(previous, name) != getattr(candidate, name) for name in structural_attributes):
        return ContractCompatibility.BREAKING

    old_fields = _schema_fields(previous.schema_definition)
    new_fields = _schema_fields(candidate.schema_definition)
    if set(old_fields) - set(new_fields):
        return ContractCompatibility.BREAKING
    for name, old_field in old_fields.items():
        new_field = new_fields[name]
        for attribute in ("type", "unit", "nullable"):
            if old_field[attribute] != new_field[attribute]:
                return ContractCompatibility.BREAKING

    added_fields = set(new_fields) - set(old_fields)
    if not added_fields:
        return ContractCompatibility.BACKWARD
    nullable_additions = {name for name in added_fields if new_fields[name]["nullable"] is True}
    if nullable_additions == added_fields:
        return ContractCompatibility.BACKWARD
    if not nullable_additions:
        return ContractCompatibility.FORWARD
    return ContractCompatibility.BREAKING


def validate_successor_contract(previous: DataContract, candidate: DataContract) -> None:
    """验证新版本声明与可重复计算的兼容性结论一致。"""

    assessed = assess_contract_compatibility(previous, candidate)
    if candidate.compatibility is not assessed:
        declared = candidate.compatibility.value if candidate.compatibility else "none"
        raise ValueError(
            f"DataContract compatibility 声明为 {declared}，实际应为 {assessed.value}。"
        )
