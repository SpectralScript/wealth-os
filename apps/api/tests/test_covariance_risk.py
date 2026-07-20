import numpy as np
import pandas as pd
import pytest

from app.risk.covariance import (
    MODEL_VERSION,
    CovarianceRiskError,
    calculate_covariance_risk,
    project_covariance_risk,
)


def deterministic_prices(observations: int = 160) -> pd.DataFrame:
    rng = np.random.default_rng(20260718)
    common = rng.normal(0.0004, 0.008, size=observations)
    first_returns = common + rng.normal(0, 0.004, size=observations)
    second_returns = 0.5 * common + rng.normal(
        0.0002,
        0.006,
        size=observations,
    )
    return pd.DataFrame(
        {
            "instrument-a": 100 * np.cumprod(1 + first_returns),
            "instrument-b": 80 * np.cumprod(1 + second_returns),
        },
        index=pd.date_range("2026-01-01", periods=observations, freq="B"),
    )


def test_ledoit_wolf_risk_returns_explainable_portfolio_metrics() -> None:
    result = calculate_covariance_risk(
        prices=deterministic_prices(),
        weights={"instrument-a": 0.55, "instrument-b": 0.35},
        total_equity=1_000_000,
    )

    assert result.model_version == MODEL_VERSION
    assert result.observation_count == 159
    assert 0 < result.annualized_volatility < 1
    assert result.daily_var_95 > 0
    assert result.daily_expected_shortfall_95 > result.daily_var_95
    assert result.concentration_hhi == pytest.approx(0.425)
    assert sum(
        contribution.variance_contribution for contribution in result.contributions
    ) == pytest.approx(1)
    assert result.correlation["instrument-a"]["instrument-a"] == pytest.approx(1)
    assert result.correlation["instrument-a"]["instrument-b"] == pytest.approx(
        result.correlation["instrument-b"]["instrument-a"]
    )


def test_covariance_risk_rejects_short_or_incomplete_inputs() -> None:
    prices = deterministic_prices(observations=30)
    with pytest.raises(CovarianceRiskError, match="至少需要"):
        calculate_covariance_risk(
            prices=prices,
            weights={"instrument-a": 0.5, "instrument-b": 0.5},
            total_equity=100_000,
        )

    complete_prices = deterministic_prices()
    complete_prices.iloc[5, 0] = np.nan
    with pytest.raises(CovarianceRiskError, match="不能包含空值"):
        calculate_covariance_risk(
            prices=complete_prices,
            weights={"instrument-a": 0.5, "instrument-b": 0.5},
            total_equity=100_000,
        )

    infinite_prices = deterministic_prices()
    infinite_prices.iloc[5, 0] = np.inf
    with pytest.raises(CovarianceRiskError, match="无穷值"):
        calculate_covariance_risk(
            prices=infinite_prices,
            weights={"instrument-a": 0.5, "instrument-b": 0.5},
            total_equity=100_000,
        )


def test_covariance_risk_supports_single_asset_portfolios() -> None:
    prices = deterministic_prices()[["instrument-a"]]

    result = calculate_covariance_risk(
        prices=prices,
        weights={"instrument-a": 0.8},
        total_equity=100_000,
    )

    assert result.annualized_volatility > 0
    assert result.concentration_hhi == pytest.approx(0.64)
    assert result.contributions[0].variance_contribution == pytest.approx(1)
    assert result.correlation == {"instrument-a": {"instrument-a": 1.0}}


def test_covariance_matrix_can_project_versioned_target_weights() -> None:
    result = calculate_covariance_risk(
        prices=deterministic_prices(),
        weights={"instrument-a": 0.55, "instrument-b": 0.35},
        total_equity=1_000_000,
    )

    projected = project_covariance_risk(
        covariance=result.covariance,
        weights={"instrument-a": 0.20, "instrument-b": 0.70},
        total_equity=1_000_000,
    )

    assert projected.annualized_volatility > 0
    assert projected.daily_expected_shortfall_95 > projected.daily_var_95
    assert projected.concentration_hhi == pytest.approx(0.53)
