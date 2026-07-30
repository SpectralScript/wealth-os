from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Account, Portfolio, Position, User
from app.services.portfolio import (
    create_portfolio,
    list_positions,
    record_cash_movement,
    summarize_portfolio,
)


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


def create_user(db: Session) -> User:
    user = User(
        email="portfolio-owner@example.com",
        display_name="组合管理员",
        password_hash="hashed-password",
    )
    db.add(user)
    db.flush()
    return user


def create_portfolio_with_positions(db: Session) -> Portfolio:
    user = create_user(db)
    portfolio = Portfolio(
        user=user,
        name="长期组合",
        base_currency="CNY",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name="模拟现金账户",
        account_type="simulated",
        currency="CNY",
        cash_balance=Decimal("80000.00"),
        available_cash=Decimal("75000.00"),
    )
    db.add_all(
        [
            portfolio,
            account,
            Position(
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
            ),
            Position(
                portfolio=portfolio,
                account=account,
                market="CN",
                symbol="000001.SZ",
                quantity=Decimal("500"),
                available_quantity=Decimal("500"),
                average_cost=Decimal("15.0000"),
                last_price=Decimal("16.0000"),
                market_value=Decimal("8000.00"),
                industry="科技",
            ),
        ]
    )
    db.flush()
    return portfolio


def test_summarize_portfolio_returns_cash_market_value_and_equity() -> None:
    with build_session() as db:
        portfolio = create_portfolio_with_positions(db)

        summary = summarize_portfolio(db, portfolio)

        assert summary.cash_balance == Decimal("80000.00")
        assert summary.available_cash == Decimal("75000.00")
        assert summary.market_value == Decimal("20000.00")
        assert summary.total_equity == Decimal("100000.00")
        assert summary.position_count == 2


def test_summarize_portfolio_returns_market_and_industry_exposure() -> None:
    with build_session() as db:
        portfolio = create_portfolio_with_positions(db)

        summary = summarize_portfolio(db, portfolio)

        assert summary.market_exposure == {"CN": Decimal("0.20000000")}
        assert summary.industry_exposure == {
            "银行": Decimal("0.12000000"),
            "科技": Decimal("0.08000000"),
        }


def test_record_cash_movement_updates_account_balances() -> None:
    with build_session() as db:
        user = create_user(db)
        portfolio = create_portfolio(
            db,
            user_id=user.id,
            name="现金组合",
            base_currency="CNY",
            description="只测试现金流水。",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟现金账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("10000.00"),
            available_cash=Decimal("9000.00"),
        )
        db.add(account)
        db.flush()

        movement = record_cash_movement(
            db,
            account=account,
            movement_date=date(2026, 5, 15),
            amount=Decimal("5000.00"),
            currency="CNY",
            movement_type="deposit",
            reference_type="manual",
            reference_id="cash-001",
            note="追加资金。",
        )

        assert movement.account_id == account.id
        assert account.cash_balance == Decimal("15000.00")
        assert account.available_cash == Decimal("14000.00")


def test_record_cash_movement_rejects_currency_mismatch() -> None:
    with build_session() as db:
        user = create_user(db)
        portfolio = create_portfolio(
            db,
            user_id=user.id,
            name="现金组合",
            base_currency="CNY",
        )
        account = Account(
            portfolio=portfolio,
            name="人民币现金账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("10000.00"),
            available_cash=Decimal("9000.00"),
        )
        db.add(account)
        db.flush()

        with pytest.raises(ValueError, match="现金流水币种必须与账户币种一致"):
            record_cash_movement(
                db,
                account=account,
                movement_date=date(2026, 5, 16),
                amount=Decimal("100.00"),
                currency="USD",
                movement_type="deposit",
            )


def test_record_cash_movement_rejects_negative_cash_balance() -> None:
    with build_session() as db:
        user = create_user(db)
        portfolio = create_portfolio(
            db,
            user_id=user.id,
            name="现金组合",
            base_currency="CNY",
        )
        account = Account(
            portfolio=portfolio,
            name="人民币现金账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("10000.00"),
            available_cash=Decimal("9000.00"),
        )
        db.add(account)
        db.flush()

        with pytest.raises(ValueError, match="现金流水会导致账户现金为负"):
            record_cash_movement(
                db,
                account=account,
                movement_date=date(2026, 5, 16),
                amount=Decimal("-11000.00"),
                currency="CNY",
                movement_type="withdrawal",
            )

        assert account.cash_balance == Decimal("10000.00")
        assert account.available_cash == Decimal("9000.00")


def test_list_positions_returns_positions_ordered_by_market_and_symbol() -> None:
    with build_session() as db:
        portfolio = create_portfolio_with_positions(db)

        positions = list_positions(db, portfolio)

        assert [position.symbol for position in positions] == ["000001.SZ", "600000.SS"]
