import math
from collections import Counter
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import ensure_china_timezone, now_china
from app.models import DataItemRecord, DataQualityIssue
from app.schemas.research_data_context import (
    ResearchDataContextRead,
    ResearchEvidenceRecordRead,
)

MACRO_DATA_ITEM_CODE = "cn_macro_indicators"
MONEY_FLOW_DATA_ITEM_CODE = "cn_a_money_flow"
RESEARCH_CONTEXT_DATA_ITEM_CODES = (MACRO_DATA_ITEM_CODE, MONEY_FLOW_DATA_ITEM_CODE)
RESEARCH_CONTEXT_SCAN_LIMIT = 2000
RESEARCH_CONTEXT_MACRO_LIMIT = 12
RESEARCH_CONTEXT_MONEY_FLOW_LIMIT = 8
RESEARCH_CONTEXT_VALUE_FIELD_LIMIT = 20
RESEARCH_CONTEXT_VALUE_TEXT_LIMIT = 1000


def build_research_data_context(
    db: Session,
    *,
    symbol: str | None = None,
    as_of: datetime | None = None,
) -> ResearchDataContextRead:
    cutoff = ensure_china_timezone(as_of or now_china())
    normalized_symbol = normalized_optional_text(symbol)
    candidates = list(
        db.scalars(
            select(DataItemRecord)
            .where(
                DataItemRecord.data_item_code.in_(RESEARCH_CONTEXT_DATA_ITEM_CODES),
                DataItemRecord.known_at <= cutoff,
            )
            .order_by(
                DataItemRecord.known_at.desc(),
                DataItemRecord.ingested_at.desc(),
                DataItemRecord.created_at.desc(),
            )
            .limit(RESEARCH_CONTEXT_SCAN_LIMIT)
        )
    )
    revision_counts = Counter(
        (record.data_item_code, record.provider_code, record.key_hash)
        for record in candidates
    )
    macro_records = latest_macro_records(candidates, revision_counts)
    money_flow_records = latest_money_flow_records(
        candidates,
        revision_counts,
        symbol=normalized_symbol,
    )
    open_quality_issue_count = int(
        db.scalar(
            select(func.count())
            .select_from(DataQualityIssue)
            .where(
                DataQualityIssue.dataset.in_(RESEARCH_CONTEXT_DATA_ITEM_CODES),
                DataQualityIssue.status == "OPEN",
            )
        )
        or 0
    )
    findings: list[str] = []
    if len(candidates) == RESEARCH_CONTEXT_SCAN_LIMIT:
        findings.append(
            f"研究证据扫描已达到 {RESEARCH_CONTEXT_SCAN_LIMIT} 条上限；"
            "当前结果仍保持有界，但应缩小数据范围或增加专用汇总表。"
        )
    if not macro_records:
        findings.append("截至查询时点暂无可用宏观指标证据。")
    if normalized_symbol and not money_flow_records:
        findings.append(f"截至查询时点暂无 {normalized_symbol} 的资金流证据。")
    elif not money_flow_records:
        findings.append("截至查询时点暂无可用市场资金流证据。")
    if open_quality_issue_count:
        findings.append(
            f"宏观与资金流数据存在 {open_quality_issue_count} 个开放质量问题，"
            "研究判断前应先核对 DataHub。"
        )
    return ResearchDataContextRead(
        as_of=cutoff,
        symbol=normalized_symbol,
        macro_records=macro_records,
        money_flow_records=money_flow_records,
        open_quality_issue_count=open_quality_issue_count,
        findings=findings,
    )


def latest_macro_records(
    candidates: list[DataItemRecord],
    revision_counts: Counter[tuple[str, str, str]],
) -> list[ResearchEvidenceRecordRead]:
    latest_by_series: dict[tuple[str, str], DataItemRecord] = {}
    for record in candidates:
        if record.data_item_code != MACRO_DATA_ITEM_CODE:
            continue
        indicator_code = key_text(record, "indicator_code")
        if indicator_code is None:
            continue
        series_key = (record.provider_code, indicator_code)
        current = latest_by_series.get(series_key)
        if current is None or evidence_order_key(record, period_field="period") > (
            evidence_order_key(current, period_field="period")
        ):
            latest_by_series[series_key] = record
    return [
        evidence_record_read(record, revision_counts)
        for record in sorted(
            latest_by_series.values(),
            key=recency_order_key,
            reverse=True,
        )[:RESEARCH_CONTEXT_MACRO_LIMIT]
    ]


