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
    source = (API_APP_ROOT / "api" / "v1" / "research_overview.py").read_text(
        encoding="utf-8"
    )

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


def test_stock_research_raw_job_delegates_research_document_projection() -> None:
    source = (
        API_APP_ROOT / "datahub" / "jobs" / "stock_research_raw.py"
    ).read_text(encoding="utf-8")

    assert "materialize_research_documents(" in source
    assert "NewsSource(" not in source
    assert "SourceDocument(" not in source
    assert "NewsArticle(" not in source
    assert "NewsInstrumentLink(" not in source


def test_document_archive_worker_delegates_application_use_case() -> None:
    source = (
        API_APP_ROOT / "workers" / "document_archive_tasks.py"
    ).read_text(encoding="utf-8")

    assert "archive_source_documents_use_case(" in source
    assert "from app.services" not in source
    assert "db.commit" not in source
    assert "SourceDocumentArchive(" not in source
    assert "DataJob(" not in source
    assert "httpx" not in source


def test_migrated_data_routes_delegate_to_application_queries() -> None:
    source = (API_APP_ROOT / "api" / "v1" / "data.py").read_text(encoding="utf-8")
    expectations = {
        "get_etf_holding_snapshots": "query_etf_holding_snapshots(",
        "post_etf_holding_snapshot": "import_etf_holding_snapshot_use_case(",
        "get_gics_imports": "query_gics_imports(",
        "post_gics_import": "import_gics_classifications_use_case(",
        "get_data_overview": "query_data_overview(",
        "get_data_workspace_overview": "query_data_workspace_overview(",
        "get_data_dimensions": "query_data_dimensions(",
        "list_data_providers": "query_data_providers(",
        "put_provider_config": "save_data_provider_config(",
        "post_all_provider_health_checks": "check_all_data_provider_health(",
        "post_provider_health_check": "check_data_provider_health(",
        "put_dimension_source_selections": "save_dimension_source_selections(",
        "list_data_jobs": "query_data_jobs(",
        "list_data_job_workbench": "query_data_job_workbench(",
        "get_ashare_bootstrap_status": "query_ashare_bootstrap_status(",
        "run_ashare_bootstrap": "run_ashare_bootstrap_use_case(",
        "run_data_job": "run_data_job_use_case(",
        "list_quality_issues": "query_quality_issues(",
        "resolve_quality_issue": "resolve_quality_issue_by_id(",
        "list_data_item_records": "query_data_item_records(",
        "list_lineage_events": "query_lineage_events(",
    }

    for function_name, application_call in expectations.items():
        route_source = function_source(source, function_name)
        assert application_call in route_source
        assert "select(" not in route_source
        assert "db.scalar" not in route_source
        assert "db.execute" not in route_source
        assert "db.commit" not in route_source
        assert "db.refresh" not in route_source

    assert "DATA_DIMENSION_CATALOG =" not in source
    assert "PROVIDER_CATALOG =" not in source
    assert "def build_overview_dataset(" not in source
    assert "def build_dimension_catalog(" not in source


