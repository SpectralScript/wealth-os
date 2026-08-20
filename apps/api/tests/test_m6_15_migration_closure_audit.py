from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[3]


def _load_verifier() -> ModuleType:
    path = ROOT / "scripts/verify_wealth_os_m6_15_migration_closure.py"
    spec = importlib.util.spec_from_file_location("m6_15_closure_verifier", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_m6_15_migration_closure_audit_has_no_blockers() -> None:
    verifier = _load_verifier()

    assert verifier.validate() == []


def test_m6_15_audit_does_not_claim_non_development_or_remote_release() -> None:
    verifier = _load_verifier()
    audit = verifier._load(verifier.AUDIT_PATH)

    assert audit["scope"] == "development-only"
    assert audit["closure_status"] == "CLOSED_DEVELOPMENT_SCOPE"
    assert audit["physical_deletion_authorized"] is True
    assert audit["remote_push_tag_publish_verified"] is False
    outcomes = {
        item["control_id"]: item["outcome"]
        for item in audit["controls"]
    }
    assert outcomes["M6.15-AUD-014"] == "NOT_APPLICABLE_GREENFIELD"
    assert outcomes["M6.15-AUD-015"] == "NOT_PERFORMED_BY_REQUEST"


def test_m6_15_rejects_current_identity_document_drift(
    tmp_path: Path, monkeypatch: object
) -> None:
    verifier = _load_verifier()
    drifted = tmp_path / "migration-closure-audit.md"
    drifted.write_text(
        verifier.AUDIT_DOCUMENT_PATH.read_text(encoding="utf-8").replace(
            "wealth-quant==0.1.0a6", "wealth-quant==0.1.0a5"
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(verifier, "AUDIT_DOCUMENT_PATH", drifted)  # type: ignore[attr-defined]
    errors: list[str] = []
    verifier._validate_current_identity_documents(
        verifier._load(verifier.RELEASE_PATH),
        verifier._load(verifier.SOURCE_BASELINE_PATH),
        errors,
    )

    assert any("M6.15 Markdown 当前身份漂移" in error for error in errors)
