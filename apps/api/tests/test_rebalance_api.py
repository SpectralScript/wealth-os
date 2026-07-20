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
    DailyBarRecord,
    DataProviderRecord,
    Exchange,
    Instrument,
    InvestmentPolicy,
    Market,
    MarketCalendar,
    OrderPlan,
    Portfolio,
    Position,
    RiskBudget,
    Strategy,
    StrategyVersion,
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
            "display_name": "再平衡投资者",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_api_fixture(
    session_local: sessionmaker[Session],
    *,
    user_email: str,
) -> tuple[str, str]:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == user_email))
        assert user is not None
        portfolio = Portfolio(
            user=user,
            name="API 再平衡组合",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟现金账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("50000"),
            available_cash=Decimal("50000"),
        )
        market = Market(code="CN", name="A 股", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        first = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SS",
            name="浦发银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        second = Instrument(
            market=market,
            exchange=exchange,
            symbol="600001.SS",
            name="目标证券",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        provider = DataProviderRecord(
            code="rebalance-api-provider",
            name="测试数据源",
            provider_type="file",
            config={},
            is_active=True,
        )
        db.add_all(
            [
                portfolio,
                account,
                market,
                exchange,
                first,
                second,
                provider,
                Position(
                    portfolio=portfolio,
                    account=account,
                    instrument=first,
                    market="CN",
                    symbol=first.symbol,
                    quantity=Decimal("500"),
                    available_quantity=Decimal("500"),
                    average_cost=Decimal("80"),
                    last_price=Decimal("100"),
                    market_value=Decimal("50000"),
                ),
                MarketCalendar(
                    market=market,
                    trade_date=date(2026, 7, 18),
                    is_open=True,
                ),
                DailyBarRecord(
                    provider=provider,
                    instrument=first,
                    market="CN",
                    symbol=first.symbol,
                    trade_date=date(2026, 7, 18),
                    open=Decimal("100"),
                    high=Decimal("100"),
                    low=Decimal("100"),
                    close=Decimal("100"),
                    volume=10000,
                    amount=Decimal("1000000"),
                ),
                DailyBarRecord(
                    provider=provider,
                    instrument=second,
                    market="CN",
                    symbol=second.symbol,
                    trade_date=date(2026, 7, 18),
                    open=Decimal("50"),
                    high=Decimal("50"),
                    low=Decimal("50"),
                    close=Decimal("50"),
                    volume=10000,
                    amount=Decimal("500000"),
                ),
            ]
        )
        db.flush()
        db.add(
            InvestmentPolicy(
                user_id=user.id,
                portfolio_id=portfolio.id,
                name="API 测试宽松政策",
                version=1,
                status="active",
                effective_from=date(2026, 7, 18),
                allowed_markets=["CN"],
                min_cash_weight=Decimal("0"),
                max_cash_weight=Decimal("1"),
                max_position_weight=Decimal("0.80"),
                max_turnover=Decimal("1"),
                min_trade_weight=Decimal("0"),
            )
        )
        db.add(
            RiskBudget(
                user_id=user.id,
                portfolio_id=portfolio.id,
                name="API 测试宽松风险预算",
                version=1,
                status="active",
                effective_from=date(2026, 7, 18),
                max_portfolio_stress_loss=Decimal("1"),
                max_position_stress_contribution=Decimal("1"),
                market_shocks=[{"market": "CN", "shock": "-0.20"}],
            )
        )
        db.commit()
        return portfolio.id, account.id


def seed_api_strategy_versions(
    session_local: sessionmaker[Session],
) -> tuple[str, str]:
    with session_local() as db:
        value = Strategy(code="api_value", name="API 价值", is_active=True)
        momentum = Strategy(code="api_momentum", name="API 动量", is_active=True)
        value_version = StrategyVersion(
            strategy=value,
            version="v1",
            parameters={},
            is_active=True,
        )
        momentum_version = StrategyVersion(
            strategy=momentum,
            version="v1",
            parameters={},
            is_active=True,
        )
        db.add_all([value, momentum, value_version, momentum_version])
        db.commit()
        return value_version.id, momentum_version.id


def test_rebalance_api_composes_multi_strategy_target() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "multi-strategy-api@example.com")
        portfolio_id, _account_id = seed_api_fixture(
            session_local,
            user_email="multi-strategy-api@example.com",
        )
        value_version_id, momentum_version_id = seed_api_strategy_versions(
            session_local
        )

        response = client.post(
            "/api/v1/rebalance/targets/compose",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "name": "API 多策略目标",
                "as_of": "2026-07-18",
                "cash_target_weight": "0.10",
                "rationale": "按资金袖套组合。",
                "sleeves": [
                    {
                        "strategy_version_id": value_version_id,
                        "allocation_weight": "0.50",
                        "positions": [
                            {
                                "market": "CN",
                                "symbol": "600000.SS",
                                "instrument_weight": "1",
                            }
                        ],
                    },
                    {
                        "strategy_version_id": momentum_version_id,
                        "allocation_weight": "0.40",
                        "positions": [
                            {
                                "market": "CN",
                                "symbol": "600001.SS",
                                "instrument_weight": "1",
                            }
                        ],
                    },
                ],
            },
        )

        assert response.status_code == 201
        target = response.json()
        assert target["source_type"] == "multi_strategy"
        assert len(target["strategy_contributions"]) == 2
        assert {
            item["strategy_code"] for item in target["strategy_contributions"]
        } == {"api_value", "api_momentum"}


