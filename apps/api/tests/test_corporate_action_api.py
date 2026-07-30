from collections.abc import Generator
from contextlib import contextmanager
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    AuditLog,
    CorporateAction,
    Exchange,
    Instrument,
    InstrumentIdentifier,
    InstrumentLifecycleEventApplication,
    Market,
)


@contextmanager
def build_api_client() -> Generator[
    tuple[TestClient, sessionmaker[Session]],
    None,
    None,
]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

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
            "display_name": "公司行动测试用户",
        },
    )
    assert response.status_code == 201
    return response.json()


def headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_instrument(session_local: sessionmaker[Session]) -> None:
    with session_local() as db:
        market = Market(
            code="CN_A",
            name="A 股",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(
            market=market,
            code="SSE",
            name="上海证券交易所",
        )
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SH",
            name="测试银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        db.add_all([market, exchange, instrument])
        db.commit()


def terminal_payload() -> dict[str, object]:
    today = now_china().date().isoformat()
    return {
        "market": "CN_A",
        "symbol": "600000.SH",
        "action_reason": "cash_merger",
        "record_date": today,
        "effective_date": today,
        "settlement_date": today,
        "currency": "CNY",
        "gross_cash_per_share": "12",
        "net_cash_per_share": "11.5",
        "source_authority": "上海证券交易所",
        "source_document_id": "SSE-TERMINAL-API-001",
        "source_reference": (
            "https://www.sse.com.cn/disclosure/terminal-api-001"
        ),
        "source_published_at": now_china().isoformat(),
        "confirm_authoritative_terms": True,
    }


def symbol_change_payload() -> dict[str, object]:
    return {
        "market": "CN_A",
        "current_symbol": "600000.SH",
        "new_symbol": "600001.SH",
        "effective_date": now_china().date().isoformat(),
        "source_authority": "上海证券交易所",
        "source_document_id": "SSE-SYMBOL-CHANGE-API-001",
        "source_reference": (
            "https://www.sse.com.cn/disclosure/symbol-change-api-001"
        ),
        "source_published_at": now_china().isoformat(),
        "confirm_authoritative_terms": True,
    }


def test_admin_registers_and_applies_idempotent_symbol_change() -> None:
    with build_api_client() as (client, session_local):
        admin = register(client, "symbol-change-admin@example.com")
        seed_instrument(session_local)
        payload = symbol_change_payload()

        first = client.post(
            "/api/v1/corporate-actions/symbol-changes",
            headers=headers(admin),
            json=payload,
        )
        repeated = client.post(
            "/api/v1/corporate-actions/symbol-changes",
            headers=headers(admin),
            json=payload,
        )
        listed = client.get(
            "/api/v1/corporate-actions/instrument-lifecycle-events",
            headers=headers(admin),
        )

        assert first.status_code == 200, first.text
        assert repeated.status_code == 200, repeated.text
        assert repeated.json()["id"] == first.json()["id"]
        assert first.json()["status"] == "applied"
        assert first.json()["corporate_action"]["action_type"] == "symbol_change"
        assert listed.status_code == 200
        assert [row["id"] for row in listed.json()] == [first.json()["id"]]
        with session_local() as db:
            instrument = db.scalar(select(Instrument))
            assert instrument is not None
            assert instrument.symbol == "600001.SH"
            identifiers = list(
                db.scalars(
                    select(InstrumentIdentifier).order_by(
                        InstrumentIdentifier.valid_from.asc(),
                        InstrumentIdentifier.value.asc(),
                    )
                )
            )
            assert [identifier.value for identifier in identifiers] == [
                "600000.SH",
                "600001.SH",
            ]
            assert identifiers[0].valid_to == now_china().date() - timedelta(days=1)
            assert identifiers[0].is_primary is False
            assert identifiers[1].is_primary is True
            assert (
                len(
                    list(
                        db.scalars(
                            select(InstrumentLifecycleEventApplication)
                        )
                    )
                )
                == 1
            )


def test_viewer_cannot_register_or_list_symbol_changes() -> None:
    with build_api_client() as (client, session_local):
        admin = register(client, "symbol-change-owner@example.com")
        viewer = register(client, "symbol-change-viewer@example.com")
        seed_instrument(session_local)

        forbidden_register = client.post(
            "/api/v1/corporate-actions/symbol-changes",
            headers=headers(viewer),
            json=symbol_change_payload(),
        )
        forbidden_list = client.get(
            "/api/v1/corporate-actions/instrument-lifecycle-events",
            headers=headers(viewer),
        )
        valid_register = client.post(
            "/api/v1/corporate-actions/symbol-changes",
            headers=headers(admin),
            json=symbol_change_payload(),
        )

        assert forbidden_register.status_code == 403
        assert forbidden_list.status_code == 403
        assert valid_register.status_code == 200


def test_admin_registers_idempotent_source_backed_terminal_settlement() -> None:
    with build_api_client() as (client, session_local):
        admin = register(client, "terminal-admin@example.com")
        seed_instrument(session_local)
        payload = terminal_payload()

        first = client.post(
            "/api/v1/corporate-actions/terminal-cash-settlements",
            headers=headers(admin),
            json=payload,
        )
        repeated = client.post(
            "/api/v1/corporate-actions/terminal-cash-settlements",
            headers=headers(admin),
            json=payload,
        )

        assert first.status_code == 200
        assert repeated.status_code == 200
        assert repeated.json()["id"] == first.json()["id"]
        assert first.json()["action_type"] == "terminal_cash_settlement"
        assert first.json()["provider_code"] == "official_document_import"
        with session_local() as db:
            assert len(list(db.scalars(select(CorporateAction)))) == 1
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action
                    == "corporate_action.terminal_cash_settlement_registered"
                )
            )
            assert audit is not None


def test_viewer_cannot_register_terminal_settlement_and_http_source_is_rejected() -> None:
    with build_api_client() as (client, session_local):
        admin = register(client, "terminal-owner@example.com")
        viewer = register(client, "terminal-viewer@example.com")
        seed_instrument(session_local)
        payload = terminal_payload()

        forbidden = client.post(
            "/api/v1/corporate-actions/terminal-cash-settlements",
            headers=headers(viewer),
            json=payload,
        )
        payload["source_reference"] = "http://example.com/terminal"
        invalid_source = client.post(
            "/api/v1/corporate-actions/terminal-cash-settlements",
            headers=headers(admin),
            json=payload,
        )

        assert forbidden.status_code == 403
        assert invalid_source.status_code == 422
