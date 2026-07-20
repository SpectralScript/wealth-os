from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from math import ceil
from typing import cast

import numpy as np
import pandas as pd

MODEL_VERSION = "fixed-weight-historical-simulation-95-v1"
CONFIDENCE_LEVEL = 0.95
MAX_SCENARIOS = 5


class HistoricalSimulationError(ValueError):
    """价格或权重不足以形成可信的历史模拟尾部风险。"""


@dataclass(frozen=True)
class HistoricalTailRiskResult:
    model_version: str
    observation_count: int
    tail_observation_count: int
    historical_var_95: float
    historical_expected_shortfall_95: float
    worst_daily_return: float
    worst_daily_loss: float
    worst_date: date
    skewness: float | None
    excess_kurtosis: float | None
    maximum_drawdown: float
    maximum_drawdown_loss: float
    drawdown_peak_date: date
    drawdown_trough_date: date
    scenarios: list[dict[str, object]]


def calculate_historical_tail_risk(
    *,
    prices: pd.DataFrame,
    weights: dict[str, float],
    total_equity: float,
    minimum_observations: int = 60,
) -> HistoricalTailRiskResult:
    if total_equity <= 0:
        raise HistoricalSimulationError("组合总权益必须大于 0。")
    if not weights:
        raise HistoricalSimulationError("历史模拟权重不能为空。")
    if set(prices.columns) != set(weights):
        raise HistoricalSimulationError("价格矩阵与历史模拟权重的证券集合不一致。")
    normalized_prices = prices.loc[:, sorted(prices.columns)].copy()
    if normalized_prices.empty or normalized_prices.isna().any().any():
        raise HistoricalSimulationError("历史模拟价格矩阵必须完整且不能包含空值。")
    price_values = normalized_prices.to_numpy(dtype=float)
    if not np.isfinite(price_values).all() or (price_values <= 0).any():
        raise HistoricalSimulationError("历史模拟价格必须是有限正数。")
    ordered_weights = np.asarray(
        [weights[column] for column in normalized_prices.columns],
        dtype=float,
    )
    if not np.isfinite(ordered_weights).all() or (ordered_weights < 0).any():
        raise HistoricalSimulationError("历史模拟权重必须是有限的非负数。")
    if ordered_weights.sum() > 1.000001:
        raise HistoricalSimulationError("历史模拟风险资产权重合计不能超过 1。")

    asset_returns = normalized_prices.pct_change(fill_method=None).iloc[1:]
    if len(asset_returns.index) < minimum_observations:
        raise HistoricalSimulationError(f"历史模拟至少需要 {minimum_observations} 个共同收益观测。")
    return_values = asset_returns.to_numpy(dtype=float)
    if not np.isfinite(return_values).all():
        raise HistoricalSimulationError("历史模拟收益包含无效数值。")
    weighted_contributions = asset_returns.mul(ordered_weights, axis=1)
    portfolio_returns = weighted_contributions.sum(axis=1)
    observation_count = len(portfolio_returns.index)
    tail_observation_count = max(
        1,
        ceil(observation_count * (1 - CONFIDENCE_LEVEL)),
    )
    losses = -portfolio_returns * total_equity
    ordered_loss_positions = np.argsort(-losses.to_numpy(dtype=float))
    tail_positions = ordered_loss_positions[:tail_observation_count]
    tail_losses = losses.iloc[tail_positions]
    historical_var_95 = max(0.0, float(tail_losses.min()))
    historical_expected_shortfall_95 = max(0.0, float(tail_losses.mean()))
    worst_position = int(ordered_loss_positions[0])
    worst_date = _as_date(portfolio_returns.index[worst_position])
    worst_daily_return = float(portfolio_returns.iloc[worst_position])
    worst_daily_loss = max(0.0, float(losses.iloc[worst_position]))

    wealth_index = (1 + portfolio_returns).cumprod()
    running_peak = wealth_index.cummax()
    drawdowns = wealth_index / running_peak - 1
    trough_label = drawdowns.idxmin()
    peak_label = wealth_index.loc[:trough_label].idxmax()
    maximum_drawdown = max(0.0, -float(drawdowns.loc[trough_label]))

    scenario_positions = ordered_loss_positions[: min(MAX_SCENARIOS, tail_observation_count)]
    scenarios = [
        _scenario_payload(
            position=int(position),
            trade_date=_as_date(portfolio_returns.index[int(position)]),
            portfolio_return=float(portfolio_returns.iloc[int(position)]),
            total_equity=total_equity,
            weighted_contributions=weighted_contributions,
            asset_returns=asset_returns,
        )
        for position in scenario_positions
    ]
    skewness = float(portfolio_returns.skew())
    excess_kurtosis = float(portfolio_returns.kurt())
    return HistoricalTailRiskResult(
        model_version=MODEL_VERSION,
        observation_count=observation_count,
        tail_observation_count=tail_observation_count,
        historical_var_95=historical_var_95,
        historical_expected_shortfall_95=historical_expected_shortfall_95,
        worst_daily_return=worst_daily_return,
        worst_daily_loss=worst_daily_loss,
        worst_date=worst_date,
        skewness=skewness if np.isfinite(skewness) else None,
        excess_kurtosis=(excess_kurtosis if np.isfinite(excess_kurtosis) else None),
        maximum_drawdown=maximum_drawdown,
        maximum_drawdown_loss=maximum_drawdown * total_equity,
        drawdown_peak_date=_as_date(peak_label),
        drawdown_trough_date=_as_date(trough_label),
        scenarios=scenarios,
    )


