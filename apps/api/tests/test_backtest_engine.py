from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.backtesting.base import BacktestConfig
from app.backtesting.engine import run_backtest_engine
from app.backtesting.execution import calculate_fee
from app.db.base import Base
from app.models import (
    CorporateAction,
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
from app.services.transaction_costs import (
    DEFAULT_TRANSACTION_COSTS,
    transaction_cost_profile_by_market,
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


def seed_market(db: Session, *, lot_size: int = 100, price_limit_pct: str = "0.10") -> None:
    market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
    exchange = Exchange(code="SSE", market=market, name="Shanghai Stock Exchange")
    db.add_all(
        [
            market,
            exchange,
            Instrument(
                market=market,
                exchange=exchange,
                symbol="600000.SS",
                name="浦发银行",
                instrument_type="stock",
                lot_size=lot_size,
                tick_size="0.01",
                listing_status="listed",
            ),
            MarketRule(
                market=market,
                exchange=exchange,
                rule_code="CN_A_MAIN_PRICE_LIMIT",
                effective_from=date(2026, 1, 1),
                effective_to=None,
                rules={"price_limit_pct": price_limit_pct, "t_plus": 1},
            ),
        ]
    )
    for index in range(6):
        db.add(
            MarketCalendar(
                market=market,
                trade_date=date(2026, 5, 11) + timedelta(days=index),
                is_open=True,
                note="regular trading day",
            )
        )
    db.flush()


def seed_strategy_version(db: Session) -> StrategyVersion:
    strategy = Strategy(
        code="simple_momentum",
        name="简单动量",
        description="基于收盘价窗口涨跌幅生成信号。",
    )
    version = StrategyVersion(
        strategy=strategy,
        version="v1",
        parameters={"lookback": 3, "threshold": "0.03"},
        description="固定参数快照。",
    )
    db.add(strategy)
    db.flush()
    return version


def seed_strategy_run(db: Session, strategy_version: StrategyVersion) -> StrategyRun:
    run = StrategyRun(
        strategy_version=strategy_version,
        run_type="manual",
        status="completed",
        universe={"market": "CN", "symbols": ["600000.SS"]},
        start_date=date(2026, 5, 11),
        end_date=date(2026, 5, 16),
        started_at=datetime(2026, 5, 16, 9, 0, tzinfo=UTC),
        finished_at=datetime(2026, 5, 16, 9, 1, tzinfo=UTC),
        message="fixture",
    )
    db.add(run)
    db.flush()
    return run


def seed_provider(db: Session) -> DataProviderRecord:
    provider = DataProviderRecord(
        code="backtest-fixture",
        name="回测测试数据",
        provider_type="fixture",
        config={},
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


def add_bar(
    db: Session,
    *,
    provider: DataProviderRecord,
    trade_date: date,
    open_price: str,
    close_price: str,
    symbol: str = "600000.SS",
) -> None:
    open_decimal = Decimal(open_price)
    close_decimal = Decimal(close_price)
    db.add(
        DailyBarRecord(
            provider=provider,
            market="CN",
            symbol=symbol,
            trade_date=trade_date,
            open=open_decimal,
            high=max(open_decimal, close_decimal),
            low=min(open_decimal, close_decimal),
            close=close_decimal,
            volume=1000,
            amount=close_decimal * Decimal("1000"),
        )
    )


def add_signal(
    db: Session,
    *,
    strategy_version: StrategyVersion,
    strategy_run: StrategyRun,
    signal_date: date,
    direction: str,
    signal_type: str = "strategy_signal",
    reason: str = "fixture signal",
) -> Signal:
    signal = Signal(
        strategy_version=strategy_version,
        strategy_run=strategy_run,
        market="CN",
        symbol="600000.SS",
        signal_date=signal_date,
        signal_type=signal_type,
        direction=direction,
        confidence=Decimal("1.0000"),
        status="active",
        reason=reason,
        expires_at=datetime.combine(signal_date + timedelta(days=5), datetime.min.time()),
        details={},
    )
    db.add(signal)
    db.flush()
    return signal


def make_config(*, initial_cash: str = "100000.00") -> BacktestConfig:
    return BacktestConfig(
        market="CN",
        symbols=["600000.SS"],
        start_date=date(2026, 5, 11),
        end_date=date(2026, 5, 16),
        initial_cash=Decimal(initial_cash),
        fee_model={"commission_bps": "2.5", "min_fee": "5.00"},
        slippage_model={"slippage_bps": "5.0"},
    )


def test_backtest_fee_calculation_accepts_same_v2_profile_as_order_engine() -> None:
    profile = transaction_cost_profile_by_market(DEFAULT_TRANSACTION_COSTS)["US"]

    fee = calculate_fee(
        Decimal("2000000"),
        profile,
        side="sell",
        quantity=Decimal("100000"),
    )

    assert fee == Decimal("50.9900")


def test_buy_signal_executes_at_next_trade_day_open_with_fee_and_slippage() -> None:
    with build_session() as db:
        seed_market(db)
        provider = seed_provider(db)
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 11),
            open_price="10.00",
            close_price="10.00",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 12),
            open_price="10.00",
            close_price="10.20",
        )
        strategy_version = seed_strategy_version(db)
        run = seed_strategy_run(db, strategy_version)
        signal = add_signal(
            db,
            strategy_version=strategy_version,
            strategy_run=run,
            signal_date=date(2026, 5, 11),
            direction="buy",
        )

        result = run_backtest_engine(db, strategy_version, make_config(initial_cash="2000.00"))

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.signal_id == signal.id
    assert trade.side == "buy"
    assert trade.trade_date == date(2026, 5, 12)
    assert trade.price == Decimal("10.0000")
    assert trade.quantity == 100
    assert trade.gross_amount == Decimal("1000.0000")
    assert trade.fee == Decimal("5.0000")
    assert trade.slippage == Decimal("0.5000")
    assert trade.net_amount == Decimal("1005.5000")
    assert result.final_cash == Decimal("994.5000")


