from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from pydantic import ValidationError

from app.application.quant_gateway import (
    QuantCompatibilityReport,
    QuantGateway,
    QuantOptimizationRequest,
    QuantOptimizationResult,
)
from app.application.quant_portfolio_optimization import (
    TRADING_DAYS_PER_YEAR,
    WEALTH_QUANT_CASH_ASSET_ID,
    run_portfolio_optimization_capability,
)
from app.application.quant_shadow import (
    QuantCapability,
    QuantCapabilityMode,
    QuantCapabilityPolicy,
    QuantComparisonPolicy,
    QuantCompatibilityView,
    QuantCutoverBlockedError,
    QuantCutoverExecutionError,
    QuantExecutionBackend,
    QuantProductionInventoryStatus,
    QuantShadowEvidence,
    QuantShadowExecutor,
    QuantShadowOutcome,
    assess_quant_cutover,
)
from app.core.config import Settings
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.risk.optimizer import CASH_ASSET_ID


class _EvidenceCollector:
    def __init__(self) -> None:
        self.items: list[QuantShadowEvidence] = []

    def record(self, evidence: QuantShadowEvidence) -> None:
        self.items.append(evidence)


class _CapturingGateway:
    def __init__(self) -> None:
        self.request: QuantOptimizationRequest | None = None

    def compatibility(self) -> QuantCompatibilityReport:
        return _compatibility_report()

    def optimize(self, request: QuantOptimizationRequest) -> QuantOptimizationResult:
        self.request = request
        return QuantOptimizationResult(
            weights=request.anchor_weights,
            annualized_volatility=0.2,
            turnover=0.0,
            objective_value=0.0,
            constraint_statuses={},
            optimizer="cvxpy_minimum_variance/clarabel",
        )


def _compatibility_report() -> QuantCompatibilityReport:
    return QuantCompatibilityReport(
        package_version="0.1.0a1",
        public_api_version="wealth-quant.public/v1",
        capabilities=("portfolio.optimization", "portfolio.cvxpy"),
        schema_versions={},
        optional_dependencies={"cvxpy": True},
        compatible=True,
        missing_capabilities=(),
        broker_write_capability=False,
        automatic_model_adoption=False,
    )


def _policy(
    mode: QuantCapabilityMode,
    *,
    production_ready: bool = False,
) -> QuantCapabilityPolicy:
    return QuantCapabilityPolicy(
        capability=QuantCapability.PORTFOLIO_OPTIMIZATION,
        mode=mode,
        comparison=QuantComparisonPolicy(absolute_tolerance=5e-6, relative_tolerance=5e-5),
        required_public_capability="portfolio.cvxpy",
        required_optional_dependencies=("cvxpy",),
        minimum_shadow_samples=3,
        minimum_consecutive_matches=2,
        production_inventory_status=(
            QuantProductionInventoryStatus.COMPLETE
            if production_ready
            else QuantProductionInventoryStatus.BLOCKED_NO_TARGET
        ),
        cutover_authorized=production_ready,
        approval_reference="change-42" if production_ready else None,
        evidence_report_hash=("sha256:" + "a" * 64) if production_ready else None,
    )


def test_legacy_mode_does_not_call_candidate() -> None:
    candidate_called = False

    def candidate() -> dict[str, float]:
        nonlocal candidate_called
        candidate_called = True
        return {"value": 2.0}

    execution = QuantShadowExecutor().execute(
        policy=_policy(QuantCapabilityMode.LEGACY),
        correlation_id="legacy-1",
        input_payload={"secret_value": 123.0},
        legacy=lambda: {"value": 1.0},
        candidate=candidate,
        normalize=lambda value: value,
    )

    assert execution.result == {"value": 1.0}
    assert execution.evidence.outcome is QuantShadowOutcome.NOT_COMPARED
    assert execution.evidence.selected_backend is QuantExecutionBackend.LEGACY
    assert candidate_called is False


def test_shadow_returns_legacy_and_records_hash_only_difference_once() -> None:
    collector = _EvidenceCollector()
    execution = QuantShadowExecutor(collector).execute(
        policy=_policy(QuantCapabilityMode.SHADOW),
        correlation_id="shadow-1",
        input_payload={"sensitive": 123.0},
        legacy=lambda: {"weight": 0.4},
        candidate=lambda: {"weight": 0.5},
        normalize=lambda value: value,
        now=datetime(2026, 8, 18, tzinfo=UTC),
    )

    assert execution.result == {"weight": 0.4}
    assert execution.evidence.outcome is QuantShadowOutcome.MISMATCHED
    assert len(collector.items) == 1
    summary = execution.evidence.summary()
    assert summary["input_hash"] != "123.0"
    assert "sensitive" not in str(summary)
    assert execution.evidence.differences[0].path == "$.weight"
    assert json.loads(json.dumps(summary))["occurred_at"] == "2026-08-18T00:00:00Z"


