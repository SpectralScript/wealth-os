from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

import numpy as np
import pandas as pd
from pypfopt.risk_models import CovarianceShrinkage

TRADING_DAYS_PER_YEAR = 252
NORMAL_VAR_95_Z = 1.6448536269514722
NORMAL_ES_95_MULTIPLIER = 2.0627128075074257
MODEL_VERSION = "pypfopt-ledoit-wolf-base-currency-v2"


class CovarianceRiskError(ValueError):
    """价格或权重不足以形成可信的协方差风险快照。"""


@dataclass(frozen=True)
class AssetRiskContribution:
    asset_id: str
    weight: float
    annualized_volatility: float
    variance_contribution: float


@dataclass(frozen=True)
class CovarianceRiskResult:
    model_version: str
    observation_count: int
    annualized_volatility: float
    daily_var_95: float
    daily_expected_shortfall_95: float
    concentration_hhi: float
    contributions: list[AssetRiskContribution]
    covariance: dict[str, dict[str, float]]
    correlation: dict[str, dict[str, float]]


@dataclass(frozen=True)
class ProjectedCovarianceRisk:
    annualized_volatility: float
    daily_var_95: float
    daily_expected_shortfall_95: float
    concentration_hhi: float


def project_covariance_risk(
    *,
    covariance: dict[str, object],
    weights: dict[str, float],
    total_equity: float,
) -> ProjectedCovarianceRisk:
    if total_equity <= 0:
        raise CovarianceRiskError("组合总权益必须大于 0。")
    columns = sorted(weights)
    if not columns:
        raise CovarianceRiskError("投影权重不能为空。")
    if any(not np.isfinite(weight) or weight < 0 for weight in weights.values()):
        raise CovarianceRiskError("投影权重必须是有限的非负数。")
    if sum(weights.values()) > 1.000001:
        raise CovarianceRiskError("投影风险资产权重合计不能超过 1。")
    if set(covariance) != set(columns):
        raise CovarianceRiskError("协方差矩阵未完整覆盖投影证券集合。")
    rows: dict[str, dict[str, object]] = {}
    for row in columns:
        raw_row = covariance.get(row)
        if not isinstance(raw_row, dict):
            raise CovarianceRiskError("协方差矩阵结构无效。")
        rows[row] = {str(key): value for key, value in raw_row.items()}
    try:
        matrix_values: list[list[float]] = [
            [
                float(rows[row][column])  # type: ignore[arg-type]
                for column in columns
            ]
            for row in columns
        ]
        matrix = np.asarray(matrix_values, dtype=np.float64)
    except (KeyError, TypeError, ValueError) as exc:
        raise CovarianceRiskError("协方差矩阵结构无效。") from exc
    if matrix.shape != (len(columns), len(columns)) or not np.isfinite(matrix).all():
        raise CovarianceRiskError("协方差矩阵包含无效数值。")
    ordered_weights = np.array([weights[column] for column in columns], dtype=float)
    portfolio_variance = float(ordered_weights @ matrix @ ordered_weights)
    if portfolio_variance < -1e-12 or not np.isfinite(portfolio_variance):
        raise CovarianceRiskError("协方差矩阵产生了无效的组合方差。")
    annualized_volatility = sqrt(max(portfolio_variance, 0.0))
    daily_volatility = annualized_volatility / sqrt(TRADING_DAYS_PER_YEAR)
    return ProjectedCovarianceRisk(
        annualized_volatility=annualized_volatility,
        daily_var_95=NORMAL_VAR_95_Z * daily_volatility * total_equity,
        daily_expected_shortfall_95=(NORMAL_ES_95_MULTIPLIER * daily_volatility * total_equity),
        concentration_hhi=float(np.square(ordered_weights).sum()),
    )


