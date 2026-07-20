from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import CHINA_TZ
from app.models import (
    DataItemRecord,
    EtfHoldingComponent,
    EtfHoldingSnapshot,
    Instrument,
    InstrumentClassification,
    Market,
)
from app.services.instrument_classifications import get_instrument_classification_as_of

ZERO = Decimal("0")
ONE = Decimal("1")
ETF_TRACKING_DATA_ITEM = "cn_etf_tracking_index"
INDEX_WEIGHT_DATA_ITEM = "cn_index_weights"
MAX_INDEX_WEIGHT_AGE_DAYS = 45
MAX_DAILY_HOLDING_AGE_DAYS = 7
MAX_PERIODIC_HOLDING_AGE_DAYS = 130
MIN_CLASSIFICATION_COVERAGE = Decimal("0.995")
MODEL_VERSION = "etf-industry-lookthrough-v2"


class IndustryLookthroughError(ValueError):
    """证券行业暴露缺少可复现的正式证据。"""


@dataclass(frozen=True)
class IndustryExposureResolution:
    scheme: str
    exposures: dict[str, Decimal]
    classification_record_ids: tuple[str, ...]
    direct_classification: InstrumentClassification | None
    primary_industry: str | None
    lookthrough: dict[str, object]


def resolve_industry_exposure_as_of(
    db: Session,
    *,
    instrument: Instrument,
    scheme: str,
    level: int,
    as_of: date,
) -> IndustryExposureResolution | None:
    normalized_scheme = scheme.strip().upper()
    direct = get_instrument_classification_as_of(
        db,
        instrument_id=instrument.id,
        scheme=normalized_scheme,
        level=level,
        as_of=as_of,
    )
    data_item_classification = (
        None
        if direct is not None
        else _data_item_classification_as_of(
            db,
            instrument=instrument,
            scheme=normalized_scheme,
            level=level,
            as_of=as_of,
        )
    )
    if instrument.instrument_type.strip().lower() != "etf":
        return _direct_resolution(
            direct,
            data_item_classification=data_item_classification,
            scheme=normalized_scheme,
        )

    daily_holdings = _latest_eligible_holding_snapshot(
        db,
        instrument=instrument,
        source_type="daily_portfolio_holdings",
        as_of=as_of,
        max_age_days=MAX_DAILY_HOLDING_AGE_DAYS,
    )
    if daily_holdings is not None:
        return _resolve_actual_holdings(
            db,
            instrument=instrument,
            snapshot=daily_holdings,
            scheme=normalized_scheme,
            level=level,
            as_of=as_of,
        )

    tracking = _latest_tracking_record(
        db,
        instrument=instrument,
        as_of=as_of,
    )
    if tracking is not None:
        return _resolve_index_proxy(
            db,
            instrument=instrument,
            tracking=tracking,
            scheme=normalized_scheme,
            level=level,
            as_of=as_of,
        )

    periodic_holdings = _latest_eligible_holding_snapshot(
        db,
        instrument=instrument,
        source_type="periodic_portfolio_report",
        as_of=as_of,
        max_age_days=MAX_PERIODIC_HOLDING_AGE_DAYS,
    )
    if periodic_holdings is not None:
        return _resolve_actual_holdings(
            db,
            instrument=instrument,
            snapshot=periodic_holdings,
            scheme=normalized_scheme,
            level=level,
            as_of=as_of,
        )
    return _direct_resolution(
        direct,
        data_item_classification=data_item_classification,
        scheme=normalized_scheme,
    )


def _latest_eligible_holding_snapshot(
    db: Session,
    *,
    instrument: Instrument,
    source_type: str,
    as_of: date,
    max_age_days: int,
) -> EtfHoldingSnapshot | None:
    cutoff = _knowledge_cutoff(as_of)
    snapshots = list(
        db.scalars(
            select(EtfHoldingSnapshot)
            .where(
                EtfHoldingSnapshot.etf_instrument_id == instrument.id,
                EtfHoldingSnapshot.source_type == source_type,
                EtfHoldingSnapshot.status == "completed",
                EtfHoldingSnapshot.lookthrough_eligible.is_(True),
                EtfHoldingSnapshot.as_of <= as_of,
                EtfHoldingSnapshot.published_at <= cutoff,
            )
            .order_by(
                EtfHoldingSnapshot.as_of.desc(),
                EtfHoldingSnapshot.published_at.desc(),
                EtfHoldingSnapshot.created_at.desc(),
                EtfHoldingSnapshot.id.desc(),
            )
        )
    )
    for snapshot in snapshots:
        if (as_of - snapshot.as_of).days <= max_age_days:
            return snapshot
    return None


