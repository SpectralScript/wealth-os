from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Account, Order, OrderPlan, Portfolio, Trade, User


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


def test_reviews_require_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.post("/api/v1/reviews/daily", json={})

    assert response.status_code in {401, 403}


def register_user(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "复盘用户",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_portfolio(session_local: sessionmaker[Session], user_email: str) -> str:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == user_email))
        assert user is not None
        portfolio = Portfolio(
            user=user,
            name="复盘 API 组合",
            base_currency="CNY",
            status="active",
        )
        db.add(portfolio)
        db.commit()
        return portfolio.id


def seed_trade(session_local: sessionmaker[Session], user_email: str) -> tuple[str, str]:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == user_email))
        assert user is not None
        portfolio = Portfolio(
            user=user,
            name="复盘成交组合",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟现金账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("100000.00"),
            available_cash=Decimal("100000.00"),
        )
        plan = OrderPlan(
            user=user,
            portfolio=portfolio,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
            estimated_amount=Decimal("10500.0000"),
            status="approved",
            risk_status="PASS",
        )
        order = Order(
            user=user,
            portfolio=portfolio,
            account=account,
            order_plan=plan,
            broker_type="simulated",
            client_order_id=f"review-api-{user_email}",
            idempotency_key=f"review-api-{user_email}",
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
            status="filled",
        )
        trade = Trade(
            user=user,
            portfolio=portfolio,
            account=account,
            order=order,
            broker_type="simulated",
            execution_id=f"review-api-exec-{user_email}",
            market="CN",
            symbol="600000.SS",
            side="buy",
            quantity=Decimal("1000"),
            price=Decimal("10.5000"),
            amount=Decimal("10500.0000"),
            fee=Decimal("5.0000"),
            currency="CNY",
            traded_at=datetime(2026, 5, 17, 9, 32, tzinfo=UTC),
        )
        db.add(trade)
        db.commit()
        return portfolio.id, trade.id


def test_daily_review_can_be_created_updated_and_listed_for_current_user() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "daily-review-api@example.com")
        other_tokens = register_user(client, "daily-review-api-other@example.com")
        portfolio_id = seed_portfolio(session_local, "daily-review-api@example.com")
        other_portfolio_id = seed_portfolio(session_local, "daily-review-api-other@example.com")

        create_response = client.post(
            "/api/v1/reviews/daily",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "review_date": "2026-05-16",
                "market_summary": "按计划控制仓位。",
            },
        )
        update_response = client.post(
            "/api/v1/reviews/daily",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "review_date": "2026-05-16",
                "market_summary": "更新后的每日复盘。",
                "discipline_score": 5,
                "mood_score": 4,
                "key_decisions": ["暂停追高"],
                "action_items": ["复查订单费用"],
            },
        )
        next_day_response = client.post(
            "/api/v1/reviews/daily",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "review_date": "2026-05-17",
                "market_summary": "第二天复盘。",
            },
        )
        other_response = client.post(
            "/api/v1/reviews/daily",
            headers=auth_headers(other_tokens),
            json={
                "portfolio_id": other_portfolio_id,
                "review_date": "2026-05-18",
                "market_summary": "其他用户复盘。",
            },
        )
        list_response = client.get(
            f"/api/v1/reviews/daily?portfolio_id={portfolio_id}",
            headers=auth_headers(tokens),
        )

    assert create_response.status_code == 201
    assert update_response.status_code == 201
    assert next_day_response.status_code == 201
    assert other_response.status_code == 201
    created_payload = create_response.json()
    updated_payload = update_response.json()
    assert created_payload["id"] == updated_payload["id"]
    assert updated_payload["market_summary"] == "更新后的每日复盘。"
    assert updated_payload["discipline_score"] == 5
    assert updated_payload["key_decisions"] == ["暂停追高"]
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert [item["id"] for item in list_payload] == [
        next_day_response.json()["id"],
        updated_payload["id"],
    ]


def test_trade_review_can_be_created_updated_and_queried_by_trade() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "trade-review-api@example.com")
        _portfolio_id, trade_id = seed_trade(session_local, "trade-review-api@example.com")

        create_response = client.post(
            "/api/v1/reviews/trades",
            headers=auth_headers(tokens),
            json={
                "trade_id": trade_id,
                "review_date": "2026-05-17",
                "thesis": "策略信号转订单。",
                "execution_notes": "按计划成交。",
                "outcome": "followed_plan",
                "lessons": ["继续执行风控"],
            },
        )
        update_response = client.post(
            "/api/v1/reviews/trades",
            headers=auth_headers(tokens),
            json={
                "trade_id": trade_id,
                "review_date": "2026-05-18",
                "thesis": "更新后的交易复盘。",
                "execution_notes": "复核费用。",
                "outcome": "minor_error",
                "lessons": ["提前准备订单"],
            },
        )
        list_response = client.get(
            f"/api/v1/reviews/trades?trade_id={trade_id}",
            headers=auth_headers(tokens),
        )

    assert create_response.status_code == 201
    assert update_response.status_code == 201
    created_payload = create_response.json()
    updated_payload = update_response.json()
    assert created_payload["id"] == updated_payload["id"]
    assert updated_payload["outcome"] == "minor_error"
    assert updated_payload["lessons"] == ["提前准备订单"]
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert [item["id"] for item in list_payload] == [updated_payload["id"]]


