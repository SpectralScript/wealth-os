from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Portfolio, User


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
        email="performance-service@example.com",
        display_name="归因服务用户",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="归因组合",
        base_currency="CNY",
        status="active",
    )
    db.add_all([user, portfolio])
    db.flush()
    return user, portfolio


def test_record_daily_performance_calculates_return_rate_excluding_cash_flow() -> None:
    from app.services.reviews import record_daily_performance

    with build_session() as db:
        _user, portfolio = create_portfolio_fixture(db)

        performance = record_daily_performance(
            db,
            portfolio_id=portfolio.id,
            performance_date=date(2026, 5, 17),
            attribution_type="total",
            beginning_equity=Decimal("100000.0000"),
            ending_equity=Decimal("103000.0000"),
            cash_flow=Decimal("1000.0000"),
            realized_pnl=Decimal("1500.0000"),
            unrealized_pnl=Decimal("500.0000"),
            fee=Decimal("10.0000"),
            attribution={"realized_pnl": "1500.0000", "unrealized_pnl": "500.0000"},
        )

        assert performance.return_rate == Decimal("0.02000000")
        assert performance.attribution["realized_pnl"] == "1500.0000"


def test_aggregate_monthly_review_summarizes_performance_and_mistakes() -> None:
    from app.models import MistakeReview
    from app.services.reviews import aggregate_monthly_review, record_daily_performance

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)
        record_daily_performance(
            db,
            portfolio_id=portfolio.id,
            performance_date=date(2026, 5, 16),
            attribution_type="total",
            beginning_equity=Decimal("100000.0000"),
            ending_equity=Decimal("101000.0000"),
            cash_flow=Decimal("0.0000"),
            realized_pnl=Decimal("800.0000"),
            unrealized_pnl=Decimal("200.0000"),
            fee=Decimal("5.0000"),
            attribution={},
        )
        record_daily_performance(
            db,
            portfolio_id=portfolio.id,
            performance_date=date(2026, 5, 17),
            attribution_type="total",
            beginning_equity=Decimal("101000.0000"),
            ending_equity=Decimal("102010.0000"),
            cash_flow=Decimal("0.0000"),
            realized_pnl=Decimal("600.0000"),
            unrealized_pnl=Decimal("410.0000"),
            fee=Decimal("6.0000"),
            attribution={},
        )
        db.add(
            MistakeReview(
                user=user,
                portfolio=portfolio,
                trade_review_id=None,
                mistake_type="execution_delay",
                severity="medium",
                description="确认偏慢。",
                root_cause="准备不足。",
                prevention="提前准备。",
                occurred_on=date(2026, 5, 17),
            )
        )

        monthly = aggregate_monthly_review(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            year=2026,
            month=5,
        )

        assert monthly.performance_summary == {
            "trading_days": 2,
            "total_return_rate": "0.02010000",
            "total_realized_pnl": "1400.0000",
            "total_unrealized_pnl": "610.0000",
            "total_fee": "11.0000",
        }
        assert monthly.mistake_summary == {"execution_delay": 1}
        assert monthly.attribution_summary["total_pnl"] == "2010.0000"


def test_build_review_overview_summarizes_reviewhub_state() -> None:
    from app.models import MistakeReview, TradeReview
    from app.services.reviews import (
        build_review_overview,
        create_or_update_daily_review,
        record_daily_performance,
    )

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)
        create_or_update_daily_review(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            review_date=date(2026, 5, 17),
            market_summary="按计划完成复盘。",
            action_items=["复查止损执行"],
        )
        record_daily_performance(
            db,
            portfolio_id=portfolio.id,
            performance_date=date(2026, 5, 16),
            attribution_type="total",
            beginning_equity=Decimal("100000.0000"),
            ending_equity=Decimal("101000.0000"),
            cash_flow=Decimal("0.0000"),
            realized_pnl=Decimal("700.0000"),
            unrealized_pnl=Decimal("300.0000"),
            fee=Decimal("5.0000"),
            attribution={},
        )
        record_daily_performance(
            db,
            portfolio_id=portfolio.id,
            performance_date=date(2026, 5, 17),
            attribution_type="total",
            beginning_equity=Decimal("101000.0000"),
            ending_equity=Decimal("102010.0000"),
            cash_flow=Decimal("0.0000"),
            realized_pnl=Decimal("600.0000"),
            unrealized_pnl=Decimal("410.0000"),
            fee=Decimal("6.0000"),
            attribution={},
        )
        db.add(
            MistakeReview(
                user=user,
                portfolio=portfolio,
                trade_review_id=None,
                mistake_type="discipline",
                severity="medium",
                description="追高。",
                root_cause="情绪化。",
                prevention="设置冷静期。",
                occurred_on=date(2026, 5, 17),
            )
        )
        db.add(
            TradeReview(
                user=user,
                user_id=user.id,
                portfolio=portfolio,
                portfolio_id=portfolio.id,
                trade_id="missing-trade-id",
                review_date=date(2026, 5, 17),
                thesis="测试用交易复盘。",
                execution_notes="按计划。",
                outcome="win",
                lessons=[],
            )
        )
        db.flush()

        overview = build_review_overview(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            start=date(2026, 5, 1),
            end=date(2026, 5, 31),
        )

        assert overview["daily_review_count"] == 1
        assert overview["trade_review_count"] == 1
        assert overview["mistake_count"] == 1
        assert overview["open_action_item_count"] == 1
        assert overview["latest_performance_date"] == "2026-05-17"
        assert overview["total_return_rate"] == "0.02010000"
        assert overview["total_realized_pnl"] == "1300.0000"
        assert overview["total_fee"] == "11.0000"
