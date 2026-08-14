"""L2 标准数据按业务主键合并固定分区结果。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from app.application.data.standard_data_catalog import StandardDataItem


def merge_standard_data_rows(
    item: StandardDataItem,
    fragments: Sequence[tuple[datetime, Sequence[Mapping[str, object]]]],
) -> tuple[dict[str, object], ...]:
    """按业务主键合并 L2 片段；较新物化结果覆盖同键旧版本。"""

    if not item.primary_key:
        raise ValueError(f"标准数据 {item.code} 缺少业务主键，不能安全合并分区数据。")
    rows_by_key: dict[tuple[str, ...], dict[str, object]] = {}
    for _fetched_at, rows in sorted(fragments, key=lambda value: value[0]):
        for row in rows:
            missing = tuple(field for field in item.primary_key if row.get(field) is None)
            if missing:
                raise ValueError(
                    f"标准数据 {item.code} 的分区行缺少主键字段：{', '.join(missing)}。"
                )
            key = tuple(_stable_key_part(row[field]) for field in item.primary_key)
            rows_by_key[key] = dict(row)
    return tuple(rows_by_key[key] for key in sorted(rows_by_key))


def _stable_key_part(value: object) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("标准数据主键中的 datetime 必须带明确时区。")
        return value.astimezone(UTC).isoformat()
    if hasattr(value, "isoformat"):
        return str(value.isoformat())
    return str(value)


__all__ = ("merge_standard_data_rows",)
