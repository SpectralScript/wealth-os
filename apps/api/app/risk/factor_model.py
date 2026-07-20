from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import sqrt

import numpy as np
from sklearn.covariance import LedoitWolf

TRADING_DAYS_PER_YEAR = 252
FACTOR_RETURN_MODEL_VERSION = "categorical-controlled-wls-next-session-v3"
FACTOR_COVARIANCE_MODEL_VERSION = "ledoit-wolf-factor-returns-v2"
SPECIFIC_RISK_MODEL_VERSION = "bayesian-shrunk-residual-volatility-v1"


class FactorRiskModelError(ValueError):
    """历史横截面不足以形成可信、可解释的因子风险模型。"""


@dataclass(frozen=True)
class FactorCrossSection:
    exposure_date: date
    return_date: date
    exposures: dict[str, dict[str, float]]
    forward_returns: dict[str, float]
    weights: dict[str, float] | None = None
    categorical_controls: dict[str, dict[str, str]] | None = None
    # 兼容 v2 调用方；新代码应通过 categorical_controls["industry"] 传入。
    groups: dict[str, str] | None = None


@dataclass(frozen=True)
class FactorReturnObservation:
    exposure_date: date
    return_date: date
    factor_returns: dict[str, float]
    intercept: float
    cross_section_size: int
    r_squared: float
    residual_volatility: float
    industry_returns: dict[str, float]
    reference_industry: str | None
    control_returns: dict[str, dict[str, float]]
    reference_controls: dict[str, str]
    effective_sample_size: float
    specific_returns: dict[str, float]


@dataclass(frozen=True)
class FactorRiskModelResult:
    return_model_version: str
    covariance_model_version: str
    factor_codes: list[str]
    observation_count: int
    returns: list[FactorReturnObservation]
    annualized_expected_returns: dict[str, float]
    annualized_volatility: dict[str, float]
    covariance: dict[str, dict[str, float]]
    correlation: dict[str, dict[str, float]]
    regression_weight_scheme: str
    categorical_control_statuses: dict[str, str]
    categorical_control_schemes: dict[str, str]
    industry_control_status: str
    industry_classification_scheme: str | None
    specific_risk_model_version: str
    specific_risk_status: str
    annualized_specific_volatility: dict[str, float]
    specific_risk_observation_counts: dict[str, int]


@dataclass(frozen=True)
class FactorRiskContribution:
    factor_code: str
    exposure: float
    marginal_variance: float
    variance_contribution: float


@dataclass(frozen=True)
class ProjectedFactorRisk:
    annualized_volatility: float
    annualized_variance: float
    explained_variance_ratio: float | None
    contributions: list[FactorRiskContribution]


@dataclass(frozen=True)
class SpecificRiskContribution:
    instrument_id: str
    weight: float
    annualized_specific_volatility: float
    annualized_specific_variance: float
    specific_variance_contribution: float
    modeled_variance_contribution: float


@dataclass(frozen=True)
class ProjectedFactorSpecificRisk:
    factor_annualized_variance: float
    specific_annualized_variance: float
    modeled_annualized_variance: float
    specific_annualized_volatility: float
    modeled_annualized_volatility: float
    modeled_explained_variance_ratio: float | None
    specific_contributions: list[SpecificRiskContribution]


