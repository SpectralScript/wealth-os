import argparse
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.time import now_china
from app.db.base import Base
from app.db.session import engine_kwargs
from app.models import (
    DailyBarRecord,
    DataProviderRecord,
    Exchange,
    Instrument,
    Market,
    MarketCalendar,
    MarketRule,
    Signal,
    StrategyRun,
)
from app.services.backtests import get_backtest_report, run_backtest
from app.services.strategy_signals import get_strategy_version, seed_default_strategies


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行本地数据回测。")
    parser.add_argument("--strategy", required=True, help="策略代码，例如 simple_momentum。")
    parser.add_argument("--market", required=True, help="市场代码，例如 CN。")
    parser.add_argument(
        "--symbol",
        action="append",
        required=True,
        help="证券代码，可重复传入多个 --symbol。",
    )
    parser.add_argument("--version", default="v1", help="策略版本，默认 v1。")
    parser.add_argument("--start", required=True, help="开始日期，格式 YYYY-MM-DD。")
    parser.add_argument("--end", required=True, help="结束日期，格式 YYYY-MM-DD。")
    parser.add_argument("--initial-cash", required=True, help="初始资金。")
    parser.add_argument(
        "--database-url",
        default=None,
        help="覆盖数据库 URL；默认使用应用 DATABASE_URL。",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    database_url = args.database_url or get_settings().database_url
    start_date = date.fromisoformat(args.start)
    end_date = date.fromisoformat(args.end)
    initial_cash = Decimal(args.initial_cash)

    engine = create_engine(database_url, **engine_kwargs(database_url))
    if database_url.startswith("sqlite"):
        Base.metadata.create_all(engine)

    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    with session_local() as db:
        try:
            seed_default_strategies(db)
            ensure_cli_fixture(
                db,
                strategy_code=args.strategy,
                version=args.version,
                market_code=args.market,
                symbols=args.symbol,
                start_date=start_date,
                end_date=end_date,
            )
            run = run_backtest(
                db,
                strategy_code=args.strategy,
                version=args.version,
                market=args.market,
                symbols=args.symbol,
                start_date=start_date,
                end_date=end_date,
                initial_cash=initial_cash,
                fee_model={"commission_bps": "2.5", "min_fee": "5.00"},
                slippage_model={"slippage_bps": "5.0"},
            )
            report = get_backtest_report(db, run.id)
            db.commit()
        except Exception as exc:
            db.rollback()
            parser.exit(status=1, message=f"回测运行失败：{exc}\n")

    metrics = report.metrics if report is not None else {}
    print(
        f"strategy={args.strategy} "
        f"version={args.version} "
        f"backtest_id={run.id} "
        f"status={run.status} "
        f"final_equity={metrics.get('final_equity', '')} "
        f"trade_count={metrics.get('trade_count', '')}"
    )
    return 0


def ensure_cli_fixture(
    db: Session,
    *,
    strategy_code: str,
    version: str,
    market_code: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
) -> None:
    if market_code != "CN":
        return
    market = ensure_market(db)
    exchange = ensure_exchange(db, market)
    ensure_rule(db, market, exchange)
    ensure_calendar(db, market, start_date, end_date)
    provider = ensure_provider(db)
    for symbol in symbols:
        ensure_instrument(db, market, exchange, symbol)
        ensure_bars(db, provider, market_code, symbol, start_date, end_date)
        ensure_fixture_signal(
            db,
            strategy_code=strategy_code,
            version=version,
            market_code=market_code,
            symbol=symbol,
            signal_date=max(start_date, end_date - timedelta(days=1)),
        )
    db.flush()


def ensure_market(db: Session) -> Market:
    market = db.scalar(select(Market).where(Market.code == "CN"))
    if market is None:
        market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
        db.add(market)
        db.flush()
    return market


def ensure_exchange(db: Session, market: Market) -> Exchange:
    exchange = db.scalar(
        select(Exchange).where(Exchange.market_id == market.id, Exchange.code == "SSE")
    )
    if exchange is None:
        exchange = Exchange(code="SSE", market=market, name="Shanghai Stock Exchange")
        db.add(exchange)
        db.flush()
    return exchange


def ensure_instrument(db: Session, market: Market, exchange: Exchange, symbol: str) -> Instrument:
    instrument = db.scalar(
        select(Instrument).where(Instrument.market_id == market.id, Instrument.symbol == symbol)
    )
    if instrument is None:
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol=symbol,
            name=symbol,
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        db.add(instrument)
        db.flush()
    return instrument


def ensure_rule(db: Session, market: Market, exchange: Exchange) -> None:
    rule = db.scalar(
        select(MarketRule).where(
            MarketRule.market_id == market.id,
            MarketRule.exchange_id == exchange.id,
            MarketRule.rule_code == "CN_A_MAIN_PRICE_LIMIT",
            MarketRule.effective_from == date(2026, 1, 1),
        )
    )
    if rule is None:
        db.add(
            MarketRule(
                market=market,
                exchange=exchange,
                rule_code="CN_A_MAIN_PRICE_LIMIT",
                effective_from=date(2026, 1, 1),
                effective_to=None,
                rules={"price_limit_pct": "0.10", "t_plus": 1},
            )
        )


def ensure_calendar(db: Session, market: Market, start_date: date, end_date: date) -> None:
    current = start_date
    while current <= end_date:
        calendar = db.scalar(
            select(MarketCalendar).where(
                MarketCalendar.market_id == market.id,
                MarketCalendar.trade_date == current,
            )
        )
        if calendar is None:
            db.add(MarketCalendar(market=market, trade_date=current, is_open=True))
        current += timedelta(days=1)


def ensure_provider(db: Session) -> DataProviderRecord:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == "backtest-cli")
    )
    if provider is None:
        provider = DataProviderRecord(
            code="backtest-cli",
            name="回测 CLI 样本数据",
            provider_type="fixture",
            config={},
            is_active=True,
        )
        db.add(provider)
        db.flush()
    return provider


