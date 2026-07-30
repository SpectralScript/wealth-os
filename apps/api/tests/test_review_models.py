from datetime import UTC, date, datetime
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


def create_portfolio_fixture(db: Session) -> tuple[User, Portfolio]:
    user = User(
        email="review-owner@example.com",
        display_name="复盘管理员",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="复盘组合",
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
        client_order_id="sim-0001",
        idempotency_key="idem-0001",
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
    db.add(trade)
    db.flush()
    return user, portfolio, trade


def test_daily_review_is_unique_by_user_portfolio_and_review_date() -> None:
    from app.models import DailyReview

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)
        db.add(
            DailyReview(
                user=user,
                portfolio=portfolio,
                review_date=date(2026, 5, 17),
                market_summary="指数震荡，成交放大。",
                discipline_score=4,
                mood_score=3,
                key_decisions=["控制仓位"],
                action_items=["复查银行股信号"],
            )
        )
        db.commit()

        db.add(
            DailyReview(
                user=user,
                portfolio=portfolio,
                review_date=date(2026, 5, 17),
                market_summary="重复复盘。",
                discipline_score=5,
                mood_score=4,
                key_decisions=[],
                action_items=[],
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_trade_review_is_unique_by_trade() -> None:
    from app.models import TradeReview

    with build_session() as db:
        user, portfolio, trade = create_trade_fixture(db)
        db.add(
            TradeReview(
                user=user,
                portfolio=portfolio,
                trade=trade,
                review_date=date(2026, 5, 17),
                thesis="趋势信号转订单。",
                execution_notes="按计划成交。",
                outcome="followed_plan",
                lessons=["保持仓位纪律"],
            )
        )
        db.commit()

        db.add(
            TradeReview(
                user=user,
                portfolio=portfolio,
                trade=trade,
                review_date=date(2026, 5, 18),
                thesis="重复单笔复盘。",
                execution_notes="重复。",
                outcome="duplicate",
                lessons=[],
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_performance_daily_is_unique_by_portfolio_date_and_attribution_type() -> None:
    from app.models import PerformanceDaily

    with build_session() as db:
        _user, portfolio = create_portfolio_fixture(db)
        db.add(
            PerformanceDaily(
                portfolio=portfolio,
                performance_date=date(2026, 5, 17),
                attribution_type="total",
                beginning_equity=Decimal("100000.0000"),
                ending_equity=Decimal("101200.0000"),
                cash_flow=Decimal("0.0000"),
                realized_pnl=Decimal("800.0000"),
                unrealized_pnl=Decimal("400.0000"),
                fee=Decimal("5.0000"),
                return_rate=Decimal("0.0120"),
                attribution={"trading": "1200.0000", "fee": "-5.0000"},
            )
        )
        db.commit()

        db.add(
            PerformanceDaily(
                portfolio=portfolio,
                performance_date=date(2026, 5, 17),
                attribution_type="total",
                beginning_equity=Decimal("100000.0000"),
                ending_equity=Decimal("101200.0000"),
                cash_flow=Decimal("0.0000"),
                realized_pnl=Decimal("800.0000"),
                unrealized_pnl=Decimal("400.0000"),
                fee=Decimal("5.0000"),
                return_rate=Decimal("0.0120"),
                attribution={},
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_monthly_review_is_unique_by_user_portfolio_year_and_month() -> None:
    from app.models import MonthlyReview

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)
        db.add(
            MonthlyReview(
                user=user,
                portfolio=portfolio,
                year=2026,
                month=5,
                summary="订单模拟后首月复盘。",
                performance_summary={"return_rate": "0.0120"},
                attribution_summary={"trading": "1200.0000"},
                mistake_summary={"discipline": 1},
                action_items=["降低单笔仓位"],
            )
        )
        db.commit()

        db.add(
            MonthlyReview(
                user=user,
                portfolio=portfolio,
                year=2026,
                month=5,
                summary="重复月报。",
                performance_summary={},
                attribution_summary={},
                mistake_summary={},
                action_items=[],
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_trade_delete_cascades_to_trade_and_mistake_reviews() -> None:
    from app.models import MistakeReview, Trade, TradeReview

    with build_session() as db:
        user, portfolio, trade = create_trade_fixture(db)
        trade_review = TradeReview(
            user=user,
            portfolio=portfolio,
            trade=trade,
            review_date=date(2026, 5, 17),
            thesis="信号符合策略。",
            execution_notes="执行偏慢。",
            outcome="minor_error",
            lessons=["提前准备订单"],
        )
        db.add(
            MistakeReview(
                user=user,
                portfolio=portfolio,
                trade_review=trade_review,
                mistake_type="execution_delay",
                severity="medium",
                description="确认耗时过长，错过更优报价。",
                root_cause="缺少盘前订单准备。",
                prevention="收盘后提前准备次日候选订单。",
                occurred_on=date(2026, 5, 17),
            )
        )
        db.commit()

        db.delete(trade)
        db.commit()

        assert db.scalars(select(Trade)).all() == []
        assert db.scalars(select(TradeReview)).all() == []
        assert db.scalars(select(MistakeReview)).all() == []


def test_portfolio_delete_cascades_to_reviews_and_performance() -> None:
    from app.models import (
        DailyReview,
        DrawdownReview,
        MonthlyReview,
        PerformanceDaily,
        Portfolio,
        WeeklyReview,
    )

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)
        db.add_all(
            [
                DailyReview(
                    user=user,
                    portfolio=portfolio,
                    review_date=date(2026, 5, 17),
                    market_summary="震荡。",
                    discipline_score=4,
                    mood_score=3,
                    key_decisions=[],
                    action_items=[],
                ),
                WeeklyReview(
                    user=user,
                    portfolio=portfolio,
                    week_start=date(2026, 5, 11),
                    week_end=date(2026, 5, 17),
                    summary="模拟交易周复盘。",
                    wins=["风控执行"],
                    issues=["成交复盘不足"],
                    action_items=["补充单笔复盘"],
                ),
                MonthlyReview(
                    user=user,
                    portfolio=portfolio,
                    year=2026,
                    month=5,
                    summary="月度复盘。",
                    performance_summary={},
                    attribution_summary={},
                    mistake_summary={},
                    action_items=[],
                ),
                DrawdownReview(
                    user=user,
                    portfolio=portfolio,
                    started_on=date(2026, 5, 11),
                    ended_on=date(2026, 5, 17),
                    peak_equity=Decimal("105000.0000"),
                    trough_equity=Decimal("99000.0000"),
                    drawdown_rate=Decimal("-0.05714286"),
                    root_causes=["连续追高"],
                    lessons=["降低单票仓位"],
                    status="closed",
                ),
                PerformanceDaily(
                    portfolio=portfolio,
                    performance_date=date(2026, 5, 17),
                    attribution_type="total",
                    beginning_equity=Decimal("100000.0000"),
                    ending_equity=Decimal("99000.0000"),
                    cash_flow=Decimal("0.0000"),
                    realized_pnl=Decimal("-600.0000"),
                    unrealized_pnl=Decimal("-400.0000"),
                    fee=Decimal("5.0000"),
                    return_rate=Decimal("-0.0100"),
                    attribution={},
                ),
            ]
        )
        db.commit()

        db.delete(portfolio)
        db.commit()

        assert db.scalars(select(Portfolio)).all() == []
        assert db.scalars(select(DailyReview)).all() == []
        assert db.scalars(select(WeeklyReview)).all() == []
        assert db.scalars(select(MonthlyReview)).all() == []
        assert db.scalars(select(DrawdownReview)).all() == []
        assert db.scalars(select(PerformanceDaily)).all() == []
