from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import CHINA_TZ, ensure_china_timezone
from app.models import (
    AdjustmentFactorRecord,
    DailyBarRecord,
    DataItemRecord,
    DataProviderRecord,
    Instrument,
    InstrumentClassification,
    InstrumentIdentifier,
    Market,
    PerformanceDaily,
)
from app.risk.budget import DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME
from app.services.price_adjustments import adjust_price

ZERO = Decimal("0")
ONE = Decimal("1")
RATE_QUANT = Decimal("0.00000001")
MODEL_VERSION = "brinson-fachler-carino-linked-v1"
BENCHMARK_DATA_ITEM = "cn_index_weights"
BENCHMARK_PROVIDER = "tushare"
MAX_COMPOSITION_STALENESS_DAYS = 45


def build_brinson_attribution(
    db: Session,
    *,
    performance_items: list[PerformanceDaily],
    benchmark_symbol: str | None,
    benchmark_daily_returns: dict[date, Decimal],
) -> dict[str, object]:
    if not performance_items:
        return _empty("empty", ["所选区间没有已对账绩效。"])
    if not benchmark_symbol:
        return _empty("not_configured", ["投资政策尚未配置正式绩效基准。"])

    end_cutoff = datetime.combine(
        performance_items[-1].performance_date,
        time.max,
        tzinfo=CHINA_TZ,
    )
    weight_records = [
        record
        for record in db.scalars(
            select(DataItemRecord)
            .where(
                DataItemRecord.data_item_code == BENCHMARK_DATA_ITEM,
                DataItemRecord.provider_code == BENCHMARK_PROVIDER,
                DataItemRecord.known_at <= end_cutoff,
            )
            .order_by(
                DataItemRecord.known_at.asc(),
                DataItemRecord.ingested_at.asc(),
                DataItemRecord.id.asc(),
            )
        )
        if str(record.record_key.get("index_code", "")).upper() == benchmark_symbol.upper()
    ]
    compositions = _composition_records(weight_records)
    if not compositions:
        return _empty(
            "insufficient",
            [f"{benchmark_symbol} 缺少正式指数成分权重，请同步指数成分权重数据项。"],
            benchmark_symbol=benchmark_symbol,
        )

    codes = sorted(
        {
            str(record.record_key["instrument_code"]).upper()
            for records in compositions.values()
            for record in records
            if record.record_key.get("instrument_code")
        }
    )
    instruments_by_code = _resolve_instruments(
        db,
        codes=codes,
        as_of=performance_items[-1].performance_date,
        known_at=end_cutoff,
    )
    instrument_ids = sorted({instrument.id for instrument in instruments_by_code.values()})
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == BENCHMARK_PROVIDER)
    )
    if provider is None:
        return _empty(
            "insufficient",
            ["缺少 TuShare 正式 provider，无法读取同源成分证券收益。"],
            benchmark_symbol=benchmark_symbol,
        )

    earliest = performance_items[0].performance_date - timedelta(days=20)
    bars = list(
        db.scalars(
            select(DailyBarRecord)
            .where(
                DailyBarRecord.provider_id == provider.id,
                DailyBarRecord.instrument_id.in_(instrument_ids),
                DailyBarRecord.trade_date >= earliest,
                DailyBarRecord.trade_date <= performance_items[-1].performance_date,
                DailyBarRecord.created_at <= end_cutoff,
            )
            .order_by(
                DailyBarRecord.instrument_id,
                DailyBarRecord.trade_date,
                DailyBarRecord.created_at,
                DailyBarRecord.id,
            )
        )
    )
    factors = list(
        db.scalars(
            select(AdjustmentFactorRecord)
            .where(
                AdjustmentFactorRecord.provider_id == provider.id,
                AdjustmentFactorRecord.instrument_id.in_(instrument_ids),
                AdjustmentFactorRecord.trade_date >= earliest,
                AdjustmentFactorRecord.trade_date <= performance_items[-1].performance_date,
                AdjustmentFactorRecord.known_at <= end_cutoff,
            )
            .order_by(
                AdjustmentFactorRecord.instrument_id,
                AdjustmentFactorRecord.trade_date,
                AdjustmentFactorRecord.known_at,
                AdjustmentFactorRecord.ingested_at,
                AdjustmentFactorRecord.id,
            )
        )
    )
    classifications = list(
        db.scalars(
            select(InstrumentClassification)
            .where(
                InstrumentClassification.instrument_id.in_(instrument_ids),
                InstrumentClassification.scheme == DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME,
                InstrumentClassification.level == 1,
                InstrumentClassification.valid_from <= performance_items[-1].performance_date,
                (
                    InstrumentClassification.valid_to.is_(None)
                    | (InstrumentClassification.valid_to >= performance_items[0].performance_date)
                ),
                InstrumentClassification.known_at <= end_cutoff,
            )
            .order_by(
                InstrumentClassification.instrument_id,
                InstrumentClassification.known_at,
                InstrumentClassification.ingested_at,
                InstrumentClassification.id,
            )
        )
    )
    bars_by_instrument: dict[str, list[DailyBarRecord]] = defaultdict(list)
    for bar in bars:
        if bar.instrument_id:
            bars_by_instrument[bar.instrument_id].append(bar)
    factors_by_instrument: dict[str, list[AdjustmentFactorRecord]] = defaultdict(list)
    for factor in factors:
        if factor.instrument_id:
            factors_by_instrument[factor.instrument_id].append(factor)
    classifications_by_instrument: dict[str, list[InstrumentClassification]] = defaultdict(list)
    for classification in classifications:
        classifications_by_instrument[classification.instrument_id].append(classification)

    daily_rows: list[dict[str, object]] = []
    findings: list[str] = []
    composition_ids: set[str] = set()
    bar_ids: set[str] = set()
    factor_ids: set[str] = set()
    classification_ids: set[str] = set()
    for performance in performance_items:
        fallback_benchmark_return = benchmark_daily_returns.get(performance.performance_date)
        composition_date = max(
            (candidate for candidate in compositions if candidate <= performance.performance_date),
            default=None,
        )
        if (
            composition_date is None
            or (performance.performance_date - composition_date).days
            > MAX_COMPOSITION_STALENESS_DAYS
        ):
            daily_rows.append(
                _uncovered_day(
                    performance,
                    benchmark_return=fallback_benchmark_return,
                    composition_date=composition_date,
                )
            )
            continue
        cutoff = datetime.combine(
            performance.performance_date,
            time.max,
            tzinfo=CHINA_TZ,
        )
        composition = _composition_as_known(
            compositions[composition_date],
            knowledge_cutoff=cutoff,
        )
        if not composition:
            daily_rows.append(
                _uncovered_day(
                    performance,
                    benchmark_return=fallback_benchmark_return,
                    composition_date=composition_date,
                )
            )
            continue
        raw_weights = [_decimal(record.values.get("weight")) for record in composition]
        if any(weight is None or weight < ZERO for weight in raw_weights):
            daily_rows.append(
                _uncovered_day(
                    performance,
                    benchmark_return=fallback_benchmark_return,
                    composition_date=composition_date,
                )
            )
            continue
        weight_total = sum(
            (weight for weight in raw_weights if weight is not None),
            ZERO,
        )
        if not (
            Decimal("0.95") <= weight_total <= Decimal("1.05")
            or Decimal("95") <= weight_total <= Decimal("105")
        ):
            daily_rows.append(
                _uncovered_day(
                    performance,
                    benchmark_return=fallback_benchmark_return,
                    composition_date=composition_date,
                )
            )
            continue

        benchmark_by_industry: dict[str, dict[str, Decimal]] = defaultdict(
            lambda: {"weight": ZERO, "return_contribution": ZERO}
        )
        benchmark_covered_weight = ZERO
        for record, raw_weight in zip(composition, raw_weights, strict=True):
            assert raw_weight is not None
            normalized_weight = raw_weight / weight_total
            code = str(record.record_key.get("instrument_code", "")).upper()
            instrument = instruments_by_code.get(code)
            if instrument is None:
                continue
            return_evidence = _adjusted_return(
                bars_by_instrument[instrument.id],
                factors_by_instrument[instrument.id],
                performance_date=performance.performance_date,
                knowledge_cutoff=cutoff,
            )
            selected_classification = _classification_as_of(
                classifications_by_instrument[instrument.id],
                as_of=performance.performance_date,
                knowledge_cutoff=cutoff,
            )
            if return_evidence is None or selected_classification is None:
                continue
            asset_return, used_bar_ids, used_factor_ids = return_evidence
            industry = selected_classification.name
            benchmark_by_industry[industry]["weight"] += normalized_weight
            benchmark_by_industry[industry]["return_contribution"] += (
                normalized_weight * asset_return
            )
            benchmark_covered_weight += normalized_weight
            composition_ids.add(record.id)
            bar_ids.update(used_bar_ids)
            factor_ids.update(used_factor_ids)
            classification_ids.add(selected_classification.id)

        portfolio_by_industry, portfolio_coverage = _portfolio_industries(performance)
        if benchmark_covered_weight < Decimal("0.995") or portfolio_coverage < Decimal("0.995"):
            daily_rows.append(
                _uncovered_day(
                    performance,
                    benchmark_return=fallback_benchmark_return,
                    composition_date=composition_date,
                    portfolio_coverage=portfolio_coverage,
                    benchmark_coverage=benchmark_covered_weight,
                )
            )
            continue

        for values in benchmark_by_industry.values():
            if values["weight"] > ZERO:
                values["return"] = values["return_contribution"] / values["weight"]
        benchmark_return = sum(
            (values["return_contribution"] for values in benchmark_by_industry.values()),
            ZERO,
        )
        daily_rows.append(
            _covered_day(
                performance,
                portfolio_by_industry=portfolio_by_industry,
                benchmark_by_industry=benchmark_by_industry,
                benchmark_return=benchmark_return,
                composition_date=composition_date,
            )
        )

    linkable = [row for row in daily_rows if row["benchmark_return"] is not None]
    if not linkable:
        return _empty(
            "insufficient",
            ["区间没有可与基准同日对齐的 Brinson 观测。"],
            benchmark_symbol=benchmark_symbol,
        )
    try:
        linked = _carino_link_active(linkable)
    except ValueError:
        return _empty(
            "insufficient",
            ["区间收益包含不满足 Carino 链接定义域的观测，无法生成正式归因。"],
            benchmark_symbol=benchmark_symbol,
        )
    covered_count = sum(row["status"] == "covered" for row in linkable)
    if covered_count < len(performance_items):
        findings.append(
            f"{len(performance_items) - covered_count} 个绩效日缺少完整指数权重、"
            "复权收益或正式行业分类，归入未解释主动收益。"
        )
    industries = _industry_contributions(linked["industries"])
    total_active = _quantize(Decimal(str(linked["active_return"])))
    allocation = _quantize(Decimal(str(linked["allocation"])))
    selection = _quantize(Decimal(str(linked["selection"])))
    interaction = _quantize(Decimal(str(linked["interaction"])))
    residual = total_active - allocation - selection - interaction
    return {
        "status": (
            "ready"
            if covered_count == len(performance_items) and len(linkable) == len(performance_items)
            else "partial"
        ),
        "findings": findings,
        "model_version": MODEL_VERSION,
        "methodology": (
            "Brinson-Fachler 日度行业配置、选择和交互效应，"
            "以 Carino 主动收益链接严格对账区间主动收益。"
        ),
        "classification_scheme": DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME,
        "benchmark_symbol": benchmark_symbol,
        "observation_count": len(performance_items),
        "covered_observation_count": covered_count,
        "coverage_ratio": _quantize(Decimal(covered_count) / Decimal(len(performance_items))),
        "portfolio_return": _quantize(Decimal(str(linked["portfolio_return"]))),
        "benchmark_return": _quantize(Decimal(str(linked["benchmark_return"]))),
        "active_return": total_active,
        "allocation_effect": allocation,
        "selection_effect": selection,
        "interaction_effect": interaction,
        "residual_effect": residual,
        "reconciliation_difference": ZERO,
        "industry_contributions": industries,
        "daily_points": daily_rows,
        "data_lineage": {
            "composition_record_ids": sorted(composition_ids),
            "daily_bar_ids": sorted(bar_ids),
            "adjustment_factor_ids": sorted(factor_ids),
            "classification_record_ids": sorted(classification_ids),
            "weight_provider": BENCHMARK_PROVIDER,
        },
    }


