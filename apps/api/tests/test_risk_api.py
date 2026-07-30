from collections.abc import Generator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Account, Portfolio, RiskRule, User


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

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), testing_session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def register_user(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "长期投资者",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_risk_fixture(session_local: sessionmaker[Session], user_email: str) -> str:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == user_email))
        assert user is not None
        portfolio = Portfolio(
            user=user,
            name="风控组合",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟现金账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("10000.00"),
            available_cash=Decimal("10000.00"),
        )
        rule = RiskRule(
            portfolio=portfolio,
            rule_code="cash_check",
            name="现金检查",
            severity="critical",
            status="active",
            parameters={},
            effective_from=date(2026, 5, 15),
        )
        db.add_all([portfolio, account, rule])
        db.commit()
        return portfolio.id


def test_risk_checks_require_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/risk/checks")

    assert response.status_code in {401, 403}


def test_post_risk_check_executes_and_persists_result() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "risk-create@example.com")
        portfolio_id = seed_risk_fixture(session_local, "risk-create@example.com")

        response = client.post(
            "/api/v1/risk/checks",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "check_type": "cash_check",
                "market": "CN",
                "symbol": "600000.SS",
                "side": "buy",
                "quantity": 1000,
                "price": "12.00",
                "trade_date": "2026-05-15",
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["portfolio_id"] == portfolio_id
    assert payload["check_type"] == "cash_check"
    assert payload["status"] == "BLOCK"
    assert payload["evidence"]["required_cash"] == "12000.00"
    assert payload["evidence"]["available_cash"] == "10000.00"


def test_get_risk_checks_supports_portfolio_and_status_filters() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "risk-list@example.com")
        portfolio_id = seed_risk_fixture(session_local, "risk-list@example.com")
        create_response = client.post(
            "/api/v1/risk/checks",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "check_type": "cash_check",
                "market": "CN",
                "symbol": "600000.SS",
                "side": "buy",
                "quantity": 1000,
                "price": "12.00",
                "trade_date": "2026-05-15",
            },
        )
        assert create_response.status_code == 201

        response = client.get(
            "/api/v1/risk/checks",
            headers=auth_headers(tokens),
            params={"portfolio_id": portfolio_id, "status": "BLOCK"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["portfolio_id"] == portfolio_id
    assert payload[0]["status"] == "BLOCK"
