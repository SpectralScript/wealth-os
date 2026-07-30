from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import (
    FactorDefinition,
    Signal,
    Strategy,
    StrategyRun,
    StrategyVersion,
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


def create_strategy(db: Session, code: str = "simple_momentum") -> Strategy:
    strategy = Strategy(
        code=code,
        name="简单动量",
        description="基于收盘价窗口涨跌幅生成信号。",
    )
    db.add(strategy)
    db.flush()
    return strategy


def create_strategy_version(
    db: Session,
    strategy: Strategy,
    version: str = "v1",
) -> StrategyVersion:
    strategy_version = StrategyVersion(
        strategy=strategy,
        version=version,
        parameters={"lookback": 3, "threshold": "0.03", "expires_days": 5},
        description="固定参数快照。",
    )
    db.add(strategy_version)
    db.flush()
    return strategy_version


def create_strategy_run(db: Session, strategy_version: StrategyVersion) -> StrategyRun:
    run = StrategyRun(
        strategy_version=strategy_version,
        run_type="manual",
        status="completed",
        universe={"market": "CN", "symbols": ["600000.SS"]},
        start_date=date(2026, 5, 11),
        end_date=date(2026, 5, 15),
        started_at=datetime(2026, 5, 15, 9, 30, tzinfo=UTC),
        finished_at=datetime(2026, 5, 15, 9, 31, tzinfo=UTC),
        message="created_or_updated_signals=1",
    )
    db.add(run)
    db.flush()
    return run


def test_strategy_code_is_unique() -> None:
    with build_session() as db:
        db.add_all(
            [
                Strategy(code="simple_momentum", name="简单动量"),
                Strategy(code="simple_momentum", name="重复动量"),
            ]
        )

        with pytest.raises(IntegrityError):
            db.commit()


def test_strategy_version_is_unique_per_strategy() -> None:
    with build_session() as db:
        strategy = create_strategy(db)
        db.add(StrategyVersion(strategy=strategy, version="v1", parameters={"lookback": 3}))
        db.commit()

        db.add(StrategyVersion(strategy=strategy, version="v1", parameters={"lookback": 5}))
        with pytest.raises(IntegrityError):
            db.commit()


def test_factor_definition_code_is_unique() -> None:
    with build_session() as db:
        db.add_all(
            [
                FactorDefinition(
                    code="close_change_pct",
                    name="收盘涨跌幅",
                    formula="close[-1] / close[-lookback] - 1",
                ),
                FactorDefinition(
                    code="close_change_pct",
                    name="重复因子",
                    formula="close[-1] - close[-lookback]",
                ),
            ]
        )

        with pytest.raises(IntegrityError):
            db.commit()


def test_signal_is_unique_by_version_instrument_date_and_type() -> None:
    with build_session() as db:
        strategy = create_strategy(db)
        strategy_version = create_strategy_version(db, strategy)
        run = create_strategy_run(db, strategy_version)

        signal_kwargs = {
            "strategy_version": strategy_version,
            "strategy_run": run,
            "market": "CN",
            "symbol": "600000.SS",
            "signal_date": date(2026, 5, 15),
            "signal_type": "strategy_signal",
            "direction": "buy",
            "confidence": Decimal("0.76"),
            "status": "active",
            "reason": "最近收盘价涨幅超过 3%。",
            "expires_at": datetime(2026, 5, 20, 15, 0, tzinfo=UTC),
            "details": {"change_pct": "0.0412"},
        }
        db.add(Signal(**signal_kwargs))
        db.commit()

        db.add(
            Signal(
                **{
                    **signal_kwargs,
                    "strategy_run": run,
                    "confidence": Decimal("0.80"),
                    "reason": "重复信号应被约束阻止。",
                    "expires_at": datetime(2026, 5, 15, 15, 0, tzinfo=UTC) + timedelta(days=5),
                }
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