def _composition_records(
    records: list[DataItemRecord],
) -> dict[date, list[DataItemRecord]]:
    output: dict[date, list[DataItemRecord]] = defaultdict(list)
    for record in records:
        try:
            trade_date = date.fromisoformat(str(record.record_key["trade_date"]))
            str(record.record_key["instrument_code"])
        except (KeyError, ValueError):
            continue
        output[trade_date].append(record)
    return {
        key: sorted(
            value,
            key=lambda item: (item.known_at, item.ingested_at, item.id),
        )
        for key, value in output.items()
    }


def _composition_as_known(
    records: list[DataItemRecord],
    *,
    knowledge_cutoff: datetime,
) -> list[DataItemRecord]:
    latest: dict[str, DataItemRecord] = {}
    for record in records:
        if ensure_china_timezone(record.known_at) > knowledge_cutoff:
            continue
        code = str(record.record_key.get("instrument_code", "")).upper()
        if code:
            latest[code] = record
    return sorted(latest.values(), key=lambda item: item.id)


def _resolve_instruments(
    db: Session,
    *,
    codes: list[str],
    as_of: date,
    known_at: datetime,
) -> dict[str, Instrument]:
    output: dict[str, Instrument] = {}
    instruments = list(
        db.scalars(
            select(Instrument)
            .join(Market, Market.id == Instrument.market_id)
            .where(
                Market.code.in_(["CN", "CN_A"]),
                Instrument.symbol.in_(codes),
            )
        )
    )
    output.update({instrument.symbol.upper(): instrument for instrument in instruments})
    identifiers = list(
        db.scalars(
            select(InstrumentIdentifier)
            .where(
                InstrumentIdentifier.identifier_type == "ticker",
                InstrumentIdentifier.value.in_(codes),
                InstrumentIdentifier.valid_from <= as_of,
                (
                    InstrumentIdentifier.valid_to.is_(None)
                    | (InstrumentIdentifier.valid_to >= as_of)
                ),
                InstrumentIdentifier.known_at <= known_at,
            )
            .order_by(
                InstrumentIdentifier.value,
                InstrumentIdentifier.known_at,
                InstrumentIdentifier.ingested_at,
                InstrumentIdentifier.id,
            )
        )
    )
    instrument_ids = {identifier.instrument_id for identifier in identifiers}
    by_id = {
        instrument.id: instrument
        for instrument in db.scalars(select(Instrument).where(Instrument.id.in_(instrument_ids)))
    }
    for identifier in identifiers:
        instrument = by_id.get(identifier.instrument_id)
        if instrument is not None:
            output[identifier.value.upper()] = instrument
    return output


