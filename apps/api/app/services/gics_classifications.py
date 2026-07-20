from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.time import ensure_china_timezone, now_china
from app.models import (
    DataProviderRecord,
    GicsClassificationImport,
    Instrument,
    InstrumentClassification,
    InstrumentIdentifier,
    Market,
)
from app.schemas.datahub import GicsClassificationImportRequest
from app.services.auth import write_audit

GICS_PROVIDER_CODE = "sp_global_gics"
GICS_SCHEME = "GICS"
GICS_IMPORT_CONTRACT = "wealthquant-gics-licensed-import-v1"
GICS_MAX_ROWS = 5_000
GICS_REQUIRED_COLUMNS = {
    "identifier_type",
    "identifier_value",
    "gics_code",
    "sector_name",
    "industry_group_name",
    "industry_name",
    "sub_industry_name",
    "source_record_id",
}
GICS_IDENTIFIER_TYPES = {"instrument_id", "ticker", "isin", "cusip", "sedol", "figi"}
GICS_CODE_PATTERN = re.compile(r"^\d{8}$")


class GicsClassificationImportError(ValueError):
    """GICS 授权来源配置或导入请求不满足安全边界。"""


@dataclass(frozen=True)
class ParsedGicsRow:
    row_number: int
    instrument: Instrument
    identifier_type: str
    identifier_value: str
    market_code: str | None
    gics_code: str
    names: tuple[str, str, str, str]
    effective_from: date
    effective_to: date | None
    source_record_id: str


