from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol, cast


class TushareQueryClient(Protocol):
    def query(self, api_name: str, **params: object) -> object: ...


@dataclass(frozen=True)
class RawDataRequest:
    provider_code: str
    api_name: str
    params: dict[str, object] = field(default_factory=dict)
    fields: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RawDataResult:
    provider_code: str
    api_name: str
    params: dict[str, object]
    fields: list[str]
    rows: list[dict[str, object]]

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def payload(self) -> dict[str, object]:
        return {"rows": self.rows}

    @property
    def payload_hash(self) -> str:
        payload_text = json.dumps(
            self.payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )
        return f"sha256:{hashlib.sha256(payload_text.encode('utf-8')).hexdigest()}"

    def to_snapshot_values(self, *, dataset: str) -> dict[str, object]:
        return {
            "provider_code": self.provider_code,
            "api_name": self.api_name,
            "dataset": dataset,
            "params": self.params,
            "fields": self.fields,
            "row_count": self.row_count,
            "payload_hash": self.payload_hash,
            "payload": self.payload,
        }


async def fetch_raw_data(
    request: RawDataRequest,
    *,
    tushare_client: TushareQueryClient | None = None,
    akshare_client: object | None = None,
) -> RawDataResult:
    if request.provider_code == "tushare":
        if tushare_client is None:
            raise ValueError("TuShare raw fetch requires a tushare_client.")
        return await fetch_tushare_raw_data(request, tushare_client)
    if request.provider_code == "akshare":
        if akshare_client is None:
            raise ValueError("AKShare raw fetch requires an akshare_client.")
        return await fetch_akshare_raw_data(request, akshare_client)
    raise ValueError(f"Unsupported raw data provider: {request.provider_code}")


async def fetch_tushare_raw_data(
    request: RawDataRequest,
    client: TushareQueryClient,
) -> RawDataResult:
    query_params = dict(request.params)
    if request.fields:
        query_params["fields"] = ",".join(request.fields)
    raw_payload = await asyncio.to_thread(client.query, request.api_name, **query_params)
    payload = normalize_tushare_raw_payload(raw_payload, fallback_fields=request.fields)
    raw_fields = payload.get("fields", request.fields)
    fields = [str(field) for field in cast(Sequence[object], raw_fields)]
    rows = tushare_rows(payload, fields)
    return RawDataResult(
        provider_code=request.provider_code,
        api_name=request.api_name,
        params=dict(request.params),
        fields=fields,
        rows=rows,
    )


async def fetch_akshare_raw_data(
    request: RawDataRequest,
    client: object,
) -> RawDataResult:
    function = getattr(client, request.api_name, None)
    if function is None:
        raise ValueError(f"AKShare client does not expose function: {request.api_name}")
    raw_payload = await asyncio.to_thread(function, **request.params)
    rows = rows_from_payload(raw_payload)
    return RawDataResult(
        provider_code=request.provider_code,
        api_name=request.api_name,
        params=dict(request.params),
        fields=list(rows[0].keys()) if rows else [],
        rows=rows,
    )


def tushare_rows(payload: dict[str, object], fields: list[str]) -> list[dict[str, object]]:
    items = payload.get("items", [])
    if not isinstance(items, list):
        return []
    rows: list[dict[str, object]] = []
    for item in items:
        if isinstance(item, Sequence) and not isinstance(item, str):
            rows.append(dict(zip(fields, item, strict=False)))
        elif isinstance(item, dict):
            rows.append({str(key): value for key, value in item.items()})
    return rows


def normalize_tushare_raw_payload(
    raw_payload: object,
    *,
    fallback_fields: list[str],
) -> dict[str, object]:
    if isinstance(raw_payload, dict):
        data = raw_payload.get("data")
        if isinstance(data, dict):
            return data
        has_tushare_shape = isinstance(raw_payload.get("fields"), list) and isinstance(
            raw_payload.get("items"),
            list,
        )
        if has_tushare_shape:
            return raw_payload

    if hasattr(raw_payload, "to_dict") and hasattr(raw_payload, "columns"):
        fields = [str(field) for field in raw_payload.columns]
        records = raw_payload.to_dict(orient="records")
        if not isinstance(records, list):
            raise RuntimeError("TuShare SDK response could not be converted to records.")
        return {
            "fields": fields or fallback_fields,
            "items": [
                [record.get(field) for field in fields]
                for record in records
                if isinstance(record, dict)
            ],
        }

    raise RuntimeError("TuShare SDK response format is not supported.")


def rows_from_payload(payload: object) -> list[dict[str, object]]:
    if isinstance(payload, list):
        return [dict(row) for row in payload if isinstance(row, dict)]
    to_dict = getattr(payload, "to_dict", None)
    if callable(to_dict):
        records = to_dict("records")
        if isinstance(records, list):
            return [dict(row) for row in records if isinstance(row, dict)]
    return []
