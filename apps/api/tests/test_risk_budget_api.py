from collections.abc import Generator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import AuditLog


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)

    def override_get_db() -> Generator[Session]:
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "风险预算测试用户",
        },
    )
    assert response.status_code == 201
    return response.json()


def headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def create_portfolio(client: TestClient, tokens: dict) -> str:
    response = client.post(
        "/api/v1/portfolios",
        headers=headers(tokens),
        json={
            "name": "风险预算组合",
            "account_name": "模拟账户",
            "base_currency": "CNY",
            "initial_cash": "100000",
        },
    )
    assert response.status_code == 201
    return response.json()["portfolio"]["id"]


def test_risk_budget_versions_supersede_and_are_audited() -> None:
    with build_api_client() as (client, session_local):
        owner = register(client, "risk-budget-owner@example.com")
        viewer = register(client, "risk-budget-viewer@example.com")
        portfolio_id = create_portfolio(client, owner)

        response = client.post(
            "/api/v1/risk-budgets",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "name": "稳健压力预算",
                "effective_from": now_china().date().isoformat(),
                "max_portfolio_stress_loss": "0.18",
                "max_position_stress_contribution": "0.08",
                "market_shocks": [
                    {"market": "CN", "shock": "-0.20"},
                    {"market": "HK", "shock": "-0.25"},
                    {"market": "US", "shock": "-0.25"},
                ],
                "rationale": "降低组合压力损失上限。",
            },
        )

        assert response.status_code == 201
        payload = response.json()
        assert payload["version"] == 2
        assert payload["status"] == "active"
        assert payload["max_portfolio_stress_loss"] == "0.18000000"
        assert payload["enforce_exposure_limits"] is False
        assert payload["max_industry_weight"] == "0.40000000"
        assert payload["max_currency_weight"] == "1.00000000"
        assert payload["industry_classification_scheme"] == "TUSHARE_INDUSTRY"
        assert payload["enforce_factor_limits"] is False
        assert payload["factor_model_code"] == "WEALTHQUANT_STYLE_RISK_V2"
        assert payload["factor_exposure_max_age_days"] == 7
        assert payload["factor_limits"] == [
            {
                "factor_code": "realized_volatility_60d",
                "minimum": None,
                "maximum": "0.50",
            },
            {
                "factor_code": "momentum_12_1",
                "minimum": "-0.20",
                "maximum": None,
            },
            {
                "factor_code": "market_beta_252d",
                "minimum": None,
                "maximum": "1.30",
            },
        ]

        owner_list = client.get(
            f"/api/v1/risk-budgets?portfolio_id={portfolio_id}",
            headers=headers(owner),
        )
        viewer_list = client.get("/api/v1/risk-budgets", headers=headers(viewer))
        assert [item["status"] for item in owner_list.json()] == [
            "active",
            "superseded",
        ]
        assert viewer_list.json() == []

        with session_local() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "risk_budget.create",
                    AuditLog.entity_id == payload["id"],
                )
            )
            assert audit is not None


def test_risk_budget_requires_scenarios_for_allowed_markets() -> None:
    with build_api_client() as (client, _session_local):
        owner = register(client, "risk-budget-invalid@example.com")
        portfolio_id = create_portfolio(client, owner)

        response = client.post(
            "/api/v1/risk-budgets",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "name": "不完整预算",
                "effective_from": now_china().date().isoformat(),
                "max_portfolio_stress_loss": "0.18",
                "max_position_stress_contribution": "0.08",
                "market_shocks": [{"market": "CN", "shock": "-0.20"}],
            },
        )

        assert response.status_code == 400
        assert "缺少压力情景" in response.json()["detail"]


def test_risk_budget_rejects_factor_not_supported_by_model_version() -> None:
    with build_api_client() as (client, _session_local):
        owner = register(client, "risk-budget-factor-version@example.com")
        portfolio_id = create_portfolio(client, owner)

        response = client.post(
            "/api/v1/risk-budgets",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "name": "错误因子模型预算",
                "effective_from": now_china().date().isoformat(),
                "max_portfolio_stress_loss": "0.18",
                "max_position_stress_contribution": "0.08",
                "factor_model_code": "WEALTHQUANT_PRICE_STYLE_V1",
                "factor_limits": [
                    {
                        "factor_code": "market_beta_252d",
                        "maximum": "1.30",
                    }
                ],
                "market_shocks": [
                    {"market": "CN", "shock": "-0.20"},
                    {"market": "HK", "shock": "-0.25"},
                    {"market": "US", "shock": "-0.25"},
                ],
            },
        )

        assert response.status_code == 400
        assert "不支持：market_beta_252d" in response.json()["detail"]
