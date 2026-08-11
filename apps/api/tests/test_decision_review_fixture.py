from __future__ import annotations

import hashlib
import json
import shutil
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "apps/api/tests/fixtures/wealth_os/decision_review"
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from verify_wealth_os_decision_review_fixture import validate  # noqa: E402


def _json(relative: str, *, root: Path = FIXTURE_ROOT) -> dict[str, Any]:
    return json.loads((root / relative).read_text(encoding="utf-8"))


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _refresh_manifest_hash(root: Path, relative: str) -> None:
    manifest_path = root / "fixture-manifest.json"
    manifest = _json("fixture-manifest.json", root=root)
    manifest["files"][relative] = hashlib.sha256((root / relative).read_bytes()).hexdigest()
    _write_json(manifest_path, manifest)


def test_decision_review_contract_is_complete_and_validation_is_read_only() -> None:
    before = {
        path.relative_to(FIXTURE_ROOT).as_posix(): path.read_bytes()
        for path in FIXTURE_ROOT.rglob("*")
        if path.is_file()
    }

    assert validate(FIXTURE_ROOT) == []
    assert validate(FIXTURE_ROOT) == []

    after = {
        path.relative_to(FIXTURE_ROOT).as_posix(): path.read_bytes()
        for path in FIXTURE_ROOT.rglob("*")
        if path.is_file()
    }
    assert after == before


def test_decision_review_hash_drift_is_rejected(tmp_path: Path) -> None:
    copied = tmp_path / "decision_review"
    shutil.copytree(FIXTURE_ROOT, copied)
    review_path = copied / "review.json"
    review_path.write_text(
        review_path.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )

    errors = validate(copied)

    assert "决策复盘样本文件 hash 漂移：review.json。" in errors


def test_portfolio_and_risk_snapshots_have_frozen_lineage_and_hashes() -> None:
    context = _json("context.json")
    portfolio = context["portfolio_snapshot"]
    risk = context["risk_snapshot"]

    assert portfolio["snapshot_payload"]["dataset_release_id"]
    assert portfolio["snapshot_payload"]["price_snapshot_id"]
    assert portfolio["snapshot_payload"]["fx_snapshot_id"]
    assert portfolio["snapshot_payload"]["policy_version_id"]
    assert len(portfolio["snapshot_hash"]) == 64
    assert len(risk["result_hash"]) == 64
    assert risk["portfolio_snapshot_id"] == portfolio["id"]


def test_risk_issues_distinguish_warning_blocking_and_recovery() -> None:
    issues = _json("context.json")["risk_snapshot"]["issues"]

    assert {item["severity"] for item in issues} == {"warning", "blocking"}
    assert {item["code"] for item in issues} == {
        "theme_weight_above_limit",
        "manual_valuation_stale",
    }
    assert all(item["status"] == "open" for item in issues)
    assert all(item["recovery_action"] for item in issues)


def test_proposal_items_cover_accept_defer_and_rejection() -> None:
    proposals = _json("proposals.json")["proposals"]
    items = [item for proposal in proposals for item in proposal["items"]]
    deferred = next(item for item in items if item["status"] == "deferred")

    assert Counter(item["status"] for item in items) == Counter(
        {"accepted": 1, "deferred": 1, "rejected": 2}
    )
    assert deferred["waiting_task_id"] == "task-proposal-waiting-001"
    assert deferred["human_reason"]
    assert all(item["human_reason"] for item in items if item["status"] == "rejected")


def test_decisions_require_human_disposition_and_rejected_path_has_no_action() -> None:
    decisions = _json("decisions.json")["decisions"]
    approved = next(item for item in decisions if item["status"] == "approved")
    rejected = next(item for item in decisions if item["status"] == "rejected")

    assert all(approved["checklist"].values())
    assert approved["human_approval"]["reason"]
    assert approved["action_list"]["creates_broker_request"] is False
    assert approved["action_list"]["requires_external_manual_execution"] is True
    assert rejected["items"] == []
    assert rejected["action_list"] is None
    assert rejected["human_rejection"]["reason"]


def test_manual_execution_and_confirmed_fact_are_user_controlled() -> None:
    document = _json("executions.json")
    record = document["manual_execution_records"][0]
    confirmed = next(
        item for item in document["external_fact_import"]["facts"] if item["status"] == "confirmed"
    )

    assert record["execution_channel"] == "external_manual"
    assert record["recorded_by"] == "synthetic-user"
    assert confirmed["matched_decision_item_id"] == record["decision_item_id"]
    assert confirmed["human_confirmation"]["actor"] == "synthetic-user"
    assert confirmed["application_effect"] == "append_transaction_fact"
    assert document["execution_boundary"]["broker_api_requests"] == 0
    assert document["execution_boundary"]["generated_orders"] == 0


