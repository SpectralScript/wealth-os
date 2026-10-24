#!/usr/bin/env python3
"""核对源码开发装配与实际导入来源，不构建发布包或授予生产准入。"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "infra/quant-development"
VERSION = "0.2.0"
FORBIDDEN_IMPORTS = {
    "wealth_os",
    "wealth_agent",
    "app",
    "fastapi",
    "sqlalchemy",
    "celery",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def development_project(api: dict[str, Any]) -> str:
    """开发依赖从唯一 API 声明派生，只替换量化库的来源与版本。"""

    def requirement(value: str) -> str:
        if value.startswith("wealth-quant"):
            return re.sub(r"==[^;\s]+", "==" + VERSION, value)
        return value

    def array(name: str, values: list[str]) -> str:
        return (
            name
            + " = [\n"
            + "".join("  " + json.dumps(requirement(v)) + ",\n" for v in values)
            + "]\n"
        )

    extras = dict(api["project"]["optional-dependencies"])
    extras["quant-sources-akshare"] = [f"wealth-quant[sources-akshare]=={VERSION}"]
    return (
        "# 由 scripts/verify_wealth_quant_development.py --write-project 生成；"
        "依赖以 apps/api 为权威。\n"
        "[project]\n"
        'name = "wealth-os-development"\nversion = "0.1.0"\n'
        'description = "WealthOS 与 WealthQuant 工作树的源码开发装配。"\n'
        'requires-python = ">=3.12,<3.13"\n'
        + array("dependencies", api["project"]["dependencies"])
        + "\n[project.optional-dependencies]\n"
        + "".join(array(name, values) for name, values in sorted(extras.items()))
        + "\n[dependency-groups]\n"
        + array("dev", api["dependency-groups"]["dev"])
        + "\n[tool.uv]\npackage = false\n\n[tool.uv.sources]\n"
        + 'wealth-quant = { path = "../../../wealth-quant", editable = true }\n'
    )


def check_configuration(root: Path = ROOT) -> None:
    api = tomllib.loads((root / "apps/api/pyproject.toml").read_text())
    project = root / "infra/quant-development"
    if (project / "pyproject.toml").read_text() != development_project(api):
        raise ValueError("开发依赖声明漂移，请生成开发配置并重新锁定依赖。")
    lock = tomllib.loads((project / "uv.lock").read_text())
    quant = [p for p in lock["package"] if p["name"] == "wealth-quant"]
    if (
        len(quant) != 1
        or quant[0]["version"] != VERSION
        or quant[0]["source"] != {"editable": "../../../wealth-quant"}
    ):
        raise ValueError("开发锁必须唯一指向 WealthQuant 源码，不能回退到 wheel 或 registry。")
    if lock.get("manifest", {}).get("overrides"):
        raise ValueError("开发装配不得用 override 丢弃 WealthQuant extras。")
    for extra in ("sources-cn", "sources-akshare", "optimization", "qlib"):
        if not quant[0].get("optional-dependencies", {}).get(extra):
            raise ValueError(f"开发锁缺少 WealthQuant {extra} extra 的实际依赖。")


def source_snapshot(root: Path) -> dict[str, Any]:
    root = root.resolve(strict=True)
    metadata = tomllib.loads((root / "pyproject.toml").read_text())
    if metadata["project"]["name"] != "wealth-quant" or metadata["project"]["version"] != VERSION:
        raise ValueError("源码包名或版本不符合当前消费目标。")
    package = root / "src/wealth_quant"
    if not (package / "__init__.py").is_file():
        raise ValueError("缺少 WealthQuant src 包，不能回退到已安装版本。")
    files = {"pyproject.toml": digest(root / "pyproject.toml")}
    for path in sorted(package.rglob("*")):
        if path.is_symlink():
            raise ValueError("量化源码不能通过符号链接越过固定工作树。")
        if not path.is_file() or path.suffix not in {".py", ".json", ".typed"}:
            continue
        if path.suffix == ".py":
            for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
                imported = []
                if isinstance(node, ast.Import):
                    imported = [alias.name for alias in node.names]
                if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    imported = [node.module]
                if any(name.split(".", 1)[0] in FORBIDDEN_IMPORTS for name in imported):
                    raise ValueError(f"量化源码反向导入宿主：{path.relative_to(root)}。")
        files[path.relative_to(root).as_posix()] = digest(path)
    fact = json.loads((package / "contracts/fact-ownership-v2.json").read_text())
    if (
        fact.get("schema_version") != "wealth-quant.fact-ownership/v2"
        or fact.get("dependency_direction") != "wealth-os -> wealth-quant"
        or fact.get("rules", {}).get("single_canonical_writer") is not True
        or fact.get("rules", {}).get("dual_write") != "forbidden"
    ):
        raise ValueError("源码事实契约没有保持单向依赖、唯一 writer 和禁止双写。")
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    commit = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    dirty = subprocess.check_output(
        [
            "git",
            "-C",
            str(root),
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            "pyproject.toml",
            "src",
        ],
        text=True,
    )
    return {
        "root": str(root),
        "version": VERSION,
        "git_commit": commit,
        "source_dirty": bool(dirty.strip()),
        "source_tree_sha256": hashlib.sha256(encoded).hexdigest(),
        "source_file_count": len(files),
        "fact_contract_sha256": digest(package / "contracts/fact-ownership-v2.json"),
    }


def probe(python: Path, root: Path) -> dict[str, Any]:
    code = """