def test_shadow_candidate_failure_is_sanitized_and_keeps_legacy() -> None:
    collector = _EvidenceCollector()

    def fail() -> dict[str, float]:
        raise RuntimeError("vendor secret text")

    execution = QuantShadowExecutor(collector).execute(
        policy=_policy(QuantCapabilityMode.SHADOW),
        correlation_id="shadow-failure",
        input_payload={},
        legacy=lambda: {"weight": 0.4},
        candidate=fail,
        normalize=lambda value: value,
    )

    assert execution.result == {"weight": 0.4}
    assert execution.evidence.error_code == "candidate_failed"
    assert "vendor" not in str(execution.evidence.summary())
    assert len(collector.items) == 1


def test_authoritative_cutover_is_blocked_by_m6_1_inventory() -> None:
    with pytest.raises(QuantCutoverBlockedError, match="production_inventory_incomplete"):
        QuantShadowExecutor().execute(
            policy=_policy(QuantCapabilityMode.WEALTH_QUANT),
            correlation_id="cutover-blocked",
            input_payload={},
            legacy=lambda: 1,
            candidate=lambda: 1,
            normalize=lambda value: value,
            compatibility=_compatibility_view(),
        )


def test_authoritative_candidate_failure_never_silently_falls_back() -> None:
    legacy_called = False

    def legacy() -> int:
        nonlocal legacy_called
        legacy_called = True
        return 1

    def fail() -> int:
        raise RuntimeError("candidate unavailable")

    with pytest.raises(QuantCutoverExecutionError, match="不得静默回退"):
        QuantShadowExecutor().execute(
            policy=_policy(QuantCapabilityMode.WEALTH_QUANT, production_ready=True),
            correlation_id="cutover-failure",
            input_payload={},
            legacy=legacy,
            candidate=fail,
            normalize=lambda value: value,
            compatibility=_compatibility_view(),
        )

    assert legacy_called is False


def test_cutover_assessment_requires_sample_and_consecutive_match_gates() -> None:
    policy = _policy(QuantCapabilityMode.SHADOW, production_ready=True)
    executor = QuantShadowExecutor()
    evidence = [
        executor.execute(
            policy=policy,
            correlation_id=f"sample-{index}",
            input_payload={"index": index},
            legacy=lambda: {"value": 1.0},
            candidate=lambda: {"value": 1.0},
            normalize=lambda value: value,
            compatibility=_compatibility_view(),
            now=datetime(2026, 8, 18, tzinfo=UTC) + timedelta(seconds=index),
        ).evidence
        for index in range(3)
    ]

    assessment = assess_quant_cutover(policy, evidence, _compatibility_view())

    assert assessment.ready is True
    assert assessment.compared_samples == 3
    assert assessment.consecutive_matches == 3
    assert assessment.evidence_report_hash.startswith("sha256:")
    reordered = assess_quant_cutover(
        policy,
        [evidence[2], evidence[0], evidence[1], evidence[0]],
        _compatibility_view(),
    )
    assert reordered.compared_samples == 3
    assert reordered.evidence_report_hash == assessment.evidence_report_hash
    relaxed = assess_quant_cutover(
        replace(policy, maximum_mismatch_rate=0.1),
        evidence,
        _compatibility_view(),
    )
    assert relaxed.evidence_report_hash != assessment.evidence_report_hash


def test_portfolio_adapter_preserves_units_and_cash_identity_at_cutover() -> None:
    capturing = _CapturingGateway()
    annual_covariance: dict[str, object] = {"asset-a": {"asset-a": 0.04}}
    routed = run_portfolio_optimization_capability(
        covariance=annual_covariance,
        anchor_weights={"asset-a": 0.8, CASH_ASSET_ID: 0.2},
        asset_bounds={"asset-a": (0.0, 1.0), CASH_ASSET_ID: (0.0, 1.0)},
        max_turnover=0.2,
        l2_gamma=0.252,
        linear_constraints=[],
        correlation_id="portfolio-cutover",
        policy=_policy(QuantCapabilityMode.WEALTH_QUANT, production_ready=True),
        gateway=cast(QuantGateway, capturing),
    )

    assert capturing.request is not None
    assert capturing.request.covariance["asset-a"]["asset-a"] == pytest.approx(
        0.04 / TRADING_DAYS_PER_YEAR
    )
    assert capturing.request.l2_gamma == pytest.approx(0.001)
    assert WEALTH_QUANT_CASH_ASSET_ID in capturing.request.anchor_weights
    assert CASH_ASSET_ID in routed.result.weights
    assert routed.evidence.selected_backend is QuantExecutionBackend.WEALTH_QUANT


