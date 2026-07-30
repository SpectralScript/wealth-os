from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.application.research_data import (
    ResearchDatasetReferenceError,
    load_research_corporate_actions,
    resolve_research_corporate_action_dataset_reference,
    resolve_research_dataset_reference,
)
from app.application.risk_data import RiskInstrumentReference
from app.backtesting.base import BacktestConfig, BacktestResult
from app.backtesting.engine import run_backtest_engine
from app.backtesting.python_runner import load_daily_bars_from_dataset_snapshot
from app.core.config import Settings, get_settings
from app.core.time import CHINA_TZ, now_china
from app.models import (
    BacktestEquityPoint,
    BacktestReport,
    BacktestRun,
    BacktestTrade,
    Strategy,
    StrategyVersion,
)
from app.services.market import get_instrument_by_market_symbol
from app.services.strategy_signals import get_strategy_version


def run_backtest(
    db: Session,
    *,
    strategy_code: str,
    version: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    initial_cash: Decimal,
    fee_model: dict[str, object],
    slippage_model: dict[str, object],
    price_adjustment_mode: Literal["raw"] = "raw",
    daily_bar_dataset_snapshot_id: str | None = None,
    owner_user_id: str | None = None,
    settings: Settings | None = None,
    corporate_action_dataset_snapshot_id: str | None = None,
    corporate_action_dataset_release_alias: str = "research",
) -> BacktestRun:
    strategy_version = get_strategy_version(db, strategy_code=strategy_code, version=version)
    started_at = now_china()
    normalized_symbols = [symbol.strip().upper() for symbol in symbols]
    daily_bar_reference = resolve_research_dataset_reference(
        db,
        snapshot_id=daily_bar_dataset_snapshot_id,
        release_alias="research",
        start_date=start_date,
        end_date=end_date,
        symbols=normalized_symbols,
    )
    if daily_bar_reference.snapshot_id is None:
        raise ResearchDatasetReferenceError("事件回测必须固定日线 Snapshot。")
    daily_bar_rows, daily_bar_evidence = load_daily_bars_from_dataset_snapshot(
        db,
        snapshot_id=daily_bar_reference.snapshot_id,
        market=market,
        symbols=normalized_symbols,
        start_date=start_date,
        end_date=end_date,
        settings=settings or get_settings(),
    )
    corporate_action_reference = resolve_research_corporate_action_dataset_reference(
        db,
        snapshot_id=corporate_action_dataset_snapshot_id,
        release_alias=corporate_action_dataset_release_alias,
        start_date=start_date,
        end_date=end_date,
        symbols=normalized_symbols,
    )
    instruments = []
    for symbol in normalized_symbols:
        instrument = get_instrument_by_market_symbol(
            db,
            market,
            symbol,
            as_of=end_date,
        )
        if instrument is None and corporate_action_reference.snapshot_id is None:
            instrument = get_instrument_by_market_symbol(db, market, symbol)
        if instrument is None:
            raise ValueError(f"研究事件回测无法解析永久证券身份：{market}/{symbol}")
        instruments.append(instrument)
    known_at_lte = datetime.combine(end_date, time.max, tzinfo=CHINA_TZ)
    corporate_action_rows, corporate_action_evidence = load_research_corporate_actions(
        db,
        snapshot_id=corporate_action_reference.snapshot_id,
        instruments=[
            RiskInstrumentReference(
                instrument_id=instrument.id,
                market=instrument.market.code,
                symbol=instrument.symbol,
            )
            for instrument in instruments
        ],
        start_date=start_date,
        end_date=end_date,
        known_at_lte=known_at_lte,
        settings=settings or get_settings(),
    )
    frozen_corporate_action_evidence = {
        **corporate_action_reference.query_summary,
        **corporate_action_evidence,
        "usage_role": "raw_event_backtest_ledger",
    }
    run = BacktestRun(
        owner_user_id=owner_user_id,
        strategy_version=strategy_version,
        name=f"{strategy_code}@{version} {market} {start_date.isoformat()}~{end_date.isoformat()}",
        status="running",
        market=market,
        universe={"symbols": normalized_symbols},
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        cash=initial_cash,
        holdings={},
        parameters=dict(strategy_version.parameters),
        fee_model=fee_model,
        slippage_model=slippage_model,
        rule_snapshot={
            "engine": "deterministic_v1",
            "price_adjustment_mode": price_adjustment_mode,
            "corporate_action_policy": "raw-corporate-action-ledger-v1",
            "corporate_action_dataset": frozen_corporate_action_evidence,
            "daily_bar_dataset": {
                **daily_bar_reference.query_summary,
                **daily_bar_evidence,
            },
        },
        started_at=started_at,
    )
    db.add(run)
    db.flush()

    try:
        result = run_backtest_engine(
            db,
            strategy_version,
            BacktestConfig(
                market=market,
                symbols=normalized_symbols,
                start_date=start_date,
                end_date=end_date,
                initial_cash=initial_cash,
                fee_model=fee_model,
                slippage_model=slippage_model,
                price_adjustment_mode=price_adjustment_mode,
            ),
            corporate_action_rows=corporate_action_rows,
            daily_bar_rows=daily_bar_rows,
        )
        run.status = "completed"
        run.cash = result.final_cash
        run.holdings = result.final_holdings
        run.finished_at = now_china()
        run.message = result.summary
        persist_result(db, run=run, result=result)
        db.flush()
        return run
    except Exception as exc:
        run.status = "failed"
        run.finished_at = now_china()
        run.message = str(exc)
        db.flush()
        raise


