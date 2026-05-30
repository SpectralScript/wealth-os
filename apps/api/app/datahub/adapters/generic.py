from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NormalizedDataItemRow:
    data_item_code: str
    provider_code: str
    key: dict[str, object]
    values: dict[str, object]
    lineage: dict[str, object]
