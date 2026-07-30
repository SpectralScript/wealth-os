import base64
import json
from collections.abc import Generator
from contextlib import contextmanager
from typing import cast

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import brokers as broker_routes
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import AuditLog, BrokerConnection, BrokerCredential, User
from app.services.broker_credentials import (
    BrokerCredentialError,
    build_broker_credential_vault,
    read_broker_credential_secret,
)


def _master_key(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _vault_settings(
    *,
    current: str,
    include_previous: bool = False,
) -> Settings:
    keys = {"current": SecretStr(_master_key(b"b" * 32))}
    if include_previous:
        keys["previous"] = SecretStr(_master_key(b"a" * 32))
    return Settings(
        broker_credential_master_keys=keys,
        broker_credential_current_key_id=current,
    )


@contextmanager
def _build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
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

    def override_get_db() -> Generator[Session, None, None]:
        with testing_session_local() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), testing_session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def _register(client: TestClient, *, email: str) -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "凭证管理员",
        },
    )
    assert response.status_code == 201
    return cast(dict[str, object], response.json())


def _headers(tokens: dict[str, object]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _seed_connection(
    session_local: sessionmaker[Session],
    *,
    email: str,
) -> str:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        connection = BrokerConnection(
            user=user,
            broker_type="paper",
            environment="sandbox",
            display_name="凭证测试连接",
            status="connected",
            capabilities={"submit_order": True},
        )
        db.add(connection)
        db.commit()
        return connection.id


def test_broker_credential_lifecycle_never_exposes_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_secret = "broker-api-secret-original"
    rotated_secret = "broker-api-secret-rotated"
    previous_settings = Settings(
        broker_credential_master_keys={
            "previous": SecretStr(_master_key(b"a" * 32))
        },
        broker_credential_current_key_id="previous",
    )
    monkeypatch.setattr(broker_routes, "get_settings", lambda: previous_settings)

    with _build_api_client() as (client, session_local):
        tokens = _register(client, email="credential-owner@example.com")
        connection_id = _seed_connection(
            session_local,
            email="credential-owner@example.com",
        )
        create_response = client.post(
            f"/api/v1/brokers/connections/{connection_id}/credentials",
            headers=_headers(tokens),
            json={"key_name": "api_secret", "secret_value": original_secret},
        )

        assert create_response.status_code == 200
        created = create_response.json()
        assert created["secret_hint"] == "••••inal"
        assert created["secret_version"] == 1
        assert created["key_version"] == "previous"
        assert original_secret not in create_response.text
        assert "encrypted_secret_ref" not in created
        assert "secret_value" not in created

        list_response = client.get(
            f"/api/v1/brokers/connections/{connection_id}/credentials",
            headers=_headers(tokens),
        )
        assert list_response.status_code == 200
        assert list_response.json() == [created]

        with session_local() as db:
            credential = db.get(BrokerCredential, created["id"])
            assert credential is not None
            assert credential.encrypted_secret_ref.startswith("enc:v1:")
            assert original_secret not in credential.encrypted_secret_ref
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "broker.credential_create"
                )
            )
            assert audit is not None
            assert original_secret not in json.dumps(audit.details)

        rotation_settings = _vault_settings(
            current="current",
            include_previous=True,
        )
        monkeypatch.setattr(broker_routes, "get_settings", lambda: rotation_settings)
        rewrap_response = client.post(
            f"/api/v1/brokers/connections/{connection_id}/credentials/rewrap",
            headers=_headers(tokens),
        )
        assert rewrap_response.status_code == 200
        assert rewrap_response.json() == {
            "rewrapped_count": 1,
            "key_version": "current",
        }

        with session_local() as db:
            credential = db.get(BrokerCredential, created["id"])
            assert credential is not None
            assert credential.secret_version == 1
            assert credential.rewrapped_at is not None
            assert (
                read_broker_credential_secret(
                    db,
                    credential=credential,
                    vault=build_broker_credential_vault(
                        _vault_settings(current="current")
                    ),
                    mark_used=False,
                )
                == original_secret
            )

        rotate_response = client.post(
            f"/api/v1/brokers/connections/{connection_id}/credentials",
            headers=_headers(tokens),
            json={"key_name": "api_secret", "secret_value": rotated_secret},
        )
        assert rotate_response.status_code == 200
        rotated = rotate_response.json()
        assert rotated["secret_version"] == 2
        assert rotated["key_version"] == "current"
        assert rotated["rotated_at"] is not None
        assert rotated_secret not in rotate_response.text

        revoke_response = client.delete(
            (
                f"/api/v1/brokers/connections/{connection_id}"
                f"/credentials/{created['id']}"
            ),
            headers=_headers(tokens),
        )
        assert revoke_response.status_code == 200
        assert revoke_response.json()["status"] == "revoked"
        assert revoke_response.json()["secret_hint"] == "已吊销"

        with session_local() as db:
            credential = db.get(BrokerCredential, created["id"])
            assert credential is not None
            assert credential.encrypted_secret_ref == "revoked"
            assert credential.key_version is None
            with pytest.raises(BrokerCredentialError, match="已停用"):
                read_broker_credential_secret(
                    db,
                    credential=credential,
                    vault=build_broker_credential_vault(
                        _vault_settings(current="current")
                    ),
                )


def test_broker_credentials_enforce_user_and_role_boundaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        broker_routes,
        "get_settings",
        lambda: _vault_settings(current="current"),
    )

    with _build_api_client() as (client, session_local):
        owner_tokens = _register(client, email="credential-admin@example.com")
        viewer_tokens = _register(client, email="credential-viewer@example.com")
        owner_connection_id = _seed_connection(
            session_local,
            email="credential-admin@example.com",
        )
        viewer_connection_id = _seed_connection(
            session_local,
            email="credential-viewer@example.com",
        )

        viewer_write = client.post(
            f"/api/v1/brokers/connections/{viewer_connection_id}/credentials",
            headers=_headers(viewer_tokens),
            json={"key_name": "api_secret", "secret_value": "viewer-secret"},
        )
        cross_user_list = client.get(
            f"/api/v1/brokers/connections/{viewer_connection_id}/credentials",
            headers=_headers(owner_tokens),
        )

    assert viewer_write.status_code == 403
    assert cross_user_list.status_code == 404
    assert owner_connection_id != viewer_connection_id


def test_broker_credential_write_requires_configured_vault(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(broker_routes, "get_settings", Settings)

    with _build_api_client() as (client, session_local):
        tokens = _register(client, email="credential-vault@example.com")
        connection_id = _seed_connection(
            session_local,
            email="credential-vault@example.com",
        )
        response = client.post(
            f"/api/v1/brokers/connections/{connection_id}/credentials",
            headers=_headers(tokens),
            json={"key_name": "api_secret", "secret_value": "secret-value"},
        )

    assert response.status_code == 503
    assert response.json()["detail"] == "券商凭证加密服务尚未配置。"
