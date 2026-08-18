import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
API_APP_ROOT = REPO_ROOT / "apps" / "api" / "app"
WEB_ROOT = REPO_ROOT / "apps" / "web" / "src"


def function_source(source: str, function_name: str) -> str:
    tree = ast.parse(source)
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == function_name
    )
    return ast.get_source_segment(source, function) or ""


def test_dashboard_route_is_only_an_http_adapter() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "dashboard.py").read_text(encoding="utf-8")

    model_imports = [line for line in source.splitlines() if "app.models" in line]
    assert model_imports == ["from app.models import User"]
    assert "app.services" not in source
    assert "from sqlalchemy.orm import Session" in source
    assert "sqlalchemy import select" not in source
    assert "db.execute(" not in source
    assert "db.scalars(" not in source
    assert "build_dashboard_projection" in source


def test_research_overview_route_is_only_an_http_adapter() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "research_overview.py").read_text(encoding="utf-8")

    model_imports = [line for line in source.splitlines() if "app.models" in line]
    assert model_imports == ["from app.models import User"]
    assert "app.services" not in source
    assert "sqlalchemy import select" not in source
    assert "db.execute(" not in source
    assert "db.scalars(" not in source
    assert "build_research_overview" in source
    assert "build_research_data_context" in source


def test_application_layer_does_not_depend_on_http_routes() -> None:
    violations = [
        path
        for path in (API_APP_ROOT / "application").rglob("*.py")
        if "app.api" in path.read_text(encoding="utf-8")
    ]

    assert violations == []


def test_legacy_datahub_runtime_is_removed() -> None:
    assert not list((API_APP_ROOT / "datahub").rglob("*.py"))


def test_legacy_data_workers_are_removed() -> None:
    for file_name in (
        "document_archive_tasks.py",
        "fx_tasks.py",
        "instrument_master_tasks.py",
        "instrument_lifecycle_tasks.py",
        "trading_status_tasks.py",
    ):
        assert not (API_APP_ROOT / "workers" / file_name).exists()


def test_legacy_data_route_modules_are_removed() -> None:
    for file_name in ("data.py", "data_products.py", "market_data.py"):
        assert not (API_APP_ROOT / "api" / "v1" / file_name).exists()


def test_status_projection_is_not_rebuilt_in_routes() -> None:
    route_sources = [
        (API_APP_ROOT / "api" / "v1" / file_name).read_text(encoding="utf-8")
        for file_name in ("settings.py", "system.py")
    ]

    assert all("return BrokerStatusRead(" not in source for source in route_sources)
    assert all("return SystemStatusRead(" not in source for source in route_sources)


def test_settings_overview_delegates_to_application_query() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "settings.py").read_text(encoding="utf-8")
    route_source = function_source(source, "get_settings_overview")

    assert "query_settings_overview(" in route_source
    assert "select(" not in source
    assert "db.execute" not in source
    assert "SettingsSummaryRead(" not in source


def test_rebalance_routes_delegate_transactions_to_application_use_cases() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "rebalance.py").read_text(encoding="utf-8")
    expectations = {
        "post_target_portfolio": "create_target_portfolio_use_case(",
        "get_target_portfolios": "query_target_portfolios(",
        "post_rebalance_proposal": "calculate_rebalance_proposal_use_case(",
        "get_rebalance_proposals": "query_rebalance_proposals(",
        "post_rebalance_fx_conversion_plan": "create_rebalance_fx_plan_use_case(",
        "post_rebalance_batch_approve": "batch_approve_rebalance_use_case(",
        "post_rebalance_adjust": "adjust_rebalance_use_case(",
        "post_rebalance_approve": "approve_rebalance_use_case(",
        "post_rebalance_reject": "reject_rebalance_use_case(",
    }

    for function_name, application_call in expectations.items():
        route_source = function_source(source, function_name)
        assert application_call in route_source
        assert "db.commit" not in route_source
        assert ".model_validate(" not in route_source

    assert "from app.services.rebalance import" not in source
    assert "db.commit" not in source


def test_order_routes_delegate_transactions_to_application_use_cases() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "orders.py").read_text(encoding="utf-8")
    expectations = {
        "get_orders": "query_orders(",
        "get_trades": "query_trades(",
        "get_order_plans": "query_order_plans(",
        "post_order_plan": "create_order_plan_use_case(",
        "post_order_plan_risk_check": "check_order_plan_risk_use_case(",
        "post_order_plan_approve": "approve_order_plan_use_case(",
        "post_order_plan_reject": "reject_order_plan_use_case(",
        "post_order_simulate_fill": "simulate_order_fill_use_case(",
        "get_order_broker_events": "query_order_broker_events(",
        "post_order_broker_event": "ingest_order_broker_event_use_case(",
        "post_order_cancel": "cancel_order_use_case(",
    }

    for function_name, application_call in expectations.items():
        route_source = function_source(source, function_name)
        assert application_call in route_source
        assert "db.commit" not in route_source
        assert "db.refresh" not in route_source
        assert ".model_validate(" not in route_source

    assert "from app.services" not in source
    assert "from sqlalchemy import select" not in source


