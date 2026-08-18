#!/usr/bin/env python3
"""校验 WealthOS 只消费经过独立发布的 WealthQuant 不可变制品。"""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from collections.abc import Mapping
from email.parser import BytesParser
from pathlib import Path
from typing import cast

ROOT = Path(__file__).parents[1]
API_ROOT = ROOT / "apps/api"
VENDOR = API_ROOT / "vendor"
RELEASE = VENDOR / "wealth-quant-release.json"
FACT_CONTRACT = VENDOR / "wealth-quant-fact-ownership-v1.json"
PYPROJECT = API_ROOT / "pyproject.toml"
LOCK = API_ROOT / "uv.lock"
FORBIDDEN_DEPENDENCIES = ("fastapi", "wealth-os", "sqlalchemy", "celery")
RETIRED_IMPLEMENTATIONS = (
    "apps/api/app/api/sandbox_gateway.py",
    "apps/api/app/api/v1/backtests.py",
    "apps/api/app/backtesting/base.py",
    "apps/api/app/backtesting/contracts.py",
    "apps/api/app/backtesting/engine.py",
    "apps/api/app/backtesting/engine_comparison.py",
    "apps/api/app/backtesting/execution.py",
    "apps/api/app/backtesting/python_runner.py",
    "apps/api/app/backtesting/rules.py",
    "apps/api/app/backtesting/strategy_validation.py",
    "apps/api/app/backtesting/vectorized_scan.py",
    "apps/api/app/research/qlib_workflow.py",
    "apps/api/app/sandbox/executor.py",
    "apps/api/app/sandbox/protocol.py",
    "apps/api/app/sandbox/runner.py",
    "apps/api/app/services/research_jobs.py",
    "apps/api/app/services/backtests.py",
    "apps/api/app/workers/research_tasks.py",
    "apps/api/tests/test_qlib_workflow.py",
    "apps/web/src/features/research/qlib-workflow-panel.tsx",
    "apps/web/src/features/research/research-strategy-panel.tsx",
    "apps/web/src/features/research/use-python-research-jobs.ts",
    "apps/web/src/features/research/use-python-research-jobs.test.tsx",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load(path: Path) -> dict[str, object]:
    value: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.relative_to(ROOT)} 顶层必须是 object。")
    return cast(dict[str, object], value)


def validate() -> list[str]:
    errors: list[str] = []
    try:
        release = _load(RELEASE)
        contract = _load(FACT_CONTRACT)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [f"发布输入无效：{exc}"]

    if release.get("schema_version") != "wealth-quant.release/v1":
        errors.append("release schema_version 必须为 wealth-quant.release/v1。")
    package = release.get("package")
    if not isinstance(package, Mapping):
        return errors + ["release.package 必须是 object。"]
    name = package.get("name")
    version = package.get("version")
    if name != "wealth-quant" or not isinstance(version, str) or not version:
        errors.append("release.package 必须登记 wealth-quant 非空版本。")
        return errors

    artifacts = release.get("artifacts")
    wheel_records = (
        [item for item in artifacts if isinstance(item, Mapping) and item.get("kind") == "wheel"]
        if isinstance(artifacts, list)
        else []
    )
    if len(wheel_records) != 1:
        errors.append("release 必须登记唯一 wheel。")
        return errors
    wheel_record = wheel_records[0]
    filename = wheel_record.get("filename")
    expected_hash = wheel_record.get("sha256")
    if not isinstance(filename, str) or not isinstance(expected_hash, str):
        errors.append("wheel filename/sha256 必须是字符串。")
        return errors
    wheel = VENDOR / filename
    if not wheel.is_file():
        errors.append(f"受控 wheel 不存在：{filename}。")
        return errors
    if _sha256(wheel) != expected_hash:
        errors.append("受控 wheel hash 与独立发布清单不一致。")

    vendored_wheels = sorted(VENDOR.glob("wealth_quant-*.whl"))
    if vendored_wheels != [wheel]:
        errors.append("vendor 目录必须只保留当前 release 登记的一个 WealthQuant wheel。")

    fact_release = release.get("fact_ownership")
    if not isinstance(fact_release, Mapping):
        errors.append("release 缺少 fact_ownership。")
    else:
        if fact_release.get("schema_version") != "wealth-quant.fact-ownership/v1":
            errors.append("release 的事实契约 schema 无效。")
        if fact_release.get("sha256") != _sha256(FACT_CONTRACT):
            errors.append("vendored 事实契约与发布清单 hash 不一致。")

    _validate_fact_contract(contract, errors)
    _validate_consumer_lock(version, filename, expected_hash, errors)
    _validate_wheel(wheel, contract, version, errors)
    _validate_retired_implementations(errors)
    return errors


