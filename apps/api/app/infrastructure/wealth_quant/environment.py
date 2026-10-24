"""候选环境的宿主身份与就绪检查；不装配应用，也不实现量化计算。"""

from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.metadata
import json
import platform
import runpy
import sys
import sysconfig
import tempfile
from pathlib import Path
from typing import Any

OPERATION = "risk.calculate"
INPUTS = (
    "environment.json",
    "requirements.lock",
    "sample.py",
    "risk.json",
    "check.py",
    "Dockerfile",
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity(root: Path, target: str) -> dict[str, Any]:
    inputs = {name: digest(root / name) for name in INPUTS}
    content = {"target": target, "inputs": inputs}
    encoded = json.dumps(content, sort_keys=True, separators=(",", ":")).encode()
    return {**content, "environment_id": "sha256:" + hashlib.sha256(encoded).hexdigest()}


def verify_runtime(
    profile: dict[str, Any], version: str, implementation: str, target: str
) -> list[str]:
    errors = []
    if version != profile["python"] or implementation != profile["implementation"]:
        errors.append("python_mismatch")
    if target not in profile["platforms"]:
        errors.append("platform_unsupported")
    return errors


def verify_packages(expected: dict[str, str], prefix: Path) -> list[str]:
    errors = []
    installed = {
        d.metadata["Name"].lower().replace("_", "-"): d for d in importlib.metadata.distributions()
    }
    if set(installed) != set(expected):
        errors.append("package_set_mismatch")
    for name, version in expected.items():
        distribution = installed.get(name)
        if distribution is None:
            errors.append(f"dependency_missing:{name}")
            continue
        if distribution.version != version:
            errors.append(f"dependency_version_mismatch:{name}")
        files = distribution.files
        if not files:
            errors.append(f"package_record_missing:{name}")
            continue
        for entry in files:
            path = Path(str(distribution.locate_file(entry))).resolve()
            if not path.is_relative_to(prefix) or not path.is_file():
                errors.append(f"package_location_invalid:{name}")
                break
            if entry.hash:
                if entry.hash.mode != "sha256":
                    errors.append(f"package_hash_unsupported:{name}")
                    break
                actual = base64.urlsafe_b64encode(hashlib.sha256(path.read_bytes()).digest())
                if actual.decode().rstrip("=") != entry.hash.value:
                    errors.append(f"package_integrity_mismatch:{name}")
                    break
            elif path.suffix in {".py", ".so", ".dylib"}:
                errors.append(f"package_hash_missing:{name}")
                break
    return errors


def storage_paths(root: Path, storage: dict[str, str]) -> dict[str, Path]:
    paths = {name: (root / value).resolve() for name, value in storage.items()}
    if set(paths) != {"artifacts", "work", "logs"}:
        raise ValueError("存储目录配置不完整。")
    for name, path in paths.items():
        if not path.is_relative_to(root / "storage") or path == root / "storage":
            raise ValueError("存储目录越界。")
        if any(
            path.is_relative_to(other) or other.is_relative_to(path)
            for key, other in paths.items()
            if key != name
        ):
            raise ValueError("存储目录不能互相包含。")
    return paths


def check(root: Path, operation: str, *, sample: bool = False) -> dict[str, Any]:
    root = root.resolve()
    profile = json.loads((root / "environment.json").read_text())
    target = sys.platform + "-" + platform.machine()
    current = identity(root, target)
    errors = []
    if profile.get("schema_version") != "wealth-os.quant-environment/v1":
        errors.append("profile_schema_invalid")
    if profile.get("extras") != [] or profile.get("purpose") != "candidate_validation_only":
        errors.append("profile_scope_invalid")
    if operation != OPERATION or operation not in profile["operations"]:
        errors.append("operation_unsupported")
    elif profile["operations"][operation] != {
        "credentials": [],
        "workspace_required": False,
        "persistence": "public_artifact_store",
    }:
        errors.append("operation_configuration_invalid")
    if json.loads((root / "identity.json").read_text()) != current:
        errors.append("environment_identity_mismatch")
    errors.extend(
        verify_runtime(profile, platform.python_version(), platform.python_implementation(), target)
    )
    prefix = Path(sys.prefix).resolve()
    if prefix != root / ".venv" or sys.prefix == sys.base_prefix or not sys.flags.isolated:
        errors.append("interpreter_not_isolated")
    errors.extend(verify_packages(profile["packages"], prefix))
    try:
        paths = storage_paths(root, profile["storage"])
        for path in paths.values():
            # 只探测预先装配的目录，不在就绪检查中隐式创建运行数据。
            with tempfile.TemporaryFile(dir=path) as stream:
                stream.write(b"wealth-os-readiness")
                stream.flush()
    except (OSError, ValueError):
        errors.append("storage_unavailable")
    result = {
        "schema_version": "wealth-os.quant-environment-readiness/v1",
        "environment_id": current["environment_id"],
        "target": target,
        "python": platform.python_version(),
        "operation": operation,
        "status": "blocked" if errors else "ready_for_candidate_validation",
        "errors": errors,
        "release_admitted": False,
        "runtime_fingerprint": {
            "python_binary_sha256": digest(Path(sys.executable).resolve()),
            "soabi": sysconfig.get_config_var("SOABI"),
            "implementation": platform.python_implementation(),
        },
    }
    actual_identity = {
        "specification": current["environment_id"],
        "runtime": result["runtime_fingerprint"],
    }
    result["execution_environment_id"] = (
        "sha256:"
        + hashlib.sha256(
            json.dumps(actual_identity, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    )
    if not errors:
        try:
            # 复用 S01 公共 API 黄金样本；不新增第二个生产 Gateway。
            import importlib

            for module, symbols in {
                "wealth_quant.risk": ("calculate_portfolio_risk",),
                "wealth_quant.artifacts": ("ArtifactKind", "LocalArtifactStore"),
            }.items():
                loaded = importlib.import_module(module)
                if not loaded.__file__ or not Path(loaded.__file__).resolve().is_relative_to(
                    prefix
                ):
                    raise ValueError("量化导入来源越界。")
                for symbol in symbols:
                    getattr(loaded, symbol)
            if sample:
                sample_runner = runpy.run_path(str(root / "sample.py"))["run_child"]
                package_file = importlib.import_module("wealth_quant").__file__
                if not package_file:
                    raise ValueError("量化包缺少安装位置。")
                package_root = Path(package_file).parent.parent
                # 临时制品也必须落在宿主注入的候选存储中。
                tempfile.tempdir = str(paths["artifacts"])
                try:
                    result["sample"] = sample_runner(package_root, root / "risk.json")
                finally:
                    tempfile.tempdir = None
        except Exception as error:
            result["status"] = "blocked"
            errors.append(f"public_api_check_failed:{type(error).__name__}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--operation", default=OPERATION)
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()
    try:
        report = check(args.root, args.operation, sample=args.sample)
    except (OSError, ValueError, KeyError, TypeError) as error:
        report = {
            "status": "blocked",
            "errors": [f"environment_input_invalid:{type(error).__name__}"],
            "release_admitted": False,
        }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "ready_for_candidate_validation" else 1


if __name__ == "__main__":
    raise SystemExit(main())
