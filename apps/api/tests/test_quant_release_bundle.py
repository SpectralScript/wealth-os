"""宿主独立验证 release/v2 字节，合成发布包不能授予真实运行准入。"""

import hashlib
import json
import runpy
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
VERIFIER = runpy.run_path(str(ROOT / "scripts/verify_wealth_quant_release_bundle.py"))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture_bundle(root, requirement=None):
    contracts = {
        "fact_ownership": {
            "schema_version": "wealth-quant.fact-ownership/v2",
            "dependency_direction": "wealth-os -> wealth-quant",
            "rules": {"single_canonical_writer": True, "dual_write": "forbidden"},
        },
        "strategy_host": {"schema_version": "wealth-quant.strategy-host-contract/v3"},
        "consumer_conformance": {"schema_version": "wealth-quant.consumer-conformance/v1"},
        "safe_cli": {},
        "stable_errors": {},
        "release_build": {},
    }
    contract_records = []
    for name, value in contracts.items():
        filename = name + ".json"
        write_json(root / filename, value)
        contract_records.append(
            {"name": name, "filename": filename, "sha256": sha(root / filename)}
        )
    wheel = root / "wealth_quant-0.2.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        metadata = "Name: wealth-quant\nVersion: 0.2.0\n"
        if requirement:
            metadata += f"Requires-Dist: {requirement}\n"
        archive.writestr("wealth_quant-0.2.0.dist-info/METADATA", metadata)
        for name in ("fact_ownership", "strategy_host"):
            archive.write(root / (name + ".json"), "wealth_quant/contracts/" + name + ".json")
    with zipfile.ZipFile(root / "conformance.zip", "w") as archive:
        archive.write(root / "consumer_conformance.json", "consumer_conformance.json")
    (root / "source.tar.gz").write_bytes(b"synthetic-source-not-executed")
    for name in ("sbom.json", "licenses.json"):
        write_json(root / name, {})
    (root / "requirements.txt").write_text("filelock==3.32.3\n")
    write_json(
        root / "reproducibility.json",
        {
            "schema_version": "wealth-quant.reproducibility/v1",
            "package_version": "0.2.0",
            "source_date_epoch_required": True,
            "byte_identical": True,
            "artifacts": [
                {
                    "filename": path.name,
                    "sha256": sha(path),
                    "rebuilt_sha256": sha(path),
                    "byte_identical": True,
                }
                for path in (wheel, root / "source.tar.gz")
            ],
        },
    )
    files = {
        "wheel": wheel.name,
        "sdist": "source.tar.gz",
        "reproducibility": "reproducibility.json",
        "cyclonedx_sbom": "sbom.json",
        "license_inventory": "licenses.json",
        "core_requirements": "requirements.txt",
        "consumer_conformance_kit": "conformance.zip",
    }
    manifest = {
        "schema_version": "wealth-quant.release/v2",
        "package": {"name": "wealth-quant", "version": "0.2.0"},
        "contracts": contract_records,
        "artifacts": [{"kind": kind, "filename": name} for kind, name in files.items()],
    }
    refresh(root, manifest)
    return manifest, sha(wheel)


def refresh(root, manifest):
    manifest["artifacts"] = [x for x in manifest["artifacts"] if x["kind"] != "sha256_checksums"]
    for item in manifest["artifacts"]:
        path = root / item["filename"]
        item.update(sha256=sha(path), byte_count=path.stat().st_size)
    # 发布测试只重算合成 fixture 的外层校验和，不执行包内脚本或量化代码。
    checksums = root / "SHA256SUMS"
    checksums.write_text(
        "".join(
            f"{x['sha256']}  {x['filename']}\n"
            for x in sorted(manifest["artifacts"], key=lambda x: x["filename"])
        )
    )
    manifest["artifacts"].append(
        {
            "kind": "sha256_checksums",
            "filename": checksums.name,
            "sha256": sha(checksums),
            "byte_count": checksums.stat().st_size,
        }
    )
    write_json(root / "wealth-quant-release.json", manifest)


