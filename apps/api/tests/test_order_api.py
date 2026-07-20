import hashlib
import hmac
import json
import time
from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    Account,
    AuditLog,
    BrokerConnection,
    BrokerSafetySwitch,
    DataQualityIssue,
    Exchange,
    Instrument,
    InstrumentTradingStatus,
    Market,
    Order,
    OrderPlan,
    Portfolio,
    RiskRule,
    Trade,
    User,
)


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
            "display_name": "订单交易员",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_order_fixture(
    session_local: sessionmaker[Session],
    user_email: str,
    *,
    available_cash: Decimal = Decimal("100000.00"),
) -> tuple[str, str]:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == user_email))
        assert user is not None
        market = db.scalar(select(Market).where(Market.code == "CN"))
        if market is None:
            market = Market(
                code="CN",
                name="A 股",
                currency="CNY",
                timezone="Asia/Shanghai",
            )
            exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
            db.add_all(
                [
                    market,
                    exchange,
                    Instrument(
                        market=market,
                        exchange=exchange,
                        symbol="600000.SS",
                        name="浦发银行",
                        instrument_type="stock",
                        lot_size=100,
                        tick_size="0.01",
                        listing_status="listed",
                    ),
                ]
            )
        portfolio = Portfolio(
            user=user,
            name="订单 API 组合",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟现金账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=available_cash,
            available_cash=available_cash,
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
        return portfolio.id, account.id


def create_order_plan(client: TestClient, tokens: dict, portfolio_id: str) -> dict:
    response = client.post(
        "/api/v1/orders/plans",
        headers=auth_headers(tokens),
        json={
            "portfolio_id": portfolio_id,
            "source_type": "manual",
            "source_id": None,
            "market": "CN",
            "symbol": "600000.SS",
            "side": "buy",
            "order_type": "limit",
            "quantity": "1000",
            "limit_price": "10.5000",
        },
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["instrument_id"]
    return payload


def create_filled_order(
    client: TestClient,
    tokens: dict,
    portfolio_id: str,
    account_id: str,
    *,
    idempotency_key: str = "api-idem-history",
) -> tuple[dict, dict, dict]:
    plan = create_order_plan(client, tokens, portfolio_id)
    risk_response = client.post(
        f"/api/v1/orders/plans/{plan['id']}/risk-check",
        headers=auth_headers(tokens),
        json={"trade_date": "2026-05-15"},
    )
    assert risk_response.status_code == 200
    order_response = client.post(
        f"/api/v1/orders/plans/{plan['id']}/approve",
        headers=auth_headers(tokens),
        json={"account_id": account_id, "idempotency_key": idempotency_key},
    )
    assert order_response.status_code == 201
    order = order_response.json()
    trade_response = client.post(
        f"/api/v1/orders/{order['id']}/simulate-fill",
        headers=auth_headers(tokens),
    )
    assert trade_response.status_code == 201
    return plan, order, trade_response.json()


def test_orders_require_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.post("/api/v1/orders/plans", json={})

    assert response.status_code in {401, 403}


def test_post_order_plan_creates_draft() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-create@example.com")
        portfolio_id, _account_id = seed_order_fixture(session_local, "order-create@example.com")

        payload = create_order_plan(client, tokens, portfolio_id)

    assert payload["portfolio_id"] == portfolio_id
    assert payload["status"] == "draft"
    assert payload["risk_status"] == "PENDING"
    assert payload["estimated_amount"] == "10500.0000"
    assert payload["estimated_execution_price"] == "10.5053"
    assert payload["estimated_gross_amount"] == "10505.3000"
    assert payload["estimated_commission"] == "5.0000"
    assert payload["estimated_tax"] == "0.1100"
    assert payload["estimated_fee"] == "5.1100"
    assert payload["estimated_slippage"] == "5.3000"
    assert payload["estimated_net_cash_effect"] == "-10510.4100"
    assert payload["cost_model_version"] == "transaction-cost-v2"
    assert payload["estimated_fee_breakdown"][1]["code"] == "cn_transfer_fee"
    assert payload["cost_profile"]["market"] == "CN"
    assert payload["instrument_id"]


def test_post_order_plan_rejects_unknown_instrument() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-unknown-instrument@example.com")
        portfolio_id, _account_id = seed_order_fixture(
            session_local,
            "order-unknown-instrument@example.com",
        )

        response = client.post(
            "/api/v1/orders/plans",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "source_type": "manual",
                "source_id": None,
                "market": "CN",
                "symbol": "999999.SS",
                "side": "buy",
                "order_type": "limit",
                "quantity": "1000",
                "limit_price": "10.5000",
            },
        )

    assert response.status_code == 400
    assert "证券主数据" in response.json()["detail"]


def test_post_order_plan_rejects_unknown_side() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-invalid-side@example.com")
        portfolio_id, _account_id = seed_order_fixture(
            session_local,
            "order-invalid-side@example.com",
        )

        response = client.post(
            "/api/v1/orders/plans",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "source_type": "manual",
                "source_id": None,
                "market": "CN",
                "symbol": "600000.SS",
                "side": "hold",
                "order_type": "limit",
                "quantity": "1000",
                "limit_price": "10.5000",
            },
        )

    assert response.status_code == 422


