from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    FactorExposureRecord,
    FactorModelRelease,
    PerformanceDaily,
    RiskBudget,
)

FACTOR_PERFORMANCE_ATTRIBUTION_MODEL_VERSION = "carino-linked-factor-attribution-v2"
RETURN_QUANT = Decimal("0.00000001")
ZERO = Decimal("0")
ONE = Decimal("1")
RESEARCH_MODEL_PREFIX = "WQ_RESEARCH_"


def build_factor_performance_attribution(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    performance_items: list[PerformanceDaily],
) -> dict[str, object]:
    if not performance_items:
        return _empty_result(
            status="empty",
            findings=["所选区间没有可用于因子归因的已对账日度绩效。"],
        )

    end = performance_items[-1].performance_date
    budgets = list(
        db.scalars(
            select(RiskBudget)
            .where(
                RiskBudget.user_id == user_id,
                RiskBudget.portfolio_id == portfolio_id,
                RiskBudget.effective_from <= end,
            )
            .order_by(
                RiskBudget.effective_from.asc(),
                RiskBudget.version.asc(),
            )
        )
    )
    budgets_by_date = {
        item.performance_date: _effective_budget(
            budgets,
            performance_date=item.performance_date,
        )
        for item in performance_items
    }
    configured_codes = {
        budget.factor_model_code
        for budget in budgets_by_date.values()
        if budget is not None
        and budget.enforce_factor_limits
        and budget.factor_model_code.startswith(RESEARCH_MODEL_PREFIX)
    }
    if not configured_codes:
        return _empty_result(
            status="not_configured",
            findings=["区间内没有启用已发布研究因子模型的风险预算，暂不生成持有期因子归因。"],
        )

    releases = list(
        db.scalars(
            select(FactorModelRelease).where(
                FactorModelRelease.owner_user_id == user_id,
                FactorModelRelease.status == "published",
                FactorModelRelease.model_code.in_(configured_codes),
            )
        )
    )
    releases_by_code = {release.model_code: release for release in releases}
    findings: list[str] = []
    missing_release_codes = sorted(configured_codes - set(releases_by_code))
    if missing_release_codes:
        findings.append(
            "以下风险预算绑定的研究模型不存在或已不可用：" + "、".join(missing_release_codes) + "。"
        )

    observations_by_release_date: dict[tuple[str, date], dict[str, object]] = {}
    exposure_dates: set[date] = set()
    for release in releases:
        for raw_observation in release.factor_returns:
            observation = _normalize_observation(raw_observation)
            if observation is None:
                continue
            return_date = observation["return_date"]
            exposure_date = observation["exposure_date"]
            assert isinstance(return_date, date)
            assert isinstance(exposure_date, date)
            observations_by_release_date[(release.id, return_date)] = observation
            exposure_dates.add(exposure_date)

    instrument_ids = {
        instrument_id
        for item in performance_items
        for row in _instrument_rows(item)
        if (instrument_id := _string_value(row.get("instrument_id")))
    }
    exposure_records = (
        list(
            db.scalars(
                select(FactorExposureRecord).where(
                    FactorExposureRecord.factor_model_release_id.in_(
                        [release.id for release in releases]
                    ),
                    FactorExposureRecord.instrument_id.in_(instrument_ids),
                    FactorExposureRecord.as_of.in_(exposure_dates),
                )
            )
        )
        if releases and instrument_ids and exposure_dates
        else []
    )
    exposure_index = {
        (
            record.factor_model_release_id,
            record.as_of,
            record.instrument_id,
            record.factor_code,
        ): record
        for record in exposure_records
    }

    factor_names = {
        str(definition.get("code")): str(definition.get("name") or definition.get("code"))
        for release in releases
        for definition in release.factor_definitions
        if definition.get("code")
    }
    release_ids_used: set[str] = set()
    daily_components: list[dict[str, object]] = []
    factor_observation_counts: dict[str, int] = defaultdict(int)
    industry_observation_counts: dict[str, int] = defaultdict(int)
    categorical_control_observation_counts: dict[str, int] = defaultdict(int)
    industry_names: dict[str, str] = {}
    configured_observation_count = 0
    covered_observation_count = 0
    coverage_ratios: list[Decimal] = []

    for item in performance_items:
        budget = budgets_by_date[item.performance_date]
        current_release = (
            releases_by_code.get(budget.factor_model_code)
            if budget is not None
            and budget.enforce_factor_limits
            and budget.factor_model_code.startswith(RESEARCH_MODEL_PREFIX)
            else None
        )
        if budget is not None and budget.enforce_factor_limits:
            configured_observation_count += 1
        observation = (
            observations_by_release_date.get((current_release.id, item.performance_date))
            if current_release is not None
            else None
        )
        daily = _daily_factor_components(
            performance=item,
            release=current_release,
            observation=observation,
            exposure_index=exposure_index,
            factor_names=factor_names,
            industry_names=industry_names,
        )
        daily_components.append(daily)
        if daily["status"] == "covered":
            covered_observation_count += 1
            assert current_release is not None
            release_ids_used.add(current_release.id)
            coverage_ratio = Decimal(str(daily["instrument_coverage_ratio"]))
            coverage_ratios.append(coverage_ratio)
            for factor_code in _object_mapping(daily["factor_contributions"]):
                factor_observation_counts[factor_code] += 1
            for industry_code in _object_mapping(daily["industry_contributions"]):
                industry_observation_counts[industry_code] += 1
            for control_key in _object_mapping(daily["categorical_control_contributions"]):
                categorical_control_observation_counts[control_key] += 1

    if covered_observation_count == 0:
        findings.append("区间内没有同时匹配日度绩效、发布版因子收益和期初持仓载荷的交易日。")
        return {
            **_empty_result(status="insufficient", findings=findings),
            "observation_count": len(performance_items),
            "configured_observation_count": configured_observation_count,
            "uncovered_observation_count": len(performance_items),
            "model_releases": _release_summaries(releases, set()),
        }

    if covered_observation_count < configured_observation_count:
        findings.append(
            f"{configured_observation_count - covered_observation_count} 个已配置交易日"
            "缺少匹配的发布版因子收益或完整期初载荷，已归入未解释收益。"
        )
    unconfigured_observation_count = len(performance_items) - configured_observation_count
    if unconfigured_observation_count:
        findings.append(
            f"{unconfigured_observation_count} 个交易日尚未启用研究因子风险预算，"
            "该部分收益仅进入未解释项。"
        )
    partial_instrument_days = sum(1 for ratio in coverage_ratios if ratio < ONE)
    if partial_instrument_days:
        findings.append(
            f"{partial_instrument_days} 个交易日的期初风险资产未被模型完整覆盖；"
            "未覆盖部分已归入未解释收益。"
        )

    try:
        linked = _carino_link(daily_components)
    except ValueError as exc:
        findings.append(str(exc))
        return {
            **_empty_result(status="insufficient", findings=findings),
            "observation_count": len(performance_items),
            "configured_observation_count": configured_observation_count,
            "covered_observation_count": covered_observation_count,
            "uncovered_observation_count": (len(performance_items) - covered_observation_count),
            "coverage_ratio": _quantize(
                Decimal(covered_observation_count) / Decimal(len(performance_items))
            ),
            "model_releases": _release_summaries(
                releases,
                release_ids_used,
            ),
        }
    factor_values = _decimal_mapping(linked["factor_contributions"])
    industry_values = _decimal_mapping(linked["industry_contributions"])
    categorical_control_values = _decimal_mapping(linked["categorical_control_contributions"])
    intercept_value = Decimal(str(linked["intercept_contribution"]))
    total_return = Decimal(str(linked["total_return"]))
    factor_items = _contribution_items(
        factor_values,
        names=factor_names,
        observation_counts=factor_observation_counts,
    )
    industry_items = _contribution_items(
        industry_values,
        names=industry_names,
        observation_counts=industry_observation_counts,
    )
    categorical_control_items = _categorical_control_items(
        categorical_control_values,
        observation_counts=categorical_control_observation_counts,
    )
    quantized_total_return = _quantize(total_return)
    quantized_intercept = _quantize(intercept_value)
    quantized_residual = (
        quantized_total_return
        - sum(
            (
                Decimal(str(item["return_contribution"]))
                for item in [
                    *factor_items,
                    *industry_items,
                    *categorical_control_items,
                ]
            ),
            ZERO,
        )
        - quantized_intercept
    )
    activity_total = sum(
        (
            abs(Decimal(str(item["return_contribution"])))
            for item in [
                *factor_items,
                *industry_items,
                *categorical_control_items,
            ]
        ),
        abs(quantized_intercept) + abs(quantized_residual),
    )
    for contribution_item in [
        *factor_items,
        *industry_items,
        *categorical_control_items,
    ]:
        contribution = Decimal(str(contribution_item["return_contribution"]))
        contribution_item["activity_share"] = (
            _quantize(abs(contribution) / activity_total) if activity_total > ZERO else None
        )

    status = (
        "ready"
        if covered_observation_count == len(performance_items)
        and all(ratio == ONE for ratio in coverage_ratios)
        else "partial"
    )
    return {
        "status": status,
        "findings": findings,
        "model_version": FACTOR_PERFORMANCE_ATTRIBUTION_MODEL_VERSION,
        "attribution_mode": "retrospective_frozen_release",
        "methodology": (
            "使用每日期初实际证券市值权重投影发布版因子、行业、"
            "国家/地区与基本面分类控制收益；"
            "截距独立列示，未覆盖证券、特异收益、交易时点、费用和汇兑影响"
            "保留在未解释项；使用 Carino 几何链接使区间贡献严格对账到 TWR。"
        ),
        "observation_count": len(performance_items),
        "configured_observation_count": configured_observation_count,
        "covered_observation_count": covered_observation_count,
        "uncovered_observation_count": (len(performance_items) - covered_observation_count),
        "coverage_ratio": _quantize(
            Decimal(covered_observation_count) / Decimal(len(performance_items))
        ),
        "average_instrument_coverage_ratio": (
            _quantize(sum(coverage_ratios, ZERO) / Decimal(len(coverage_ratios)))
            if coverage_ratios
            else None
        ),
        "model_releases": _release_summaries(releases, release_ids_used),
        "factor_contributions": factor_items,
        "industry_contributions": industry_items,
        "categorical_control_contributions": categorical_control_items,
        "intercept_contribution": quantized_intercept,
        "residual_contribution": quantized_residual,
        "total_linked_return": quantized_total_return,
        "reconciliation_difference": ZERO,
        "daily_points": linked["daily_points"],
    }


