from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import date, datetime, time
from decimal import Decimal
from math import sqrt

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.application.research_data import load_research_adjustment_factors
from app.application.risk_data import (
    RiskAdjustmentFactorLike,
    RiskInstrumentReference,
)
from app.core.config import Settings, get_settings
from app.core.time import CHINA_TZ, ensure_china_timezone
from app.models import (
    Instrument,
    InstrumentClassification,
)
from app.sandbox.protocol import SandboxResearchInput
from app.services.price_adjustments import (
    PRICE_ADJUSTMENT_POLICY_VERSION,
    adjust_price,
)

FORWARD_RETURN_HORIZON = "next-session-close-to-close"
REGRESSION_WEIGHT_SCHEME = "sqrt-trailing-20-session-amount-v1"
INDUSTRY_CLASSIFICATION_SCHEME = "TUSHARE_INDUSTRY"
INDUSTRY_CLASSIFICATION_LEVEL = 1
COUNTRY_CONTROL_SCHEME = "ISO_3166_1_ALPHA2_MARKET_MASTER_V1"
MINIMUM_WEIGHT_OBSERVATIONS = 5


def attach_factor_forward_returns(
    db: Session,
    *,
    request: SandboxResearchInput,
    result: dict[str, object],
    settings: Settings | None = None,
) -> dict[str, object]:
    enriched = deepcopy(result)
    records = enriched.get("records")
    if not isinstance(records, list):
        return enriched
    factor_rows = [
        item for item in records if isinstance(item, dict) and _is_factor_record(item.get("values"))
    ]
    if not factor_rows:
        return enriched
    instrument_ids = {
        str(values["instrument_id"])
        for item in factor_rows
        if isinstance((values := item.get("values")), dict) and values.get("instrument_id")
    }
    exposure_dates = {
        date.fromisoformat(str(item["trade_date"]))
        for item in factor_rows
        if item.get("trade_date") is not None
    }
    if not instrument_ids or not exposure_dates:
        return enriched
    end_date = date.fromisoformat(str(request.payload["end_date"]))
    classifications = list(
        db.scalars(
            select(InstrumentClassification)
            .where(
                InstrumentClassification.instrument_id.in_(instrument_ids),
                InstrumentClassification.scheme == INDUSTRY_CLASSIFICATION_SCHEME,
                InstrumentClassification.level == INDUSTRY_CLASSIFICATION_LEVEL,
                InstrumentClassification.valid_from <= max(exposure_dates),
                InstrumentClassification.known_at
                <= datetime.combine(
                    max(exposure_dates),
                    time.max,
                    tzinfo=CHINA_TZ,
                ),
            )
            .order_by(
                InstrumentClassification.instrument_id.asc(),
                InstrumentClassification.known_at.asc(),
                InstrumentClassification.ingested_at.asc(),
                InstrumentClassification.id.asc(),
            )
        )
    )
    classifications_by_instrument: dict[str, list[InstrumentClassification]] = {}
    for classification in classifications:
        classifications_by_instrument.setdefault(
            classification.instrument_id,
            [],
        ).append(classification)
    instruments = {
        instrument.id: instrument
        for instrument in db.scalars(
            select(Instrument)
            .options(selectinload(Instrument.market))
            .where(Instrument.id.in_(instrument_ids))
        )
    }
    known_at_lte = datetime.combine(end_date, time.max, tzinfo=CHINA_TZ)
    snapshot_id_value = request.payload.get(
        "adjustment_factor_dataset_snapshot_id"
    )
    snapshot_id = (
        snapshot_id_value.strip()
        if isinstance(snapshot_id_value, str) and snapshot_id_value.strip()
        else None
    )
    factors, factor_query_evidence = load_research_adjustment_factors(
        db,
        snapshot_id=snapshot_id,
        instruments=[
            RiskInstrumentReference(
                instrument_id=instrument.id,
                market=instrument.market.code,
                symbol=instrument.symbol,
            )
            for instrument in instruments.values()
        ],
        start_date=min(exposure_dates),
        end_date=end_date,
        known_at_lte=known_at_lte,
        settings=settings or get_settings(),
    )
    factor_reference = request.payload.get(
        "adjustment_factor_dataset_query_summary"
    )
    factor_reference_evidence = (
        dict(factor_reference) if isinstance(factor_reference, dict) else {}
    )
    factor_reference_evidence.update(factor_query_evidence)
    latest_factor: dict[tuple[str, date], RiskAdjustmentFactorLike] = {}
    for factor in factors:
        if factor.instrument_id is not None:
            latest_factor[(factor.instrument_id, factor.trade_date)] = factor
    bars_by_symbol = {
        symbol: sorted(rows, key=lambda row: row.trade_date)
        for symbol, rows in request.bars_by_symbol.items()
    }
    for item in factor_rows:
        values = item.get("values")
        assert isinstance(values, dict)
        for key in (
            "forward_return",
            "forward_return_date",
            "forward_return_horizon",
            "forward_return_lineage",
            "regression_weight",
            "regression_weight_scheme",
            "regression_weight_status",
            "regression_weight_lineage",
            "industry_code",
            "industry_name",
            "industry_classification_scheme",
            "industry_classification_level",
            "industry_classification_record_id",
            "industry_classification_source_hash",
            "industry_classification_status",
            "categorical_controls",
        ):
            values.pop(key, None)
        symbol = str(values.get("symbol", ""))
        instrument_id = str(values.get("instrument_id", ""))
        try:
            exposure_date = date.fromisoformat(str(item["trade_date"]))
        except (KeyError, ValueError):
            values["forward_return_status"] = "invalid_exposure_date"
            continue
        bars = bars_by_symbol.get(symbol, [])
        trailing_amount_bars = [
            bar for bar in bars if bar.trade_date < exposure_date and bar.amount > Decimal("0")
        ][-20:]
        if len(trailing_amount_bars) >= MINIMUM_WEIGHT_OBSERVATIONS:
            average_amount = sum(
                (bar.amount for bar in trailing_amount_bars),
                start=Decimal("0"),
            ) / Decimal(len(trailing_amount_bars))
            values.update(
                {
                    "regression_weight": sqrt(float(average_amount)),
                    "regression_weight_scheme": REGRESSION_WEIGHT_SCHEME,
                    "regression_weight_status": "ready",
                    "regression_weight_lineage": {
                        "source": "frozen-research-daily-bars",
                        "observation_count": len(trailing_amount_bars),
                        "window_start": (trailing_amount_bars[0].trade_date.isoformat()),
                        "window_end": (trailing_amount_bars[-1].trade_date.isoformat()),
                        "average_amount": str(average_amount),
                    },
                }
            )
        else:
            values["regression_weight_status"] = "insufficient_history"
        selected_classification = _classification_as_of(
            classifications_by_instrument.get(instrument_id, []),
            exposure_date=exposure_date,
        )
        if selected_classification is None:
            values["industry_classification_status"] = "missing"
        else:
            values.update(
                {
                    "industry_code": (selected_classification.code or selected_classification.name),
                    "industry_name": selected_classification.name,
                    "industry_classification_scheme": (selected_classification.scheme),
                    "industry_classification_level": (selected_classification.level),
                    "industry_classification_record_id": (selected_classification.id),
                    "industry_classification_source_hash": (selected_classification.source_hash),
                    "industry_classification_status": "ready",
                }
            )
        categorical_controls: dict[str, dict[str, object]] = {}
        instrument = instruments.get(instrument_id)
        if (
            instrument is not None
            and instrument.market.country_code is not None
            and instrument.market.country_code.strip()
        ):
            country_code = instrument.market.country_code.strip().upper()
            country_lineage = {
                "source": "market-master",
                "market_id": instrument.market.id,
                "market_code": instrument.market.code,
                "country_code": country_code,
            }
            categorical_controls["country"] = {
                "label": country_code,
                "name": country_code,
                "scheme": COUNTRY_CONTROL_SCHEME,
                "status": "ready",
                "evidence_id": instrument.market.id,
                "evidence_hash": _canonical_hash(country_lineage),
                "lineage": country_lineage,
            }
        else:
            categorical_controls["country"] = {
                "status": "unavailable",
                "reason": "market_country_code_missing",
            }
        for control_code in (
            "fundamental_profitability",
            "fundamental_leverage",
        ):
            categorical_controls[control_code] = {
                "status": "unavailable",
                "reason": "financial_facts_snapshot_not_declared",
            }
        values["categorical_controls"] = categorical_controls
        current_index = next(
            (index for index, bar in enumerate(bars) if bar.trade_date == exposure_date),
            None,
        )
        if current_index is None or current_index + 1 >= len(bars):
            values["forward_return_status"] = "missing_next_session_bar"
            continue
        current_bar = bars[current_index]
        next_bar = bars[current_index + 1]
        current_factor = latest_factor.get((instrument_id, current_bar.trade_date))
        next_factor = latest_factor.get((instrument_id, next_bar.trade_date))
        if current_factor is None or next_factor is None:
            values["forward_return_status"] = "missing_adjustment_factor"
            continue
        current_adjusted_close = adjust_price(
            current_bar.close,
            factor=current_factor.adj_factor,
            mode="hfq",
        )
        next_adjusted_close = adjust_price(
            next_bar.close,
            factor=next_factor.adj_factor,
            mode="hfq",
        )
        if current_adjusted_close <= Decimal("0") or next_adjusted_close <= Decimal("0"):
            values["forward_return_status"] = "invalid_adjusted_close"
            continue
        forward_return = next_adjusted_close / current_adjusted_close - Decimal("1")
        values.update(
            {
                "forward_return": float(forward_return),
                "forward_return_date": next_bar.trade_date.isoformat(),
                "forward_return_horizon": FORWARD_RETURN_HORIZON,
                "forward_return_status": "ready",
                "forward_return_lineage": {
                    "price_semantics": "point-in-time-adjusted-close",
                    "price_adjustment_mode": "hfq",
                    "price_adjustment_policy": PRICE_ADJUSTMENT_POLICY_VERSION,
                    "current_trade_date": current_bar.trade_date.isoformat(),
                    "current_close": str(current_bar.close),
                    "current_adjustment_factor_record_id": current_factor.id,
                    "current_adjustment_factor_source_hash": current_factor.source_hash,
                    "next_trade_date": next_bar.trade_date.isoformat(),
                    "next_close": str(next_bar.close),
                    "next_adjustment_factor_record_id": next_factor.id,
                    "next_adjustment_factor_source_hash": next_factor.source_hash,
                    "adjustment_factor_dataset": factor_reference_evidence,
                },
            }
        )
    return enriched


def _classification_as_of(
    records: list[InstrumentClassification],
    *,
    exposure_date: date,
) -> InstrumentClassification | None:
    knowledge_cutoff = datetime.combine(
        exposure_date,
        time.max,
        tzinfo=CHINA_TZ,
    )
    selected: InstrumentClassification | None = None
    for record in records:
        if (
            record.valid_from > exposure_date
            or (record.valid_to is not None and record.valid_to < exposure_date)
            or ensure_china_timezone(record.known_at) > knowledge_cutoff
        ):
            continue
        selected = record
    return selected


def _canonical_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _is_factor_record(value: object) -> bool:
    return (
        isinstance(value, dict)
        and value.get("record_type") == "factor_exposure"
        and value.get("contract") == "wealthquant.factor-exposure-record.v1"
    )