def test_post_order_plan_rejects_market_order_with_clear_message() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-market-create@example.com")
        portfolio_id, _account_id = seed_order_fixture(
            session_local,
            "order-market-create@example.com",
        )

        response = client.post(
            "/api/v1/orders/plans",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "source_type": "manual",
                "source_id": None,
                "market": "CN",
                "symbol": "600000.SS",
                "side": "buy",
                "order_type": "market",
                "quantity": "1000",
                "limit_price": None,
            },
        )
        with session_local() as db:
            order_plan_count = len(db.scalars(select(OrderPlan)).all())

    assert response.status_code == 400
    assert "限价单" in response.json()["detail"]
    assert order_plan_count == 0


def test_post_order_plan_normalizes_market_and_symbol() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-normalize-create@example.com")
        portfolio_id, _account_id = seed_order_fixture(
            session_local,
            "order-normalize-create@example.com",
        )

        response = client.post(
            "/api/v1/orders/plans",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "source_type": "manual",
                "source_id": None,
                "market": " cn ",
                "symbol": " 600000.ss ",
                "side": "buy",
                "order_type": "limit",
                "quantity": "1000",
                "limit_price": "10.5000",
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["market"] == "CN"
    assert payload["symbol"] == "600000.SS"


def test_post_order_plan_rejects_blank_symbol_after_normalization() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-blank-symbol-create@example.com")
        portfolio_id, _account_id = seed_order_fixture(
            session_local,
            "order-blank-symbol-create@example.com",
        )

        response = client.post(
            "/api/v1/orders/plans",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "source_type": "manual",
                "source_id": None,
                "market": "CN",
                "symbol": "   ",
                "side": "buy",
                "order_type": "limit",
                "quantity": "1000",
                "limit_price": "10.5000",
            },
        )
        with session_local() as db:
            order_plan_count = len(db.scalars(select(OrderPlan)).all())

    assert response.status_code == 400
    assert "市场和证券代码" in response.json()["detail"]
    assert order_plan_count == 0


def test_order_plan_risk_check_updates_plan() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-risk@example.com")
        portfolio_id, _account_id = seed_order_fixture(session_local, "order-risk@example.com")
        plan = create_order_plan(client, tokens, portfolio_id)

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/risk-check",
            headers=auth_headers(tokens),
            json={"trade_date": "2026-05-15"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "risk_checked"
    assert payload["risk_status"] == "PASS"
    assert payload["risk_result_id"] is not None


def test_approve_order_plan_creates_submitted_order() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-approve@example.com")
        portfolio_id, account_id = seed_order_fixture(session_local, "order-approve@example.com")
        plan = create_order_plan(client, tokens, portfolio_id)
        risk_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/risk-check",
            headers=auth_headers(tokens),
            json={"trade_date": "2026-05-15"},
        )
        assert risk_response.status_code == 200

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={"account_id": account_id, "idempotency_key": "api-idem-001"},
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["order_plan_id"] == plan["id"]
    assert payload["status"] == "submitted"
    assert payload["idempotency_key"] == "api-idem-001"
    assert payload["reservation_status"] == "active"
    assert payload["reserved_cash"] == "10510.4100"
    assert payload["reserved_quantity"] == "1000.0000"