import importlib.metadata as metadata
import json
import math
import sys
from pathlib import Path
import wealth_quant
from wealth_quant.risk import calculate_portfolio_risk
expected = Path(sys.argv[1]).resolve()
assert Path(wealth_quant.__file__).resolve() == expected / 'src/wealth_quant/__init__.py'
assert wealth_quant.__version__ == metadata.version('wealth-quant') == '0.2.0'
direct = json.loads(metadata.distribution('wealth-quant').read_text('direct_url.json'))
assert direct['dir_info']['editable'] is True
fixture = json.loads(Path(sys.argv[2]).read_text())
result = calculate_portfolio_risk(
    fixture['covariance'], fixture['weights'],
    annualization_factor=fixture['annualization_factor'],
)
assert math.isclose(
    result.daily_variance, fixture['expected_daily_variance'],
    rel_tol=0, abs_tol=fixture['absolute_tolerance'],
)
assert math.isclose(
    result.concentration_hhi, fixture['expected_concentration_hhi'],
    rel_tol=0, abs_tol=fixture['absolute_tolerance'],
)
sys.path.insert(0, sys.argv[3])
from app.infrastructure.wealth_quant import WealthQuantGateway
from app.workers.celery_app import celery_app
assert WealthQuantGateway.__name__ == 'WealthQuantGateway'
assert celery_app is not None
print(json.dumps({
    'module_file': str(Path(wealth_quant.__file__).resolve()), 'editable': True,
    'version': wealth_quant.__version__, 'daily_variance': result.daily_variance,
    'concentration_hhi': result.concentration_hhi,
    'gateway_import': True, 'platform_worker_import': True,
}))
"""
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.update(APP_ENV="development", PYTHONDONTWRITEBYTECODE="1")
    completed = subprocess.run(
        [
            str(python.absolute()),
            "-I",
            "-B",
            "-c",
            code,
            str(root.resolve()),
            str(ROOT / "apps/api/tests/fixtures/wealth_os/quant_candidate/risk.json"),
            str(ROOT / "apps/api"),
        ],
        cwd=ROOT / "apps/api",
        env=environment,
        text=True,
        capture_output=True,
        timeout=30,
        check=True,
    )
    return dict(json.loads(completed.stdout))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-project", action="store_true")
    parser.add_argument("--configuration-only", action="store_true")
    parser.add_argument("--source-root", type=Path, default=ROOT.parent / "wealth-quant")
    parser.add_argument("--python", type=Path)
    args = parser.parse_args()
    try:
        if args.write_project:
            PROJECT.mkdir(parents=True, exist_ok=True)
            (PROJECT / "pyproject.toml").write_text(
                development_project(tomllib.loads((ROOT / "apps/api/pyproject.toml").read_text()))
            )
            print("开发配置已生成；请执行 uv lock --project infra/quant-development。")
            return 0
        check_configuration()
        report: dict[str, Any] = {
            "schema_version": "wealth-os.quant-source-development/v1",
            "status": "configuration_verified",
            "dependency_lock_sha256": digest(PROJECT / "uv.lock"),
            "release_admitted": False,
        }
        if not args.configuration_only:
            report["source"] = source_snapshot(args.source_root)
            if args.python:
                report["runtime"] = probe(args.python, args.source_root)
                if source_snapshot(args.source_root) != report["source"]:
                    raise ValueError("验证期间源码发生变化，请在固定工作树后重新验证。")
            report["status"] = "source_development_verified"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as error:
        print(f"源码开发核验失败：{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
