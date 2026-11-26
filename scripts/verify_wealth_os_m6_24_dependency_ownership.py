#!/usr/bin/env python3
"""验证 M6.24：第三方依赖由实际 adapter owner 声明。"""

from __future__ import annotations

import ast
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps/api"
PYPROJECT = API / "pyproject.toml"
LOCK = API / "uv.lock"
WHEEL = API / "vendor/wealth_quant-0.1.0a6-py3-none-any.whl"
DOCKERFILE = ROOT / "infra/docker/api.Dockerfile"
WORKFLOW = ROOT / ".github/workflows/ci.yml"
DOCUMENT = ROOT / "docs/project/wealth-quant-m6-24-third-party-dependency-ownership.md"

QUANT_OWNED_DISTRIBUTIONS = {
    "akshare",
    "catboost",
    "cvxpy",
    "duckdb",
    "filelock",
    "fsspec",
    "lightgbm",
    "mlflow",
    "numpy",
    "optuna",
    "pandas",
    "polars",
    "protobuf",
    "pyarrow",
    "pyportfolioopt",
    "pyqlib",
    "s3fs",
    "scikit-learn",
    "scipy",
    "setuptools",
    "tushare",
    "vectorbt",
}
QUANT_OWNED_IMPORTS = {
    "akshare",
    "catboost",
    "cvxpy",
    "duckdb",
    "filelock",
    "fsspec",
    "lightgbm",
    "mlflow",
    "numpy",
    "optuna",
    "pandas",
    "polars",
    "pyarrow",
    "pypfopt",
    "qlib",
    "s3fs",
    "scipy",
    "setuptools",
    "sklearn",
    "tushare",
    "vectorbt",
}
EXPECTED_EXTRAS = {
    "quant-sources-cn": ["wealth-quant[sources-cn]==0.1.0a6"],
    "quant-optimization": ["wealth-quant[optimization]==0.1.0a6"],
    "quant-qlib": ["wealth-quant[qlib]==0.1.0a6"],
}
PLATFORM_OWNED_DISTRIBUTIONS = {"boto3", "pypdf"}


def _canonicalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_name(requirement: str) -> str:
    matched = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
    if matched is None:
        raise ValueError(f"无法解析依赖声明：{requirement}")
    return _canonicalize(matched.group(1))


def _section(source: str, name: str) -> str:
    matched = re.search(
        rf"^\[{re.escape(name)}\]\s*$\n(.*?)(?=^\[|\Z)",
        source,
        re.MULTILINE | re.DOTALL,
    )
    return matched.group(1) if matched else ""


def _string_array(section: str, key: str) -> list[str]:
    matched = re.search(
        rf"^{re.escape(key)}\s*=\s*\[(.*?)^\]",
        section,
        re.MULTILINE | re.DOTALL,
    )
    return re.findall(r'"([^"]+)"', matched.group(1)) if matched else []


def _optional_groups(section: str) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for matched in re.finditer(
        r"^([A-Za-z0-9_-]+)\s*=\s*\[(.*?)^\]",
        section,
        re.MULTILINE | re.DOTALL,
    ):
        groups[matched.group(1)] = re.findall(r'"([^"]+)"', matched.group(2))
    return groups


def _imports(path: Path) -> set[str]:
    source = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        imported: set[str] = set()
        for matched in re.finditer(
            r"^\s*(?:from|import)\s+([A-Za-z_][A-Za-z0-9_.]*)",
            source,
            re.MULTILINE,
        ):
            imported.add(matched.group(1).split(".", 1)[0])
        return imported
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    return imported


def _validate_declared_dependencies(errors: list[str]) -> None:
    source = PYPROJECT.read_text(encoding="utf-8")
    dependencies = {
        _requirement_name(item) for item in _string_array(_section(source, "project"), "dependencies")
    }
    leaked = dependencies & QUANT_OWNED_DISTRIBUTIONS
    if leaked:
        errors.append(
            "WealthOS 仍直接声明 WealthQuant adapter 依赖："
            + ", ".join(sorted(leaked))
            + "。"
        )

    missing_platform = PLATFORM_OWNED_DISTRIBUTIONS - dependencies
    if missing_platform:
        errors.append(
            "WealthOS 缺少自身 adapter 直接使用的平台依赖："
            + ", ".join(sorted(missing_platform))
            + "。"
        )

    extras = _optional_groups(_section(source, "project.optional-dependencies"))
    for extra, expected in EXPECTED_EXTRAS.items():
        if extras.get(extra) != expected:
            errors.append(f"{extra} 必须精确委托给固定 WealthQuant a6 extra：{expected}。")
    retired = sorted(set(extras) & {"qlib-import", "qlib-native"})
    if retired:
        errors.append(f"仍存在无 owner 的旧空 extra：{', '.join(retired)}。")


