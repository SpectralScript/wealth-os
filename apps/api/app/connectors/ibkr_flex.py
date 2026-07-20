from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal
from xml.etree import ElementTree

ADAPTER_VERSION = "ibkr-flex-corporate-actions-v1"
MAX_SOURCE_ROWS = 5_000
SUPPORTED_SHARE_ACTION_TYPES = {"CS", "FI", "FS", "RS", "SD"}
SUPPORTED_CASH_ACTION_TYPES = {"CA", "CD"}
DIVIDEND_CASH_TYPES = {"dividend", "dividends"}
WITHHOLDING_CASH_TYPES = {
    "withholding tax",
    "withholding taxes",
    "tax withholding",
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
    "ibkr_transaction_ids",
    "ibkr_action_id",
    "ibkr_conids",
    "ibkr_source_rows_json",
    "ibkr_adapter_version",
]


class IbkrFlexParseError(ValueError):
    """IBKR Flex 报表无法在不猜测的前提下转换。"""


@dataclass(frozen=True)
class IbkrFlexConversion:
    csv_content: str
    source_sha256: str
    external_account_id: str
    event_count: int
    source_row_count: int
    source_metadata: dict[str, object]


@dataclass
class _EventGroup:
    account_id: str
    currency: str
    action_id: str
    instrument_key: str
    symbol: str
    report_date: date
    corporate_rows: list[dict[str, str]]
    cash_rows: list[dict[str, str]]


def convert_ibkr_flex_corporate_actions(
    *,
    content: str,
    content_format: Literal["xml", "csv"],
    market: str,
    expected_external_account_id: str | None = None,
    entitlement_id: str | None = None,
) -> IbkrFlexConversion:
    source_sha256 = hashlib.sha256(content.encode("utf-8")).hexdigest()
    normalized_content = content.replace("\r\n", "\n").replace("\r", "\n")
    rows = (
        _parse_xml_rows(normalized_content)
        if content_format == "xml"
        else _parse_csv_rows(normalized_content)
    )
    if not rows:
        raise IbkrFlexParseError("IBKR Flex 文件不包含 Corporate Actions 或 Cash Transactions。")
    if len(rows) > MAX_SOURCE_ROWS:
        raise IbkrFlexParseError(f"IBKR Flex 单次最多处理 {MAX_SOURCE_ROWS} 条源记录。")

    account_ids = {
        _value(row, "accountid", "account")
        for _, row in rows
        if _value(row, "accountid", "account")
    }
    if len(account_ids) != 1:
        raise IbkrFlexParseError("IBKR Flex 文件必须且只能包含一个 Account ID。")
    external_account_id = next(iter(account_ids))
    if (
        expected_external_account_id
        and external_account_id != expected_external_account_id.strip()
    ):
        raise IbkrFlexParseError("IBKR Flex Account ID 与请求中的券商账户号不一致。")

    grouped: dict[tuple[str, str, str], _EventGroup] = {}
    for section, row in rows:
        account_id = _required_value(row, "Account ID", "accountid", "account")
        currency = _required_value(row, "Currency", "currency").upper()
        action_id = _required_value(row, "Action ID", "actionid")
        symbol = _required_value(
            row,
            "Symbol",
            "symbol",
            "underlyingsymbol",
        ).upper()
        conid = _value(row, "conid", "underlyingconid")
        instrument_key = conid or symbol
        report_date = _parse_report_date(row)
        key = (account_id, currency, action_id)
        group = grouped.setdefault(
            key,
            _EventGroup(
                account_id=account_id,
                currency=currency,
                action_id=action_id,
                instrument_key=instrument_key,
                symbol=symbol,
                report_date=report_date,
                corporate_rows=[],
                cash_rows=[],
            ),
        )
        if group.instrument_key != instrument_key or group.symbol != symbol:
            raise IbkrFlexParseError(
                "同一 IBKR Action ID 出现多个证券身份，拒绝猜测映射。"
            )
        if group.report_date != report_date:
            raise IbkrFlexParseError(
                "同一 IBKR Action ID 的公司行动与现金交易日期不一致。"
            )
        if section == "corporate_action":
            group.corporate_rows.append(row)
        else:
            group.cash_rows.append(row)

    output_rows = [
        _convert_group(
            group,
            market=market,
            entitlement_id=entitlement_id if len(grouped) == 1 else None,
        )
        for group in sorted(
            grouped.values(),
            key=lambda item: (
                item.report_date,
                item.currency,
                item.action_id,
            ),
        )
    ]
    if entitlement_id and len(output_rows) != 1:
        raise IbkrFlexParseError("包含多笔公司行动时不能使用单一 entitlement_id。")
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(output_rows)
    return IbkrFlexConversion(
        csv_content=output.getvalue(),
        source_sha256=source_sha256,
        external_account_id=external_account_id,
        event_count=len(output_rows),
        source_row_count=len(rows),
        source_metadata={
            "adapter": ADAPTER_VERSION,
            "content_format": content_format,
            "source_sha256": source_sha256,
            "source_row_count": len(rows),
            "event_count": len(output_rows),
            "external_account_id": external_account_id,
            "market": market.upper(),
            "raw_source_persisted": False,
            "required_sections": ["Corporate Actions", "Cash Transactions"],
            "grouping_key": ["Account ID", "Currency", "Action ID"],
        },
    )