def _resolve_actual_holdings(
    db: Session,
    *,
    instrument: Instrument,
    snapshot: EtfHoldingSnapshot,
    scheme: str,
    level: int,
    as_of: date,
) -> IndustryExposureResolution:
    components = list(
        db.scalars(
            select(EtfHoldingComponent)
            .where(
                EtfHoldingComponent.snapshot_id == snapshot.id,
                EtfHoldingComponent.weight.is_not(None),
                EtfHoldingComponent.weight > ZERO,
            )
            .order_by(
                EtfHoldingComponent.row_number.asc(),
                EtfHoldingComponent.id.asc(),
            )
        )
    )
    total_positive_weight = sum(
        (component.weight or ZERO for component in components),
        ZERO,
    )
    if total_positive_weight <= ZERO:
        raise IndustryLookthroughError(
            f"{instrument.market.code}:{instrument.symbol} 的正式持仓快照 "
            f"{snapshot.as_of} 不包含有效正权重。"
        )

    classified_weight = ZERO
    industry_raw_weights: dict[str, Decimal] = {}
    classification_ids: list[str] = []
    component_ids: list[str] = []
    missing_components: list[str] = []
    classified_component_count = 0
    for component in components:
        component_ids.append(component.id)
        component_instrument = (
            db.get(Instrument, component.instrument_id)
            if component.component_type == "security"
            and component.instrument_id is not None
            else None
        )
        classification = (
            _classification_evidence_as_of(
                db,
                instrument=component_instrument,
                scheme=scheme,
                level=level,
                as_of=as_of,
            )
            if component_instrument is not None
            else None
        )
        if classification is None:
            missing_components.append(
                component.identifier_value or component.holding_name
            )
            continue
        classification_name, classification_id = classification
        weight = component.weight or ZERO
        classified_weight += weight
        industry_raw_weights[classification_name] = (
            industry_raw_weights.get(classification_name, ZERO) + weight
        )
        classification_ids.append(classification_id)
        classified_component_count += 1

    coverage = classified_weight / total_positive_weight
    if coverage < MIN_CLASSIFICATION_COVERAGE:
        missing_preview = "、".join(missing_components[:5])
        suffix = "等" if len(missing_components) > 5 else ""
        raise IndustryLookthroughError(
            f"{instrument.market.code}:{instrument.symbol} 的正式持仓行业覆盖率"
            f"仅 {coverage:.2%}，低于 {MIN_CLASSIFICATION_COVERAGE:.2%}；"
            f"缺失成分：{missing_preview}{suffix}。"
        )
    exposures = {
        industry: weight / classified_weight
        for industry, weight in sorted(industry_raw_weights.items())
    }
    is_daily = snapshot.source_type == "daily_portfolio_holdings"
    age_days = (as_of - snapshot.as_of).days
    return IndustryExposureResolution(
        scheme=scheme,
        exposures=exposures,
        classification_record_ids=tuple(sorted(set(classification_ids))),
        direct_classification=None,
        primary_industry=None,
        lookthrough={
            "model_version": MODEL_VERSION,
            "method": (
                "actual_portfolio_holdings"
                if is_daily
                else "periodic_portfolio_holdings"
            ),
            "holding_snapshot_id": snapshot.id,
            "provider_code": snapshot.provider_code,
            "source_type": snapshot.source_type,
            "source_reference": snapshot.source_reference,
            "source_document_id": snapshot.source_document_id,
            "file_hash": snapshot.file_hash,
            "holding_date": snapshot.as_of.isoformat(),
            "holding_age_days": age_days,
            "published_at": snapshot.published_at.isoformat(),
            "component_record_ids": sorted(component_ids),
            "classification_record_ids": sorted(set(classification_ids)),
            "component_count": len(components),
            "classified_component_count": classified_component_count,
            "classification_coverage": str(coverage),
            "missing_components": sorted(missing_components),
            "interpretation": (
                "发行人每日正式组合持仓穿透。"
                if is_daily
                else "基金定期报告实际组合持仓穿透；披露存在时滞。"
            ),
        },
    )


def _direct_resolution(
    classification: InstrumentClassification | None,
    *,
    data_item_classification: tuple[str, str, DataItemRecord] | None,
    scheme: str,
) -> IndustryExposureResolution | None:
    if classification is None and data_item_classification is None:
        return None
    if classification is None:
        assert data_item_classification is not None
        code, name, record = data_item_classification
        return IndustryExposureResolution(
            scheme=scheme,
            exposures={name: ONE},
            classification_record_ids=(record.id,),
            direct_classification=None,
            primary_industry=name,
            lookthrough={
                "model_version": MODEL_VERSION,
                "method": "data_item_classification",
                "scheme": scheme,
                "classification_code": code,
                "classification_record_ids": [record.id],
                "provider_code": record.provider_code,
                "effective_at": record.effective_at.isoformat(),
                "known_at": record.known_at.isoformat(),
            },
        )
    return IndustryExposureResolution(
        scheme=scheme,
        exposures={classification.name: ONE},
        classification_record_ids=(classification.id,),
        direct_classification=classification,
        primary_industry=classification.name,
        lookthrough={
            "model_version": MODEL_VERSION,
            "method": "direct_classification",
            "classification_record_id": classification.id,
            "classification_record_ids": [classification.id],
        },
    )


