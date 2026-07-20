from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BacktestReport, BacktestRun
from app.schemas.backtest import BacktestReportRead, BacktestRunRead


def load_reports_for_runs(db: Session, runs: list[BacktestRun]) -> list[BacktestReport]:
    if not runs:
        return []
    ids = [run.id for run in runs]
    return list(db.scalars(select(BacktestReport).where(BacktestReport.backtest_run_id.in_(ids))))


def backtest_run_to_read(
    run: BacktestRun,
    report: BacktestReport | None,
) -> BacktestRunRead:
    strategy_version = run.strategy_version
    return BacktestRunRead(
        id=run.id,
        strategy_version_id=run.strategy_version_id,
        strategy_code=strategy_version.strategy.code,
        strategy_version=strategy_version.version,
        name=run.name,
        status=run.status,
        market=run.market,
        universe=run.universe,
        start_date=run.start_date,
        end_date=run.end_date,
        initial_cash=run.initial_cash,
        cash=run.cash,
        holdings=run.holdings,
        parameters=run.parameters,
        fee_model=run.fee_model,
        slippage_model=run.slippage_model,
        rule_snapshot=run.rule_snapshot,
        started_at=run.started_at,
        finished_at=run.finished_at,
        message=run.message,
        created_at=run.created_at,
        report=BacktestReportRead.model_validate(report) if report is not None else None,
    )
