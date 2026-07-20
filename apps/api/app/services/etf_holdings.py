from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.time import ensure_china_timezone, now_china
from app.models import (
    DataProviderRecord,
    EtfHoldingComponent,
    EtfHoldingSnapshot,
    Instrument,
    InstrumentIdentifier,
    Market,
)
from app.schemas.datahub import EtfHoldingSnapshotImportRequest
from app.services.auth import write_audit

ETF_DISCLOSURE_PROVIDER_CODE = "official_etf_disclosure"
ETF_HOLDING_IMPORT_CONTRACT = "wealthquant-official-etf-holdings-v1"
ETF_HOLDING_MAX_ROWS = 5_000
ETF_HOLDING_REQUIRED_COLUMNS = {
    "component_type",
    "identifier_type",
    "identifier_value",
    "market_code",
    "holding_name",
    "quantity",
    "weight",
    "market_value",
    "currency",
    "source_record_id",
    "cash_substitution_flag",
    "creation_cash_amount",
    "redemption_cash_amount",
}
ETF_COMPONENT_TYPES = {"security", "fund", "cash", "derivative", "other"}
ETF_IDENTIFIER_TYPES = {"instrument_id", "ticker", "isin", "cusip", "sedol", "figi"}
ACTUAL_HOLDING_SOURCE_TYPES = {
    "daily_portfolio_holdings",
    "periodic_portfolio_report",
}
WEIGHT_TOLERANCE = Decimal("0.005")
MIN_RESOLVED_WEIGHT_COVERAGE = Decimal("0.995")
ZERO = Decimal("0")
ONE = Decimal("1")


class EtfHoldingImportError(ValueError):
    """ETF 正式披露来源或导入请求不满足受控导入边界。"""


@dataclass(frozen=True)
class ParsedEtfHoldingRow:
    row_number: int
    component_type: str
    instrument: Instrument | None
    identifier_type: str | None
    identifier_value: str | None
    holding_name: str
    quantity: Decimal | None
    weight: Decimal | None
    market_value: Decimal | None
    currency: str | None
    source_record_id: str
    cash_substitution_flag: str | None
    creation_cash_amount: Decimal | None
    redemption_cash_amount: Decimal | None


