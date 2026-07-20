from __future__ import annotations

import hashlib
from dataclasses import dataclass
from math import ceil, sqrt

import numpy as np
import pandas as pd

MODEL_VERSION = "student-t-and-block-bootstrap-forward-scenarios-v1"
TRADING_DAYS_PER_YEAR = 252
DEFAULT_HORIZON_DAYS = 20
DEFAULT_PATHS_PER_ENGINE = 10_000
DEFAULT_BLOCK_LENGTH = 5
DEFAULT_STUDENT_T_DEGREES_OF_FREEDOM = 7


class ForwardScenarioRiskError(ValueError):
    """价格、权重或模型参数不足以形成可复现的前瞻情景风险。"""


@dataclass(frozen=True)
class ForwardScenarioEngineResult:
    engine: str
    path_count: int
    probability_of_loss: float
    probability_of_loss_over_5_percent: float
    probability_of_loss_over_10_percent: float
    median_return: float
    return_5_percentile: float
    return_1_percentile: float
    var_95: float
    expected_shortfall_95: float
    var_99: float
    expected_shortfall_99: float
    maximum_drawdown_95: float
    maximum_drawdown_99: float
    scenarios: list[dict[str, object]]


@dataclass(frozen=True)
class ForwardScenarioRiskResult:
    model_version: str
    horizon_days: int
    paths_per_engine: int
    total_path_count: int
    block_length: int
    student_t_degrees_of_freedom: int
    drift_assumption: str
    return_semantics: str
    seed: int
    engines: list[ForwardScenarioEngineResult]
    conservative: dict[str, object]


def calculate_forward_scenario_risk(
    *,
    prices: pd.DataFrame,
    weights: dict[str, float],
    annualized_covariance: dict[str, dict[str, float]],
    total_equity: float,
    minimum_observations: int = 60,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
    paths_per_engine: int = DEFAULT_PATHS_PER_ENGINE,
    block_length: int = DEFAULT_BLOCK_LENGTH,
    student_t_degrees_of_freedom: int = (DEFAULT_STUDENT_T_DEGREES_OF_FREEDOM),
) -> ForwardScenarioRiskResult:
    normalized_prices, ordered_weights = _validate_inputs(
        prices=prices,
        weights=weights,
        total_equity=total_equity,
        minimum_observations=minimum_observations,
        horizon_days=horizon_days,
        paths_per_engine=paths_per_engine,
        block_length=block_length,
        student_t_degrees_of_freedom=student_t_degrees_of_freedom,
    )
    columns = list(normalized_prices.columns)
    covariance = _covariance_matrix(
        annualized_covariance=annualized_covariance,
        columns=columns,
    )
    annualized_variance = float(ordered_weights @ covariance @ ordered_weights)
    if annualized_variance < -1e-12 or not np.isfinite(annualized_variance):
        raise ForwardScenarioRiskError("协方差矩阵产生了无效的组合方差。")
    daily_volatility = sqrt(max(annualized_variance, 0.0)) / sqrt(TRADING_DAYS_PER_YEAR)
    asset_returns = normalized_prices.pct_change().dropna()
    portfolio_returns = asset_returns.to_numpy(dtype=np.float64) @ ordered_weights
    portfolio_returns = portfolio_returns - float(portfolio_returns.mean())
    seed = _deterministic_seed(
        normalized_prices=normalized_prices,
        ordered_weights=ordered_weights,
        horizon_days=horizon_days,
        paths_per_engine=paths_per_engine,
        block_length=block_length,
        student_t_degrees_of_freedom=student_t_degrees_of_freedom,
    )
    seed_sequence = np.random.SeedSequence(seed)
    student_seed, bootstrap_seed = seed_sequence.spawn(2)
    student_paths = _student_t_paths(
        rng=np.random.default_rng(student_seed),
        daily_volatility=daily_volatility,
        horizon_days=horizon_days,
        path_count=paths_per_engine,
        degrees_of_freedom=student_t_degrees_of_freedom,
    )
    bootstrap_paths = _moving_block_bootstrap_paths(
        rng=np.random.default_rng(bootstrap_seed),
        returns=portfolio_returns,
        horizon_days=horizon_days,
        path_count=paths_per_engine,
        block_length=block_length,
    )
    engines = [
        _summarize_engine(
            engine="student_t",
            paths=student_paths,
            total_equity=total_equity,
        ),
        _summarize_engine(
            engine="moving_block_bootstrap",
            paths=bootstrap_paths,
            total_equity=total_equity,
        ),
    ]
    conservative = _conservative_envelope(engines, total_equity=total_equity)
    return ForwardScenarioRiskResult(
        model_version=MODEL_VERSION,
        horizon_days=horizon_days,
        paths_per_engine=paths_per_engine,
        total_path_count=paths_per_engine * len(engines),
        block_length=block_length,
        student_t_degrees_of_freedom=student_t_degrees_of_freedom,
        drift_assumption="zero_daily_drift",
        return_semantics="fixed_weights_daily_rebalanced",
        seed=seed,
        engines=engines,
        conservative=conservative,
    )