def _daily_factor_components(
    *,
    performance: PerformanceDaily,
    release: FactorModelRelease | None,
    observation: dict[str, object] | None,
    exposure_index: dict[tuple[str | None, date, str, str], FactorExposureRecord],
    factor_names: dict[str, str],
    industry_names: dict[str, str],
) -> dict[str, object]:
    daily_return = performance.return_rate
    base = {
        "performance_date": performance.performance_date,
        "total_return": daily_return,
        "release_id": release.id if release is not None else None,
        "release_model_code": release.model_code if release is not None else None,
    }
    if release is None or observation is None:
        return {
            **base,
            "status": "uncovered",
            "factor_contributions": {},
            "industry_contributions": {},
            "categorical_control_contributions": {},
            "intercept_contribution": ZERO,
            "residual_contribution": daily_return,
            "instrument_coverage_ratio": ZERO,
        }

    factor_returns = _decimal_mapping(observation["factor_returns"])
    control_returns = _nested_decimal_mapping(observation["control_returns"])
    industry_returns = control_returns.get(
        "industry",
        _decimal_mapping(observation["industry_returns"]),
    )
    exposure_date = observation["exposure_date"]
    assert isinstance(exposure_date, date)
    instrument_rows = _instrument_rows(performance)
    beginning_values: dict[str, Decimal] = {}
    for row in instrument_rows:
        instrument_id = _string_value(row.get("instrument_id"))
        local_value = _decimal_value(row.get("beginning_market_value_local"))
        previous_fx_rate = _decimal_value(row.get("previous_fx_rate"))
        if (
            instrument_id is None
            or local_value is None
            or previous_fx_rate is None
            or local_value <= ZERO
            or previous_fx_rate <= ZERO
        ):
            continue
        beginning_values[instrument_id] = (
            beginning_values.get(instrument_id, ZERO) + local_value * previous_fx_rate
        )
    total_risk_value = sum(beginning_values.values(), ZERO)
    if total_risk_value <= ZERO or performance.beginning_equity <= ZERO:
        return {
            **base,
            "status": "uncovered",
            "factor_contributions": {},
            "industry_contributions": {},
            "categorical_control_contributions": {},
            "intercept_contribution": ZERO,
            "residual_contribution": daily_return,
            "instrument_coverage_ratio": ZERO,
        }

    factor_exposures: dict[str, Decimal] = defaultdict(lambda: ZERO)
    control_weights: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    covered_value = ZERO
    factor_codes = sorted(factor_returns)
    required_control_codes = sorted(control_returns)
    if industry_returns and "industry" not in required_control_codes:
        required_control_codes.append("industry")
    for instrument_id, beginning_value in beginning_values.items():
        records = [
            exposure_index.get((release.id, exposure_date, instrument_id, factor_code))
            for factor_code in factor_codes
        ]
        if any(record is None for record in records):
            continue
        present_records = [record for record in records if record is not None]
        control_labels = _record_control_labels(present_records[0])
        if any(control_code not in control_labels for control_code in required_control_codes):
            continue
        portfolio_weight = beginning_value / performance.beginning_equity
        for factor_code, record in zip(
            factor_codes,
            present_records,
            strict=True,
        ):
            factor_exposures[factor_code] += portfolio_weight * record.exposure
            factor_names.setdefault(
                factor_code,
                _string_value(record.data_lineage.get("factor_name")) or factor_code,
            )
        for control_code in required_control_codes:
            control_label = control_labels[control_code]
            control_weights[control_code][control_label] += portfolio_weight
        if "industry" in control_labels:
            industry_code = control_labels["industry"]
            industry_names.setdefault(
                industry_code,
                _string_value(present_records[0].data_lineage.get("industry_name"))
                or industry_code,
            )
        covered_value += beginning_value

    if covered_value <= ZERO:
        return {
            **base,
            "status": "uncovered",
            "factor_contributions": {},
            "industry_contributions": {},
            "categorical_control_contributions": {},
            "intercept_contribution": ZERO,
            "residual_contribution": daily_return,
            "instrument_coverage_ratio": ZERO,
        }

    factor_contributions = {
        factor_code: factor_exposures[factor_code] * factor_return
        for factor_code, factor_return in factor_returns.items()
    }
    industry_contributions = {
        industry_code: control_weights["industry"][industry_code] * industry_return
        for industry_code, industry_return in industry_returns.items()
        if industry_code in control_weights.get("industry", {})
    }
    categorical_control_contributions = {
        f"{control_code}:{category}": control_weights[control_code][category] * control_return
        for control_code, category_returns in control_returns.items()
        if control_code != "industry"
        for category, control_return in category_returns.items()
        if category in control_weights.get(control_code, {})
    }
    covered_portfolio_weight = covered_value / performance.beginning_equity
    intercept_contribution = Decimal(str(observation["intercept"])) * covered_portfolio_weight
    modeled_return = (
        sum(factor_contributions.values(), ZERO)
        + sum(industry_contributions.values(), ZERO)
        + sum(categorical_control_contributions.values(), ZERO)
        + intercept_contribution
    )
    return {
        **base,
        "status": "covered",
        "factor_contributions": factor_contributions,
        "industry_contributions": industry_contributions,
        "categorical_control_contributions": (categorical_control_contributions),
        "intercept_contribution": intercept_contribution,
        "residual_contribution": daily_return - modeled_return,
        "instrument_coverage_ratio": min(covered_value / total_risk_value, ONE),
    }