def test_rebalance_api_batch_approval_is_atomic() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "batch-approve-api@example.com")
        portfolio_id, account_id = seed_api_fixture(
            session_local,
            user_email="batch-approve-api@example.com",
        )
        proposals: list[dict] = []
        for target_name in ("批量目标 A", "批量目标 B"):
            target_response = client.post(
                "/api/v1/rebalance/targets",
                headers=auth_headers(tokens),
                json={
                    "portfolio_id": portfolio_id,
                    "name": target_name,
                    "as_of": "2026-07-18",
                    "cash_target_weight": "0.50",
                    "positions": [
                        {
                            "market": "CN",
                            "symbol": "600000.SS",
                            "target_weight": "0.50",
                        }
                    ],
                },
            )
            assert target_response.status_code == 201
            target = target_response.json()
            proposal_response = client.post(
                f"/api/v1/rebalance/targets/{target['id']}/proposals",
                headers=auth_headers(tokens),
                json={
                    "account_id": account_id,
                    "min_trade_weight": "0.01",
                    "expires_in_days": 7,
                },
            )
            assert proposal_response.status_code == 201
            proposals.append(proposal_response.json())

        failed = client.post(
            "/api/v1/rebalance/proposals/batch-approve",
            headers=auth_headers(tokens),
            json={
                "items": [
                    {
                        "proposal_id": proposals[0]["id"],
                        "expected_review_version": 0,
                    },
                    {
                        "proposal_id": proposals[1]["id"],
                        "expected_review_version": 99,
                    },
                ]
            },
        )
        assert failed.status_code == 400
        after_failure = client.get(
            f"/api/v1/rebalance/proposals?portfolio_id={portfolio_id}",
            headers=auth_headers(tokens),
        )
        statuses = {
            item["id"]: (item["status"], item["review_version"])
            for item in after_failure.json()
        }
        assert statuses[proposals[0]["id"]] == ("calculated", 0)
        assert statuses[proposals[1]["id"]] == ("calculated", 0)

        succeeded = client.post(
            "/api/v1/rebalance/proposals/batch-approve",
            headers=auth_headers(tokens),
            json={
                "items": [
                    {
                        "proposal_id": proposal["id"],
                        "expected_review_version": 0,
                        "note": f"批准 {index + 1}",
                    }
                    for index, proposal in enumerate(proposals)
                ]
            },
        )

        assert succeeded.status_code == 200
        assert {item["status"] for item in succeeded.json()} == {"approved"}
        assert {item["review_version"] for item in succeeded.json()} == {1}