def test_buy_quantity_rounds_down_to_instrument_lot_size() -> None:
    with build_session() as db:
        seed_market(db, lot_size=200)
        provider = seed_provider(db)
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 11),
            open_price="10.00",
            close_price="10.00",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 12),
            open_price="10.00",
            close_price="10.20",
        )
        strategy_version = seed_strategy_version(db)
        run = seed_strategy_run(db, strategy_version)
        add_signal(
            db,
            strategy_version=strategy_version,
            strategy_run=run,
            signal_date=date(2026, 5, 11),
            direction="buy",
        )

        result = run_backtest_engine(db, strategy_version, make_config(initial_cash="3500.00"))

    assert len(result.trades) == 1
    assert result.trades[0].quantity == 200
    assert result.trades[0].net_amount == Decimal("2006.0000")


def test_cn_t_plus_one_prevents_selling_position_bought_on_same_trade_day() -> None:
    with build_session() as db:
        seed_market(db)
        provider = seed_provider(db)
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 11),
            open_price="10.00",
            close_price="10.00",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 12),
            open_price="10.00",
            close_price="10.20",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 13),
            open_price="10.10",
            close_price="10.30",
        )
        strategy_version = seed_strategy_version(db)
        run = seed_strategy_run(db, strategy_version)
        add_signal(
            db,
            strategy_version=strategy_version,
            strategy_run=run,
            signal_date=date(2026, 5, 11),
            direction="buy",
        )
        add_signal(
            db,
            strategy_version=strategy_version,
            strategy_run=run,
            signal_date=date(2026, 5, 11),
            direction="sell",
            signal_type="same_day_exit",
            reason="same day sell",
        )

        result = run_backtest_engine(db, strategy_version, make_config(initial_cash="2000.00"))

    assert [trade.side for trade in result.trades] == ["buy"]
    assert result.skipped_orders == [
        {
            "market": "CN",
            "symbol": "600000.SS",
            "side": "sell",
            "trade_date": "2026-05-12",
            "reason": "no_available_position",
        }
    ]


