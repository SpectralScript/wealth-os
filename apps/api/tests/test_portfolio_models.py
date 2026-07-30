from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import User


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


def create_user(db: Session, email: str) -> User:
    user = User(
        email=email,
        display_name="组合管理员",
        password_hash="hashed-password",
    )
    db.add(user)
    db.flush()
    return user


def create_portfolio_fixture(db: Session):
    from app.models import Account, Portfolio

    user = create_user(db, "owner@example.com")
    portfolio = Portfolio(
        user=user,
        name="长期组合",
        description="核心长期组合。",
        base_currency="CNY",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name="模拟现金账户",
        account_type="simulated",
        currency="CNY",
        cash_balance=Decimal("100000.00"),
        available_cash=Decimal("95000.00"),
    )
    db.add_all([portfolio, account])
    db.flush()
    return portfolio, account


def test_portfolio_name_is_unique_per_user() -> None:
    from app.models import Portfolio

    with build_session() as db:
        first_user = create_user(db, "first@example.com")
        second_user = create_user(db, "second@example.com")
        db.add_all(
            [
                Portfolio(user=first_user, name="核心组合", base_currency="CNY", status="active"),
                Portfolio(user=second_user, name="核心组合", base_currency="CNY", status="active"),
            ]
        )
        db.commit()

        db.add(Portfolio(user=first_user, name="核心组合", base_currency="CNY", status="active"))
        with pytest.raises(IntegrityError):
            db.commit()


def test_position_is_unique_by_account_and_permanent_instrument() -> None:
    from app.models import Exchange, Instrument, Market, Position

    with build_session() as db:
        portfolio, account = create_portfolio_fixture(db)
        market = Market(code="CN", name="A 股", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SS",
            name="浦发银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        db.add(
            Position(
                portfolio=portfolio,
                account=account,
                instrument=instrument,
                market="CN",
                symbol="600000.SS",
                quantity=Decimal("1000"),
                available_quantity=Decimal("800"),
                average_cost=Decimal("10.0000"),
                last_price=Decimal("11.0000"),
                market_value=Decimal("11000.00"),
                industry="银行",
            )
        )
        db.commit()

        db.add(
            Position(
                portfolio=portfolio,
                account=account,
                instrument=instrument,
                market="CN",
                symbol="600000.SS",
                quantity=Decimal("500"),
                available_quantity=Decimal("500"),
                average_cost=Decimal("12.0000"),
                last_price=Decimal("12.5000"),
                market_value=Decimal("6250.00"),
                industry="银行",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_risk_rule_is_unique_by_portfolio_code_and_effective_from() -> None:
    from app.models import RiskRule

    with build_session() as db:
        portfolio, _account = create_portfolio_fixture(db)
        db.add(
            RiskRule(
                portfolio=portfolio,
                rule_code="single_position_limit",
                name="单票仓位上限",
                severity="critical",
                status="active",
                parameters={"max_weight": "0.20"},
                effective_from=date(2026, 5, 15),
            )
        )
        db.commit()

        db.add(
            RiskRule(
                portfolio=portfolio,
                rule_code="single_position_limit",
                name="重复规则版本",
                severity="critical",
                status="active",
                parameters={"max_weight": "0.25"},
                effective_from=date(2026, 5, 15),
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_portfolio_delete_cascades_to_children() -> None:
    from app.models import CashMovement, Position, RiskCheckResult, RiskRule

    with build_session() as db:
        portfolio, account = create_portfolio_fixture(db)
        risk_rule = RiskRule(
            portfolio=portfolio,
            rule_code="cash_check",
            name="现金检查",
            severity="critical",
            status="active",
            parameters={"min_cash": "0.00"},
            effective_from=date(2026, 5, 15),
        )
        db.add_all(
            [
                Position(
                    portfolio=portfolio,
                    account=account,
                    market="CN",
                    symbol="600000.SS",
                    quantity=Decimal("1000"),
                    available_quantity=Decimal("800"),
                    average_cost=Decimal("10.0000"),
                    last_price=Decimal("11.0000"),
                    market_value=Decimal("11000.00"),
                    industry="银行",
                ),
                CashMovement(
                    account=account,
                    movement_date=date(2026, 5, 15),
                    amount=Decimal("100000.00"),
                    currency="CNY",
                    movement_type="deposit",
                    reference_type="manual",
                    reference_id="initial-cash",
                    note="初始资金。",
                ),
                risk_rule,
                RiskCheckResult(
                    portfolio=portfolio,
                    risk_rule=risk_rule,
                    check_type="cash_check",
                    status="PASS",
                    severity="critical",
                    subject_type="portfolio",
                    subject_id=portfolio.id,
                    evidence={"available_cash": "95000.00", "required_cash": "1000.00"},
                    message="现金充足。",
                ),
            ]
        )
        db.commit()

        db.delete(portfolio)
        db.commit()

        assert db.scalars(select(Position)).all() == []
        assert db.scalars(select(CashMovement)).all() == []
        assert db.scalars(select(RiskRule)).all() == []
        assert db.scalars(select(RiskCheckResult)).all() == []