def test_ambiguous_external_fact_waits_and_is_not_applied() -> None:
    facts = _json("executions.json")["external_fact_import"]["facts"]
    ambiguous = next(item for item in facts if item["status"] == "waiting_human")

    assert ambiguous["matched_decision_item_id"] is None
    assert ambiguous["apply_status"] == "not_applied"
    assert ambiguous["application_effect"] is None
    assert ambiguous["applied_at"] is None
    assert ambiguous["waiting_reason"]
    assert ambiguous["next_action"]


def test_reconciliation_differences_are_exact_and_human_resolved() -> None:
    run = _json("reconciliation.json")["runs"][0]
    expected = run["expected"]
    actual = run["actual"]

    assert Decimal(actual["quantity"]) - Decimal(expected["quantity"]) == Decimal(
        run["differences"]["quantity"]
    )
    assert (Decimal(actual["price"]) - Decimal(expected["price"])) * Decimal(
        actual["quantity"]
    ) == Decimal(run["differences"]["gross_value"])
    assert Decimal(actual["fee"]) - Decimal(expected["fee"]) == Decimal(run["differences"]["fee"])
    assert run["issues"][0]["resolved_by"] == "synthetic-user"
    assert run["completion_confirmation"]["actor"] == "synthetic-user"


def test_only_confirmed_reconciliation_triggers_three_recalculations() -> None:
    document = _json("reconciliation.json")
    recalculations = document["recalculation_runs"]

    assert {item["type"] for item in recalculations} == {
        "portfolio",
        "performance",
        "risk",
    }
    assert all(item["status"] == "succeeded" for item in recalculations)
    assert all(item["triggered_by"] == "reconciliation-run-001" for item in recalculations)
    assert document["blocked_facts"][0]["reconciliation_status"] == "not_started"


def test_review_uses_point_in_time_evidence_and_exact_plan_actual_deltas() -> None:
    review = _json("review.json")["reviews"][0]
    decision = next(
        item for item in _json("decisions.json")["decisions"] if item["id"] == review["decision_id"]
    )
    plan = review["plan_vs_actual"]

    assert review["knowledge_cutoff"] == decision["decided_at"]
    assert set(review["historical_snapshot_refs"]) == {
        "portfolio-snapshot-decision-001",
        "risk-snapshot-decision-001",
    }
    assert Decimal(plan["actual_fee"]) - Decimal(plan["planned_fee"]) == Decimal(
        plan["fee_variance"]
    )
    assert {item["classification"] for item in review["attribution_findings"]} == {
        "effective_practice",
        "estimation_error",
    }


def test_review_creates_open_improvement_task_without_rewriting_decision() -> None:
    document = _json("review.json")
    action = document["improvement_actions"][0]

    assert action["status"] == "open"
    assert action["source_review_id"] == "decision-review-001"
    assert action["task_id"] == "task-improvement-fee-model-001"
    assert action["next_action"]
    assert document["review_boundary"] == {
        "uses_hindsight_data_to_rewrite_decision": False,
        "changes_original_decision": False,
        "automatically_executes_improvement_action": False,
    }


def test_task_state_never_overrides_business_or_program_state() -> None:
    document = _json("tasks.json")
    tasks = document["tasks"]
    rejected = next(item for item in tasks if item["id"] == "task-rejected-decision-002")

    assert Counter(item["status"] for item in tasks) == Counter(
        {"COMPLETED": 3, "WAITING_HUMAN": 2, "OPEN": 1}
    )
    assert rejected["status"] == "COMPLETED"
    assert rejected["completed_result"] == "business_rejected"
    assert all(
        item["waiting_reason"] and item["next_action"]
        for item in tasks
        if item["status"] == "WAITING_HUMAN"
    )
    assert document["state_boundary"] == {
        "task_completed_implies_business_approved": False,
        "business_rejected_is_program_failed": False,
        "waiting_human_is_program_running": False,
    }


def test_semantic_tampering_is_rejected_even_after_hash_refresh(tmp_path: Path) -> None:
    copied = tmp_path / "decision_review"
    shutil.copytree(FIXTURE_ROOT, copied)
    execution_path = copied / "executions.json"
    document = _json("executions.json", root=copied)
    ambiguous = next(
        item
        for item in document["external_fact_import"]["facts"]
        if item["status"] == "waiting_human"
    )
    ambiguous["apply_status"] = "applied"
    ambiguous["application_effect"] = "append_transaction_fact"
    _write_json(execution_path, document)
    _refresh_manifest_hash(copied, "executions.json")

    errors = validate(copied)

    assert "模糊外部事实必须等待人工且不得应用。" in errors
