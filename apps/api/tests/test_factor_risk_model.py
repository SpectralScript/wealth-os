from datetime import date, timedelta

import numpy as np
import pytest

from app.risk.factor_model import (
    FactorCrossSection,
    FactorRiskModelError,
    estimate_factor_risk_model,
    project_factor_risk,
    project_factor_specific_risk,
)


def build_cross_sections(count: int = 30) -> list[FactorCrossSection]:
    sections: list[FactorCrossSection] = []
    instruments = [f"instrument-{index:02d}" for index in range(12)]
    base_date = date(2026, 1, 1)
    for day_index in range(count):
        exposure_date = base_date + timedelta(days=day_index)
        return_date = exposure_date + timedelta(days=1)
        value_return = 0.001 + day_index * 0.00002
        quality_return = -0.0005 + day_index * 0.00001
        exposures: dict[str, dict[str, float]] = {}
        forward_returns: dict[str, float] = {}
        for instrument_index, instrument_id in enumerate(instruments):
            value = (instrument_index - 5.5) / 3.5
            quality = ((instrument_index * 5) % 11 - 5) / 3.0
            exposures[instrument_id] = {
                "quality": quality,
                "value": value,
            }
            forward_returns[instrument_id] = (
                0.0003
                + value * value_return
                + quality * quality_return
                + ((instrument_index % 3) - 1) * 0.00001
            )
        sections.append(
            FactorCrossSection(
                exposure_date=exposure_date,
                return_date=return_date,
                exposures=exposures,
                forward_returns=forward_returns,
                weights={
                    instrument_id: float(index + 1)
                    for index, instrument_id in enumerate(instruments)
                },
                groups={
                    instrument_id: f"industry-{index % 3}"
                    for index, instrument_id in enumerate(instruments)
                },
            )
        )
    return sections


def test_industry_controlled_weighted_factor_model_is_reproducible() -> None:
    result = estimate_factor_risk_model(
        cross_sections=build_cross_sections(),
        regression_weight_scheme="sqrt-trailing-20d-amount",
        industry_classification_scheme="TUSHARE_INDUSTRY",
    )

    assert result.factor_codes == ["quality", "value"]
    assert result.observation_count == 30
    assert result.returns[0].factor_returns["value"] == pytest.approx(
        0.001,
        abs=5e-6,
    )
    assert result.returns[0].factor_returns["quality"] == pytest.approx(
        -0.0005,
        abs=5e-6,
    )
    assert result.returns[0].cross_section_size == 12
    covariance = np.asarray(
        [
            [result.covariance[row][column] for column in result.factor_codes]
            for row in result.factor_codes
        ]
    )
    assert np.allclose(covariance, covariance.T)
    assert np.linalg.eigvalsh(covariance).min() >= -1e-12
    assert result.annualized_volatility["value"] > 0
    assert result.regression_weight_scheme == "sqrt-trailing-20d-amount"
    assert result.industry_control_status == "ready"
    assert result.industry_classification_scheme == "TUSHARE_INDUSTRY"
    assert set(result.returns[0].industry_returns) == {
        "industry-0",
        "industry-1",
        "industry-2",
    }
    assert result.returns[0].effective_sample_size < 12
    assert result.specific_risk_status == "ready"
    assert len(result.annualized_specific_volatility) == 12


def test_multiple_categorical_controls_are_centered_and_auditable() -> None:
    sections = []
    for section in build_cross_sections():
        instrument_ids = sorted(section.exposures)
        sections.append(
            FactorCrossSection(
                exposure_date=section.exposure_date,
                return_date=section.return_date,
                exposures=section.exposures,
                forward_returns=section.forward_returns,
                weights=section.weights,
                categorical_controls={
                    "industry": {
                        instrument_id: f"industry-{index % 3}"
                        for index, instrument_id in enumerate(instrument_ids)
                    },
                    "country": {
                        instrument_id: "CN" if index % 2 == 0 else "HK"
                        for index, instrument_id in enumerate(instrument_ids)
                    },
                    "fundamental_profitability": {
                        instrument_id: ("low", "medium", "high")[index % 3]
                        for index, instrument_id in enumerate(instrument_ids)
                    },
                },
            )
        )

    result = estimate_factor_risk_model(
        cross_sections=sections,
        regression_weight_scheme="sqrt-trailing-20d-amount",
        categorical_control_schemes={
            "industry": "TUSHARE_INDUSTRY",
            "country": "ISO_3166_1_ALPHA2_MARKET_MASTER_V1",
            "fundamental_profitability": "POINT_IN_TIME_ROE_BUCKETS_V1",
        },
    )

    assert result.categorical_control_statuses == {
        "country": "ready",
        "fundamental_profitability": "ready",
        "industry": "ready",
    }
    assert result.categorical_control_schemes["country"].startswith("ISO_3166")
    observation = result.returns[0]
    assert set(observation.control_returns) == {
        "country",
        "fundamental_profitability",
        "industry",
    }
    assert observation.reference_controls == {
        "country": "CN",
        "fundamental_profitability": "high",
        "industry": "industry-0",
    }
    assert observation.industry_returns == observation.control_returns["industry"]


def test_factor_risk_projection_preserves_signed_contributions() -> None:
    result = estimate_factor_risk_model(cross_sections=build_cross_sections())
    projected = project_factor_risk(
        covariance=result.covariance,
        exposures={"quality": -0.4, "value": 0.8},
        total_annualized_variance=0.04,
    )

    assert projected.annualized_volatility > 0
    assert projected.explained_variance_ratio is not None
    assert sum(
        contribution.variance_contribution for contribution in projected.contributions
    ) == pytest.approx(1.0)
    assert {item.factor_code for item in projected.contributions} == {
        "quality",
        "value",
    }
    factor_specific = project_factor_specific_risk(
        factor_annualized_variance=projected.annualized_variance,
        specific_annualized_volatility=result.annualized_specific_volatility,
        instrument_weights={
            instrument_id: 1 / 12 for instrument_id in result.annualized_specific_volatility
        },
        total_annualized_variance=0.04,
    )
    assert factor_specific.modeled_annualized_variance >= projected.annualized_variance
    assert factor_specific.specific_annualized_volatility > 0
    assert sum(
        item.specific_variance_contribution for item in factor_specific.specific_contributions
    ) == pytest.approx(1)


def test_factor_risk_rejects_short_or_incomplete_history() -> None:
    with pytest.raises(FactorRiskModelError, match="协方差至少需要 20"):
        estimate_factor_risk_model(cross_sections=build_cross_sections(5))

    sections = build_cross_sections()
    incomplete = sections[0]
    broken_exposures = dict(incomplete.exposures)
    broken_exposures["instrument-00"] = {"quality": 0.1}
    sections[0] = FactorCrossSection(
        exposure_date=incomplete.exposure_date,
        return_date=incomplete.return_date,
        exposures=broken_exposures,
        forward_returns=incomplete.forward_returns,
    )
    with pytest.raises(FactorRiskModelError, match="载荷缺口"):
        estimate_factor_risk_model(cross_sections=sections)

    with pytest.raises(FactorRiskModelError, match="未完整覆盖"):
        project_factor_risk(
            covariance={"quality": {"quality": 0.1}},
            exposures={"quality": 0.2, "value": 0.1},
        )

    with pytest.raises(FactorRiskModelError, match="特异风险未完整覆盖"):
        project_factor_specific_risk(
            factor_annualized_variance=0.01,
            specific_annualized_volatility={"instrument-00": 0.2},
            instrument_weights={"instrument-00": 0.5, "instrument-01": 0.5},
        )