def test_corporate_action_routes_delegate_to_application_use_cases() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "corporate_actions.py").read_text(encoding="utf-8")
    expectations = {
        "create_symbol_change": "create_symbol_change_use_case(",
        "get_instrument_lifecycle_events": "query_instrument_lifecycle_events(",
        "process_instrument_lifecycle_events": ("process_instrument_lifecycle_events_use_case("),
        "create_terminal_cash_settlement": "create_terminal_cash_settlement_use_case(",
        "get_corporate_action_entitlements": "query_corporate_action_entitlements(",
        "process_corporate_actions": "process_corporate_actions_use_case(",
        "resolve_corporate_action_broker_settlement": "resolve_broker_settlement_use_case(",
    }

    for function_name, application_call in expectations.items():
        route_source = function_source(source, function_name)
        assert application_call in route_source
        assert "db.commit" not in route_source
        assert "db.refresh" not in route_source
        assert ".model_validate(" not in route_source

    assert "from app.services" not in source


def test_review_routes_delegate_queries_and_transactions_to_application() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "reviews.py").read_text(encoding="utf-8")
    expectations = {
        "get_review_overview": "query_review_overview(",
        "get_review_workspace_overview": "query_review_workspace_overview(",
        "get_daily_reviews": "query_daily_reviews(",
        "post_daily_review": "save_daily_review_use_case(",
        "get_trade_reviews": "query_trade_reviews(",
        "post_trade_review": "save_trade_review_use_case(",
        "post_mistake_review": "create_mistake_review_use_case(",
        "get_mistake_reviews": "query_mistake_reviews(",
        "get_performance_ledger_snapshots": "query_ledger_snapshots(",
        "post_performance_ledger_snapshot": "capture_ledger_snapshot_use_case(",
        "get_performance_analytics": "query_performance_analytics(",
        "get_performance_daily": "query_performance_daily(",
        "post_performance_daily_rebuild": "rebuild_performance_daily_use_case(",
        "get_monthly_reviews": "query_monthly_reviews(",
        "post_monthly_review": "generate_monthly_review_use_case(",
    }

    for function_name, application_call in expectations.items():
        route_source = function_source(source, function_name)
        assert application_call in route_source
        assert "db.commit" not in route_source
        assert "db.refresh" not in route_source
        assert ".model_validate(" not in route_source

    assert "from app.services" not in source


def test_job_routes_delegate_queries_and_cancellation_to_application() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "jobs.py").read_text(encoding="utf-8")
    expectations = {
        "get_jobs": "query_job_runs(",
        "get_job_detail": "query_job_run(",
        "cancel_job_run": "cancel_job_run_use_case(",
    }

    for function_name, application_call in expectations.items():
        route_source = function_source(source, function_name)
        assert application_call in route_source
        assert "db.commit" not in route_source
        assert "db.refresh" not in route_source
        assert ".model_validate(" not in route_source

    assert "from app.services" not in source
    assert "cancel_gateway_execution" not in source


def test_execution_and_report_workers_delegate_to_application_use_cases() -> None:
    expectations = {
        "performance_tasks.py": (
            "process_due_lifecycle_events_use_case(",
            "process_corporate_actions_use_case(",
            "capture_ledger_snapshot_use_case(",
            "rebuild_performance_daily_use_case(",
        ),
    }

    for file_name, application_calls in expectations.items():
        source = (API_APP_ROOT / "workers" / file_name).read_text(encoding="utf-8")
        assert "from app.services" not in source
        assert "db.commit" not in source
        for application_call in application_calls:
            assert application_call in source


def test_broker_worker_registry_and_tasks_are_physically_removed() -> None:
    assert not (API_APP_ROOT / "workers" / "broker_celery_app.py").exists()
    assert not (API_APP_ROOT / "workers" / "broker_tasks.py").exists()


def test_strategy_health_worker_delegates_to_application_use_cases() -> None:
    assert not (API_APP_ROOT / "workers" / "strategy_health_tasks.py").exists()


def test_quant_worker_delegates_task_control_to_application_use_cases() -> None:
    source = (API_APP_ROOT / "workers" / "quant_tasks.py").read_text(encoding="utf-8")

    assert "execute_quant_job_use_case(" in source
    assert "mark_quant_job_timeout_use_case(" in source
    assert "recover_stale_quant_jobs_use_case(" in source
    assert "from app.services" not in source
    assert "from app.models" not in source
    assert "db.commit" not in source


