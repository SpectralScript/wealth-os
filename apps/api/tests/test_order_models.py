from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Account, Portfolio, User


def build_session() -> Session:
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
    return session_local()


def create_portfolio_fixture(db: Session) -> tuple[User, Portfolio, Account]:
    user = User(
        email="order-owner@example.com",
        display_name="订单管理员",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="模拟交易组合",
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
    db.add_all([user, portfolio, account])
    db.flush()
    return user, portfolio, account


def create_order_plan(db: Session):
    from app.models import OrderPlan

    user, portfolio, _account = create_portfolio_fixture(db)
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
        submitted_at=datetime(2026, 5, 17, 9, 30, tzinfo=UTC),
    )
    db.add(plan)
    db.flush()
    return user, portfolio, plan


def test_order_client_order_id_is_unique_per_user() -> None:
    from app.models import Order

    with build_session() as db:
        user, _portfolio, plan = create_order_plan(db)
        db.add(
            Order(
                user=user,
                portfolio=plan.portfolio,
                account=plan.portfolio.accounts[0],
                order_plan=plan,
                broker_type="simulated",
                client_order_id="sim-0001",
                idempotency_key="idem-0001",
                market="CN",
                symbol="600000.SS",
                side="buy",
                order_type="limit",
                quantity=Decimal("1000"),
                limit_price=Decimal("10.5000"),
                status="pending_submit",
            )
        )
        db.commit()

        db.add(
            Order(
                user=user,
                portfolio=plan.portfolio,
                account=plan.portfolio.accounts[0],
                order_plan=plan,
                broker_type="simulated",
                client_order_id="sim-0001",
                idempotency_key="idem-0002",
                market="CN",
                symbol="600000.SS",
                side="buy",
                order_type="limit",
                quantity=Decimal("1000"),
                limit_price=Decimal("10.5000"),
                status="pending_submit",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_order_idempotency_key_is_unique_per_user() -> None:
    from app.models import Order

    with build_session() as db:
        user, _portfolio, plan = create_order_plan(db)
        db.add(
            Order(
                user=user,
                portfolio=plan.portfolio,
                account=plan.portfolio.accounts[0],
                order_plan=plan,
                broker_type="simulated",
                client_order_id="sim-0001",
                idempotency_key="idem-0001",
                market="CN",
                symbol="600000.SS",
                side="buy",
                order_type="limit",
                quantity=Decimal("1000"),
                limit_price=Decimal("10.5000"),
                status="pending_submit",
            )
        )
        db.commit()

        db.add(
            Order(
                user=user,
                portfolio=plan.portfolio,
                account=plan.portfolio.accounts[0],
                order_plan=plan,
                broker_type="simulated",
                client_order_id="sim-0002",
                idempotency_key="idem-0001",
                market="CN",
                symbol="600000.SS",
                side="buy",
                order_type="limit",
                quantity=Decimal("1000"),
                limit_price=Decimal("10.5000"),
                status="pending_submit",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_order_plan_delete_cascades_to_orders_and_trades() -> None:
    from app.models import Order, OrderPlan, Trade

    with build_session() as db:
        user, _portfolio, plan = create_order_plan(db)
        order = Order(
            user=user,
            portfolio=plan.portfolio,
            account=plan.portfolio.accounts[0],
            order_plan=plan,
            broker_type="simulated",
            client_order_id="sim-0001",
            idempotency_key="idem-0001",
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
            status="filled",
            submitted_at=datetime(2026, 5, 17, 9, 31, tzinfo=UTC),
            filled_at=datetime(2026, 5, 17, 9, 32, tzinfo=UTC),
        )
        db.add(
            Trade(
                user=user,
                portfolio=plan.portfolio,
                account=plan.portfolio.accounts[0],
                order=order,
                broker_type="simulated",
                execution_id="exec-0001",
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
        )
        db.commit()

        db.delete(plan)
        db.commit()

        assert db.scalars(select(OrderPlan)).all() == []
        assert db.scalars(select(Order)).all() == []
        assert db.scalars(select(Trade)).all() == []