def _carino_link(
    daily_components: list[dict[str, object]],
) -> dict[str, object]:
    wealth = ONE
    for item in daily_components:
        daily_return = Decimal(str(item["total_return"]))
        if daily_return <= -ONE:
            raise ValueError("日收益不大于 -100%，不能执行 Carino 几何链接。")
        wealth *= ONE + daily_return
    total_return = wealth - ONE
    period_scale = _carino_scale(total_return)
    factor_values: dict[str, Decimal] = defaultdict(lambda: ZERO)
    industry_values: dict[str, Decimal] = defaultdict(lambda: ZERO)
    categorical_control_values: dict[str, Decimal] = defaultdict(lambda: ZERO)
    intercept_value = ZERO
    residual_value = ZERO
    daily_points: list[dict[str, object]] = []
    for item in daily_components:
        daily_return = Decimal(str(item["total_return"]))
        link_weight = _carino_scale(daily_return) / period_scale
        raw_factor = _decimal_mapping(item["factor_contributions"])
        raw_industry = _decimal_mapping(item["industry_contributions"])
        raw_categorical_controls = _decimal_mapping(item["categorical_control_contributions"])
        raw_intercept = Decimal(str(item["intercept_contribution"]))
        raw_residual = Decimal(str(item["residual_contribution"]))
        for code, value in raw_factor.items():
            factor_values[code] += value * link_weight
        for code, value in raw_industry.items():
            industry_values[code] += value * link_weight
        for code, value in raw_categorical_controls.items():
            categorical_control_values[code] += value * link_weight
        intercept_value += raw_intercept * link_weight
        residual_value += raw_residual * link_weight
        quantized_total = _quantize(daily_return)
        quantized_factor = _quantize(sum(raw_factor.values(), ZERO))
        quantized_industry = _quantize(sum(raw_industry.values(), ZERO))
        quantized_categorical_controls = _quantize(sum(raw_categorical_controls.values(), ZERO))
        quantized_intercept = _quantize(raw_intercept)
        quantized_residual = (
            quantized_total
            - quantized_factor
            - quantized_industry
            - quantized_categorical_controls
            - quantized_intercept
        )
        daily_points.append(
            {
                "performance_date": item["performance_date"],
                "status": item["status"],
                "release_id": item["release_id"],
                "release_model_code": item["release_model_code"],
                "total_return": quantized_total,
                "factor_return_contribution": quantized_factor,
                "industry_return_contribution": quantized_industry,
                "categorical_control_return_contribution": (quantized_categorical_controls),
                "intercept_return_contribution": quantized_intercept,
                "residual_return_contribution": quantized_residual,
                "instrument_coverage_ratio": _quantize(
                    Decimal(str(item["instrument_coverage_ratio"]))
                ),
            }
        )
    return {
        "total_return": total_return,
        "factor_contributions": factor_values,
        "industry_contributions": industry_values,
        "categorical_control_contributions": categorical_control_values,
        "intercept_contribution": intercept_value,
        "residual_contribution": residual_value,
        "daily_points": daily_points,
    }