def test_suspended_submission_rolls_back_approval_but_persists_block_audit() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-suspended-api@example.com")
        portfolio_id, account_id = seed_order_fixture(
            session_local,
            "order-suspended-api@example.com",
        )
        plan = create_order_plan(client, tokens, portfolio_id)
        assert (
            client.post(
                f"/api/v1/orders/plans/{plan['id']}/risk-check",
                headers=auth_headers(tokens),
                json={"trade_date": "2026-05-15"},
            ).status_code
            == 200
        )
        with session_local() as db:
            instrument = db.get(Instrument, plan["instrument_id"])
            assert instrument is not None
            checked_at = now_china()
            db.add(
                InstrumentTradingStatus(
                    instrument_id=instrument.id,
                    provider_code="tushare",
                    status="suspended",
                    reason="接口验收停牌。",
                    effective_at=checked_at - timedelta(minutes=1),
                    known_at=checked_at - timedelta(minutes=1),
                    ingested_at=checked_at,
                )
            )
            db.commit()

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={
                "account_id": account_id,
                "idempotency_key": "api-suspended-block",
            },
        )
        with session_local() as db:
            persisted_plan = db.get(OrderPlan, plan["id"])
            audits = list(db.scalars(select(AuditLog).where(AuditLog.entity_id == plan["id"])))
            order_count = len(db.scalars(select(Order)).all())

    assert response.status_code == 400
    assert "市场状态" in response.json()["detail"]
    assert persisted_plan is not None
    assert persisted_plan.status == "risk_checked"
    assert order_count == 0
    assert {audit.action for audit in audits} >= {
        "orders.market_state_check",
        "orders.submit_blocked",
    }
    blocked = next(audit for audit in audits if audit.action == "orders.submit_blocked")
    assert blocked.details["reason"] == "market_state"
    assert blocked.details["rule_codes"] == ["instrument_trading_suspended"]


def test_approve_order_plan_rejects_blank_idempotency_key() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-blank-idem@example.com")
        portfolio_id, account_id = seed_order_fixture(session_local, "order-blank-idem@example.com")
        plan = create_order_plan(client, tokens, portfolio_id)
        risk_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/risk-check",
            headers=auth_headers(tokens),
            json={"trade_date": "2026-05-15"},
        )
        assert risk_response.status_code == 200

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={"account_id": account_id, "idempotency_key": ""},
        )

    assert response.status_code == 422


def test_approve_order_plan_rejects_whitespace_idempotency_key() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-space-idem@example.com")
        portfolio_id, account_id = seed_order_fixture(session_local, "order-space-idem@example.com")
        plan = create_order_plan(client, tokens, portfolio_id)
        risk_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/risk-check",
            headers=auth_headers(tokens),
            json={"trade_date": "2026-05-15"},
        )
        assert risk_response.status_code == 200

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={"account_id": account_id, "idempotency_key": "   "},
        )

    assert response.status_code == 400
    assert "幂等键" in response.json()["detail"]


def test_blocked_order_plan_cannot_be_approved() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-block@example.com")
        portfolio_id, account_id = seed_order_fixture(
            session_local,
            "order-block@example.com",
            available_cash=Decimal("100.00"),
        )
        plan = create_order_plan(client, tokens, portfolio_id)
        risk_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/risk-check",
            headers=auth_headers(tokens),
            json={"trade_date": "2026-05-15"},
        )
        assert risk_response.status_code == 200

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={"account_id": account_id, "idempotency_key": "api-idem-block"},
        )

    assert response.status_code == 400
    assert "BLOCK" in response.json()["detail"]


