from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import AuditLog, LoginSession, Role, User, UserRole

client = TestClient(app)
_MODELS = (AuditLog, LoginSession, Role, User, UserRole)


@pytest.fixture(autouse=True)
def isolated_database() -> Generator[None]:
    assert _MODELS
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def register_user(email: str = "investor@example.com", password: str = "SecurePass123!") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": "Long Term Investor",
        },
    )
    assert response.status_code == 201
    return response.json()


def login_user(email: str = "investor@example.com", password: str = "SecurePass123!") -> dict:
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )
    assert response.status_code == 200
    return response.json()


def test_register_returns_tokens_and_user() -> None:
    payload = register_user("register@example.com")

    assert payload["token_type"] == "bearer"
    assert payload["access_token"]
    assert payload["refresh_token"]
    assert payload["user"]["email"] == "register@example.com"
    assert payload["user"]["display_name"] == "Long Term Investor"
    assert payload["user"]["roles"] == ["admin"]
    assert payload["user"]["role_names"] == ["管理员"]


def test_duplicate_register_fails() -> None:
    register_user("duplicate@example.com")

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "duplicate@example.com",
            "password": "SecurePass123!",
            "display_name": "Duplicate",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "该邮箱已注册。"


def test_login_returns_tokens() -> None:
    register_user("login@example.com")

    payload = login_user("login@example.com")

    assert payload["token_type"] == "bearer"
    assert payload["access_token"]
    assert payload["refresh_token"]
    assert payload["user"]["email"] == "login@example.com"


def test_wrong_password_fails_without_account_hint() -> None:
    register_user("wrong-password@example.com")

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "wrong-password@example.com",
            "password": "incorrect",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "邮箱或密码不正确。"


def test_me_requires_access_token() -> None:
    payload = register_user("me@example.com")

    unauthorized = client.get("/api/v1/auth/me")
    authorized = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    assert authorized.json()["email"] == "me@example.com"


def test_refresh_rotates_refresh_token() -> None:
    payload = register_user("refresh@example.com")

    response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": payload["refresh_token"]},
    )
    old_token_response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": payload["refresh_token"]},
    )

    assert response.status_code == 200
    assert response.json()["refresh_token"] != payload["refresh_token"]
    assert old_token_response.status_code == 401


def test_logout_revokes_refresh_session() -> None:
    payload = register_user("logout@example.com")

    response = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
        json={"refresh_token": payload["refresh_token"]},
    )
    refresh_response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": payload["refresh_token"]},
    )

    assert response.status_code == 200
    assert response.json() == {"revoked": True, "message": "已退出登录。"}
    assert refresh_response.status_code == 401


def test_session_delete_revokes_session() -> None:
    payload = register_user("sessions@example.com")
    second_session = login_user("sessions@example.com")

    sessions = client.get(
        "/api/v1/auth/sessions",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )
    session_id = next(
        item["id"]
        for item in sessions.json()
        if item["refresh_token_hint"] == second_session["refresh_token"][-8:]
    )
    delete_response = client.delete(
        f"/api/v1/auth/sessions/{session_id}",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )
    refresh_response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second_session["refresh_token"]},
    )

    assert sessions.status_code == 200
    assert delete_response.status_code == 204
    assert refresh_response.status_code == 401


def test_sessions_include_device_metadata() -> None:
    response = client.post(
        "/api/v1/auth/register",
        headers={"User-Agent": "WealthQuantBrowser/1.0"},
        json={
            "email": "device@example.com",
            "password": "SecurePass123!",
            "display_name": "Device Investor",
        },
    )
    payload = response.json()

    sessions = client.get(
        "/api/v1/auth/sessions",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )

    assert response.status_code == 201
    assert sessions.status_code == 200
    assert sessions.json()[0]["user_agent"] == "WealthQuantBrowser/1.0"
    assert sessions.json()[0]["ip_address"]