def _carino_scale(return_rate: Decimal) -> Decimal:
    if return_rate == ZERO:
        return ONE
    try:
        return (ONE + return_rate).ln() / return_rate
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("收益序列无法执行 Carino 几何链接。") from exc


def _contribution_items(
    values: dict[str, Decimal],
    *,
    names: dict[str, str],
    observation_counts: dict[str, int],
) -> list[dict[str, object]]:
    items: list[dict[str, object]] = [
        {
            "code": code,
            "name": names.get(code, code),
            "return_contribution": _quantize(value),
            "activity_share": None,
            "observation_count": observation_counts.get(code, 0),
        }
        for code, value in values.items()
    ]
    items.sort(
        key=lambda item: (
            -abs(Decimal(str(item["return_contribution"]))),
            str(item["code"]),
        )
    )
    return items


def _categorical_control_items(
    values: dict[str, Decimal],
    *,
    observation_counts: dict[str, int],
) -> list[dict[str, object]]:
    control_names = {
        "country": "国家/地区",
        "fundamental_profitability": "盈利能力",
        "fundamental_leverage": "杠杆",
    }
    items: list[dict[str, object]] = []
    for key, value in values.items():
        control_code, separator, category_code = key.partition(":")
        if not separator:
            control_code = "unknown"
            category_code = key
        control_name = control_names.get(control_code, control_code)
        items.append(
            {
                "code": key,
                "name": f"{control_name} · {category_code}",
                "control_code": control_code,
                "control_name": control_name,
                "category_code": category_code,
                "category_name": category_code,
                "return_contribution": _quantize(value),
                "activity_share": None,
                "observation_count": observation_counts.get(key, 0),
            }
        )
    items.sort(
        key=lambda item: (
            -abs(Decimal(str(item["return_contribution"]))),
            str(item["code"]),
        )
    )
    return items


