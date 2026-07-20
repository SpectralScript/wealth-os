import numpy as np
import pandas as pd
import pytest

from app.risk.historical_simulation import (
    MODEL_VERSION,
    HistoricalSimulationError,
    calculate_historical_tail_risk,
    historical_tail_risk_payload,
)


def _prices() -> pd.DataFrame:
    first_returns = np.full(120, 0.001)
    second_returns = np.full(120, 0.0005)
    first_returns[[20, 70, 100]] = [-0.10, -0.06, -0.04]
    second_returns[[20, 70, 100]] = [-0.03, -0.08, -0.02]
    return pd.DataFrame(
        {
            "instrument-a": 100 * np.cumprod(1 + first_returns),
            "instrument-b": 80 * np.cumprod(1 + second_returns),
        },
        index=pd.date_range("2025-01-01", periods=120, freq="B"),
    )


def test_historical_simulation_exposes_tail_and_scenario_contributions() -> None:
    result = calculate_historical_tail_risk(
        prices=_prices(),
        weights={"instrument-a": 0.6, "instrument-b": 0.3},
        total_equity=1_000_000,
        minimum_observations=60,
    )
    payload = historical_tail_risk_payload(result)

    assert result.model_version == MODEL_VERSION
    assert result.observation_count == 119
    assert result.tail_observation_count == 6
    assert result.historical_expected_shortfall_95 >= result.historical_var_95
    assert result.worst_daily_loss > result.historical_var_95
    assert result.maximum_drawdown > 0
    assert result.drawdown_peak_date <= result.drawdown_trough_date
    assert len(result.scenarios) == 5
    assert payload["return_semantics"] == "fixed_weights_daily_rebalanced"
    first_scenario = result.scenarios[0]
    assert first_scenario["trade_date"] == result.worst_date.isoformat()
    assert len(first_scenario["asset_contributions"]) == 2
    assert sum(
        item["portfolio_return_contribution"]
        for item in first_scenario["asset_contributions"]
    ) == pytest.approx(first_scenario["portfolio_return"])


def test_historical_simulation_rejects_incomplete_or_invalid_inputs() -> None:
    prices = _prices()
    with pytest.raises(HistoricalSimulationError, match="证券集合不一致"):
        calculate_historical_tail_risk(
            prices=prices,
            weights={"instrument-a": 1},
            total_equity=100_000,
        )

    invalid = prices.copy()
    invalid.iloc[4, 0] = np.nan
    with pytest.raises(HistoricalSimulationError, match="不能包含空值"):
        calculate_historical_tail_risk(
            prices=invalid,
            weights={"instrument-a": 0.5, "instrument-b": 0.5},
            total_equity=100_000,
        )
