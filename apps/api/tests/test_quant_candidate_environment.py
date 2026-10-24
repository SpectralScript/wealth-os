"""候选环境错误必须在公共量化调用之前阻断。"""

from __future__ import annotations

import base64
import hashlib
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.infrastructure.wealth_quant import environment

ROOT = Path(__file__).resolve().parents[3]
prepare = runpy.run_path(str(ROOT / "scripts/prepare_quant_candidate_environment.py"))
PROFILE = json.loads((ROOT / "infra/quant-candidate/environment.json").read_text())


def test_identity_is_location_independent_and_binds_inputs(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    for root in (first, second):
        root.mkdir()
        for name in environment.INPUTS:
            (root / name).write_text(name)
    assert environment.identity(first, "darwin-arm64") == environment.identity(
        second, "darwin-arm64"
    )
    assert environment.identity(first, "darwin-arm64") != environment.identity(
        first, "linux-aarch64"
    )
    (second / "requirements.lock").write_text("changed")
    assert environment.identity(first, "darwin-arm64") != environment.identity(
        second, "darwin-arm64"
    )


@pytest.mark.parametrize(
    "version,implementation,target,error",
    [
        ("3.12.10", "CPython", "darwin-arm64", "python_mismatch"),
        ("3.12.11", "PyPy", "darwin-arm64", "python_mismatch"),
        ("3.12.11", "CPython", "win32-AMD64", "platform_unsupported"),
    ],
)
def test_runtime_mismatch_blocks(
    version: str, implementation: str, target: str, error: str
) -> None:
    assert error in environment.verify_runtime(PROFILE, version, implementation, target)


@pytest.mark.parametrize("value", ["../production", "storage", "storage/work"])
def test_storage_escape_or_overlap_blocks(tmp_path: Path, value: str) -> None:
    storage = {**PROFILE["storage"], "artifacts": value}
    with pytest.raises(ValueError):
        environment.storage_paths(tmp_path, storage)


def test_storage_symlink_cannot_reach_old_runtime(tmp_path: Path) -> None:
    (tmp_path / "storage").mkdir()
    (tmp_path / "storage/artifacts").symlink_to(tmp_path.parent, target_is_directory=True)
    with pytest.raises(ValueError, match="越界"):
        environment.storage_paths(tmp_path, PROFILE["storage"])


def test_sample_environment_does_not_inherit_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TUSHARE_TOKEN", "private-value")
    monkeypatch.setenv("PYTHONPATH", "/some/source")
    child = prepare["child_environment"](tmp_path)
    assert "TUSHARE_TOKEN" not in child and "PYTHONPATH" not in child
    assert child["TMPDIR"] == str(tmp_path / "storage/work")


def test_changed_wheel_blocks_before_destination_creation(tmp_path: Path) -> None:
    wheel = tmp_path / "candidate.whl"
    wheel.write_bytes(b"wrong candidate")
    destination = tmp_path / "new"
    with pytest.raises(ValueError, match="摘要不符"):
        prepare["prepare"](
            destination,
            wheel,
            target="darwin-arm64",
            wheelhouse=None,
            offline=True,
            stage_only=True,
            uv="uv",
        )
    assert not destination.exists()


def test_existing_destination_is_never_overwritten(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="已存在"):
        prepare["prepare"](
            tmp_path,
            tmp_path / "unused.whl",
            target="darwin-arm64",
            wheelhouse=None,
            offline=True,
            stage_only=True,
            uv="uv",
        )


def test_each_platform_selects_complete_core_closure() -> None:
    for target in PROFILE["platforms"]:
        artifacts = prepare["selected_artifacts"](PROFILE, target)
        assert sorted(a["name"] for a in artifacts) == ["filelock", "pyarrow"]
        assert all(len(a["sha256"]) == 64 for a in artifacts)


def test_lock_and_image_match_environment_profile() -> None:
    lock = (ROOT / "infra/quant-candidate/requirements.lock").read_text()
    requirements = [line for line in lock.splitlines() if line and not line.startswith("#")]
    assert len(requirements) == len(PROFILE["packages"])
    for name, version in PROFILE["packages"].items():
        row = next(line for line in requirements if line.startswith(name + "=="))
        assert row.split()[0] == f"{name}=={version}"
        hashes = {part.removeprefix("--hash=sha256:") for part in row.split()[1:]}
        expected = (
            {PROFILE["candidate"]["sha256"]}
            if name == "wealth-quant"
            else {a["sha256"] for a in PROFILE["dependency_artifacts"] if a["name"] == name}
        )
        assert hashes == expected
    dockerfile = (ROOT / "infra/quant-candidate/Dockerfile").read_text()
    assert (
        f"FROM {PROFILE['python_image']['tag']}@{PROFILE['python_image']['index_digest']}"
        in dockerfile
    )


def test_environment_evidence_is_current_and_never_release_admission() -> None:
    evidence = json.loads(
        (ROOT / "docs/project/wealth-quant-environment-evidence.json").read_text()
    )
    for path, expected in evidence["input_sha256"].items():
        assert environment.digest(ROOT / path) == expected, path
    for target in ("macos", "linux_arm64"):
        assert evidence[target]["status"] == "ready_for_candidate_validation"
        assert evidence[target]["release_admitted"] is False
    assert evidence["macos"]["sample"] == evidence["linux_arm64"]["sample"]


def test_missing_dependency_is_explicit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(environment.importlib.metadata, "distributions", lambda: [])
    assert "dependency_missing:filelock" in environment.verify_packages(
        {"filelock": "3.32.3"}, tmp_path
    )


def test_changed_installed_file_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "filelock.py"
    source.write_text("changed")
    reference = base64.urlsafe_b64encode(hashlib.sha256(b"original").digest()).decode().rstrip("=")
    entry = SimpleNamespace(hash=SimpleNamespace(mode="sha256", value=reference))
    distribution = SimpleNamespace(
        metadata={"Name": "filelock"}, version="3.32.3", files=[entry], locate_file=lambda _: source
    )
    monkeypatch.setattr(environment.importlib.metadata, "distributions", lambda: [distribution])
    assert environment.verify_packages({"filelock": "3.32.3"}, tmp_path) == [
        "package_integrity_mismatch:filelock"
    ]