def _validate_fact_contract(contract: Mapping[str, object], errors: list[str]) -> None:
    if contract.get("schema_version") != "wealth-quant.fact-ownership/v1":
        errors.append("事实契约 schema_version 无效。")
    if contract.get("dependency_direction") != "wealth-os -> wealth-quant":
        errors.append("依赖方向必须唯一为 wealth-os -> wealth-quant。")
    rules = contract.get("rules")
    if not isinstance(rules, Mapping):
        errors.append("事实契约缺少 rules。")
    elif (
        rules.get("single_canonical_writer") is not True
        or rules.get("dual_write") != "forbidden"
        or rules.get("fallback_after_cutover") != "forbidden"
    ):
        errors.append("事实契约必须禁止双写和切换后旧实现回退。")
    groups = contract.get("fact_groups")
    if not isinstance(groups, list) or len(groups) < 10:
        errors.append("事实契约必须完整登记两工程事实组。")
        return
    names: set[str] = set()
    owners: set[str] = set()
    for item in groups:
        if not isinstance(item, Mapping):
            errors.append("fact_groups 每项必须是 object。")
            continue
        fact_group = item.get("fact_group")
        owner = item.get("canonical_owner")
        writer = item.get("canonical_writer")
        identity = item.get("identity")
        if not isinstance(fact_group, str) or not fact_group:
            errors.append("事实组名称不能为空。")
            continue
        if fact_group in names:
            errors.append(f"事实组重复：{fact_group}。")
        names.add(fact_group)
        if owner not in {"wealth-quant", "wealth-os"}:
            errors.append(f"{fact_group} 的 canonical_owner 无效。")
        else:
            owners.add(str(owner))
            writer_prefix = "wealth_quant." if owner == "wealth-quant" else "wealth_os."
            if not isinstance(writer, str) or not writer.startswith(writer_prefix):
                errors.append(f"{fact_group} 的 canonical_writer 与 owner 不一致。")
        if not isinstance(identity, list) or not identity:
            errors.append(f"{fact_group} 缺少稳定 identity。")
    if owners != {"wealth-quant", "wealth-os"}:
        errors.append("事实契约必须同时登记 WealthQuant 和 WealthOS owner。")


def _validate_consumer_lock(
    version: str,
    filename: str,
    wheel_hash: str,
    errors: list[str],
) -> None:
    pyproject = PYPROJECT.read_text(encoding="utf-8")
    lock = LOCK.read_text(encoding="utf-8")
    required_markers = (
        f'"wealth-quant=={version}"',
        f'"wealth-quant[qlib]=={version}"',
        f'wealth-quant = {{ path = "vendor/{filename}" }}',
    )
    for marker in required_markers:
        if marker not in pyproject:
            errors.append(f"pyproject 未精确绑定独立发布制品：{marker}。")
    for marker in ('qlib-native = [', '"pyqlib==', '"qlib",', '"qlib.*",'):
        if marker in pyproject:
            errors.append(f"WealthOS 不得重新声明平台内 Qlib 依赖或类型边界：{marker}。")
    for marker in (
        f'version = "{version}"',
        f'path = "vendor/{filename}"',
        f'hash = "sha256:{wheel_hash}"',
    ):
        if marker not in lock:
            errors.append(f"uv.lock 未绑定发布清单：{marker}。")


def _validate_wheel(
    wheel: Path,
    contract: Mapping[str, object],
    version: str,
    errors: list[str],
) -> None:
    try:
        with zipfile.ZipFile(wheel) as archive:
            names = archive.namelist()
            if any(name.startswith(("wealth_os/", "app/")) for name in names):
                errors.append("WealthQuant wheel 不得携带 WealthOS 内部模块。")
            contract_name = "wealth_quant/contracts/fact-ownership-v1.json"
            if contract_name not in names:
                errors.append("WealthQuant wheel 未内置事实所有权契约。")
            else:
                packaged_contract: object = json.loads(archive.read(contract_name))
                if packaged_contract != contract:
                    errors.append("wheel 内事实契约与 vendored 契约不一致。")
            metadata_names = [name for name in names if name.endswith(".dist-info/METADATA")]
            if len(metadata_names) != 1:
                errors.append("WealthQuant wheel 必须有唯一 METADATA。")
                return
            metadata = BytesParser().parsebytes(archive.read(metadata_names[0]))
            if metadata.get("Name") != "wealth-quant" or metadata.get("Version") != version:
                errors.append("WealthQuant wheel METADATA 名称或版本不匹配。")
            requirements = [value.lower() for value in metadata.get_all("Requires-Dist", [])]
            for forbidden in FORBIDDEN_DEPENDENCIES:
                if any(value.startswith(forbidden) for value in requirements):
                    errors.append(f"WealthQuant wheel 出现禁止依赖：{forbidden}。")
    except (OSError, ValueError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        errors.append(f"WealthQuant wheel 无效：{exc}")


def _validate_retired_implementations(errors: list[str]) -> None:
    for relative in RETIRED_IMPLEMENTATIONS:
        if (ROOT / relative).exists():
            errors.append(f"M6.9 已退役旧实现不得恢复：{relative}。")
    job_types = (API_ROOT / "app/jobs/types.py").read_text(encoding="utf-8")
    if 'QLIB_WORKFLOW = "qlib_workflow"' in job_types:
        errors.append("旧 Qlib JobType 不得恢复；只允许 quant_qlib_workflow。")


def main() -> int:
    errors = validate()
    if errors:
        print("WealthQuant 独立发布与事实归属门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthQuant 独立发布门禁通过：单向依赖、唯一 wheel、内容 hash、"
        "事实契约和禁止平台依赖均已核验。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