def estimate_factor_risk_model(
    *,
    cross_sections: list[FactorCrossSection],
    minimum_cross_section_size: int = 10,
    minimum_return_observations: int = 20,
    ridge_penalty: float = 1e-6,
    regression_weight_scheme: str = "equal",
    industry_classification_scheme: str | None = None,
    categorical_control_schemes: dict[str, str] | None = None,
    specific_risk_prior_observations: int = 20,
) -> FactorRiskModelResult:
    if minimum_cross_section_size < 3:
        raise FactorRiskModelError("因子收益横截面最少不能低于 3 只证券。")
    if minimum_return_observations < 2:
        raise FactorRiskModelError("因子协方差至少需要 2 个收益观测。")
    if ridge_penalty < 0 or not np.isfinite(ridge_penalty):
        raise FactorRiskModelError("岭回归惩罚项必须是有限的非负数。")
    if specific_risk_prior_observations < 1:
        raise FactorRiskModelError("特异风险先验观测数必须大于 0。")
    if not cross_sections:
        raise FactorRiskModelError("没有带下一交易日收益标签的历史因子横截面。")

    observations: list[FactorReturnObservation] = []
    expected_factor_codes: list[str] | None = None
    seen_return_dates: set[date] = set()
    for cross_section in sorted(
        cross_sections,
        key=lambda item: (item.return_date, item.exposure_date),
    ):
        if cross_section.return_date <= cross_section.exposure_date:
            raise FactorRiskModelError("因子收益日期必须晚于载荷日期。")
        if cross_section.return_date in seen_return_dates:
            raise FactorRiskModelError("因子收益历史存在重复收益日期。")
        seen_return_dates.add(cross_section.return_date)
        instrument_ids = sorted(set(cross_section.exposures) & set(cross_section.forward_returns))
        if not instrument_ids:
            continue
        factor_codes = sorted(
            {
                factor_code
                for instrument_id in instrument_ids
                for factor_code in cross_section.exposures[instrument_id]
            }
        )
        if expected_factor_codes is None:
            expected_factor_codes = factor_codes
        elif factor_codes != expected_factor_codes:
            raise FactorRiskModelError("历史横截面的因子目录不一致。")
        assert expected_factor_codes is not None
        if any(
            set(cross_section.exposures[instrument_id]) != set(expected_factor_codes)
            for instrument_id in instrument_ids
        ):
            raise FactorRiskModelError("历史横截面存在证券因子载荷缺口。")
        raw_weights = (
            np.ones(len(instrument_ids), dtype=np.float64)
            if cross_section.weights is None
            else np.asarray(
                [
                    cross_section.weights.get(instrument_id, np.nan)
                    for instrument_id in instrument_ids
                ],
                dtype=np.float64,
            )
        )
        if not np.isfinite(raw_weights).all() or (raw_weights <= 0).any():
            raise FactorRiskModelError("截面回归权重必须是有限正数且覆盖全部证券。")
        weights = raw_weights / raw_weights.mean()
        controls = {
            str(control_code): {
                str(instrument_id): str(label) for instrument_id, label in assignments.items()
            }
            for control_code, assignments in (cross_section.categorical_controls or {}).items()
        }
        if cross_section.groups is not None:
            if "industry" in controls and controls["industry"] != cross_section.groups:
                raise FactorRiskModelError("行业控制同时使用了不一致的新旧输入契约。")
            controls["industry"] = {
                str(instrument_id): str(label)
                for instrument_id, label in cross_section.groups.items()
            }
        for control_code, assignments in controls.items():
            if not control_code.strip():
                raise FactorRiskModelError("分类控制代码不能为空。")
            if any(not assignments.get(instrument_id) for instrument_id in instrument_ids):
                raise FactorRiskModelError(f"分类控制 {control_code} 必须覆盖横截面的全部证券。")

        factor_matrix = np.asarray(
            [
                [
                    cross_section.exposures[instrument_id][factor_code]
                    for factor_code in expected_factor_codes
                ]
                for instrument_id in instrument_ids
            ],
            dtype=np.float64,
        )
        realized_returns = np.asarray(
            [cross_section.forward_returns[instrument_id] for instrument_id in instrument_ids],
            dtype=np.float64,
        )
        if not np.isfinite(factor_matrix).all() or not np.isfinite(realized_returns).all():
            raise FactorRiskModelError("因子收益回归输入包含非有限数值。")
        control_categories = {
            control_code: sorted({assignments[instrument_id] for instrument_id in instrument_ids})
            for control_code, assignments in sorted(controls.items())
        }
        for control_code, categories in control_categories.items():
            category_counts = {
                category: sum(
                    controls[control_code][instrument_id] == category
                    for instrument_id in instrument_ids
                )
                for category in categories
            }
            if len(categories) < 2:
                raise FactorRiskModelError(f"分类控制 {control_code} 至少需要两个类别。")
            if min(category_counts.values()) < 2:
                raise FactorRiskModelError(f"分类控制 {control_code} 的每个类别至少需要两只证券。")
        reference_controls = {
            control_code: categories[0] for control_code, categories in control_categories.items()
        }
        control_design_columns = [
            (control_code, category)
            for control_code, categories in control_categories.items()
            for category in categories[1:]
        ]
        required_size = max(
            minimum_cross_section_size,
            1 + len(expected_factor_codes) + len(control_design_columns) + 2,
        )
        if len(instrument_ids) < required_size:
            raise FactorRiskModelError(
                f"{cross_section.exposure_date.isoformat()} 横截面只有 "
                f"{len(instrument_ids)} 只证券，含分类控制的因子收益回归"
                f"至少需要 {required_size} 只。"
            )
        control_matrix = (
            np.asarray(
                [
                    [
                        1.0 if controls[control_code][instrument_id] == category else 0.0
                        for control_code, category in control_design_columns
                    ]
                    for instrument_id in instrument_ids
                ],
                dtype=np.float64,
            )
            if control_design_columns
            else np.empty((len(instrument_ids), 0), dtype=np.float64)
        )
        design = np.column_stack(
            [
                np.ones(len(instrument_ids), dtype=np.float64),
                factor_matrix,
                control_matrix,
            ]
        )
        penalty = np.eye(design.shape[1], dtype=np.float64) * ridge_penalty
        penalty[0, 0] = 0.0
        square_root_weights = np.sqrt(weights)
        weighted_design = design * square_root_weights[:, None]
        weighted_returns = realized_returns * square_root_weights
        try:
            coefficients = np.linalg.solve(
                weighted_design.T @ weighted_design + penalty,
                weighted_design.T @ weighted_returns,
            )
        except np.linalg.LinAlgError as exc:
            raise FactorRiskModelError(
                f"{cross_section.exposure_date.isoformat()} 因子收益回归矩阵不可逆。"
            ) from exc
        fitted = design @ coefficients
        residuals = realized_returns - fitted
        weighted_mean = float(np.average(realized_returns, weights=weights))
        total_sum_squares = float((weights * np.square(realized_returns - weighted_mean)).sum())
        residual_sum_squares = float((weights * np.square(residuals)).sum())
        r_squared = (
            0.0 if total_sum_squares <= 1e-18 else 1.0 - residual_sum_squares / total_sum_squares
        )
        control_returns: dict[str, dict[str, float]] = {}
        adjusted_intercept = float(coefficients[0])
        coefficient_offset = 1 + len(expected_factor_codes)
        for control_code, categories in control_categories.items():
            reference_category = reference_controls[control_code]
            design_categories = categories[1:]
            raw_control_returns = {reference_category: 0.0}
            for category in design_categories:
                column_index = control_design_columns.index((control_code, category))
                raw_control_returns[category] = float(
                    coefficients[coefficient_offset + column_index]
                )
            category_weight = {
                category: float(
                    sum(
                        weights[index]
                        for index, instrument_id in enumerate(instrument_ids)
                        if controls[control_code][instrument_id] == category
                    )
                )
                for category in categories
            }
            control_mean = sum(
                category_weight[category] * raw_control_returns[category] for category in categories
            ) / sum(category_weight.values())
            control_returns[control_code] = {
                category: raw_control_returns[category] - control_mean for category in categories
            }
            adjusted_intercept += control_mean
        industry_returns = control_returns.get("industry", {})
        reference_industry = reference_controls.get("industry")
        observations.append(
            FactorReturnObservation(
                exposure_date=cross_section.exposure_date,
                return_date=cross_section.return_date,
                factor_returns={
                    factor_code: float(coefficients[index + 1])
                    for index, factor_code in enumerate(expected_factor_codes)
                },
                intercept=adjusted_intercept,
                cross_section_size=len(instrument_ids),
                r_squared=float(r_squared),
                residual_volatility=float(sqrt(residual_sum_squares / weights.sum())),
                industry_returns=industry_returns,
                reference_industry=reference_industry,
                control_returns=control_returns,
                reference_controls=reference_controls,
                effective_sample_size=float(weights.sum() ** 2 / np.square(weights).sum()),
                specific_returns={
                    instrument_id: float(residuals[index])
                    for index, instrument_id in enumerate(instrument_ids)
                },
            )
        )

    if expected_factor_codes is None or not observations:
        raise FactorRiskModelError("没有可用于回归的完整因子横截面。")
    if len(observations) < minimum_return_observations:
        raise FactorRiskModelError(
            f"因子收益观测只有 {len(observations)} 个，"
            f"协方差至少需要 {minimum_return_observations} 个。"
        )
    return_matrix = np.asarray(
        [
            [observation.factor_returns[factor_code] for factor_code in expected_factor_codes]
            for observation in observations
        ],
        dtype=np.float64,
    )
    try:
        covariance_matrix = (
            LedoitWolf(assume_centered=False).fit(return_matrix).covariance_ * TRADING_DAYS_PER_YEAR
        )
    except (ArithmeticError, ValueError, np.linalg.LinAlgError) as exc:
        raise FactorRiskModelError("Ledoit–Wolf 因子协方差估计失败。") from exc
    if not np.isfinite(covariance_matrix).all():
        raise FactorRiskModelError("因子协方差包含非有限数值。")
    factor_volatility = np.sqrt(np.maximum(np.diag(covariance_matrix), 0.0))
    denominator = np.outer(factor_volatility, factor_volatility)
    correlation_matrix = np.divide(
        covariance_matrix,
        denominator,
        out=np.eye(len(factor_volatility)),
        where=denominator > 0,
    )
    annualized_mean = return_matrix.mean(axis=0) * TRADING_DAYS_PER_YEAR
    residual_history: dict[str, list[float]] = {}
    for observation in observations:
        for instrument_id, residual in observation.specific_returns.items():
            residual_history.setdefault(instrument_id, []).append(residual)
    eligible_residual_variance = {
        instrument_id: float(np.var(values, ddof=1))
        for instrument_id, values in residual_history.items()
        if len(values) >= minimum_return_observations
    }
    prior_variance = (
        float(np.median(list(eligible_residual_variance.values())))
        if eligible_residual_variance
        else 0.0
    )
    annualized_specific_volatility = {
        instrument_id: float(
            sqrt(
                max(
                    (
                        len(residual_history[instrument_id]) * variance
                        + specific_risk_prior_observations * prior_variance
                    )
                    / (len(residual_history[instrument_id]) + specific_risk_prior_observations),
                    0.0,
                )
                * TRADING_DAYS_PER_YEAR
            )
        )
        for instrument_id, variance in eligible_residual_variance.items()
    }
    expected_control_schemes = {
        str(code): str(scheme)
        for code, scheme in (categorical_control_schemes or {}).items()
        if str(code).strip() and str(scheme).strip()
    }
    if industry_classification_scheme is not None and "industry" not in expected_control_schemes:
        expected_control_schemes["industry"] = industry_classification_scheme
    observed_control_codes = {
        control_code for observation in observations for control_code in observation.control_returns
    }
    control_statuses = {
        control_code: (
            "ready"
            if all(control_code in observation.control_returns for observation in observations)
            else "not_available"
        )
        for control_code in sorted(observed_control_codes | set(expected_control_schemes))
    }
    return FactorRiskModelResult(
        return_model_version=FACTOR_RETURN_MODEL_VERSION,
        covariance_model_version=FACTOR_COVARIANCE_MODEL_VERSION,
        factor_codes=expected_factor_codes,
        observation_count=len(observations),
        returns=observations,
        annualized_expected_returns={
            factor_code: float(annualized_mean[index])
            for index, factor_code in enumerate(expected_factor_codes)
        },
        annualized_volatility={
            factor_code: float(factor_volatility[index])
            for index, factor_code in enumerate(expected_factor_codes)
        },
        covariance=_matrix_to_nested_dict(expected_factor_codes, covariance_matrix),
        correlation=_matrix_to_nested_dict(expected_factor_codes, correlation_matrix),
        regression_weight_scheme=regression_weight_scheme,
        categorical_control_statuses=control_statuses,
        categorical_control_schemes={
            control_code: expected_control_schemes[control_code]
            for control_code, status in control_statuses.items()
            if status == "ready" and control_code in expected_control_schemes
        },
        industry_control_status=(
            "ready" if control_statuses.get("industry") == "ready" else "insufficient"
        ),
        industry_classification_scheme=(
            expected_control_schemes.get("industry")
            if control_statuses.get("industry") == "ready"
            else None
        ),
        specific_risk_model_version=SPECIFIC_RISK_MODEL_VERSION,
        specific_risk_status=("ready" if annualized_specific_volatility else "insufficient"),
        annualized_specific_volatility=annualized_specific_volatility,
        specific_risk_observation_counts={
            instrument_id: len(values) for instrument_id, values in sorted(residual_history.items())
        },
    )


