from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

ADAPTER_VERSION = "futu-opend-cash-flow-v1"
MAX_SOURCE_ROWS = 5_000
REQUIRED_COLUMNS = {
    "cashflow_id",
    "clearing_date",
    "settlement_date",
    "currency",
    "cashflow_type",
    "cashflow_direction",
    "cashflow_amount",
    "cashflow_remark",
}
OUTPUT_COLUMNS = [
    "record_type",
    "record_date",
    "currency",
    "external_id",
    "market",
    "symbol",
    "corporate_action_type",
    "entitlement_id",
    "gross_cash_amount",
    "tax",
    "cash_in_lieu",
    "share_quantity_delta",
    "futu_cashflow_ids",
    "futu_source_rows_json",
    "futu_adapter_version",
]


class FutuOpenDCashFlowParseError(ValueError):
    """富途 OpenD 资金流水无法在不猜测的前提下转换。"""


@dataclass(frozen=True)
class FutuOpenDCashFlowRow:
    row_number: int
    cashflow_id: str
    clearing_date: date
    settlement_date: date
    currency: str
    cashflow_type: str
    cashflow_direction: str
    cashflow_amount: Decimal
    cashflow_remark: str
    raw_fields: dict[str, str]


@dataclass(frozen=True)
class FutuOpenDCashFlowSource:
    source_sha256: str
    rows: tuple[FutuOpenDCashFlowRow, ...]


@dataclass(frozen=True)
class FutuOpenDCashFlowConversion:
    csv_content: str
    source_sha256: str
    event_count: int
    source_row_count: int
    source_metadata: dict[str, object]


def parse_futu_opend_cash_flow_csv(content: str) -> FutuOpenDCashFlowSource:
    source_sha256 = hashlib.sha256(content.encode("utf-8")).hexdigest()
    normalized_content = content.replace("\r\n", "\n").replace("\r", "\n")
    reader = csv.DictReader(io.StringIO(normalized_content.lstrip("\ufeff")))
    if reader.fieldnames is None:
        raise FutuOpenDCashFlowParseError("富途 OpenD CSV 缺少表头。")
    normalized_headers = [item.strip().casefold() for item in reader.fieldnames]
    if len(set(normalized_headers)) != len(normalized_headers):
        raise FutuOpenDCashFlowParseError("富途 OpenD CSV 包含重复表头。")
    missing = REQUIRED_COLUMNS - set(normalized_headers)
    if missing:
        raise FutuOpenDCashFlowParseError(
            f"富途 OpenD CSV 缺少官方字段：{', '.join(sorted(missing))}。"
        )

    rows: list[FutuOpenDCashFlowRow] = []
    seen_ids: set[str] = set()
    for row_number, source_row in enumerate(reader, start=2):
        if len(rows) >= MAX_SOURCE_ROWS:
            raise FutuOpenDCashFlowParseError(
                f"富途 OpenD 单次最多处理 {MAX_SOURCE_ROWS} 条源记录。"
            )
        if None in source_row:
            raise FutuOpenDCashFlowParseError(
                f"富途 OpenD CSV 第 {row_number} 行列数超过表头。"
            )
        raw_fields = {
            key.strip().casefold(): (value or "").strip()
            for key, value in source_row.items()
        }
        if not any(raw_fields.values()):
            continue
        cashflow_id = _required(raw_fields, "cashflow_id", row_number=row_number)
        if not cashflow_id.isdigit() or int(cashflow_id) <= 0:
            raise FutuOpenDCashFlowParseError(
                f"富途 OpenD CSV 第 {row_number} 行 cashflow_id 必须是正整数。"
            )
        if cashflow_id in seen_ids:
            raise FutuOpenDCashFlowParseError(
                f"富途 OpenD CSV 中 cashflow_id={cashflow_id} 重复。"
            )
        seen_ids.add(cashflow_id)
        currency = _required(raw_fields, "currency", row_number=row_number).upper()
        if not currency.isalpha() or len(currency) != 3:
            raise FutuOpenDCashFlowParseError(
                f"富途 OpenD CSV 第 {row_number} 行 currency 必须是三位币种代码。"
            )
        rows.append(
            FutuOpenDCashFlowRow(
                row_number=row_number,
                cashflow_id=cashflow_id,
                clearing_date=_parse_date(
                    raw_fields,
                    "clearing_date",
                    row_number=row_number,
                ),
                settlement_date=_parse_date(
                    raw_fields,
                    "settlement_date",
                    row_number=row_number,
                ),
                currency=currency,
                cashflow_type=_required(
                    raw_fields,
                    "cashflow_type",
                    row_number=row_number,
                ),
                cashflow_direction=_required(
                    raw_fields,
                    "cashflow_direction",
                    row_number=row_number,
                ).upper(),
                cashflow_amount=_parse_decimal(
                    raw_fields,
                    "cashflow_amount",
                    row_number=row_number,
                ),
                cashflow_remark=raw_fields.get("cashflow_remark", ""),
                raw_fields=raw_fields,
            )
        )
    if not rows:
        raise FutuOpenDCashFlowParseError("富途 OpenD CSV 不包含资金流水。")
    return FutuOpenDCashFlowSource(
        source_sha256=source_sha256,
        rows=tuple(rows),
    )