def test_emergency_stop_blocks_order_plan_approval_api() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-api-stop@example.com")
        portfolio_id, account_id = seed_order_fixture(session_local, "order-api-stop@example.com")
        plan = create_order_plan(client, tokens, portfolio_id)
        risk_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/risk-check",
            headers=auth_headers(tokens),
            json={"trade_date": "2026-05-15"},
        )
        assert risk_response.status_code == 200
        with session_local() as db:
            portfolio = db.get(Portfolio, portfolio_id)
            assert portfolio is not None
            db.add(
                BrokerSafetySwitch(
                    portfolio=portfolio,
                    scope_type="portfolio",
                    scope_id=portfolio.id,
                    broker_type="*",
                    environment="*",
                    switch_code="emergency_stop",
                    is_active=True,
                    reason="API 批准前暂停交易。",
                )
            )
            db.commit()

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={"account_id": account_id, "idempotency_key": "api-idem-stop"},
        )
        with session_local() as db:
            order_count = len(db.scalars(select(Order)).all())

    assert response.status_code == 400
    assert "安全门" in response.json()["detail"]
    assert order_count == 0


def test_open_data_quality_issue_blocks_order_plan_approval_api() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-api-quality@example.com")
        portfolio_id, account_id = seed_order_fixture(
            session_local,
            "order-api-quality@example.com",
        )
        plan = create_order_plan(client, tokens, portfolio_id)
        risk_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/risk-check",
            headers=auth_headers(tokens),
            json={"trade_date": "2026-05-15"},
        )
        assert risk_response.status_code == 200
        with session_local() as db:
            db.add(
                DataQualityIssue(
                    dataset="daily_bars",
                    provider_code="tushare",
                    market="CN",
                    symbol="600000.SS",
                    issue_type="STALE_DATA",
                    severity="warning",
                    description="API 批准前发现未关闭数据质量问题。",
                    status="OPEN",
                )
            )
            db.commit()

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={"account_id": account_id, "idempotency_key": "api-idem-quality"},
        )
        with session_local() as db:
            order_count = len(db.scalars(select(Order)).all())

    assert response.status_code == 400
    assert "数据质量" in response.json()["detail"]
    assert order_count == 0


def test_reject_order_plan_marks_plan_rejected() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-reject@example.com")
        portfolio_id, _account_id = seed_order_fixture(session_local, "order-reject@example.com")
        plan = create_order_plan(client, tokens, portfolio_id)

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/reject",
            headers=auth_headers(tokens),
            json={"reason": "价格不合适。"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "rejected"
    assert payload["rejected_at"] is not None


def test_reject_order_plan_rejects_blank_reason() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-reject-blank@example.com")
        portfolio_id, _account_id = seed_order_fixture(
            session_local,
            "order-reject-blank@example.com",
        )
        plan = create_order_plan(client, tokens, portfolio_id)

        response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/reject",
            headers=auth_headers(tokens),
            json={"reason": "   "},
        )

    assert response.status_code == 400
    assert "拒绝原因" in response.json()["detail"]