def test_rebalance_api_runs_target_to_order_plan_workflow() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "rebalance-api@example.com")
        portfolio_id, account_id = seed_api_fixture(
            session_local,
            user_email="rebalance-api@example.com",
        )
        target_response = client.post(
            "/api/v1/rebalance/targets",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "name": "季度核心目标",
                "as_of": "2026-07-18",
                "cash_target_weight": "0.10",
                "rationale": "降低集中度。",
                "positions": [
                    {
                        "market": "CN",
                        "symbol": "600000.SS",
                        "target_weight": "0.40",
                    },
                    {
                        "market": "CN",
                        "symbol": "600001.SS",
                        "target_weight": "0.50",
                    },
                ],
            },
        )
        assert target_response.status_code == 201
        target = target_response.json()
        assert len({item["instrument_id"] for item in target["positions"]}) == 2

        calculate_response = client.post(
            f"/api/v1/rebalance/targets/{target['id']}/proposals",
            headers=auth_headers(tokens),
            json={
                "account_id": account_id,
                "min_trade_weight": "0.01",
                "expires_in_days": 7,
            },
        )
        assert calculate_response.status_code == 201
        proposal = calculate_response.json()
        assert proposal["status"] == "calculated"
        assert proposal["gross_buy_amount"] == "50000.0000"
        assert proposal["gross_sell_amount"] == "10000.0000"
        buy_leg = next(leg for leg in proposal["legs"] if leg["side"] == "buy")
        assert Decimal(buy_leg["recommended_quantity"]) == Decimal("1000")

        adjust_response = client.post(
            f"/api/v1/rebalance/proposals/{proposal['id']}/adjust",
            headers=auth_headers(tokens),
            json={
                "expected_review_version": 0,
                "reason": "分批建仓，先执行八成。",
                "legs": [
                    {
                        "leg_id": buy_leg["id"],
                        "suggested_quantity": "800",
                    }
                ],
            },
        )
        assert adjust_response.status_code == 200
        adjusted = adjust_response.json()
        assert adjusted["status"] == "review"
        assert adjusted["review_version"] == 1
        assert adjusted["gross_buy_amount"] == "40000.0000"
        assert adjusted["adjustments"][0]["reason"] == "分批建仓，先执行八成。"

        approve_response = client.post(
            f"/api/v1/rebalance/proposals/{proposal['id']}/approve",
            headers=auth_headers(tokens),
            json={"expected_review_version": 1, "note": "确认按调整后数量执行。"},
        )
        assert approve_response.status_code == 200
        assert approve_response.json()["status"] == "approved"

        convert_response = client.post(
            f"/api/v1/rebalance/proposals/{proposal['id']}/convert",
            headers=auth_headers(tokens),
        )
        assert convert_response.status_code == 200
        converted = convert_response.json()
        assert converted["status"] == "converted"
        assert all(
            leg["order_plan_id"]
            for leg in converted["legs"]
            if leg["status"] == "converted"
        )

        with session_local() as db:
            plans = list(
                db.scalars(
                    select(OrderPlan).where(
                        OrderPlan.source_type == "rebalance_proposal",
                        OrderPlan.source_id == proposal["id"],
                    )
                )
            )
            assert len(plans) == 2
            assert all(plan.instrument_id for plan in plans)
            assert {plan.quantity for plan in plans} == {
                Decimal("100"),
                Decimal("800"),
            }


def test_rebalance_api_isolates_user_records() -> None:
    with build_api_client() as (client, session_local):
        owner = register_user(client, "rebalance-owner@example.com")
        viewer = register_user(client, "rebalance-viewer@example.com")
        portfolio_id, _account_id = seed_api_fixture(
            session_local,
            user_email="rebalance-owner@example.com",
        )
        created = client.post(
            "/api/v1/rebalance/targets",
            headers=auth_headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "name": "私有目标",
                "as_of": "2026-07-18",
                "cash_target_weight": "0.50",
                "positions": [
                    {
                        "market": "CN",
                        "symbol": "600000.SS",
                        "target_weight": "0.50",
                    }
                ],
            },
        )
        assert created.status_code == 201

        response = client.get(
            "/api/v1/rebalance/targets",
            headers=auth_headers(viewer),
        )

    assert response.status_code == 200
    assert response.json() == []


def test_rebalance_api_rejects_proposal_with_reason() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "rebalance-reject@example.com")
        portfolio_id, account_id = seed_api_fixture(
            session_local,
            user_email="rebalance-reject@example.com",
        )
        target_response = client.post(
            "/api/v1/rebalance/targets",
            headers=auth_headers(tokens),
            json={
                "portfolio_id": portfolio_id,
                "name": "待拒绝目标",
                "as_of": "2026-07-18",
                "cash_target_weight": "0.50",
                "positions": [
                    {
                        "market": "CN",
                        "symbol": "600000.SS",
                        "target_weight": "0.50",
                    }
                ],
            },
        )
        target = target_response.json()
        proposal_response = client.post(
            f"/api/v1/rebalance/targets/{target['id']}/proposals",
            headers=auth_headers(tokens),
            json={
                "account_id": account_id,
                "min_trade_weight": "0.01",
                "expires_in_days": 7,
            },
        )
        proposal = proposal_response.json()

        response = client.post(
            f"/api/v1/rebalance/proposals/{proposal['id']}/reject",
            headers=auth_headers(tokens),
            json={
                "expected_review_version": 0,
                "reason": "目标变化不足以覆盖交易成本。",
            },
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "rejected"
        assert payload["review_version"] == 1
        assert payload["rejection_reason"] == "目标变化不足以覆盖交易成本。"