def _adjusted_return(
    bars: list[DailyBarRecord],
    factors: list[AdjustmentFactorRecord],
    *,
    performance_date: date,
    knowledge_cutoff: datetime,
) -> tuple[Decimal, list[str], list[str]] | None:
    eligible_bars = [
        bar
        for bar in bars
        if bar.trade_date <= performance_date
        and ensure_china_timezone(bar.created_at) <= knowledge_cutoff
    ]
    latest_bars: dict[date, DailyBarRecord] = {}
    for bar in eligible_bars:
        latest_bars[bar.trade_date] = bar
    current = latest_bars.get(performance_date)
    previous_date = max(
        (bar_date for bar_date in latest_bars if bar_date < performance_date),
        default=None,
    )
    if current is None or previous_date is None:
        return None
    previous = latest_bars[previous_date]
    latest_factors: dict[date, AdjustmentFactorRecord] = {}
    for factor in factors:
        if (
            factor.trade_date in {previous_date, performance_date}
            and ensure_china_timezone(factor.known_at) <= knowledge_cutoff
            and factor.adj_factor > ZERO
        ):
            latest_factors[factor.trade_date] = factor
    current_factor = latest_factors.get(performance_date)
    previous_factor = latest_factors.get(previous_date)
    if current_factor is None or previous_factor is None:
        return None
    current_price = adjust_price(
        current.close,
        factor=current_factor.adj_factor,
        mode="hfq",
    )
    previous_price = adjust_price(
        previous.close,
        factor=previous_factor.adj_factor,
        mode="hfq",
    )
    if previous_price <= ZERO:
        return None
    return (
        current_price / previous_price - ONE,
        [previous.id, current.id],
        [previous_factor.id, current_factor.id],
    )


