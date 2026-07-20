from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

import numpy as np
import pandas as pd
from cvxpy.atoms.norm import norm as cvxpy_norm
from pypfopt import EfficientFrontier, objective_functions
from pypfopt.exceptions import OptimizationError

MODEL_VERSION = "pypfopt-constrained-minimum-variance-v1"
SOLVER = "CLARABEL"
CASH_ASSET_ID = "__CASH__"
NUMERICAL_TOLERANCE = 1e-7


class PortfolioOptimizerError(ValueError):
    """优化输入无效或约束不可行。"""


@dataclass(frozen=True)
class LinearConstraint:
    code: str
    label: str
    coefficients: dict[str, float]
    minimum: float | None = None
    maximum: float | None = None
    source: str = "request"


@dataclass(frozen=True)
class PortfolioOptimizationResult:
    model_version: str
    solver: str
    solver_status: str
    weights: dict[str, float]
    annualized_volatility: float
    turnover: float
    concentration_hhi: float
    constraint_evidence: list[dict[str, object]]


def optimize_minimum_variance(
    *,
    covariance: dict[str, object],
    anchor_weights: dict[str, float],
    asset_bounds: dict[str, tuple[float, float]],
    max_turnover: float,
    l2_gamma: float,
    linear_constraints: list[LinearConstraint],
) -> PortfolioOptimizationResult:
    risky_assets = sorted(asset_id for asset_id in anchor_weights if asset_id != CASH_ASSET_ID)
    assets = [*risky_assets, CASH_ASSET_ID]
    _validate_inputs(
        covariance=covariance,
        anchor_weights=anchor_weights,
        asset_bounds=asset_bounds,
        max_turnover=max_turnover,
        l2_gamma=l2_gamma,
        assets=assets,
        risky_assets=risky_assets,
        linear_constraints=linear_constraints,
    )
    matrix = _covariance_frame(covariance=covariance, risky_assets=risky_assets)
    matrix.loc[CASH_ASSET_ID] = 0.0
    matrix[CASH_ASSET_ID] = 0.0
    matrix = matrix.loc[assets, assets]
    bounds = [asset_bounds[asset_id] for asset_id in assets]
    anchor = np.asarray([anchor_weights[asset_id] for asset_id in assets], dtype=float)
    optimizer = EfficientFrontier(
        expected_returns=None,
        cov_matrix=matrix,
        weight_bounds=bounds,
        solver=SOLVER,
    )
    if l2_gamma > 0:
        optimizer.add_objective(objective_functions.L2_reg, gamma=l2_gamma)
    optimizer.add_constraint(lambda weights: cvxpy_norm(weights - anchor, 1) <= 2 * max_turnover)
    for constraint in linear_constraints:
        coefficients = np.asarray(
            [constraint.coefficients.get(asset_id, 0.0) for asset_id in assets],
            dtype=float,
        )
        if constraint.minimum is not None:
            optimizer.add_constraint(
                lambda weights, values=coefficients, minimum=constraint.minimum: (
                    values @ weights >= minimum
                )
            )
        if constraint.maximum is not None:
            optimizer.add_constraint(
                lambda weights, values=coefficients, maximum=constraint.maximum: (
                    values @ weights <= maximum
                )
            )
    try:
        raw_weights = optimizer.min_volatility()
    except (OptimizationError, ValueError) as exc:
        raise PortfolioOptimizerError("组合优化约束不可行，请放宽中性、权重或换手限制。") from exc
    weights = {asset_id: max(0.0, float(raw_weights[asset_id])) for asset_id in assets}
    total = sum(weights.values())
    if abs(total - 1.0) > NUMERICAL_TOLERANCE:
        raise PortfolioOptimizerError("优化器返回的权重之和无效。")
    variance = float(
        np.asarray([weights[asset_id] for asset_id in assets])
        @ matrix.to_numpy(dtype=float)
        @ np.asarray([weights[asset_id] for asset_id in assets])
    )
    turnover = 0.5 * sum(abs(weights[asset_id] - anchor_weights[asset_id]) for asset_id in assets)
    evidence = [
        _constraint_evidence(
            constraint=constraint,
            assets=assets,
            anchor_weights=anchor_weights,
            candidate_weights=weights,
        )
        for constraint in linear_constraints
    ]
    return PortfolioOptimizationResult(
        model_version=MODEL_VERSION,
        solver=SOLVER,
        solver_status="optimal",
        weights=weights,
        annualized_volatility=sqrt(max(variance, 0.0)),
        turnover=turnover,
        concentration_hhi=sum(weight * weight for weight in weights.values()),
        constraint_evidence=evidence,
    )


