#!/usr/bin/env python3
"""校验 P00-G04-T01 工程基线快照与 CLI/依赖持续契约。"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

EXPECTED_MANIFESTS = {
    "apps/api/pyproject.toml",
    "apps/api/uv.lock",
    "apps/web/package.json",
    "infra/docker/api.Dockerfile",
    "infra/docker/web.Dockerfile",
    "package-lock.json",
    "package.json",
    "packages/wealth_quant_data/pyproject.toml",
    "packages/wealth_quant_data/uv.lock",
    "scripts/wealth-os",
    "scripts/wealth-quant",
}
EXPECTED_ENVIRONMENTS = ["development", "test", "staging", "production"]
EXPECTED_ALIASES = {"dev": "development", "prod": "production"}
EXPECTED_COMMANDS = [
    "config",
    "build",
    "pull",
    "up",
    "down",
    "restart",
    "ps",
    "logs",
    "exec",
    "migrate",
    "health",
    "run",
    "verify",
    "deploy",
]
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else {}


def _objects(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _strings(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot_digest(entries: list[dict[str, object]]) -> str:
    lines = [f"{entry.get('status', '')} {entry.get('path', '')}" for entry in entries]
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


def load_manifest(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("工程基线顶层必须是对象")
    return value


def validate_document(document: Mapping[str, object]) -> list[str]:
    errors: list[str] = []
    if document.get("task_id") != "P00-G04-T01" or document.get("schema_version") != 1:
        errors.append("工程基线必须声明 P00-G04-T01 与 schema_version=1。")
    if document.get("captured_at") != "2026-08-11T23:05:59+08:00":
        errors.append("工程基线捕获时间必须是固定、带时区的时间点。")

    repository = _mapping(document.get("repository"))
    if repository.get("branch") != "codex/scaffold-wealth-os":
        errors.append("工程基线分支与任务开始时不一致。")
    if not COMMIT_PATTERN.fullmatch(str(repository.get("head", ""))):
        errors.append("工程基线 HEAD 必须是完整 commit SHA。")
    if repository.get("current_state_policy") != "point_in_time_only":
        errors.append(
            "分支、HEAD 与 dirty worktree 只能作为时间点证据，不得门禁未来工作树。"
        )

    worktree = _mapping(repository.get("worktree"))
    entries = _objects(worktree.get("entries"))
    pairs = [
        (str(item.get("status", "")), str(item.get("path", ""))) for item in entries
    ]
    if not entries or pairs != sorted(pairs, key=lambda item: item[1]):
        errors.append("未提交变更必须按路径排序并逐项登记。")
    if len(pairs) != len(set(pairs)) or any(
        status not in {" M", "??"} for status, _ in pairs
    ):
        errors.append("未提交变更的路径必须唯一，状态仅允许任务开始时观察到的 M/??。")
    if any(
        not path or path.startswith("/") or ".." in Path(path).parts
        for _, path in pairs
    ):
        errors.append("未提交变更必须使用仓库内相对路径。")
    status_counts = Counter(status for status, _ in pairs)
    summary = _mapping(worktree.get("summary"))
    expected_summary = {
        "entry_count": len(entries),
        "modified": status_counts[" M"],
        "untracked": status_counts["??"],
        "staged": 0,
    }
    if dict(summary) != expected_summary:
        errors.append("未提交变更摘要与逐项快照不一致。")
    if worktree.get("entries_sha256") != _snapshot_digest(entries):
        errors.append("未提交变更快照摘要 hash 不一致。")
    if (
        worktree.get("attribution")
        != "P00-G01-T01..P00-G03-T06 累积工作树（T01 开始前）"
    ):
        errors.append("未提交变更必须明确归属为本切片开始前的累积工作树。")

    toolchain = _mapping(document.get("toolchain"))
    expected_tools = {
        "python",
        "uv",
        "node",
        "npm",
        "docker",
        "docker_compose",
        "git",
        "bash",
        "zsh",
    }
    if set(toolchain) != expected_tools:
        errors.append(
            "工具链快照必须完整覆盖 Python、uv、Node、npm、Docker、Git 与 shell。"
        )
    for name, value in toolchain.items():
        item = _mapping(value)
        if (
            not item.get("observed")
            or item.get("observation_kind") != "host_point_in_time"
        ):
            errors.append(f"{name} 缺少宿主机时间点版本证据。")
    python = _mapping(toolchain.get("python"))
    if (
        python.get("declared") != ">=3.12"
        or python.get("container") != "python:3.12-slim"
    ):
        errors.append("Python 声明与容器基线必须固定为 >=3.12 / python:3.12-slim。")
    if python.get("host_satisfies_declared") is not False:
        errors.append("宿主机 Python 3.9.6 的已知不满足状态必须显式登记。")
    node = _mapping(toolchain.get("node"))
    if (
        node.get("container") != "node:22-slim"
        or node.get("declared") != "container-only:22"
    ):
        errors.append("Node 当前只由 Web 容器固定为 22。")
    npm = _mapping(toolchain.get("npm"))
    if (
        npm.get("declared") != "npm@11.12.1"
        or npm.get("host_matches_declared") is not False
    ):
        errors.append("npm packageManager 声明与宿主机漂移必须显式登记。")

    dependency_contract = _mapping(document.get("dependency_contract"))
    if dependency_contract.get("python_requires") != ">=3.12":
        errors.append("Python 两个项目必须共享 >=3.12 依赖契约。")
    if dependency_contract.get("node_package_manager") != "npm@11.12.1":
        errors.append("Node 依赖契约必须引用根 packageManager。")
    resolved = _mapping(dependency_contract.get("resolved_direct_versions"))
    if set(resolved) != {"apps/api", "packages/wealth_quant_data", "apps/web"}:
        errors.append("必须登记 API、SDK 与 Web 的直接依赖解算版本。")
    if len(_mapping(resolved.get("apps/api"))) != 27:
        errors.append("API 直接依赖与开发依赖版本登记不完整。")
    if len(_mapping(resolved.get("packages/wealth_quant_data"))) != 5:
        errors.append("数据 SDK 直接依赖与开发依赖版本登记不完整。")
    web_versions = _mapping(resolved.get("apps/web"))
    if web_versions.get("next") != "15.5.23" or web_versions.get("react") != "19.2.6":
        errors.append("Web 关键直接依赖解算版本漂移。")
    manifests = _mapping(dependency_contract.get("manifests"))
    if set(manifests) != EXPECTED_MANIFESTS:
        errors.append("依赖、容器与 CLI 声明文件集合不完整。")
    for relative, digest in manifests.items():
        if not SHA256_PATTERN.fullmatch(str(digest)):
            errors.append(f"声明文件 hash 无效：{relative}。")

    cli = _mapping(document.get("cli"))
    if cli.get("primary") != "scripts/wealth-os":
        errors.append("WealthOS 主 CLI 必须是 scripts/wealth-os。")
    if _strings(cli.get("environments")) != EXPECTED_ENVIRONMENTS:
        errors.append("WealthOS CLI 必须固定四环境顺序。")
    if dict(_mapping(cli.get("environment_aliases"))) != EXPECTED_ALIASES:
        errors.append("WealthOS CLI 环境别名不完整。")
    if _strings(cli.get("commands")) != EXPECTED_COMMANDS:
        errors.append("WealthOS CLI 命令集合或顺序漂移。")
    compatibility = _objects(cli.get("compatibility_entries"))
    if compatibility != [
        {
            "path": "scripts/wealth-quant",
            "status": "deprecated_forwarder",
            "delegates_to": "scripts/wealth-os",
            "compose_project_prefix": "wealth-quant",
            "warning_required": True,
        }
    ]:
        errors.append("兼容入口必须仅保留带弃用提示的 wealth-quant 转发器。")
    return errors


def validate(repo_root: Path, manifest_path: Path) -> list[str]:
    try:
        document = load_manifest(manifest_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return [f"无法读取工程基线：{exc}。"]

    errors = validate_document(document)
    manifests = _mapping(_mapping(document.get("dependency_contract")).get("manifests"))
    for relative, digest in manifests.items():
        path = repo_root / relative
        if not path.is_file():
            errors.append(f"声明文件不存在：{relative}。")
        elif _sha256(path) != digest:
            errors.append(f"声明文件 hash 漂移，请更新工程基线：{relative}。")

    primary_path = repo_root / "scripts/wealth-os"
    compatibility_path = repo_root / "scripts/wealth-quant"
    if primary_path.is_file():
        source = primary_path.read_text(encoding="utf-8")
        for environment in [
            "development",
            "test",
            "staging",
            "production",
            "dev | development",
            "prod | production",
        ]:
            if environment not in source:
                errors.append(f"主 CLI 缺少环境契约：{environment}。")
        for command in EXPECTED_COMMANDS:
            if (
                f"{command})" not in source
                and f" {command} " not in source
                and f"、{command}" not in source
            ):
                errors.append(f"主 CLI 缺少命令契约：{command}。")
        if (
            '[[ "${ENVIRONMENT}" == "test" ]] || fail "verify 命令仅支持 test 环境"'
            not in source
        ):
            errors.append("主 CLI 必须把统一 verify 限定在 test 环境。")
        ci_path = repo_root / "scripts/wealth-os-ci"
        ci_source = ci_path.read_text(encoding="utf-8") if ci_path.is_file() else ""
        if (
            'bash "${ROOT_DIR}/scripts/wealth-os-ci" policy' not in source
            or "verify_wealth_os_engineering_baseline.py" not in ci_source
        ):
            errors.append("工程基线校验器尚未通过 CI policy 接入统一 verify。")
    if compatibility_path.is_file():
        source = compatibility_path.read_text(encoding="utf-8")
        for evidence in [
            "scripts/wealth-quant 已弃用",
            'WEALTH_OS_COMPOSE_PROJECT_PREFIX="wealth-quant"',
            'exec "${SCRIPT_DIR}/wealth-os" "$@"',
        ]:
            if evidence not in source:
                errors.append(f"兼容入口缺少转发证据：{evidence}。")
    for cli_path in (primary_path, compatibility_path):
        if cli_path.is_file() and not cli_path.stat().st_mode & 0o111:
            errors.append(f"CLI 入口缺少可执行位：{cli_path.relative_to(repo_root)}。")
    return errors


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    manifest_path = repo_root / "docs/project/wealth-os-engineering-baseline.json"
    errors = validate(repo_root, manifest_path)
    if errors:
        print("工程基线校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    document = load_manifest(manifest_path)
    repository = _mapping(document["repository"])
    worktree = _mapping(repository["worktree"])
    summary = _mapping(worktree["summary"])
    print(
        "工程基线校验通过："
        f"任务开始时 {summary['modified']} 个修改、{summary['untracked']} 个未跟踪条目；"
        "当前 CLI、工具/依赖声明与冻结 hash 一致。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
