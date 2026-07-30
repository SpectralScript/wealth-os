import re
from collections.abc import Generator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies.data_platform import get_data_platform_unit_of_work_factory
from app.db.base import Base
from app.db.session import get_db
from app.infrastructure.data import (
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)
from app.main import app
from app.models import Account, BrokerSafetySwitch, Portfolio, User

REPO_ROOT = Path(__file__).resolve().parents[3]


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    data_platform_session_local = create_data_platform_session_factory(
        engine,
        test_mode=True,
    )

    def data_platform_uow_factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(data_platform_session_local)

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_data_platform_unit_of_work_factory] = (
        lambda: data_platform_uow_factory
    )
    try:
        yield TestClient(app), testing_session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def register_user(client: TestClient, email: str) -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "决策工作台用户",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict[str, object]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_dashboard_overview_requires_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/dashboard/overview")

    assert response.status_code == 401


def test_dashboard_overview_returns_single_authoritative_projection() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "dashboard-empty@example.com")
        response = client.get(
            "/api/v1/dashboard/overview",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["workflow"]["total_count"] == 6
    assert payload["workflow"]["current_step"] == {
        **payload["workflow"]["steps"][0],
        "is_current": True,
    }
    assert payload["workflow"]["current_step"]["key"] == "data"
    assert payload["workflow"]["current_step"]["action_label"] == "配置主数据源"
    assert payload["trading"]["summary"]["account_count"] == 0
    assert set(payload["trading"]) == {
        "summary",
        "portfolio_summary",
        "positions",
        "risk_summary",
        "timeline",
    }
    assert payload["research"]["active_signal_count"] == 0
    assert payload["findings"] == []


def test_dashboard_overview_prioritizes_emergency_stop() -> None:
    with build_api_client() as (client, session_local):
        email = "dashboard-stop@example.com"
        tokens = register_user(client, email)
        with session_local() as db:
            user = db.scalar(select(User).where(User.email == email))
            assert user is not None
            portfolio = Portfolio(
                user=user,
                name="安全门组合",
                base_currency="CNY",
                status="active",
            )
            account = Account(
                portfolio=portfolio,
                name="模拟账户",
                account_type="simulated",
                currency="CNY",
                cash_balance=Decimal("100000"),
                available_cash=Decimal("100000"),
            )
            db.add_all([portfolio, account])
            db.flush()
            switch = BrokerSafetySwitch(
                portfolio=portfolio,
                scope_type="portfolio",
                scope_id=portfolio.id,
                broker_type="*",
                environment="*",
                switch_code="emergency_stop",
                is_active=True,
                reason="演练紧急停止。",
            )
            db.add(switch)
            db.commit()

        response = client.get(
            "/api/v1/dashboard/overview",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["workflow"]["current_step"]["key"] == "risk"
    assert payload["workflow"]["current_step"]["status"] == "blocked"
    assert payload["verdict"]["tone"] == "failed"
    assert payload["priority_items"][0]["title"] == "交易安全门已启用"


def test_dashboard_types_match_openapi_response_fields() -> None:
    """首页投影的前端字段必须与当前 OpenAPI schema 同步。"""
    schema = app.openapi()
    schemas = schema["components"]["schemas"]
    type_source = (
        REPO_ROOT / "apps" / "web" / "src" / "types" / "dashboard.ts"
    ).read_text(encoding="utf-8")
    type_names = (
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
    )

    for type_name in type_names:
        match = re.search(
            rf"export type {type_name} = \{{(?P<body>.*?)^\}};",
            type_source,
            flags=re.MULTILINE | re.DOTALL,
        )
        assert match is not None, f"前端缺少 {type_name}"
        frontend_fields = {
            field.group("name")
            for field in re.finditer(
                r"^\s+(?P<name>[a-z][a-z0-9_]*)\??:",
                match.group("body"),
                flags=re.MULTILINE,
            )
        }
        openapi_fields = set(schemas[type_name]["properties"])
        assert frontend_fields == openapi_fields, (
            f"{type_name} 字段与 OpenAPI 不一致："
            f"前端独有 {sorted(frontend_fields - openapi_fields)}，"
            f"后端独有 {sorted(openapi_fields - frontend_fields)}"
        )