def project_factor_risk(
    *,
    covariance: dict[str, object],
    exposures: dict[str, float],
    total_annualized_variance: float | None = None,
) -> ProjectedFactorRisk:
    factor_codes = sorted(exposures)
    if not factor_codes:
        raise FactorRiskModelError("组合因子暴露不能为空。")
    if any(not np.isfinite(value) for value in exposures.values()):
        raise FactorRiskModelError("组合因子暴露必须是有限数值。")
    rows: dict[str, dict[str, object]] = {}
    for factor_code in factor_codes:
        raw_row = covariance.get(factor_code)
        if not isinstance(raw_row, dict):
            raise FactorRiskModelError("因子协方差未完整覆盖组合因子目录。")
        rows[factor_code] = {str(key): value for key, value in raw_row.items()}
    try:
        matrix = np.asarray(
            [
                [float(rows[row][column]) for column in factor_codes]  # type: ignore[arg-type]
                for row in factor_codes
            ],
            dtype=np.float64,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise FactorRiskModelError("因子协方差矩阵结构无效。") from exc
    if matrix.shape != (len(factor_codes), len(factor_codes)):
        raise FactorRiskModelError("因子协方差矩阵维度无效。")
    if not np.isfinite(matrix).all() or not np.allclose(matrix, matrix.T, atol=1e-10):
        raise FactorRiskModelError("因子协方差矩阵必须是有限的对称矩阵。")
    exposure_vector = np.asarray(
        [exposures[factor_code] for factor_code in factor_codes],
        dtype=np.float64,
    )
    marginal_variance = matrix @ exposure_vector
    annualized_variance = float(exposure_vector @ marginal_variance)
    if annualized_variance < -1e-12 or not np.isfinite(annualized_variance):
        raise FactorRiskModelError("因子协方差产生了无效的组合方差。")
    annualized_variance = max(annualized_variance, 0.0)
    contribution_shares = (
        exposure_vector * marginal_variance / annualized_variance
        if annualized_variance > 0
        else np.zeros_like(exposure_vector)
    )
    explained_ratio = None
    if total_annualized_variance is not None:
        if total_annualized_variance < 0 or not np.isfinite(total_annualized_variance):
            raise FactorRiskModelError("总组合方差必须是有限的非负数。")
        explained_ratio = (
            0.0
            if total_annualized_variance == 0
            else annualized_variance / total_annualized_variance
        )
    return ProjectedFactorRisk(
        annualized_volatility=sqrt(annualized_variance),
        annualized_variance=annualized_variance,
        explained_variance_ratio=explained_ratio,
        contributions=[
            FactorRiskContribution(
                factor_code=factor_code,
                exposure=float(exposure_vector[index]),
                marginal_variance=float(marginal_variance[index]),
                variance_contribution=float(contribution_shares[index]),
            )
            for index, factor_code in enumerate(factor_codes)
        ],
    )


def project_factor_specific_risk(
    *,
    factor_annualized_variance: float,
    specific_annualized_volatility: dict[str, float],
    instrument_weights: dict[str, float],
    total_annualized_variance: float | None = None,
) -> ProjectedFactorSpecificRisk:
    if factor_annualized_variance < 0 or not np.isfinite(factor_annualized_variance):
        raise FactorRiskModelError("因子年化方差必须是有限的非负数。")
    if set(instrument_weights) - set(specific_annualized_volatility):
        raise FactorRiskModelError("特异风险未完整覆盖目标组合证券。")
    if any(not np.isfinite(weight) or weight < 0 for weight in instrument_weights.values()):
        raise FactorRiskModelError("目标证券权重必须是有限的非负数。")
    if any(
        not np.isfinite(volatility) or volatility < 0
        for volatility in specific_annualized_volatility.values()
    ):
        raise FactorRiskModelError("证券特异波动率必须是有限的非负数。")
    specific_variances = {
        instrument_id: (
            instrument_weights[instrument_id] ** 2
            * specific_annualized_volatility[instrument_id] ** 2
        )
        for instrument_id in instrument_weights
    }
    specific_variance = float(sum(specific_variances.values()))
    modeled_variance = factor_annualized_variance + specific_variance
    explained_ratio = None
    if total_annualized_variance is not None:
        if total_annualized_variance < 0 or not np.isfinite(total_annualized_variance):
            raise FactorRiskModelError("总组合方差必须是有限的非负数。")
        explained_ratio = (
            0.0 if total_annualized_variance == 0 else modeled_variance / total_annualized_variance
        )
    return ProjectedFactorSpecificRisk(
        factor_annualized_variance=factor_annualized_variance,
        specific_annualized_variance=specific_variance,
        modeled_annualized_variance=modeled_variance,
        specific_annualized_volatility=sqrt(specific_variance),
        modeled_annualized_volatility=sqrt(modeled_variance),
        modeled_explained_variance_ratio=explained_ratio,
        specific_contributions=[
            SpecificRiskContribution(
                instrument_id=instrument_id,
                weight=instrument_weights[instrument_id],
                annualized_specific_volatility=(specific_annualized_volatility[instrument_id]),
                annualized_specific_variance=specific_variances[instrument_id],
                specific_variance_contribution=(
                    0.0
                    if specific_variance == 0
                    else specific_variances[instrument_id] / specific_variance
                ),
                modeled_variance_contribution=(
                    0.0
                    if modeled_variance == 0
                    else specific_variances[instrument_id] / modeled_variance
                ),
            )
            for instrument_id in sorted(instrument_weights)
        ],
    )


def _matrix_to_nested_dict(
    columns: list[str],
    matrix: np.ndarray,
) -> dict[str, dict[str, float]]:
    return {
        row: {
            column: float(matrix[row_index, column_index])
            for column_index, column in enumerate(columns)
        }
        for row_index, row in enumerate(columns)
    }
