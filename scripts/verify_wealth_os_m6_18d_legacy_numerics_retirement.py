#!/usr/bin/env python3
"""校验 M6.18D：隔离旧数值算法已物理删除且不能复生。"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps/api"
APP = API / "app"
TESTS = API / "tests"
PYPROJECT = API / "pyproject.toml"
GATEWAY = APP / "application/quant_gateway.py"
DOCUMENT = ROOT / "docs/project/wealth-quant-m6-18d-legacy-numerics-retirement.md"

RETIRED_SOURCES = (
    APP / "risk/covariance.py",
    APP / "risk/factor_model.py",
    APP / "risk/forward_scenarios.py",
    APP / "risk/historical_simulation.py",
    APP / "risk/optimizer.py",
    APP / "strategies/__init__.py",
    APP / "strategies/base.py",
    APP / "strategies/mean_reversion.py",
    APP / "strategies/momentum.py",
)
RETIRED_TESTS = (
    TESTS / "test_covariance_risk.py",
    TESTS / "test_factor_risk_model.py",
    TESTS / "test_forward_scenarios.py",
    TESTS / "test_historical_simulation.py",
)
FORBIDDEN_IMPORTS = (
    "app.risk.covariance",
    "app.risk.factor_model",
    "app.risk.forward_scenarios",
    "app.risk.historical_simulation",
    "app.risk.optimizer",
    "app.strategies",
)
REQUIRED_GATEWAY_METHODS = (
    "calculate_risk",
    "estimate_covariance",
    "calculate_tail_risk",
    "calculate_forward_risk",
    "optimize",
    "estimate_factor_risk",
    "run_backtest",
)


def _relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _imports(path: Path) -> tuple[str, ...]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return ()
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names.append(node.module)
    return tuple(names)


def validate() -> list[str]:
    errors: list[str] = []
    for path in (*RETIRED_SOURCES, *RETIRED_TESTS):
        if path.exists():
            errors.append(f"已退役的旧数值源码仍存在：{_relative(path)}。")

    for path in (*APP.rglob("*.py"), *TESTS.rglob("*.py")):
        for imported in _imports(path):
            if any(
                imported == forbidden or imported.startswith(f"{forbidden}.")
                for forbidden in FORBIDDEN_IMPORTS
            ):
                errors.append(f"源码重新导入已退役数值模块：{_relative(path)} -> {imported}。")

    pyproject_source = PYPROJECT.read_text(encoding="utf-8")
    project_section = pyproject_source.split("[project]", 1)[-1].split("\n[", 1)[0]
    if re.search(r'^\s*"pyportfolioopt(?:\[|[<>=!~])', project_section, re.MULTILINE | re.I):
        errors.append("WealthOS 不得直接依赖 PyPortfolioOpt；组合优化依赖归 WealthQuant。")

    gateway_source = GATEWAY.read_text(encoding="utf-8")
    for method in REQUIRED_GATEWAY_METHODS:
        if f"def {method}(" not in gateway_source:
            errors.append(f"QuantGateway 缺少替代旧数值算法的公共端口：{method}。")

    if not DOCUMENT.is_file():
        errors.append("缺少 M6.18D 关闭文档。")
    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("WealthOS M6.18D 旧数值算法退役门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.18D 门禁通过：旧风险/优化/策略数值内核与专属测试已物理删除，"
        "PyPortfolioOpt 不再是平台直接依赖，量化计算只经 QuantGateway 进入 WealthQuant。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
