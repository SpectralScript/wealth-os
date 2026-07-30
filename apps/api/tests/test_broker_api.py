import hashlib
import hmac
import json
import time
from collections.abc import Generator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Account, AuditLog, BrokerConnection, Portfolio, User
from app.schemas.broker import BrokerShadowReadinessRead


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


def test_shadow_readiness_is_readable_but_live_admission_write_requires_admin(
    monkeypatch,
) -> None:
    readiness = BrokerShadowReadinessRead(
        binding_id="binding-1",
        market="US",
        minimum_shadow_days=20,
        passed_shadow_days=20,
        expected_trade_dates=[],
        passed_trade_dates=[],
        missing_trade_dates=[],
        failed_trade_dates=[],
        partial_trade_dates=[],
        latest_observed_on="2026-07-17",
        ready=True,
        blockers=[],
    )
    monkeypatch.setattr(
        "app.api.v1.brokers.get_shadow_readiness",
        lambda *_args, **_kwargs: readiness,
    )
    with build_api_client() as (client, _):
        register_user(client, "broker-admission-admin@example.com")
        viewer_tokens = register_user(
            client,
            "broker-admission-viewer@example.com",
        )

        readiness_response = client.get(
            "/api/v1/brokers/account-bindings/binding-1/shadow-readiness"
            "?market=US&minimum_shadow_days=20",
            headers=auth_headers(viewer_tokens),
        )
        list_response = client.get(
            "/api/v1/brokers/live-admissions",
            headers=auth_headers(viewer_tokens),
        )
        write_response = client.post(
            "/api/v1/brokers/live-admissions",
            headers=auth_headers(viewer_tokens),
            json={
                "binding_id": "binding-1",
                "automation_level": "L2",
                "market": "US",
                "allowed_symbols": ["AAPL"],
                "allowed_strategy_version_ids": ["strategy-version-1"],
                "max_order_notional": "1000",
                "max_daily_notional": "2000",
                "window_timezone": "America/New_York",
                "window_start": "09:30",
                "window_end": "16:00",
                "minimum_shadow_days": 20,
                "approval_reason": "已完成二十个正式交易日影子运行和紧急停止演练。",
                "expires_at": "2026-08-18T00:00:00Z",
            },
        )

    assert readiness_response.status_code == 200
    assert readiness_response.json()["ready"] is True
    assert readiness_response.json()["passed_shadow_days"] == 20
    assert list_response.status_code == 200
    assert list_response.json() == []
    assert write_response.status_code == 403
    assert write_response.json()["detail"] == "只有管理员可以批准或吊销有限实盘准入。"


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