def import_etf_holding_snapshot(
    db: Session,
    *,
    imported_by_user_id: str,
    payload: EtfHoldingSnapshotImportRequest,
) -> EtfHoldingSnapshot:
    provider = db.scalar(
        select(DataProviderRecord).where(
            DataProviderRecord.code == ETF_DISCLOSURE_PROVIDER_CODE
        )
    )
    if provider is None or not provider.is_active:
        raise EtfHoldingImportError(
            "请先在数据源管理中启用 ETF 正式披露数据源。"
        )

    source_reference = payload.source_reference.strip()
    _validate_source_reference(source_reference)
    published_at = ensure_china_timezone(payload.published_at)
    if published_at.date() < payload.as_of:
        raise EtfHoldingImportError("published_at 不能早于持仓或申赎篮子 as_of。")
    etf = _resolve_instrument(
        db,
        identifier_type=payload.etf_identifier_type,
        identifier_value=payload.etf_identifier_value,
        market_code=payload.etf_market_code,
        effective_on=payload.as_of,
        known_at=published_at,
    )
    if etf is None:
        raise EtfHoldingImportError(
            "无法把 ETF 标识唯一映射到永久证券身份；ticker 必须同时提供 market_code。"
        )
    if etf.instrument_type.strip().lower() != "etf":
        raise EtfHoldingImportError("目标证券不是 ETF，不能导入 ETF 持仓证据。")

    csv_bytes = payload.csv_content.encode("utf-8")
    file_hash = hashlib.sha256(csv_bytes).hexdigest()
    existing = db.scalar(
        select(EtfHoldingSnapshot).where(
            EtfHoldingSnapshot.etf_instrument_id == etf.id,
            EtfHoldingSnapshot.source_type == payload.source_type,
            EtfHoldingSnapshot.as_of == payload.as_of,
            EtfHoldingSnapshot.file_hash == file_hash,
        )
    )
    if existing is not None:
        return existing

    snapshot = EtfHoldingSnapshot(
        imported_by_user_id=imported_by_user_id,
        etf_instrument_id=etf.id,
        provider_code=ETF_DISCLOSURE_PROVIDER_CODE,
        source_type=payload.source_type,
        source_reference=source_reference,
        source_document_id=payload.source_document_id.strip(),
        source_file_name=payload.source_file_name.strip(),
        file_hash=file_hash,
        as_of=payload.as_of,
        published_at=published_at,
        status="rejected",
    )
    db.add(snapshot)
    db.flush()

    rows, blocking_findings, row_count = _parse_rows(
        db,
        payload=payload,
        known_at=published_at,
    )
    snapshot.row_count = row_count
    snapshot.resolved_component_count = sum(
        1 for item in rows if item.instrument is not None
    )
    if blocking_findings:
        snapshot.findings = blocking_findings
        _write_import_audit(db, snapshot=snapshot)
        db.flush()
        return snapshot

    total_weight = sum(
        (item.weight for item in rows if item.weight is not None),
        ZERO,
    )
    positive_weight = sum(
        (
            item.weight
            for item in rows
            if item.weight is not None and item.weight > ZERO
        ),
        ZERO,
    )
    resolved_security_weight = sum(
        (
            item.weight
            for item in rows
            if item.weight is not None
            and item.weight > ZERO
            and item.component_type == "security"
            and item.instrument is not None
        ),
        ZERO,
    )
    coverage = (
        resolved_security_weight / positive_weight
        if positive_weight > ZERO
        else None
    )
    quality_findings: list[dict[str, object]] = []
    if payload.source_type in ACTUAL_HOLDING_SOURCE_TYPES:
        if abs(total_weight - ONE) > WEIGHT_TOLERANCE:
            quality_findings.append(
                _finding(
                    "weight_sum_out_of_range",
                    "组合持仓权重合计不在 99.5% 至 100.5% 之间，已保存证据但不会进入风险穿透。",
                    severity="warning",
                    actual=str(total_weight),
                )
            )
        if coverage is None or coverage < MIN_RESOLVED_WEIGHT_COVERAGE:
            quality_findings.append(
                _finding(
                    "resolved_security_weight_insufficient",
                    "可唯一映射到证券主数据的正权重股票低于 99.5%，已保存证据但不会进入风险穿透。",
                    severity="warning",
                    actual=str(coverage) if coverage is not None else None,
                )
            )

    ingested_at = now_china()
    for item in rows:
        source_payload = {
            "contract": ETF_HOLDING_IMPORT_CONTRACT,
            "file_hash": file_hash,
            "row_number": item.row_number,
            "component_type": item.component_type,
            "instrument_id": item.instrument.id if item.instrument is not None else None,
            "identifier_type": item.identifier_type,
            "identifier_value": item.identifier_value,
            "holding_name": item.holding_name,
            "quantity": str(item.quantity) if item.quantity is not None else None,
            "weight": str(item.weight) if item.weight is not None else None,
            "market_value": (
                str(item.market_value) if item.market_value is not None else None
            ),
            "currency": item.currency,
            "source_record_id": item.source_record_id,
            "cash_substitution_flag": item.cash_substitution_flag,
            "creation_cash_amount": (
                str(item.creation_cash_amount)
                if item.creation_cash_amount is not None
                else None
            ),
            "redemption_cash_amount": (
                str(item.redemption_cash_amount)
                if item.redemption_cash_amount is not None
                else None
            ),
        }
        source_hash = hashlib.sha256(
            json.dumps(
                source_payload,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        snapshot.components.append(
            EtfHoldingComponent(
                row_number=item.row_number,
                component_type=item.component_type,
                instrument_id=(
                    item.instrument.id if item.instrument is not None else None
                ),
                identifier_type=item.identifier_type,
                identifier_value=item.identifier_value,
                holding_name=item.holding_name,
                quantity=item.quantity,
                weight=item.weight,
                market_value=item.market_value,
                currency=item.currency,
                source_record_id=item.source_record_id,
                cash_substitution_flag=item.cash_substitution_flag,
                creation_cash_amount=item.creation_cash_amount,
                redemption_cash_amount=item.redemption_cash_amount,
                source_hash=source_hash,
                created_at=ingested_at,
            )
        )

    snapshot.status = "completed"
    snapshot.total_weight = total_weight if any(item.weight is not None for item in rows) else None
    snapshot.resolved_weight_coverage = coverage
    snapshot.lookthrough_eligible = (
        payload.source_type in ACTUAL_HOLDING_SOURCE_TYPES
        and abs(total_weight - ONE) <= WEIGHT_TOLERANCE
        and coverage is not None
        and coverage >= MIN_RESOLVED_WEIGHT_COVERAGE
    )
    snapshot.findings = quality_findings
    _write_import_audit(db, snapshot=snapshot)
    db.flush()
    return snapshot


def _parse_rows(
    db: Session,
    *,
    payload: EtfHoldingSnapshotImportRequest,
    known_at: datetime,
) -> tuple[list[ParsedEtfHoldingRow], list[dict[str, object]], int]:
    try:
        reader = csv.DictReader(io.StringIO(payload.csv_content.lstrip("\ufeff")))
    except csv.Error as exc:
        return [], [_finding("csv_invalid", str(exc))], 0
    fieldnames = [
        str(name).strip() for name in (reader.fieldnames or []) if name is not None
    ]
    if len(fieldnames) != len(set(fieldnames)):
        return [], [_finding("duplicate_columns", "CSV 不能包含重复列名。")], 0
    reader.fieldnames = fieldnames
    missing_columns = sorted(ETF_HOLDING_REQUIRED_COLUMNS - set(fieldnames))
    if missing_columns:
        return (
            [],
            [
                _finding(
                    "required_columns_missing",
                    "ETF 持仓 CSV 缺少必填列。",
                    actual=missing_columns,
                )
            ],
            0,
        )

    rows: list[ParsedEtfHoldingRow] = []
    findings: list[dict[str, object]] = []
    source_record_ids: set[str] = set()
    row_count = 0
    try:
        for row_number, row in enumerate(reader, start=2):
            row_count += 1
            if row_count > ETF_HOLDING_MAX_ROWS:
                findings.append(
                    _finding(
                        "row_limit_exceeded",
                        f"单次 ETF 持仓导入不能超过 {ETF_HOLDING_MAX_ROWS} 行。",
                        row_number=row_number,
                    )
                )
                break
            parsed, row_findings = _parse_row(
                db,
                row=row,
                row_number=row_number,
                payload=payload,
                known_at=known_at,
            )
            findings.extend(row_findings)
            if parsed is not None:
                if parsed.source_record_id in source_record_ids:
                    findings.append(
                        _finding(
                            "source_record_id_duplicate",
                            "同一文件内 source_record_id 必须唯一。",
                            row_number=row_number,
                            actual=parsed.source_record_id,
                        )
                    )
                else:
                    source_record_ids.add(parsed.source_record_id)
                    rows.append(parsed)
            if len(findings) >= 100:
                findings.append(
                    _finding(
                        "finding_limit_reached",
                        "错误过多，已停止继续解析；修复当前问题后重新导入。",
                    )
                )
                break
    except csv.Error as exc:
        findings.append(_finding("csv_invalid", str(exc)))
    if row_count == 0 and not findings:
        findings.append(_finding("empty_file", "ETF 持仓 CSV 不包含数据行。"))
    return rows, findings, row_count


def _parse_row(
    db: Session,
    *,
    row: dict[str, str | None],
    row_number: int,
    payload: EtfHoldingSnapshotImportRequest,
    known_at: datetime,
) -> tuple[ParsedEtfHoldingRow | None, list[dict[str, object]]]:
    findings: list[dict[str, object]] = []
    component_type = _text(row.get("component_type")).lower()
    identifier_type = _text(row.get("identifier_type")).lower() or None
    identifier_value = _text(row.get("identifier_value")).upper() or None
    holding_name = _text(row.get("holding_name"))
    source_record_id = _text(row.get("source_record_id"))
    currency = _text(row.get("currency")).upper() or None
    quantity = _decimal(row.get("quantity"))
    weight = _decimal(row.get("weight"))
    market_value = _decimal(row.get("market_value"))
    creation_cash_amount = _decimal(row.get("creation_cash_amount"))
    redemption_cash_amount = _decimal(row.get("redemption_cash_amount"))
    cash_substitution_flag = _text(row.get("cash_substitution_flag")) or None

    if component_type not in ETF_COMPONENT_TYPES:
        findings.append(
            _finding(
                "component_type_invalid",
                "component_type 必须是 security、fund、cash、derivative 或 other。",
                row_number=row_number,
                actual=component_type,
            )
        )
    if not holding_name:
        findings.append(
            _finding(
                "holding_name_missing",
                "holding_name 不能为空。",
                row_number=row_number,
            )
        )
    if not source_record_id:
        findings.append(
            _finding(
                "source_record_id_missing",
                "source_record_id 不能为空。",
                row_number=row_number,
            )
        )
    for field_name in (
        "quantity",
        "weight",
        "market_value",
        "creation_cash_amount",
        "redemption_cash_amount",
    ):
        raw_value = _text(row.get(field_name))
        if raw_value and _decimal(raw_value) is None:
            findings.append(
                _finding(
                    "decimal_invalid",
                    f"{field_name} 必须是十进制数字。",
                    row_number=row_number,
                    actual=raw_value,
                )
            )
    if weight is not None and (weight < Decimal("-5") or weight > Decimal("5")):
        findings.append(
            _finding(
                "weight_out_of_range",
                "weight 必须使用小数权重且位于 -5 至 5 之间，1 表示 100%。",
                row_number=row_number,
                actual=str(weight),
            )
        )
    if (
        payload.source_type in ACTUAL_HOLDING_SOURCE_TYPES
        and weight is None
    ):
        findings.append(
            _finding(
                "portfolio_weight_missing",
                "正式组合持仓的每一行都必须提供小数权重。",
                row_number=row_number,
            )
        )
    if (
        payload.source_type == "creation_redemption_basket"
        and component_type in {"security", "fund"}
        and quantity is None
    ):
        findings.append(
            _finding(
                "pcf_quantity_missing",
                "PCF 中的证券或基金成分必须提供最小申赎单位对应数量。",
                row_number=row_number,
            )
        )
    if component_type in {"security", "fund"}:
        if identifier_type not in ETF_IDENTIFIER_TYPES or not identifier_value:
            findings.append(
                _finding(
                    "security_identifier_missing",
                    "证券和基金成分必须提供受支持的永久标识。",
                    row_number=row_number,
                )
            )
    elif identifier_type is not None and identifier_type not in ETF_IDENTIFIER_TYPES:
        findings.append(
            _finding(
                "identifier_type_invalid",
                "identifier_type 不是受支持的永久标识类型。",
                row_number=row_number,
                actual=identifier_type,
            )
        )
    if findings:
        return None, findings

    instrument = None
    if component_type in {"security", "fund"}:
        assert identifier_type is not None
        assert identifier_value is not None
        instrument = _resolve_instrument(
            db,
            identifier_type=identifier_type,
            identifier_value=identifier_value,
            market_code=_text(row.get("market_code")).upper() or None,
            effective_on=payload.as_of,
            known_at=known_at,
        )
        if instrument is None:
            return (
                None,
                [
                    _finding(
                        "component_instrument_unresolved",
                        "无法把成分标识唯一映射到永久证券身份；"
                        "ticker 成分需额外提供 market_code 列。",
                        row_number=row_number,
                        actual={
                            "identifier_type": identifier_type,
                            "identifier_value": identifier_value,
                            "market_code": _text(row.get("market_code")).upper()
                            or None,
                        },
                    )
                ],
            )

    return (
        ParsedEtfHoldingRow(
            row_number=row_number,
            component_type=component_type,
            instrument=instrument,
            identifier_type=identifier_type,
            identifier_value=identifier_value,
            holding_name=holding_name,
            quantity=quantity,
            weight=weight,
            market_value=market_value,
            currency=currency,
            source_record_id=source_record_id,
            cash_substitution_flag=cash_substitution_flag,
            creation_cash_amount=creation_cash_amount,
            redemption_cash_amount=redemption_cash_amount,
        ),
        [],
    )


def _resolve_instrument(
    db: Session,
    *,
    identifier_type: str,
    identifier_value: str,
    market_code: str | None,
    effective_on: date,
    known_at: datetime,
) -> Instrument | None:
    normalized_type = identifier_type.strip().lower()
    normalized_value = identifier_value.strip().upper()
    normalized_market = market_code.strip().upper() if market_code else None
    if normalized_type == "instrument_id":
        return db.get(Instrument, normalized_value.lower())
    if normalized_type == "ticker":
        if normalized_market is None:
            return None
        matches = list(
            db.scalars(
                select(Instrument)
                .join(Market)
                .where(
                    Market.code == normalized_market,
                    func.upper(Instrument.symbol) == normalized_value,
                )
            )
        )
    else:
        matches = list(
            db.scalars(
                select(Instrument)
                .join(InstrumentIdentifier)
                .where(
                    func.lower(InstrumentIdentifier.identifier_type) == normalized_type,
                    func.upper(InstrumentIdentifier.value) == normalized_value,
                    InstrumentIdentifier.valid_from <= effective_on,
                    or_(
                        InstrumentIdentifier.valid_to.is_(None),
                        InstrumentIdentifier.valid_to >= effective_on,
                    ),
                    InstrumentIdentifier.known_at <= known_at,
                )
            )
        )
    unique = {item.id: item for item in matches}
    return next(iter(unique.values())) if len(unique) == 1 else None


def _validate_source_reference(source_reference: str) -> None:
    parsed = urlparse(source_reference)
    if parsed.scheme != "https" or not parsed.hostname:
        raise EtfHoldingImportError(
            "source_reference 必须是披露机构或监管机构的 HTTPS 原始来源地址。"
        )


def _decimal(value: object | None) -> Decimal | None:
    text = _text(value)
    if not text:
        return None
    try:
        parsed = Decimal(text)
    except InvalidOperation:
        return None
    return parsed if parsed.is_finite() else None


def _text(value: object | None) -> str:
    return str(value).strip() if value is not None else ""


def _finding(
    code: str,
    message: str,
    *,
    severity: str = "error",
    row_number: int | None = None,
    actual: object | None = None,
) -> dict[str, object]:
    finding: dict[str, object] = {
        "code": code,
        "severity": severity,
        "message": message,
    }
    if row_number is not None:
        finding["row_number"] = row_number
    if actual is not None:
        finding["actual"] = actual
    return finding


def _write_import_audit(
    db: Session,
    *,
    snapshot: EtfHoldingSnapshot,
) -> None:
    write_audit(
        db,
        action=f"data.etf_holding_import_{snapshot.status}",
        entity_type="etf_holding_snapshot",
        entity_id=snapshot.id,
        user_id=snapshot.imported_by_user_id,
        message=(
            "ETF 正式披露持仓证据已导入。"
            if snapshot.status == "completed"
            else "ETF 正式披露持仓文件未通过整批校验。"
        ),
        details={
            "contract": ETF_HOLDING_IMPORT_CONTRACT,
            "provider_code": snapshot.provider_code,
            "etf_instrument_id": snapshot.etf_instrument_id,
            "source_type": snapshot.source_type,
            "source_document_id": snapshot.source_document_id,
            "file_hash": snapshot.file_hash,
            "as_of": snapshot.as_of.isoformat(),
            "published_at": snapshot.published_at.isoformat(),
            "row_count": snapshot.row_count,
            "resolved_component_count": snapshot.resolved_component_count,
            "lookthrough_eligible": snapshot.lookthrough_eligible,
            "finding_count": len(snapshot.findings),
        },
    )