def historical_tail_risk_payload(
    result: HistoricalTailRiskResult,
) -> dict[str, object]:
    return {
        "model_version": result.model_version,
        "confidence_level": CONFIDENCE_LEVEL,
        "return_semantics": "fixed_weights_daily_rebalanced",
        "observation_count": result.observation_count,
        "tail_observation_count": result.tail_observation_count,
        "historical_var_95": result.historical_var_95,
        "historical_expected_shortfall_95": (result.historical_expected_shortfall_95),
        "worst_daily_return": result.worst_daily_return,
        "worst_daily_loss": result.worst_daily_loss,
        "worst_date": result.worst_date.isoformat(),
        "skewness": result.skewness,
        "excess_kurtosis": result.excess_kurtosis,
        "maximum_drawdown": result.maximum_drawdown,
        "maximum_drawdown_loss": result.maximum_drawdown_loss,
        "drawdown_peak_date": result.drawdown_peak_date.isoformat(),
        "drawdown_trough_date": result.drawdown_trough_date.isoformat(),
        "scenarios": result.scenarios,
    }


def _scenario_payload(
    *,
    position: int,
    trade_date: date,
    portfolio_return: float,
    total_equity: float,
    weighted_contributions: pd.DataFrame,
    asset_returns: pd.DataFrame,
) -> dict[str, object]:
    contributions = [
        {
            "instrument_id": str(instrument_id),
            "asset_return": float(asset_returns.iloc[position][instrument_id]),
            "portfolio_return_contribution": float(
                weighted_contributions.iloc[position][instrument_id]
            ),
            "loss_contribution": float(
                -weighted_contributions.iloc[position][instrument_id] * total_equity
            ),
        }
        for instrument_id in weighted_contributions.columns
    ]
    contributions.sort(
        key=lambda item: abs(float(cast(float, item["loss_contribution"]))),
        reverse=True,
    )
    return {
        "trade_date": trade_date.isoformat(),
        "portfolio_return": portfolio_return,
        "loss_amount": -portfolio_return * total_equity,
        "asset_contributions": contributions,
    }


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, pd.Timestamp):
        return date(value.year, value.month, value.day)
    timestamp = pd.Timestamp(value)
    return date(timestamp.year, timestamp.month, timestamp.day)
