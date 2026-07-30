from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Account, AuditLog, DailyReview, Portfolio, User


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


def create_portfolio_fixture(db: Session) -> tuple[User, Portfolio]:
    user = User(
        email="review-service@example.com",
        display_name="复盘服务用户",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="复盘服务组合",
        base_currency="CNY",
        status="active",
    )
    db.add_all([user, portfolio])
    db.flush()
    return user, portfolio


def create_trade_fixture(db: Session):
    from app.models import Order, OrderPlan, Trade

    user, portfolio = create_portfolio_fixture(db)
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
        client_order_id="sim-review-0001",
        idempotency_key="idem-review-0001",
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
        execution_id="exec-review-0001",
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
    db.flush()
    return user, portfolio, trade


def test_create_daily_review_uses_default_template_fields() -> None:
    from app.services.reviews import create_or_update_daily_review

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)

        review = create_or_update_daily_review(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            review_date=date(2026, 5, 17),
        )

        assert review.market_summary == ""
        assert review.discipline_score is None
        assert review.mood_score is None
        assert review.key_decisions == []
        assert review.action_items == []


def test_daily_review_upsert_updates_existing_review_and_writes_audit() -> None:
    from app.services.reviews import create_or_update_daily_review

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)

        first = create_or_update_daily_review(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            review_date=date(2026, 5, 17),
            market_summary="先控制仓位。",
        )
        second = create_or_update_daily_review(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            review_date=date(2026, 5, 17),
            market_summary="更新后的复盘。",
            discipline_score=5,
            mood_score=4,
            key_decisions=["执行订单前复查风控"],
            action_items=["整理交易截图"],
        )
        db.commit()

        reviews = list(db.scalars(select(DailyReview)))
        actions = list(db.scalars(select(AuditLog.action).order_by(AuditLog.created_at.asc())))
        assert first.id == second.id
        assert len(reviews) == 1
        assert second.market_summary == "更新后的复盘。"
        assert second.discipline_score == 5
        assert second.key_decisions == ["执行订单前复查风控"]
        assert actions == ["reviews.daily_create", "reviews.daily_update"]


def test_create_trade_review_requires_current_user_trade() -> None:
    from app.services.reviews import create_or_update_trade_review

    with build_session() as db:
        _trade_user, _portfolio, trade = create_trade_fixture(db)
        other_user = User(
            email="other-review-service@example.com",
            display_name="其他用户",
            password_hash="hashed-password",
        )
        db.add(other_user)
        db.flush()

        with pytest.raises(ValueError, match="未找到成交"):
            create_or_update_trade_review(
                db,
                user_id=other_user.id,
                trade_id=trade.id,
                review_date=date(2026, 5, 17),
                thesis="不能复盘别人的成交。",
                execution_notes="无。",
                outcome="invalid",
                lessons=[],
            )


def test_trade_review_upsert_updates_existing_review_and_writes_audit() -> None:
    from app.models import TradeReview
    from app.services.reviews import create_or_update_trade_review

    with build_session() as db:
        user, _portfolio, trade = create_trade_fixture(db)

        first = create_or_update_trade_review(
            db,
            user_id=user.id,
            trade_id=trade.id,
            review_date=date(2026, 5, 17),
            thesis="趋势信号转订单。",
            execution_notes="按计划成交。",
            outcome="followed_plan",
            lessons=["继续保持"],
        )
        second = create_or_update_trade_review(
            db,
            user_id=user.id,
            trade_id=trade.id,
            review_date=date(2026, 5, 18),
            thesis="更新后的单笔复盘。",
            execution_notes="复核成交和费用。",
            outcome="minor_error",
            lessons=["提前准备订单"],
        )
        db.commit()

        reviews = list(db.scalars(select(TradeReview)))
        actions = list(db.scalars(select(AuditLog.action).order_by(AuditLog.created_at.asc())))
        assert first.id == second.id
        assert len(reviews) == 1
        assert second.review_date == date(2026, 5, 18)
        assert second.outcome == "minor_error"
        assert second.lessons == ["提前准备订单"]
        assert actions == ["reviews.trade_create", "reviews.trade_update"]


def test_create_mistake_review_links_trade_review_and_writes_audit() -> None:
    from app.models import MistakeReview
    from app.services.reviews import create_mistake_review, create_or_update_trade_review

    with build_session() as db:
        user, _portfolio, trade = create_trade_fixture(db)
        trade_review = create_or_update_trade_review(
            db,
            user_id=user.id,
            trade_id=trade.id,
            review_date=date(2026, 5, 17),
            thesis="趋势信号转订单。",
            execution_notes="成交确认偏慢。",
            outcome="minor_error",
            lessons=["提前准备订单"],
        )

        mistake = create_mistake_review(
            db,
            user_id=user.id,
            portfolio_id=trade.portfolio_id,
            trade_review_id=trade_review.id,
            mistake_type="execution_delay",
            severity="medium",
            description="确认耗时过长。",
            root_cause="没有盘前准备。",
            prevention="提前生成候选订单。",
            occurred_on=date(2026, 5, 17),
        )
        db.commit()

        mistakes = list(db.scalars(select(MistakeReview)))
        actions = list(db.scalars(select(AuditLog.action).order_by(AuditLog.created_at.asc())))
        assert len(mistakes) == 1
        assert mistake.trade_review_id == trade_review.id
        assert mistake.mistake_type == "execution_delay"
        assert actions == ["reviews.trade_create", "reviews.mistake_create"]


def test_list_daily_reviews_is_user_scoped_and_ordered_by_date_desc() -> None:
    from app.services.reviews import create_or_update_daily_review, list_daily_reviews

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)
        other_user = User(
            email="other-daily-review@example.com",
            display_name="其他复盘用户",
            password_hash="hashed-password",
        )
        other_portfolio = Portfolio(
            user=other_user,
            name="其他组合",
            base_currency="CNY",
            status="active",
        )
        db.add_all([other_user, other_portfolio])
        db.flush()
        create_or_update_daily_review(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            review_date=date(2026, 5, 16),
            market_summary="前一日。",
        )
        create_or_update_daily_review(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            review_date=date(2026, 5, 17),
            market_summary="后一日。",
        )
        create_or_update_daily_review(
            db,
            user_id=other_user.id,
            portfolio_id=other_portfolio.id,
            review_date=date(2026, 5, 18),
            market_summary="其他用户。",
        )

        reviews = list_daily_reviews(db, user_id=user.id, portfolio_id=portfolio.id)

        assert [review.review_date for review in reviews] == [
            date(2026, 5, 17),
            date(2026, 5, 16),
        ]
        assert [review.market_summary for review in reviews] == ["后一日。", "前一日。"]