def test_valid_bundle_only_proves_integrity_and_does_not_install_or_admit(tmp_path):
    _, pinned = fixture_bundle(tmp_path)
    before = {p.name: sha(p) for p in tmp_path.iterdir()}
    result = VERIFIER["verify_bundle"](tmp_path, pinned, "0.2.0")
    assert result["status"] == "bundle_integrity_verified"
    assert result["artifact_count"] == 8
    assert not result["runtime_admission"] and not result["dependency_switched"]
    assert {p.name: sha(p) for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize(
    "change", ["old_schema", "version", "duplicate", "traversal", "hash", "contract"]
)
def test_bundle_rejects_old_identity_missing_or_mixed_records(tmp_path, change):
    manifest, pinned = fixture_bundle(tmp_path)
    if change == "old_schema":
        manifest["schema_version"] = "wealth-quant.release/v1"
    if change == "version":
        manifest["package"]["version"] = "0.1.0a6"
    if change == "duplicate":
        manifest["artifacts"].append(manifest["artifacts"][0])
    if change == "traversal":
        manifest["artifacts"][0]["filename"] = "../outside.whl"
    if change == "hash":
        manifest["artifacts"][0]["sha256"] = "0" * 64
    if change == "contract":
        manifest["contracts"][0]["sha256"] = "0" * 64
    write_json(tmp_path / "wealth-quant-release.json", manifest)
    with pytest.raises(ValueError):
        VERIFIER["verify_bundle"](tmp_path, pinned, "0.2.0")


def test_bundle_rejects_wheel_not_previously_pinned_by_consumer(tmp_path):
    fixture_bundle(tmp_path)
    with pytest.raises(ValueError, match="宿主已验收"):
        VERIFIER["verify_bundle"](tmp_path, "0" * 64, "0.2.0")


def test_bundle_rejects_artifact_symlink_even_if_its_bytes_match(tmp_path):
    _, pinned = fixture_bundle(tmp_path)
    original = tmp_path / "requirements.txt"
    original.rename(tmp_path / "outside.txt")
    original.symlink_to(tmp_path / "outside.txt")
    with pytest.raises(ValueError, match="链接越界"):
        VERIFIER["verify_bundle"](tmp_path, pinned, "0.2.0")


def test_bundle_rejects_changed_rebuild_proof_even_with_updated_outer_hashes(tmp_path):
    manifest, pinned = fixture_bundle(tmp_path)
    proof = json.loads((tmp_path / "reproducibility.json").read_text())
    proof["artifacts"][0]["rebuilt_sha256"] = "0" * 64
    write_json(tmp_path / "reproducibility.json", proof)
    refresh(tmp_path, manifest)
    with pytest.raises(ValueError, match="两次构建记录"):
        VERIFIER["verify_bundle"](tmp_path, pinned, "0.2.0")


@pytest.mark.parametrize("requirement", ["wealth_os>=1", "wealth-agent>=1"])
def test_bundle_rejects_library_reverse_platform_dependency(tmp_path, requirement):
    _, pinned = fixture_bundle(tmp_path, requirement=requirement)
    with pytest.raises(ValueError, match="反向依赖"):
        VERIFIER["verify_bundle"](tmp_path, pinned, "0.2.0")


def test_bundle_rejects_unversioned_rebuild_report(tmp_path):
    manifest, pinned = fixture_bundle(tmp_path)
    path = tmp_path / "reproducibility.json"
    proof = json.loads(path.read_text())
    del proof["schema_version"]
    write_json(path, proof)
    refresh(tmp_path, manifest)
    with pytest.raises(ValueError, match="重建证明"):
        VERIFIER["verify_bundle"](tmp_path, pinned, "0.2.0")


def test_bundle_rejects_embedded_agent_modules(tmp_path):
    manifest, _ = fixture_bundle(tmp_path)
    wheel = tmp_path / "wealth_quant-0.2.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "a") as archive:
        archive.writestr("wealth_agent/__init__.py", "")
    refresh(tmp_path, manifest)
    with pytest.raises(ValueError, match="宿主内部模块"):
        VERIFIER["verify_bundle"](tmp_path, sha(wheel), "0.2.0")


def test_bare_candidate_wheel_is_not_a_release_bundle(tmp_path):
    fixture_bundle(tmp_path)
    (tmp_path / "wealth-quant-release.json").unlink()
    with pytest.raises(ValueError, match="JSON 缺失"):
        VERIFIER["verify_bundle"](tmp_path, "0" * 64, "0.2.0")


def test_完整内部验证包仍不能作为部署输入(tmp_path):
    manifest, pinned = fixture_bundle(tmp_path)
    manifest["package"]["distribution_scope"] = "internal_validation_only"
    path = tmp_path / "wealth-quant-release.json"
    write_json(path, manifest)
    assert VERIFIER["verify_bundle"](tmp_path, pinned, "0.2.0")["runtime_admission"] is False
    with pytest.raises(ValueError, match="内部验证"):
        VERIFIER["verify_bundle"](
            tmp_path, pinned, "0.2.0", expected_manifest=sha(path), deployment=True
        )


def test_相同_wheel_不能替换已固定的发布清单(tmp_path):
    manifest, pinned = fixture_bundle(tmp_path)
    path = tmp_path / "wealth-quant-release.json"
    expected = sha(path)
    manifest["package"]["distribution_scope"] = "internal_validation_only"
    write_json(path, manifest)
    with pytest.raises(ValueError, match="发布清单 SHA-256"):
        VERIFIER["verify_bundle"](tmp_path, pinned, "0.2.0", expected_manifest=expected)
