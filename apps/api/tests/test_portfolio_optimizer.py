from decimal import Decimal

import pytest

from app.models import (
    Portfolio,
    RiskBudget,
    TargetPortfolio,
    TargetPosition,
    TargetPositionFactorExposure,
)
from app.risk.optimizer import (
    CASH_ASSET_ID,
    LinearConstraint,
    PortfolioOptimizerError,
    optimize_minimum_variance,
)
from app.services.portfolio_optimizations import _build_linear_constraints


def test_optimizer_enforces_turnover_industry_and_factor_constraints() -> None:
    anchor = {
        "asset-a": 0.30,
        "asset-b": 0.30,
        "asset-c": 0.30,
        CASH_ASSET_ID: 0.10,
    }
    result = optimize_minimum_variance(
        covariance={
            "asset-a": {"asset-a": 0.04, "asset-b": 0.01, "asset-c": 0.005},
            "asset-b": {"asset-a": 0.01, "asset-b": 0.09, "asset-c": 0.008},
            "asset-c": {"asset-a": 0.005, "asset-b": 0.008, "asset-c": 0.16},
        },
        anchor_weights=anchor,
        asset_bounds={
            "asset-a": (0.0, 0.45),
            "asset-b": (0.0, 0.45),
            "asset-c": (0.0, 0.45),
            CASH_ASSET_ID: (0.10, 0.10),
        },
        max_turnover=0.12,
        l2_gamma=0.05,
        linear_constraints=[
            LinearConstraint(
                code="industry_neutrality:科技",
                label="行业中性：科技",
                coefficients={"asset-a": 1.0, "asset-b": 1.0},
                minimum=0.55,
                maximum=0.65,
            ),
            LinearConstraint(
                code="factor_neutrality:momentum",
                label="因子中性：momentum",
                coefficients={"asset-a": 1.0, "asset-b": -0.5, "asset-c": 0.2},
                minimum=0.17,
                maximum=0.23,
            ),
        ],
    )

    assert sum(result.weights.values()) == pytest.approx(1.0)
    assert result.weights[CASH_ASSET_ID] == pytest.approx(0.10)
    assert result.turnover <= 0.12 + 1e-7
    assert 0.55 - 1e-7 <= result.weights["asset-a"] + result.weights["asset-b"] <= 0.65 + 1e-7
    factor_exposure = (
        result.weights["asset-a"]
        - 0.5 * result.weights["asset-b"]
        + 0.2 * result.weights["asset-c"]
    )
    assert 0.17 - 1e-7 <= factor_exposure <= 0.23 + 1e-7
    assert {item["status"] for item in result.constraint_evidence} == {"passed"}


def test_optimizer_fails_closed_when_weight_caps_are_infeasible() -> None:
    with pytest.raises(PortfolioOptimizerError, match="权重上限之和不足"):
        optimize_minimum_variance(
            covariance={
                "asset-a": {"asset-a": 0.04, "asset-b": 0.01},
                "asset-b": {"asset-a": 0.01, "asset-b": 0.09},
            },
            anchor_weights={
                "asset-a": 0.45,
                "asset-b": 0.45,
                CASH_ASSET_ID: 0.10,
            },
            asset_bounds={
                "asset-a": (0.0, 0.30),
                "asset-b": (0.0, 0.30),
                CASH_ASSET_ID: (0.10, 0.10),
            },
            max_turnover=0.20,
            l2_gamma=0.0,
            linear_constraints=[],
        )


def test_service_builds_policy_and_relative_exposure_constraints() -> None:
    portfolio = Portfolio(name="测试组合", base_currency="CNY")
    target = TargetPortfolio(
        portfolio=portfolio,
        name="约束目标",
        version=1,
        cash_target_weight=Decimal("0.10"),
    )
    first = TargetPosition(
        instrument_id="asset-a",
        market="CN",
        symbol="A",
        currency="CNY",
        industry="银行",
        target_weight=Decimal("0.50"),
    )
    first.factor_exposures = [
        TargetPositionFactorExposure(
            factor_exposure_record_id="factor-a",
            factor_code="quality",
            model_code="test-model",
            exposure=Decimal("0.80"),
        )
    ]
    second = TargetPosition(
        instrument_id="asset-b",
        market="CN",
        symbol="B",
        currency="CNY",
        industry="科技",
        target_weight=Decimal("0.40"),
    )
    second.factor_exposures = [
        TargetPositionFactorExposure(
            factor_exposure_record_id="factor-b",
            factor_code="quality",
            model_code="test-model",
            exposure=Decimal("-0.20"),
        )
    ]
    target.positions = [first, second]
    budget = RiskBudget(
        enforce_exposure_limits=True,
        max_industry_weight=Decimal("0.60"),
        max_currency_weight=Decimal("1"),
        enforce_factor_limits=True,
        factor_limits=[
            {
                "factor_code": "quality",
                "minimum": "-0.10",
                "maximum": "0.50",
            }
        ],
        market_shocks=[{"market": "CN", "shock": "-0.20"}],
        max_portfolio_stress_loss=Decimal("0.25"),
    )

    constraints = _build_linear_constraints(
        target=target,
        risk_budget=budget,
        industry_exposures={
            "asset-a": {"银行": 0.8, "科技": 0.2},
            "asset-b": {"科技": 1.0},
        },
        currencies={"asset-a": "CNY", "asset-b": "CNY"},
        factor_exposures={
            "quality": {"asset-a": 0.8, "asset-b": -0.2},
        },
        preserve_industry_exposure=True,
        industry_tolerance=Decimal("0.05"),
        preserve_factor_exposure=True,
        factor_tolerance=Decimal("0.10"),
        custom_industry_constraints=[],
        custom_factor_constraints=[],
    )
    by_code = {constraint.code: constraint for constraint in constraints}

    assert by_code["industry_neutrality:银行"].coefficients == {"asset-a": 0.8}
    assert by_code["industry_neutrality:银行"].minimum == pytest.approx(0.35)
    assert by_code["industry_neutrality:银行"].maximum == pytest.approx(0.45)
    assert by_code["industry_neutrality:科技"].coefficients == {
        "asset-a": 0.2,
        "asset-b": 1.0,
    }
    assert by_code["risk_budget_industry:科技"].maximum == pytest.approx(0.60)
    assert by_code["risk_budget_currency:CNY"].coefficients[CASH_ASSET_ID] == 1
    assert by_code["factor_neutrality:quality"].minimum == pytest.approx(0.22)
    assert by_code["factor_neutrality:quality"].maximum == pytest.approx(0.42)
    assert by_code["risk_budget_factor:quality"].minimum == pytest.approx(-0.10)
    assert by_code["risk_budget_factor:quality"].maximum == pytest.approx(0.50)
    assert by_code["risk_budget_total_stress_loss"].maximum == pytest.approx(0.25)