def test_simulate_fill_order_creates_trade() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-fill@example.com")
        portfolio_id, account_id = seed_order_fixture(session_local, "order-fill@example.com")
        plan = create_order_plan(client, tokens, portfolio_id)
        risk_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/risk-check",
            headers=auth_headers(tokens),
            json={"trade_date": "2026-05-15"},
        )
        assert risk_response.status_code == 200
        order_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={"account_id": account_id, "idempotency_key": "api-idem-fill"},
        )
        assert order_response.status_code == 201
        order = order_response.json()

        response = client.post(
            f"/api/v1/orders/{order['id']}/simulate-fill",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["order_id"] == order["id"]
    assert payload["order_plan_id"] == plan["id"]
    assert payload["source_type"] == "manual"
    assert payload["source_id"] is None
    assert payload["instrument_id"] == plan["instrument_id"] == order["instrument_id"]
    assert payload["quantity"] == "1000.0000"
    assert payload["reference_price"] == "10.5000"
    assert payload["price"] == "10.5053"
    assert payload["amount"] == "10505.3000"
    assert payload["gross_amount"] == "10505.3000"
    assert payload["commission"] == "5.0000"
    assert payload["tax"] == "0.1100"
    assert payload["fee"] == "5.1100"
    assert payload["slippage"] == "5.3000"
    assert payload["net_cash_effect"] == "-10510.4100"
    assert payload["cost_model_version"] == "transaction-cost-v2"
    assert payload["fee_breakdown"][1]["code"] == "cn_transfer_fee"


def test_simulate_partial_fill_updates_order_progress_and_remaining_reservation() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-partial-fill@example.com")
        portfolio_id, account_id = seed_order_fixture(
            session_local,
            "order-partial-fill@example.com",
        )
        plan = create_order_plan(client, tokens, portfolio_id)
        assert (
            client.post(
                f"/api/v1/orders/plans/{plan['id']}/risk-check",
                headers=auth_headers(tokens),
                json={"trade_date": "2026-05-15"},
            ).status_code
            == 200
        )
        order_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={"account_id": account_id, "idempotency_key": "api-idem-partial"},
        )
        assert order_response.status_code == 201
        order = order_response.json()

        fill_response = client.post(
            f"/api/v1/orders/{order['id']}/simulate-fill",
            headers=auth_headers(tokens),
            json={"quantity": "400"},
        )
        orders_response = client.get(
            "/api/v1/orders",
            headers=auth_headers(tokens),
        )

    assert fill_response.status_code == 201
    assert fill_response.json()["quantity"] == "400.0000"
    assert orders_response.status_code == 200
    updated_order = next(item for item in orders_response.json() if item["id"] == order["id"])
    assert updated_order["status"] == "partially_filled"
    assert updated_order["filled_quantity"] == "400.0000"
    assert updated_order["remaining_quantity"] == "600.0000"
    assert updated_order["average_fill_price"] == "10.5053"
    assert updated_order["reserved_cash"] == "6303.2500"
    assert updated_order["reserved_quantity"] == "600.0000"
    assert updated_order["reservation_status"] == "active"


