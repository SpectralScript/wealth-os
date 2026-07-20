from __future__ import annotations

import hashlib
import json
from decimal import ROUND_DOWN, Decimal
from math import sqrt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.models import (
    InvestmentPolicy,
    PortfolioOptimizationRun,
    RiskBudget,
    RiskSnapshot,
    TargetPortfolio,
)
from app.risk.budget import shock_by_market
from app.risk.optimizer import (
    CASH_ASSET_ID,
    MODEL_VERSION,
    SOLVER,
    LinearConstraint,
    PortfolioOptimizerError,
    optimize_minimum_variance,
)
from app.schemas.optimization import OptimizationExposureConstraint
from app.services.auth import write_audit
from app.services.rebalance import (
    TargetAllocation,
    TargetPortfolioValidationError,
    create_target_portfolio,
    get_target_portfolio,
)

WEIGHT_QUANT = Decimal("0.00000001")
ZERO = Decimal("0")
ONE = Decimal("1")


class PortfolioOptimizationValidationError(ValueError):
    """组合优化请求或人工决策不满足可审计约束。"""


def create_portfolio_optimization(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    source_target_portfolio_id: str,
    risk_snapshot_id: str,
    max_turnover: Decimal,
    max_asset_weight: Decimal | None,
    l2_gamma: Decimal,
    preserve_industry_exposure: bool,
    industry_tolerance: Decimal,
    preserve_factor_exposure: bool,
    factor_tolerance: Decimal,
    industry_constraints: list[OptimizationExposureConstraint],
    factor_constraints: list[OptimizationExposureConstraint],
    idempotency_key: str,
) -> PortfolioOptimizationRun:
    target = get_target_portfolio(
        db,
        user_id=user_id,
        target_portfolio_id=source_target_portfolio_id,
    )
    if target is None or target.portfolio_id != portfolio_id:
        raise PortfolioOptimizationValidationError("未找到当前用户的源目标组合。")
    if target.status != "active":
        raise PortfolioOptimizationValidationError("只有活动目标组合才能生成优化候选。")
    if target.investment_policy_id is None or target.risk_budget_id is None:
        raise PortfolioOptimizationValidationError("源目标组合缺少已冻结的投资政策或风险预算。")
    policy = db.get(InvestmentPolicy, target.investment_policy_id)
    risk_budget = db.get(RiskBudget, target.risk_budget_id)
    if policy is None or risk_budget is None:
        raise PortfolioOptimizationValidationError("源目标组合引用的政策证据不存在。")
    if policy.status != "active" or risk_budget.status != "active":
        raise PortfolioOptimizationValidationError("源目标组合绑定的政策或风险预算已失效。")
    snapshot = db.get(RiskSnapshot, risk_snapshot_id)
    if (
        snapshot is None
        or snapshot.user_id != user_id
        or snapshot.portfolio_id != portfolio_id
        or snapshot.target_portfolio_id != target.id
    ):
        raise PortfolioOptimizationValidationError("风险快照不属于该源目标组合。")
    if snapshot.status != "ready":
        raise PortfolioOptimizationValidationError("只有 ready 风险快照可作为优化输入。")
    if snapshot.as_of != target.as_of:
        raise PortfolioOptimizationValidationError("风险快照日期必须与源目标组合日期一致。")
    latest_snapshot = db.scalar(
        select(RiskSnapshot)
        .where(
            RiskSnapshot.user_id == user_id,
            RiskSnapshot.portfolio_id == portfolio_id,
            RiskSnapshot.target_portfolio_id == target.id,
            RiskSnapshot.as_of == target.as_of,
            RiskSnapshot.status == "ready",
        )
        .order_by(RiskSnapshot.created_at.desc(), RiskSnapshot.id.desc())
    )
    if latest_snapshot is None or latest_snapshot.id != snapshot.id:
        raise PortfolioOptimizationValidationError("请选择源目标组合最新的 ready 风险快照。")

    effective_max_turnover = min(max_turnover, policy.max_turnover)
    effective_max_asset_weight = min(
        max_asset_weight or policy.max_position_weight,
        policy.max_position_weight,
    )
    positions = sorted(target.positions, key=lambda item: item.instrument_id)
    if not positions:
        raise PortfolioOptimizationValidationError("源目标组合没有可优化证券。")
    anchor_weights = {
        position.instrument_id: float(position.target_weight) for position in positions
    }
    anchor_weights[CASH_ASSET_ID] = float(target.cash_target_weight)
    covariance = _target_covariance(
        snapshot=snapshot,
        instrument_ids=set(anchor_weights) - {CASH_ASSET_ID},
    )
    factor_exposures = _factor_exposures_by_code(target=target)
    industry_exposures = _industry_exposures_by_asset(target=target)
    currencies = {position.instrument_id: position.currency for position in positions}
    asset_bounds = _asset_bounds(
        target=target,
        risk_budget=risk_budget,
        max_asset_weight=effective_max_asset_weight,
    )
    linear_constraints = _build_linear_constraints(
        target=target,
        risk_budget=risk_budget,
        industry_exposures=industry_exposures,
        currencies=currencies,
        factor_exposures=factor_exposures,
        preserve_industry_exposure=preserve_industry_exposure,
        industry_tolerance=industry_tolerance,
        preserve_factor_exposure=preserve_factor_exposure,
        factor_tolerance=factor_tolerance,
        custom_industry_constraints=industry_constraints,
        custom_factor_constraints=factor_constraints,
    )
    constraint_snapshot = [_serialize_constraint(item) for item in linear_constraints]
    account_ids = _snapshot_account_ids(snapshot)
    input_snapshot: dict[str, object] = {
        "source_target": {
            "id": target.id,
            "version": target.version,
            "as_of": target.as_of.isoformat(),
            "status": target.status,
            "cash_target_weight": str(target.cash_target_weight),
            "positions": [
                {
                    "instrument_id": position.instrument_id,
                    "market": position.market,
                    "symbol": position.symbol,
                    "target_weight": str(position.target_weight),
                    "industry": position.industry,
                    "industry_exposures": position.industry_exposures,
                    "industry_lookthrough": position.industry_lookthrough,
                    "currency": position.currency,
                    "classification_record_id": position.industry_classification_record_id,
                    "factor_exposure_record_ids": [
                        exposure.factor_exposure_record_id for exposure in position.factor_exposures
                    ],
                }
                for position in positions
            ],
        },
        "risk_snapshot": {
            "id": snapshot.id,
            "input_hash": snapshot.input_hash,
            "model_version": snapshot.model_version,
            "as_of": snapshot.as_of.isoformat(),
            "observation_count": snapshot.observation_count,
        },
        "investment_policy": {
            "id": policy.id,
            "version": policy.version,
            "max_position_weight": str(policy.max_position_weight),
            "max_turnover": str(policy.max_turnover),
        },
        "risk_budget": {
            "id": risk_budget.id,
            "version": risk_budget.version,
            "enforce_covariance_risk": risk_budget.enforce_covariance_risk,
            "max_annualized_volatility": str(risk_budget.max_annualized_volatility),
            "enforce_exposure_limits": risk_budget.enforce_exposure_limits,
            "enforce_factor_limits": risk_budget.enforce_factor_limits,
        },
        "request": {
            "max_turnover": str(max_turnover),
            "effective_max_turnover": str(effective_max_turnover),
            "max_asset_weight": str(max_asset_weight) if max_asset_weight is not None else None,
            "effective_max_asset_weight": str(effective_max_asset_weight),
            "l2_gamma": str(l2_gamma),
            "preserve_industry_exposure": preserve_industry_exposure,
            "industry_tolerance": str(industry_tolerance),
            "preserve_factor_exposure": preserve_factor_exposure,
            "factor_tolerance": str(factor_tolerance),
        },
        "constraints": constraint_snapshot,
        "account_ids": account_ids,
    }
    input_hash = _canonical_hash(input_snapshot)
    existing = db.scalar(
        select(PortfolioOptimizationRun).where(
            PortfolioOptimizationRun.user_id == user_id,
            PortfolioOptimizationRun.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.input_hash != input_hash:
            raise PortfolioOptimizationValidationError("幂等键已用于不同的组合优化输入。")
        return existing

    diagnostics: dict[str, object] = {}
    candidate_weights: list[dict[str, object]] = []
    metrics: dict[str, object] = {}
    status = "ready"
    solver_status = "optimal"
    try:
        result = optimize_minimum_variance(
            covariance=covariance,
            anchor_weights=anchor_weights,
            asset_bounds=asset_bounds,
            max_turnover=float(effective_max_turnover),
            l2_gamma=float(l2_gamma),
            linear_constraints=linear_constraints,
        )
        before_volatility = _portfolio_volatility(
            covariance=covariance,
            weights={
                asset_id: weight
                for asset_id, weight in anchor_weights.items()
                if asset_id != CASH_ASSET_ID
            },
        )
        candidate_weights = _candidate_rows(
            target=target,
            anchor_weights=anchor_weights,
            candidate=result.weights,
        )
        metrics = {
            "before_annualized_volatility": before_volatility,
            "after_annualized_volatility": result.annualized_volatility,
            "volatility_change": result.annualized_volatility - before_volatility,
            "estimated_turnover": result.turnover,
            "before_concentration_hhi": sum(weight * weight for weight in anchor_weights.values()),
            "after_concentration_hhi": result.concentration_hhi,
            "constraint_evidence": result.constraint_evidence,
        }
        if (
            risk_budget.enforce_covariance_risk
            and result.annualized_volatility > float(risk_budget.max_annualized_volatility) + 1e-7
        ):
            status = "infeasible"
            solver_status = "risk_budget_breached"
            diagnostics = {
                "code": "annualized_volatility_limit",
                "message": (
                    "最低方差候选仍超过风险预算年化波动率上限，当前证券池无法形成可采纳方案。"
                ),
                "actual": result.annualized_volatility,
                "maximum": float(risk_budget.max_annualized_volatility),
            }
    except PortfolioOptimizerError as exc:
        status = "infeasible"
        solver_status = "infeasible"
        diagnostics = {
            "code": "constraints_infeasible",
            "message": str(exc),
        }

    run = PortfolioOptimizationRun(
        user_id=user_id,
        portfolio_id=portfolio_id,
        source_target_portfolio_id=target.id,
        risk_snapshot_id=snapshot.id,
        investment_policy_id=policy.id,
        risk_budget_id=risk_budget.id,
        as_of=target.as_of,
        objective="minimum_variance",
        model_version=MODEL_VERSION,
        solver=SOLVER,
        solver_status=solver_status,
        status=status,
        decision_status="pending",
        review_version=0,
        cash_target_weight=target.cash_target_weight,
        max_turnover=effective_max_turnover,
        max_asset_weight=effective_max_asset_weight,
        l2_gamma=l2_gamma,
        account_ids=account_ids,
        constraints=constraint_snapshot,
        input_snapshot=input_snapshot,
        candidate_weights=candidate_weights,
        metrics=metrics,
        diagnostics=diagnostics,
        input_hash=input_hash,
        idempotency_key=idempotency_key,
    )
    db.add(run)
    db.flush()
    write_audit(
        db,
        action="portfolio_optimization.created",
        entity_type="portfolio_optimization_run",
        entity_id=run.id,
        user_id=user_id,
        message="组合优化候选已生成。" if status == "ready" else "组合优化约束不可行。",
        details={
            "portfolio_id": portfolio_id,
            "source_target_portfolio_id": target.id,
            "risk_snapshot_id": snapshot.id,
            "status": status,
            "model_version": MODEL_VERSION,
            "input_hash": input_hash,
        },
    )
    return run


def list_portfolio_optimizations(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
) -> list[PortfolioOptimizationRun]:
    statement = (
        select(PortfolioOptimizationRun)
        .where(PortfolioOptimizationRun.user_id == user_id)
        .order_by(
            PortfolioOptimizationRun.created_at.desc(),
            PortfolioOptimizationRun.id.desc(),
        )
        .limit(limit)
    )
    if portfolio_id is not None:
        statement = statement.where(PortfolioOptimizationRun.portfolio_id == portfolio_id)
    return list(db.scalars(statement))


def adopt_portfolio_optimization(
    db: Session,
    *,
    user_id: str,
    run_id: str,
    expected_review_version: int,
    target_name: str,
    reason: str,
) -> PortfolioOptimizationRun:
    run = _locked_run(db, user_id=user_id, run_id=run_id)
    _validate_pending_decision(run, expected_review_version=expected_review_version)
    if run.status != "ready" or not run.candidate_weights:
        raise PortfolioOptimizationValidationError("只有 ready 优化候选可以采纳。")
    target = get_target_portfolio(
        db,
        user_id=user_id,
        target_portfolio_id=run.source_target_portfolio_id,
    )
    if target is None or target.status != "active":
        raise PortfolioOptimizationValidationError("源目标组合已失效，请重新生成优化候选。")
    if (
        target.investment_policy_id != run.investment_policy_id
        or target.risk_budget_id != run.risk_budget_id
    ):
        raise PortfolioOptimizationValidationError("源目标组合的政策证据已变化。")
    latest_snapshot = db.scalar(
        select(RiskSnapshot)
        .where(
            RiskSnapshot.user_id == user_id,
            RiskSnapshot.target_portfolio_id == target.id,
            RiskSnapshot.as_of == run.as_of,
            RiskSnapshot.status == "ready",
        )
        .order_by(RiskSnapshot.created_at.desc(), RiskSnapshot.id.desc())
    )
    if latest_snapshot is None or latest_snapshot.id != run.risk_snapshot_id:
        raise PortfolioOptimizationValidationError("源目标组合的最新风险快照已变化。")
    allocations = _adoption_allocations(run.candidate_weights)
    try:
        adopted = create_target_portfolio(
            db,
            user_id=user_id,
            portfolio_id=run.portfolio_id,
            name=target_name,
            as_of=run.as_of,
            source_type="portfolio_optimization",
            source_id=run.id,
            cash_target_weight=run.cash_target_weight,
            rationale=reason,
            allocations=allocations,
        )
    except TargetPortfolioValidationError as exc:
        raise PortfolioOptimizationValidationError(str(exc)) from exc
    run.adopted_target_portfolio_id = adopted.id
    run.decision_status = "adopted"
    run.review_version += 1
    run.decision_reason = reason.strip()
    run.decided_at = now_china()
    write_audit(
        db,
        action="portfolio_optimization.adopted",
        entity_type="portfolio_optimization_run",
        entity_id=run.id,
        user_id=user_id,
        message="组合优化候选已采纳并生成新的目标组合版本。",
        details={
            "portfolio_id": run.portfolio_id,
            "source_target_portfolio_id": run.source_target_portfolio_id,
            "adopted_target_portfolio_id": adopted.id,
            "reason": run.decision_reason,
        },
    )
    db.flush()
    return run


def reject_portfolio_optimization(
    db: Session,
    *,
    user_id: str,
    run_id: str,
    expected_review_version: int,
    reason: str,
) -> PortfolioOptimizationRun:
    run = _locked_run(db, user_id=user_id, run_id=run_id)
    _validate_pending_decision(run, expected_review_version=expected_review_version)
    run.decision_status = "rejected"
    run.review_version += 1
    run.decision_reason = reason.strip()
    run.decided_at = now_china()
    write_audit(
        db,
        action="portfolio_optimization.rejected",
        entity_type="portfolio_optimization_run",
        entity_id=run.id,
        user_id=user_id,
        message="组合优化候选已驳回。",
        details={
            "portfolio_id": run.portfolio_id,
            "reason": run.decision_reason,
        },
    )
    db.flush()
    return run


def _target_covariance(
    *,
    snapshot: RiskSnapshot,
    instrument_ids: set[str],
) -> dict[str, object]:
    missing = instrument_ids - set(snapshot.covariance)
    if missing:
        raise PortfolioOptimizationValidationError("风险快照协方差矩阵未覆盖源目标组合全部证券。")
    result: dict[str, object] = {}
    for row_id in sorted(instrument_ids):
        raw_row = snapshot.covariance.get(row_id)
        if not isinstance(raw_row, dict):
            raise PortfolioOptimizationValidationError("风险快照协方差矩阵结构无效。")
        result[row_id] = {
            column_id: raw_row[column_id]
            for column_id in sorted(instrument_ids)
            if column_id in raw_row
        }
    return result


def _factor_exposures_by_code(
    *,
    target: TargetPortfolio,
) -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    for position in target.positions:
        for exposure in position.factor_exposures:
            result.setdefault(exposure.factor_code, {})[position.instrument_id] = float(
                exposure.exposure
            )
    return result


def _industry_exposures_by_asset(
    *,
    target: TargetPortfolio,
) -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    for position in target.positions:
        if position.industry_exposures:
            result[position.instrument_id] = {
                str(industry): float(str(exposure))
                for industry, exposure in position.industry_exposures.items()
                if float(str(exposure)) > 0
            }
        elif position.industry:
            result[position.instrument_id] = {position.industry: 1.0}
        else:
            result[position.instrument_id] = {}
    return result


def _asset_bounds(
    *,
    target: TargetPortfolio,
    risk_budget: RiskBudget,
    max_asset_weight: Decimal,
) -> dict[str, tuple[float, float]]:
    shocks = shock_by_market(risk_budget.market_shocks)
    bounds: dict[str, tuple[float, float]] = {}
    for position in target.positions:
        market_shock = abs(shocks.get(position.market, ZERO))
        stress_cap = (
            risk_budget.max_position_stress_contribution / market_shock
            if market_shock > ZERO
            else ONE
        )
        bounds[position.instrument_id] = (
            0.0,
            float(min(max_asset_weight, stress_cap, ONE)),
        )
    cash = float(target.cash_target_weight)
    bounds[CASH_ASSET_ID] = (cash, cash)
    return bounds


def _build_linear_constraints(
    *,
    target: TargetPortfolio,
    risk_budget: RiskBudget,
    industry_exposures: dict[str, dict[str, float]],
    currencies: dict[str, str | None],
    factor_exposures: dict[str, dict[str, float]],
    preserve_industry_exposure: bool,
    industry_tolerance: Decimal,
    preserve_factor_exposure: bool,
    factor_tolerance: Decimal,
    custom_industry_constraints: list[OptimizationExposureConstraint],
    custom_factor_constraints: list[OptimizationExposureConstraint],
) -> list[LinearConstraint]:
    anchor = {
        position.instrument_id: float(position.target_weight) for position in target.positions
    }
    constraints: list[LinearConstraint] = []
    industry_coefficients = _coefficients_by_label(
        values=industry_exposures,
        required=(
            preserve_industry_exposure
            or risk_budget.enforce_exposure_limits
            or bool(custom_industry_constraints)
        ),
        missing_message="行业约束要求源目标组合具备完整的冻结行业分类。",
    )
    if preserve_industry_exposure:
        tolerance = float(industry_tolerance)
        for industry, coefficients in sorted(industry_coefficients.items()):
            before = sum(
                anchor[asset_id] * coefficient for asset_id, coefficient in coefficients.items()
            )
            constraints.append(
                LinearConstraint(
                    code=f"industry_neutrality:{industry}",
                    label=f"行业中性：{industry}",
                    coefficients=coefficients,
                    minimum=max(0.0, before - tolerance),
                    maximum=min(1.0, before + tolerance),
                    source="request_relative_to_source_target",
                )
            )
    if risk_budget.enforce_exposure_limits:
        for industry, coefficients in sorted(industry_coefficients.items()):
            constraints.append(
                LinearConstraint(
                    code=f"risk_budget_industry:{industry}",
                    label=f"风险预算行业上限：{industry}",
                    coefficients=coefficients,
                    maximum=float(risk_budget.max_industry_weight),
                    source="risk_budget",
                )
            )
        currency_assets = _assets_by_label(
            values=currencies,
            required=True,
            missing_message="币种约束要求源目标组合具备完整市场币种。",
        )
        for currency, asset_ids in sorted(currency_assets.items()):
            coefficients = {asset_id: 1.0 for asset_id in asset_ids}
            if currency == target.portfolio.base_currency:
                coefficients[CASH_ASSET_ID] = 1.0
            constraints.append(
                LinearConstraint(
                    code=f"risk_budget_currency:{currency}",
                    label=f"风险预算币种上限：{currency}",
                    coefficients=coefficients,
                    maximum=float(risk_budget.max_currency_weight),
                    source="risk_budget",
                )
            )
    for item in custom_industry_constraints:
        custom_coefficients = industry_coefficients.get(item.code)
        if custom_coefficients is None:
            raise PortfolioOptimizationValidationError(f"源目标组合不存在行业：{item.code}。")
        constraints.append(
            LinearConstraint(
                code=f"custom_industry:{item.code}",
                label=f"自定义行业约束：{item.code}",
                coefficients=custom_coefficients,
                minimum=float(item.minimum) if item.minimum is not None else None,
                maximum=float(item.maximum) if item.maximum is not None else None,
                source="request",
            )
        )

    required_factor_codes = {
        str(item.get("factor_code", "")).strip().lower()
        for item in risk_budget.factor_limits
        if risk_budget.enforce_factor_limits and str(item.get("factor_code", "")).strip()
    }
    required_factor_codes.update(item.code.strip().lower() for item in custom_factor_constraints)
    if preserve_factor_exposure:
        required_factor_codes.update(factor_exposures)
        if not factor_exposures:
            raise PortfolioOptimizationValidationError(
                "因子中性约束要求源目标组合具备冻结因子载荷。"
            )
    for factor_code in sorted(required_factor_codes):
        values = factor_exposures.get(factor_code)
        if values is None or set(values) != set(anchor):
            raise PortfolioOptimizationValidationError(
                f"因子约束缺少 {factor_code} 的完整冻结载荷。"
            )
    if preserve_factor_exposure:
        tolerance = float(factor_tolerance)
        for factor_code, values in sorted(factor_exposures.items()):
            before = sum(anchor[asset_id] * values[asset_id] for asset_id in anchor)
            constraints.append(
                LinearConstraint(
                    code=f"factor_neutrality:{factor_code}",
                    label=f"因子中性：{factor_code}",
                    coefficients=values,
                    minimum=before - tolerance,
                    maximum=before + tolerance,
                    source="request_relative_to_source_target",
                )
            )
    if risk_budget.enforce_factor_limits:
        for policy_item in risk_budget.factor_limits:
            factor_code = str(policy_item.get("factor_code", "")).strip().lower()
            if not factor_code:
                continue
            constraints.append(
                LinearConstraint(
                    code=f"risk_budget_factor:{factor_code}",
                    label=f"风险预算因子约束：{factor_code}",
                    coefficients=factor_exposures[factor_code],
                    minimum=(
                        float(str(policy_item["minimum"]))
                        if policy_item.get("minimum") is not None
                        else None
                    ),
                    maximum=(
                        float(str(policy_item["maximum"]))
                        if policy_item.get("maximum") is not None
                        else None
                    ),
                    source="risk_budget",
                )
            )
    for item in custom_factor_constraints:
        factor_code = item.code.strip().lower()
        constraints.append(
            LinearConstraint(
                code=f"custom_factor:{factor_code}",
                label=f"自定义因子约束：{factor_code}",
                coefficients=factor_exposures[factor_code],
                minimum=float(item.minimum) if item.minimum is not None else None,
                maximum=float(item.maximum) if item.maximum is not None else None,
                source="request",
            )
        )
    shocks = shock_by_market(risk_budget.market_shocks)
    constraints.append(
        LinearConstraint(
            code="risk_budget_total_stress_loss",
            label="风险预算组合压力损失上限",
            coefficients={
                position.instrument_id: float(abs(shocks.get(position.market, ZERO)))
                for position in target.positions
            },
            maximum=float(risk_budget.max_portfolio_stress_loss),
            source="risk_budget",
        )
    )
    return constraints


def _assets_by_label(
    *,
    values: dict[str, str | None],
    required: bool,
    missing_message: str,
) -> dict[str, list[str]]:
    missing = [asset_id for asset_id, value in values.items() if not value]
    if required and missing:
        raise PortfolioOptimizationValidationError(missing_message)
    result: dict[str, list[str]] = {}
    for asset_id, value in values.items():
        if value:
            result.setdefault(value, []).append(asset_id)
    return result


def _coefficients_by_label(
    *,
    values: dict[str, dict[str, float]],
    required: bool,
    missing_message: str,
) -> dict[str, dict[str, float]]:
    missing = [asset_id for asset_id, exposures in values.items() if not exposures]
    if required and missing:
        raise PortfolioOptimizationValidationError(missing_message)
    result: dict[str, dict[str, float]] = {}
    for asset_id, exposures in values.items():
        for label, coefficient in exposures.items():
            if coefficient > 0:
                result.setdefault(label, {})[asset_id] = coefficient
    return result


def _serialize_constraint(constraint: LinearConstraint) -> dict[str, object]:
    return {
        "code": constraint.code,
        "label": constraint.label,
        "minimum": constraint.minimum,
        "maximum": constraint.maximum,
        "source": constraint.source,
        "coefficients": constraint.coefficients,
    }


def _snapshot_account_ids(snapshot: RiskSnapshot) -> list[str]:
    raw = snapshot.data_lineage.get("account_ids")
    return [str(item) for item in raw] if isinstance(raw, list) else []


def _portfolio_volatility(
    *,
    covariance: dict[str, object],
    weights: dict[str, float],
) -> float:
    assets = sorted(weights)
    variance = 0.0
    for row_id in assets:
        raw_row = covariance[row_id]
        if not isinstance(raw_row, dict):
            raise PortfolioOptimizationValidationError("风险快照协方差矩阵结构无效。")
        for column_id in assets:
            variance += weights[row_id] * float(raw_row[column_id]) * weights[column_id]
    return sqrt(max(variance, 0.0))


def _candidate_rows(
    *,
    target: TargetPortfolio,
    anchor_weights: dict[str, float],
    candidate: dict[str, float],
) -> list[dict[str, object]]:
    positions = {position.instrument_id: position for position in target.positions}
    return [
        {
            "instrument_id": asset_id,
            "market": positions[asset_id].market,
            "symbol": positions[asset_id].symbol,
            "industry": positions[asset_id].industry,
            "currency": positions[asset_id].currency,
            "before_weight": anchor_weights[asset_id],
            "candidate_weight": candidate[asset_id],
            "weight_change": candidate[asset_id] - anchor_weights[asset_id],
        }
        for asset_id in sorted(positions)
    ]


def _locked_run(
    db: Session,
    *,
    user_id: str,
    run_id: str,
) -> PortfolioOptimizationRun:
    run = db.scalar(
        select(PortfolioOptimizationRun)
        .where(
            PortfolioOptimizationRun.id == run_id,
            PortfolioOptimizationRun.user_id == user_id,
        )
        .with_for_update()
    )
    if run is None:
        raise PortfolioOptimizationValidationError("未找到组合优化候选。")
    return run


def _validate_pending_decision(
    run: PortfolioOptimizationRun,
    *,
    expected_review_version: int,
) -> None:
    if run.review_version != expected_review_version:
        raise PortfolioOptimizationValidationError("组合优化候选已被其他操作更新，请刷新后重试。")
    if run.decision_status != "pending":
        raise PortfolioOptimizationValidationError("组合优化候选已经完成决策。")


def _adoption_allocations(
    candidate_rows: list[dict[str, object]],
) -> list[TargetAllocation]:
    positive = [
        row for row in candidate_rows if Decimal(str(row["candidate_weight"])) > WEIGHT_QUANT
    ]
    if not positive:
        raise PortfolioOptimizationValidationError("优化候选没有可采纳的证券权重。")
    raw_weights = [
        Decimal(str(row["candidate_weight"])).quantize(
            WEIGHT_QUANT,
            rounding=ROUND_DOWN,
        )
        for row in positive
    ]
    source_total = sum(
        (Decimal(str(row["candidate_weight"])) for row in candidate_rows),
        ZERO,
    )
    target_total = source_total.quantize(WEIGHT_QUANT)
    remainder = target_total - sum(raw_weights, ZERO)
    largest_index = max(range(len(raw_weights)), key=raw_weights.__getitem__)
    raw_weights[largest_index] += remainder
    return [
        TargetAllocation(
            market=str(row["market"]),
            symbol=str(row["symbol"]),
            target_weight=weight,
            rationale="由受约束最低方差优化候选采纳。",
        )
        for row, weight in zip(positive, raw_weights, strict=True)
        if weight > ZERO
    ]


def _canonical_hash(payload: dict[str, object]) -> str:
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
