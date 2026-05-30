from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.datahub.adapters.generic import NormalizedDataItemRow
from app.models import DataItemRecord, DataJob, DataLineageEvent


@dataclass(frozen=True)
class DataItemPersistResult:
    records_inserted: int
    records_updated: int


def persist_data_item_rows(
    db: Session,
    *,
    job: DataJob,
    rows: list[NormalizedDataItemRow],
    transform_version: str,
    observed_at: datetime,
) -> DataItemPersistResult:
    inserted = 0
    updated = 0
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
        stored = db.scalar(
            select(DataItemRecord).where(
                DataItemRecord.data_item_code == row.data_item_code,
                DataItemRecord.provider_code == row.provider_code,
                DataItemRecord.key_hash == key_hash,
            )
        )
        if stored is None:
            stored = DataItemRecord(
                data_item_code=row.data_item_code,
                provider_code=row.provider_code,
                record_key=dict(row.key),
                key_hash=key_hash,
                values=dict(row.values),
                lineage=dict(row.lineage),
                source_hash=source_hash,
                observed_at=observed_at,
            )
            db.add(stored)
            inserted += 1
        else:
            stored.record_key = dict(row.key)
            stored.values = dict(row.values)
            stored.lineage = dict(row.lineage)
            stored.source_hash = source_hash
            stored.observed_at = observed_at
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
    return DataItemPersistResult(records_inserted=inserted, records_updated=updated)


def stable_json_hash(value: dict[str, Any]) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return f"sha256:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}"
