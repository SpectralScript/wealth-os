from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Protocol

from sqlalchemy.orm import Session

from app.models import PerformanceDaily
from app.risk.budget import DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME

ZERO = Decimal("0")
ONE = Decimal("1")
RATE_QUANT = Decimal("0.00000001")
MODEL_VERSION = "brinson-fachler-carino-linked-v1"


class _CompositionRecord(Protocol):
    id: str
    known_at: datetime
    record_key: dict[str, object]


def build_brinson_attribution(
    db: Session,
    *,
    performance_items: list[PerformanceDaily],
    benchmark_symbol: str | None,
    benchmark_daily_returns: dict[date, Decimal],
) -> dict[str, object]:
    del db, performance_items, benchmark_daily_returns
    if not benchmark_symbol:
        return _empty("not_configured", ["投资政策尚未配置正式绩效基准。"])
    return _empty(
        "insufficient",
        [
            f"{benchmark_symbol} 的指数权重尚未作为目标数据平台正式资产发布；"
            "系统不会回退读取旧通用记录或热表。"
        ],
        benchmark_symbol=benchmark_symbol,
    )


def _composition_as_known(
    records: list[_CompositionRecord],
    *,
    knowledge_cutoff: datetime,
) -> list[_CompositionRecord]:
    latest: dict[str, _CompositionRecord] = {}
    for record in records:
        if record.known_at > knowledge_cutoff:
            continue
        code = str(record.record_key.get("instrument_code", "")).upper()
        if code:
            latest[code] = record
    return sorted(latest.values(), key=lambda item: item.id)


def _portfolio_industries(
    performance: PerformanceDaily,
) -> tuple[dict[str, dict[str, Decimal]], Decimal]:
    rows = performance.attribution.get("by_instrument")
    if not isinstance(rows, list):
        return {}, ZERO
    grouped: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"value": ZERO, "pnl": ZERO}
    )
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
    output = {
        industry: {
            "weight": values["value"] / performance.beginning_equity,
            "return": values["pnl"] / values["value"],
        }
        for industry, values in grouped.items()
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
            industry, {"weight": ZERO, "return": ZERO}
        )
        benchmark = benchmark_by_industry.get(
            industry, {"weight": ZERO, "return": ZERO}
        )
        wp, wb = portfolio["weight"], benchmark["weight"]
        rp, rb = portfolio["return"], benchmark["return"]
        industries[industry] = {
            "allocation": (wp - wb) * (rb - benchmark_return),
            "selection": wb * (rp - rb),
            "interaction": (wp - wb) * (rp - rb),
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
            (value["allocation"] for value in industries.values()), ZERO
        ),
        "selection_effect": sum(
            (value["selection"] for value in industries.values()), ZERO
        ),
        "interaction_effect": sum(
            (value["interaction"] for value in industries.values()), ZERO
        ),
        "residual_effect": active_return - modeled,
        "portfolio_weight_coverage": ONE,
        "benchmark_weight_coverage": ONE,
        "industries": industries,
    }


def _carino_link_active(rows: list[dict[str, object]]) -> dict[str, object]:
    portfolio_wealth = ONE
    benchmark_wealth = ONE
    for row in rows:
        portfolio_wealth *= ONE + Decimal(str(row["portfolio_return"]))
        benchmark_wealth *= ONE + Decimal(str(row["benchmark_return"]))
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