def forward_scenario_risk_payload(
    result: ForwardScenarioRiskResult,
) -> dict[str, object]:
    return {
        "model_version": result.model_version,
        "horizon_days": result.horizon_days,
        "paths_per_engine": result.paths_per_engine,
        "total_path_count": result.total_path_count,
        "block_length": result.block_length,
        "student_t_degrees_of_freedom": (result.student_t_degrees_of_freedom),
        "drift_assumption": result.drift_assumption,
        "return_semantics": result.return_semantics,
        "seed": result.seed,
        "engines": [
            {
                "engine": engine.engine,
                "path_count": engine.path_count,
                "probability_of_loss": engine.probability_of_loss,
                "probability_of_loss_over_5_percent": (engine.probability_of_loss_over_5_percent),
                "probability_of_loss_over_10_percent": (engine.probability_of_loss_over_10_percent),
                "median_return": engine.median_return,
                "return_5_percentile": engine.return_5_percentile,
                "return_1_percentile": engine.return_1_percentile,
                "var_95": engine.var_95,
                "expected_shortfall_95": engine.expected_shortfall_95,
                "var_99": engine.var_99,
                "expected_shortfall_99": engine.expected_shortfall_99,
                "maximum_drawdown_95": engine.maximum_drawdown_95,
                "maximum_drawdown_99": engine.maximum_drawdown_99,
                "scenarios": engine.scenarios,
            }
            for engine in result.engines
        ],
        "conservative": result.conservative,
    }


def _validate_inputs(
    *,
    prices: pd.DataFrame,
    weights: dict[str, float],
    total_equity: float,
    minimum_observations: int,
    horizon_days: int,
    paths_per_engine: int,
    block_length: int,
    student_t_degrees_of_freedom: int,
) -> tuple[pd.DataFrame, np.ndarray]:
    if total_equity <= 0:
        raise ForwardScenarioRiskError("组合总权益必须大于 0。")
    if not weights or set(prices.columns) != set(weights):
        raise ForwardScenarioRiskError("价格矩阵与情景权重的证券集合不一致。")
    normalized = prices.loc[:, sorted(prices.columns)].copy()
    if (
        normalized.empty
        or normalized.isna().any().any()
        or not np.isfinite(normalized.to_numpy(dtype=float)).all()
        or (normalized <= 0).any().any()
    ):
        raise ForwardScenarioRiskError("情景价格矩阵必须完整、有限且全部大于 0。")
    if len(normalized.index) - 1 < minimum_observations:
        raise ForwardScenarioRiskError(f"前瞻情景至少需要 {minimum_observations} 个共同收益观测。")
    ordered_weights = np.asarray(
        [weights[column] for column in normalized.columns],
        dtype=np.float64,
    )
    if (
        not np.isfinite(ordered_weights).all()
        or (ordered_weights < 0).any()
        or ordered_weights.sum() > 1.000001
    ):
        raise ForwardScenarioRiskError("情景权重必须是有限非负数且合计不超过 1。")
    if not 5 <= horizon_days <= 252:
        raise ForwardScenarioRiskError("前瞻情景期限必须介于 5 至 252 个交易日。")
    if not 1_000 <= paths_per_engine <= 100_000:
        raise ForwardScenarioRiskError("每个情景引擎路径数必须介于 1,000 至 100,000。")
    if not 2 <= block_length <= min(horizon_days, len(normalized.index) - 1):
        raise ForwardScenarioRiskError("事件簇区块长度与历史窗口不匹配。")
    if student_t_degrees_of_freedom <= 2:
        raise ForwardScenarioRiskError("Student-t 自由度必须大于 2。")
    return normalized, ordered_weights