def _normalize_observation(
    raw: object,
) -> dict[str, object] | None:
    if not isinstance(raw, dict):
        return None
    try:
        exposure_date = date.fromisoformat(str(raw["exposure_date"]))
        return_date = date.fromisoformat(str(raw["return_date"]))
        factor_returns = _decimal_mapping(raw["factor_returns"])
        industry_returns = _decimal_mapping(raw.get("industry_returns"))
        control_returns = _nested_decimal_mapping(raw.get("control_returns"))
        intercept = Decimal(str(raw["intercept"]))
    except (
        ArithmeticError,
        KeyError,
        TypeError,
        ValueError,
    ):
        return None
    if not factor_returns:
        return None
    return {
        "exposure_date": exposure_date,
        "return_date": return_date,
        "factor_returns": factor_returns,
        "industry_returns": industry_returns,
        "control_returns": control_returns,
        "intercept": intercept,
    }


def _effective_budget(
    budgets: list[RiskBudget],
    *,
    performance_date: date,
) -> RiskBudget | None:
    candidates = [budget for budget in budgets if budget.effective_from <= performance_date]
    return (
        max(candidates, key=lambda item: (item.effective_from, item.version))
        if candidates
        else None
    )


def _instrument_rows(performance: PerformanceDaily) -> list[dict[str, Any]]:
    rows = performance.attribution.get("by_instrument")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _object_mapping(value: object) -> dict[str, object]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): item for key, item in value.items()}