def test_real_portfolio_shadow_keeps_legacy_result_and_compares_wealth_quant() -> None:
    routed = run_portfolio_optimization_capability(
        covariance={
            "asset-a": {"asset-a": 0.04, "asset-b": 0.01},
            "asset-b": {"asset-a": 0.01, "asset-b": 0.09},
        },
        anchor_weights={"asset-a": 0.45, "asset-b": 0.45, CASH_ASSET_ID: 0.10},
        asset_bounds={
            "asset-a": (0.0, 0.80),
            "asset-b": (0.0, 0.80),
            CASH_ASSET_ID: (0.0, 0.30),
        },
        max_turnover=0.40,
        l2_gamma=0.01,
        linear_constraints=[],
        correlation_id="portfolio-shadow-real",
        policy=_policy(QuantCapabilityMode.SHADOW),
        gateway=WealthQuantGateway(),
    )

    assert routed.evidence.selected_backend is QuantExecutionBackend.LEGACY
    assert routed.evidence.outcome is QuantShadowOutcome.MATCHED
    assert routed.result.model_version.startswith("pypfopt-")


def test_settings_refuse_authoritative_mode_without_complete_gate() -> None:
    with pytest.raises(ValidationError, match="生产只读盘点"):
        Settings(wealth_quant_portfolio_optimization_mode="wealth_quant")


def test_settings_accept_authoritative_mode_with_complete_explicit_gate() -> None:
    settings = Settings(
        wealth_quant_portfolio_optimization_mode="wealth_quant",
        wealth_quant_production_inventory_status="COMPLETE",
        wealth_quant_cutover_authorized=True,
        wealth_quant_cutover_approval_reference="change-42",
        wealth_quant_cutover_evidence_hash="sha256:" + "a" * 64,
    )

    assert settings.wealth_quant_portfolio_optimization_mode == "wealth_quant"


def test_settings_accept_greenfield_authoritative_mode_only_in_development() -> None:
    settings = Settings(
        environment="development",
        wealth_quant_portfolio_optimization_mode="wealth_quant",
        wealth_quant_production_inventory_status="NOT_APPLICABLE_GREENFIELD",
        wealth_quant_cutover_authorized=True,
        wealth_quant_cutover_approval_reference="WQM-DEC-GREENFIELD-001",
        wealth_quant_cutover_evidence_hash="sha256:" + "f" * 64,
    )

    assert settings.wealth_quant_production_inventory_status == (
        "NOT_APPLICABLE_GREENFIELD"
    )


def test_settings_reject_greenfield_status_outside_development() -> None:
    with pytest.raises(ValidationError, match="仅允许.*development"):
        Settings(
            APP_ENV="production",
            wealth_quant_production_inventory_status="NOT_APPLICABLE_GREENFIELD",
        )


def test_greenfield_decision_satisfies_nonexistent_production_gate() -> None:
    policy = replace(
        _policy(QuantCapabilityMode.WEALTH_QUANT, production_ready=True),
        production_inventory_status=(
            QuantProductionInventoryStatus.NOT_APPLICABLE_GREENFIELD
        ),
        approval_reference="WQM-DEC-GREENFIELD-001",
    )

    execution = QuantShadowExecutor().execute(
        policy=policy,
        correlation_id="greenfield-cutover",
        input_payload={"value": 1},
        legacy=lambda: {"value": 1.0},
        candidate=lambda: {"value": 1.0},
        normalize=lambda value: value,
        compatibility=_compatibility_view(),
    )

    assert execution.evidence.selected_backend is QuantExecutionBackend.WEALTH_QUANT


def _compatibility_view() -> QuantCompatibilityView:
    report = _compatibility_report()
    return QuantCompatibilityView(
        compatible=report.compatible,
        capabilities=report.capabilities,
        optional_dependencies=report.optional_dependencies,
        package_version=report.package_version,
        public_api_version=report.public_api_version,
    )
