from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import (
    BacktestEquityPoint,
    BacktestReport,
    BacktestRun,
    BacktestTrade,
    Strategy,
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


def create_strategy_version(db: Session) -> StrategyVersion:
    strategy = Strategy(
        code="simple_momentum",
        name="简单动量",
        description="基于收盘价窗口涨跌幅生成信号。",
    )
    strategy_version = StrategyVersion(
        strategy=strategy,
        version="v1",
        parameters={"lookback": 3, "threshold": "0.03", "expires_days": 5},
        description="固定参数快照。",
    )
    db.add(strategy)
    db.flush()
    return strategy_version


def create_backtest_run(db: Session, strategy_version: StrategyVersion) -> BacktestRun:
    run = BacktestRun(
        strategy_version=strategy_version,
        name="简单动量 2026-05 回测",
        status="completed",
        market="CN",
        universe={"symbols": ["600000.SS"]},
        start_date=date(2026, 5, 11),
        end_date=date(2026, 5, 15),
        initial_cash=Decimal("100000.00"),
        cash=Decimal("97321.50"),
        holdings={"600000.SS": {"quantity": 200, "available_quantity": 200}},
        parameters={"lookback": 3, "threshold": "0.03"},
        fee_model={"commission_bps": "2.5", "min_fee": "5.00"},
        slippage_model={"slippage_bps": "5.0"},
        rule_snapshot={"lot_size": 100, "price_limit_pct": "0.10"},
    )
    db.add(run)
    db.flush()
    return run


def test_backtest_equity_point_is_unique_by_run_and_trade_date() -> None:
    with build_session() as db:
        strategy_version = create_strategy_version(db)
        run = create_backtest_run(db, strategy_version)
        db.add(
            BacktestEquityPoint(
                backtest_run=run,
                trade_date=date(2026, 5, 12),
                cash=Decimal("99000.00"),
                market_value=Decimal("1200.00"),
                total_equity=Decimal("100200.00"),
                daily_return=Decimal("0.0020"),
                drawdown=Decimal("0.0000"),
                positions={"600000.SS": {"quantity": 100, "close": "12.00"}},
            )
        )
        db.commit()

        db.add(
            BacktestEquityPoint(
                backtest_run=run,
                trade_date=date(2026, 5, 12),
                cash=Decimal("98000.00"),
                market_value=Decimal("2400.00"),
                total_equity=Decimal("100400.00"),
                daily_return=Decimal("0.0040"),
                drawdown=Decimal("0.0000"),
                positions={"600000.SS": {"quantity": 200, "close": "12.00"}},
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_backtest_report_is_unique_per_run() -> None:
    with build_session() as db:
        strategy_version = create_strategy_version(db)
        run = create_backtest_run(db, strategy_version)
        db.add(
            BacktestReport(
                backtest_run=run,
                metrics={"final_equity": "100200.00", "trade_count": 1},
                summary="第一次报告。",
            )
        )
        db.commit()

        db.add(
            BacktestReport(
                backtest_run=run,
                metrics={"final_equity": "100400.00", "trade_count": 2},
                summary="同一次回测不应有第二份报告。",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_backtest_run_delete_cascades_to_children() -> None:
    with build_session() as db:
        strategy_version = create_strategy_version(db)
        run = create_backtest_run(db, strategy_version)
        db.add_all(
            [
                BacktestEquityPoint(
                    backtest_run=run,
                    trade_date=date(2026, 5, 12),
                    cash=Decimal("99000.00"),
                    market_value=Decimal("1200.00"),
                    total_equity=Decimal("100200.00"),
                    daily_return=Decimal("0.0020"),
                    drawdown=Decimal("0.0000"),
                    positions={"600000.SS": {"quantity": 100, "close": "12.00"}},
                ),
                BacktestTrade(
                    backtest_run=run,
                    market="CN",
                    symbol="600000.SS",
                    side="buy",
                    trade_date=date(2026, 5, 12),
                    price=Decimal("12.00"),
                    quantity=100,
                    gross_amount=Decimal("1200.00"),
                    fee=Decimal("5.00"),
                    slippage=Decimal("0.60"),
                    net_amount=Decimal("1205.60"),
                    reason="simple_momentum: buy",
                ),
                BacktestReport(
                    backtest_run=run,
                    metrics={"final_equity": "100200.00", "trade_count": 1},
                    summary="完成回测。",
                ),
            ]
        )
        db.commit()

        db.delete(run)
        db.commit()

        assert db.scalars(select(BacktestEquityPoint)).all() == []
        assert db.scalars(select(BacktestTrade)).all() == []
        assert db.scalars(select(BacktestReport)).all() == []