def convert_futu_opend_cash_dividend(
    *,
    source: FutuOpenDCashFlowSource,
    gross_cashflow_ids: list[str],
    tax_cashflow_ids: list[str],
    external_account_id: str,
    entitlement_id: str,
    market: str,
    symbol: str,
    corporate_action_type: str,
) -> FutuOpenDCashFlowConversion:
    normalized_gross_ids = _normalize_selected_ids(
        gross_cashflow_ids,
        field_name="税前股息流水",
    )
    normalized_tax_ids = _normalize_selected_ids(
        tax_cashflow_ids,
        field_name="预扣税流水",
        allow_empty=True,
    )
    overlap = set(normalized_gross_ids) & set(normalized_tax_ids)
    if overlap:
        raise FutuOpenDCashFlowParseError(
            f"同一 cashflow_id 不能同时作为股息和预扣税：{', '.join(sorted(overlap))}。"
        )
    selected_ids = normalized_gross_ids + normalized_tax_ids
    rows_by_id = {row.cashflow_id: row for row in source.rows}
    missing_ids = [item for item in selected_ids if item not in rows_by_id]
    if missing_ids:
        raise FutuOpenDCashFlowParseError(
            f"选择的 cashflow_id 不在源文件中：{', '.join(missing_ids)}。"
        )
    gross_rows = [rows_by_id[item] for item in normalized_gross_ids]
    tax_rows = [rows_by_id[item] for item in normalized_tax_ids]
    for row in gross_rows:
        if row.cashflow_direction != "IN" or row.cashflow_amount <= 0:
            raise FutuOpenDCashFlowParseError(
                f"税前股息 cashflow_id={row.cashflow_id} 必须是 IN 且金额大于 0。"
            )
    for row in tax_rows:
        if row.cashflow_direction != "OUT" or row.cashflow_amount >= 0:
            raise FutuOpenDCashFlowParseError(
                f"预扣税 cashflow_id={row.cashflow_id} 必须是 OUT 且金额小于 0。"
            )
    selected_rows = gross_rows + tax_rows
    currencies = {row.currency for row in selected_rows}
    settlement_dates = {row.settlement_date for row in selected_rows}
    if len(currencies) != 1:
        raise FutuOpenDCashFlowParseError("所选富途资金流水必须使用同一币种。")
    if len(settlement_dates) != 1:
        raise FutuOpenDCashFlowParseError("所选富途资金流水必须具有同一交收日期。")
    gross_cash = sum((row.cashflow_amount for row in gross_rows), Decimal("0"))
    tax = abs(sum((row.cashflow_amount for row in tax_rows), Decimal("0")))
    if tax > gross_cash:
        raise FutuOpenDCashFlowParseError("所选富途预扣税不能高于税前股息。")

    settlement_date = next(iter(settlement_dates))
    currency = next(iter(currencies))
    sorted_ids = sorted(selected_ids, key=int)
    event_digest = hashlib.sha256("|".join(sorted_ids).encode("utf-8")).hexdigest()
    external_id = f"futu-cashflow:{event_digest[:40]}"
    gross_id_set = set(normalized_gross_ids)
    source_rows = [
        {
            "row_number": row.row_number,
            "role": (
                "gross_dividend"
                if row.cashflow_id in gross_id_set
                else "withholding_tax"
            ),
            "fields": row.raw_fields,
        }
        for row in sorted(selected_rows, key=lambda item: item.row_number)
    ]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerow(
        {
            "record_type": "corporate_action",
            "record_date": settlement_date.isoformat(),
            "currency": currency,
            "external_id": external_id,
            "market": market.upper(),
            "symbol": symbol.upper(),
            "corporate_action_type": corporate_action_type,
            "entitlement_id": entitlement_id,
            "gross_cash_amount": str(gross_cash),
            "tax": str(tax),
            "cash_in_lieu": "0",
            "share_quantity_delta": "0",
            "futu_cashflow_ids": "|".join(sorted_ids),
            "futu_source_rows_json": json.dumps(
                source_rows,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ),
            "futu_adapter_version": ADAPTER_VERSION,
        }
    )
    return FutuOpenDCashFlowConversion(
        csv_content=output.getvalue(),
        source_sha256=source.source_sha256,
        event_count=1,
        source_row_count=len(source.rows),
        source_metadata={
            "adapter": ADAPTER_VERSION,
            "content_format": "csv",
            "source_sha256": source.source_sha256,
            "source_row_count": len(source.rows),
            "event_count": 1,
            "external_account_id": external_account_id,
            "market": market.upper(),
            "raw_source_persisted": False,
            "required_fields": sorted(REQUIRED_COLUMNS),
            "selection_basis": "explicit_cashflow_ids",
            "selected_cashflow_ids": sorted_ids,
            "account_identity_source": "request_context",
            "remark_parsing": False,
        },
    )