def calculate_covariance_risk(
    *,
    prices: pd.DataFrame,
    weights: dict[str, float],
    total_equity: float,
    minimum_observations: int = 60,
) -> CovarianceRiskResult:
    if total_equity <= 0:
        raise CovarianceRiskError("组合总权益必须大于 0。")
    if not weights:
        raise CovarianceRiskError("组合没有可计算协方差风险的持仓。")
    if set(prices.columns) != set(weights):
        raise CovarianceRiskError("价格矩阵与持仓权重的证券集合不一致。")
    normalized_prices = prices.loc[:, sorted(prices.columns)].copy()
    if normalized_prices.empty or normalized_prices.isna().any().any():
        raise CovarianceRiskError("价格矩阵必须完整对齐且不能包含空值。")
    if not np.isfinite(normalized_prices.to_numpy(dtype=float)).all():
        raise CovarianceRiskError("价格矩阵不能包含无穷值。")
    if (normalized_prices <= 0).any().any():
        raise CovarianceRiskError("价格矩阵必须全部大于 0。")
    observation_count = len(normalized_prices.index) - 1
    if observation_count < minimum_observations:
        raise CovarianceRiskError(f"协方差风险至少需要 {minimum_observations} 个共同收益观测。")
    ordered_weights = np.array(
        [weights[column] for column in normalized_prices.columns],
        dtype=float,
    )
    if not np.isfinite(ordered_weights).all() or (ordered_weights < 0).any():
        raise CovarianceRiskError("持仓权重必须是有限的非负数。")
    if ordered_weights.sum() > 1.000001:
        raise CovarianceRiskError("风险资产权重合计不能超过 1。")

    try:
        covariance_frame = CovarianceShrinkage(
            normalized_prices,
            frequency=TRADING_DAYS_PER_YEAR,
        ).ledoit_wolf()
    except (ArithmeticError, ValueError, np.linalg.LinAlgError) as exc:
        raise CovarianceRiskError("Ledoit–Wolf 协方差估计失败，请检查价格序列质量。") from exc
    covariance_matrix = covariance_frame.to_numpy(dtype=float)
    if not np.isfinite(covariance_matrix).all():
        raise CovarianceRiskError("协方差模型产生了非有限数值。")
    portfolio_variance = float(ordered_weights @ covariance_matrix @ ordered_weights)
    if portfolio_variance < 0 or not np.isfinite(portfolio_variance):
        raise CovarianceRiskError("协方差模型产生了无效的组合方差。")
    annualized_volatility = sqrt(max(portfolio_variance, 0.0))
    daily_volatility = annualized_volatility / sqrt(TRADING_DAYS_PER_YEAR)
    marginal_variance = covariance_matrix @ ordered_weights
    contributions = (
        ordered_weights * marginal_variance / portfolio_variance
        if portfolio_variance > 0
        else np.zeros_like(ordered_weights)
    )
    asset_volatility = np.sqrt(np.maximum(np.diag(covariance_matrix), 0.0))
    denominator = np.outer(asset_volatility, asset_volatility)
    correlation_matrix = np.divide(
        covariance_matrix,
        denominator,
        out=np.eye(len(asset_volatility)),
        where=denominator > 0,
    )
    columns = list(normalized_prices.columns)

    return CovarianceRiskResult(
        model_version=MODEL_VERSION,
        observation_count=observation_count,
        annualized_volatility=annualized_volatility,
        daily_var_95=NORMAL_VAR_95_Z * daily_volatility * total_equity,
        daily_expected_shortfall_95=(NORMAL_ES_95_MULTIPLIER * daily_volatility * total_equity),
        concentration_hhi=float(np.square(ordered_weights).sum()),
        contributions=[
            AssetRiskContribution(
                asset_id=asset_id,
                weight=float(ordered_weights[index]),
                annualized_volatility=float(asset_volatility[index]),
                variance_contribution=float(contributions[index]),
            )
            for index, asset_id in enumerate(columns)
        ],
        covariance=_matrix_to_nested_dict(columns, covariance_matrix),
        correlation=_matrix_to_nested_dict(columns, correlation_matrix),
    )


def _matrix_to_nested_dict(
    columns: list[str],
    matrix: np.ndarray,
) -> dict[str, dict[str, float]]:
    return {
        row_asset: {
            column_asset: float(matrix[row_index, column_index])
            for column_index, column_asset in enumerate(columns)
        }
        for row_index, row_asset in enumerate(columns)
    }