def test_status_projection_is_not_rebuilt_in_routes() -> None:
    route_sources = [
        (API_APP_ROOT / "api" / "v1" / file_name).read_text(encoding="utf-8")
        for file_name in ("brokers.py", "settings.py", "system.py")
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
        "post_multi_strategy_target": "compose_target_portfolio_use_case(",
        "post_target_portfolio": "create_target_portfolio_use_case(",
        "get_target_portfolios": "query_target_portfolios(",
        "post_rebalance_proposal": "calculate_rebalance_proposal_use_case(",
        "get_rebalance_proposals": "query_rebalance_proposals(",
        "post_rebalance_fx_conversion_plan": "create_rebalance_fx_plan_use_case(",
        "post_rebalance_batch_approve": "batch_approve_rebalance_use_case(",
        "post_rebalance_adjust": "adjust_rebalance_use_case(",
        "post_rebalance_approve": "approve_rebalance_use_case(",
        "post_rebalance_reject": "reject_rebalance_use_case(",
        "post_rebalance_convert": "convert_rebalance_use_case(",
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
    source = (API_APP_ROOT / "api" / "v1" / "corporate_actions.py").read_text(
        encoding="utf-8"
    )
    expectations = {
        "create_symbol_change": "create_symbol_change_use_case(",
        "get_instrument_lifecycle_events": "query_instrument_lifecycle_events(",
        "process_instrument_lifecycle_events": (
            "process_instrument_lifecycle_events_use_case("
        ),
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
        "broker_tasks.py": (
            "reconcile_due_broker_accounts_use_case(",
            "process_due_broker_fx_submissions_use_case(",
        ),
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


def test_data_workers_delegate_transactions_to_application_use_cases() -> None:
    expectations = {
        "document_archive_tasks.py": "archive_source_documents_use_case(",
        "fx_tasks.py": "sync_fred_h10_fx_use_case(",
        "instrument_master_tasks.py": "sync_cn_a_instrument_master_use_case(",
        "instrument_lifecycle_tasks.py": "process_due_lifecycle_events_use_case(",
        "trading_status_tasks.py": "sync_cn_a_trading_statuses_use_case(",
    }

    for file_name, application_call in expectations.items():
        source = (API_APP_ROOT / "workers" / file_name).read_text(encoding="utf-8")
        assert application_call in source
        assert "from app.services" not in source
        assert "db.commit" not in source


def test_strategy_health_worker_delegates_to_application_use_cases() -> None:
    source = (API_APP_ROOT / "workers" / "strategy_health_tasks.py").read_text(
        encoding="utf-8"
    )

    assert "run_strategy_health_scan_use_case(" in source
    assert "deliver_strategy_health_alerts_use_case(" in source
    assert "from app.services" not in source
    assert "from app.models" not in source
    assert "db.commit" not in source


def test_research_worker_delegates_task_control_to_application_use_cases() -> None:
    source = (API_APP_ROOT / "workers" / "research_tasks.py").read_text(encoding="utf-8")

    assert "execute_research_job_use_case(" in source
    assert "mark_research_job_timeout_use_case(" in source
    assert "recover_stale_research_jobs_use_case(" in source
    assert "from app.services" not in source
    assert "from app.models" not in source
    assert "db.commit" not in source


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
    assert 'workspace !== "data-context"' in source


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


def test_compatibility_client_reexports_migrated_domains() -> None:
    source = (WEB_ROOT / "lib" / "api-client.ts").read_text(encoding="utf-8")

    assert 'from "@/lib/api/auth"' in source
    assert 'from "@/lib/api/broker"' in source
    assert 'from "@/lib/api/broker-statements"' in source
    assert 'from "@/lib/api/corporate-actions"' in source
    assert 'from "@/lib/api/data"' in source
    assert 'from "@/lib/api/fx-conversion"' in source
    assert 'from "@/lib/api/market"' in source
    assert 'from "@/lib/api/market-data"' in source
    assert 'from "@/lib/api/optimization"' in source
    assert 'from "@/lib/api/platform"' in source
    assert 'from "@/lib/api/portfolio"' in source
    assert 'from "@/lib/api/research"' in source
    assert 'from "@/lib/api/review"' in source
    assert 'from "@/lib/api/rebalance"' in source
    assert 'from "@/lib/api/risk"' in source
    assert 'from "@/lib/api/settings"' in source
    assert 'from "@/lib/api/trading"' in source
    assert "\nimport " not in source
    assert "export function " not in source
    assert "export async function " not in source
    assert "export function fetchSettingsOverview(" not in source
    assert "export function fetchBrokerCredentials(" not in source
    assert "export function fetchBrokerStatementImports(" not in source
    assert "export function revokeSession(" not in source
    assert "export function fetchFxRates(" not in source
    assert "export function createPortfolioAccount(" not in source
    assert "export function fetchCorporateActionEntitlements(" not in source
    assert "export function runDataJob(" not in source
    assert "export function fetchDataOverview(" not in source
    assert "export function fetchDataProviders(" not in source
    assert "export function fetchDataQualityIssues(" not in source
    assert "export function fetchMarkets(" not in source
    assert "export function fetchPortfolios(" not in source
    assert "export function fetchResearchRuns(" not in source
    assert "export function fetchReviewOverview(" not in source
    assert "export function fetchTrades(" not in source
