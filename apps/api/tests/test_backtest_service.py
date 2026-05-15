from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import (
    BacktestEquityPoint,
    BacktestReport,
    BacktestRun,
    BacktestTrade,
    DailyBarRecord,
    DataProviderRecord,
    Exchange,
    Instrument,
    Market,
    MarketCalendar,
    MarketRule,
    Signal,
    Strategy,
    StrategyRun,
    StrategyVersion,
)
from app.services import backtests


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


def seed_fixture(db: Session, *, with_signal: bool) -> StrategyVersion:
    market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
    exchange = Exchange(code="SSE", market=market, name="Shanghai Stock Exchange")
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
    rule = MarketRule(
        market=market,
        exchange=exchange,
        rule_code="CN_A_MAIN_PRICE_LIMIT",
        effective_from=date(2026, 1, 1),
        effective_to=None,
        rules={"price_limit_pct": "0.10", "t_plus": 1},
    )
    provider = DataProviderRecord(
        code="backtest-service-fixture",
        name="回测服务测试数据",
        provider_type="fixture",
        config={},
        is_active=True,
    )
    strategy = Strategy(
        code="simple_momentum",
        name="简单动量",
        description="基于收盘价窗口涨跌幅生成信号。",
    )
    strategy_version = StrategyVersion(
        strategy=strategy,
        version="v1",
        parameters={"lookback": 3, "threshold": "0.03"},
        description="固定参数快照。",
    )
    db.add_all([market, exchange, instrument, rule, provider, strategy])
    for index in range(4):
        trade_date = date(2026, 5, 11) + timedelta(days=index)
        db.add(MarketCalendar(market=market, trade_date=trade_date, is_open=True))
    add_bar(db, provider=provider, trade_date=date(2026, 5, 11), close_price="10.00")
    add_bar(db, provider=provider, trade_date=date(2026, 5, 12), close_price="10.20")
    add_bar(db, provider=provider, trade_date=date(2026, 5, 13), close_price="10.50")
    add_bar(db, provider=provider, trade_date=date(2026, 5, 14), close_price="10.60")
    db.flush()
    if with_signal:
        run = StrategyRun(
            strategy_version=strategy_version,
            run_type="manual",
            status="completed",
            universe={"market": "CN", "symbols": ["600000.SS"]},
            start_date=date(2026, 5, 11),
            end_date=date(2026, 5, 14),
            started_at=datetime(2026, 5, 14, 9, 0, tzinfo=UTC),
            finished_at=datetime(2026, 5, 14, 9, 1, tzinfo=UTC),
            message="fixture",
        )
        db.add(
            Signal(
                strategy_version=strategy_version,
                strategy_run=run,
                market="CN",
                symbol="600000.SS",
                signal_date=date(2026, 5, 11),
                signal_type="strategy_signal",
                direction="buy",
                confidence=Decimal("1.0000"),
                status="active",
                reason="fixture buy",
                expires_at=datetime(2026, 5, 16, 15, 0, tzinfo=UTC),
                details={},
            )
        )
    db.flush()
    return strategy_version


def add_bar(
    db: Session,
    *,
    provider: DataProviderRecord,
    trade_date: date,
    close_price: str,
) -> None:
    close = Decimal(close_price)
    db.add(
        DailyBarRecord(
            provider=provider,
            market="CN",
            symbol="600000.SS",
            trade_date=trade_date,
            open=close,
            high=close,
            low=close,
            close=close,
            volume=1000,
            amount=close * Decimal("1000"),
        )
    )


def test_run_backtest_creates_completed_run_equity_trades_and_report() -> None:
    with build_session() as db:
        seed_fixture(db, with_signal=True)

        run = backtests.run_backtest(
            db,
            strategy_code="simple_momentum",
            version="v1",
            market="CN",
            symbols=["600000.SS"],
            start_date=date(2026, 5, 11),
            end_date=date(2026, 5, 14),
            initial_cash=Decimal("2000.00"),
            fee_model={"commission_bps": "2.5", "min_fee": "5.00"},
            slippage_model={"slippage_bps": "5.0"},
        )
        db.commit()

        stored = db.get(BacktestRun, run.id)
        equity_points = list(db.scalars(select(BacktestEquityPoint)))
        trades = list(db.scalars(select(BacktestTrade)))
        report = db.scalar(select(BacktestReport).where(BacktestReport.backtest_run_id == run.id))

    assert stored is not None
    assert stored.status == "completed"
    assert stored.cash == Decimal("974.4900")
    assert stored.holdings == {"600000.SS": {"quantity": 100}}
    assert len(equity_points) == 4
    assert len(trades) == 1
    assert report is not None
    assert report.metrics["trade_count"] == 1
    assert report.metrics["final_equity"] == "2034.4900"


def test_run_backtest_with_no_signals_still_creates_zero_trade_report() -> None:
    with build_session() as db:
        seed_fixture(db, with_signal=False)

        run = backtests.run_backtest(
            db,
            strategy_code="simple_momentum",
            version="v1",
            market="CN",
            symbols=["600000.SS"],
            start_date=date(2026, 5, 11),
            end_date=date(2026, 5, 14),
            initial_cash=Decimal("2000.00"),
            fee_model={"commission_bps": "2.5", "min_fee": "5.00"},
            slippage_model={"slippage_bps": "5.0"},
        )
        db.commit()

        report = db.scalar(select(BacktestReport).where(BacktestReport.backtest_run_id == run.id))
        trades = list(db.scalars(select(BacktestTrade)))

    assert run.status == "completed"
    assert trades == []
    assert report is not None
    assert report.metrics["trade_count"] == 0
    assert report.metrics["final_equity"] == "2000.0000"


def test_run_backtest_failure_saves_failed_status_and_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with build_session() as db:
        seed_fixture(db, with_signal=True)

        def raise_engine_error(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError("engine exploded")

        monkeypatch.setattr(backtests, "run_backtest_engine", raise_engine_error)

        with pytest.raises(RuntimeError, match="engine exploded"):
            backtests.run_backtest(
                db,
                strategy_code="simple_momentum",
                version="v1",
                market="CN",
                symbols=["600000.SS"],
                start_date=date(2026, 5, 11),
                end_date=date(2026, 5, 14),
                initial_cash=Decimal("2000.00"),
                fee_model={"commission_bps": "2.5", "min_fee": "5.00"},
                slippage_model={"slippage_bps": "5.0"},
            )
        db.commit()

        run = db.scalar(select(BacktestRun))

    assert run is not None
    assert run.status == "failed"
    assert run.message == "engine exploded"