def persist_result(db: Session, *, run: BacktestRun, result: BacktestResult) -> None:
    for point in result.equity_points:
        db.add(
            BacktestEquityPoint(
                backtest_run=run,
                trade_date=point.trade_date,
                cash=point.cash,
                market_value=point.market_value,
                total_equity=point.total_equity,
                daily_return=point.daily_return,
                drawdown=point.drawdown,
                positions=point.positions,
            )
        )
    for trade in result.trades:
        db.add(
            BacktestTrade(
                backtest_run=run,
                market=trade.market,
                symbol=trade.symbol,
                side=trade.side,
                trade_date=trade.trade_date,
                price=trade.price,
                quantity=trade.quantity,
                gross_amount=trade.gross_amount,
                fee=trade.fee,
                slippage=trade.slippage,
                net_amount=trade.net_amount,
                reason=trade.reason,
                signal_id=trade.signal_id,
            )
        )
    db.add(
        BacktestReport(
            backtest_run=run,
            metrics=result.metrics,
            summary=result.summary,
        )
    )


def list_backtests(db: Session, filters: dict[str, Any] | None = None) -> list[BacktestRun]:
    filters = filters or {}
    statement = (
        select(BacktestRun).join(BacktestRun.strategy_version).join(StrategyVersion.strategy)
    )
    statement = apply_backtest_filters(statement, filters)
    owner_user_id = filters.get("owner_user_id")
    if isinstance(owner_user_id, str) and owner_user_id:
        statement = statement.where(
            or_(
                BacktestRun.owner_user_id == owner_user_id,
                BacktestRun.owner_user_id.is_(None),
            )
        )
    limit = parse_int_filter(filters, "limit", default=50)
    offset = parse_int_filter(filters, "offset", default=0)
    return list(
        db.scalars(statement.order_by(BacktestRun.created_at.desc()).offset(offset).limit(limit))
    )


def get_backtest(
    db: Session,
    backtest_id: str,
    *,
    owner_user_id: str | None = None,
) -> BacktestRun | None:
    statement = select(BacktestRun).where(BacktestRun.id == backtest_id)
    if owner_user_id is not None:
        statement = statement.where(
            or_(
                BacktestRun.owner_user_id == owner_user_id,
                BacktestRun.owner_user_id.is_(None),
            )
        )
    return db.scalar(statement)


def list_backtest_equity(db: Session, backtest_id: str) -> list[BacktestEquityPoint]:
    return list(
        db.scalars(
            select(BacktestEquityPoint)
            .where(BacktestEquityPoint.backtest_run_id == backtest_id)
            .order_by(BacktestEquityPoint.trade_date)
        )
    )


def list_backtest_trades(db: Session, backtest_id: str) -> list[BacktestTrade]:
    return list(
        db.scalars(
            select(BacktestTrade)
            .where(BacktestTrade.backtest_run_id == backtest_id)
            .order_by(BacktestTrade.trade_date, BacktestTrade.created_at)
        )
    )


def get_backtest_report(db: Session, backtest_id: str) -> BacktestReport | None:
    return db.scalar(select(BacktestReport).where(BacktestReport.backtest_run_id == backtest_id))


def apply_backtest_filters(
    statement: Select[tuple[BacktestRun]],
    filters: dict[str, Any],
) -> Select[tuple[BacktestRun]]:
    strategy_code = filters.get("strategy_code")
    if isinstance(strategy_code, str) and strategy_code:
        statement = statement.where(Strategy.code == strategy_code)
    status = filters.get("status")
    if isinstance(status, str) and status:
        statement = statement.where(BacktestRun.status == status)
    return statement


def parse_int_filter(filters: dict[str, Any], key: str, *, default: int) -> int:
    value = filters.get(key, default)
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return max(value, 0)
    if isinstance(value, str):
        try:
            return max(int(value), 0)
        except ValueError:
            return default
    return default
