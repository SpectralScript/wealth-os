from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.db.base import Base
from app.models import (
    Account,
    DataQualityIssue,
    Exchange,
    Instrument,
    Market,
    Order,
    OrderPlan,
    Portfolio,
    Position,
    User,
)
from app.schemas.corporate_action import CorporateActionSymbolChangeCreate
from app.services.corporate_action_lineage import freeze_corporate_action_state
from app.services.instrument_lifecycle import (
    process_due_instrument_lifecycle_events,
    register_symbol_change,
)


def build_fixture(
    db: Session,
    *,
    plan_status: str,
    with_order: bool,
) -> tuple[User, Portfolio, Account, Instrument, Position, OrderPlan, Order | None]:
    user = User(
        email=f"lifecycle-{plan_status}-{with_order}@example.com",
        display_name="证券身份事件测试用户",
        password_hash="fixture",
        is_active=True,
    )
    market = Market(
        code="CN_A",
        name="A 股",
        currency="CNY",
        timezone="Asia/Shanghai",
    )
    exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
    instrument = Instrument(
        market=market,
        exchange=exchange,
        symbol="600000.SH",
        name="测试银行",
        instrument_type="stock",
        lot_size=100,
        tick_size="0.01",
        listing_status="listed",
        listed_on=date(1999, 11, 10),
    )
    portfolio = Portfolio(
        user=user,
        name="证券身份事件组合",
        base_currency="CNY",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name="模拟账户",
        account_type="simulated",
        currency="CNY",
        cash_balance=Decimal("100000"),
        available_cash=Decimal("90000"),
    )
    position = Position(
        portfolio=portfolio,
        account=account,
        instrument=instrument,
        market="CN_A",
        symbol="600000.SH",
        quantity=Decimal("1000"),
        available_quantity=Decimal("1000"),
        average_cost=Decimal("10"),
        last_price=Decimal("11"),
        market_value=Decimal("11000"),
    )
    plan = OrderPlan(
        user=user,
        portfolio=portfolio,
        planned_account_id=account.id,
        source_type="manual",
        instrument=instrument,
        market="CN_A",
        symbol="600000.SH",
        side="sell",
        order_type="limit",
        quantity=Decimal("100"),
        limit_price=Decimal("11"),
        estimated_amount=Decimal("1100"),
        status=plan_status,
        risk_status="PASS",
    )
    db.add_all([user, market, exchange, instrument, portfolio, account, position, plan])
    db.flush()
    order = None
    if with_order:
        order = Order(
            user=user,
            portfolio=portfolio,
            account=account,
            order_plan=plan,
            broker_type="simulated",
            environment="sandbox",
            client_order_id="symbol-change-active-order",
            idempotency_key="symbol-change-active-order",
            instrument=instrument,
            market="CN_A",
            symbol="600000.SH",
            side="sell",
            order_type="limit",
            quantity=Decimal("100"),
            remaining_quantity=Decimal("100"),
            limit_price=Decimal("11"),
            status="submitted",
        )
        db.add(order)
        db.flush()
    return user, portfolio, account, instrument, position, plan, order


def symbol_change_payload(document_id: str) -> CorporateActionSymbolChangeCreate:
    return CorporateActionSymbolChangeCreate(
        market="CN_A",
        current_symbol="600000.SH",
        new_symbol="600001.SH",
        effective_date=now_china().date(),
        source_authority="上海证券交易所",
        source_document_id=document_id,
        source_reference=f"https://www.sse.com.cn/disclosure/{document_id}",
        source_published_at=now_china(),
        confirm_authoritative_terms=True,
    )


def test_symbol_change_updates_current_identity_and_invalidates_unsubmitted_plan() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user, _portfolio, _account, instrument, position, plan, _order = (
            build_fixture(db, plan_status="approved", with_order=False)
        )
        application = register_symbol_change(
            db,
            user_id=user.id,
            payload=symbol_change_payload("SSE-SYMBOL-SAFE"),
        )

        rows = process_due_instrument_lifecycle_events(
            db,
            as_of=now_china().date(),
            actor_user_id=user.id,
        )

        assert [row.id for row in rows] == [application.id]
        assert application.status == "applied"
        assert instrument.symbol == "600001.SH"
        assert position.symbol == "600001.SH"
        assert plan.status == "rejected"
        assert plan.risk_status == "BLOCK"
        assert "行情与风控证据已失效" in (plan.warn_reason or "")
        assert application.evidence["updated_position_ids"] == [position.id]
        assert application.evidence["rejected_order_plan_ids"] == [plan.id]


def test_active_order_fail_closes_then_terminal_order_allows_retry() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user, portfolio, account, instrument, position, plan, order = build_fixture(
            db,
            plan_status="submitted",
            with_order=True,
        )
        assert order is not None
        before = freeze_corporate_action_state(
            db,
            portfolio_id=portfolio.id,
            account_ids=[account.id],
            as_of=now_china().date(),
            instrument_ids=[instrument.id],
        )
        application = register_symbol_change(
            db,
            user_id=user.id,
            payload=symbol_change_payload("SSE-SYMBOL-BLOCK"),
        )
        announced = freeze_corporate_action_state(
            db,
            portfolio_id=portfolio.id,
            account_ids=[account.id],
            as_of=now_china().date(),
            instrument_ids=[instrument.id],
        )

        process_due_instrument_lifecycle_events(
            db,
            as_of=now_china().date(),
            actor_user_id=user.id,
        )

        assert before["state_hash"] != announced["state_hash"]
        assert announced["instrument_lifecycle_event_states"] == [
            {
                "id": application.id,
                "corporate_action_id": application.corporate_action_id,
                "instrument_id": instrument.id,
                "event_type": "symbol_change",
                "effective_date": now_china().date().isoformat(),
                "status": "scheduled",
                "input_hash": application.input_hash,
            }
        ]
        assert application.status == "blocked"
        assert application.evidence["active_order_ids"] == [order.id]
        assert instrument.symbol == "600000.SH"
        assert position.symbol == "600000.SH"
        assert plan.status == "submitted"
        issue = db.scalar(
            select(DataQualityIssue).where(
                DataQualityIssue.issue_type
                == "symbol_change_application_blocked"
            )
        )
        assert issue is not None
        assert issue.status == "OPEN"

        order.status = "canceled"
        process_due_instrument_lifecycle_events(
            db,
            as_of=now_china().date(),
            actor_user_id=user.id,
        )

        assert application.status == "applied"
        assert application.attempt_count == 2
        assert instrument.symbol == "600001.SH"
        assert position.symbol == "600001.SH"
        assert order.symbol == "600000.SH"
        assert plan.symbol == "600000.SH"
        assert plan.status == "submitted"
        assert issue.status == "RESOLVED"
