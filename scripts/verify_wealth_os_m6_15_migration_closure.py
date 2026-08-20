#!/usr/bin/env python3
"""验证 M6.15 development-only WealthQuant 迁移关闭审计。"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[1]
QUANT_ROOT = ROOT.parent / "wealth-quant"
AUDIT_PATH = ROOT / "docs/project/wealth-quant-m6-15-migration-closure-audit.json"
AUDIT_DOCUMENT_PATH = ROOT / "docs/project/wealth-quant-m6-15-migration-closure-audit.md"
DELIVERY_FREEZE_PATH = ROOT / "docs/project/wealth-os-m6-22-delivery-freeze.md"
SOURCE_DOCUMENT_PATH = ROOT / "docs/project/source-baseline.md"
RELEASE_PATH = ROOT / "apps/api/vendor/wealth-quant-release.json"
FACT_PATH = ROOT / "apps/api/vendor/wealth-quant-fact-ownership-v1.json"
SOURCE_BASELINE_PATH = ROOT / "apps/api/vendor/wealth-quant-m6-15-source-baseline.json"
EXPECTED_CONTROL_OUTCOMES = {
    **{f"M6.15-AUD-{index:03d}": "PASS" for index in range(1, 14)},
    "M6.15-AUD-014": "NOT_APPLICABLE_GREENFIELD",
    "M6.15-AUD-015": "NOT_PERFORMED_BY_REQUEST",
}
ALLOWED_WEALTH_QUANT_IMPORTERS = {
    "apps/api/app/infrastructure/wealth_quant/gateway.py",
}
FORBIDDEN_QUANT_IMPORT_ROOTS = {"app", "wealth_os", "fastapi", "sqlalchemy", "celery"}
PRIOR_CLOSURE_VERIFIERS = (
    "verify_wealth_quant_migration_inventory.py",
    "verify_wealth_quant_release.py",
    "verify_wealth_os_m6_1_evidence.py",
    "verify_wealth_quant_retirement.py",
    "verify_wealth_os_m6_12_data_fact_cutover.py",
    "verify_wealth_os_m6_13_quant_orm_closure.py",
)


def _load(path: Path) -> dict[str, object]:
    value: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} 顶层必须是 object。")
    return cast(dict[str, object], value)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _wealth_quant_evidence_paths(audit: Mapping[str, object]) -> set[str]:
    result: set[str] = set()
    controls = audit.get("controls")
    if not isinstance(controls, list):
        return result
    for control in controls:
        if not isinstance(control, Mapping):
            continue
        evidence = control.get("evidence")
        if not isinstance(evidence, list):
            continue
        for reference in evidence:
            if (
                isinstance(reference, Mapping)
                and reference.get("repository") == "wealth-quant"
                and isinstance(reference.get("path"), str)
            ):
                result.add(cast(str, reference["path"]))
    return result


def _validate_source_baseline(
    audit: Mapping[str, object], release: Mapping[str, object], errors: list[str]
) -> dict[str, object]:
    baseline = _load(SOURCE_BASELINE_PATH)
    if baseline.get("schema_version") != "wealth-os.wealth-quant-source-baseline/v1":
        errors.append("M6.15 跨仓库源码基线 Schema 无效。")
    if baseline.get("milestone") != "M6.15":
        errors.append("跨仓库源码基线没有绑定 M6.15。")

    repositories = baseline.get("repositories")
    audit_repositories = audit.get("repositories")
    if not isinstance(repositories, Mapping) or not isinstance(audit_repositories, Mapping):
        errors.append("M6.15 跨仓库源码基线缺少仓库身份。")
    else:
        for name in ("wealth-os", "wealth-quant"):
            frozen = repositories.get(name)
            audited = audit_repositories.get(name)
            if not isinstance(frozen, Mapping) or not isinstance(audited, Mapping):
                errors.append(f"M6.15 跨仓库源码基线缺少 {name}。")
                continue
            if frozen.get("remote") != audited.get("remote"):
                errors.append(f"M6.15 {name} remote 与关闭审计不一致。")
            if not isinstance(frozen.get("commit"), str) or re.fullmatch(
                r"[0-9a-f]{40,64}", cast(str, frozen.get("commit"))
            ) is None:
                errors.append(f"M6.15 {name} commit 基线无效。")

    package = baseline.get("wealth_quant_package")
    release_package = release.get("package")
    if not isinstance(package, Mapping) or not isinstance(release_package, Mapping):
        errors.append("M6.15 源码基线缺少 WealthQuant package 身份。")
    else:
        for key in ("name", "version"):
            if package.get(key) != release_package.get(key):
                errors.append(f"M6.15 源码基线 package {key} 与 release 不一致。")
        if package.get("release_manifest_sha256") != _sha256(RELEASE_PATH):
            errors.append("M6.15 源码基线的 release manifest hash 漂移。")
        if package.get("forbidden_import_roots") != sorted(FORBIDDEN_QUANT_IMPORT_ROOTS):
            errors.append("M6.15 源码基线的禁止反向依赖集合漂移。")
        if package.get("forbidden_import_count") != 0:
            errors.append("M6.15 源码基线存在平台反向依赖。")

    evidence_hashes = baseline.get("wealth_quant_evidence_sha256")
    expected_paths = _wealth_quant_evidence_paths(audit)
    if not isinstance(evidence_hashes, Mapping) or set(evidence_hashes) != expected_paths:
        errors.append("M6.15 WealthQuant 证据 hash 清单与关闭审计不一致。")
    elif any(
        not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None
        for value in evidence_hashes.values()
    ):
        errors.append("M6.15 WealthQuant 证据 hash 清单包含无效值。")
    return baseline


def _validate_audit(audit: Mapping[str, object], errors: list[str]) -> None:
    expected_scalars = {
        "schema_version": "wealth-os.wealth-quant-migration-closure-audit/v1",
        "milestone": "M6.15",
        "scope": "development-only",
        "closure_status": "CLOSED_DEVELOPMENT_SCOPE",
        "canonical_quant_owner": "wealth-quant",
        "dependency_direction": "wealth-os -> wealth-quant",
        "physical_deletion_authorized": True,
        "remote_push_tag_publish_verified": False,
    }
    for key, expected in expected_scalars.items():
        if audit.get(key) != expected:
            errors.append(f"关闭审计字段 {key} 必须为 {expected!r}。")
    if audit.get("open_blockers") != []:
        errors.append("development 关闭审计不得保留未处置 blocker。")
    note = audit.get("source_control_note")
    if not isinstance(note, str) or "SSH 签名" not in note or "不宣称远端" not in note:
        errors.append("关闭审计必须登记 SSH 签名本地基线且不宣称远端发布。")

    controls = audit.get("controls")
    if not isinstance(controls, list):
        errors.append("关闭审计 controls 必须是数组。")
        return
    found: dict[str, str] = {}
    for item in controls:
        if not isinstance(item, Mapping):
            errors.append("关闭审计 control 必须是 object。")
            continue
        control_id = item.get("control_id")
        outcome = item.get("outcome")
        if not isinstance(control_id, str) or not isinstance(outcome, str):
            errors.append("关闭审计 control_id/outcome 必须是字符串。")
            continue
        if control_id in found:
            errors.append(f"关闭审计 control 重复：{control_id}。")
        found[control_id] = outcome
        evidence = item.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            errors.append(f"{control_id} 缺少证据。")
            continue
        for reference in evidence:
            _validate_evidence_reference(control_id, reference, errors)
    if found != EXPECTED_CONTROL_OUTCOMES:
        errors.append("关闭审计 control 集合或 outcome 与冻结基线不一致。")


def _validate_evidence_reference(
    control_id: str, reference: object, errors: list[str]
) -> None:
    if not isinstance(reference, Mapping):
        errors.append(f"{control_id} 的 evidence 必须是 object。")
        return
    repository = reference.get("repository")
    relative = reference.get("path")
    if repository not in {"wealth-os", "wealth-quant"} or not isinstance(relative, str):
        errors.append(f"{control_id} 的 evidence repository/path 无效。")
        return
    relative_path = Path(relative)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        errors.append(f"{control_id} 的 evidence path 必须是仓库内相对路径。")
        return
    repository_root = ROOT if repository == "wealth-os" else QUANT_ROOT
    evidence_path = repository_root / relative_path
    if repository == "wealth-quant":
        baseline = _load(SOURCE_BASELINE_PATH)
        hashes = baseline.get("wealth_quant_evidence_sha256")
        expected_hash = hashes.get(relative) if isinstance(hashes, Mapping) else None
        if not isinstance(expected_hash, str):
            errors.append(f"{control_id} 的 WealthQuant 证据未进入固定 hash 清单：{relative}。")
        elif evidence_path.is_file() and _sha256(evidence_path) != expected_hash:
            errors.append(f"{control_id} 的 WealthQuant 证据漂移：{relative}。")
        return
    if not evidence_path.exists():
        errors.append(f"{control_id} 的证据不存在：{repository}/{relative}。")


def _validate_release_identity(audit: Mapping[str, object], errors: list[str]) -> None:
    release = _load(RELEASE_PATH)
    identity = audit.get("release_identity")
    package = release.get("package")
    public_api = release.get("public_api")
    fact = release.get("fact_ownership")
    artifacts = release.get("artifacts")
    if not all(isinstance(value, Mapping) for value in (identity, package, public_api, fact)):
        errors.append("关闭审计或发布清单缺少 release identity。")
        return
    assert isinstance(identity, Mapping)
    assert isinstance(package, Mapping)
    assert isinstance(public_api, Mapping)
    assert isinstance(fact, Mapping)
    wheel_records = [
        item
        for item in artifacts
        if isinstance(item, Mapping) and item.get("kind") == "wheel"
    ] if isinstance(artifacts, list) else []
    if len(wheel_records) != 1:
        errors.append("发布清单必须登记唯一 WealthQuant wheel。")
        return
    wheel = wheel_records[0]
    expected = {
        "package": package.get("name"),
        "version": package.get("version"),
        "public_api_version": public_api.get("version"),
        "wheel_sha256": wheel.get("sha256"),
        "fact_ownership_sha256": fact.get("sha256"),
    }
    if dict(identity) != expected:
        errors.append("关闭审计 release_identity 与受控发布清单不一致。")

    filename = wheel.get("filename")
    if not isinstance(filename, str):
        errors.append("发布清单 wheel filename 无效。")
        return
    vendored_wheel = ROOT / "apps/api/vendor" / filename
    quant_release = QUANT_ROOT / "release-dist/wealth-quant-release.json"
    quant_wheel = QUANT_ROOT / "release-dist" / filename
    if not vendored_wheel.is_file() or _sha256(vendored_wheel) != wheel.get("sha256"):
        errors.append("WealthOS 受控 wheel 与关闭身份不一致。")
    if (QUANT_ROOT / "pyproject.toml").is_file():
        if not quant_wheel.is_file() or _sha256(quant_wheel) != wheel.get("sha256"):
            errors.append("WealthQuant 独立 wheel 与关闭身份不一致。")
        if not quant_release.is_file() or _load(quant_release) != release:
            errors.append("两仓库 release manifest 不一致。")
    if _sha256(FACT_PATH) != fact.get("sha256"):
        errors.append("事实所有权契约 hash 与关闭身份不一致。")

    project_path = QUANT_ROOT / "pyproject.toml"
    if project_path.is_file():
        project_source = project_path.read_text(encoding="utf-8")
        project_section = project_source.split("[project]", 1)[-1].split("\n[", 1)[0]
        name_match = re.search(r'^name\s*=\s*"([^"]+)"$', project_section, re.MULTILINE)
        version_match = re.search(r'^version\s*=\s*"([^"]+)"$', project_section, re.MULTILINE)
        if (
            name_match is None
            or version_match is None
            or name_match.group(1) != package.get("name")
            or version_match.group(1) != package.get("version")
        ):
            errors.append("WealthQuant 当前 pyproject 与发布身份不一致。")


def _validate_repository_state(audit: Mapping[str, object], errors: list[str]) -> None:
    baseline = _load(SOURCE_BASELINE_PATH)
    frozen_repositories = baseline.get("repositories")
    repositories = audit.get("repositories")
    expected = {
        "wealth-os": (
            ROOT,
            "git@github.com:SpectralScript/wealth-os.git",
            "platform_consumer",
        ),
        "wealth-quant": (
            QUANT_ROOT,
            "git@github.com:SpectralScript/wealth-quant.git",
            "independent_quant_library",
        ),
    }
    if not isinstance(repositories, Mapping) or set(repositories) != set(expected):
        errors.append("关闭审计必须精确登记 WealthOS 与 WealthQuant 两个仓库。")
        return
    for name, (repository_root, remote, role) in expected.items():
        record = repositories.get(name)
        if not isinstance(record, Mapping):
            errors.append(f"关闭审计仓库记录无效：{name}。")
            continue
        if record.get("remote") != remote or record.get("role") != role:
            errors.append(f"关闭审计仓库归属或角色不一致：{name}。")
        git_config = repository_root / ".git/config"
        frozen = (
            frozen_repositories.get(name)
            if isinstance(frozen_repositories, Mapping)
            else None
        )
        if not isinstance(frozen, Mapping) or frozen.get("remote") != remote:
            errors.append(f"固定源码基线与关闭审计不一致：{name}。")
        if git_config.is_file() and f"url = {remote}" not in git_config.read_text(
            encoding="utf-8"
        ):
            errors.append(f"本地 Git remote 与关闭审计不一致：{name}。")

    head_path = QUANT_ROOT / ".git/HEAD"
    if not head_path.is_file():
        return
    head = head_path.read_text(encoding="utf-8").strip()
    has_commit = False
    if head.startswith("ref: "):
        ref_name = head.removeprefix("ref: ")
        ref_path = QUANT_ROOT / ".git" / ref_name
        if ref_path.is_file() and re.fullmatch(
            r"[0-9a-f]{40,64}", ref_path.read_text(encoding="utf-8").strip()
        ):
            has_commit = True
        packed_refs = QUANT_ROOT / ".git/packed-refs"
        if packed_refs.is_file() and re.search(
            rf"^[0-9a-f]{{40,64}}\s+{re.escape(ref_name)}$",
            packed_refs.read_text(encoding="utf-8"),
            re.MULTILINE,
        ):
            has_commit = True
    elif re.fullmatch(r"[0-9a-f]{40,64}", head):
        has_commit = True
    if not has_commit:
        errors.append("WealthQuant 缺少已建立的本地源码基线 commit。")


def _validate_dependency_boundary(errors: list[str]) -> None:
    fact = _load(FACT_PATH)
    if fact.get("dependency_direction") != "wealth-os -> wealth-quant":
        errors.append("事实契约依赖方向不是 wealth-os -> wealth-quant。")
    rules = fact.get("rules")
    if not isinstance(rules, Mapping) or any(
        (
            rules.get("single_canonical_writer") is not True,
            rules.get("dual_write") != "forbidden",
            rules.get("fallback_after_cutover") != "forbidden",
        )
    ):
        errors.append("事实契约没有冻结唯一 writer、禁双写和禁旧回退。")

    quant_sources = sorted((QUANT_ROOT / "src/wealth_quant").rglob("*.py"))
    source_manifest = hashlib.sha256()
    for path in quant_sources:
        try:
            source = path.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"无法审计 WealthQuant import：{exc}。")
            continue
        for root in FORBIDDEN_QUANT_IMPORT_ROOTS:
            pattern = rf"^\s*(?:from|import)\s+{re.escape(root)}(?:\.|\s|$)"
            if re.search(pattern, source, re.MULTILINE):
                relative = path.relative_to(QUANT_ROOT)
                errors.append(f"WealthQuant 出现禁止平台依赖：{relative} -> {root}。")
        relative = path.relative_to(QUANT_ROOT).as_posix()
        source_manifest.update(relative.encode("utf-8"))
        source_manifest.update(b"\0")
        source_manifest.update(_sha256(path).encode("ascii"))
        source_manifest.update(b"\n")

    if quant_sources:
        baseline = _load(SOURCE_BASELINE_PATH)
        package = baseline.get("wealth_quant_package")
        if not isinstance(package, Mapping):
            errors.append("M6.15 源码基线缺少 package 扫描摘要。")
        else:
            if package.get("python_source_file_count") != len(quant_sources):
                errors.append("WealthQuant Python 源码数量与 M6.15 基线不一致。")
            if package.get("python_source_manifest_sha256") != source_manifest.hexdigest():
                errors.append("WealthQuant Python 源码清单与 M6.15 基线不一致。")

    importers: set[str] = set()
    for path in (ROOT / "apps/api/app").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if re.search(
            r"^\s*(?:from|import)\s+wealth_quant(?:\.|\s|$)",
            source,
            re.MULTILINE,
        ):
            importers.add(path.relative_to(ROOT).as_posix())
    if importers != ALLOWED_WEALTH_QUANT_IMPORTERS:
        errors.append(
            "WealthOS wealth_quant import 必须只存在于唯一 infrastructure adapter："
            + ", ".join(sorted(importers))
            + "。"
        )


def _validate_ci_and_docs(errors: list[str]) -> None:
    ci = (ROOT / "scripts/wealth-os-ci").read_text(encoding="utf-8")
    closure = "verify_wealth_os_m6_15_migration_closure.py"
    positions: list[int] = []
    for verifier in (*PRIOR_CLOSURE_VERIFIERS, closure):
        position = ci.find(verifier)
        if position < 0:
            errors.append(f"policy 未登记关闭证据门禁：{verifier}。")
        positions.append(position)
    if all(position >= 0 for position in positions) and positions != sorted(positions):
        errors.append("M6.15 必须在所有前置迁移门禁之后执行。")

    plan = (ROOT / "docs/project/wealth-quant-migration-plan.md").read_text(encoding="utf-8")
    status = (ROOT / "docs/project/status.md").read_text(encoding="utf-8")
    for marker in (
        "状态：已关闭（development-only",
        "M6.15 已完成迁移关闭审计",
        "CLOSED_DEVELOPMENT_SCOPE",
    ):
        if marker not in plan + status:
            errors.append(f"迁移当前文档缺少关闭标记：{marker}。")


def _validate_current_identity_documents(
    release: Mapping[str, object], baseline: Mapping[str, object], errors: list[str]
) -> None:
    package = release.get("package")
    artifacts = release.get("artifacts")
    repositories = baseline.get("repositories")
    quant_package = baseline.get("wealth_quant_package")
    if (
        not isinstance(package, Mapping)
        or not isinstance(artifacts, list)
        or not isinstance(repositories, Mapping)
        or not isinstance(quant_package, Mapping)
    ):
        errors.append("无法从发布清单和源码基线解析当前文档身份。")
        return

    version = package.get("version")
    wheel = next(
        (
            item
            for item in artifacts
            if isinstance(item, Mapping) and item.get("kind") == "wheel"
        ),
        None,
    )
    wealth_os = repositories.get("wealth-os")
    wealth_quant = repositories.get("wealth-quant")
    if (
        not isinstance(version, str)
        or not isinstance(wheel, Mapping)
        or not isinstance(wheel.get("sha256"), str)
        or not isinstance(wealth_os, Mapping)
        or not isinstance(wealth_quant, Mapping)
        or not isinstance(wealth_os.get("commit"), str)
        or not isinstance(wealth_quant.get("commit"), str)
        or not isinstance(quant_package.get("python_source_file_count"), int)
    ):
        errors.append("当前文档身份所需的版本、wheel、commit 或源码计数无效。")
        return

    audit_document = AUDIT_DOCUMENT_PATH.read_text(encoding="utf-8")
    expected_audit_markers = (
        f"wealth-quant=={version}",
        cast(str, wheel["sha256"]),
        cast(str, wealth_os["commit"]),
        cast(str, wealth_quant["commit"]),
        f"{quant_package['python_source_file_count']} 个 WealthQuant Python 源文件",
    )
    for marker in expected_audit_markers:
        if marker not in audit_document:
            errors.append(f"M6.15 Markdown 当前身份漂移，缺少：{marker}。")

    delivery_freeze = DELIVERY_FREEZE_PATH.read_text(encoding="utf-8")
    if f"wealth-quant=={version}" not in delivery_freeze:
        errors.append("M6.22 交付固化文档与当前 WealthQuant 版本不一致。")

    source_document = SOURCE_DOCUMENT_PATH.read_text(encoding="utf-8")
    for marker in (
        f"wealth-quant=={version}",
        cast(str, wealth_os["commit"]),
        cast(str, wealth_quant["commit"]),
    ):
        if marker not in source_document:
            errors.append(f"WealthOS 源码基线文档当前身份漂移，缺少：{marker}。")


def validate() -> list[str]:
    errors: list[str] = []
    try:
        audit = _load(AUDIT_PATH)
        release = _load(RELEASE_PATH)
        baseline = _validate_source_baseline(audit, release, errors)
        _validate_audit(audit, errors)
        _validate_release_identity(audit, errors)
        _validate_repository_state(audit, errors)
        _validate_dependency_boundary(errors)
        _validate_ci_and_docs(errors)
        _validate_current_identity_documents(release, baseline, errors)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors.append(f"关闭审计输入无效：{exc}")
    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("M6.15 迁移关闭审计失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "M6.15 迁移关闭审计通过：15 项控制已核验，development 迁移状态为 "
        "CLOSED_DEVELOPMENT_SCOPE；未冒充 staging/production 或远端发布验证。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