def test_m6_11_legacy_python_execution_sources_are_physically_removed() -> None:
    retired = (
        "api/sandbox_gateway.py",
        "backtesting/python_runner.py",
        "backtesting/vectorized_scan.py",
        "backtesting/strategy_validation.py",
        "sandbox/executor.py",
        "sandbox/protocol.py",
        "sandbox/runner.py",
        "services/research_jobs.py",
        "workers/research_tasks.py",
    )

    assert [relative for relative in retired if (API_APP_ROOT / relative).exists()] == []


def test_review_workspace_overview_delegates_to_application_query() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "reviews.py").read_text(encoding="utf-8")
    route_source = function_source(source, "get_review_workspace_overview")

    assert "query_review_workspace_overview(" in route_source
    assert "select(" not in route_source
    assert "db.execute" not in route_source
    assert "db.commit" not in route_source


def test_dashboard_uses_one_domain_projection_without_client_state_machine() -> None:
    source = (WEB_ROOT / "features" / "dashboard" / "internal-dashboard.tsx").read_text(
        encoding="utf-8"
    )

    assert 'from "@/lib/api/dashboard"' in source
    assert 'from "@/lib/api-client"' not in source
    assert "buildDashboardPriorityItems" not in source
    assert "buildDashboardVerdict" not in source
    assert "buildDashboardWorkflow(" not in source
    assert source.count("fetchDashboardOverview(") == 1


def test_research_initial_load_uses_one_bounded_projection() -> None:
    source = (WEB_ROOT / "features" / "research" / "research-center.tsx").read_text(
        encoding="utf-8"
    )

    assert 'from "@/lib/api/research"' in source
    assert "fetchResearchSnapshot" not in source
    assert "fetchMarkets" not in source
    assert "fetchInstruments" not in source
    assert "fetchWatchlists" not in source
    assert "fetchBacktests" not in source
    assert "fetchStrategyRuns" not in source
    assert source.count("fetchResearchOverview(") == 1
    assert source.count("fetchResearchDataContext(") == 1


def test_research_workspace_uses_domain_clients() -> None:
    research_root = WEB_ROOT / "features" / "research"
    violations = [
        path.relative_to(REPO_ROOT)
        for path in research_root.rglob("*")
        if path.suffix in {".ts", ".tsx"}
        and ".test." not in path.name
        and 'from "@/lib/api-client"' in path.read_text(encoding="utf-8")
    ]

    assert violations == []


def test_data_workspace_uses_domain_client() -> None:
    data_root = WEB_ROOT / "features" / "data"
    violations = [
        path.relative_to(REPO_ROOT)
        for path in data_root.rglob("*")
        if path.suffix in {".ts", ".tsx"}
        and ".test." not in path.name
        and 'from "@/lib/api-client"' in path.read_text(encoding="utf-8")
    ]

    assert violations == []


def test_review_workspace_uses_domain_clients() -> None:
    review_root = WEB_ROOT / "features" / "review"
    violations = [
        path.relative_to(REPO_ROOT)
        for path in review_root.rglob("*")
        if path.suffix in {".ts", ".tsx"}
        and ".test." not in path.name
        and 'from "@/lib/api-client"' in path.read_text(encoding="utf-8")
    ]

    assert violations == []


def test_settings_workspace_uses_domain_clients() -> None:
    settings_root = WEB_ROOT / "features" / "settings"
    violations = [
        path.relative_to(REPO_ROOT)
        for path in settings_root.rglob("*")
        if path.suffix in {".ts", ".tsx"}
        and ".test." not in path.name
        and 'from "@/lib/api-client"' in path.read_text(encoding="utf-8")
    ]

    assert violations == []


def test_auth_features_use_domain_client() -> None:
    auth_root = WEB_ROOT / "features" / "auth"
    violations = [
        path.relative_to(REPO_ROOT)
        for path in auth_root.rglob("*")
        if path.suffix in {".ts", ".tsx"}
        and ".test." not in path.name
        and 'from "@/lib/api-client"' in path.read_text(encoding="utf-8")
    ]

    assert violations == []


def test_trading_workspace_uses_domain_clients() -> None:
    trading_root = WEB_ROOT / "features" / "trading"
    violations = [
        path.relative_to(REPO_ROOT)
        for path in trading_root.rglob("*")
        if path.suffix in {".ts", ".tsx"}
        and ".test." not in path.name
        and 'from "@/lib/api-client"' in path.read_text(encoding="utf-8")
    ]

    assert violations == []


def test_frontend_features_do_not_depend_on_compatibility_client() -> None:
    violations = [
        path.relative_to(REPO_ROOT)
        for path in (WEB_ROOT / "features").rglob("*")
        if path.suffix in {".ts", ".tsx"}
        and ".test." not in path.name
        and 'from "@/lib/api-client"' in path.read_text(encoding="utf-8")
    ]

    assert violations == []


def test_compatibility_client_is_removed() -> None:
    assert not (WEB_ROOT / "lib" / "api-client.ts").exists()