def _latest_tracking_record(
    db: Session,
    *,
    instrument: Instrument,
    as_of: date,
) -> DataItemRecord | None:
    cutoff = _knowledge_cutoff(as_of)
    records = list(
        db.scalars(
            select(DataItemRecord)
            .where(
                DataItemRecord.data_item_code == ETF_TRACKING_DATA_ITEM,
                DataItemRecord.known_at <= cutoff,
                DataItemRecord.effective_at <= cutoff,
            )
            .order_by(
                DataItemRecord.known_at.desc(),
                DataItemRecord.ingested_at.desc(),
                DataItemRecord.id.desc(),
            )
        )
    )
    symbol = instrument.symbol.strip().upper()
    for record in records:
        if str(record.record_key.get("instrument_code", "")).strip().upper() == symbol:
            return record
    return None


def _resolve_index_proxy(
    db: Session,
    *,
    instrument: Instrument,
    tracking: DataItemRecord,
    scheme: str,
    level: int,
    as_of: date,
) -> IndustryExposureResolution:
    index_code = str(tracking.values.get("index_code", "")).strip().upper()
    if not index_code:
        raise IndustryLookthroughError(
            f"{instrument.market.code}:{instrument.symbol} 的 ETF 跟踪记录缺少稳定 index_code；"
            "系统不会根据基准名称猜测指数代码。"
        )
    cutoff = _knowledge_cutoff(as_of)
    candidates = [
        record
        for record in db.scalars(
            select(DataItemRecord)
            .where(
                DataItemRecord.data_item_code == INDEX_WEIGHT_DATA_ITEM,
                DataItemRecord.provider_code == tracking.provider_code,
                DataItemRecord.known_at <= cutoff,
                DataItemRecord.effective_at <= cutoff,
            )
            .order_by(
                DataItemRecord.known_at.asc(),
                DataItemRecord.ingested_at.asc(),
                DataItemRecord.id.asc(),
            )
        )
        if str(record.record_key.get("index_code", "")).strip().upper() == index_code
    ]
    by_date: dict[date, list[DataItemRecord]] = {}
    for record in candidates:
        raw_date = record.record_key.get("trade_date")
        try:
            trade_date = date.fromisoformat(str(raw_date))
        except ValueError:
            continue
        if trade_date <= as_of:
            by_date.setdefault(trade_date, []).append(record)
    if not by_date:
        raise IndustryLookthroughError(
            f"{instrument.market.code}:{instrument.symbol} 的跟踪指数 {index_code} "
            f"缺少截至 {as_of} 可知的正式成分权重。"
        )
    weight_date = max(by_date)
    age_days = (as_of - weight_date).days
    if age_days > MAX_INDEX_WEIGHT_AGE_DAYS:
        raise IndustryLookthroughError(
            f"{instrument.market.code}:{instrument.symbol} 的 {index_code} 成分权重"
            f"停留在 {weight_date}，已超过 {MAX_INDEX_WEIGHT_AGE_DAYS} 天时效上限。"
        )

    latest_by_component: dict[str, DataItemRecord] = {}
    for record in by_date[weight_date]:
        component_code = str(record.record_key.get("instrument_code", "")).strip().upper()
        if component_code:
            latest_by_component[component_code] = record
    weighted_records: list[tuple[str, DataItemRecord, Decimal]] = []
    for component_code, record in sorted(latest_by_component.items()):
        weight = _positive_decimal(record.values.get("weight"))
        if weight is not None:
            weighted_records.append((component_code, record, weight))
    total_weight = sum((item[2] for item in weighted_records), ZERO)
    if total_weight <= ZERO:
        raise IndustryLookthroughError(
            f"{instrument.market.code}:{instrument.symbol} 的 {index_code} 成分权重无有效正数。"
        )

    instruments = _component_instruments(
        db,
        component_codes=[item[0] for item in weighted_records],
    )
    classified_weight = ZERO
    industry_raw_weights: dict[str, Decimal] = {}
    classification_ids: list[str] = []
    weight_record_ids: list[str] = []
    missing_components: list[str] = []
    for component_code, record, weight in weighted_records:
        weight_record_ids.append(record.id)
        component = instruments.get(component_code)
        classification = (
            _classification_evidence_as_of(
                db,
                instrument=component,
                scheme=scheme,
                level=level,
                as_of=as_of,
            )
            if component is not None
            else None
        )
        if classification is None:
            missing_components.append(component_code)
            continue
        classification_name, classification_id = classification
        classified_weight += weight
        industry_raw_weights[classification_name] = (
            industry_raw_weights.get(classification_name, ZERO) + weight
        )
        classification_ids.append(classification_id)

    coverage = classified_weight / total_weight
    if coverage < MIN_CLASSIFICATION_COVERAGE:
        missing_preview = "、".join(missing_components[:5])
        suffix = "等" if len(missing_components) > 5 else ""
        raise IndustryLookthroughError(
            f"{instrument.market.code}:{instrument.symbol} 的 {index_code} 成分行业覆盖率"
            f"仅 {coverage:.2%}，低于 {MIN_CLASSIFICATION_COVERAGE:.2%}；"
            f"缺失成分：{missing_preview}{suffix}。"
        )
    exposures = {
        industry: weight / classified_weight
        for industry, weight in sorted(industry_raw_weights.items())
    }
    return IndustryExposureResolution(
        scheme=scheme,
        exposures=exposures,
        classification_record_ids=tuple(sorted(set(classification_ids))),
        direct_classification=None,
        primary_industry=None,
        lookthrough={
            "model_version": MODEL_VERSION,
            "method": "tracking_index_proxy",
            "tracking_record_id": tracking.id,
            "provider_code": tracking.provider_code,
            "index_code": index_code,
            "index_name": tracking.values.get("index_name"),
            "weight_date": weight_date.isoformat(),
            "weight_age_days": age_days,
            "weight_record_ids": sorted(weight_record_ids),
            "classification_record_ids": sorted(set(classification_ids)),
            "component_count": len(weighted_records),
            "classified_component_count": len(weighted_records) - len(missing_components),
            "classification_coverage": str(coverage),
            "missing_components": sorted(missing_components),
            "interpretation": "跟踪指数代理穿透，不代表基金实际持仓。",
        },
    )