def ensure_bars(
    db: Session,
    provider: DataProviderRecord,
    market_code: str,
    symbol: str,
    start_date: date,
    end_date: date,
) -> None:
    current = start_date
    index = 0
    while current <= end_date:
        existing = db.scalar(
            select(DailyBarRecord).where(
                DailyBarRecord.market == market_code,
                DailyBarRecord.symbol == symbol,
                DailyBarRecord.trade_date == current,
            )
        )
        if existing is None:
            close = Decimal("10.00") + (Decimal(index) * Decimal("0.20"))
            db.add(
                DailyBarRecord(
                    provider=provider,
                    market=market_code,
                    symbol=symbol,
                    trade_date=current,
                    open=close,
                    high=close,
                    low=close,
                    close=close,
                    volume=1000 + index,
                    amount=close * Decimal("1000"),
                )
            )
        current += timedelta(days=1)
        index += 1


def ensure_fixture_signal(
    db: Session,
    *,
    strategy_code: str,
    version: str,
    market_code: str,
    symbol: str,
    signal_date: date,
) -> None:
    strategy_version = get_strategy_version(db, strategy_code=strategy_code, version=version)
    run = StrategyRun(
        strategy_version=strategy_version,
        run_type="fixture_backtest",
        status="completed",
        universe={"market": market_code, "symbols": [symbol]},
        start_date=signal_date,
        end_date=signal_date,
        started_at=now_china(),
        finished_at=now_china(),
        message="fixture signal for CLI backtest",
    )
    db.add(run)
    signal = db.scalar(
        select(Signal).where(
            Signal.strategy_version_id == strategy_version.id,
            Signal.market == market_code,
            Signal.symbol == symbol,
            Signal.signal_date == signal_date,
            Signal.signal_type == "strategy_signal",
        )
    )
    if signal is None:
        db.add(
            Signal(
                strategy_version=strategy_version,
                strategy_run=run,
                market=market_code,
                symbol=symbol,
                signal_date=signal_date,
                signal_type="strategy_signal",
                direction="buy",
                confidence=Decimal("1.0000"),
                status="active",
                reason="CLI fixture buy signal",
                expires_at=datetime.combine(signal_date + timedelta(days=5), datetime.min.time()),
                details={},
            )
        )
    else:
        signal.strategy_run = run
        signal.direction = "buy"
        signal.status = "active"
        signal.reason = "CLI fixture buy signal"


if __name__ == "__main__":
    raise SystemExit(main())
