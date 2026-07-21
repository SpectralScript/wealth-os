from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.datahub.adapters.generic import NormalizedDataItemRow
from app.models import DataItemRecord, DataJob, DataLineageEvent


@dataclass(frozen=True)
class DataItemPersistResult:
    records_inserted: int
    records_updated: int
    record_ids: tuple[str, ...]


def persist_data_item_rows(
    db: Session,
    *,
    job: DataJob,
    rows: list[NormalizedDataItemRow],
    transform_version: str,
    ingested_at: datetime,
) -> DataItemPersistResult:
    # SessionLocal 关闭 autoflush；先落下同一事务中更早批次，避免重复版本漏查。
    db.flush()
    inserted = 0
    updated = 0
    records_by_version: dict[tuple[str, str, str, str], DataItemRecord] = {}
    for row in rows:
        key_hash = stable_json_hash(
            {
                "data_item_code": row.data_item_code,
                "key": row.key,
            }
        )
        source_hash = stable_json_hash(
            {
                "key": row.key,
                "values": row.values,
                "lineage": row.lineage,
            }
        )
        effective_at, known_at = resolve_point_in_time(
            row,
            ingested_at=ingested_at,
        )
        version_identity = (
            row.data_item_code,
            row.provider_code,
            key_hash,
            source_hash,
        )
        stored = db.scalar(
            select(DataItemRecord).where(
                DataItemRecord.data_item_code == row.data_item_code,
                DataItemRecord.provider_code == row.provider_code,
                DataItemRecord.key_hash == key_hash,
                DataItemRecord.source_hash == source_hash,
            )
        )
        if stored is None:
            stored = records_by_version.get(version_identity)
        if stored is None:
            stored = DataItemRecord(
                data_item_code=row.data_item_code,
                provider_code=row.provider_code,
                record_key=dict(row.key),
                key_hash=key_hash,
                values=dict(row.values),
                lineage=dict(row.lineage),
                source_hash=source_hash,
                observed_at=effective_at,
                effective_at=effective_at,
                known_at=known_at,
                ingested_at=ingested_at,
            )
            db.add(stored)
            records_by_version[version_identity] = stored
            inserted += 1
        else:
            records_by_version.setdefault(version_identity, stored)
            updated += 1

        db.add(
            DataLineageEvent(
                job=job,
                dataset=row.data_item_code,
                source_provider=row.provider_code,
                source_ref=dict(row.lineage),
                target_table="data_item_records",
                target_ref={
                    "data_item_code": row.data_item_code,
                    "provider_code": row.provider_code,
                    "key": dict(row.key),
                },
                transform_version=transform_version,
                input_hash=None,
                output_hash=source_hash,
            )
        )
    db.flush()
    return DataItemPersistResult(
        records_inserted=inserted,
        records_updated=updated,
        record_ids=tuple(record.id for record in records_by_version.values()),
    )


CHINA_TIMEZONE = ZoneInfo("Asia/Shanghai")
EFFECTIVE_FIELD_NAMES = (
    "effective_at",
    "trade_date",
    "period_end",
    "record_date",
    "ex_date",
    "date",
)
KNOWN_FIELD_NAMES = (
    "known_at",
    "announcement_date",
    "announce_date",
    "ann_date",
    "published_at",
    "publish_time",
    "datetime",
)


def resolve_point_in_time(
    row: NormalizedDataItemRow,
    *,
    ingested_at: datetime,
) -> tuple[datetime, datetime]:
    normalized_ingested_at = ensure_aware(ingested_at)
    effective_at = temporal_value(
        row.effective_at,
        end_of_day=False,
    ) or temporal_field_value(
        row,
        EFFECTIVE_FIELD_NAMES,
        end_of_day=False,
    )
    known_at = temporal_value(
        row.known_at,
        end_of_day=True,
    ) or temporal_field_value(
        row,
        KNOWN_FIELD_NAMES,
        end_of_day=True,
    )
    if effective_at is None:
        effective_at = known_at or normalized_ingested_at
    if known_at is None:
        known_at = (
            effective_at.replace(
                hour=23,
                minute=59,
                second=59,
                microsecond=999999,
            )
            if effective_at.date() < normalized_ingested_at.date()
            else normalized_ingested_at
        )
    if known_at < effective_at:
        known_at = effective_at
    return effective_at, known_at


def temporal_field_value(
    row: NormalizedDataItemRow,
    field_names: tuple[str, ...],
    *,
    end_of_day: bool,
) -> datetime | None:
    for field_name in field_names:
        value = row.key.get(field_name)
        if value in (None, ""):
            value = row.values.get(field_name)
        parsed = temporal_value(value, end_of_day=end_of_day)
        if parsed is not None:
            return parsed
    return None


def temporal_value(
    value: object,
    *,
    end_of_day: bool,
) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return ensure_aware(value)
    if isinstance(value, date):
        parsed_date = value
    else:
        raw = str(value).strip()
        if len(raw) == 10:
            try:
                parsed_date = date.fromisoformat(raw)
            except ValueError:
                return None
        else:
            try:
                parsed_datetime = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                return None
            return ensure_aware(parsed_datetime)
    return datetime.combine(
        parsed_date,
        time.max if end_of_day else time.min,
        tzinfo=CHINA_TIMEZONE,
    )


def ensure_aware(value: datetime) -> datetime:
    return value.replace(tzinfo=CHINA_TIMEZONE) if value.tzinfo is None else value


def stable_json_hash(value: dict[str, Any]) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return f"sha256:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}"