def _covariance_matrix(
    *,
    annualized_covariance: dict[str, dict[str, float]],
    columns: list[str],
) -> np.ndarray:
    if set(annualized_covariance) != set(columns):
        raise ForwardScenarioRiskError("协方差矩阵未完整覆盖情景证券集合。")
    try:
        matrix = np.asarray(
            [[annualized_covariance[row][column] for column in columns] for row in columns],
            dtype=np.float64,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ForwardScenarioRiskError("协方差矩阵结构无效。") from exc
    if matrix.shape != (len(columns), len(columns)) or not np.isfinite(matrix).all():
        raise ForwardScenarioRiskError("协方差矩阵包含无效数值。")
    return matrix


def _deterministic_seed(
    *,
    normalized_prices: pd.DataFrame,
    ordered_weights: np.ndarray,
    horizon_days: int,
    paths_per_engine: int,
    block_length: int,
    student_t_degrees_of_freedom: int,
) -> int:
    digest = hashlib.sha256()
    digest.update("|".join(map(str, normalized_prices.columns)).encode())
    digest.update("|".join(map(str, normalized_prices.index)).encode())
    digest.update(normalized_prices.to_numpy(dtype=np.float64).tobytes())
    digest.update(ordered_weights.tobytes())
    digest.update(
        (
            f"{horizon_days}:{paths_per_engine}:{block_length}:{student_t_degrees_of_freedom}"
        ).encode()
    )
    return int.from_bytes(digest.digest()[:8], "big") % (2**32 - 1)


def _student_t_paths(
    *,
    rng: np.random.Generator,
    daily_volatility: float,
    horizon_days: int,
    path_count: int,
    degrees_of_freedom: int,
) -> np.ndarray:
    variance_scale = sqrt((degrees_of_freedom - 2) / degrees_of_freedom)
    paths = (
        rng.standard_t(
            degrees_of_freedom,
            size=(path_count, horizon_days),
        )
        * variance_scale
        * daily_volatility
    )
    return np.clip(paths, -0.999, None)


def _moving_block_bootstrap_paths(
    *,
    rng: np.random.Generator,
    returns: np.ndarray,
    horizon_days: int,
    path_count: int,
    block_length: int,
) -> np.ndarray:
    block_count = ceil(horizon_days / block_length)
    starts = rng.integers(
        0,
        len(returns),
        size=(path_count, block_count),
    )
    offsets = np.arange(block_length)
    indices = (starts[:, :, None] + offsets) % len(returns)
    paths = returns[indices].reshape(path_count, block_count * block_length)
    return np.asarray(
        np.clip(paths[:, :horizon_days], -0.999, None),
        dtype=np.float64,
    )


def _summarize_engine(
    *,
    engine: str,
    paths: np.ndarray,
    total_equity: float,
) -> ForwardScenarioEngineResult:
    wealth = np.cumprod(1.0 + paths, axis=1)
    terminal_returns = wealth[:, -1] - 1.0
    running_max = np.maximum.accumulate(
        np.concatenate(
            [np.ones((len(paths), 1), dtype=np.float64), wealth],
            axis=1,
        ),
        axis=1,
    )[:, 1:]
    drawdowns = 1.0 - wealth / running_max
    maximum_drawdowns = drawdowns.max(axis=1)
    losses = np.maximum(-terminal_returns * total_equity, 0.0)
    var_95 = _quantile(losses, 0.95)
    var_99 = _quantile(losses, 0.99)
    expected_shortfall_95 = _tail_mean(losses, var_95)
    expected_shortfall_99 = _tail_mean(losses, var_99)
    scenarios = _representative_scenarios(
        engine=engine,
        paths=paths,
        wealth=wealth,
        terminal_returns=terminal_returns,
        maximum_drawdowns=maximum_drawdowns,
        total_equity=total_equity,
    )
    return ForwardScenarioEngineResult(
        engine=engine,
        path_count=len(paths),
        probability_of_loss=float(np.mean(terminal_returns < 0)),
        probability_of_loss_over_5_percent=float(np.mean(terminal_returns <= -0.05)),
        probability_of_loss_over_10_percent=float(np.mean(terminal_returns <= -0.10)),
        median_return=float(np.median(terminal_returns)),
        return_5_percentile=_quantile(terminal_returns, 0.05),
        return_1_percentile=_quantile(terminal_returns, 0.01),
        var_95=var_95,
        expected_shortfall_95=expected_shortfall_95,
        var_99=var_99,
        expected_shortfall_99=expected_shortfall_99,
        maximum_drawdown_95=_quantile(maximum_drawdowns, 0.95),
        maximum_drawdown_99=_quantile(maximum_drawdowns, 0.99),
        scenarios=scenarios,
    )


def _representative_scenarios(
    *,
    engine: str,
    paths: np.ndarray,
    wealth: np.ndarray,
    terminal_returns: np.ndarray,
    maximum_drawdowns: np.ndarray,
    total_equity: float,
) -> list[dict[str, object]]:
    candidates = [
        ("worst_terminal", int(np.argmin(terminal_returns))),
        ("worst_drawdown", int(np.argmax(maximum_drawdowns))),
    ]
    output: list[dict[str, object]] = []
    seen: set[int] = set()
    for scenario_type, path_id in candidates:
        if path_id in seen:
            continue
        seen.add(path_id)
        output.append(
            {
                "scenario_type": scenario_type,
                "path_id": path_id,
                "engine": engine,
                "horizon_return": float(terminal_returns[path_id]),
                "loss_amount": float(max(-terminal_returns[path_id] * total_equity, 0.0)),
                "maximum_drawdown": float(maximum_drawdowns[path_id]),
                "daily_returns": [float(value) for value in paths[path_id].tolist()],
                "cumulative_returns": [float(value - 1.0) for value in wealth[path_id].tolist()],
            }
        )
    return output


def _conservative_envelope(
    engines: list[ForwardScenarioEngineResult],
    *,
    total_equity: float,
) -> dict[str, object]:
    selected_95 = max(engines, key=lambda item: item.expected_shortfall_95)
    selected_99 = max(engines, key=lambda item: item.expected_shortfall_99)
    var_95 = max(engine.var_95 for engine in engines)
    expected_shortfall_95 = max(engine.expected_shortfall_95 for engine in engines)
    var_99 = max(engine.var_99 for engine in engines)
    expected_shortfall_99 = max(engine.expected_shortfall_99 for engine in engines)
    return {
        "var_95": var_95,
        "expected_shortfall_95": expected_shortfall_95,
        "var_99": var_99,
        "expected_shortfall_99": expected_shortfall_99,
        "var_95_ratio": var_95 / total_equity,
        "expected_shortfall_95_ratio": expected_shortfall_95 / total_equity,
        "var_99_ratio": var_99 / total_equity,
        "expected_shortfall_99_ratio": expected_shortfall_99 / total_equity,
        "probability_of_loss": max(engine.probability_of_loss for engine in engines),
        "probability_of_loss_over_5_percent": max(
            engine.probability_of_loss_over_5_percent for engine in engines
        ),
        "probability_of_loss_over_10_percent": max(
            engine.probability_of_loss_over_10_percent for engine in engines
        ),
        "maximum_drawdown_95": max(engine.maximum_drawdown_95 for engine in engines),
        "maximum_drawdown_99": max(engine.maximum_drawdown_99 for engine in engines),
        "selected_engine_95": selected_95.engine,
        "selected_engine_99": selected_99.engine,
    }


def _quantile(values: np.ndarray, probability: float) -> float:
    return float(np.quantile(values, probability))


def _tail_mean(losses: np.ndarray, threshold: float) -> float:
    tail = losses[losses >= threshold]
    return float(tail.mean()) if len(tail) else threshold