def test_reconciliation_api_persists_issues_and_activates_safety_block() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "broker-reconciliation@example.com")
        portfolio_id = seed_broker_fixture(
            session_local,
            "broker-reconciliation@example.com",
        )
        with session_local() as db:
            account = Account(
                portfolio_id=portfolio_id,
                name="Paper 对账账户",
                account_type="paper",
                currency="CNY",
                cash_balance="100000",
                available_cash="100000",
            )
            db.add(account)
            db.commit()
            account_id = account.id

        response = client.post(
            "/api/v1/brokers/reconciliations",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "account_id": account_id,
                "broker_type": "paper",
                "environment": "sandbox",
                "as_of": "2026-07-18T18:00:00+08:00",
                "cash_balance": "99999",
                "available_cash": "100000",
                "currency": "CNY",
                "positions": [],
                "orders": [],
                "raw_payload": {"snapshot_id": "paper-snapshot-1"},
            },
        )
        resolution_response = client.patch(
            f"/api/v1/brokers/reconciliation-issues/{response.json()['issues'][0]['id']}",
            headers=auth_headers(tokens),
            json={
                "status": "resolved",
                "resolution_note": "已核对券商流水，等待下一次完整账户快照复核。",
            },
        )
        duplicate_resolution_response = client.patch(
            f"/api/v1/brokers/reconciliation-issues/{response.json()['issues'][0]['id']}",
            headers=auth_headers(tokens),
            json={
                "status": "ignored",
                "resolution_note": "重复处置不应覆盖首次人工审计结论。",
            },
        )
        list_response = client.get(
            "/api/v1/brokers/reconciliations",
            headers=auth_headers(tokens),
        )
        status_response = client.get(
            "/api/v1/brokers/status",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["status"] == "failed"
    assert payload["summary"]["blocking_issue_count"] == 1
    assert payload["issues"][0]["issue_type"] == "cash_balance_mismatch"
    assert resolution_response.status_code == 200
    assert resolution_response.json()["status"] == "resolved"
    assert resolution_response.json()["resolution_note"].startswith("已核对券商流水")
    assert duplicate_resolution_response.status_code == 409
    assert list_response.status_code == 200
    assert list_response.json()[0]["id"] == payload["id"]
    reconciliation_switch = next(
        item
        for item in status_response.json()["safety_switches"]
        if item["switch_code"] == "reconciliation_block"
    )
    assert reconciliation_switch["is_active"] is True


def test_account_binding_accepts_signed_snapshot_and_exposes_schedule(
    monkeypatch,
) -> None:
    from app.core.config import get_settings

    current_secret = "current-broker-webhook-secret-at-least-32-characters"
    previous_secret = "previous-broker-webhook-secret-at-least-32-characters"
    try:
        with build_api_client() as (client, session_local):
            tokens = register_user(client, "broker-account-binding@example.com")
            portfolio_id = seed_broker_fixture(
                session_local,
                "broker-account-binding@example.com",
            )
            with session_local() as db:
                connection = db.scalar(
                    select(BrokerConnection).where(
                        BrokerConnection.user_id
                        == select(User.id)
                        .where(User.email == "broker-account-binding@example.com")
                        .scalar_subquery()
                    )
                )
                assert connection is not None
                account = Account(
                    portfolio_id=portfolio_id,
                    name="Paper 自动对账账户",
                    account_type="paper",
                    currency="CNY",
                    cash_balance="100000",
                    available_cash="88000",
                )
                db.add(account)
                db.commit()
                connection_id = connection.id
                account_id = account.id

            monkeypatch.setenv(
                "BROKER_CONNECTION_WEBHOOK_SECRETS",
                json.dumps(
                    {connection_id: [current_secret, previous_secret]},
                    separators=(",", ":"),
                ),
            )
            get_settings.cache_clear()
            binding_response = client.post(
                "/api/v1/brokers/account-bindings",
                headers=auth_headers(tokens),
                json={
                    "connection_id": connection_id,
                    "portfolio_id": portfolio_id,
                    "account_id": account_id,
                    "external_account_id": "PAPER-EXT-0001",
                    "reconciliation_interval_minutes": 1440,
                    "snapshot_max_age_minutes": 2160,
                },
            )
            assert binding_response.status_code == 200
            binding = binding_response.json()

            webhook_path = (
                f"/api/v1/brokers/webhooks/connections/{connection_id}"
                "/accounts/PAPER-EXT-0001/snapshot"
            )
            snapshot_payload = {
                "as_of": "2026-07-18T18:00:00+08:00",
                "cash_balance": "100000",
                "available_cash": "88000",
                "currency": "CNY",
                "positions": [],
                "orders": [],
                "raw_payload": {"snapshot_id": "binding-snapshot-1"},
            }
            body = json.dumps(snapshot_payload, separators=(",", ":")).encode()
            timestamp = str(int(time.time()))
            signed_payload = timestamp.encode() + b"." + webhook_path.encode() + b"." + body
            signature = hmac.new(
                previous_secret.encode(),
                signed_payload,
                hashlib.sha256,
            ).hexdigest()
            webhook_response = client.post(
                webhook_path,
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-WealthQuant-Timestamp": timestamp,
                    "X-WealthQuant-Signature": f"sha256={signature}",
                },
            )
            status_response = client.get(
                "/api/v1/brokers/status",
                headers=auth_headers(tokens),
            )

        assert webhook_response.status_code == 200
        assert webhook_response.json()["status"] == "passed"
        assert webhook_response.json()["binding_id"] == binding["id"]
        assert status_response.status_code == 200
        stored_binding = status_response.json()["account_bindings"][0]
        assert stored_binding["external_account_id"] == "PAPER-EXT-0001"
        assert stored_binding["last_reconciliation_run_id"] == webhook_response.json()["id"]
        assert stored_binding["last_error"] is None
    finally:
        get_settings.cache_clear()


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