def test_performance_api_filters_by_portfolio_and_date_range() -> None:
    from app.services.reviews import record_daily_performance

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "performance-api@example.com")
        other_tokens = register_user(client, "performance-api-other@example.com")
        portfolio_id = seed_portfolio(session_local, "performance-api@example.com")
        other_portfolio_id = seed_portfolio(session_local, "performance-api-other@example.com")
        with session_local() as db:
            record_daily_performance(
                db,
                portfolio_id=portfolio_id,
                performance_date=date(2026, 5, 16),
                attribution_type="total",
                beginning_equity=Decimal("100000.0000"),
                ending_equity=Decimal("101000.0000"),
                cash_flow=Decimal("0.0000"),
                realized_pnl=Decimal("800.0000"),
                unrealized_pnl=Decimal("200.0000"),
                fee=Decimal("5.0000"),
                attribution={"trading": "1000.0000"},
            )
            expected = record_daily_performance(
                db,
                portfolio_id=portfolio_id,
                performance_date=date(2026, 5, 17),
                attribution_type="total",
                beginning_equity=Decimal("101000.0000"),
                ending_equity=Decimal("102010.0000"),
                cash_flow=Decimal("0.0000"),
                realized_pnl=Decimal("600.0000"),
                unrealized_pnl=Decimal("410.0000"),
                fee=Decimal("6.0000"),
                attribution={"trading": "1010.0000"},
            )
            record_daily_performance(
                db,
                portfolio_id=other_portfolio_id,
                performance_date=date(2026, 5, 17),
                attribution_type="total",
                beginning_equity=Decimal("100000.0000"),
                ending_equity=Decimal("99000.0000"),
                cash_flow=Decimal("0.0000"),
                realized_pnl=Decimal("-1000.0000"),
                unrealized_pnl=Decimal("0.0000"),
                fee=Decimal("5.0000"),
                attribution={},
            )
            db.commit()

        response = client.get(
            "/api/v1/reviews/performance"
            f"?portfolio_id={portfolio_id}&start=2026-05-17&end=2026-05-17",
            headers=auth_headers(tokens),
        )
        other_response = client.get(
            "/api/v1/reviews/performance"
            f"?portfolio_id={portfolio_id}&start=2026-05-17&end=2026-05-17",
            headers=auth_headers(other_tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert [item["id"] for item in payload] == [expected.id]
    assert payload[0]["return_rate"] == "0.01000000"
    assert payload[0]["attribution"] == {"trading": "1010.0000"}
    assert other_response.status_code == 404


def test_ledger_snapshot_api_captures_idempotently_and_lists_generations() -> None:
    snapshot_date = now_china().date()
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "ledger-snapshot-api@example.com")
        portfolio_id = seed_portfolio(session_local, "ledger-snapshot-api@example.com")
        with session_local() as db:
            account = Account(
                portfolio_id=portfolio_id,
                name="模拟账户",
                account_type="simulated",
                currency="CNY",
                cash_balance=Decimal("100000"),
                available_cash=Decimal("100000"),
            )
            db.add(account)
            db.commit()

        first_response = client.post(
            "/api/v1/reviews/performance/ledger-snapshots/capture",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "snapshot_date": snapshot_date.isoformat(),
            },
        )
        repeated_response = client.post(
            "/api/v1/reviews/performance/ledger-snapshots/capture",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "snapshot_date": snapshot_date.isoformat(),
            },
        )
        list_response = client.get(
            "/api/v1/reviews/performance/ledger-snapshots"
            f"?portfolio_id={portfolio_id}",
            headers=auth_headers(tokens),
        )

    assert first_response.status_code == 200
    assert repeated_response.status_code == 200
    first_payload = first_response.json()
    assert repeated_response.json()["id"] == first_payload["id"]
    assert first_payload["generation"] == 1
    assert first_payload["account_count"] == 1
    assert first_payload["position_count"] == 0
    assert first_payload["lot_count"] == 0
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [first_payload["id"]]


