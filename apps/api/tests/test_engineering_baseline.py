from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from verify_wealth_os_engineering_baseline import (  # noqa: E402
    EXPECTED_COMMANDS,
    _snapshot_digest,
    load_manifest,
    validate,
    validate_document,
)

MANIFEST_PATH = REPO_ROOT / "docs/project/wealth-os-engineering-baseline.json"


def _document() -> dict[str, Any]:
    return load_manifest(MANIFEST_PATH)


def test_current_engineering_baseline_is_valid() -> None:
    assert validate(REPO_ROOT, MANIFEST_PATH) == []


def test_worktree_snapshot_is_complete_and_self_consistent() -> None:
    document = _document()
    worktree = document["repository"]["worktree"]
    entries = worktree["entries"]

    assert worktree["summary"] == {
        "entry_count": 162,
        "modified": 58,
        "untracked": 104,
        "staged": 0,
    }
    assert worktree["entries_sha256"] == _snapshot_digest(entries)
    assert document["repository"]["current_state_policy"] == "point_in_time_only"


def test_duplicate_worktree_path_is_rejected() -> None:
    document = copy.deepcopy(_document())
    entries = document["repository"]["worktree"]["entries"]
    entries.append(copy.deepcopy(entries[0]))

    assert any("路径必须唯一" in error for error in validate_document(document))


def test_manifest_hash_drift_is_rejected(tmp_path: Path) -> None:
    document = _document()
    document["dependency_contract"]["manifests"]["package.json"] = "0" * 64
    manifest = tmp_path / "baseline.json"
    manifest.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")

    assert any(
        "package.json" in error and "hash 漂移" in error for error in validate(REPO_ROOT, manifest)
    )


def test_cli_contract_freezes_primary_entry_and_commands() -> None:
    cli = _document()["cli"]

    assert cli["primary"] == "scripts/wealth-os"
    assert cli["commands"] == EXPECTED_COMMANDS
    assert cli["environments"] == ["development", "test", "staging", "production"]


def test_legacy_cli_is_only_a_deprecated_forwarder() -> None:
    compatibility = _document()["cli"]["compatibility_entries"]

    assert compatibility == [
        {
            "path": "scripts/wealth-quant",
            "status": "deprecated_forwarder",
            "delegates_to": "scripts/wealth-os",
            "compose_project_prefix": "wealth-quant",
            "warning_required": True,
        }
    ]


def test_missing_cli_command_is_rejected() -> None:
    document = copy.deepcopy(_document())
    document["cli"]["commands"].remove("verify")

    assert any("命令集合" in error for error in validate_document(document))


def test_host_version_gaps_are_explicit_not_silently_accepted() -> None:
    toolchain = _document()["toolchain"]

    assert toolchain["python"]["observed"] == "3.9.6"
    assert toolchain["python"]["declared"] == ">=3.12"
    assert toolchain["python"]["host_satisfies_declared"] is False
    assert toolchain["npm"]["observed"] == "11.16.0"
    assert toolchain["npm"]["host_matches_declared"] is False
