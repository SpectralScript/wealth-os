from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "apps/api/tests/fixtures/wealth_os/research_project"
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from verify_wealth_os_research_project_fixture import validate  # noqa: E402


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


def test_research_fixture_contract_is_complete_and_validation_is_read_only() -> None:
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


def test_research_fixture_hash_drift_is_rejected(tmp_path: Path) -> None:
    copied = tmp_path / "research_project"
    shutil.copytree(FIXTURE_ROOT, copied)
    evidence_path = copied / "evidence.json"
    evidence_path.write_text(
        evidence_path.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )

    errors = validate(copied)

    assert "研究样本文件 hash 漂移：evidence.json。" in errors


def test_external_materials_keep_only_stable_read_only_references() -> None:
    zotero = _json("materials/zotero-items.json")
    obsidian = _json("materials/obsidian-links.json")

    assert zotero["read_only"] is True
    assert zotero["metadata_only"] is True
    assert all(
        item["canonical_uri"].startswith("zotero://select/library/items/")
        and item["attachment"]["locator_uri"].startswith("zotero://open-pdf/library/items/")
        for item in zotero["items"]
    )
    assert obsidian["read_only"] is True
    assert obsidian["body_copied"] is False
    assert all(
        item["canonical_uri"].startswith("obsidian://open?")
        and not Path(item["relative_path"]).is_absolute()
        for item in obsidian["links"]
    )
    serialized = json.dumps([zotero, obsidian], ensure_ascii=False)
    assert "/Users/" not in serialized
    assert "full_text" not in serialized
    assert "note_body" not in serialized


def test_every_evidence_item_traces_to_material_and_hypothesis_version() -> None:
    evidence = _json("evidence.json")["evidence"]
    zotero = _json("materials/zotero-items.json")["items"]
    obsidian = _json("materials/obsidian-links.json")["links"]
    materials = {item["material_ref_id"]: item for item in [*zotero, *obsidian]}

    assert {item["direction"] for item in evidence} == {"support", "oppose"}
    assert all(item["material_ref_id"] in materials for item in evidence)
    assert all(
        item["hypothesis_ref"]["id"] == "hypothesis-margin-001"
        and item["hypothesis_ref"]["version"] in {1, 2, 3}
        for item in evidence
    )
    assert all(item["source_locator"] for item in evidence)


def test_hypothesis_versions_preserve_change_reason_and_counter_evidence() -> None:
    history = _json("hypothesis-history.json")
    versions = history["versions"]

    assert [item["version"] for item in versions] == [1, 2, 3]
    assert [item["status"] for item in versions] == [
        "superseded",
        "superseded",
        "approved",
    ]
    assert versions[0]["superseded_by_version"] == 2
    assert versions[1]["supersedes_version"] == 1
    assert versions[1]["superseded_by_version"] == 3
    assert versions[2]["supersedes_version"] == 2
    assert "evidence-oppose-001" in versions[0]["change_evidence_ids"]
    assert "evidence-oppose-002" in versions[1]["change_evidence_ids"]
    assert all(item["falsification_conditions"] for item in versions)


def test_conclusion_traces_both_directions_and_never_becomes_decision() -> None:
    conclusion = _json("conclusion.json")["conclusion"]
    evidence = {item["id"]: item for item in _json("evidence.json")["evidence"]}

    assert {evidence[evidence_id]["direction"] for evidence_id in conclusion["evidence_ids"]} == {
        "support",
        "oppose",
    }
    assert conclusion["hypothesis_ref"] == {
        "id": "hypothesis-margin-001",
        "version": 3,
    }
    assert conclusion["confirmation"]["confirmed_by_human"] is True
    assert conclusion["decision_effect"] == "none"
    assert conclusion["decision_id"] is None
    assert conclusion["creates_portfolio_fact"] is False


def test_stale_obsidian_link_retains_research_relationships() -> None:
    obsidian = _json("materials/obsidian-links.json")["links"]
    stale = next(item for item in obsidian if item["health"]["status"] == "stale")
    evidence = _json("evidence.json")["evidence"]
    conclusion = _json("conclusion.json")["conclusion"]
    expected = _json("expected-traceability.json")["degraded_connection_case"]

    assert stale["material_ref_id"] == expected["material_ref_id"]
    assert any(item["material_ref_id"] == stale["material_ref_id"] for item in evidence)
    assert stale["material_ref_id"] in conclusion["material_ref_ids"]
    assert expected["relationship_retained"] is True


def test_point_in_time_evidence_precedes_project_as_of() -> None:
    project_as_of = datetime.fromisoformat(_json("project.json")["project"]["as_of"])
    evidence = _json("evidence.json")["evidence"]
    current_hypothesis = _json("hypothesis-history.json")["versions"][-1]

    assert all(datetime.fromisoformat(item["known_at"]) <= project_as_of for item in evidence)
    assert datetime.fromisoformat(current_hypothesis["approved_at"]) <= project_as_of


def test_semantic_tampering_is_rejected_even_after_hash_refresh(tmp_path: Path) -> None:
    copied = tmp_path / "research_project"
    shutil.copytree(FIXTURE_ROOT, copied)
    conclusion_path = copied / "conclusion.json"
    document = _json("conclusion.json", root=copied)
    document["conclusion"]["evidence_ids"] = [
        evidence_id
        for evidence_id in document["conclusion"]["evidence_ids"]
        if not evidence_id.startswith("evidence-oppose-")
    ]
    _write_json(conclusion_path, document)
    _refresh_manifest_hash(copied, "conclusion.json")

    errors = validate(copied)

    assert "研究结论必须引用全部正反证据。" in errors
    assert "研究结论必须同时追溯正反证据和两类外部材料。" in errors
