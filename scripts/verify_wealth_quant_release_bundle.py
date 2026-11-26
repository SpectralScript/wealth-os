#!/usr/bin/env python3
"""独立核对库侧 release/v2 包的字节与内置契约；不安装、切换或授予运行准入。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from email.parser import BytesParser
from pathlib import Path
from typing import Any

ARTIFACT_KINDS = {
    "wheel",
    "sdist",
    "reproducibility",
    "cyclonedx_sbom",
    "license_inventory",
    "core_requirements",
    "consumer_conformance_kit",
    "sha256_checksums",
}
CONTRACT_NAMES = {
    "fact_ownership",
    "strategy_host",
    "safe_cli",
    "stable_errors",
    "release_build",
    "consumer_conformance",
}
FORBIDDEN_DEPENDENCIES = {"wealth-os", "wealth-agent", "fastapi", "sqlalchemy", "celery"}


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def sha256(value: object) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("发布输入必须使用完整的小写 SHA-256。")
    return value


def filename(value: object) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value in {".", ".."}
        or Path(value).name != value
        or "/" in value
        or "\\" in value
    ):
        raise ValueError("发布成员必须是当前目录中的文件名。")
    return value


def load_json(path: Path, *, expected_sha256: str | None = None) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError("发布 JSON 缺失、过大或使用符号链接。")
    payload = path.read_bytes()
    if expected_sha256 is not None and hashlib.sha256(payload).hexdigest() != sha256(
        expected_sha256
    ):
        raise ValueError("发布清单 SHA-256 与宿主固定输入不一致。")
    value = json.loads(payload.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("发布 JSON 顶层必须是对象。")
    return value


def records(value: object, key: str, required: set[str]) -> dict[str, dict[str, Any]]:
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError("发布清单的成员记录必须是对象数组。")
    result = {item.get(key): item for item in value if isinstance(item.get(key), str)}
    if len(result) != len(value) or set(result) != required:
        raise ValueError("发布成员集合缺失、重复或不是当前 release/v2 契约。")
    return result


def archive_contract(archive: zipfile.ZipFile, member: str, expected: str) -> dict[str, Any]:
    if archive.namelist().count(member) != 1 or archive.getinfo(member).file_size > 1024 * 1024:
        raise ValueError("内置契约缺失、重复或过大。")
    payload = archive.read(member)
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("内置公共契约与发布清单 hash 不一致。")
    value = json.loads(payload.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("内置公共契约必须是对象。")
    return value


def verify_bundle(
    bundle: Path,
    expected_wheel: str,
    expected_version: str,
    *,
    expected_manifest: str | None = None,
    deployment: bool = False,
) -> dict[str, Any]:
    sha256(expected_wheel)
    root = bundle.resolve(strict=True)
    manifest_path = root / "wealth-quant-release.json"
    manifest = load_json(manifest_path, expected_sha256=expected_manifest)
    manifest_sha = expected_manifest or digest(manifest_path)
    package = manifest["package"]
    if (
        manifest.get("schema_version") != "wealth-quant.release/v2"
        or package.get("name") != "wealth-quant"
        or package.get("version") != expected_version
    ):
        raise ValueError("发布 Schema、包名或版本与消费方固定输入不一致。")
    if deployment:
        if expected_manifest is None:
            raise ValueError("部署必须固定发布清单 SHA-256。")
        scope = package.get("distribution_scope")
        if (
            not isinstance(scope, str)
            or not scope.strip()
            or scope == "internal_validation_only"
        ):
            raise ValueError("发布包分发范围仅限内部验证或尚未声明，不能用于部署。")
    artifacts = records(manifest["artifacts"], "kind", ARTIFACT_KINDS)
    contracts = records(manifest["contracts"], "name", CONTRACT_NAMES)
    names = [filename(item["filename"]) for item in artifacts.values()]
    if len(names) != len(set(names)):
        raise ValueError("不同发布成员不能复用同一文件名。")
    for item in artifacts.values():
        path = root / filename(item["filename"])
        size = item["byte_count"]
        if (
            path.is_symlink()
            or not path.is_file()
            or type(size) is not int
            or size <= 0
            or path.stat().st_size != size
            or digest(path) != sha256(item["sha256"])
        ):
            raise ValueError("发布成员缺失、链接越界、大小或 hash 不一致。")
    for item in contracts.values():
        filename(item["filename"])
        sha256(item["sha256"])
    wheel = artifacts["wheel"]
    if wheel["sha256"] != expected_wheel:
        raise ValueError("发布 wheel 与宿主已验收的固定 wheel hash 不一致。")
    with zipfile.ZipFile(root / wheel["filename"]) as archive:
        members = archive.namelist()
        if len(members) != len(set(members)):
            raise ValueError("wheel 不得包含重复成员。")
        metadata = [name for name in members if name.endswith(".dist-info/METADATA")]
        if len(metadata) != 1:
            raise ValueError("wheel 必须包含唯一 METADATA。")
        info = BytesParser().parsebytes(archive.read(metadata[0]))
        if info.get("Name") != "wealth-quant" or info.get("Version") != expected_version:
            raise ValueError("wheel METADATA 与发布身份不一致。")
        for requirement in info.get_all("Requires-Dist", []):
            name = re.split(r"[<>=\[;!~\s]", requirement, maxsplit=1)[0].lower().replace("_", "-")
            if name in FORBIDDEN_DEPENDENCIES:
                raise ValueError("WealthQuant 不得反向依赖平台或宿主框架。")
        if any(name.startswith(("wealth_os/", "wealth_agent/", "app/")) for name in members):
            raise ValueError("wheel 不得携带宿主内部模块。")
        schemas = {}
        for name, schema in (
            ("fact_ownership", "wealth-quant.fact-ownership/v2"),
            ("strategy_host", "wealth-quant.strategy-host-contract/v3"),
        ):
            contract = contracts[name]
            value = archive_contract(
                archive, "wealth_quant/contracts/" + contract["filename"], contract["sha256"]
            )
            if value.get("schema_version") != schema:
                raise ValueError("wheel 内公共契约 Schema 不匹配。")
            schemas[name] = schema
            if name == "fact_ownership" and (
                value.get("dependency_direction") != "wealth-os -> wealth-quant"
                or value.get("rules", {}).get("single_canonical_writer") is not True
                or value.get("rules", {}).get("dual_write") != "forbidden"
            ):
                raise ValueError("事实契约必须保持单向依赖、唯一 writer 和禁止双写。")
    with zipfile.ZipFile(root / artifacts["consumer_conformance_kit"]["filename"]) as archive:
        contract = contracts["consumer_conformance"]
        value = archive_contract(archive, contract["filename"], contract["sha256"])
        if value.get("schema_version") != "wealth-quant.consumer-conformance/v1":
            raise ValueError("消费方 conformance 契约 Schema 不匹配。")
    expected_checksums = "".join(
        f"{item['sha256']}  {item['filename']}\n"
        for item in sorted(artifacts.values(), key=lambda item: item["filename"])
        if item["kind"] != "sha256_checksums"
    )
    if (root / artifacts["sha256_checksums"]["filename"]).read_text() != expected_checksums:
        raise ValueError("独立校验和与发布成员不一致。")
    reproducibility = load_json(root / artifacts["reproducibility"]["filename"])
    rebuilt = records(
        reproducibility["artifacts"],
        "filename",
        {
            artifacts["wheel"]["filename"],
            artifacts["sdist"]["filename"],
        },
    )
    if (
        reproducibility.get("schema_version") != "wealth-quant.reproducibility/v1"
        or reproducibility.get("package_version") != expected_version
        or reproducibility.get("byte_identical") is not True
        or reproducibility.get("source_date_epoch_required") is not True
    ):
        raise ValueError("重建证明没有绑定当前版本和两次相同字节。")
    for kind in ("wheel", "sdist"):
        item = artifacts[kind]
        proof = rebuilt[item["filename"]]
        if (
            proof.get("sha256") != item["sha256"]
            or proof.get("rebuilt_sha256") != item["sha256"]
            or proof.get("byte_identical") is not True
        ):
            raise ValueError("两次构建记录与当前发布字节不一致。")
    return {
        "schema_version": "wealth-os.release-bundle-check/v1",
        "status": "bundle_integrity_verified",
        "package_version": expected_version,
        "wheel_sha256": expected_wheel,
        "manifest_sha256": manifest_sha,
        "artifact_count": len(artifacts),
        "embedded_contracts": schemas,
        "runtime_admission": False,
        "dependency_switched": False,
        "remaining": ["库侧正式交付确认", "宿主 conformance 与运行时验收", "CI 和旧入口迁移"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--wheel-sha256", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--manifest-sha256")
    parser.add_argument(
        "--deployment", action="store_true", help="校验非开发部署的发布包前置条件"
    )
    args = parser.parse_args()
    try:
        report = verify_bundle(
            args.bundle,
            args.wheel_sha256,
            args.version,
            expected_manifest=args.manifest_sha256,
            deployment=args.deployment,
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile) as error:
        print(f"发布包核验阻断：{error}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