def test_price_limit_skips_blocked_buy_and_sell_orders() -> None:
    with build_session() as db:
        seed_market(db, price_limit_pct="0.10")
        provider = seed_provider(db)
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 11),
            open_price="10.00",
            close_price="10.00",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 12),
            open_price="11.00",
            close_price="11.00",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 13),
            open_price="9.90",
            close_price="9.90",
        )
        strategy_version = seed_strategy_version(db)
        run = seed_strategy_run(db, strategy_version)
        add_signal(
            db,
            strategy_version=strategy_version,
            strategy_run=run,
            signal_date=date(2026, 5, 11),
            direction="buy",
            reason="limit up buy",
        )
        add_signal(
            db,
            strategy_version=strategy_version,
            strategy_run=run,
            signal_date=date(2026, 5, 12),
            direction="sell",
            reason="limit down sell",
        )

        result = run_backtest_engine(db, strategy_version, make_config(initial_cash="2000.00"))

    assert result.trades == []
    assert result.skipped_orders == [
        {
            "market": "CN",
            "symbol": "600000.SS",
            "side": "buy",
            "trade_date": "2026-05-12",
            "reason": "price_limit_blocked",
        },
        {
            "market": "CN",
            "symbol": "600000.SS",
            "side": "sell",
            "trade_date": "2026-05-13",
            "reason": "price_limit_blocked",
        },
    ]


def test_equity_curve_values_positions_at_daily_close() -> None:
    with build_session() as db:
        seed_market(db)
        provider = seed_provider(db)
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 11),
            open_price="10.00",
            close_price="10.00",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 12),
            open_price="10.00",
            close_price="10.20",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 13),
            open_price="10.20",
            close_price="10.50",
        )
        strategy_version = seed_strategy_version(db)
        run = seed_strategy_run(db, strategy_version)
        add_signal(
            db,
            strategy_version=strategy_version,
            strategy_run=run,
            signal_date=date(2026, 5, 11),
            direction="buy",
        )

        result = run_backtest_engine(db, strategy_version, make_config(initial_cash="2000.00"))

    by_date = {point.trade_date: point for point in result.equity_points}
    assert by_date[date(2026, 5, 12)].cash == Decimal("994.5000")
    assert by_date[date(2026, 5, 12)].market_value == Decimal("1020.0000")
    assert by_date[date(2026, 5, 12)].total_equity == Decimal("2014.5000")
    assert by_date[date(2026, 5, 13)].market_value == Decimal("1050.0000")
    assert by_date[date(2026, 5, 13)].total_equity == Decimal("2044.5000")
    assert result.metrics["final_equity"] == "2044.5000"
    assert result.metrics["trade_count"] == 1


def test_raw_price_backtest_posts_corporate_action_cash_and_shares() -> None:
    with build_session() as db:
        seed_market(db)
        provider = seed_provider(db)
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 11),
            open_price="10.00",
            close_price="10.00",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 12),
            open_price="10.00",
            close_price="10.00",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 13),
            open_price="8.00",
            close_price="8.00",
        )
        add_bar(
            db,
            provider=provider,
            trade_date=date(2026, 5, 14),
            open_price="8.00",
            close_price="8.00",
        )
        instrument = db.scalar(select(Instrument))
        assert instrument is not None
        db.flush()
        for bar in db.scalars(select(DailyBarRecord)):
            bar.instrument = instrument
        db.add(
            CorporateAction(
                instrument=instrument,
                action_type="dividend_and_stock",
                provider_code="tushare",
                source_event_id="600000.SS-2026",
                source_hash="e" * 64,
                ex_date=date(2026, 5, 13),
                record_date=date(2026, 5, 12),
                payable_date=date(2026, 5, 14),
                effective_at=datetime(2026, 5, 13, tzinfo=UTC),
                known_at=datetime(2026, 5, 11, tzinfo=UTC),
                ingested_at=datetime(2026, 5, 11, tzinfo=UTC),
                status="implemented",
                terms={
                    "cash_dividend_before_tax_per_share": "0.10",
                    "cash_dividend_after_tax_per_share": "0.08",
                    "stock_dividend_per_share": "0.20",
                    "listing_date": "2026-05-14",
                },
            )
        )
        strategy_version = seed_strategy_version(db)
        run = seed_strategy_run(db, strategy_version)
        add_signal(
            db,
            strategy_version=strategy_version,
            strategy_run=run,
            signal_date=date(2026, 5, 11),
            direction="buy",
        )

        result = run_backtest_engine(
            db,
            strategy_version,
            make_config(initial_cash="2000.00"),
        )

    assert result.final_cash == Decimal("1002.5000")
    assert result.final_holdings["600000.SS"]["quantity"] == 120
    assert result.metrics["final_equity"] == "1962.5000"
    assert result.metrics["price_adjustment_mode"] == "raw"
    assert result.metrics["corporate_action_policy"] == (
        "raw-corporate-action-ledger-v1"
    )
    assert result.metrics["ending_corporate_action_receivable"] == "0.0000"