def _classification_evidence_as_of(
    db: Session,
    *,
    instrument: Instrument,
    scheme: str,
    level: int,
    as_of: date,
) -> tuple[str, str] | None:
    formal = get_instrument_classification_as_of(
        db,
        instrument_id=instrument.id,
        scheme=scheme,
        level=level,
        as_of=as_of,
    )
    if formal is not None:
        return formal.name, formal.id
    data_item = _data_item_classification_as_of(
        db,
        instrument=instrument,
        scheme=scheme,
        level=level,
        as_of=as_of,
    )
    if data_item is None:
        return None
    _code, name, record = data_item
    return name, record.id


def _data_item_classification_as_of(
    db: Session,
    *,
    instrument: Instrument,
    scheme: str,
    level: int,
    as_of: date,
) -> tuple[str, str, DataItemRecord] | None:
    if scheme not in {"SW", "SW2021", "SHENWAN"} or level not in {1, 2, 3}:
        return None
    cutoff = _knowledge_cutoff(as_of)
    records = list(
        db.scalars(
            select(DataItemRecord)
            .where(
                DataItemRecord.data_item_code == "cn_sw_industry_membership",
                DataItemRecord.known_at <= cutoff,
                DataItemRecord.effective_at <= cutoff,
            )
            .order_by(
                DataItemRecord.known_at.desc(),
                DataItemRecord.ingested_at.desc(),
                DataItemRecord.id.desc(),
            )
        )
    )
    symbol = instrument.symbol.strip().upper()
    for record in records:
        if str(record.record_key.get("instrument_code", "")).strip().upper() != symbol:
            continue
        try:
            in_date = date.fromisoformat(str(record.record_key.get("in_date", "")))
        except ValueError:
            continue
        raw_out_date = record.values.get("out_date")
        try:
            out_date = (
                date.fromisoformat(str(raw_out_date)) if raw_out_date not in (None, "") else None
            )
        except ValueError:
            continue
        if in_date > as_of or (out_date is not None and out_date < as_of):
            continue
        code = str(record.values.get(f"level_{level}_code", "")).strip()
        name = str(record.values.get(f"level_{level}_name", "")).strip()
        if code and name:
            return code, name, record
    return None


def _component_instruments(
    db: Session,
    *,
    component_codes: list[str],
) -> dict[str, Instrument]:
    if not component_codes:
        return {}
    instruments = list(
        db.scalars(
            select(Instrument)
            .join(Market, Market.id == Instrument.market_id)
            .where(
                Market.code.in_(("CN", "CN_A")),
                Instrument.symbol.in_(component_codes),
            )
        )
    )
    return {instrument.symbol.strip().upper(): instrument for instrument in instruments}


def _positive_decimal(value: object) -> Decimal | None:
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return parsed if parsed > ZERO else None


def _knowledge_cutoff(as_of: date) -> datetime:
    return datetime.combine(as_of, time.max, tzinfo=CHINA_TZ)
