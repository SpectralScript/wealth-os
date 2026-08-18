#!/usr/bin/env python3
"""验证 M6.13 量化技术 ORM writer 已收口。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    errors: list[str] = []
    manifest = json.loads(
        (ROOT / "apps/api/openapi-schema-manifest.json").read_text(encoding="utf-8")
    )
    paths = manifest.get("paths", {})
    retired_methods = {
        "/api/v1/risk/snapshots": "post",
        "/api/v1/portfolio-optimizations": "post",
        "/api/v1/research/runs/{research_run_id}/factor-model-release": "post",
        "/api/v1/research/runs/{research_run_id}/strategy-promotions": "post",
        "/api/v1/strategies/python": "post",
        "/api/v1/strategies/{strategy_id}/versions/{strategy_version_id}/health-check": "post",
    }
    for path, method in retired_methods.items():
        if method in paths.get(path, {}):
            errors.append(f"旧量化 ORM writer 仍在 OpenAPI：{method.upper()} {path}。")

    required = {
        "/api/v1/quant/risk/covariance",
        "/api/v1/quant/risk/factor",
        "/api/v1/quant/portfolio/optimize",
        "/api/v1/quant/artifacts/inspect",
        "/api/v1/quant/models/{model_id}/versions/{model_version}",
        "/api/v1/quant/models/{model_id}/versions/{model_version}/history",
        "/api/v1/quant/models/{model_id}/versions/{model_version}/transitions",
    }
    missing = sorted(required - set(paths))
    if missing:
        errors.append("M6.13 QuantGateway API 缺失：" + "、".join(missing) + "。")

    disposition = json.loads(
        (ROOT / "docs/project/wealth-quant-m6-13-orm-disposition.json").read_text(
            encoding="utf-8"
        )
    )
    if disposition.get("schema_version") != "wealth-os.quant-orm-disposition/v1":
        errors.append("M6.13 ORM 处置清单 schema_version 无效。")
    if disposition.get("physical_deletion_authorized") is not True:
        errors.append("M6.13 development 绿地清理必须登记已授权物理删除。")
    model_rows = disposition.get("models", [])
    expected_models = {"RiskSnapshot", "PortfolioOptimizationRun", "ResearchRun", "RunArtifact", "FactorModelRelease"}
    observed = {row.get("model") for row in model_rows if isinstance(row, dict)}
    if not expected_models <= observed:
        errors.append("M6.13 ORM 处置清单缺少核心模型。")
    for row in model_rows:
        if not isinstance(row, dict):
            errors.append("M6.13 ORM 处置项必须是 object。")
            continue
        if row.get("disposition") != "physically_deleted":
            errors.append(f"旧 ORM 尚未登记物理删除：{row.get('model')}。")
        if row.get("allowed_wealth_os_writes") != []:
            errors.append(f"已删除 ORM 不得保留 writer：{row.get('model')}。")

    web = "\n".join(
        _read(path)
        for path in (
            "apps/web/src/lib/api/risk.ts",
            "apps/web/src/lib/api/optimization.ts",
            "apps/web/src/lib/api/research.ts",
        )
    )
    for marker in (
        '"/api/v1/risk/snapshots"',
        '"/api/v1/portfolio-optimizations"',
        '"/api/v1/strategies/python"',
        "factor-model-release",
        "strategy-promotions",
    ):
        if marker in web:
            errors.append(f"Web API client 仍暴露旧量化 ORM writer：{marker}。")

    if (ROOT / "apps/api/app/cli/strategy_run.py").exists():
        errors.append("旧 StrategyRun/Signal CLI 仍存在。")

    retired_sources = (
        "apps/api/app/models/backtest.py",
        "apps/api/app/models/optimization.py",
        "apps/api/app/models/research.py",
        "apps/api/app/models/strategy.py",
        "apps/api/app/services/risk_analytics.py",
        "apps/api/app/services/portfolio_optimizations.py",
        "apps/api/app/services/factor_model_releases.py",
        "apps/api/app/services/external_factor_artifacts.py",
        "apps/api/app/services/research_runs.py",
        "apps/api/app/services/run_artifacts.py",
        "apps/api/app/services/strategy_signals.py",
        "apps/api/app/services/strategy_lifecycle.py",
        "apps/api/app/api/v1/backtests.py",
        "apps/api/app/api/v1/portfolio_optimizations.py",
        "apps/api/app/api/v1/research_runs.py",
        "apps/api/app/api/v1/strategies.py",
    )
    present = [path for path in retired_sources if (ROOT / path).exists()]
    if present:
        errors.append("旧量化 ORM 源码仍存在：" + "、".join(present) + "。")
    migration = ROOT / "apps/api/alembic/versions/20260818_0125_remove_empty_legacy_quant_orm.py"
    if not migration.is_file():
        errors.append("缺少旧量化 ORM 不可逆清理 migration。")

    if errors:
        for error in errors:
            print(f"错误：{error}", file=sys.stderr)
        return 1
    print("M6.13 风险、模型、制品和量化 ORM 收口门禁通过。")
    return 0


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
