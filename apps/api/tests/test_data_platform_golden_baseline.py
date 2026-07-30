from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

API_ROOT = Path(__file__).parents[1]
BUNDLE = API_ROOT / "tests/fixtures/data_platform/golden_baseline"
VERIFIER = API_ROOT / "scripts/verify_data_platform_golden_baseline.py"


def canonical_json(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def semantic_hash(value: object) -> str:
    return f"sha256:{hashlib.sha256(canonical_json(value)).hexdigest()}"


def file_hash(path: Path) -> str:
    return f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"


def run_verifier(bundle: Path, *, emit_hashes: bool = False) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        str(VERIFIER),
        "--bundle",
        str(bundle),
    ]
    if emit_hashes:
        command.append("--emit-hashes")
    return subprocess.run(command, check=False, capture_output=True, text=True)


def copy_bundle(tmp_path: Path) -> Path:
    destination = tmp_path / "golden_baseline"
    shutil.copytree(BUNDLE, destination)
    return destination


def rewrite_manifest_hash(bundle: Path, manifest: dict[str, object]) -> None:
    (bundle / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (bundle / "manifest.sha256").write_text(
        semantic_hash(manifest) + "\n",
        encoding="utf-8",
    )


def test_golden_baseline_two_runs_produce_identical_hashes() -> None:
    first = run_verifier(BUNDLE, emit_hashes=True)
    second = run_verifier(BUNDLE, emit_hashes=True)

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert json.loads(first.stdout) == json.loads(second.stdout)
    result = json.loads(first.stdout)
    assert set(result["assets"]) == {
        "cn_a_daily_bars",
        "cn_a_trade_calendar",
        "cn_a_trading_statuses",
        "cn_a_adj_factors",
        "cn_a_corporate_actions",
    }
    assert all(evidence["quality_status"] == "passed" for evidence in result["assets"].values())


def test_every_export_declares_provenance_generation_temporal_semantics_and_scope() -> None:
    manifest = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))

    assert len(manifest["files"]) == 10
    for relative_path, metadata in manifest["files"].items():
        assert (BUNDLE / relative_path).is_file()
        assert metadata["source"]
        assert metadata["generation_command"]
        assert metadata["temporal_semantics"]
        assert metadata["scope"]
    assert manifest["assets"]["cn_a_daily_bars"]["temporal_semantics"]["ingested"] is None
    assert manifest["assets"]["cn_a_trade_calendar"]["temporal_semantics"]["ingested"] is None


def test_canonical_row_tampering_fails_even_after_refreshing_file_anchors(
    tmp_path: Path,
) -> None:
    bundle = copy_bundle(tmp_path)
    relative_path = "canonical/cn_a_daily_bars.jsonl"
    canonical_path = bundle / relative_path
    row = json.loads(canonical_path.read_text(encoding="utf-8"))
    row["volume"] = 1301
    canonical_path.write_text(
        json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"][relative_path]["sha256"] = file_hash(canonical_path)
    rewrite_manifest_hash(bundle, manifest)

    result = run_verifier(bundle)

    assert result.returncode == 1
    assert "canonical_hash" in result.stderr


def test_schema_tampering_fails_even_after_refreshing_manifest_anchor(
    tmp_path: Path,
) -> None:
    bundle = copy_bundle(tmp_path)
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    fields = manifest["assets"]["cn_a_daily_bars"]["schema"]
    fields[7]["type"] = "string"
    rewrite_manifest_hash(bundle, manifest)

    result = run_verifier(bundle)

    assert result.returncode == 1
    assert "volume 必须是 string" in result.stderr


@pytest.mark.parametrize("field", ["effective_at", "known_at", "ingested_at"])
def test_temporal_field_tampering_fails_after_refreshing_file_anchors(
    tmp_path: Path,
    field: str,
) -> None:
    bundle = copy_bundle(tmp_path)
    relative_path = "canonical/cn_a_trading_statuses.jsonl"
    canonical_path = bundle / relative_path
    row = json.loads(canonical_path.read_text(encoding="utf-8"))
    row[field] = "2026-07-24T13:00:00+08:00"
    canonical_path.write_text(
        json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"][relative_path]["sha256"] = file_hash(canonical_path)
    rewrite_manifest_hash(bundle, manifest)

    result = run_verifier(bundle)

    assert result.returncode == 1
    assert (
        "temporal_ranges" in result.stderr
        or "canonical_hash" in result.stderr
        or "主键" in result.stderr
    )


def test_verifier_is_decoupled_from_legacy_runtime() -> None:
    source = VERIFIER.read_text(encoding="utf-8")

    assert "from app." not in source
    assert "import app." not in source
    assert "sqlalchemy" not in source
    assert "pyarrow" not in source