def _validate_lock(errors: list[str]) -> None:
    source = LOCK.read_text(encoding="utf-8")
    project = next(
        (
            block
            for block in re.split(r"^\[\[package\]\]\s*$", source, flags=re.MULTILINE)
            if re.search(r'^name = "wealth-os-api"\s*$', block, re.MULTILINE)
        ),
        None,
    )
    if project is None:
        errors.append("uv.lock 缺少 wealth-os-api 项。")
        return
    dependencies_section = project.split("[package.optional-dependencies]", 1)[0]
    dependencies_match = re.search(
        r"^dependencies\s*=\s*\[(.*?)^\]",
        dependencies_section,
        re.MULTILINE | re.DOTALL,
    )
    direct = {
        _canonicalize(name)
        for name in re.findall(
            r'name = "([^"]+)"',
            dependencies_match.group(1) if dependencies_match else "",
        )
    }
    leaked = direct & QUANT_OWNED_DISTRIBUTIONS
    if leaked:
        errors.append("uv.lock 仍把量化第三方包记录为 WealthOS 直接依赖：" + ", ".join(sorted(leaked)) + "。")
    optional_section = _section(project, "package.optional-dependencies")
    for extra in EXPECTED_EXTRAS:
        group_match = re.search(
            rf"^{re.escape(extra)}\s*=\s*\[(.*?)^\]",
            optional_section,
            re.MULTILINE | re.DOTALL,
        )
        entries = re.findall(
            r'name = "([^"]+)"', group_match.group(1) if group_match else ""
        )
        if entries != ["wealth-quant"]:
            errors.append(f"uv.lock 的 {extra} 没有唯一指向 wealth-quant。")


# Arrow 是公共数据契约的传输类型；仅允许固定版本投影与黄金样本装配/对照测试。
ARROW_BOUNDARY_IMPORTS = {
    "apps/api/app/infrastructure/wealth_quant/fixed_data.py": {"pyarrow"},
    "apps/api/app/infrastructure/wealth_quant/backtest_market.py": {"pyarrow"},
    "apps/api/app/infrastructure/wealth_quant/fixed_data_fixture.py": {"pyarrow"},
    "apps/api/app/infrastructure/wealth_quant/data_preparation_fixture.py": {"pyarrow"},
    "apps/api/tests/test_fixed_data_browser.py": {"pyarrow"},
    "apps/api/tests/test_portfolio_valuation.py": {"pyarrow"},
    "apps/api/tests/test_input_configuration.py": {"pyarrow"},
    "apps/api/tests/test_fixed_dataset_execution.py": {"pyarrow"},
    "apps/api/tests/test_dataset_readiness.py": {"pyarrow"},
    "apps/api/tests/test_factor_execution.py": {"pyarrow"},
    "apps/api/tests/test_input_inspection.py": {"pyarrow"},
}


def _validate_source_imports(errors: list[str]) -> None:
    for root in (API / "app", API / "tests"):
        for path in root.rglob("*.py"):
            relative = path.relative_to(ROOT).as_posix()
            leaked = (_imports(path) & QUANT_OWNED_IMPORTS) - ARROW_BOUNDARY_IMPORTS.get(relative, set())
            if leaked:
                errors.append(
                    f"平台运行时或测试直接导入量化第三方库：{relative} -> "
                    + ", ".join(sorted(leaked))
                    + "。"
                )


def _validate_wheel_contract(errors: list[str]) -> None:
    if not WHEEL.is_file():
        errors.append(f"缺少固定 WealthQuant wheel：{WHEEL.relative_to(ROOT)}。")
        return
    with zipfile.ZipFile(WHEEL) as archive:
        metadata_names = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        if len(metadata_names) != 1:
            errors.append("固定 WealthQuant wheel 的 METADATA 不唯一。")
            return
        metadata = archive.read(metadata_names[0]).decode("utf-8")
    required = (
        "Provides-Extra: sources-cn",
        "Requires-Dist: akshare",
        "Requires-Dist: tushare",
    )
    for marker in required:
        if marker not in metadata:
            errors.append(f"固定 WealthQuant wheel 未提供来源依赖契约：{marker}。")


def _validate_install_surfaces(errors: list[str]) -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    workflow = WORKFLOW.read_text(encoding="utf-8")
    if dockerfile.count("--extra quant-sources-cn") < 3:
        errors.append("development、跨架构分支和 production 镜像没有全部安装 quant-sources-cn。")
    if "--extra quant-sources-cn" not in workflow:
        errors.append("API CI 没有通过 WealthQuant extra 安装中国市场来源运行时。")
    if not DOCUMENT.is_file():
        errors.append("缺少 M6.24 第三方依赖归属记录。")


def validate() -> list[str]:
    errors: list[str] = []
    _validate_declared_dependencies(errors)
    _validate_lock(errors)
    _validate_source_imports(errors)
    _validate_wheel_contract(errors)
    _validate_install_surfaces(errors)
    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("WealthOS M6.24 第三方依赖归属门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.24 门禁通过：来源、优化、Qlib 第三方依赖只由固定 WealthQuant extras 声明，"
        "平台自身 boto3 与 pypdf adapter 归属保持明确。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
