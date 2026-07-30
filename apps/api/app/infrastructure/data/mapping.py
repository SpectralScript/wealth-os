"""数据平台领域对象与隔离 ORM 之间的确定性映射。"""

from __future__ import annotations

import types
from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass
from datetime import UTC, date, datetime
from enum import Enum
from typing import Any, cast, get_args, get_origin, get_type_hints

from sqlalchemy import JSON
from sqlalchemy.orm import DeclarativeBase


def encode_json_value(value: object) -> object:
    """把领域值转换为 JSON 驱动可接受的 canonical 结构。"""

    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return encode_json_value(value.value)
    if isinstance(value, datetime):
        normalized = (
            value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
        )
        return normalized.isoformat(timespec="microseconds").replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    canonical_method = getattr(value, "to_canonical_value", None)
    if callable(canonical_method):
        return encode_json_value(canonical_method())
    if isinstance(value, Mapping):
        return {str(key): encode_json_value(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [encode_json_value(item) for item in value]
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: encode_json_value(getattr(value, field.name)) for field in fields(value)
        }
    raise TypeError(f"不支持持久化的 JSON 领域值：{type(value).__name__}。")


def encode_scalar_value(value: object) -> object:
    """把值对象或枚举转换为 SQL 标量，保留 datetime 等原生类型。"""

    if value is None or isinstance(value, (bool, int, float, str, datetime, date)):
        return value
    if isinstance(value, Enum):
        return value.value
    persistence_method = getattr(value, "to_persistence_value", None)
    if callable(persistence_method):
        persisted = persistence_method()
        if isinstance(persisted, (bool, int, float, str)):
            return persisted
    canonical_method = getattr(value, "to_canonical_value", None)
    if callable(canonical_method):
        canonical = canonical_method()
        if isinstance(canonical, (bool, int, float, str)):
            return canonical
    raise TypeError(f"不支持持久化的 SQL 标量：{type(value).__name__}。")


def domain_to_model_values[ModelT: DeclarativeBase](
    entity: object,
    model_type: type[ModelT],
    *,
    exclude: frozenset[str] = frozenset(),
    overrides: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """按同名字段生成 ORM 构造或 Core UPDATE 所需值。"""

    if not is_dataclass(entity) or isinstance(entity, type):
        raise TypeError("Repository 只能持久化 dataclass 领域对象。")
    columns = model_type.__table__.columns
    values: dict[str, object] = {}
    for field in fields(entity):
        if field.name in exclude or field.name not in columns:
            continue
        value = getattr(entity, field.name)
        column = columns[field.name]
        values[field.name] = (
            encode_json_value(value)
            if isinstance(column.type, JSON)
            else encode_scalar_value(value)
        )
    if overrides:
        values.update(overrides)
    return values


def model_from_domain[ModelT: DeclarativeBase](
    entity: object,
    model_type: type[ModelT],
    *,
    exclude: frozenset[str] = frozenset(),
    overrides: Mapping[str, object] | None = None,
) -> ModelT:
    values = domain_to_model_values(
        entity,
        model_type,
        exclude=exclude,
        overrides=overrides,
    )
    constructor = cast(Any, model_type)
    return cast(ModelT, constructor(**values))


def _decode_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    if not isinstance(value, str):
        raise TypeError("datetime 持久化值必须是 datetime 或 ISO-8601 字符串。")
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def decode_domain_value(value: object, annotation: object) -> object:
    """根据领域注解恢复枚举、值对象、嵌套 dataclass 与 tuple。"""

    if annotation is Any or annotation is object:
        return value
    if annotation is datetime:
        return _decode_datetime(value)
    if annotation is date:
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            return date.fromisoformat(value)
        raise TypeError("date 持久化值必须是 date 或 ISO-8601 字符串。")
    if isinstance(annotation, type) and isinstance(value, annotation):
        return value
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin in {types.UnionType, getattr(types, "UnionType", object)}:
        if value is None and type(None) in args:
            return None
        for candidate in args:
            if candidate is type(None):
                continue
            try:
                return decode_domain_value(value, candidate)
            except (TypeError, ValueError, KeyError):
                continue
        raise TypeError(f"无法把持久化值恢复为 {annotation!r}。")
    if origin is tuple:
        if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
            raise TypeError("tuple 领域字段必须由 JSON array 恢复。")
        item_type = args[0] if args else object
        return tuple(decode_domain_value(item, item_type) for item in value)
    if origin in {dict, Mapping} or (isinstance(origin, type) and issubclass(origin, Mapping)):
        if not isinstance(value, Mapping):
            raise TypeError("Mapping 领域字段必须由 JSON object 恢复。")
        key_type = args[0] if args else object
        item_type = args[1] if len(args) > 1 else object
        return {
            decode_domain_value(key, key_type): decode_domain_value(item, item_type)
            for key, item in value.items()
        }
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return annotation(value)
    if isinstance(annotation, type) and is_dataclass(annotation):
        domain_fields = fields(annotation)
        if len(domain_fields) == 1 and (
            not isinstance(value, Mapping) or domain_fields[0].name not in value
        ):
            constructor = cast(Any, annotation)
            return constructor(value)
        if not isinstance(value, Mapping):
            raise TypeError(f"{annotation.__name__} 必须由 JSON object 恢复。")
        hints = get_type_hints(annotation)
        kwargs = {
            field.name: decode_domain_value(value[field.name], hints[field.name])
            for field in domain_fields
            if field.name in value
        }
        constructor = cast(Any, annotation)
        return constructor(**kwargs)
    if annotation in {str, int, float, bool}:
        if not isinstance(annotation, type):
            raise TypeError("领域标量注解无效。")
        return annotation(value)
    return value


def domain_from_model[DomainT](
    model: DeclarativeBase,
    domain_type: type[DomainT],
    *,
    overrides: Mapping[str, object] | None = None,
) -> DomainT:
    """从 ORM 实例恢复领域对象；额外语义字段由 Repository 显式注入。"""

    hints = get_type_hints(domain_type)
    supplied = dict(overrides or {})
    kwargs: dict[str, object] = {}
    domain_class = cast(Any, domain_type)
    for field in fields(domain_class):
        if field.name in supplied:
            raw_value = supplied[field.name]
        elif hasattr(model, field.name):
            raw_value = getattr(model, field.name)
        else:
            continue
        kwargs[field.name] = decode_domain_value(raw_value, hints[field.name])
    constructor = cast(Any, domain_type)
    return cast(DomainT, constructor(**kwargs))
