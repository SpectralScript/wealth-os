from __future__ import annotations

import ast
from pathlib import Path

from app.cli.data_platform import build_parser
from app.main import create_app
from app.workers.data_celery_app import build_data_beat_schedule, data_celery_app

REPO_ROOT = Path(__file__).resolve().parents[3]

_LEGACY_PATHS = {
    "/api/v1/data/overview",
    "/api/v1/data/workspace-overview",
    "/api/v1/data/providers",
    "/api/v1/data/jobs",
    "/api/v1/data/products",
    "/api/v1/data/product-workspace",
    "/api/v1/data/pipeline-runs",
}


def test_main_openapi_only_exposes_data_platform_routes() -> None:
    paths = set(create_app().openapi()["paths"])

    assert not paths & _LEGACY_PATHS
    assert {
        "/api/v1/data/source-connectors",
        "/api/v1/data/sources",
        "/api/v1/data/standard-items",
    } <= paths
    assert "/api/v1/data/assets" not in paths
    assert not {
        "/api/v1/data/automations",
        "/api/v1/data/runs",
        "/api/v1/data/snapshots",
        "/api/v1/data/query",
    } & paths
    assert "/api/v1/data/standard-items/{item_code}/read" not in paths
    assert "/api/v1/data/standard-items/{item_code}/partitions" not in paths
    assert "/api/v1/quant/data/snapshots" in paths
    assert "/api/v1/quant/data/read" in paths


def test_celery_and_beat_only_register_data_platform_entrypoints() -> None:
    assert tuple(data_celery_app.conf.include) == ("app.workers.data_platform_tasks",)
    schedule = build_data_beat_schedule(queue="data")
    tasks = {str(item["task"]) for item in schedule.values()}

    assert tasks == {"wealth_os.source_control.check_source_health"}
    assert all("data_product" not in task and "datahub" not in task for task in tasks)


def test_data_platform_cli_only_exposes_source_control_command() -> None:
    parser = build_parser()

    assert parser.parse_args(["check-source-health", "--limit", "1"]).command == (
        "check-source-health"
    )


def test_runtime_and_consumer_dependency_graph_rejects_legacy_data_modules() -> None:
    roots = (
        REPO_ROOT / "apps/api/app/workers/data",
        REPO_ROOT / "apps/api/app/workers/data_platform_tasks.py",
        REPO_ROOT / "apps/api/app/application/data_consumers",
    )
    forbidden = {
        "app.application.data_products",
        "app.application.data_jobs",
        "app.application.data_items",
        "app.application.data_providers",
        "app.datahub",
        "app.models.data_product",
        "app.models.datahub",
    }
    imports: set[str] = set()
    files = [
        path
        for root in roots
        for path in ([root] if root.is_file() else root.rglob("*.py"))
    ]
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
            elif isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)

    assert not {
        imported
        for imported in imports
        if any(
            imported == item or imported.startswith(f"{item}.")
            for item in forbidden
        )
    }


def test_dashboard_and_trading_do_not_query_data_platform_orm() -> None:
    roots = (
        REPO_ROOT / "apps/api/app/application/dashboard_projection.py",
        REPO_ROOT / "apps/api/app/services/trading.py",
    )
    forbidden = {
        "app.infrastructure.data",
        "app.infrastructure.data.models",
    }
    imports: set[str] = set()
    for path in roots:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
            elif isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)

    assert not {
        imported
        for imported in imports
        if any(
            imported == item or imported.startswith(f"{item}.")
            for item in forbidden
        )
    }
