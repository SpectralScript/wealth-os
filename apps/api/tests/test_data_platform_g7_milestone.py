from __future__ import annotations

import ast
import inspect
from dataclasses import fields
from pathlib import Path

from app.application.data_consumers import (
    BacktestDataConsumer,
    ConsumerDataRequest,
    PerformanceDataConsumer,
    ResearchDataConsumer,
    RiskDataConsumer,
    TradingDataConsumer,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
CONSUMER_ROOT = REPO_ROOT / "apps/api/app/application/data_consumers"
ALLOWED_APPLICATION_IMPORTS = (
    "app.application.data.fitness",
    "app.application.data.querying",
    "app.application.data_consumers",
    "app.domain.data",
)
REQUIRED_ARTIFACT_MARKERS = frozenset(
    {
        "research_run_data_manifest",
        "parameter_scan_data_manifest",
        "qlib_data_manifest",
        "event_driven",
        "vectorized",
        "_backtest_data_manifest",
        "risk_snapshot",
        "performance_attribution",
        "production_trading_data_bundle",
    }
)


def test_g7_consumers_require_fixed_snapshot_release_and_business_context() -> None:
    request_fields = {item.name for item in fields(ConsumerDataRequest)}
    assert request_fields == {
        "input_name",
        "asset_key",
        "snapshot_id",
        "release_id",
        "purpose",
        "scope",
        "decision_time",
        "semantics",
        "selected_fields",
    }
    assert "channel" not in request_fields
    assert "selector" not in request_fields

    entrypoints = (
        (ResearchDataConsumer.create_research_run, {"requests", "code_hash", "parameters"}),
        (
            ResearchDataConsumer.create_parameter_scan,
            {"requests", "code_hash", "parameter_grid"},
        ),
        (
            ResearchDataConsumer.create_qlib_workflow,
            {"requests", "code_hash", "qlib_config"},
        ),
        (
            BacktestDataConsumer.create_run,
            {"engine", "requests", "strategy_code_hash", "parameters"},
        ),
        (RiskDataConsumer.create_snapshot, {"requests", "portfolio_hash"}),
        (
            PerformanceDataConsumer.create_daily_attribution,
            {"requests", "ledger_snapshot_hash"},
        ),
        (
            TradingDataConsumer.create_production_bundle,
            {"scope", "requests"},
        ),
    )
    for entrypoint, required in entrypoints:
        parameters = inspect.signature(entrypoint).parameters
        assert {"owner_id", "decision_time"} <= set(parameters)
        assert required <= set(parameters)

    trading_dependencies = inspect.signature(TradingDataConsumer).parameters
    assert {"query_port", "fitness_evaluator", "production_gate", "artifacts"} <= set(
        trading_dependencies
    )


def test_g7_consumer_dependency_graph_only_uses_new_platform_ports() -> None:
    violations: list[str] = []
    for path in CONSUMER_ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            modules: tuple[str, ...] = ()
            if isinstance(node, ast.Import):
                modules = tuple(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules = (node.module,)
            for module in modules:
                if module.startswith("app.") and not module.startswith(ALLOWED_APPLICATION_IMPORTS):
                    violations.append(f"{path.relative_to(REPO_ROOT)} -> {module}")
    assert violations == []


def test_g7_milestone_contains_every_consumer_artifact_and_no_placeholder() -> None:
    source = "\n".join(path.read_text() for path in sorted(CONSUMER_ROOT.rglob("*.py")))
    for marker in REQUIRED_ARTIFACT_MARKERS:
        assert marker in source
    assert "TODO" not in source
    assert "NotImplementedError" not in source
    assert "app.datahub" not in source
    assert "app.models" not in source
    assert "app.application.data_providers" not in source
    assert "release_head" not in source