def _classification_as_of(
    records: list[InstrumentClassification],
    *,
    as_of: date,
    knowledge_cutoff: datetime,
) -> InstrumentClassification | None:
    eligible = [
        record
        for record in records
        if record.valid_from <= as_of
        and (record.valid_to is None or record.valid_to >= as_of)
        and ensure_china_timezone(record.known_at) <= knowledge_cutoff
    ]
    return eligible[-1] if eligible else None


def _portfolio_industries(
    performance: PerformanceDaily,
) -> tuple[dict[str, dict[str, Decimal]], Decimal]:
    rows = performance.attribution.get("by_instrument")
    if not isinstance(rows, list):
        return {}, ZERO
    grouped: dict[str, dict[str, Decimal]] = defaultdict(lambda: {"value": ZERO, "pnl": ZERO})
    total_risk_value = ZERO
    covered_value = ZERO
    total_instrument_pnl = ZERO
    for row in rows:
        if not isinstance(row, dict):
            continue
        beginning_value = _decimal(row.get("beginning_market_value"))
        pnl = _decimal(row.get("net_pnl"))
        if beginning_value is None or pnl is None:
            continue
        total_instrument_pnl += pnl
        if beginning_value <= ZERO:
            continue
        total_risk_value += beginning_value
        if row.get(
            "industry_classification_scheme"
        ) != DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME or not row.get(
            "industry_classification_record_id"
        ):
            continue
        industry = str(row.get("industry") or "").strip()
        if not industry or industry == "未分类":
            continue
        grouped[industry]["value"] += beginning_value
        grouped[industry]["pnl"] += pnl
        covered_value += beginning_value
    if performance.beginning_equity <= ZERO:
        return {}, ZERO
    output: dict[str, dict[str, Decimal]] = {}
    for industry, values in grouped.items():
        output[industry] = {
            "weight": values["value"] / performance.beginning_equity,
            "return": values["pnl"] / values["value"],
        }
    cash_value = performance.beginning_equity - total_risk_value
    residual_pnl = (
        performance.ending_equity
        - performance.beginning_equity
        - performance.cash_flow
        - total_instrument_pnl
    )
    if cash_value > ZERO:
        output["现金"] = {
            "weight": cash_value / performance.beginning_equity,
            "return": residual_pnl / cash_value,
        }
    coverage = covered_value / total_risk_value if total_risk_value > ZERO else ONE
    return output, min(coverage, ONE)


