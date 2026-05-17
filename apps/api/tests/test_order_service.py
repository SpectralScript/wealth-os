from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Account, AuditLog, CashMovement, Portfolio, Position, RiskRule, Trade, User


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return session_local()


def create_order_fixture(db: Session, *, available_cash: Decimal = Decimal("100000.00")):
    user = User(
        email="order-service@example.com",
        display_name="订单服务用户",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="订单服务组合",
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
    db.add_all([user, portfolio, account, rule])
    db.flush()
    return user, portfolio


def test_create_order_plan_starts_as_draft_pending_risk() -> None:
    from app.services.orders import create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)

        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )

        assert plan.status == "draft"
        assert plan.risk_status == "PENDING"
        assert plan.estimated_amount == Decimal("10500.0000")


def test_run_risk_check_moves_passed_plan_to_risk_checked() -> None:
    from app.services.orders import create_order_plan, run_order_plan_risk_check

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )

        result = run_order_plan_risk_check(db, order_plan=plan, trade_date=date(2026, 5, 15))

        assert result.status == "PASS"
        assert plan.risk_status == "PASS"
        assert plan.status == "risk_checked"
        assert plan.risk_result_id == result.id


def test_blocked_order_plan_cannot_be_approved() -> None:
    from app.services.orders import OrderApprovalError, approve_order_plan, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db, available_cash=Decimal("100.00"))
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        plan.risk_status = "BLOCK"

        with pytest.raises(OrderApprovalError, match="BLOCK"):
            approve_order_plan(db, order_plan=plan)


def test_warn_order_plan_requires_reason_before_approval() -> None:
    from app.services.orders import OrderApprovalError, approve_order_plan, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        plan.status = "risk_checked"
        plan.risk_status = "WARN"

        with pytest.raises(OrderApprovalError, match="WARN"):
            approve_order_plan(db, order_plan=plan)


def test_approve_and_reject_order_plan_write_audit_logs() -> None:
    from app.services.orders import approve_order_plan, create_order_plan, reject_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        approved_plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        approved_plan.status = "risk_checked"
        approved_plan.risk_status = "PASS"
        rejected_plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="000001.SZ",
            side="sell",
            order_type="limit",
            quantity=Decimal("500"),
            limit_price=Decimal("12.0000"),
        )

        approve_order_plan(db, order_plan=approved_plan)
        reject_order_plan(db, order_plan=rejected_plan, reason="暂不交易。")
        db.commit()

        actions = list(db.scalars(select(AuditLog.action).order_by(AuditLog.created_at.asc())))
        assert actions == ["orders.plan_approve", "orders.plan_reject"]


def create_approved_plan(
    db: Session,
    *,
    side: str = "buy",
    symbol: str = "600000.SS",
    quantity: Decimal = Decimal("1000"),
    limit_price: Decimal = Decimal("10.5000"),
):
    from app.services.orders import approve_order_plan, create_order_plan

    user, portfolio = create_order_fixture(db)
    plan = create_order_plan(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        source_type="manual",
        source_id=None,
        market="CN",
        symbol=symbol,
        side=side,
        order_type="limit",
        quantity=quantity,
        limit_price=limit_price,
    )
    plan.status = "risk_checked"
    plan.risk_status = "PASS"
    approve_order_plan(db, order_plan=plan)
    return user, portfolio, portfolio.accounts[0], plan


def test_simulated_buy_order_can_fill_and_create_trade() -> None:
    from app.services.orders import simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-buy-001",
        )
        trade = simulate_fill_order(db, order=order)

        assert order.status == "filled"
        assert plan.status == "filled"
        assert trade.order_id == order.id
        assert trade.quantity == Decimal("1000.0000")
        assert trade.price == Decimal("10.5000")


def test_simulated_buy_fill_deducts_cash_and_records_cash_movement() -> None:
    from app.services.orders import simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-buy-002",
        )
        simulate_fill_order(db, order=order)

        movement = db.scalar(select(CashMovement).where(CashMovement.reference_id == order.id))
        assert account.cash_balance == Decimal("89500.0000")
        assert account.available_cash == Decimal("89500.0000")
        assert movement is not None
        assert movement.amount == Decimal("-10500.0000")
        assert movement.movement_type == "trade"


def test_simulated_sell_fill_increases_cash_and_reduces_position() -> None:
    from app.services.orders import simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, portfolio, account, plan = create_approved_plan(
            db,
            side="sell",
            symbol="600000.SS",
            quantity=Decimal("200"),
            limit_price=Decimal("12.0000"),
        )
        position = Position(
            portfolio=portfolio,
            account=account,
            market="CN",
            symbol="600000.SS",
            quantity=Decimal("1000"),
            available_quantity=Decimal("1000"),
            average_cost=Decimal("10.0000"),
            last_price=Decimal("12.0000"),
            market_value=Decimal("12000.0000"),
            industry="银行",
        )
        db.add(position)
        db.flush()

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-sell-001",
        )
        trade = simulate_fill_order(db, order=order)

        assert trade.amount == Decimal("2400.0000")
        assert account.cash_balance == Decimal("102400.0000")
        assert account.available_cash == Decimal("102400.0000")
        assert position.quantity == Decimal("800.0000")
        assert position.available_quantity == Decimal("800.0000")
        assert position.market_value == Decimal("9600.0000")


def test_submit_order_plan_reuses_existing_order_for_same_idempotency_key() -> None:
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        first_order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-reused",
        )
        second_order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-reused",
        )

        assert second_order.id == first_order.id
        assert len(db.scalars(select(Trade)).all()) == 0


def test_paper_order_submit_is_blocked_when_broker_submit_is_disabled() -> None:
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        with pytest.raises(OrderApprovalError, match="安全门"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="paper-disabled",
                broker_type="paper",
                environment="sandbox",
                adapter=PaperBrokerAdapter(),
            )

        assert db.scalars(select(Trade)).all() == []
        assert db.scalars(select(AuditLog).where(AuditLog.action == "orders.submit_blocked")).all()


def test_paper_order_submit_creates_submitted_order_when_safety_passes() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        adapter = PaperBrokerAdapter()

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-pass",
            broker_type="paper",
            environment="sandbox",
            adapter=adapter,
            settings=Settings(broker_live_trading_enabled=True),
        )

        assert order.broker_type == "paper"
        assert order.client_order_id == "paper-paper-pass"
        assert order.status == "submitted"
        assert plan.status == "submitted"
        assert adapter.submitted_count == 1


def test_blocked_paper_order_submit_does_not_create_order() -> None:
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        with pytest.raises(OrderApprovalError):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="paper-blocked",
                broker_type="paper",
                environment="sandbox",
                adapter=PaperBrokerAdapter(),
            )

        assert db.scalars(select(AuditLog).where(AuditLog.action == "orders.submit_blocked")).all()
        from app.models import Order

        assert db.scalars(select(Order)).all() == []


def test_paper_order_submit_reuses_existing_order_without_resubmitting_adapter() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        adapter = PaperBrokerAdapter()
        settings = Settings(broker_live_trading_enabled=True)

        first_order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-reused",
            broker_type="paper",
            environment="sandbox",
            adapter=adapter,
            settings=settings,
        )
        second_order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-reused",
            broker_type="paper",
            environment="sandbox",
            adapter=adapter,
            settings=settings,
        )

        assert second_order.id == first_order.id
        assert adapter.submitted_count == 1
