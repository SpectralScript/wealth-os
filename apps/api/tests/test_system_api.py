from collections.abc import Generator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app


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
            "display_name": "系统管理员",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_system_status_requires_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/system/status")

    assert response.status_code == 401


def test_system_status_returns_runtime_metadata() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "system-status@example.com")

        response = client.get("/api/v1/system/status", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "WealthQuant API"
    assert payload["environment"] in {"development", "production", "test"}
    assert payload["database"]["status"] == "ok"
    assert payload["backups"]["status"] in {"unknown", "ok", "warning"}
    assert payload["deployment"]["status"] in {"ok", "unknown"}
    assert payload["strategy_health_alerting"]["status"] in {
        "ok",
        "warning",
        "failed",
        "unknown",
    }
    assert payload["checked_at"].endswith("+08:00")