def _covered_day(
    performance: PerformanceDaily,
    *,
    portfolio_by_industry: dict[str, dict[str, Decimal]],
    benchmark_by_industry: dict[str, dict[str, Decimal]],
    benchmark_return: Decimal,
    composition_date: date,
) -> dict[str, object]:
    industries: dict[str, dict[str, Decimal]] = {}
    for industry in sorted(set(portfolio_by_industry) | set(benchmark_by_industry)):
        portfolio = portfolio_by_industry.get(
            industry,
            {"weight": ZERO, "return": ZERO},
        )
        benchmark = benchmark_by_industry.get(
            industry,
            {"weight": ZERO, "return": ZERO},
        )
        wp = portfolio["weight"]
        wb = benchmark["weight"]
        rp = portfolio["return"]
        rb = benchmark["return"]
        allocation = (wp - wb) * (rb - benchmark_return)
        selection = wb * (rp - rb)
        interaction = (wp - wb) * (rp - rb)
        industries[industry] = {
            "allocation": allocation,
            "selection": selection,
            "interaction": interaction,
        }
    active_return = performance.return_rate - benchmark_return
    modeled = sum(
        (
            value["allocation"] + value["selection"] + value["interaction"]
            for value in industries.values()
        ),
        ZERO,
    )
    return {
        "performance_date": performance.performance_date,
        "status": "covered",
        "composition_date": composition_date,
        "portfolio_return": performance.return_rate,
        "benchmark_return": benchmark_return,
        "active_return": active_return,
        "allocation_effect": sum(
            (value["allocation"] for value in industries.values()),
            ZERO,
        ),
        "selection_effect": sum(
            (value["selection"] for value in industries.values()),
            ZERO,
        ),
        "interaction_effect": sum(
            (value["interaction"] for value in industries.values()),
            ZERO,
        ),
        "residual_effect": active_return - modeled,
        "portfolio_weight_coverage": ONE,
        "benchmark_weight_coverage": ONE,
        "industries": industries,
    }


def _uncovered_day(
    performance: PerformanceDaily,
    *,
    benchmark_return: Decimal | None,
    composition_date: date | None,
    portfolio_coverage: Decimal = ZERO,
    benchmark_coverage: Decimal = ZERO,
) -> dict[str, object]:
    active_return = (
        performance.return_rate - benchmark_return if benchmark_return is not None else None
    )
    return {
        "performance_date": performance.performance_date,
        "status": "uncovered",
        "composition_date": composition_date,
        "portfolio_return": performance.return_rate,
        "benchmark_return": benchmark_return,
        "active_return": active_return,
        "allocation_effect": ZERO,
        "selection_effect": ZERO,
        "interaction_effect": ZERO,
        "residual_effect": active_return or ZERO,
        "portfolio_weight_coverage": portfolio_coverage,
        "benchmark_weight_coverage": benchmark_coverage,
        "industries": {},
    }


