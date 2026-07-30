"""DataContract 到 Arrow canonical schema 的写前结构校验。"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import cast

import pyarrow as pa

from app.domain.data.assets import DataContract
from app.domain.data.canonical import ContentHash

_DECIMAL_PATTERN = re.compile(r"decimal\((\d{1,2}),(\d{1,2})\)")


class ContractPreflightError(ValueError):
    """Arrow 输出不满足冻结 DataContract，禁止进入任何物理写入。"""

    def __init__(self, violations: tuple[str, ...]) -> None:
        self.violations = violations
        super().__init__("DataContract schema preflight 失败：" + "；".join(violations))


@dataclass(frozen=True, slots=True)
class ContractPreflightReport:
    arrow_schema: pa.Schema
    arrow_schema_hash: ContentHash
    row_count: int
    batch_count: int
    null_counts: MappingProxyType[str, int]


def _arrow_type(type_expression: str) -> pa.DataType:
    primitive_types: dict[str, pa.DataType] = {
        "boolean": pa.bool_(),
        "bool": pa.bool_(),
        "int8": pa.int8(),
        "int16": pa.int16(),
        "int32": pa.int32(),
        "int64": pa.int64(),
        "uint8": pa.uint8(),
        "uint16": pa.uint16(),
        "uint32": pa.uint32(),
        "uint64": pa.uint64(),
        "float32": pa.float32(),
        "float64": pa.float64(),
        "string": pa.string(),
        "large_string": pa.large_string(),
        "binary": pa.binary(),
        "date": pa.date32(),
        "date32": pa.date32(),
        "datetime": pa.timestamp("us", tz="UTC"),
        "timestamp": pa.timestamp("us", tz="UTC"),
        "uuid": pa.string(),
    }
    primitive = primitive_types.get(type_expression)
    if primitive is not None:
        return primitive
    match = _DECIMAL_PATTERN.fullmatch(type_expression)
    if match is None:
        raise ContractPreflightError(
            (f"contract 使用不受支持的字段类型 {type_expression!r}",)
        )
    precision, scale = (int(item) for item in match.groups())
    if precision > 38 or scale > precision:
        raise ContractPreflightError(
            (f"decimal 类型 {type_expression!r} 超出 Arrow decimal128 范围",)
        )
    return pa.decimal128(precision, scale)


def expected_arrow_schema(contract: DataContract) -> pa.Schema:
    fields_value = contract.schema_definition["fields"]
    if not isinstance(fields_value, (list, tuple)):
        raise ContractPreflightError(("contract.schema_definition.fields 不是数组",))
    fields: list[pa.Field] = []
    for field_value in fields_value:
        if not isinstance(field_value, Mapping):
            raise ContractPreflightError(("contract schema field 不是 object",))
        name = field_value.get("name")
        type_expression = field_value.get("type")
        nullable = field_value.get("nullable")
        if (
            not isinstance(name, str)
            or not isinstance(type_expression, str)
            or not isinstance(nullable, bool)
        ):
            raise ContractPreflightError((f"contract field {name!r} 定义不完整",))
        fields.append(
            pa.field(
                name,
                _arrow_type(type_expression),
                nullable=nullable,
            )
        )
    return pa.schema(fields)


def arrow_schema_hash(schema: pa.Schema) -> ContentHash:
    serialized = cast(bytes, schema.serialize().to_pybytes())
    return ContentHash(f"sha256:{hashlib.sha256(serialized).hexdigest()}")


class ArrowContractPreflight:
    """严格校验字段顺序、类型、nullable、三时态类型和非空数据。"""

    def validate(
        self,
        *,
        contract: DataContract,
        batches: tuple[pa.RecordBatch, ...],
    ) -> ContractPreflightReport:
        if not batches:
            raise ContractPreflightError(("至少需要一个携带 schema 的 Arrow batch",))
        if any(not isinstance(batch, pa.RecordBatch) for batch in batches):
            raise ContractPreflightError(("输出只能包含 pyarrow.RecordBatch",))
        expected = expected_arrow_schema(contract)
        violations: list[str] = []
        first_schema = batches[0].schema
        if first_schema.metadata:
            violations.append("transform 输出不能携带动态 Arrow schema metadata")
        for index, batch in enumerate(batches):
            if batch.schema != first_schema:
                violations.append(f"batch[{index}] schema 与首批不一致")
        if len(first_schema) != len(expected):
            violations.append(
                f"字段数量应为 {len(expected)}，实际为 {len(first_schema)}"
            )
        for index, expected_field in enumerate(expected):
            if index >= len(first_schema):
                violations.append(f"缺少字段 {expected_field.name}")
                continue
            actual_field = first_schema[index]
            if actual_field.name != expected_field.name:
                violations.append(
                    f"字段[{index}] 应为 {expected_field.name}，实际为 {actual_field.name}"
                )
            if actual_field.type != expected_field.type:
                violations.append(
                    f"字段 {expected_field.name} 类型应为 {expected_field.type}，"
                    f"实际为 {actual_field.type}"
                )
            if actual_field.nullable != expected_field.nullable:
                violations.append(
                    f"字段 {expected_field.name} nullable 应为 "
                    f"{expected_field.nullable}，实际为 {actual_field.nullable}"
                )
            if actual_field.metadata:
                violations.append(
                    f"字段 {expected_field.name} 不能携带来源动态 metadata"
                )
        if len(first_schema) > len(expected):
            violations.extend(
                f"存在 contract 未声明字段 {field.name}"
                for field in list(first_schema)[len(expected) :]
            )

        null_counts: dict[str, int] = {}
        for field in expected:
            if field.name not in first_schema.names:
                continue
            null_count = sum(
                batch.column(first_schema.get_field_index(field.name)).null_count
                for batch in batches
            )
            null_counts[field.name] = null_count
            if not field.nullable and null_count:
                violations.append(
                    f"非 nullable 字段 {field.name} 包含 {null_count} 个 null"
                )

        effective_type = expected.field(contract.effective_time_field).type
        known_type = expected.field(contract.known_time_field).type
        ingested_type = expected.field(contract.ingested_time_field).type
        if not (pa.types.is_date(effective_type) or pa.types.is_timestamp(effective_type)):
            violations.append("effective_time_field 必须是 date 或 UTC timestamp")
        for name, value in (
            (contract.known_time_field, known_type),
            (contract.ingested_time_field, ingested_type),
        ):
            if not pa.types.is_timestamp(value) or value.tz != "UTC":
                violations.append(f"三时态字段 {name} 必须是 UTC timestamp[us]")

        if violations:
            raise ContractPreflightError(tuple(violations))
        return ContractPreflightReport(
            arrow_schema=first_schema,
            arrow_schema_hash=arrow_schema_hash(first_schema),
            row_count=sum(batch.num_rows for batch in batches),
            batch_count=len(batches),
            null_counts=MappingProxyType(null_counts),
        )
