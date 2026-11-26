from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
API_ROOT = REPO_ROOT / "apps" / "api"
APP_ROOT = API_ROOT / "app"
PUBLIC_PACKAGE_ROOT = API_ROOT / "wealth_os"

LEGACY_SCHEMA_IMPORTERS = frozenset(
    {
        "app/application/backtest_projections.py",
        "app/application/corporate_actions.py",
        "app/application/dashboard_projection.py",
        "app/application/jobs.py",
        "app/application/orders.py",
        "app/application/rebalance.py",
        "app/application/research_data_context.py",
        "app/application/research_overview.py",
        "app/application/review_workspace.py",
        "app/application/reviews.py",
        "app/application/settings_overview.py",
        "app/application/strategy_projections.py",
        "app/backtesting/strategy_validation.py",
        "app/backtesting/vectorized_scan.py",
        "app/sandbox/runner.py",
        "app/services/auth.py",
        "app/services/broker_events.py",
        "app/services/broker_statement_imports.py",
        "app/services/broker_status.py",
        "app/services/corporate_actions.py",
        "app/services/health.py",
        "app/services/instrument_lifecycle.py",
        "app/services/portfolio_optimizations.py",
        "app/services/reconciliation.py",
        "app/services/research_jobs.py",
        "app/services/research_quality.py",
        "app/services/research_runs.py",
        "app/services/strategy_lifecycle.py",
        "app/services/strategy_promotions.py",
        "app/services/system_status.py",
        "app/services/trading.py",
        "app/services/watchlist.py",
        "app/workers/performance_tasks.py",
    }
)


def _imports(path: Path) -> set[str]:
    modules: set[str] = set()
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def _matches(module: str, prefixes: tuple[str, ...]) -> bool:
    return any(module == prefix or module.startswith(f"{prefix}.") for prefix in prefixes)


def _violations(root: Path, forbidden: tuple[str, ...]) -> list[str]:
    violations: list[str] = []
    for path in sorted(root.rglob("*.py")):
        for imported in sorted(_imports(path)):
            if _matches(imported, forbidden):
                violations.append(f"{path.relative_to(API_ROOT)} -> {imported}")
    return violations


def test_legacy_public_python_package_has_been_removed() -> None:
    assert not PUBLIC_PACKAGE_ROOT.exists()


def test_domain_layer_has_no_transport_or_persistence_dependency() -> None:
    assert _violations(
        APP_ROOT / "domain",
        (
            "fastapi",
            "celery",
            "sqlalchemy",
            "app.api",
            "app.application",
            "app.infrastructure",
            "app.main",
            "app.schemas",
            "app.workers",
        ),
    ) == []


def test_primary_function_layers_do_not_depend_on_fastapi() -> None:
    violations: list[str] = []
    for relative in ("application", "domain", "infrastructure"):
        violations.extend(_violations(APP_ROOT / relative, ("fastapi", "app.api", "app.main")))
    assert violations == []


def test_fastapi_is_confined_to_http_adapter_package_and_app_entrypoint() -> None:
    importers = {
        path.relative_to(APP_ROOT).as_posix()
        for path in APP_ROOT.rglob("*.py")
        if any(_matches(module, ("fastapi",)) for module in _imports(path))
    }

    assert importers
    assert all(path == "main.py" or path.startswith("api/") for path in importers)


def test_new_function_code_cannot_extend_legacy_http_schema_coupling() -> None:
    roots = (
        APP_ROOT / "application",
        APP_ROOT / "backtesting",
        APP_ROOT / "research",
        APP_ROOT / "sandbox",
        APP_ROOT / "services",
        APP_ROOT / "workers",
    )
    actual = {
        path.relative_to(API_ROOT).as_posix()
        for root in roots
        for path in root.rglob("*.py")
        if any(_matches(module, ("app.schemas",)) for module in _imports(path))
    }

    assert actual <= LEGACY_SCHEMA_IMPORTERS


def test_application_layer_cannot_add_new_worker_dependencies() -> None:
    actual = {
        path.relative_to(API_ROOT).as_posix()
        for path in (APP_ROOT / "application").rglob("*.py")
        if any(_matches(module, ("app.workers",)) for module in _imports(path))
    }

    assert actual <= {"app/application/jobs.py"}


def test_wealth_quant_imports_are_confined_to_the_single_adapter() -> None:
    actual = {
        path.relative_to(API_ROOT).as_posix()
        for path in APP_ROOT.rglob("*.py")
        if any(_matches(module, ("wealth_quant",)) for module in _imports(path))
    }

    assert actual
    assert all(path.startswith("app/infrastructure/wealth_quant/") for path in actual)


def test_wealth_agent_由独立服务进程提供能力() -> None:
    assert _violations(APP_ROOT, ("wealth_agent",)) == []
