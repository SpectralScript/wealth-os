from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies.data_platform import get_data_platform_unit_of_work_factory
from app.api.v1 import trading as trading_api
from app.core.time import CHINA_TZ
from app.db.base import Base
from app.db.session import get_db
from app.infrastructure.data import (
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)
from app.main import app
from app.models import (
    Account,
    BrokerConnection,
    BrokerSafetySwitch,
    Order,
    OrderPlan,
    Portfolio,
    Position,
    RiskCheckResult,
    RiskRule,
    Signal,
    Strategy,
    StrategyRun,
    StrategyVersion,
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
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    data_platform_session_local = create_data_platform_session_factory(
        engine,
        test_mode=True,
    )

    def data_platform_uow_factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(data_platform_session_local)

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_data_platform_unit_of_work_factory] = (
        lambda: data_platform_uow_factory
    )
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
            "display_name": "交易控制员",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_trading_fixture(session_local: sessionmaker[Session], user_email: str) -> str:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == user_email))
        assert user is not None
        portfolio = Portfolio(
            user=user,
            name="核心交易组合",
            description="用于交易中心聚合测试。",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟现金账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("100000.00"),
            available_cash=Decimal("88000.00"),
        )
        position = Position(
            portfolio=portfolio,
            account=account,
            market="CN",
            symbol="600000.SS",
            quantity=Decimal("1000"),
            available_quantity=Decimal("800"),
            average_cost=Decimal("10.0000"),
            last_price=Decimal("12.0000"),
            market_value=Decimal("12000.00"),
            industry="银行",
        )
        risk_rule = RiskRule(
            portfolio=portfolio,
            rule_code="cash_check",
            name="现金检查",
            severity="critical",
            status="active",
            parameters={},
            effective_from=date(2026, 5, 1),
        )
        risk_result = RiskCheckResult(
            portfolio=portfolio,
            risk_rule=risk_rule,
            check_type="cash_check",
            status="WARN",
            severity="warning",
            subject_type="order_plan",
            subject_id="plan-warn",
            evidence={"available_cash": "88000.00", "required_cash": "12000.00"},
            message="单笔交易接近现金使用阈值。",
        )
        warn_plan = OrderPlan(
            id="plan-warn",
            user=user,
            portfolio=portfolio,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("12.0000"),
            estimated_amount=Decimal("12000.0000"),
            status="risk_checked",
            risk_status="WARN",
            risk_result=risk_result,
        )
        pending_plan = OrderPlan(
            id="plan-pending",
            user=user,
            portfolio=portfolio,
            source_type="strategy_signal",
            source_id="signal-1",
            market="CN",
            symbol="000001.SZ",
            side="buy",
            order_type="limit",
            quantity=Decimal("500"),
            limit_price=Decimal("16.0000"),
            estimated_amount=Decimal("8000.0000"),
            status="draft",
            risk_status="PENDING",
        )
        order = Order(
            user=user,
            portfolio=portfolio,
            account=account,
            order_plan=warn_plan,
            broker_type="simulated",
            client_order_id="simulated-overview-001",
            idempotency_key="overview-001",
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("12.0000"),
            status="submitted",
            submitted_at=datetime(2026, 5, 17, 9, 35, tzinfo=UTC),
        )
        trade = Trade(
            user=user,
            portfolio=portfolio,
            account=account,
            order=order,
            broker_type="simulated",
            execution_id="exec-overview-001",
            market="CN",
            symbol="600000.SS",
            side="buy",
            quantity=Decimal("1000"),
            price=Decimal("12.0000"),
            amount=Decimal("12000.0000"),
            fee=Decimal("5.0000"),
            currency="CNY",
            traded_at=datetime(2026, 5, 17, 9, 36, tzinfo=UTC),
        )
        connection = BrokerConnection(
            user=user,
            broker_type="paper",
            environment="sandbox",
            display_name="Paper Sandbox",
            status="connected",
            capabilities={"place_order": True, "query_positions": True},
            last_synced_at=datetime(2026, 5, 17, 9, 0, tzinfo=UTC),
        )
        safety_switch = BrokerSafetySwitch(
            portfolio=portfolio,
            portfolio_id=portfolio.id,
            scope_type="portfolio",
            scope_id=portfolio.id,
            broker_type="*",
            environment="*",
            switch_code="emergency_stop",
            is_active=True,
            reason="测试组合紧急停止。",
            activated_at=datetime(2026, 5, 17, 9, 1, tzinfo=UTC),
        )
        db.add_all(
            [
                portfolio,
                account,
                position,
                risk_rule,
                risk_result,
                warn_plan,
                pending_plan,
                order,
                trade,
                connection,
                safety_switch,
            ],
        )
        db.commit()
        return portfolio.id


