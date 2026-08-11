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
FIXTURE_ROOT = REPO_ROOT / "apps/api/tests/fixtures/wealth_os/quant_project"
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from verify_wealth_os_quant_project_fixture import validate  # noqa: E402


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


def _runs() -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in _json("runs.json")["runs"]}


def _results() -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in _json("results.json")["results"]}


def test_quant_fixture_contract_is_complete_and_validation_is_read_only() -> None:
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


def test_quant_fixture_hash_drift_is_rejected(tmp_path: Path) -> None:
    copied = tmp_path / "quant_project"
    shutil.copytree(FIXTURE_ROOT, copied)
    results_path = copied / "results.json"
    results_path.write_text(
        results_path.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )

    errors = validate(copied)

    assert "量化样本文件 hash 漂移：results.json。" in errors


def test_snapshot_and_environment_freeze_reproducibility_dimensions() -> None:
    snapshot = _json("data-snapshot.json")
    environment = _json("execution-environment.json")
    runs = _runs()

    assert snapshot["read_mode"] == "data_platform_release"
    assert snapshot["point_in_time_policy"] == "known_at_not_after_session"
    assert snapshot["survivorship_policy"] == "historical_membership"
    assert snapshot["quality_status"] == "passed"
    assert environment["network_policy"] == "disabled"
    assert environment["seed"] == 42
    assert all(
        run["input_contract"]["snapshot_bundle_hash"] == snapshot["snapshot_bundle_hash"]
        and run["input_contract"]["environment_hash"] == environment["environment_hash"]
        for run in runs.values()
    )


def test_strategy_versions_change_only_the_frozen_lookback() -> None:
    document = _json("strategy-versions.json")
    first, second = document["versions"]

    assert first["parameters"] | {"lookback_sessions": 60} == second["parameters"]
    assert second["supersedes_version_id"] == first["id"]
    assert first["code_sha256"] != second["code_sha256"]
    assert document["adoption_boundary"] == {
        "automatic_promotion": False,
        "automatic_portfolio_write": False,
        "requires_human_approval": True,
    }


def test_run_lifecycle_covers_success_failure_cancellation_and_recovery() -> None:
    runs = _runs()
    attempts = [attempt for run in runs.values() for attempt in run["attempts"]]

    assert Counter(run["status"] for run in runs.values()) == Counter(
        {"succeeded": 3, "failed": 1, "cancelled": 1}
    )
    assert len(attempts) == 6
    assert Counter(attempt["status"] for attempt in attempts) == Counter(
        {"succeeded": 3, "failed": 2, "cancelled": 1}
    )


def test_terminal_input_failure_is_classified_and_has_no_result() -> None:
    failed = _runs()["quant-run-failed-001"]
    failure = failed["attempts"][0]["failure"]

    assert failed["status"] == "failed"
    assert failed["result_id"] is None
    assert failure["category"] == "validation"
    assert failure["retryable"] is False
    assert failure["recovery_action"]


def test_cancelled_run_has_explicit_evidence_and_no_committed_result() -> None:
    cancelled = _runs()["quant-run-cancelled-001"]
    attempt = cancelled["attempts"][0]

    assert cancelled["status"] == "cancelled"
    assert cancelled["result_id"] is None
    assert attempt["committed_result"] is False
    assert attempt["cancel_reason"]
    assert attempt["cancel_requested_at"] < attempt["finished_at"]


def test_recovered_run_reuses_input_and_reproduces_baseline_result() -> None:
    runs = _runs()
    results = _results()
    baseline = runs["quant-run-baseline-001"]
    recovered = runs["quant-run-recovered-001"]
    first_attempt, second_attempt = recovered["attempts"]

    assert recovered["input_fingerprint"] == baseline["input_fingerprint"]
    assert first_attempt["failure"]["retryable"] is True
    assert second_attempt["recovery_of_attempt"] == first_attempt["attempt"]
    assert (
        results[recovered["result_id"]]["result_hash"]
        == results[baseline["result_id"]]["result_hash"]
    )


def test_strategy_comparison_uses_allowlist_and_exact_metric_deltas() -> None:
    comparisons = _json("comparisons.json")["comparisons"]
    comparison = next(item for item in comparisons if item["status"] == "comparable")
    runs = _runs()
    results = _results()
    left = results[runs[comparison["left_run_id"]]["result_id"]]["result_payload"]
    right = results[runs[comparison["right_run_id"]]["result_id"]]["result_payload"]

    assert comparison["compatibility"]["allowed_differences"] == [
        "strategy_version_id",
        "strategy_code_sha256",
        "parameters.lookback_sessions",
    ]
    assert comparison["human_review_required"] is True
    assert all(
        Decimal(str(right[key])) - Decimal(str(left[key])) == Decimal(str(expected))
        for key, expected in comparison["metric_deltas"].items()
    )


def test_failed_and_cancelled_runs_are_explicitly_not_comparable() -> None:
    comparisons = _json("comparisons.json")["comparisons"]
    blocked = [item for item in comparisons if item["status"] == "not_comparable"]

    assert {item["right_run_id"] for item in blocked} == {
        "quant-run-failed-001",
        "quant-run-cancelled-001",
    }
    assert all(item["blocking_reasons"] for item in blocked)
    assert all(item["metric_deltas"] is None for item in blocked)


def test_semantic_tampering_is_rejected_even_after_hash_refresh(tmp_path: Path) -> None:
    copied = tmp_path / "quant_project"
    shutil.copytree(FIXTURE_ROOT, copied)
    comparisons_path = copied / "comparisons.json"
    document = _json("comparisons.json", root=copied)
    comparison = next(item for item in document["comparisons"] if item["status"] == "comparable")
    comparison["compatibility"]["allowed_differences"].remove("parameters.lookback_sessions")
    _write_json(comparisons_path, document)
    _refresh_manifest_hash(copied, "comparisons.json")

    errors = validate(copied)

    assert "quant-comparison-strategy-001 的可比口径差异与 allowlist 不一致。" in errors


def test_results_never_cross_the_human_decision_boundary() -> None:
    document = _json("results.json")
    expected = _json("expected-contract.json")

    assert all(result["promotion_eligible"] is False for result in document["results"])
    assert all(result["human_review_status"] == "pending" for result in document["results"])
    assert document["decision_boundary"] == {
        "automatic_ranking": False,
        "automatic_strategy_adoption": False,
        "automatic_order_creation": False,
    }
    assert expected["decision_boundary"] == {
        "creates_investment_decision": False,
        "creates_order": False,
        "requires_human_review": True,
    }