def _decimal_mapping(value: object) -> dict[str, Decimal]:
    return {key: Decimal(str(item)) for key, item in _object_mapping(value).items()}


def _nested_decimal_mapping(
    value: object,
) -> dict[str, dict[str, Decimal]]:
    return {
        control_code: _decimal_mapping(category_returns)
        for control_code, category_returns in _object_mapping(value).items()
        if isinstance(category_returns, Mapping)
    }


def _record_control_labels(
    record: FactorExposureRecord,
) -> dict[str, str]:
    labels: dict[str, str] = {}
    industry_code = _string_value(record.data_lineage.get("industry_code"))
    if industry_code is not None:
        labels["industry"] = industry_code
    raw_controls = record.data_lineage.get("categorical_controls")
    if isinstance(raw_controls, Mapping):
        for raw_code, raw_control in raw_controls.items():
            if not isinstance(raw_control, Mapping):
                continue
            label = _string_value(raw_control.get("label"))
            if raw_control.get("status") in {"ready", "external_review"} and label is not None:
                labels[str(raw_code)] = label
    return labels


def _release_summaries(
    releases: list[FactorModelRelease],
    used_release_ids: set[str],
) -> list[dict[str, object]]:
    return [
        {
            "id": release.id,
            "model_code": release.model_code,
            "name": release.name,
            "version": release.version,
            "known_at": release.known_at,
            "source_hash": release.source_hash,
            "factor_return_model_version": release.factor_return_model_version,
            "industry_control_status": release.industry_control_status,
            "categorical_control_statuses": (release.categorical_control_statuses),
            "used": release.id in used_release_ids,
        }
        for release in sorted(
            releases,
            key=lambda item: (item.as_of, item.published_at, item.id),
        )
    ]


def _empty_result(
    *,
    status: str,
    findings: list[str],
) -> dict[str, object]:
    return {
        "status": status,
        "findings": findings,
        "model_version": FACTOR_PERFORMANCE_ATTRIBUTION_MODEL_VERSION,
        "attribution_mode": "retrospective_frozen_release",
        "methodology": ("使用每日期初实际证券市值权重和发布版因子收益执行 Carino 几何链接。"),
        "observation_count": 0,
        "configured_observation_count": 0,
        "covered_observation_count": 0,
        "uncovered_observation_count": 0,
        "coverage_ratio": ZERO,
        "average_instrument_coverage_ratio": None,
        "model_releases": [],
        "factor_contributions": [],
        "industry_contributions": [],
        "categorical_control_contributions": [],
        "intercept_contribution": None,
        "residual_contribution": None,
        "total_linked_return": None,
        "reconciliation_difference": None,
        "daily_points": [],
    }


def _decimal_value(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except (ArithmeticError, ValueError):
        return None


def _string_value(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(RETURN_QUANT)
