"""标准数据字段筛选的统一校验与执行。"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from app.application.data.standard_data_catalog import StandardDataField, StandardDataItem
from app.application.data.standard_data_runtime import StandardDataRequestError

StandardDataFilterOperator = Literal["eq", "in", "contains", "gte", "lte"]
StandardDataFilterScalar = str | int | float | bool


@dataclass(frozen=True, slots=True)
class StandardDataFilter:
    field: str
    operator: StandardDataFilterOperator
    values: tuple[StandardDataFilterScalar, ...]


def filter_standard_data_rows(
    item: StandardDataItem,
    rows: Sequence[Mapping[str, object]],
    filters: Sequence[StandardDataFilter],
) -> tuple[dict[str, object], ...]:
    """按标准字段契约校验筛选条件，并筛选已经转换完成的标准数据行。"""

    if len(filters) > 20:
        raise StandardDataRequestError("单次查询最多使用 20 个字段筛选条件。")
    fields = {field.name: field for field in item.fields}
    normalized: list[tuple[StandardDataField, StandardDataFilterOperator, tuple[object, ...]]] = []
    seen: set[tuple[str, str]] = set()
    for condition in filters:
        field = fields.get(condition.field)
        if field is None:
            raise StandardDataRequestError(f"{item.name} 不包含字段 {condition.field}。")
        if condition.operator not in field.filter_operators:
            supported = "、".join(field.filter_operators)
            raise StandardDataRequestError(
                f"字段 {condition.field} 不支持 {condition.operator}；可用操作为 {supported}。"
            )
        key = (condition.field, condition.operator)
        if key in seen:
            raise StandardDataRequestError(
                f"字段 {condition.field} 的 {condition.operator} 条件不能重复。"
            )
        seen.add(key)
        if not condition.values or len(condition.values) > 100:
            raise StandardDataRequestError("每个字段筛选条件必须包含 1 到 100 个值。")
        if condition.operator != "in" and len(condition.values) != 1:
            raise StandardDataRequestError(
                f"{condition.operator} 条件只能提供一个值；多选请使用 in。"
            )
        normalized.append(
            (
                field,
                condition.operator,
                tuple(_normalize_filter_value(field, value) for value in condition.values),
            )
        )

    return tuple(
        dict(row)
        for row in rows
        if all(
            _matches(row.get(field.name), field, operator, values)
            for field, operator, values in normalized
        )
    )


def _normalize_filter_value(
    field: StandardDataField,
    value: StandardDataFilterScalar,
) -> object:
    if field.type == "boolean":
        if not isinstance(value, bool):
            raise _type_error(field, "true 或 false")
        normalized: object = value
    elif field.type == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise _type_error(field, "整数")
        normalized = value
    elif field.type in {"decimal", "float"}:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise _type_error(field, "数字")
        if isinstance(value, float) and not math.isfinite(value):
            raise _type_error(field, "有限数字")
        normalized = Decimal(str(value))
    elif field.type == "date":
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise _type_error(field, "YYYY-MM-DD 日期")
        try:
            normalized = date.fromisoformat(value)
        except ValueError as error:
            raise _type_error(field, "有效的 YYYY-MM-DD 日期") from error
    elif field.type == "datetime":
        if not isinstance(value, str):
            raise _type_error(field, "RFC3339 日期时间")
        try:
            observed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as error:
            raise _type_error(field, "RFC3339 日期时间") from error
        if observed.tzinfo is None:
            raise _type_error(field, "包含时区的 RFC3339 日期时间")
        normalized = observed.astimezone(UTC)
    else:
        if not isinstance(value, str) or len(value) > 200:
            raise _type_error(field, "不超过 200 个字符的文本")
        if field.pattern and re.fullmatch(field.pattern, value) is None:
            raise StandardDataRequestError(
                f"字段 {field.name} 的值不符合 {field.format or field.pattern} 格式。"
            )
        normalized = value

    allowed = tuple(option.value for option in field.allowed_values)
    if allowed and normalized not in allowed:
        choices = "、".join(str(option.value) for option in field.allowed_values)
        raise StandardDataRequestError(f"字段 {field.name} 只能选择：{choices}。")
    return normalized


def _row_value(field: StandardDataField, value: object) -> object | None:
    if value is None:
        return None
    try:
        if field.type == "date":
            if isinstance(value, datetime):
                return value.date()
            if isinstance(value, date):
                return value
            return date.fromisoformat(str(value)[:10])
        if field.type == "datetime":
            if isinstance(value, datetime):
                observed = value
            else:
                observed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return (
                observed.replace(tzinfo=UTC)
                if observed.tzinfo is None
                else observed.astimezone(UTC)
            )
        if field.type in {"decimal", "float"}:
            return Decimal(str(value))
        if field.type == "integer":
            if isinstance(value, bool) or not isinstance(value, (int, str)):
                return None
            return int(value)
        if field.type == "boolean":
            return value if isinstance(value, bool) else None
        return str(value)
    except (InvalidOperation, TypeError, ValueError):
        return None


def _matches(
    raw_value: object,
    field: StandardDataField,
    operator: StandardDataFilterOperator,
    expected: tuple[object, ...],
) -> bool:
    observed = _row_value(field, raw_value)
    if observed is None:
        return False
    if operator == "eq":
        return observed == expected[0]
    if operator == "in":
        return observed in expected
    if operator == "contains":
        return str(expected[0]).casefold() in str(observed).casefold()
    return _matches_ordered(observed, expected[0], operator)


def _matches_ordered(observed: object, expected: object, operator: str) -> bool:
    if isinstance(observed, datetime) and isinstance(expected, datetime):
        return observed >= expected if operator == "gte" else observed <= expected
    if isinstance(observed, date) and isinstance(expected, date):
        return observed >= expected if operator == "gte" else observed <= expected
    if isinstance(observed, Decimal) and isinstance(expected, Decimal):
        return observed >= expected if operator == "gte" else observed <= expected
    if isinstance(observed, int) and isinstance(expected, int):
        return observed >= expected if operator == "gte" else observed <= expected
    if isinstance(observed, str) and isinstance(expected, str):
        return observed >= expected if operator == "gte" else observed <= expected
    return False


def _type_error(field: StandardDataField, expected: str) -> StandardDataRequestError:
    return StandardDataRequestError(f"字段 {field.name} 必须使用{expected}。")


__all__ = (
    "StandardDataFilter",
    "StandardDataFilterOperator",
    "StandardDataFilterScalar",
    "filter_standard_data_rows",
)
