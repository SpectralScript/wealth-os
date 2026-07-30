"""资产物化定义、受控转换引用与冻结输入关系。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from app.domain.data.assets import DataContract
from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import (
    AssetCheckCode,
    AssetKey,
    CapabilityCode,
    DefinitionCode,
    PartitionPlannerRegistryKey,
    TransformRegistryKey,
)
from app.domain.data.orchestration import MaterializationKind
from app.domain.data.state_machines import (
    DefinitionLifecycle,
    DefinitionStatus,
    DefinitionValidationMode,
)

_INPUT_NAME_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_ACTOR_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_FORBIDDEN_RUNTIME_FIELD_FRAGMENTS = frozenset(
    {
        "queue",
        "release_channel",
        "release_head",
        "release_id",
        "snapshot_id",
        "source_id",
        "source_stream_id",
    }
)


class MaterializationInputKind(StrEnum):
    SOURCE_STREAM = "source_stream"
    ASSET_SNAPSHOT = "asset_snapshot"


class MaterializationJoinRole(StrEnum):
    PRIMARY = "primary"
    LOOKUP = "lookup"
    ENRICHMENT = "enrichment"
    CROSS_CHECK = "cross_check"


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None


def _validate_revision(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field_name} 必须是整数。")
    if not 1 <= value <= 2_147_483_647:
        raise ValueError(f"{field_name} 必须在 1 到 2147483647 之间。")


def _validate_aware_datetime(value: datetime | None, *, field_name: str) -> None:
    if value is not None and (
        not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None
    ):
        raise ValueError(f"{field_name} 必须为空或带明确时区。")


def _validate_actor_ref(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 160
        or _ACTOR_REF_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 160 的稳定主体引用。")


def _forbidden_runtime_paths(value: object, *, prefix: str = "") -> tuple[str, ...]:
    paths: list[str] = []
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("物化定义 JSON object 的 key 必须是字符串。")
            path = f"{prefix}.{key}" if prefix else key
            normalized = key.lower()
            if any(fragment in normalized for fragment in _FORBIDDEN_RUNTIME_FIELD_FRAGMENTS):
                paths.append(path)
            paths.extend(_forbidden_runtime_paths(item, prefix=path))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            paths.extend(_forbidden_runtime_paths(item, prefix=f"{prefix}[{index}]"))
    return tuple(paths)


def freeze_materialization_json(
    value: Mapping[str, object],
    *,
    field_name: str,
) -> Mapping[str, object]:
    """冻结定义 JSON，并阻止 secret 与运行时解析结果渗入设计时定义。"""

    frozen = freeze_non_secret_json(value, field=field_name)
    forbidden_paths = _forbidden_runtime_paths(frozen)
    if forbidden_paths:
        raise ValueError(
            f"{field_name} 不能保存 queue、Source、Snapshot 或 release head 等运行时选择："
            f"{', '.join(forbidden_paths)}。"
        )
    return frozen


def _validate_parameter_name(value: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) > 96
        or _INPUT_NAME_PATTERN.fullmatch(value) is None
    ):
        raise ValueError("参数名称必须是长度不超过 96 的小写 snake_case。")


def _matches_json_type(value: object, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, (list, tuple))
    if expected == "object":
        return isinstance(value, Mapping)
    return False


def _validate_default_value(
    value: object,
    schema: Mapping[str, object],
    *,
    path: str,
) -> None:
    expected_type = schema.get("type")
    expected_types: tuple[str, ...]
    if isinstance(expected_type, str):
        expected_types = (expected_type,)
    elif isinstance(expected_type, (list, tuple)) and all(
        isinstance(item, str) for item in expected_type
    ):
        expected_types = tuple(expected_type)
    else:
        raise ValueError(f"{path}.type 必须是字符串或字符串数组。")
    supported_types = {"null", "boolean", "integer", "number", "string", "array", "object"}
    if not set(expected_types) <= supported_types:
        raise ValueError(f"{path}.type 包含不支持的 JSON Schema 类型。")
    if not any(_matches_json_type(value, item) for item in expected_types):
        raise ValueError(f"{path} 的默认值不符合声明类型。")
    enum_values = schema.get("enum")
    if enum_values is not None:
        if not isinstance(enum_values, (list, tuple)) or value not in enum_values:
            raise ValueError(f"{path} 的默认值不在 enum 中。")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if isinstance(minimum, (int, float)) and value < minimum:
            raise ValueError(f"{path} 的默认值小于 minimum。")
        if isinstance(maximum, (int, float)) and value > maximum:
            raise ValueError(f"{path} 的默认值大于 maximum。")


def _validate_parameter_contract(
    parameter_schema: Mapping[str, object],
    default_parameters: Mapping[str, object],
) -> None:
    if parameter_schema.get("type") != "object":
        raise ValueError("parameter_schema.type 必须是 object。")
    if parameter_schema.get("additionalProperties") is not False:
        raise ValueError("parameter_schema 必须显式设置 additionalProperties=false。")
    properties = parameter_schema.get("properties")
    if not isinstance(properties, Mapping):
        raise ValueError("parameter_schema.properties 必须是 object。")
    required = parameter_schema.get("required", ())
    if not isinstance(required, (list, tuple)) or not all(
        isinstance(item, str) for item in required
    ):
        raise ValueError("parameter_schema.required 必须是字符串数组。")
    property_names = set(properties)
    for name in property_names:
        _validate_parameter_name(name)
        if not isinstance(properties[name], Mapping):
            raise TypeError(f"parameter_schema.properties.{name} 必须是 object。")
    unknown_required = set(required) - property_names
    if unknown_required:
        raise ValueError(
            f"parameter_schema.required 引用了未知参数：{', '.join(sorted(unknown_required))}。"
        )
    unknown_defaults = set(default_parameters) - property_names
    if unknown_defaults:
        raise ValueError(
            f"default_parameters 包含 schema 未声明参数：{', '.join(sorted(unknown_defaults))}。"
        )
    for name, value in default_parameters.items():
        property_schema = properties[name]
        assert isinstance(property_schema, Mapping)
        _validate_default_value(
            value,
            property_schema,
            path=f"default_parameters.{name}",
        )


@dataclass(frozen=True, slots=True)
class MaterializationResourcePolicy:
    memory_mb: int
    timeout_seconds: int
    max_rows: int
    max_output_bytes: int

    def __post_init__(self) -> None:
        limits = {
            "memory_mb": (self.memory_mb, 64, 65_536),
            "timeout_seconds": (self.timeout_seconds, 1, 86_400),
            "max_rows": (self.max_rows, 1, 1_000_000_000),
            "max_output_bytes": (self.max_output_bytes, 1, 1_099_511_627_776),
        }
        for field_name, (value, minimum, maximum) in limits.items():
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"resource_policy.{field_name} 必须是整数。")
            if not minimum <= value <= maximum:
                raise ValueError(
                    f"resource_policy.{field_name} 必须在 {minimum} 到 {maximum} 之间。"
                )

    def to_canonical_value(self) -> dict[str, int]:
        return {
            "memory_mb": self.memory_mb,
            "timeout_seconds": self.timeout_seconds,
            "max_rows": self.max_rows,
            "max_output_bytes": self.max_output_bytes,
        }


@dataclass(frozen=True, slots=True)
class MaterializationInput:
    input_name: str
    sequence: int
    input_kind: MaterializationInputKind
    stream_capability_code: CapabilityCode | None
    upstream_asset_key: AssetKey | None
    required: bool
    join_role: MaterializationJoinRole
    request_mapping: Mapping[str, object]
    selection_policy: Mapping[str, object]
    required_schema_hash: ContentHash
    allow_empty: bool
    completeness_rule: Mapping[str, object]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.input_name, str)
            or len(self.input_name) > 96
            or _INPUT_NAME_PATTERN.fullmatch(self.input_name) is None
        ):
            raise ValueError("input_name 必须是长度不超过 96 的小写 snake_case。")
        _validate_revision(self.sequence, field_name="materialization_input.sequence")
        if not isinstance(self.input_kind, MaterializationInputKind):
            raise TypeError("input_kind 必须是 MaterializationInputKind。")
        if self.input_kind is MaterializationInputKind.SOURCE_STREAM:
            if not isinstance(self.stream_capability_code, CapabilityCode):
                raise ValueError("source_stream 输入必须声明 stream_capability_code。")
            if self.upstream_asset_key is not None:
                raise ValueError("source_stream 输入不能声明 upstream_asset_key。")
        else:
            if not isinstance(self.upstream_asset_key, AssetKey):
                raise ValueError("asset_snapshot 输入必须声明 upstream_asset_key。")
            if self.stream_capability_code is not None:
                raise ValueError("asset_snapshot 输入不能声明 stream_capability_code。")
            if self.request_mapping:
                raise ValueError("asset_snapshot 输入不能携带 SourceStream request_mapping。")
        if not isinstance(self.required, bool):
            raise TypeError("materialization_input.required 必须是 bool。")
        if not isinstance(self.join_role, MaterializationJoinRole):
            raise TypeError("join_role 必须是 MaterializationJoinRole。")
        if not isinstance(self.required_schema_hash, ContentHash):
            raise TypeError("required_schema_hash 必须是 ContentHash。")
        if not isinstance(self.allow_empty, bool):
            raise TypeError("materialization_input.allow_empty 必须是 bool。")
        for field_name in ("request_mapping", "selection_policy", "completeness_rule"):
            object.__setattr__(
                self,
                field_name,
                freeze_materialization_json(
                    getattr(self, field_name),
                    field_name=f"materialization_input.{field_name}",
                ),
            )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "input_name": self.input_name,
                "sequence": self.sequence,
                "input_kind": self.input_kind.value,
                "stream_capability_code": self.stream_capability_code,
                "upstream_asset_key": self.upstream_asset_key,
                "required": self.required,
                "join_role": self.join_role.value,
                "request_mapping": self.request_mapping,
                "selection_policy": self.selection_policy,
                "required_schema_hash": self.required_schema_hash,
                "allow_empty": self.allow_empty,
                "completeness_rule": self.completeness_rule,
            }
        )


@dataclass(frozen=True, slots=True)
class MaterializationDefinition:
    id: str
    data_contract_id: str
    code: DefinitionCode
    version: int
    status: DefinitionStatus
    materialization_kind: MaterializationKind
    transform_ref: TransformRegistryKey
    transform_version: int
    code_hash: ContentHash
    parameter_schema: Mapping[str, object]
    default_parameters: Mapping[str, object]
    output_schema_hash: ContentHash
    resource_policy: MaterializationResourcePolicy
    partition_planner_ref: PartitionPlannerRegistryKey
    asset_check_codes: tuple[AssetCheckCode, ...]
    deterministic: bool
    inputs: tuple[MaterializationInput, ...]
    created_by: str
    created_at: datetime
    activated_at: datetime | None
    definition_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="materialization_definition.id")
        _validate_uuid(self.data_contract_id, field_name="data_contract_id")
        if not isinstance(self.code, DefinitionCode):
            raise TypeError("materialization_definition.code 必须是 DefinitionCode。")
        _validate_revision(self.version, field_name="materialization_definition.version")
        if not isinstance(self.status, DefinitionStatus):
            raise TypeError("materialization_definition.status 必须是 DefinitionStatus。")
        DefinitionLifecycle(
            mode=DefinitionValidationMode.TEST,
            status=self.status,
        )
        if not isinstance(self.materialization_kind, MaterializationKind):
            raise TypeError("materialization_kind 必须是 MaterializationKind。")
        if not isinstance(self.transform_ref, TransformRegistryKey):
            raise TypeError("transform_ref 必须是 TransformRegistryKey。")
        _validate_revision(self.transform_version, field_name="transform_version")
        if not isinstance(self.code_hash, ContentHash):
            raise TypeError("code_hash 必须是 ContentHash。")
        if not isinstance(self.output_schema_hash, ContentHash):
            raise TypeError("output_schema_hash 必须是 ContentHash。")
        if not isinstance(self.resource_policy, MaterializationResourcePolicy):
            raise TypeError("resource_policy 必须是 MaterializationResourcePolicy。")
        if not isinstance(self.partition_planner_ref, PartitionPlannerRegistryKey):
            raise TypeError("partition_planner_ref 必须是 PartitionPlannerRegistryKey。")
        if not isinstance(self.deterministic, bool):
            raise TypeError("deterministic 必须是 bool。")
        _validate_actor_ref(self.created_by, field_name="materialization_definition.created_by")
        if self.created_at is None:
            raise ValueError("materialization_definition.created_at 必须带明确时区。")
        _validate_aware_datetime(
            self.created_at,
            field_name="materialization_definition.created_at",
        )
        _validate_aware_datetime(self.activated_at, field_name="activated_at")
        if self.status in {
            DefinitionStatus.ACTIVE,
            DefinitionStatus.DEPRECATED,
            DefinitionStatus.RETIRED,
        }:
            if self.activated_at is None:
                raise ValueError("已激活 MaterializationDefinition 必须保存 activated_at。")
        elif self.activated_at is not None:
            raise ValueError("draft/testing MaterializationDefinition 不能保存 activated_at。")

        parameter_schema = freeze_materialization_json(
            self.parameter_schema,
            field_name="materialization_definition.parameter_schema",
        )
        default_parameters = freeze_materialization_json(
            self.default_parameters,
            field_name="materialization_definition.default_parameters",
        )
        _validate_parameter_contract(parameter_schema, default_parameters)
        object.__setattr__(self, "parameter_schema", parameter_schema)
        object.__setattr__(self, "default_parameters", default_parameters)

        asset_check_codes = tuple(self.asset_check_codes)
        if any(not isinstance(item, AssetCheckCode) for item in asset_check_codes):
            raise TypeError("asset_check_codes 只能包含 AssetCheckCode。")
        if len(asset_check_codes) != len(set(asset_check_codes)):
            raise ValueError("asset_check_codes 不能重复。")
        object.__setattr__(self, "asset_check_codes", asset_check_codes)

        inputs = tuple(self.inputs)
        if not inputs or any(not isinstance(item, MaterializationInput) for item in inputs):
            raise ValueError("MaterializationDefinition 必须至少包含一个有效输入。")
        if len({item.input_name for item in inputs}) != len(inputs):
            raise ValueError("MaterializationDefinition input_name 不能重复。")
        if tuple(item.sequence for item in inputs) != tuple(range(1, len(inputs) + 1)):
            raise ValueError("MaterializationDefinition 输入必须按 sequence=1..N 排序且连续。")
        primary_inputs = [
            item for item in inputs if item.join_role is MaterializationJoinRole.PRIMARY
        ]
        if len(primary_inputs) != 1 or not primary_inputs[0].required:
            raise ValueError("MaterializationDefinition 必须恰有一个 required primary 输入。")
        source_inputs = [
            item for item in inputs if item.input_kind is MaterializationInputKind.SOURCE_STREAM
        ]
        if self.materialization_kind is MaterializationKind.TRANSFORMATION:
            if source_inputs:
                raise ValueError("transformation 只能读取已发布的上游 asset_snapshot。")
        elif not source_inputs:
            raise ValueError(
                "ingestion/import/document 必须至少声明一个 SourceStream capability 输入。"
            )
        object.__setattr__(self, "inputs", inputs)

        expected_definition_hash = stable_hash(self.definition_payload())
        if self.definition_hash is not None and self.definition_hash != expected_definition_hash:
            raise ValueError("definition_hash 与 canonical MaterializationDefinition 不一致。")
        object.__setattr__(self, "definition_hash", expected_definition_hash)

    def definition_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "data_contract_id": self.data_contract_id,
                "code": self.code,
                "version": self.version,
                "materialization_kind": self.materialization_kind.value,
                "transform_ref": self.transform_ref,
                "transform_version": self.transform_version,
                "code_hash": self.code_hash,
                "parameter_schema": self.parameter_schema,
                "default_parameters": self.default_parameters,
                "output_schema_hash": self.output_schema_hash,
                "resource_policy": self.resource_policy,
                "partition_planner_ref": self.partition_planner_ref,
                "asset_check_codes": self.asset_check_codes,
                "deterministic": self.deterministic,
                "inputs": self.inputs,
            }
        )

    def transition(
        self,
        target: DefinitionStatus,
        *,
        occurred_at: datetime,
    ) -> MaterializationDefinition:
        if occurred_at is None:
            raise ValueError("occurred_at 必须带明确时区。")
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        lifecycle = DefinitionLifecycle(
            mode=DefinitionValidationMode.TEST,
            status=self.status,
        ).transition(target)
        activated_at = self.activated_at
        if lifecycle.status is DefinitionStatus.ACTIVE:
            activated_at = occurred_at
        return replace(
            self,
            status=lifecycle.status,
            activated_at=activated_at,
        )

    def to_log_value(self) -> dict[str, object]:
        return {
            "materialization_definition_id": self.id,
            "data_contract_id": self.data_contract_id,
            "code": self.code.value,
            "version": self.version,
            "status": self.status.value,
            "materialization_kind": self.materialization_kind.value,
            "transform_ref": self.transform_ref.value,
            "transform_version": self.transform_version,
            "code_hash": self.code_hash.value,
            "definition_hash": (
                self.definition_hash.value if self.definition_hash is not None else None
            ),
        }


def validate_materialization_contract(
    definition: MaterializationDefinition,
    contract: DataContract,
) -> None:
    if definition.data_contract_id != contract.id:
        raise ValueError("MaterializationDefinition 引用了不同的 DataContract。")
    if contract.schema_hash is None or definition.output_schema_hash != contract.schema_hash:
        raise ValueError("output_schema_hash 必须与目标 DataContract schema_hash 完全一致。")
