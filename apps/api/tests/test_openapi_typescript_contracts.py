import re
from pathlib import Path

import pytest

from app.main import app

REPO_ROOT = Path(__file__).resolve().parents[3]
WEB_TYPES_ROOT = REPO_ROOT / "apps" / "web" / "src" / "types"

TYPE_CONTRACTS = {
    "datahub.ts": (
        "DataProviderHealthRead",
        "DataProviderWithHealthRead",
        "DataProviderCatalogRead",
        "DataOverviewSummaryRead",
        "DataOverviewDatasetRead",
        "DataDimensionItemRead",
        "DataDimensionCatalogRead",
        "DataOverviewRead",
        "DataWorkspaceOverviewRead",
        "DataJobRead",
        "DataJobWorkbenchRead",
        "AshareBootstrapStatusRead",
        "DataQualityIssueRead",
    ),
    "dashboard.ts": (
        "DashboardDatasetRead",
        "DashboardDataSummaryRead",
        "DashboardResearchSummaryRead",
        "DashboardSettingsSummaryRead",
        "DashboardReviewSummaryRead",
        "DashboardTradingSummaryRead",
        "DashboardActionRead",
        "DashboardVerdictRead",
        "DashboardWorkflowStepRead",
        "DashboardWorkflowRead",
        "DashboardProjectionRead",
    ),
    "news.ts": (
        "NewsSourceRead",
        "SourceDocumentRead",
        "NewsInstrumentLinkRead",
        "NewsArticleRead",
    ),
    "order.ts": (
        "OrderPlanRead",
        "OrderRead",
        "TradeRead",
    ),
    "rebalance.ts": (
        "TargetPortfolioRead",
        "RebalanceLegRead",
        "RebalanceFxRequirementRead",
        "RebalanceProposalRead",
        "InvestmentPolicyRead",
        "RiskBudgetRead",
    ),
    "research.ts": (
        "ResearchOverviewRead",
        "ResearchEvidenceRecordRead",
        "ResearchDataContextRead",
    ),
    "review.ts": (
        "ReviewOverviewRead",
        "ReviewWorkspaceOverviewRead",
        "PerformanceDailyRead",
        "PerformanceAnalyticsRead",
        "MonthlyReviewRead",
    ),
    "settings.ts": (
        "SettingsSummaryRead",
        "SettingsAccountRead",
        "SettingsOverviewRead",
    ),
    "trading.ts": (
        "TradingContextRead",
        "TradingAccountRead",
        "TradingOverviewSummaryRead",
        "TradingPendingActionRead",
        "TradingTimelineItemRead",
        "TradingOverviewRead",
    ),
}


def typescript_object_fields(type_source: str, type_name: str) -> set[str]:
    match = re.search(
        rf"export type {type_name} = \{{(?P<body>.*?)^\}};",
        type_source,
        flags=re.MULTILINE | re.DOTALL,
    )
    assert match is not None, f"前端缺少 {type_name}"
    return {
        field.group("name")
        for field in re.finditer(
            r"^\s+(?P<name>[a-z][a-z0-9_]*)\??:",
            match.group("body"),
            flags=re.MULTILINE,
        )
    }


@pytest.mark.parametrize(
    ("type_file", "type_name"),
    [
        (type_file, type_name)
        for type_file, type_names in TYPE_CONTRACTS.items()
        for type_name in type_names
    ],
)
def test_typescript_fields_match_openapi_schema(
    type_file: str,
    type_name: str,
) -> None:
    """聚合投影与核心工作区类型发生漂移时统一阻断 CI。"""

    schemas = app.openapi()["components"]["schemas"]
    type_source = (WEB_TYPES_ROOT / type_file).read_text(encoding="utf-8")
    frontend_fields = typescript_object_fields(type_source, type_name)
    openapi_fields = set(schemas[type_name]["properties"])

    assert frontend_fields == openapi_fields, (
        f"{type_name} 字段与 OpenAPI 不一致："
        f"前端独有 {sorted(frontend_fields - openapi_fields)}，"
        f"后端独有 {sorted(openapi_fields - frontend_fields)}"
    )
