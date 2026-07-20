from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from app.risk.forward_scenarios import (
    ForwardScenarioRiskError,
    calculate_forward_scenario_risk,
    forward_scenario_risk_payload,
)


def build_prices() -> pd.DataFrame:
    observations = 181
    first_returns = np.asarray(
        [0.001 + (index % 9 - 4) * 0.0025 for index in range(observations - 1)]
    )
    second_returns = np.asarray(
        [0.0005 + (index % 11 - 5) * 0.002 for index in range(observations - 1)]
    )
    first_returns[70:75] = [-0.035, -0.025, -0.02, 0.01, -0.015]
    second_returns[70:75] = [-0.025, -0.03, -0.018, 0.008, -0.012]
    return pd.DataFrame(
        {
            "asset-a": 100 * np.cumprod(np.r_[1.0, 1.0 + first_returns]),
            "asset-b": 80 * np.cumprod(np.r_[1.0, 1.0 + second_returns]),
        }
    )


def annualized_covariance(prices: pd.DataFrame) -> dict[str, dict[str, float]]:
    covariance = prices.pct_change().dropna().cov().to_numpy() * 252
    columns = list(prices.columns)
    return {
        row: {
            column: float(covariance[row_index, column_index])
            for column_index, column in enumerate(columns)
        }
        for row_index, row in enumerate(columns)
    }


def test_forward_scenarios_are_deterministic_and_conservatively_reconciled() -> None:
    prices = build_prices()
    arguments = {
        "prices": prices,
        "weights": {"asset-a": 0.6, "asset-b": 0.3},
        "annualized_covariance": annualized_covariance(prices),
        "total_equity": 100_000.0,
        "minimum_observations": 120,
        "paths_per_engine": 2_000,
    }

    first = calculate_forward_scenario_risk(**arguments)
    repeated = calculate_forward_scenario_risk(**arguments)
    payload = forward_scenario_risk_payload(first)

    assert payload == forward_scenario_risk_payload(repeated)
    assert first.total_path_count == 4_000
    assert {engine.engine for engine in first.engines} == {
        "student_t",
        "moving_block_bootstrap",
    }
    assert all(
        engine.expected_shortfall_95 >= engine.var_95
        and engine.expected_shortfall_99 >= engine.var_99
        and engine.var_99 >= engine.var_95
        for engine in first.engines
    )
    conservative = first.conservative
    assert Decimal(str(conservative["expected_shortfall_95_ratio"])) > 0
    assert conservative["expected_shortfall_95"] == max(
        engine.expected_shortfall_95 for engine in first.engines
    )
    assert 0 <= float(conservative["probability_of_loss"]) <= 1
    assert all(
        len(scenario["daily_returns"]) == first.horizon_days
        for engine in first.engines
        for scenario in engine.scenarios
    )


def test_forward_scenarios_change_seed_when_weights_change() -> None:
    prices = build_prices()
    covariance = annualized_covariance(prices)

    first = calculate_forward_scenario_risk(
        prices=prices,
        weights={"asset-a": 0.6, "asset-b": 0.3},
        annualized_covariance=covariance,
        total_equity=100_000,
        paths_per_engine=1_000,
    )
    changed = calculate_forward_scenario_risk(
        prices=prices,
        weights={"asset-a": 0.3, "asset-b": 0.6},
        annualized_covariance=covariance,
        total_equity=100_000,
        paths_per_engine=1_000,
    )

    assert first.seed != changed.seed
    assert first.conservative != changed.conservative


def test_forward_scenarios_reject_incomplete_covariance() -> None:
    prices = build_prices()

    with pytest.raises(
        ForwardScenarioRiskError,
        match="协方差矩阵未完整覆盖",
    ):
        calculate_forward_scenario_risk(
            prices=prices,
            weights={"asset-a": 0.6, "asset-b": 0.3},
            annualized_covariance={"asset-a": {"asset-a": 0.1}},
            total_equity=100_000,
            paths_per_engine=1_000,
        )
