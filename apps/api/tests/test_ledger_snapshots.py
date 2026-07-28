from datetime import timedelta
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.models import (
    Account,
    AccountLedgerSnapshot,
    CashMovement,
    FxRateLedgerSnapshot,
    Portfolio,
    PortfolioLedgerSnapshot,
    User,
)
from app.services.fx_rates import record_fx_rate
from app.services.ledger_snapshots import capture_portfolio_ledger_snapshot
from app.services.reviews import rebuild_daily_performance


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


def seed_cash_portfolio(db: Session) -> tuple[User, Portfolio, Account]:
    user = User(
        email="ledger-snapshot@example.com",
        display_name="账本快照用户",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="账本快照组合",
        base_currency="CNY",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name="模拟账户",
        account_type="simulated",
        currency="CNY",
        cash_balance=Decimal("1000"),
        available_cash=Decimal("1000"),
    )
    db.add_all([user, portfolio, account])
    db.flush()
    return user, portfolio, account


def test_capture_ledger_snapshot_is_idempotent_and_appends_changed_generation() -> None:
    snapshot_date = now_china().date()
    with build_session() as db:
        user, portfolio, account = seed_cash_portfolio(db)

        first = capture_portfolio_ledger_snapshot(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            snapshot_date=snapshot_date,
        )
        repeated = capture_portfolio_ledger_snapshot(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            snapshot_date=snapshot_date,
        )
        db.commit()
        db.expire_all()
        repeated_after_reload = capture_portfolio_ledger_snapshot(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            snapshot_date=snapshot_date,
        )
        account.cash_balance = Decimal("1200")
        account.available_cash = Decimal("1200")
        db.flush()
        changed = capture_portfolio_ledger_snapshot(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            snapshot_date=snapshot_date,
        )

        assert repeated.id == first.id
        assert repeated_after_reload.id == first.id
        assert first.generation == 1
        assert first.account_count == 1
        assert first.position_count == 0
        assert first.lot_count == 0
        assert changed.id != first.id
        assert changed.generation == 2
        assert changed.input_hash != first.input_hash


def test_historical_performance_rebuild_uses_exact_daily_ledger_snapshot() -> None:
    performance_date = now_china().date() - timedelta(days=1)
    with build_session() as db:
        user, portfolio, account = seed_cash_portfolio(db)
        snapshot = PortfolioLedgerSnapshot(
            portfolio_id=portfolio.id,
            snapshot_date=performance_date,
            status="ready",
            model_version="portfolio-ledger-eod-v1",
            input_hash="a" * 64,
            generation=1,
            base_currency="CNY",
            account_count=1,
            position_count=0,
            lot_count=0,
            fx_rate_count=0,
            data_lineage={"source_account_ids": [account.id]},
        )
        db.add(snapshot)
        db.flush()
        account_snapshot = AccountLedgerSnapshot(
            ledger_snapshot_id=snapshot.id,
            source_account_id=account.id,
            name=account.name,
            account_type=account.account_type,
            currency=account.currency,
            cash_balance=Decimal("1000"),
            available_cash=Decimal("1000"),
            fx_rate=Decimal("1"),
            previous_fx_rate=Decimal("1"),
            cash_balance_base=Decimal("1000"),
            available_cash_base=Decimal("1000"),
            source_updated_at=account.updated_at,
        )
        movement = CashMovement(
            account=account,
            movement_date=performance_date,
            amount=Decimal("100"),
            currency="CNY",
            movement_type="deposit",
            reference_type="manual",
            reference_id="historical-deposit",
        )
        db.add_all([account_snapshot, movement])
        db.flush()

        performance = rebuild_daily_performance(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            performance_date=performance_date,
        )

        assert performance.status == "ready"
        assert performance.beginning_equity == Decimal("900")
        assert performance.ending_equity == Decimal("1000")
        assert performance.cash_flow == Decimal("100")
        assert performance.return_rate == Decimal("0E-8")
        assert performance.data_lineage["ledger_snapshot_id"] == snapshot.id
        assert performance.data_lineage["ledger_snapshot_generation"] == 1


def test_foreign_currency_cash_uses_frozen_fx_and_attributes_exchange_pnl() -> None:
    snapshot_date = now_china().date()
    known_at = now_china()
    with build_session() as db:
        user, portfolio, account = seed_cash_portfolio(db)
        account.currency = "USD"
        account.cash_balance = Decimal("100")
        account.available_cash = Decimal("100")
        record_fx_rate(
            db,
            user_id=user.id,
            provider_code="manual_fx",
            base_currency="USD",
            quote_currency="CNY",
            rate_date=snapshot_date - timedelta(days=1),
            rate=Decimal("7.0"),
            known_at=known_at,
            source_reference="测试用前一日中国外汇交易中心收盘价",
        )
        record_fx_rate(
            db,
            user_id=user.id,
            provider_code="manual_fx",
            base_currency="USD",
            quote_currency="CNY",
            rate_date=snapshot_date,
            rate=Decimal("7.1"),
            known_at=known_at,
            source_reference="测试用当日中国外汇交易中心收盘价",
        )

        snapshot = capture_portfolio_ledger_snapshot(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            snapshot_date=snapshot_date,
        )
        fx_snapshot = db.scalar(
            select(FxRateLedgerSnapshot).where(
                FxRateLedgerSnapshot.ledger_snapshot_id == snapshot.id
            )
        )
        account_snapshot = db.scalar(
            select(AccountLedgerSnapshot).where(
                AccountLedgerSnapshot.ledger_snapshot_id == snapshot.id
            )
        )

        assert snapshot.fx_rate_count == 1
        assert fx_snapshot is not None
        assert fx_snapshot.currency == "USD"
        assert fx_snapshot.current_rate == Decimal("7.1000000000")
        assert fx_snapshot.previous_rate == Decimal("7.0000000000")
        assert account_snapshot is not None
        assert account_snapshot.cash_balance_base == Decimal("710")

        performance = rebuild_daily_performance(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            performance_date=snapshot_date,
        )

        assert performance.beginning_equity == Decimal("700")
        assert performance.ending_equity == Decimal("710")
        assert performance.cash_flow == Decimal("0")
        assert performance.realized_pnl == Decimal("0")
        assert performance.unrealized_pnl == Decimal("10")
        assert performance.return_rate == Decimal("0.01428571")
        by_currency = performance.attribution["by_currency"]
        assert isinstance(by_currency, list)
        assert by_currency[0]["currency"] == "USD"
        assert Decimal(str(by_currency[0]["instrument_pnl"])) == Decimal("0")
        assert Decimal(str(by_currency[0]["cash_fx_pnl"])) == Decimal("10")
        assert Decimal(str(by_currency[0]["net_pnl"])) == Decimal("10")
