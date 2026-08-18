from __future__ import annotations

from dataclasses import replace

from app.application.quant_retirement import (
    QuantRetirementEvidence,
    QuantRetirementTarget,
    assess_quant_retirement,
)
from app.cli.wealth_quant_retirement import build_retirement_plan, main


def _code_target() -> QuantRetirementTarget:
    return QuantRetirementTarget(
        target_id="WQM-CLEAN-CODE-999",
        kind="code",
        disposition="delete_after_cutover",
        locations=("apps/api/app/risk/optimizer.py",),
        capabilities=("portfolio.optimization",),
        requires_production_inventory=True,
    )


def _blocked_evidence() -> QuantRetirementEvidence:
    return QuantRetirementEvidence(
        m6_1_status="BLOCKED_NO_TARGET",
        production_report_hash=None,
        greenfield_decision_hash=None,
        capability_modes={"portfolio.optimization": "legacy"},
        shadow_assessment_hashes={},
        soak_completed=False,
        rollback_verified=False,
        backup_verified=False,
        retention_approved=False,
        deletion_authorized=False,
        writers_stopped=False,
        live_reader_count=2,
        live_writer_count=0,
        existing_locations=("apps/api/app/risk/optimizer.py",),
    )


def test_active_legacy_code_is_blocked_by_all_required_gates() -> None:
    assessment = assess_quant_retirement(_code_target(), _blocked_evidence())

    assert assessment.status == "blocked"
    assert assessment.cleanup_allowed is False
    assert set(assessment.blockers) >= {
        "capability_not_cut_over:portfolio.optimization",
        "shadow_assessment_missing:portfolio.optimization",
        "production_inventory_incomplete",
        "cutover_soak_incomplete",
        "rollback_not_verified",
        "deletion_not_authorized",
        "writer_still_active",
        "reader_still_active",
    }
    assert assessment.assessment_hash.startswith("sha256:")


def test_code_becomes_ready_only_with_complete_evidence_and_no_consumers() -> None:
    ready = replace(
        _blocked_evidence(),
        m6_1_status="COMPLETE",
        production_report_hash="sha256:" + "a" * 64,
        capability_modes={"portfolio.optimization": "wealth_quant"},
        shadow_assessment_hashes={"portfolio.optimization": "sha256:" + "b" * 64},
        soak_completed=True,
        rollback_verified=True,
        backup_verified=True,
        retention_approved=True,
        deletion_authorized=True,
        writers_stopped=True,
        live_reader_count=0,
        live_writer_count=0,
    )

    assessment = assess_quant_retirement(_code_target(), ready)

    assert assessment.status == "ready"
    assert assessment.cleanup_allowed is True
    assert assessment.blockers == ()


def test_greenfield_decision_replaces_only_nonexistent_production_inventory() -> None:
    ready = replace(
        _blocked_evidence(),
        m6_1_status="NOT_APPLICABLE_GREENFIELD",
        greenfield_decision_hash="sha256:" + "c" * 64,
        capability_modes={"portfolio.optimization": "wealth_quant"},
        shadow_assessment_hashes={"portfolio.optimization": "sha256:" + "b" * 64},
        soak_completed=True,
        rollback_verified=True,
        deletion_authorized=True,
        writers_stopped=True,
        live_reader_count=0,
    )

    assessment = assess_quant_retirement(_code_target(), ready)

    assert assessment.status == "ready"
    assert assessment.cleanup_allowed is True


def test_migration_history_is_permanently_retained() -> None:
    target = QuantRetirementTarget(
        target_id="WQM-CLEAN-HISTORY-999",
        kind="migration_history",
        disposition="keep",
        locations=("apps/api/alembic/versions",),
        preserve_migration_history=True,
    )
    assessment = assess_quant_retirement(target, _blocked_evidence())

    assert assessment.status == "retained"
    assert assessment.blockers == ("permanent_keep",)


def test_current_manifest_is_complete_for_greenfield_boundary() -> None:
    report = build_retirement_plan()

    assert report["phase_status"] == "COMPLETE"
    assert report["destructive_operations_available"] is False
    assert report["summary"] == {
        "target_count": 10,
        "already_retired": 3,
        "retained": 7,
        "blocked": 0,
        "ready": 0,
    }


def test_cli_reports_greenfield_complete_and_does_not_offer_apply(capsys) -> None:
    assert main(["plan"]) == 0
    assert "COMPLETE" in capsys.readouterr().out


def test_risk_package_no_longer_reexports_internal_legacy_surface() -> None:
    import app.risk

    assert not hasattr(app.risk, "check_cash_available")
    assert not hasattr(app.risk, "PositionSnapshot")