def test_paper_broker_event_endpoint_is_idempotent_and_updates_order(
    monkeypatch,
) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("BROKER_LIVE_TRADING_ENABLED", "true")
    get_settings.cache_clear()
    try:
        with build_api_client() as (client, session_local):
            tokens = register_user(client, "order-paper-event@example.com")
            portfolio_id, account_id = seed_order_fixture(
                session_local,
                "order-paper-event@example.com",
            )
            plan = create_order_plan(client, tokens, portfolio_id)
            assert (
                client.post(
                    f"/api/v1/orders/plans/{plan['id']}/risk-check",
                    headers=auth_headers(tokens),
                    json={"trade_date": "2026-05-15"},
                ).status_code
                == 200
            )
            order_response = client.post(
                f"/api/v1/orders/plans/{plan['id']}/approve",
                headers=auth_headers(tokens),
                json={
                    "account_id": account_id,
                    "idempotency_key": "api-paper-event",
                    "broker_type": "paper",
                    "environment": "sandbox",
                },
            )
            assert order_response.status_code == 201
            order = order_response.json()
            event_payload = {
                "event_id": "paper-event-1",
                "event_type": "partial_fill",
                "broker_status": "partially_filled",
                "execution_id": "paper-execution-1",
                "cumulative_filled_quantity": "400",
                "last_fill_quantity": "400",
                "fill_price": "10.4000",
                "commission": "5",
                "tax": "0",
                "currency": "CNY",
                "occurred_at": "2026-07-18T18:00:00+08:00",
                "raw_payload": {"sequence": 1},
            }

            first_response = client.post(
                f"/api/v1/orders/{order['id']}/broker-events",
                headers=auth_headers(tokens),
                json=event_payload,
            )
            duplicate_response = client.post(
                f"/api/v1/orders/{order['id']}/broker-events",
                headers=auth_headers(tokens),
                json=event_payload,
            )
            list_response = client.get(
                f"/api/v1/orders/{order['id']}/broker-events",
                headers=auth_headers(tokens),
            )
            cancel_response = client.post(
                f"/api/v1/orders/{order['id']}/cancel",
                headers=auth_headers(tokens),
                json={"reason": "价格条件变化，停止追价。"},
            )
            with session_local() as db:
                user = db.scalar(select(User).where(User.email == "order-paper-event@example.com"))
                assert user is not None
                connection = BrokerConnection(
                    user_id=user.id,
                    broker_type="paper",
                    environment="sandbox",
                    display_name="Paper 订单回调",
                    status="connected",
                    capabilities={"order_events": True},
                )
                db.add(connection)
                db.commit()
                connection_id = connection.id
            current_secret = "current-order-webhook-secret-at-least-32-characters"
            previous_secret = "previous-order-webhook-secret-at-least-32-characters"
            monkeypatch.setenv(
                "BROKER_CONNECTION_WEBHOOK_SECRETS",
                json.dumps(
                    {connection_id: [current_secret, previous_secret]},
                    separators=(",", ":"),
                ),
            )
            get_settings.cache_clear()
            canceled_event_payload = {
                "event_id": "paper-event-canceled",
                "event_type": "canceled",
                "broker_status": "canceled",
                "cumulative_filled_quantity": "400",
                "last_fill_quantity": "0",
                "commission": "0",
                "tax": "0",
                "currency": "CNY",
                "occurred_at": "2026-07-18T18:01:00+08:00",
            }
            webhook_body = json.dumps(
                canceled_event_payload,
                separators=(",", ":"),
            ).encode()
            webhook_path = (
                f"/api/v1/brokers/webhooks/connections/{connection_id}"
                f"/orders/{order['broker_order_id']}"
            )
            webhook_timestamp = str(int(time.time()))
            signed_payload = (
                webhook_timestamp.encode() + b"." + webhook_path.encode() + b"." + webhook_body
            )
            webhook_signature = hmac.new(
                previous_secret.encode(),
                signed_payload,
                hashlib.sha256,
            ).hexdigest()
            invalid_webhook_response = client.post(
                webhook_path,
                content=webhook_body,
                headers={
                    "Content-Type": "application/json",
                    "X-WealthQuant-Timestamp": webhook_timestamp,
                    "X-WealthQuant-Signature": "sha256=invalid",
                },
            )
            canceled_event_response = client.post(
                webhook_path,
                content=webhook_body,
                headers={
                    "Content-Type": "application/json",
                    "X-WealthQuant-Timestamp": webhook_timestamp,
                    "X-WealthQuant-Signature": f"sha256={webhook_signature}",
                },
            )
            orders_response = client.get(
                "/api/v1/orders",
                headers=auth_headers(tokens),
            )

        assert first_response.status_code == 201
        assert duplicate_response.status_code == 201
        assert duplicate_response.json()["id"] == first_response.json()["id"]
        assert len(list_response.json()) == 1
        assert cancel_response.status_code == 200
        assert cancel_response.json()["status"] == "cancel_pending"
        assert cancel_response.json()["reservation_status"] == "active"
        assert cancel_response.json()["broker_cancel_request_id"]
        assert invalid_webhook_response.status_code == 401
        assert canceled_event_response.status_code == 200
        updated_order = next(item for item in orders_response.json() if item["id"] == order["id"])
        assert updated_order["environment"] == "sandbox"
        assert updated_order["broker_order_id"] == "paper-paper-api-paper-event"
        assert updated_order["broker_status"] == "canceled"
        assert updated_order["status"] == "canceled"
        assert updated_order["filled_quantity"] == "400.0000"
        assert updated_order["remaining_quantity"] == "600.0000"
        assert updated_order["reservation_status"] == "released"
    finally:
        get_settings.cache_clear()


def test_cancel_simulated_order_releases_reservation() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-cancel@example.com")
        portfolio_id, account_id = seed_order_fixture(
            session_local,
            "order-cancel@example.com",
        )
        plan = create_order_plan(client, tokens, portfolio_id)
        risk_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/risk-check",
            headers=auth_headers(tokens),
            json={"trade_date": "2026-05-15"},
        )
        assert risk_response.status_code == 200
        order_response = client.post(
            f"/api/v1/orders/plans/{plan['id']}/approve",
            headers=auth_headers(tokens),
            json={"account_id": account_id, "idempotency_key": "api-idem-cancel"},
        )
        assert order_response.status_code == 201
        order = order_response.json()

        response = client.post(
            f"/api/v1/orders/{order['id']}/cancel",
            headers=auth_headers(tokens),
            json={"reason": "目标价格已变化。"},
        )
        with session_local() as db:
            account = db.get(Account, account_id)
            assert account is not None
            available_cash = account.available_cash

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "canceled"
    assert payload["reservation_status"] == "released"
    assert payload["reserved_cash"] == "0.0000"
    assert payload["reserved_quantity"] == "0.0000"
    assert payload["rejection_reason"] == "目标价格已变化。"
    assert available_cash == Decimal("100000.0000")


