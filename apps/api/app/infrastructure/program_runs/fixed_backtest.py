"""回测 ProgramRun 的登记、原生制品引用及源权限复核。"""

import json
from uuid import UUID

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionRecord,
    submit_execution,
)
from app.application.quant_gateway import QuantGatewayInputError
from app.core.config import get_settings
from app.core.time import now_china
from app.domain.execution_identity import canonical
from app.domain.fixed_backtest import (
    OPERATION,
    REAL_MARKET_ITEM,
    REAL_MARKET_POLICY,
    FixedBacktestCreate,
    FixedBacktestInput,
    FixedBacktestSubmission,
    RealMarketOption,
    RealMarketSource,
)
from app.domain.program_run import ProgramRunStatus
from app.domain.strategy_runs import NATIVE_LIMIT, StrategyRunInput
from app.domain.strategy_runs import OPERATION as STRATEGY_OPERATION
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import ManagedResults, ResultUnavailable
from app.infrastructure.program_runs.strategy import require_strategy_access
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models.fixed_data import FixedDataAccessReference


def matching_market_refs(owner: str) -> Select[tuple[FixedDataAccessReference]]:
    return select(FixedDataAccessReference).where(
        FixedDataAccessReference.item_code == REAL_MARKET_ITEM,
        or_(
            FixedDataAccessReference.owner_subject == f"user:{owner}",
            FixedDataAccessReference.shared.is_(True),
        ),
    )


def read_market_source(reference: FixedDataAccessReference) -> RealMarketSource:
    source = RealMarketSource.model_validate_json(reference.input_versions_json or "")
    if source.execution != reference.version_id:
        raise ValueError("归档行情登记的标准执行版本已变化。")
    return source


def market_reference(
    db: Session, owner: str, reference_id: UUID
) -> tuple[FixedDataAccessReference, RealMarketSource]:
    ref = db.scalar(
        matching_market_refs(owner).where(FixedDataAccessReference.id == str(reference_id))
    )
    if ref is None:
        raise ExecutionForbiddenError("归档行情引用不存在或不可用。")
    try:
        return ref, read_market_source(ref)
    except ValueError as error:
        raise ExecutionForbiddenError("归档行情授权内容不完整。") from error


def list_market_references(db: Session, owner: str) -> list[RealMarketOption]:
    refs = db.scalars(
        matching_market_refs(owner)
        .order_by(FixedDataAccessReference.registered_at.desc(), FixedDataAccessReference.id)
        .limit(20)
    )
    return [
        RealMarketOption(
            reference_id=UUID(ref.id),
            label=ref.label,
            **read_market_source(ref).model_dump(include={"asset_id", "start", "end"}),
        )
        for ref in refs
    ]


def submit_fixed_backtest(
    db: Session, source: ExecutionRecord, setup: FixedBacktestCreate, key: str
) -> tuple[ExecutionRecord, bool]:
    if (
        source.run.runner.name != STRATEGY_OPERATION
        or source.run.status != ProgramRunStatus.SUCCEEDED
    ):
        raise QuantGatewayInputError("固定回测只接收已成功的策略运行。")
    require_strategy_access(db, source, execute=True)
    settings = get_settings()
    if not settings.program_run_dispatch_enabled:
        raise ExecutionEnvironmentError("当前源码环境未启用回测派发。")
    strategy = StrategyRunInput.from_json(source.input_json)
    reference = source.result_reference
    if reference is None:
        raise ResultUnavailable("策略运行缺少已登记的原生制品。")
    native = ManagedResults(settings.program_run_result_root).read(source, max_bytes=NATIVE_LIMIT)
    if native["record_hash"] != setup.expected_record_hash:
        raise QuantGatewayInputError("策略记录摘要已变化，请重新读取原生结果。")
    catalog = FixedEnvironmentCatalog()
    candidate = next(
        (entry for entry in catalog.entries() if entry["operation"] == OPERATION), None
    )
    identity = strategy.snapshot.receipt.source_identity
    if (
        candidate is None
        or not candidate["dispatch_enabled"]
        or candidate["execution_environment_id"] != identity
    ):
        raise ExecutionEnvironmentError("回测环境与策略来源身份不同或尚未准入。")
    name = strategy.snapshot.receipt.reference.name
    version = strategy.snapshot.receipt.reference.version
    gateway = get_quant_gateway()
    market = None
    if setup.market_reference_id is not None:
        grant, market_source = market_reference(db, source.run.owner_ref, setup.market_reference_id)
        if market_source.asset_id != setup.asset_id:
            raise QuantGatewayInputError("信号证券与授权归档行情不同。")
        market = gateway.freeze_backtest_market(market_source, workspace_key=grant.workspace_key)
    request_hash = gateway.prepare_fixed_backtest(
        native,
        setup,
        source_run_id=source.run.run_id,
        artifact_hash=str(reference["artifact_hash"]),
        strategy_name=name,
        strategy_version=version,
        **({"market": market} if market is not None else {}),
    )
    inputs = FixedBacktestInput(
        source_run_id=UUID(source.run.run_id),
        technical_run_id=native["run_id"],
        source_reference=reference,
        strategy_name=name,
        strategy_version=version,
        source_identity=identity,
        setup=setup,
        request_hash=request_hash,
        market=market,
        market_policy=REAL_MARKET_POLICY if market is not None else "synthetic_sse_main_v1",
    )
    return submit_execution(
        SqlExecutionRepository(db),
        catalog,
        owner=source.run.owner_ref,
        active=True,
        command=FixedBacktestSubmission(
            canonical(inputs.model_dump(mode="json")), candidate["profile_id"], key
        ),
        now=now_china(),
        queue=settings.celery_research_queue,
        storage_available=settings.program_run_result_root is not None,
        check_access=lambda record: require_backtest_access(db, record, execute=True),
    )


def require_backtest_access(db: Session, record: ExecutionRecord, *, execute: bool) -> None:
    if record.run.runner.name != OPERATION:
        return
    try:
        inputs = FixedBacktestInput.from_json(record.input_json)
        source_id = str(inputs.source_run_id)
        source = SqlExecutionRepository(db).owned(record.run.owner_ref, source_id)
        if (
            source is None
            or source_id != record.run.domain_run_ref
            or source.run.runner.name != STRATEGY_OPERATION
            or source.run.status != ProgramRunStatus.SUCCEEDED
            or source.result_reference != inputs.source_reference
            or json.loads(source.environment_json)["execution_environment_id"]
            != inputs.source_identity
            or json.loads(record.environment_json)["execution_environment_id"]
            != inputs.source_identity
        ):
            raise ValueError("固定回测的原运行或制品引用已失效。")
        require_strategy_access(db, source, execute=execute)
        if inputs.setup.market_reference_id is not None:
            _, fixed_source = market_reference(
                db, record.run.owner_ref, inputs.setup.market_reference_id
            )
            if inputs.market is None or fixed_source != inputs.market.source:
                raise ValueError("归档行情与原授权的固定版本不同。")
    except (ValueError, TypeError, KeyError) as error:
        raise ExecutionForbiddenError("固定回测的原策略运行、制品或数据来源已失效。") from error
