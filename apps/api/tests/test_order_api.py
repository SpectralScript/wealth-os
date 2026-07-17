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
from app.models import (
    Account,
    BrokerSafetySwitch,
    DataQualityIssue,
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
    return response.json()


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
    assert payload["quantity"] == "1000.0000"
    assert payload["amount"] == "10500.0000"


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
