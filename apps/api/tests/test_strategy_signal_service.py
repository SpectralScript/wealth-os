from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import (
    DailyBarRecord,
    DataProviderRecord,
    Signal,
    Strategy,
    StrategyRun,
    StrategyVersion,
)
from app.services.strategy_signals import (
    expire_old_signals,
    run_strategy_version,
    seed_default_strategies,
)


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


def create_provider(db: Session) -> DataProviderRecord:
    provider = DataProviderRecord(
        code="strategy-fixture",
        name="策略测试数据",
        provider_type="fixture",
        config={},
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


def add_daily_bars(
    db: Session,
    *,
    provider: DataProviderRecord,
    closes: list[str],
    symbol: str = "600000.SS",
) -> None:
    start_day = date(2026, 5, 11)
    for index, close in enumerate(closes):
        close_price = Decimal(close)
        db.add(
            DailyBarRecord(
                provider=provider,
                market="CN",
                symbol=symbol,
                trade_date=start_day + timedelta(days=index),
                open=close_price,
                high=close_price,
                low=close_price,
                close=close_price,
                volume=1_000 + index,
                amount=close_price * Decimal("1000"),
            )
        )
    db.flush()


def test_seed_default_strategies_creates_builtin_strategies_and_v1_versions() -> None:
    with build_session() as db:
        seed_default_strategies(db)
        seed_default_strategies(db)
        db.commit()

        strategies = list(db.scalars(select(Strategy).order_by(Strategy.code)))
        versions = list(db.scalars(select(StrategyVersion).order_by(StrategyVersion.version)))

    assert [strategy.code for strategy in strategies] == ["mean_reversion", "simple_momentum"]
    assert [strategy.name for strategy in strategies] == ["均值反转", "简单动量"]
    assert len(versions) == 2
    assert {version.version for version in versions} == {"v1"}
    assert {version.parameters["threshold"] for version in versions} == {"0.03"}


def test_run_strategy_version_creates_completed_run_and_active_signal() -> None:
    with build_session() as db:
        provider = create_provider(db)
        add_daily_bars(db, provider=provider, closes=["10.00", "10.20", "10.50"])
        seed_default_strategies(db)

        summary = run_strategy_version(
            db,
            strategy_code="simple_momentum",
            version="v1",
            market="CN",
            symbols=["600000.SS"],
        )
        db.commit()

        run = db.get(StrategyRun, summary.run_id)
        signal = db.scalar(select(Signal).where(Signal.symbol == "600000.SS"))

    assert summary.status == "completed"
    assert summary.created_or_updated_signals == 1
    assert run is not None
    assert run.status == "completed"
    assert run.start_date == date(2026, 5, 13)
    assert run.end_date == date(2026, 5, 13)
    assert signal is not None
    assert signal.status == "active"
    assert signal.direction == "buy"
    assert signal.signal_date == date(2026, 5, 13)
    assert signal.expires_at == datetime(2026, 5, 18, 15, 0)


def test_run_strategy_version_updates_existing_signal_on_repeated_run() -> None:
    with build_session() as db:
        provider = create_provider(db)
        add_daily_bars(db, provider=provider, closes=["10.00", "10.20", "10.50"])
        seed_default_strategies(db)

        first_summary = run_strategy_version(
            db,
            strategy_code="simple_momentum",
            version="v1",
            market="CN",
            symbols=["600000.SS"],
        )
        second_summary = run_strategy_version(
            db,
            strategy_code="simple_momentum",
            version="v1",
            market="CN",
            symbols=["600000.SS"],
        )
        db.commit()

        signal_count = db.scalar(select(func.count()).select_from(Signal))
        signal = db.scalar(select(Signal).where(Signal.symbol == "600000.SS"))

    assert first_summary.created_or_updated_signals == 1
    assert second_summary.created_or_updated_signals == 1
    assert signal_count == 1
    assert signal is not None
    assert signal.strategy_run_id == second_summary.run_id


def test_expire_old_signals_marks_active_expired_when_expiry_has_passed() -> None:
    with build_session() as db:
        provider = create_provider(db)
        add_daily_bars(db, provider=provider, closes=["10.00", "10.20", "10.50"])
        seed_default_strategies(db)
        run_strategy_version(
            db,
            strategy_code="simple_momentum",
            version="v1",
            market="CN",
            symbols=["600000.SS"],
        )

        expired_count = expire_old_signals(
            db,
            as_of=datetime(2026, 5, 19, 9, 30, tzinfo=UTC),
        )
        db.commit()

        signal = db.scalar(select(Signal).where(Signal.symbol == "600000.SS"))

    assert expired_count == 1
    assert signal is not None
    assert signal.status == "expired"