def _validate_inputs(
    *,
    covariance: dict[str, object],
    anchor_weights: dict[str, float],
    asset_bounds: dict[str, tuple[float, float]],
    max_turnover: float,
    l2_gamma: float,
    assets: list[str],
    risky_assets: list[str],
    linear_constraints: list[LinearConstraint],
) -> None:
    if not risky_assets:
        raise PortfolioOptimizerError("优化范围至少需要一个风险资产。")
    if set(anchor_weights) != set(assets) or set(asset_bounds) != set(assets):
        raise PortfolioOptimizerError("锚定权重、资产边界与优化证券集合不一致。")
    if abs(sum(anchor_weights.values()) - 1.0) > NUMERICAL_TOLERANCE:
        raise PortfolioOptimizerError("锚定权重之和必须等于 1。")
    if max_turnover < 0 or max_turnover > 1:
        raise PortfolioOptimizerError("最大换手率必须位于 0 到 1 之间。")
    if l2_gamma < 0:
        raise PortfolioOptimizerError("分散强度不能小于 0。")
    for asset_id in assets:
        weight = anchor_weights[asset_id]
        lower, upper = asset_bounds[asset_id]
        if not np.isfinite(weight) or weight < 0:
            raise PortfolioOptimizerError("锚定权重必须是有限的非负数。")
        if lower < 0 or upper > 1 or lower > upper:
            raise PortfolioOptimizerError(f"资产 {asset_id} 的权重边界无效。")
    if sum(lower for lower, _upper in asset_bounds.values()) > 1 + NUMERICAL_TOLERANCE:
        raise PortfolioOptimizerError("资产权重下限之和超过 1。")
    if sum(upper for _lower, upper in asset_bounds.values()) < 1 - NUMERICAL_TOLERANCE:
        raise PortfolioOptimizerError("资产权重上限之和不足 1。")
    if set(covariance) != set(risky_assets):
        raise PortfolioOptimizerError("协方差矩阵未完整覆盖目标组合证券。")
    for constraint in linear_constraints:
        unknown_assets = set(constraint.coefficients) - set(assets)
        if unknown_assets:
            raise PortfolioOptimizerError(f"约束 {constraint.code} 包含不在优化范围内的证券。")
        if (
            constraint.minimum is not None
            and constraint.maximum is not None
            and constraint.minimum > constraint.maximum
        ):
            raise PortfolioOptimizerError(f"约束 {constraint.code} 的上下限无效。")


def _covariance_frame(
    *,
    covariance: dict[str, object],
    risky_assets: list[str],
) -> pd.DataFrame:
    rows: dict[str, dict[str, float]] = {}
    try:
        for row_asset in risky_assets:
            raw_row = covariance[row_asset]
            if not isinstance(raw_row, dict):
                raise TypeError
            rows[row_asset] = {
                column_asset: float(raw_row[column_asset]) for column_asset in risky_assets
            }
        matrix = pd.DataFrame.from_dict(rows, orient="index").loc[
            risky_assets,
            risky_assets,
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise PortfolioOptimizerError("协方差矩阵结构无效。") from exc
    values = matrix.to_numpy(dtype=float)
    if not np.isfinite(values).all() or not np.allclose(values, values.T, atol=1e-10):
        raise PortfolioOptimizerError("协方差矩阵必须为有限的对称矩阵。")
    if float(np.linalg.eigvalsh(values).min()) < -1e-8:
        raise PortfolioOptimizerError("协方差矩阵不是半正定矩阵。")
    return matrix


def _constraint_evidence(
    *,
    constraint: LinearConstraint,
    assets: list[str],
    anchor_weights: dict[str, float],
    candidate_weights: dict[str, float],
) -> dict[str, object]:
    before = sum(
        constraint.coefficients.get(asset_id, 0.0) * anchor_weights[asset_id] for asset_id in assets
    )
    after = sum(
        constraint.coefficients.get(asset_id, 0.0) * candidate_weights[asset_id]
        for asset_id in assets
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
