#!/usr/bin/env python3
"""校验 WealthOS 最小 CI、pytest skip 与 npm audit 登记。"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POLICY = ROOT / ".github/ci-policy.json"
WORKFLOW = ROOT / ".github/workflows/ci.yml"
SEVERITY = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}
AUDIT_COUNT_KEYS = (*SEVERITY, "total")


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} 顶层必须是对象")
    return value


def _objects(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else {}


def _platform_name() -> str:
    machine = platform.machine().lower()
    if machine in {"x86_64", "amd64"}:
        return "linux-amd64"
    if machine in {"arm64", "aarch64"}:
        return "linux-arm64"
    return f"linux-{machine or 'unknown'}"


def validate_policy(policy: Mapping[str, object], workflow_text: str) -> list[str]:
    errors: list[str] = []
    if policy.get("schema_version") != 1 or policy.get("policy_id") != "ci-policy-v1":
        errors.append("CI policy 必须声明 schema_version=1 与稳定 policy_id。")

    jobs = _objects(policy.get("required_jobs")) + _objects(policy.get("extended_jobs"))
    job_ids = [str(item.get("id", "")) for item in jobs]
    if len(jobs) != 5 or len(job_ids) != len(set(job_ids)) or any(not item for item in job_ids):
        errors.append("CI policy 必须登记 3 个 required job 与 2 个 extended job，且 ID 唯一。")
    for job in jobs:
        job_id = str(job.get("id", ""))
        runner = str(job.get("runner", ""))
        command = str(job.get("command", ""))
        timeout = job.get("timeout_minutes")
        cold = job.get("cold_budget_seconds")
        warm = job.get("warm_budget_seconds")
        if not isinstance(timeout, int) or timeout <= 0:
            errors.append(f"{job_id} 缺少正整数 timeout_minutes。")
            continue
        if (
            not isinstance(cold, int)
            or not isinstance(warm, int)
            or not 0 < warm <= cold <= timeout * 60
        ):
            errors.append(f"{job_id} 的 warm/cold 预算必须递增且不超过 job timeout。")
        for marker in (
            f"  {job_id}:",
            f"runs-on: {runner}",
            f"timeout-minutes: {timeout}",
            f"run: {command}",
        ):
            if marker not in workflow_text:
                errors.append(f"CI workflow 未映射 {job_id} 契约：{marker}。")

    for marker in (
        "pull_request:",
        "branches: [main]",
        "schedule:",
        "workflow_dispatch:",
        "required-summary:",
        "extended-summary:",
        "needs: [policy, api-amd64, web-amd64]",
        "needs: [full-arm64, backup-rehearsal]",
    ):
        if marker not in workflow_text:
            errors.append(f"CI workflow 缺少结构契约：{marker}。")
    if "continue-on-error" in workflow_text:
        errors.append("CI workflow 禁止 continue-on-error；隔离项必须显式登记并仍可阻断。")

    skips = _objects(policy.get("pytest_skips"))
    if skips:
        errors.append("当前核心 API 测试不允许登记 pytest skip。")
    for item in skips:
        if not item.get("test_name") or not item.get("owner") or not item.get("disposition"):
            errors.append(f"skip {item.get('id', '未知')} 缺少测试、owner 或处置。")
        if not item.get("scopes") or not item.get("platforms") or not item.get("reason_contains"):
            errors.append(f"skip {item.get('id', '未知')} 缺少 scope/platform/reason。")

    audit = _mapping(policy.get("npm_audit"))
    allowed_packages = _mapping(audit.get("allowed_packages"))
    advisories = _objects(audit.get("allowed_advisories"))
    raw_advisories = audit.get("allowed_advisories")
    if (
        not isinstance(audit.get("allowed_packages"), dict)
        or not isinstance(raw_advisories, list)
        or len(raw_advisories) != len(advisories)
    ):
        errors.append("npm audit 必须显式声明 package 与 advisory 登记。")
    if any(severity not in SEVERITY for severity in map(str, allowed_packages.values())):
        errors.append("npm audit package 严重度无效。")
    if any(str(item.get("severity")) not in SEVERITY for item in advisories):
        errors.append("npm audit advisory 严重度无效。")
    sources = [item.get("source") for item in advisories]
    if any(type(source) is not int for source in sources) or len(sources) != len(set(sources)):
        errors.append("npm audit advisory source 必须是唯一整数。")
    try:
        observed = dt.date.fromisoformat(str(audit.get("observed_at", "")))
        review = dt.date.fromisoformat(str(audit.get("review_by", "")))
        if review <= observed:
            errors.append("npm audit review_by 必须晚于 observed_at。")
    except ValueError:
        errors.append("npm audit 日期必须使用 YYYY-MM-DD。")
    maximum = _mapping(audit.get("maximum_counts"))
    if set(maximum) != set(AUDIT_COUNT_KEYS) or any(
        type(limit) is not int or limit < 0 for limit in maximum.values()
    ):
        errors.append("npm audit 所有严重度和总数都须登记非负整数上限。")

    try:
        root_package = _load_json(ROOT / "package.json")
        if root_package.get("packageManager") != "npm@11.12.1":
            errors.append("CI 规范要求根 packageManager 固定为 npm@11.12.1。")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        errors.append(f"无法读取 package.json：{exc}。")
    dockerfile = (ROOT / "infra/docker/web.Dockerfile").read_text(encoding="utf-8")
    if "ARG NPM_VERSION=11.12.1" not in dockerfile:
        errors.append("Web 容器必须与 CI 一致固定 npm 11.12.1。")
    env_values = {}
    for line in (ROOT / ".env.test.example").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env_values[key] = value
    if len(env_values.get("JWT_SECRET_KEY", "")) < 32:
        errors.append(".env.test.example 的 JWT_SECRET_KEY 必须至少 32 字符。")
    return errors


def _collect_advisories(report: Mapping[str, object]) -> dict[int, dict[str, object]]:
    found: dict[int, dict[str, object]] = {}
    for vulnerability in _mapping(report.get("vulnerabilities")).values():
        if not isinstance(vulnerability, dict):
            continue
        for via in vulnerability.get("via", []):
            if isinstance(via, dict) and isinstance(via.get("source"), int):
                found[via["source"]] = via
    return found


def validate_audit(
    policy: Mapping[str, object], report: Mapping[str, object], today: dt.date
) -> list[str]:
    errors: list[str] = []
    audit_policy = _mapping(policy.get("npm_audit"))
    if report.get("auditReportVersion") != 2 or not isinstance(
        report.get("vulnerabilities"), dict
    ):
        return ["npm audit 报告缺少版本或有效的漏洞清单。"]
    try:
        review_by = dt.date.fromisoformat(str(audit_policy.get("review_by", "")))
        if today > review_by:
            errors.append(f"npm audit 风险登记已于 {review_by.isoformat()} 到期，必须复审。")
    except ValueError:
        errors.append("npm audit review_by 无效。")
        return errors

    allowed_packages = {
        str(name): str(severity)
        for name, severity in _mapping(audit_policy.get("allowed_packages")).items()
    }
    vulnerabilities = _mapping(report.get("vulnerabilities"))
    for name, raw in vulnerabilities.items():
        if not isinstance(raw, dict):
            errors.append(f"npm audit package {name} 结构无效。")
            continue
        actual = str(raw.get("severity", ""))
        allowed = allowed_packages.get(str(name))
        if allowed is None:
            errors.append(f"发现未登记 npm vulnerability package：{name}。")
        elif actual not in SEVERITY or SEVERITY[actual] > SEVERITY.get(allowed, -1):
            errors.append(f"npm package {name} 严重度 {actual} 超过登记值 {allowed}。")

    allowed_advisories = {
        int(item["source"]): item
        for item in _objects(audit_policy.get("allowed_advisories"))
        if isinstance(item.get("source"), int)
    }
    for source, advisory in _collect_advisories(report).items():
        allowed_advisory = allowed_advisories.get(source)
        if allowed_advisory is None:
            errors.append(f"发现未登记 npm advisory source：{source}。")
            continue
        actual = str(advisory.get("severity", ""))
        registered = str(allowed_advisory.get("severity", ""))
        if actual not in SEVERITY or SEVERITY[actual] > SEVERITY.get(registered, -1):
            errors.append(f"npm advisory {source} 严重度 {actual} 超过登记值 {registered}。")

    counts = _mapping(_mapping(report.get("metadata")).get("vulnerabilities"))
    maximum = _mapping(audit_policy.get("maximum_counts"))
    for name in AUDIT_COUNT_KEYS:
        limit = maximum.get(name)
        count_actual = counts.get(name)
        if (
            type(limit) is not int
            or type(count_actual) is not int
            or not 0 <= count_actual <= limit
        ):
            errors.append(f"npm audit {name}={count_actual} 超过登记上限 {limit}。")
    return errors


def validate_junit(
    policy: Mapping[str, object], report_path: Path, scope: str, target_platform: str
) -> list[str]:
    errors: list[str] = []
    root = ET.parse(report_path).getroot()
    skipped: list[tuple[str, str]] = []
    for testcase in root.iter("testcase"):
        skipped_node = testcase.find("skipped")
        if skipped_node is None:
            continue
        label = f"{testcase.get('classname', '')}.{testcase.get('name', '')}"
        reason = " ".join(
            value for value in (skipped_node.get("message", ""), skipped_node.text or "") if value
        )
        skipped.append((label, reason))

    expected = [
        item
        for item in _objects(policy.get("pytest_skips"))
        if scope in item.get("scopes", []) and target_platform in item.get("platforms", [])
    ]
    matched_ids: set[str] = set()
    for label, reason in skipped:
        matches = [item for item in expected if str(item.get("test_name", "")) in label]
        if len(matches) != 1:
            errors.append(f"发现未登记或重复匹配的 pytest skip：{label}。")
            continue
        item = matches[0]
        reason_markers = [str(value) for value in item.get("reason_contains", [])]
        if not all(marker.lower() in reason.lower() for marker in reason_markers):
            errors.append(f"pytest skip {item.get('id')} 原因与登记不一致：{reason}。")
        matched_ids.add(str(item.get("id")))
    expected_ids = {str(item.get("id")) for item in expected}
    missing = sorted(expected_ids - matched_ids)
    if missing:
        errors.append(f"pytest 未产生预期的条件 skip：{', '.join(missing)}。")
    return errors


def _print_result(errors: list[str], success: str) -> int:
    if errors:
        for error in errors:
            print(f"错误：{error}", file=sys.stderr)
        return 1
    print(success)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("policy", "audit", "junit"))
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    parser.add_argument("--audit-report", type=Path)
    parser.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    parser.add_argument("--junit", type=Path)
    parser.add_argument("--scope", default="api-core")
    parser.add_argument("--platform", dest="target_platform", default=_platform_name())
    args = parser.parse_args()

    try:
        policy = _load_json(args.policy)
        if args.mode == "policy":
            errors = validate_policy(policy, WORKFLOW.read_text(encoding="utf-8"))
            return _print_result(errors, "WealthOS CI policy 与 workflow 校验通过。")
        if args.mode == "audit":
            if args.audit_report:
                report = _load_json(args.audit_report)
            else:
                completed = subprocess.run(
                    ["npm", "audit", "--json"],
                    cwd=ROOT,
                    check=False,
                    capture_output=True,
                    text=True,
                )
                if completed.returncode not in {0, 1}:
                    print(completed.stderr, file=sys.stderr)
                    return _print_result(["npm audit 执行失败，不能当作绿色。"], "")
                report = json.loads(completed.stdout)
            errors = validate_audit(policy, report, args.today)
            return _print_result(errors, "npm audit 仅包含已登记风险，未发现新增或升级项。")
        if args.junit is None:
            parser.error("junit mode 必须提供 --junit")
        errors = validate_junit(policy, args.junit, args.scope, args.target_platform)
        return _print_result(errors, "pytest skip 与平台登记完全一致。")
    except (OSError, ValueError, json.JSONDecodeError, ET.ParseError) as exc:
        return _print_result([f"CI 校验输入无效：{exc}"], "")


if __name__ == "__main__":
    raise SystemExit(main())
