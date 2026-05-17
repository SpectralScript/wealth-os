from collections.abc import Generator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import AuditLog, BrokerConnection, Portfolio, User


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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
            "display_name": "券商管理员",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_broker_fixture(session_local: sessionmaker[Session], user_email: str) -> str:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == user_email))
        assert user is not None
        portfolio = Portfolio(
            user=user,
            name="Broker API 组合",
            base_currency="CNY",
            status="active",
        )
        connection = BrokerConnection(
            user=user,
            broker_type="paper",
            environment="sandbox",
            display_name="Paper Sandbox",
            status="connected",
            capabilities={"submit_order": True, "account_snapshot": True},
        )
        db.add_all([portfolio, connection])
        db.commit()
        return portfolio.id


def test_broker_status_requires_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/brokers/status")

    assert response.status_code == 401


def test_broker_status_returns_connections_and_safety_summary() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "broker-status@example.com")
        portfolio_id = seed_broker_fixture(session_local, "broker-status@example.com")
        switch_response = client.post(
            "/api/v1/brokers/safety-switches",
            headers=auth_headers(tokens),
            json={
                "scope_type": "portfolio",
                "scope_id": portfolio_id,
                "portfolio_id": portfolio_id,
                "broker_type": "*",
                "environment": "*",
                "switch_code": "emergency_stop",
                "is_active": True,
                "reason": "组合暂停。",
            },
        )
        assert switch_response.status_code == 200

        response = client.get("/api/v1/brokers/status", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert payload["live_trading_enabled"] is False
    assert payload["emergency_stop_active"] is True
    assert payload["connections"][0]["broker_type"] == "paper"
    assert payload["connections"][0]["environment"] == "sandbox"
    assert payload["safety_switches"][0]["scope_type"] == "portfolio"
    assert payload["safety_switches"][0]["is_active"] is True


def test_upsert_safety_switch_writes_audit_log() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "broker-switch@example.com")
        portfolio_id = seed_broker_fixture(session_local, "broker-switch@example.com")

        response = client.post(
            "/api/v1/brokers/safety-switches",
            headers=auth_headers(tokens),
            json={
                "scope_type": "portfolio",
                "scope_id": portfolio_id,
                "portfolio_id": portfolio_id,
                "broker_type": "*",
                "environment": "*",
                "switch_code": "emergency_stop",
                "is_active": True,
                "reason": "人工紧急停止。",
            },
        )

        with session_local() as db:
            audit = db.scalar(
                select(AuditLog).where(AuditLog.action == "broker.safety_switch_upsert")
            )

    assert response.status_code == 200
    payload = response.json()
    assert payload["scope_type"] == "portfolio"
    assert payload["scope_id"] == portfolio_id
    assert payload["is_active"] is True
    assert audit is not None
    assert audit.details["scope_type"] == "portfolio"
    assert audit.details["is_active"] is True


def test_viewer_cannot_update_safety_switches() -> None:
    with build_api_client() as (client, session_local):
        register_user(client, "broker-admin@example.com")
        viewer_tokens = register_user(client, "broker-viewer@example.com")
        portfolio_id = seed_broker_fixture(session_local, "broker-viewer@example.com")

        response = client.post(
            "/api/v1/brokers/safety-switches",
            headers=auth_headers(viewer_tokens),
            json={
                "scope_type": "portfolio",
                "scope_id": portfolio_id,
                "portfolio_id": portfolio_id,
                "broker_type": "*",
                "environment": "*",
                "switch_code": "emergency_stop",
                "is_active": True,
                "reason": "viewer 不应能更新。",
            },
        )

    assert response.status_code == 403


def test_safety_switch_rejects_unknown_scope_type() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "broker-invalid-scope@example.com")
        portfolio_id = seed_broker_fixture(session_local, "broker-invalid-scope@example.com")

        response = client.post(
            "/api/v1/brokers/safety-switches",
            headers=auth_headers(tokens),
            json={
                "scope_type": "user",
                "scope_id": portfolio_id,
                "portfolio_id": portfolio_id,
                "broker_type": "*",
                "environment": "*",
                "switch_code": "emergency_stop",
                "is_active": True,
            },
        )

    assert response.status_code == 422
