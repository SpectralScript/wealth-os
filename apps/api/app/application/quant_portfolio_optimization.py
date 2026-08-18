"""组合优化能力的 WealthQuant shadow/cutover adapter。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from app.application.quant_gateway import (
    QuantCompatibilityReport,
    QuantGateway,
    QuantLinearConstraint,
    QuantOptimizationEngine,
    QuantOptimizationRequest,
    QuantOptimizationResult,
)
from app.application.quant_shadow import (
    QuantCapability,
    QuantCapabilityMode,
    QuantCapabilityPolicy,
    QuantCompatibilityView,
    QuantShadowEvidence,
    QuantShadowExecutor,
)
from app.risk.optimizer import (
    CASH_ASSET_ID,
    NUMERICAL_TOLERANCE,
    LinearConstraint,
    PortfolioOptimizationResult,
    optimize_minimum_variance,
)

TRADING_DAYS_PER_YEAR = 252.0
WEALTH_QUANT_CASH_ASSET_ID = "__cash__"
WEALTH_QUANT_SOLVER = "CLARABEL"


@dataclass(frozen=True, slots=True)
class RoutedPortfolioOptimization:
    result: PortfolioOptimizationResult
    evidence: QuantShadowEvidence


def run_portfolio_optimization_capability(
    *,
    covariance: dict[str, object],
    anchor_weights: dict[str, float],
    asset_bounds: dict[str, tuple[float, float]],
    max_turnover: float,
    l2_gamma: float,
    linear_constraints: list[LinearConstraint],
    correlation_id: str,
    policy: QuantCapabilityPolicy,
    gateway: QuantGateway | None,
    executor: QuantShadowExecutor | None = None,
) -> RoutedPortfolioOptimization:
    """按能力策略执行旧优化器、shadow 双跑或 WealthQuant 权威路径。"""

    if policy.capability != QuantCapability.PORTFOLIO_OPTIMIZATION:
        raise ValueError("组合优化 adapter 只接受 portfolio.optimization 能力策略。")
    compatibility = (
        _compatibility_view(gateway)
        if gateway is not None and policy.mode != QuantCapabilityMode.LEGACY
        else None
    )
    runner = executor or QuantShadowExecutor()

    def legacy() -> PortfolioOptimizationResult:
        return optimize_minimum_variance(
            covariance=covariance,
            anchor_weights=anchor_weights,
            asset_bounds=asset_bounds,
            max_turnover=max_turnover,
            l2_gamma=l2_gamma,
            linear_constraints=linear_constraints,
        )

    def candidate() -> PortfolioOptimizationResult:
        if gateway is None:
            raise RuntimeError("WealthQuant gateway 未配置。")
        result = gateway.optimize(
            QuantOptimizationRequest(
                covariance=_daily_covariance(covariance),
                anchor_weights=_to_wealth_quant_assets(anchor_weights),
                asset_bounds=_to_wealth_quant_assets(asset_bounds),
                max_turnover=max_turnover,
                l2_gamma=l2_gamma / TRADING_DAYS_PER_YEAR,
                linear_constraints=tuple(
                    QuantLinearConstraint(
                        code=item.code,
                        label=item.label,
                        coefficients=_to_wealth_quant_assets(item.coefficients),
                        minimum=item.minimum,
                        maximum=item.maximum,
                    )
                    for item in linear_constraints
                ),
                engine=QuantOptimizationEngine.CVXPY,
                solver=WEALTH_QUANT_SOLVER,
            )
        )
        return _to_legacy_result(
            result,
            anchor_weights=anchor_weights,
            linear_constraints=linear_constraints,
        )

    execution = runner.execute(
        policy=policy,
        correlation_id=correlation_id,
        input_payload={
            "covariance": covariance,
            "anchor_weights": anchor_weights,
            "asset_bounds": asset_bounds,
            "max_turnover": max_turnover,
            "l2_gamma": l2_gamma,
            "linear_constraints": linear_constraints,
        },
        legacy=legacy,
        candidate=candidate,
        normalize=_comparison_projection,
        compatibility=compatibility,
    )
    return RoutedPortfolioOptimization(result=execution.result, evidence=execution.evidence)


def _compatibility_view(gateway: QuantGateway) -> QuantCompatibilityView | None:
    try:
        report = gateway.compatibility()
    except Exception:
        return None
    return _to_compatibility_view(report)


def _to_compatibility_view(report: QuantCompatibilityReport) -> QuantCompatibilityView:
    return QuantCompatibilityView(
        compatible=report.compatible,
        capabilities=report.capabilities,
        optional_dependencies=report.optional_dependencies,
        package_version=report.package_version,
        public_api_version=report.public_api_version,
    )


def _daily_covariance(covariance: Mapping[str, object]) -> dict[str, dict[str, float]]:
    daily: dict[str, dict[str, float]] = {}
    for asset, raw_row in covariance.items():
        if not isinstance(raw_row, Mapping):
            raise ValueError("组合优化 covariance 必须是二维映射。")
        daily[asset] = {
            str(column): float(value) / TRADING_DAYS_PER_YEAR
            for column, value in raw_row.items()
        }
    return daily


def _to_wealth_quant_assets[T](values: Mapping[str, T]) -> dict[str, T]:
    return {
        WEALTH_QUANT_CASH_ASSET_ID if key == CASH_ASSET_ID else key: value
        for key, value in values.items()
    }


def _from_wealth_quant_assets(values: Mapping[str, float]) -> dict[str, float]:
    return {
        CASH_ASSET_ID if key == WEALTH_QUANT_CASH_ASSET_ID else key: float(value)
        for key, value in values.items()
    }


def _to_legacy_result(
    result: QuantOptimizationResult,
    *,
    anchor_weights: Mapping[str, float],
    linear_constraints: list[LinearConstraint],
) -> PortfolioOptimizationResult:
    weights = _from_wealth_quant_assets(result.weights)
    assets = sorted(weights)
    optimizer, _, solver = result.optimizer.partition("/")
    return PortfolioOptimizationResult(
        model_version=f"wealth-quant:{optimizer}",
        solver=(solver or WEALTH_QUANT_SOLVER).upper(),
        solver_status="optimal",
        weights=weights,
        annualized_volatility=result.annualized_volatility,
        turnover=result.turnover,
        concentration_hhi=sum(weight * weight for weight in weights.values()),
        constraint_evidence=[
            _constraint_evidence(
                constraint=item,
                assets=assets,
                anchor_weights=anchor_weights,
                candidate_weights=weights,
            )
            for item in linear_constraints
        ],
    )


def _constraint_evidence(
    *,
    constraint: LinearConstraint,
    assets: list[str],
    anchor_weights: Mapping[str, float],
    candidate_weights: Mapping[str, float],
) -> dict[str, object]:
    before = sum(
        constraint.coefficients.get(asset, 0.0) * anchor_weights[asset] for asset in assets
    )
    after = sum(
        constraint.coefficients.get(asset, 0.0) * candidate_weights[asset]
        for asset in assets
    )
    lower_slack = after - constraint.minimum if constraint.minimum is not None else None
    upper_slack = constraint.maximum - after if constraint.maximum is not None else None
    passed = (lower_slack is None or lower_slack >= -NUMERICAL_TOLERANCE) and (
        upper_slack is None or upper_slack >= -NUMERICAL_TOLERANCE
    )
    return {
        "code": constraint.code,
        "label": constraint.label,
        "source": constraint.source,
        "before": before,
        "after": after,
        "minimum": constraint.minimum,
        "maximum": constraint.maximum,
        "lower_slack": lower_slack,
        "upper_slack": upper_slack,
        "status": "passed" if passed else "breached",
    }


def _comparison_projection(result: PortfolioOptimizationResult) -> dict[str, object]:
    return {
        "weights": result.weights,
        "annualized_volatility": result.annualized_volatility,
        "turnover": result.turnover,
        "concentration_hhi": result.concentration_hhi,
        "constraints": {
            str(item["code"]): item["status"] for item in result.constraint_evidence
        },
    }