def _convert_group(
    group: _EventGroup,
    *,
    market: str,
    entitlement_id: str | None,
) -> dict[str, str]:
    transaction_ids: set[str] = set()
    conids: set[str] = set()
    share_quantity = Decimal("0")
    cash_in_lieu = Decimal("0")
    dividend_gross = Decimal("0")
    withholding_tax = Decimal("0")
    action_types: set[str] = set()

    for row in group.corporate_rows:
        action_type = _required_value(row, "Corporate Action Type", "type").upper()
        if action_type not in SUPPORTED_SHARE_ACTION_TYPES | SUPPORTED_CASH_ACTION_TYPES:
            raise IbkrFlexParseError(
                f"IBKR 公司行动类型 {action_type} 尚未受支持，不能按描述文本猜测。"
            )
        action_types.add(action_type)
        transaction_id = _required_value(
            row,
            "Transaction ID",
            "transactionid",
        )
        transaction_ids.add(transaction_id)
        conid = _value(row, "conid", "underlyingconid")
        if conid:
            conids.add(conid)
        if action_type in SUPPORTED_SHARE_ACTION_TYPES:
            share_quantity += _decimal(row, "Quantity", "quantity")
        elif action_type == "CA":
            cash_in_lieu += _positive_cash_value(row)

    for row in group.cash_rows:
        cash_type = _required_value(row, "Cash Transaction Type", "type").casefold()
        amount = _decimal(row, "Amount", "amount")
        if cash_type in DIVIDEND_CASH_TYPES:
            if amount <= 0:
                raise IbkrFlexParseError("IBKR Dividends 现金记录金额必须大于 0。")
            dividend_gross += amount
        elif cash_type in WITHHOLDING_CASH_TYPES:
            if amount >= 0:
                raise IbkrFlexParseError("IBKR Withholding Tax 现金记录金额必须小于 0。")
            withholding_tax += abs(amount)
        else:
            raise IbkrFlexParseError(
                f"IBKR Cash Transaction 类型 {cash_type} 尚未受支持。"
            )
        trade_id = _value(row, "tradeid", "transactionid")
        if trade_id:
            transaction_ids.add(trade_id)
        conid = _value(row, "conid", "underlyingconid")
        if conid:
            conids.add(conid)

    if "CD" in action_types and dividend_gross <= 0:
        raise IbkrFlexParseError(
            "IBKR Cash Dividend 必须同时提供 Cash Transactions 中的 Dividends 实际金额。"
        )
    if not group.corporate_rows:
        raise IbkrFlexParseError(
            "现金股息/预扣税记录缺少同账户、证券、币种和日期的 Corporate Action。"
        )
    gross_cash = dividend_gross
    if gross_cash == 0 and cash_in_lieu == 0 and share_quantity == 0:
        raise IbkrFlexParseError("IBKR 公司行动分组没有可结算的现金或股份变化。")
    if not transaction_ids:
        raise IbkrFlexParseError("IBKR 公司行动缺少唯一 Transaction ID。")
    source_rows = [
        {"section": "Corporate Actions", "fields": row}
        for row in group.corporate_rows
    ] + [
        {"section": "Cash Transactions", "fields": row}
        for row in group.cash_rows
    ]
    external_id = _external_event_id(group.action_id)
    return {
        "record_type": "corporate_action",
        "record_date": group.report_date.isoformat(),
        "currency": group.currency,
        "external_id": external_id,
        "market": market.strip().upper(),
        "symbol": group.symbol,
        "corporate_action_type": _normalized_action_type(action_types),
        "entitlement_id": entitlement_id or "",
        "gross_cash_amount": str(gross_cash),
        "tax": str(withholding_tax),
        "cash_in_lieu": str(cash_in_lieu),
        "share_quantity_delta": str(share_quantity),
        "ibkr_transaction_ids": json.dumps(
            sorted(transaction_ids),
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        "ibkr_action_id": group.action_id,
        "ibkr_conids": json.dumps(
            sorted(conids),
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        "ibkr_source_rows_json": json.dumps(
            source_rows,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ),
        "ibkr_adapter_version": ADAPTER_VERSION,
    }


def _parse_xml_rows(content: str) -> list[tuple[str, dict[str, str]]]:
    if "<!DOCTYPE" in content.upper() or "<!ENTITY" in content.upper():
        raise IbkrFlexParseError("IBKR Flex XML 不允许 DOCTYPE 或 ENTITY。")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise IbkrFlexParseError("IBKR Flex XML 无法解析。") from exc
    rows: list[tuple[str, dict[str, str]]] = []
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1].casefold()
        if tag not in {"corporateaction", "cashtransaction"}:
            continue
        rows.append(
            (
                "corporate_action" if tag == "corporateaction" else "cash_transaction",
                {_normalize_key(key): value.strip() for key, value in element.attrib.items()},
            )
        )
    return rows


def _parse_csv_rows(content: str) -> list[tuple[str, dict[str, str]]]:
    raw_rows = list(csv.reader(io.StringIO(content)))
    if not raw_rows:
        return []
    section_headers: dict[str, list[str]] = {}
    rows: list[tuple[str, dict[str, str]]] = []
    for raw in raw_rows:
        if len(raw) < 2:
            continue
        section = _normalize_section(raw[0])
        record_kind = raw[1].strip().casefold()
        if section is None:
            continue
        if record_kind == "header":
            section_headers[section] = [_normalize_key(value) for value in raw[2:]]
            continue
        if record_kind != "data":
            continue
        headers = section_headers.get(section)
        if headers is None:
            raise IbkrFlexParseError(f"IBKR Flex CSV 的 {raw[0]} 缺少 Header 行。")
        values = raw[2:]
        if len(values) != len(headers):
            raise IbkrFlexParseError(f"IBKR Flex CSV 的 {raw[0]} Data 列数与 Header 不一致。")
        rows.append(
            (
                section,
                {
                    key: value.strip()
                    for key, value in zip(headers, values, strict=True)
                },
            )
        )
    return rows


def _normalize_section(value: str) -> str | None:
    normalized = re.sub(r"[^a-z]", "", value.casefold())
    if normalized == "corporateactions":
        return "corporate_action"
    if normalized == "cashtransactions":
        return "cash_transaction"
    return None


def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def _value(row: dict[str, str], *keys: str) -> str:
    for key in keys:
        value = row.get(_normalize_key(key), "").strip()
        if value:
            return value
    return ""


def _required_value(row: dict[str, str], label: str, *keys: str) -> str:
    value = _value(row, *keys)
    if not value:
        raise IbkrFlexParseError(f"IBKR Flex 记录缺少 {label}。")
    return value


def _parse_report_date(row: dict[str, str]) -> date:
    raw = _value(row, "reportdate", "datetime", "date")
    if not raw:
        raise IbkrFlexParseError("IBKR Flex 记录缺少 Report Date。")
    if re.match(r"^\d{8}", raw):
        normalized = f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
    else:
        normalized = raw[:10].replace("/", "-")
    try:
        return date.fromisoformat(normalized)
    except ValueError as exc:
        raise IbkrFlexParseError("IBKR Flex Report Date 不是有效日期。") from exc


def _decimal(row: dict[str, str], label: str, *keys: str) -> Decimal:
    raw = _value(row, *keys)
    if not raw:
        return Decimal("0")
    try:
        value = Decimal(raw.replace(",", ""))
    except InvalidOperation as exc:
        raise IbkrFlexParseError(f"IBKR Flex {label} 不是有效数值。") from exc
    if not value.is_finite():
        raise IbkrFlexParseError(f"IBKR Flex {label} 必须是有限数值。")
    return value


def _positive_cash_value(row: dict[str, str]) -> Decimal:
    value = _decimal(row, "Cash in Lieu", "proceeds", "amount", "value")
    if value <= 0:
        raise IbkrFlexParseError("IBKR Contract Soulte 现金替代金额必须大于 0。")
    return value


def _external_event_id(action_id: str) -> str:
    if len(action_id) <= 138:
        return f"ibkr-action:{action_id}"
    digest = hashlib.sha256(action_id.encode("utf-8")).hexdigest()
    return f"ibkr-group:{digest}"


def _normalized_action_type(action_types: set[str]) -> str:
    if action_types == {"CD"}:
        return "cash_dividend"
    if action_types <= {"SD"}:
        return "stock_dividend"
    if action_types & {"CS", "FI", "FS"} and not action_types & {"CD", "SD", "RS"}:
        return "split"
    if action_types == {"RS"}:
        return "reverse_split"
    if action_types == {"CA"}:
        return "cash_in_lieu"
    return "mixed"