def test_performance_analytics_api_returns_cash_flow_adjusted_series() -> None:
    from app.services.reviews import record_daily_performance

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "performance-analytics-api@example.com")
        other_tokens = register_user(client, "performance-analytics-api-other@example.com")
        portfolio_id = seed_portfolio(session_local, "performance-analytics-api@example.com")
        with session_local() as db:
            first = record_daily_performance(
                db,
                portfolio_id=portfolio_id,
                performance_date=date(2026, 5, 16),
                attribution_type="total",
                beginning_equity=Decimal("100000"),
                ending_equity=Decimal("102000"),
                cash_flow=Decimal("0"),
                realized_pnl=Decimal("0"),
                unrealized_pnl=Decimal("2000"),
                fee=Decimal("0"),
                attribution={},
            )
            second = record_daily_performance(
                db,
                portfolio_id=portfolio_id,
                performance_date=date(2026, 5, 17),
                attribution_type="total",
                beginning_equity=Decimal("102000"),
                ending_equity=Decimal("100980"),
                cash_flow=Decimal("0"),
                realized_pnl=Decimal("0"),
                unrealized_pnl=Decimal("-1020"),
                fee=Decimal("0"),
                attribution={},
            )
            for item in (first, second):
                item.status = "ready"
                item.model_version = "close-to-close-lot-ledger-v2"
            db.commit()

        response = client.get(
            "/api/v1/reviews/performance/analytics"
            f"?portfolio_id={portfolio_id}&start=2026-05-01&end=2026-05-31",
            headers=auth_headers(tokens),
        )
        other_response = client.get(
            "/api/v1/reviews/performance/analytics"
            f"?portfolio_id={portfolio_id}&start=2026-05-01&end=2026-05-31",
            headers=auth_headers(other_tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "partial"
    assert payload["observation_count"] == 2
    assert payload["twr_return"] == "0.00980000"
    assert payload["maximum_drawdown"] == "0.01000000"
    assert payload["benchmark_return"] is None
    assert len(payload["points"]) == 2
    assert other_response.status_code == 404


def test_mistake_review_can_be_created_from_trade_review() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "mistake-review-api@example.com")
        portfolio_id, trade_id = seed_trade(session_local, "mistake-review-api@example.com")
        trade_review_response = client.post(
            "/api/v1/reviews/trades",
            headers=auth_headers(tokens),
            json={
                "trade_id": trade_id,
                "review_date": "2026-05-17",
                "thesis": "策略信号转订单。",
                "execution_notes": "成交确认偏慢。",
                "outcome": "minor_error",
                "lessons": ["提前准备订单"],
            },
        )
        trade_review = trade_review_response.json()

        response = client.post(
            "/api/v1/reviews/mistakes",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "trade_review_id": trade_review["id"],
                "mistake_type": "execution_delay",
                "severity": "medium",
                "description": "确认耗时过长。",
                "root_cause": "盘前准备不足。",
                "prevention": "提前生成候选订单。",
                "occurred_on": "2026-05-17",
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["portfolio_id"] == portfolio_id
    assert payload["trade_review_id"] == trade_review["id"]
    assert payload["mistake_type"] == "execution_delay"


def test_monthly_review_api_generates_report_summary() -> None:
    from app.services.reviews import create_mistake_review, record_daily_performance

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "monthly-review-api@example.com")
        portfolio_id = seed_portfolio(session_local, "monthly-review-api@example.com")
        with session_local() as db:
            user = db.scalar(select(User).where(User.email == "monthly-review-api@example.com"))
            assert user is not None
            record_daily_performance(
                db,
                portfolio_id=portfolio_id,
                performance_date=date(2026, 5, 17),
                attribution_type="total",
                beginning_equity=Decimal("100000.0000"),
                ending_equity=Decimal("101000.0000"),
                cash_flow=Decimal("0.0000"),
                realized_pnl=Decimal("700.0000"),
                unrealized_pnl=Decimal("300.0000"),
                fee=Decimal("5.0000"),
                attribution={},
            )
            create_mistake_review(
                db,
                user_id=user.id,
                portfolio_id=portfolio_id,
                trade_review_id=None,
                mistake_type="discipline",
                severity="medium",
                description="追高。",
                root_cause="情绪化。",
                prevention="设置冷静期。",
                occurred_on=date(2026, 5, 17),
            )
            db.commit()

        response = client.post(
            "/api/v1/reviews/monthly",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "year": 2026,
                "month": 5,
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["portfolio_id"] == portfolio_id
    assert payload["year"] == 2026
    assert payload["month"] == 5
    assert payload["performance_summary"]["trading_days"] == 1
    assert payload["attribution_summary"]["total_pnl"] == "1000.0000"
    assert payload["mistake_summary"] == {"discipline": 1}


def test_review_overview_api_returns_reviewhub_snapshot() -> None:
    from app.services.reviews import create_or_update_daily_review, record_daily_performance

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "review-overview-api@example.com")
        portfolio_id = seed_portfolio(session_local, "review-overview-api@example.com")
        with session_local() as db:
            user = db.scalar(select(User).where(User.email == "review-overview-api@example.com"))
            assert user is not None
            create_or_update_daily_review(
                db,
                user_id=user.id,
                portfolio_id=portfolio_id,
                review_date=date(2026, 5, 17),
                market_summary="完成每日复盘。",
                action_items=["复查费用"],
            )
            record_daily_performance(
                db,
                portfolio_id=portfolio_id,
                performance_date=date(2026, 5, 17),
                attribution_type="total",
                beginning_equity=Decimal("100000.0000"),
                ending_equity=Decimal("102000.0000"),
                cash_flow=Decimal("0.0000"),
                realized_pnl=Decimal("1200.0000"),
                unrealized_pnl=Decimal("800.0000"),
                fee=Decimal("6.0000"),
                attribution={"trading": "2000.0000"},
            )
            db.commit()

        response = client.get(
            "/api/v1/reviews/overview"
            f"?portfolio_id={portfolio_id}&start=2026-05-01&end=2026-05-31",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["portfolio_id"] == portfolio_id
    assert payload["daily_review_count"] == 1
    assert payload["latest_performance_date"] == "2026-05-17"
    assert payload["total_return_rate"] == "0.02000000"
    assert payload["open_action_item_count"] == 1


def test_review_overview_counts_trades_in_period() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "review-overview-trades-api@example.com")
        portfolio_id, _trade_id = seed_trade(
            session_local,
            "review-overview-trades-api@example.com",
        )

        response = client.get(
            "/api/v1/reviews/overview"
            f"?portfolio_id={portfolio_id}&start=2026-05-01&end=2026-05-31",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["trade_count"] == 1
    assert payload["trade_review_count"] == 0


def test_review_workspace_overview_returns_scope_then_bounded_workspace_data() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "review-workspace-api@example.com")
        portfolio_id = seed_portfolio(session_local, "review-workspace-api@example.com")
        headers = auth_headers(tokens)
        query = (
            "workspace=journal&start=2026-05-01&end=2026-05-31&"
            "analytics_start=2025-06-01&analytics_end=2026-05-31"
        )
        scope_response = client.get(
            f"/api/v1/reviews/workspace-overview?{query}",
            headers=headers,
        )
        workspace_response = client.get(
            f"/api/v1/reviews/workspace-overview?{query}&portfolio_id={portfolio_id}",
            headers=headers,
        )

    assert scope_response.status_code == 200
    scope = scope_response.json()
    assert scope["projection_version"] == "v1"
    assert scope["workspace"] == "journal"
    assert scope["selected_portfolio_id"] == portfolio_id
    assert len(scope["portfolios"]) == 1
    assert scope["daily_reviews"] == []
    assert scope["cache_key"].startswith("review-workspace:v1:")

    assert workspace_response.status_code == 200
    workspace = workspace_response.json()
    assert workspace["selected_portfolio_id"] == portfolio_id
    assert workspace["overview"] is None
    assert workspace["trades"] == []
    assert workspace["performance_items"] == []
    assert workspace["performance_analytics"] is None


def test_monthly_reviews_can_be_listed_after_generation() -> None:
    from app.services.reviews import record_daily_performance

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "monthly-list-api@example.com")
        portfolio_id = seed_portfolio(session_local, "monthly-list-api@example.com")
        with session_local() as db:
            record_daily_performance(
                db,
                portfolio_id=portfolio_id,
                performance_date=date(2026, 5, 17),
                attribution_type="total",
                beginning_equity=Decimal("100000.0000"),
                ending_equity=Decimal("101000.0000"),
                cash_flow=Decimal("0.0000"),
                realized_pnl=Decimal("700.0000"),
                unrealized_pnl=Decimal("300.0000"),
                fee=Decimal("5.0000"),
                attribution={},
            )
            db.commit()
        generated_response = client.post(
            "/api/v1/reviews/monthly",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "year": 2026,
                "month": 5,
            },
        )
        list_response = client.get(
            f"/api/v1/reviews/monthly?portfolio_id={portfolio_id}",
            headers=auth_headers(tokens),
        )

    assert generated_response.status_code == 201
    assert list_response.status_code == 200
    payload = list_response.json()
    assert [item["id"] for item in payload] == [generated_response.json()["id"]]
