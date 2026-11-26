#!/usr/bin/env python3
"""校验 M6.17：WealthQuant 是 WealthOS 唯一量化技术权威。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps/api/app"
WEALTH_QUANT_ADAPTER = APP / "infrastructure/wealth_quant/gateway.py"
CONTROLLED_CHILD = APP / "infrastructure/program_runs/child.py"
GATEWAY_DEPENDENCY = APP / "infrastructure/wealth_quant/dependencies.py"
AUTHORITY = APP / "application/quant_authority.py"
CONFIG = APP / "core/config.py"
MAIN = APP / "main.py"
DOCUMENT = ROOT / "docs/project/wealth-quant-m6-17-single-authority.md"

RETIRED_RUNTIME_SOURCES = (
    APP / "application/quant_shadow.py",
    APP / "application/quant_portfolio_optimization.py",
)
FORBIDDEN_RUNTIME_TOKENS = (
    "QuantCapabilityMode",
    "QuantShadowExecutor",
    "effective_capability_mode",
    "legacy_or_unassigned",
    "wealth_quant_portfolio_optimization_mode",
)
RETIRED_NUMERICAL_IMPORTS = (
    "app.risk.covariance",
    "app.risk.factor_model",
    "app.risk.forward_scenarios",
    "app.risk.historical_simulation",
    "app.risk.optimizer",
    "app.strategies",
)
RETIRED_API_MODULES = (
    "backtests.py",
    "portfolio_optimizations.py",
    "research_runs.py",
    "strategies.py",
)


def _imports(path: Path) -> tuple[str, ...]:
    pattern = re.compile(
        r"^\s*(?:from\s+([A-Za-z0-9_.]+)\s+import|import\s+([A-Za-z0-9_.]+))",
        re.MULTILINE,
    )
    return tuple(
        match.group(1) or match.group(2)
        for match in pattern.finditer(path.read_text(encoding="utf-8"))
    )


def _relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def validate() -> list[str]:
    errors: list[str] = []
    production_sources = tuple(sorted(APP.rglob("*.py")))

    for path in RETIRED_RUNTIME_SOURCES:
        if path.exists():
            errors.append(f"已退役的量化旁路仍存在：{_relative(path)}。")

    direct_importers: list[str] = []
    retired_numerical_importers: list[str] = []
    for path in production_sources:
        imports = _imports(path)
        if any(
            name == "wealth_quant" or name.startswith("wealth_quant.")
            for name in imports
        ):
            direct_importers.append(_relative(path))
        if any(
            name == forbidden or name.startswith(f"{forbidden}.")
            for name in imports
            for forbidden in RETIRED_NUMERICAL_IMPORTS
        ):
            retired_numerical_importers.append(_relative(path))

    expected_importers = {
        _relative(WEALTH_QUANT_ADAPTER),
        "apps/api/app/infrastructure/wealth_quant/fixed_data.py",
        "apps/api/app/infrastructure/wealth_quant/fixed_data_fixture.py",
        "apps/api/app/infrastructure/wealth_quant/data_preparation.py",
        "apps/api/app/infrastructure/wealth_quant/data_preparation_fixture.py",
        "apps/api/app/infrastructure/wealth_quant/input_configuration.py",
        "apps/api/app/infrastructure/wealth_quant/dataset_execution.py",
        "apps/api/app/infrastructure/wealth_quant/dataset_inspection.py",
        "apps/api/app/infrastructure/wealth_quant/factor_execution.py",
        "apps/api/app/infrastructure/wealth_quant/factor_page_state.py",
        "apps/api/app/infrastructure/wealth_quant/factor_values.py",
        "apps/api/app/infrastructure/wealth_quant/strategy_execution.py",
        "apps/api/app/infrastructure/wealth_quant/fixed_backtest.py",
        "apps/api/app/infrastructure/wealth_quant/backtest_market.py",
        "apps/api/app/infrastructure/wealth_quant/model_experiment.py",
        "apps/api/app/infrastructure/wealth_quant/model_baseline.py",
        "apps/api/app/infrastructure/wealth_quant/model_validation.py",
        "apps/api/app/infrastructure/wealth_quant/portfolio_performance.py",
    }
    if set(direct_importers) != expected_importers:
        errors.append(
            "WealthQuant 只能由唯一 infrastructure adapter 直接导入；当前为："
            + (", ".join(direct_importers) or "无")
            + "。"
        )
    if retired_numerical_importers:
        errors.append(
            "生产代码导入了已退役旧算法："
            + ", ".join(retired_numerical_importers)
            + "。"
        )

    for path in production_sources:
        source = path.read_text(encoding="utf-8")
        for token in FORBIDDEN_RUNTIME_TOKENS:
            if token in source:
                errors.append(
                    f"运行时重新出现后端选择/影子旁路：{_relative(path)}:{token}。"
                )

    dependency_source = GATEWAY_DEPENDENCY.read_text(encoding="utf-8")
    constructor_sources = [
        _relative(path)
        for path in production_sources
        if path != WEALTH_QUANT_ADAPTER
        and "WealthQuantGateway(" in path.read_text(encoding="utf-8")
    ]
    if set(constructor_sources) != {
        _relative(GATEWAY_DEPENDENCY),
        _relative(CONTROLLED_CHILD),
    }:
        errors.append(
            "WealthQuantGateway 只能由统一依赖工厂与受控隔离 child 构造；当前为："
            + (", ".join(constructor_sources) or "无")
            + "。"
        )
    child_source = CONTROLLED_CHILD.read_text(encoding="utf-8")
    for marker in (
        "verify_source_runtime(environment,",
        "expected_environment_id=profile[",
        "code_sha256",
    ):
        if marker not in child_source:
            errors.append("受控 child 缺少固定源码/调用代码身份校验：" + marker + "。")
    implementations = [
        path
        for path in production_sources
        if re.search(r"^class\s+\w+\(QuantGateway\):", path.read_text(), re.MULTILINE)
    ]
    if implementations != [WEALTH_QUANT_ADAPTER]:
        errors.append("量化端口只能有唯一 WealthQuantGateway 实现。")
    if "@lru_cache" not in dependency_source:
        errors.append("统一 QuantGateway 依赖工厂必须保持进程内复用。")

    authority_source = AUTHORITY.read_text(encoding="utf-8")
    if 'schema_version="wealth-os.quant-authority/v2"' not in authority_source:
        errors.append("量化权威报告未固定为 v2 单权威契约。")
    if 'selected_backend="wealth_quant"' not in authority_source:
        errors.append("能力评估没有固定选择 WealthQuant。")
    if 'authority="wealth_quant"' not in authority_source:
        errors.append("权威报告没有声明 WealthQuant 唯一权威。")

    config_source = CONFIG.read_text(encoding="utf-8")
    if 'Literal["legacy", "shadow", "wealth_quant"]' in config_source:
        errors.append("配置仍允许选择 legacy/shadow 量化后端。")

    main_source = MAIN.read_text(encoding="utf-8")
    if main_source.count("quant_runtime_router") != 2:
        errors.append("主应用必须且只能导入并挂载一次 quant_runtime_router。")
    for module in RETIRED_API_MODULES:
        if (APP / "api/v1" / module).exists():
            errors.append(f"旧量化 API 模块不得恢复：apps/api/app/api/v1/{module}。")

    gateway_source = (APP / "application/quant_gateway.py").read_text(encoding="utf-8")
    if (
        "compatibility.legacy_readonly" in gateway_source
        or "plan_legacy_import" in gateway_source
    ):
        errors.append("运行时 QuantGateway 不得继续暴露旧制品迁移能力。")

    if not DOCUMENT.is_file():
        errors.append("缺少 M6.17 单一量化权威关闭文档。")
    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("WealthOS M6.17 单一量化权威门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.17 单一量化权威门禁通过：WealthQuant 是唯一量化技术权威，"
        "WealthOS 仅经 QuantGateway/Quant Worker 消费；无 legacy/shadow 路由与回退。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
