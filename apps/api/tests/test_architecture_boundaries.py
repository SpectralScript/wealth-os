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


def test_document_archive_worker_delegates_domain_service() -> None:
    source = (
        API_APP_ROOT / "workers" / "document_archive_tasks.py"
    ).read_text(encoding="utf-8")

    assert "enqueue_eligible_document_archives(" in source
    assert "process_due_document_archives(" in source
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
        "get_data_overview": "load_datahub_overview_inputs(",
        "get_data_dimensions": "load_datahub_overview_inputs(",
        "list_data_providers": "query_data_providers(",
        "put_provider_config": "save_data_provider_config(",
        "post_all_provider_health_checks": "check_all_data_provider_health(",
        "post_provider_health_check": "check_data_provider_health(",
        "put_dimension_source_selections": "save_dimension_source_selections(",
        "list_data_jobs": "query_data_jobs(",
        "list_data_job_workbench": "query_data_job_workbench(",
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


def test_status_projection_is_not_rebuilt_in_routes() -> None:
    route_sources = [
        (API_APP_ROOT / "api" / "v1" / file_name).read_text(encoding="utf-8")
        for file_name in ("brokers.py", "settings.py", "system.py")
    ]

    assert all("return BrokerStatusRead(" not in source for source in route_sources)
    assert all("return SystemStatusRead(" not in source for source in route_sources)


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