def latest_money_flow_records(
    candidates: list[DataItemRecord],
    revision_counts: Counter[tuple[str, str, str]],
    *,
    symbol: str | None,
) -> list[ResearchEvidenceRecordRead]:
    latest_by_series: dict[tuple[str, str, str], DataItemRecord] = {}
    for record in candidates:
        if record.data_item_code != MONEY_FLOW_DATA_ITEM_CODE:
            continue
        instrument_code = key_text(record, "instrument_code")
        if symbol is not None and instrument_code != symbol:
            continue
        if symbol is None and instrument_code is not None:
            continue
        flow_scope = key_text(record, "flow_scope") or "market"
        series_key = (record.provider_code, flow_scope, instrument_code or "market")
        current = latest_by_series.get(series_key)
        if current is None or evidence_order_key(record, period_field="trade_date") > (
            evidence_order_key(current, period_field="trade_date")
        ):
            latest_by_series[series_key] = record
    return [
        evidence_record_read(record, revision_counts)
        for record in sorted(
            latest_by_series.values(),
            key=recency_order_key,
            reverse=True,
        )[:RESEARCH_CONTEXT_MONEY_FLOW_LIMIT]
    ]


def evidence_record_read(
    record: DataItemRecord,
    revision_counts: Counter[tuple[str, str, str]],
) -> ResearchEvidenceRecordRead:
    values, values_truncated = bounded_evidence_values(record.values)
    subject = (
        key_text(record, "indicator_code")
        or key_text(record, "instrument_code")
        or key_text(record, "flow_scope")
        or record.data_item_code
    )
    period = (
        key_text(record, "period")
        or key_text(record, "trade_date")
        or record.effective_at.date().isoformat()
    )
    return ResearchEvidenceRecordRead(
        record_id=record.id,
        data_item_code=record.data_item_code,
        provider_code=record.provider_code,
        subject=subject,
        period=period,
        values=values,
        value_field_count=len(record.values),
        values_truncated=values_truncated,
        effective_at=record.effective_at,
        known_at=record.known_at,
        ingested_at=record.ingested_at,
        source_hash=record.source_hash,
        revision_count=revision_counts[
            (record.data_item_code, record.provider_code, record.key_hash)
        ],
    )


def bounded_evidence_values(
    values: dict[str, object],
) -> tuple[dict[str, object], bool]:
    bounded: dict[str, object] = {}
    truncated = False
    for key, value in values.items():
        if len(bounded) == RESEARCH_CONTEXT_VALUE_FIELD_LIMIT:
            truncated = True
            break
        if value is None or isinstance(value, (bool, int)):
            bounded[key] = value
            continue
        if isinstance(value, float):
            if math.isfinite(value):
                bounded[key] = value
            else:
                truncated = True
            continue
        if isinstance(value, str):
            if len(value) > RESEARCH_CONTEXT_VALUE_TEXT_LIMIT:
                bounded[key] = value[:RESEARCH_CONTEXT_VALUE_TEXT_LIMIT]
                truncated = True
            else:
                bounded[key] = value
            continue
        truncated = True
    if len(bounded) < len(values):
        truncated = True
    return bounded, truncated


def key_text(record: DataItemRecord, field: str) -> str | None:
    return normalized_optional_text(record.record_key.get(field))


def evidence_order_key(
    record: DataItemRecord,
    *,
    period_field: str,
) -> tuple[str, str, str, str]:
    return (
        key_text(record, period_field) or "",
        record.known_at.isoformat(),
        record.ingested_at.isoformat(),
        record.created_at.isoformat(),
    )


def recency_order_key(record: DataItemRecord) -> tuple[str, str, str]:
    return (
        record.known_at.isoformat(),
        record.ingested_at.isoformat(),
        record.created_at.isoformat(),
    )


def normalized_optional_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None
