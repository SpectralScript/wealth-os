from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Account, AuditLog, Portfolio, RiskRule, User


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
