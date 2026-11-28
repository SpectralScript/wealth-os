"""S10：当前源码公共操作与明确退役的旧端口，不再执行 a6 领域实现。"""

from __future__ import annotations

import inspect
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from wealth_quant.risk import calculate_portfolio_risk

from app.api.v1.system import get_wealth_quant_compatibility
from app.application.quant_gateway import (
    QuantGatewayArtifactError,
    QuantGatewayIncompatibleError,
    QuantGatewayInputError,
    QuantRiskRequest,
)
from app.infrastructure.wealth_quant import WealthQuantGateway

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "apps/api/tests/fixtures/wealth_os/risk_result_store"
INPUT = json.loads(
    (ROOT / "apps/api/tests/fixtures/wealth_os/quant_candidate/risk.json").read_text()
)


def test_current_source_capabilities_do_not_advertise_legacy_domains():
    gateway = WealthQuantGateway()
    report = gateway.compatibility()
    response = get_wealth_quant_compatibility(object(), gateway)
    assert report.package_version == "0.2.0"
    assert set(report.capabilities) == {
        "risk.calculate",
        "research.strategy_certification",
        "risk.portfolio_admission",
        "risk.covariance",
        "risk.close_covariance",
        "artifact.risk",
        "data.sources.catalog",
        "data.fixed.browse",
        "data.prepare",
        "data.inputs.definitions",
        "data.fixed.inspect",
        "data.dataset.fixed",
        "data.dataset.readiness",
        "factor.catalog",
        "factor.evaluate",
        "factor.values",
        "portfolio.adjust",
        "portfolio.value",
        "portfolio.performance",
    }
    assert "data.l1_l4" not in report.capabilities
    assert response.public_api_version == "wealth-os.quant-consumption/v2"
    assert not report.broker_write_capability and not report.automatic_model_adoption


@pytest.mark.parametrize("annualization", [252, 365])
def test_gateway_risk_preserves_every_public_value(annualization):
    request = QuantRiskRequest(INPUT["covariance"], INPUT["weights"], annualization)
    direct = calculate_portfolio_risk(
        request.covariance,
        request.weights,
        annualization_factor=annualization,
        covariance_scale="daily",
        allow_short=False,
    )
    adapted = WealthQuantGateway().calculate_risk(request)
    for name in (
        "daily_variance",
        "annualized_volatility",
        "daily_var_95",
        "daily_expected_shortfall_95",
        "concentration_hhi",
    ):
        assert getattr(adapted, name) == getattr(direct, name)
    assert dict(adapted.variance_contributions) == {
        item.asset_id: item.variance_contribution for item in direct.contributions
    }
    with pytest.raises(TypeError):
        adapted.variance_contributions["x"] = 0


@pytest.mark.parametrize(
    "covariance,weights,annualization",
    [
        ({}, {}, 252),
        ({"A": {"A": 0.0004}}, {"A": -1.0}, 252),
        ({"A": {"A": 0.0004}}, {"A": 1.0}, 0),
    ],
)
def test_invalid_risk_input_is_rejected_by_public_contract(covariance, weights, annualization):
    with pytest.raises(QuantGatewayInputError):
        WealthQuantGateway().calculate_risk(QuantRiskRequest(covariance, weights, annualization))


def test_current_public_reader_preserves_original_s07_bytes_and_references(tmp_path):
    entry = json.loads((FIXTURE / "golden-entry.json").read_text())
    reference = json.loads((FIXTURE / entry["run"]["run_id"] / "receipt.json").read_text())[
        "reference"
    ]
    gateway = WealthQuantGateway()
    original = gateway.read_risk_result(
        reference, store_root=FIXTURE / entry["run"]["run_id"] / "store"
    )
    assert original["daily_variance"] == 0.00033600000000000004
    before = sorted(
        (p.relative_to(FIXTURE).as_posix(), p.read_bytes())
        for p in FIXTURE.rglob("*")
        if p.is_file()
    )
    reference = gateway.save_risk_result(
        original,
        store_root=tmp_path,
        created_at=datetime.now(UTC),
        metadata={"contract": "wealth-os.risk-dto/v1"},
    )
    assert reference["artifact_hash"] == entry["reference"]["artifact_hash"]
    assert gateway.read_risk_result(reference, store_root=tmp_path) == original
    assert before == sorted(
        (p.relative_to(FIXTURE).as_posix(), p.read_bytes())
        for p in FIXTURE.rglob("*")
        if p.is_file()
    )
    content = tmp_path / str(reference["locator"]).removeprefix("file:")
    content.write_bytes(b"x" * content.stat().st_size)
    with pytest.raises(QuantGatewayArtifactError):
        gateway.read_risk_result(reference, store_root=tmp_path)


MIGRATED = {
    "certification_windows",
    "evaluate_certification",
    "assess_portfolio_admission",
    "compare_fixed_backtest_returns",
    "describe_prepared_dataset",
    "simulate_earnings_valuation",
    "simulate_fundamental_repricing",
    "simulate_residual_return",
    "simulate_trade_expectancy",
    "read_factor_values",
    "evaluate_factor",
    "save_factor_result",
    "read_factor_result",
    "list_factors",
    "describe_factor",
    "inspect_dataset",
    "require_dataset_ready",
    "create_dataset",
    "read_dataset",
    "inspect_data_version",
    "describe_input_definitions",
    "prepare_data",
    "catalog_data_versions",
    "describe_data_version",
    "query_data_version",
    "describe_sources",
    "compatibility",
    "require_compatible",
    "bind_strategy_entry",
    "run_strategy",
    "prepare_fixed_backtest",
    "describe_fixed_backtest",
    "freeze_backtest_market",
    "run_fixed_backtest",
    "save_fixed_backtest",
    "read_fixed_backtest",
    "save_strategy_result",
    "read_strategy_result",
    "prepare_strategy_context",
    "calculate_risk",
    "estimate_close_covariance",
    "save_risk_result",
    "read_risk_result",
    "describe_model_experiment",
    "run_model_baseline",
    "save_model_baseline",
    "read_model_baseline",
    "run_model_validation",
    "save_model_validation",
    "read_model_validation",
    "value_portfolio",
    "evaluate_portfolio_performance",
    "propose_adjustments",
}
LEGACY = sorted(
    name
    for name, value in WealthQuantGateway.__dict__.items()
    if callable(value) and not name.startswith("_") and name not in MIGRATED
)


@pytest.mark.parametrize("method", LEGACY)
def test_every_unmigrated_port_rejects_before_library_domain_import(method):
    gateway = WealthQuantGateway()
    call = getattr(gateway, method)
    arguments = {
        name: None
        for name, parameter in inspect.signature(call).parameters.items()
        if parameter.default is inspect.Parameter.empty
    }
    with pytest.raises(QuantGatewayIncompatibleError, match="未准入"):
        call(**arguments)


def test_model_execution_rejects_a_different_fixed_source_identity(tmp_path):
    gateway = WealthQuantGateway(expected_environment_id="sha256:" + "0" * 64)
    with pytest.raises(QuantGatewayIncompatibleError, match="源码身份无效或已漂移"):
        gateway.run_model_baseline(None, scratch=tmp_path)
