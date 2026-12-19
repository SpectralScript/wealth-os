"""沿用原 ProgramRun 的授权约束和公开结果读取交付固定引用。"""

from datetime import datetime, time, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.application.program_runs import ExecutionNotFoundError, ExecutionRecord, query_execution
from app.application.research_projects import ResearchResultUnavailable
from app.core.config import get_settings
from app.domain.execution_identity import content_hash
from app.domain.fixed_backtest import OPERATION as BACKTEST_OPERATION
from app.domain.fixed_backtest import REAL_MARKET_POLICY, FixedBacktestInput
from app.domain.research_judgments import CHINA
from app.domain.research_projects import QUANT_OPERATIONS, ResearchResultIdentity
from app.domain.research_validation import ResearchBacktestTrace
from app.domain.strategy_runs import OPERATION as STRATEGY_OPERATION
from app.domain.strategy_runs import StrategyRunInput
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import (
    ManagedResults,
    ResultTooLarge,
    ResultUnavailable,
)
from app.infrastructure.program_runs.strategy import require_run_result_access
from app.infrastructure.wealth_quant.fixed_backtest import return_distribution
from app.infrastructure.wealth_quant.strategy_certification import archive_certification


def inspect_result(
    db: Session,
    owner: str,
    run_id: str,
    verify: bool,
) -> ResearchResultIdentity:
    repository = SqlExecutionRepository(db)
    record = query_execution(repository, owner=owner, active=True, run_id=run_id)
    run, reference = record.run, record.result_reference
    if (
        run.runner.name not in QUANT_OPERATIONS
        or run.status.value != "SUCCEEDED"
        or run.finished_at is None
        or not reference
    ):
        raise ExecutionNotFoundError("该运行没有可引用的因子、策略或回测原生结果。")
    require_run_result_access(db, record)
    try:
        identity = ResearchResultIdentity.model_validate(
            {
                "operation": run.runner.name,
                "artifact_hash": reference.get("artifact_hash"),
                "known_at": run.finished_at,
            }
        )
        if verify:
            native = ManagedResults(get_settings().program_run_result_root).read(
                record, max_bytes=32768
            )
            if run.runner.name == BACKTEST_OPERATION:
                identity.backtest = _backtest_trace(repository, owner, record, native)
        return identity
    except (
        ValueError,
        ArithmeticError,
        ImportError,
        KeyError,
        OSError,
        IsolationUnavailable,
        ResultUnavailable,
        ResultTooLarge,
    ) as error:
        raise ResearchResultUnavailable("无法验真原生结果，请到运行控制台核对。") from error


def _backtest_trace(
    repository: SqlExecutionRepository, owner: str, record: ExecutionRecord, native: dict[str, Any]
) -> ResearchBacktestTrace:
    inputs = FixedBacktestInput.from_json(record.input_json)
    upstream = repository.owned(owner, str(inputs.source_run_id))
    if (
        upstream is None
        or upstream.run.runner.name != STRATEGY_OPERATION
        or upstream.run.finished_at is None
    ):
        raise ValueError("固定回测缺少原信号运行的固定输入或完成时间。")
    strategy = StrategyRunInput.from_json(upstream.input_json)
    market = inputs.market
    if market is not None:
        start, end = market.source.start, market.source.end
        first_session = market.bars[0].trade_date
        open_time = time.fromisoformat(market.open_time)
    else:
        first_session = start = inputs.setup.bars[0].trade_date
        end = inputs.setup.bars[-1].trade_date + timedelta(days=1)
        open_time = time(9, 30)
    daily, closed_trades = archive_certification(native) if market is not None else ({}, ())
    return ResearchBacktestTrace.model_validate(
        {
            "strategy_version_id": strategy.plan.strategy_version_id,
            "strategy_artifact_id": strategy.snapshot.artifact_id,
            "parameters_hash": "sha256:" + content_hash(strategy.snapshot.parameters),
            "market_policy": inputs.market_policy,
            "start": start,
            "end": end,
            "strategy_run_created_at": upstream.run.created_at,
            "strategy_run_finished_at": upstream.run.finished_at,
            "signal_generated_at": native["execution_policy"]["rule_policy"]["known_at"],
            "first_session_open_at": datetime.combine(first_session, open_time, CHINA),
            "asset_id": inputs.setup.asset_id,
            "daily_certification": daily,
            "closed_trades": closed_trades,
            "initial_cash": inputs.setup.initial_cash,
            "distribution": return_distribution(native["performance"])
            if inputs.market_policy == REAL_MARKET_POLICY
            else None,
        }
    )