def test_get_order_plans_returns_current_user_history() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-plan-list@example.com")
        other_tokens = register_user(client, "order-plan-other@example.com")
        portfolio_id, _account_id = seed_order_fixture(
            session_local,
            "order-plan-list@example.com",
        )
        other_portfolio_id, _other_account_id = seed_order_fixture(
            session_local,
            "order-plan-other@example.com",
        )
        plan = create_order_plan(client, tokens, portfolio_id)
        create_order_plan(client, other_tokens, other_portfolio_id)

        response = client.get("/api/v1/orders/plans", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert [item["id"] for item in payload] == [plan["id"]]
    assert payload[0]["symbol"] == "600000.SS"


def test_get_orders_and_trades_return_current_user_history() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-history@example.com")
        other_tokens = register_user(client, "order-history-other@example.com")
        portfolio_id, account_id = seed_order_fixture(session_local, "order-history@example.com")
        other_portfolio_id, other_account_id = seed_order_fixture(
            session_local,
            "order-history-other@example.com",
        )
        _plan, order, trade = create_filled_order(
            client,
            tokens,
            portfolio_id,
            account_id,
            idempotency_key="api-idem-history",
        )
        create_filled_order(
            client,
            other_tokens,
            other_portfolio_id,
            other_account_id,
            idempotency_key="api-idem-other",
        )

        orders_response = client.get("/api/v1/orders", headers=auth_headers(tokens))
        trades_response = client.get("/api/v1/orders/trades", headers=auth_headers(tokens))

    assert orders_response.status_code == 200
    orders_payload = orders_response.json()
    assert [item["id"] for item in orders_payload] == [order["id"]]
    assert orders_payload[0]["status"] == "filled"

    assert trades_response.status_code == 200
    trades_payload = trades_response.json()
    assert [item["id"] for item in trades_payload] == [trade["id"]]
    assert trades_payload[0]["order_id"] == order["id"]
    assert trades_payload[0]["order_plan_id"] == _plan["id"]
    assert trades_payload[0]["source_type"] == "manual"
    assert trades_payload[0]["source_id"] is None


def test_get_trades_support_exact_trade_id_filter() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "order-trade-id@example.com")
        other_tokens = register_user(client, "order-trade-id-other@example.com")
        portfolio_id, account_id = seed_order_fixture(session_local, "order-trade-id@example.com")
        other_portfolio_id, other_account_id = seed_order_fixture(
            session_local,
            "order-trade-id-other@example.com",
        )
        _plan, order, trade = create_filled_order(
            client,
            tokens,
            portfolio_id,
            account_id,
            idempotency_key="api-idem-trade-id",
        )
        create_filled_order(
            client,
            tokens,
            portfolio_id,
            account_id,
            idempotency_key="api-idem-trade-id-newer",
        )
        create_filled_order(
            client,
            other_tokens,
            other_portfolio_id,
            other_account_id,
            idempotency_key="api-idem-trade-id-other",
        )
        with session_local() as db:
            target_trade = db.scalar(select(Trade).where(Trade.id == trade["id"]))
            assert target_trade is not None
            target_trade.traded_at = target_trade.traded_at.replace(year=2026, month=4, day=15)
            db.commit()

        response = client.get(
            "/api/v1/orders/trades",
            headers=auth_headers(tokens),
            params={"id": trade["id"], "limit": 1},
        )

    assert response.status_code == 200
    payload = response.json()
    assert [item["id"] for item in payload] == [trade["id"]]
    assert payload[0]["order_id"] == order["id"]