def _normalize_selected_ids(
    values: list[str],
    *,
    field_name: str,
    allow_empty: bool = False,
) -> list[str]:
    normalized = [item.strip() for item in values if item.strip()]
    if not normalized and not allow_empty:
        raise FutuOpenDCashFlowParseError(f"至少选择一条{field_name}。")
    if any(not item.isdigit() or int(item) <= 0 for item in normalized):
        raise FutuOpenDCashFlowParseError(f"{field_name} cashflow_id 必须是正整数。")
    if len(normalized) != len(set(normalized)):
        raise FutuOpenDCashFlowParseError(f"{field_name}包含重复 cashflow_id。")
    return normalized


def _required(
    row: dict[str, str],
    field: str,
    *,
    row_number: int,
) -> str:
    value = row.get(field, "").strip()
    if not value:
        raise FutuOpenDCashFlowParseError(
            f"富途 OpenD CSV 第 {row_number} 行缺少 {field}。"
        )
    return value


def _parse_date(
    row: dict[str, str],
    field: str,
    *,
    row_number: int,
) -> date:
    value = _required(row, field, row_number=row_number)
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise FutuOpenDCashFlowParseError(
            f"富途 OpenD CSV 第 {row_number} 行 {field} 必须是 YYYY-MM-DD。"
        ) from exc


def _parse_decimal(
    row: dict[str, str],
    field: str,
    *,
    row_number: int,
) -> Decimal:
    value = _required(row, field, row_number=row_number)
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise FutuOpenDCashFlowParseError(
            f"富途 OpenD CSV 第 {row_number} 行 {field} 不是有效金额。"
        ) from exc
    if not parsed.is_finite():
        raise FutuOpenDCashFlowParseError(
            f"富途 OpenD CSV 第 {row_number} 行 {field} 不是有限金额。"
        )
    return parsed