def _carino_link_active(rows: list[dict[str, object]]) -> dict[str, object]:
    portfolio_wealth = ONE
    benchmark_wealth = ONE
    for row in rows:
        portfolio_return = Decimal(str(row["portfolio_return"]))
        benchmark_return = Decimal(str(row["benchmark_return"]))
        portfolio_wealth *= ONE + portfolio_return
        benchmark_wealth *= ONE + benchmark_return
    portfolio_return = portfolio_wealth - ONE
    benchmark_return = benchmark_wealth - ONE
    active_return = portfolio_return - benchmark_return
    period_scale = _active_scale(portfolio_return, benchmark_return)
    totals = {
        "allocation": ZERO,
        "selection": ZERO,
        "interaction": ZERO,
        "residual": ZERO,
    }
    industries: dict[str, dict[str, Decimal | int]] = defaultdict(
        lambda: {
            "allocation": ZERO,
            "selection": ZERO,
            "interaction": ZERO,
            "observation_count": 0,
        }
    )
    for row in rows:
        rp = Decimal(str(row["portfolio_return"]))
        rb = Decimal(str(row["benchmark_return"]))
        weight = _active_scale(rp, rb) / period_scale
        for key in totals:
            totals[key] += Decimal(str(row[f"{key}_effect"])) * weight
        raw_industries = row["industries"]
        assert isinstance(raw_industries, dict)
        for industry, raw in raw_industries.items():
            assert isinstance(raw, dict)
            values = industries[str(industry)]
            for key in ("allocation", "selection", "interaction"):
                values[key] = Decimal(str(values[key])) + Decimal(str(raw[key])) * weight
            values["observation_count"] = int(values["observation_count"]) + 1
    return {
        "portfolio_return": portfolio_return,
        "benchmark_return": benchmark_return,
        "active_return": active_return,
        **totals,
        "industries": industries,
    }


def _active_scale(portfolio_return: Decimal, benchmark_return: Decimal) -> Decimal:
    if portfolio_return == benchmark_return:
        return ONE / (ONE + portfolio_return)
    try:
        return ((ONE + portfolio_return).ln() - (ONE + benchmark_return).ln()) / (
            portfolio_return - benchmark_return
        )
    except (InvalidOperation, ValueError, ZeroDivisionError) as exc:
        raise ValueError("收益序列无法执行 Carino 主动收益链接。") from exc


def _industry_contributions(
    values: object,
) -> list[dict[str, object]]:
    assert isinstance(values, dict)
    output: list[dict[str, object]] = []
    for industry, raw in values.items():
        assert isinstance(raw, dict)
        allocation = _quantize(Decimal(str(raw["allocation"])))
        selection = _quantize(Decimal(str(raw["selection"])))
        interaction = _quantize(Decimal(str(raw["interaction"])))
        output.append(
            {
                "industry": str(industry),
                "allocation_effect": allocation,
                "selection_effect": selection,
                "interaction_effect": interaction,
                "total_effect": allocation + selection + interaction,
                "observation_count": int(raw["observation_count"]),
            }
        )
    return sorted(output, key=lambda item: -abs(Decimal(str(item["total_effect"]))))


def _empty(
    status: str,
    findings: list[str],
    *,
    benchmark_symbol: str | None = None,
) -> dict[str, object]:
    return {
        "status": status,
        "findings": findings,
        "model_version": MODEL_VERSION,
        "methodology": (
            "Brinson-Fachler 日度行业配置、选择和交互效应，"
            "以 Carino 主动收益链接严格对账区间主动收益。"
        ),
        "classification_scheme": DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME,
        "benchmark_symbol": benchmark_symbol,
        "observation_count": 0,
        "covered_observation_count": 0,
        "coverage_ratio": ZERO,
        "portfolio_return": None,
        "benchmark_return": None,
        "active_return": None,
        "allocation_effect": None,
        "selection_effect": None,
        "interaction_effect": None,
        "residual_effect": None,
        "reconciliation_difference": None,
        "industry_contributions": [],
        "daily_points": [],
        "data_lineage": {},
    }


def _decimal(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except (ArithmeticError, ValueError):
        return None


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(RATE_QUANT)
