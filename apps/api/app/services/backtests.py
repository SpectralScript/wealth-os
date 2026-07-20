from datetime import date
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.backtesting.base import BacktestConfig, BacktestResult
from app.backtesting.engine import run_backtest_engine
from app.core.time import now_china
from app.models import (
    BacktestEquityPoint,
    BacktestReport,
    BacktestRun,
    BacktestTrade,
    Strategy,
    StrategyVersion,
)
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
    owner_user_id: str | None = None,
) -> BacktestRun:
    strategy_version = get_strategy_version(db, strategy_code=strategy_code, version=version)
    started_at = now_china()
    run = BacktestRun(
        owner_user_id=owner_user_id,
        strategy_version=strategy_version,
        name=f"{strategy_code}@{version} {market} {start_date.isoformat()}~{end_date.isoformat()}",
        status="running",
        market=market,
        universe={"symbols": symbols},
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
                symbols=symbols,
                start_date=start_date,
                end_date=end_date,
                initial_cash=initial_cash,
                fee_model=fee_model,
                slippage_model=slippage_model,
                price_adjustment_mode=price_adjustment_mode,
            ),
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
