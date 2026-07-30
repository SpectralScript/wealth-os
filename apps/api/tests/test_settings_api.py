from collections.abc import Generator
from contextlib import contextmanager
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Account, BrokerConnection, Portfolio, User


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
        headers={"User-Agent": "SettingsBrowser/1.0"},
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "设置管理员",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_settings_fixture(session_local: sessionmaker[Session], user_email: str) -> None:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == user_email))
        assert user is not None
        portfolio = Portfolio(
            user=user,
            name="设置中心组合",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="A 股现金账户",
            account_type="cash",
            currency="CNY",
            cash_balance=Decimal("120000.00"),
            available_cash=Decimal("80000.00"),
        )
        connection = BrokerConnection(
            user=user,
            broker_type="paper",
            environment="sandbox",
            display_name="Paper Sandbox",
            status="connected",
            capabilities={"place_order": True, "query_positions": True},
        )
        db.add_all([portfolio, account, connection])
        db.commit()


def test_settings_overview_requires_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/settings/overview")

    assert response.status_code == 401


def test_settings_overview_aggregates_identity_accounts_brokers_sessions_and_system() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "settings-overview@example.com")
        seed_settings_fixture(session_local, "settings-overview@example.com")

        response = client.get("/api/v1/settings/overview", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert payload["user"]["email"] == "settings-overview@example.com"
    assert payload["summary"]["active_account_count"] == 1
    assert payload["summary"]["broker_connection_count"] == 1
    assert payload["summary"]["active_session_count"] == 1
    assert payload["accounts"][0]["name"] == "A 股现金账户"
    assert payload["broker_status"]["connections"][0]["display_name"] == "Paper Sandbox"
    assert payload["sessions"][0]["user_agent"] == "SettingsBrowser/1.0"
    assert payload["system_status"]["database"]["status"] == "ok"