def import_gics_classifications(
    db: Session,
    *,
    imported_by_user_id: str,
    payload: GicsClassificationImportRequest,
) -> GicsClassificationImport:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == GICS_PROVIDER_CODE)
    )
    if provider is None or not provider.is_active:
        raise GicsClassificationImportError(
            "请先在数据源管理中配置并启用 S&P Global GICS 授权数据源。"
        )
    configured_reference = _text((provider.config or {}).get("license_reference"))
    if configured_reference != payload.source_reference.strip():
        raise GicsClassificationImportError(
            "导入来源与数据源中保存的 GICS 授权参考不一致。"
        )

    delivery_at = ensure_china_timezone(payload.delivery_at)
    if delivery_at.date() < payload.as_of:
        raise GicsClassificationImportError("delivery_at 不能早于数据包 as_of。")
    csv_bytes = payload.csv_content.encode("utf-8")
    file_hash = hashlib.sha256(csv_bytes).hexdigest()
    existing_import = db.scalar(
        select(GicsClassificationImport).where(
            GicsClassificationImport.source_package == payload.source_package,
            GicsClassificationImport.scheme_version == payload.scheme_version,
            GicsClassificationImport.file_hash == file_hash,
        )
    )
    if existing_import is not None:
        return existing_import

    batch = GicsClassificationImport(
        imported_by_user_id=imported_by_user_id,
        provider_code=GICS_PROVIDER_CODE,
        source_package=payload.source_package,
        scheme_version=payload.scheme_version,
        source_reference=payload.source_reference.strip(),
        source_file_name=payload.source_file_name.strip(),
        file_hash=file_hash,
        as_of=payload.as_of,
        delivery_at=delivery_at,
        status="rejected",
    )
    db.add(batch)
    db.flush()

    parsed_rows, findings, row_count = _parse_rows(
        db,
        payload=payload,
        delivery_at=delivery_at,
    )
    batch.row_count = row_count
    batch.resolved_instrument_count = len({item.instrument.id for item in parsed_rows})
    if not findings:
        findings.extend(_overlap_findings(parsed_rows))
    if findings:
        batch.findings = findings
        _write_import_audit(db, batch=batch)
        db.flush()
        return batch

    inserted = 0
    reused = 0
    ingested_at = now_china()
    for item in parsed_rows:
        for level, (code, name) in enumerate(
            (
                (f"{item.gics_code[:2]}000000", item.names[0]),
                (f"{item.gics_code[:4]}0000", item.names[1]),
                (f"{item.gics_code[:6]}00", item.names[2]),
                (item.gics_code, item.names[3]),
            ),
            start=1,
        ):
            source_payload = {
                "contract": GICS_IMPORT_CONTRACT,
                "file_hash": file_hash,
                "row_number": item.row_number,
                "instrument_id": item.instrument.id,
                "scheme": GICS_SCHEME,
                "scheme_version": payload.scheme_version,
                "level": level,
                "code": code,
                "name": name,
                "effective_from": item.effective_from.isoformat(),
                "effective_to": (
                    item.effective_to.isoformat() if item.effective_to else None
                ),
                "source_record_id": item.source_record_id,
            }
            source_hash = hashlib.sha256(
                json.dumps(
                    source_payload,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
            existing = db.scalar(
                select(InstrumentClassification).where(
                    InstrumentClassification.instrument_id == item.instrument.id,
                    InstrumentClassification.scheme == GICS_SCHEME,
                    InstrumentClassification.level == level,
                    InstrumentClassification.source_hash == source_hash,
                )
            )
            if existing is not None:
                reused += 1
                continue
            db.add(
                InstrumentClassification(
                    instrument_id=item.instrument.id,
                    scheme=GICS_SCHEME,
                    level=level,
                    code=code,
                    name=name,
                    scheme_version=payload.scheme_version,
                    provider_code=GICS_PROVIDER_CODE,
                    source_reference=payload.source_reference.strip(),
                    source_record_id=item.source_record_id,
                    source_hash=source_hash,
                    valid_from=item.effective_from,
                    valid_to=item.effective_to,
                    known_at=delivery_at,
                    ingested_at=ingested_at,
                )
            )
            inserted += 1

    batch.status = "completed"
    batch.inserted_record_count = inserted
    batch.reused_record_count = reused
    batch.findings = []
    _write_import_audit(db, batch=batch)
    db.flush()
    return batch


def _parse_rows(
    db: Session,
    *,
    payload: GicsClassificationImportRequest,
    delivery_at: datetime,
) -> tuple[list[ParsedGicsRow], list[dict[str, object]], int]:
    try:
        reader = csv.DictReader(io.StringIO(payload.csv_content.lstrip("\ufeff")))
    except csv.Error as exc:
        return [], [_finding("csv_invalid", str(exc))], 0
    normalized_fieldnames = [
        str(name).strip() for name in (reader.fieldnames or []) if name is not None
    ]
    if len(normalized_fieldnames) != len(set(normalized_fieldnames)):
        return [], [_finding("duplicate_columns", "GICS CSV 不能包含重复列名。")], 0
    reader.fieldnames = normalized_fieldnames
    fieldnames = set(normalized_fieldnames)
    missing_columns = sorted(GICS_REQUIRED_COLUMNS - fieldnames)
    if missing_columns:
        return (
            [],
            [
                _finding(
                    "required_columns_missing",
                    "GICS CSV 缺少必填列。",
                    actual=missing_columns,
                )
            ],
            0,
        )

    rows: list[ParsedGicsRow] = []
    findings: list[dict[str, object]] = []
    row_count = 0
    try:
        for row_number, row in enumerate(reader, start=2):
            row_count += 1
            if row_count > GICS_MAX_ROWS:
                findings.append(
                    _finding(
                        "row_limit_exceeded",
                        f"单次 GICS 导入不能超过 {GICS_MAX_ROWS} 行。",
                        row_number=row_number,
                    )
                )
                break
            parsed, row_findings = _parse_row(
                db,
                row=row,
                row_number=row_number,
                payload=payload,
                delivery_at=delivery_at,
            )
            findings.extend(row_findings)
            if parsed is not None:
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
        findings.append(_finding("empty_file", "GICS CSV 不包含数据行。"))
    return rows, findings, row_count


def _parse_row(
    db: Session,
    *,
    row: dict[str, str | None],
    row_number: int,
    payload: GicsClassificationImportRequest,
    delivery_at: datetime,
) -> tuple[ParsedGicsRow | None, list[dict[str, object]]]:
    findings: list[dict[str, object]] = []
    identifier_type = _text(row.get("identifier_type")).lower()
    identifier_value = _text(row.get("identifier_value")).upper()
    market_code = _text(row.get("market_code")).upper() or None
    gics_code = _text(row.get("gics_code"))
    source_record_id = _text(row.get("source_record_id"))
    names = (
        _text(row.get("sector_name")),
        _text(row.get("industry_group_name")),
        _text(row.get("industry_name")),
        _text(row.get("sub_industry_name")),
    )
    if identifier_type not in GICS_IDENTIFIER_TYPES:
        findings.append(
            _finding(
                "identifier_type_invalid",
                "identifier_type 必须是受支持的永久标识类型。",
                row_number=row_number,
                actual=identifier_type,
            )
        )
    if not identifier_value:
        findings.append(
            _finding(
                "identifier_missing",
                "identifier_value 不能为空。",
                row_number=row_number,
            )
        )
    if identifier_type == "ticker" and not market_code:
        findings.append(
            _finding(
                "ticker_market_missing",
                "ticker 标识必须同时提供 market_code，不能跨市场猜测证券。",
                row_number=row_number,
            )
        )
    if not GICS_CODE_PATTERN.fullmatch(gics_code):
        findings.append(
            _finding(
                "gics_code_invalid",
                "gics_code 必须是 8 位数字的 GICS sub-industry code。",
                row_number=row_number,
                actual=gics_code,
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
    if any(not name for name in names):
        findings.append(
            _finding(
                "hierarchy_name_missing",
                "GICS 四级名称均不能为空。",
                row_number=row_number,
            )
        )
    effective_from_text = _text(row.get("effective_from"))
    effective_to_text = _text(row.get("effective_to"))
    effective_from = _parse_date(effective_from_text)
    effective_to = _parse_date(effective_to_text)
    if effective_from_text and effective_from is None:
        findings.append(
            _finding(
                "effective_from_invalid",
                "effective_from 必须使用 YYYY-MM-DD。",
                row_number=row_number,
                actual=effective_from_text,
            )
        )
    if effective_to_text and effective_to is None:
        findings.append(
            _finding(
                "effective_to_invalid",
                "effective_to 必须使用 YYYY-MM-DD。",
                row_number=row_number,
                actual=effective_to_text,
            )
        )
    if payload.source_package == "gics_history" and effective_from is None:
        findings.append(
            _finding(
                "history_effective_from_missing",
                "GICS History 每行必须提供 effective_from。",
                row_number=row_number,
            )
        )
    effective_from = effective_from or payload.as_of
    if effective_to is not None and effective_to < effective_from:
        findings.append(
            _finding(
                "effective_range_invalid",
                "effective_to 不能早于 effective_from。",
                row_number=row_number,
            )
        )
    if findings:
        return None, findings

    instrument = _resolve_instrument(
        db,
        identifier_type=identifier_type,
        identifier_value=identifier_value,
        market_code=market_code,
        effective_from=effective_from,
        delivery_at=delivery_at,
    )
    if instrument is None:
        return (
            None,
            [
                _finding(
                    "instrument_unresolved",
                    "无法把授权数据中的证券标识唯一映射到永久证券身份。",
                    row_number=row_number,
                    actual={
                        "identifier_type": identifier_type,
                        "identifier_value": identifier_value,
                        "market_code": market_code,
                    },
                )
            ],
        )
    return (
        ParsedGicsRow(
            row_number=row_number,
            instrument=instrument,
            identifier_type=identifier_type,
            identifier_value=identifier_value,
            market_code=market_code,
            gics_code=gics_code,
            names=names,
            effective_from=effective_from,
            effective_to=effective_to,
            source_record_id=source_record_id,
        ),
        [],
    )


def _resolve_instrument(
    db: Session,
    *,
    identifier_type: str,
    identifier_value: str,
    market_code: str | None,
    effective_from: date,
    delivery_at: datetime,
) -> Instrument | None:
    if identifier_type == "instrument_id":
        return db.get(Instrument, identifier_value.lower())
    if identifier_type == "ticker":
        matches = list(
            db.scalars(
                select(Instrument)
                .join(Market)
                .where(
                    Market.code == market_code,
                    func.upper(Instrument.symbol) == identifier_value,
                )
            )
        )
    else:
        matches = list(
            db.scalars(
                select(Instrument)
                .join(InstrumentIdentifier)
                .where(
                    func.lower(InstrumentIdentifier.identifier_type) == identifier_type,
                    func.upper(InstrumentIdentifier.value) == identifier_value,
                    InstrumentIdentifier.valid_from <= effective_from,
                    or_(
                        InstrumentIdentifier.valid_to.is_(None),
                        InstrumentIdentifier.valid_to >= effective_from,
                    ),
                    InstrumentIdentifier.known_at <= delivery_at,
                )
            )
        )
    unique = {item.id: item for item in matches}
    return next(iter(unique.values())) if len(unique) == 1 else None


def _overlap_findings(rows: list[ParsedGicsRow]) -> list[dict[str, object]]:
    by_instrument: dict[str, list[ParsedGicsRow]] = {}
    for row in rows:
        by_instrument.setdefault(row.instrument.id, []).append(row)
    findings: list[dict[str, object]] = []
    for instrument_id, items in by_instrument.items():
        ordered = sorted(items, key=lambda item: (item.effective_from, item.row_number))
        for previous, current in zip(ordered, ordered[1:], strict=False):
            if previous.effective_to is None or current.effective_from <= previous.effective_to:
                findings.append(
                    _finding(
                        "classification_period_overlap",
                        "同一证券的 GICS 分类有效区间不能重叠。",
                        row_number=current.row_number,
                        actual={
                            "instrument_id": instrument_id,
                            "previous_row_number": previous.row_number,
                        },
                    )
                )
    return findings


def _write_import_audit(
    db: Session,
    *,
    batch: GicsClassificationImport,
) -> None:
    write_audit(
        db,
        action=f"data.gics_import_{batch.status}",
        entity_type="gics_classification_import",
        entity_id=batch.id,
        user_id=batch.imported_by_user_id,
        message=(
            "GICS 授权分类文件已导入。"
            if batch.status == "completed"
            else "GICS 授权分类文件未通过整批校验。"
        ),
        details={
            "contract": GICS_IMPORT_CONTRACT,
            "provider_code": batch.provider_code,
            "source_package": batch.source_package,
            "scheme_version": batch.scheme_version,
            "file_hash": batch.file_hash,
            "row_count": batch.row_count,
            "resolved_instrument_count": batch.resolved_instrument_count,
            "inserted_record_count": batch.inserted_record_count,
            "reused_record_count": batch.reused_record_count,
            "finding_count": len(batch.findings),
        },
    )


def _parse_date(value: object) -> date | None:
    text = _text(value)
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _text(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _finding(
    code: str,
    message: str,
    *,
    row_number: int | None = None,
    actual: object | None = None,
) -> dict[str, object]:
    finding: dict[str, object] = {
        "code": code,
        "severity": "blocking",
        "message": message,
    }
    if row_number is not None:
        finding["row_number"] = row_number
    if actual is not None:
        finding["actual"] = actual
    return finding