def seed_active_signal_for_position(session_local: sessionmaker[Session]) -> str:
    with session_local() as db:
        strategy = Strategy(
            code="position_signal_strategy",
            name="持仓信号策略",
            description="用于交易总览信号待办测试。",
        )
        version = StrategyVersion(
            strategy=strategy,
            version="v1",
            parameters={"lookback": 20},
            description="测试版本。",
        )
        run = StrategyRun(
            strategy_version=version,
            run_type="daily",
            status="completed",
            universe={"market": "CN"},
            start_date=date(2026, 5, 16),
            end_date=date(2026, 5, 17),
            started_at=datetime(2026, 5, 17, 8, 30, tzinfo=UTC),
            finished_at=datetime(2026, 5, 17, 8, 35, tzinfo=UTC),
            message="created_or_updated_signals=1",
        )
        signal = Signal(
            id="signal-active-overview",
            strategy_version=version,
            strategy_run=run,
            market="CN",
            symbol="600000.SS",
            signal_date=date(2026, 5, 17),
            signal_type="strategy_signal",
            direction="buy",
            confidence=Decimal("0.8200"),
            status="active",
            reason="趋势确认后出现买入信号。",
            expires_at=datetime(2026, 5, 20, 15, 0, tzinfo=UTC),
            details={"source": "test"},
        )
        db.add_all([strategy, version, run, signal])
        db.commit()
        return signal.id


def test_trading_overview_requires_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/trading/overview")

    assert response.status_code in {401, 403}


def test_trading_overview_defaults_to_china_calendar_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        trading_api,
        "now_china",
        lambda: datetime(2026, 7, 19, 0, 30, tzinfo=CHINA_TZ),
    )
    with build_api_client() as (client, _):
        tokens = register_user(client, "trading-china-date@example.com")

        response = client.get(
            "/api/v1/trading/overview",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    assert response.json()["context"]["trade_date"] == "2026-07-19"


def test_trading_overview_returns_trading_center_snapshot() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "trading-overview@example.com")
        portfolio_id = seed_trading_fixture(session_local, "trading-overview@example.com")

        response = client.get(
            f"/api/v1/trading/overview?portfolio_id={portfolio_id}&trade_date=2026-05-17",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["context"]["portfolio_id"] == portfolio_id
    assert payload["context"]["trade_date"] == "2026-05-17"
    assert payload["portfolio_summary"]["available_cash"] == "88000.0000"
    assert payload["summary"]["position_count"] == 1
    assert payload["summary"]["open_order_plan_count"] == 2
    assert payload["summary"]["pending_risk_count"] == 1
    assert payload["summary"]["warn_order_plan_count"] == 1
    assert payload["summary"]["submitted_order_count"] == 1
    assert payload["summary"]["trade_count"] == 1
    assert payload["summary"]["emergency_stop_active"] is True
    assert payload["accounts"][0]["name"] == "模拟现金账户"
    assert payload["positions"][0]["symbol"] == "600000.SS"
    assert [item["symbol"] for item in payload["order_plans"]] == ["000001.SZ", "600000.SS"]
    assert payload["risk_summary"]["WARN"] == 1
    assert payload["broker_status"]["connections"][0]["display_name"] == "Paper Sandbox"
    assert payload["pending_actions"][0]["action_type"] == "emergency_stop"
    assert "交易计划" in payload["pending_actions"][0]["description"]
    assert any("交易计划" in item["title"] for item in payload["timeline"])
    assert any("预检查状态 警告" in item["description"] for item in payload["timeline"])
    assert any("执行订单：已提交" in item["title"] for item in payload["timeline"])
    assert any(item["item_type"] == "trade" for item in payload["timeline"])


def test_trading_overview_projects_details_for_requested_workspace() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "trading-workspace-projection@example.com")
        portfolio_id = seed_trading_fixture(
            session_local,
            "trading-workspace-projection@example.com",
        )

        positions_response = client.get(
            "/api/v1/trading/overview",
            headers=auth_headers(tokens),
            params={
                "portfolio_id": portfolio_id,
                "trade_date": "2026-05-17",
                "workspace": "positions",
            },
        )
        plans_response = client.get(
            "/api/v1/trading/overview",
            headers=auth_headers(tokens),
            params={
                "portfolio_id": portfolio_id,
                "trade_date": "2026-05-17",
                "workspace": "plans",
            },
        )

    assert positions_response.status_code == 200
    positions_payload = positions_response.json()
    assert positions_payload["summary"]["open_order_plan_count"] == 2
    assert positions_payload["positions"][0]["symbol"] == "600000.SS"
    assert positions_payload["portfolio_summary"] is not None
    assert positions_payload["order_plans"] == []
    assert positions_payload["orders"] == []
    assert positions_payload["trades"] == []
    assert positions_payload["timeline"] == []

    assert plans_response.status_code == 200
    plans_payload = plans_response.json()
    assert [item["symbol"] for item in plans_payload["order_plans"]] == [
        "000001.SZ",
        "600000.SS",
    ]
    assert plans_payload["positions"] == []
    assert plans_payload["trades"] == []
    assert plans_payload["timeline"] == []


def test_trading_overview_includes_active_signal_pending_action_for_related_position() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "trading-signal-action@example.com")
        portfolio_id = seed_trading_fixture(session_local, "trading-signal-action@example.com")
        signal_id = seed_active_signal_for_position(session_local)

        response = client.get(
            f"/api/v1/trading/overview?portfolio_id={portfolio_id}&trade_date=2026-05-17",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    signal_actions = [
        item
        for item in payload["pending_actions"]
        if item["action_type"] == "signal_confirmation_required"
    ]
    expected_description = (
        "策略信号 buy 置信度 0.8200，"
        "需要确认数据口径、标的画像和交易前约束后再生成或调整交易计划。"
    )
    assert signal_actions == [
        {
            "action_type": "signal_confirmation_required",
            "severity": "warning",
            "title": "600000.SS 有活跃研究信号待确认",
            "description": expected_description,
            "subject_type": "strategy_signal",
            "subject_id": signal_id,
        }
    ]
