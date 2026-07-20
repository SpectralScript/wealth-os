from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class NormalizedDataItemRow:
    data_item_code: str
    provider_code: str
    key: dict[str, object]
    values: dict[str, object]
    lineage: dict[str, object]
    effective_at: date | datetime | None = None
    known_at: date | datetime | None = None
