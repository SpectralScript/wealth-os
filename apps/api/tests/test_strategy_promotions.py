from __future__ import annotations

import hashlib
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.backtesting.python_runner import (
    PythonDailyBar,
    PythonDataDependency,
    PythonResearchSnapshot,
)
from app.backtesting.strategy_validation import (
    run_python_strategy_validation_from_snapshot,
)
from app.backtesting.vectorized_scan import (
    run_python_vectorized_parameter_scan_from_snapshot,
)
from app.core.time import now_china
from app.db.base import Base
from app.jobs.types import JobType
from app.models import (
    JobRun,
    ResearchRun,
    Strategy,
    StrategyHealthCheck,
    StrategyVersionPromotion,
    User,
)
from app.services.research_runs import review_research_run
from app.services.strategy_lifecycle import run_scheduled_strategy_health_scan
from app.services.strategy_promotions import (
    StrategyPromotionError,
    promote_strategy_version,
    validate_active_strategy_promotion,
)

PROMOTABLE_STRATEGY = """
import pandas as pd
from wealthquant import (
    order_target_percent,
    parameter,
    run_daily,
    set_benchmark,
    set_commission,
    set_slippage,
)

SYMBOL = "600000.SS"

def initialize(context):
    set_benchmark("000300.SH")
    set_commission(commission_bps=5, min_fee=5)
    set_slippage(slippage_bps=5)
    run_daily(rebalance, time="close")

def rebalance(context):
    order_target_percent(
        SYMBOL,
        parameter("target_weight", 0.5),
        reason="promotion_target",
    )

def handle_data(context, data):
    pass

def build_target_weights(data, parameters):
    close = data[SYMBOL]["close"]
    target = float(parameters.get("target_weight", 0.5))
    return pd.DataFrame({SYMBOL: target}, index=close.index)
"""


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    return sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )()


def build_snapshot() -> PythonResearchSnapshot:
    start = date(2025, 1, 1)
    stock: list[PythonDailyBar] = []
    benchmark: list[PythonDailyBar] = []
    stock_price = Decimal("10")
    benchmark_price = Decimal("10")
    for offset in range(120):
        trade_date = start + timedelta(days=offset)
        stock_price *= Decimal("1.003")
        benchmark_price *= Decimal("1.001")
        stock.append(daily_bar(trade_date, stock_price, "stock-1"))
        benchmark.append(daily_bar(trade_date, benchmark_price, "benchmark-1"))
    return PythonResearchSnapshot(
        bars_by_symbol={
            "600000.SS": stock,
            "000300.SH": benchmark,
        },
        instrument_ids_by_symbol={
            "600000.SS": "stock-1",
            "000300.SH": "benchmark-1",
        },
        data_dependencies=[
            PythonDataDependency(
                data_item_code="cn_a_daily_bars",
                status="ready",
                record_count=120,
                latest_observed_at=stock[-1].trade_date.isoformat(),
                coverage={"by_symbol": {"600000.SS": 120}},
                message="晋级测试行情已就绪。",
            )
        ],
    )


def daily_bar(
    trade_date: date,
    price: Decimal,
    instrument_id: str,
) -> PythonDailyBar:
    return PythonDailyBar(
        instrument_id=instrument_id,
        trade_date=trade_date,
        open=price,
        high=price,
        low=price,
        close=price,
        volume=1_000_000,
        amount=Decimal("10000000"),
    )


def test_strategy_promotion_binds_both_evidence_paths_and_revokes_on_reopen() -> None:
    snapshot = build_snapshot()
    vectorized = run_python_vectorized_parameter_scan_from_snapshot(
        name="晋级双路径扫描",
        code=PROMOTABLE_STRATEGY,
        market="CN",
        symbols=["600000.SS"],
        start_date=date(2025, 1, 1),
        end_date=date(2025, 4, 30),
        initial_cash=Decimal("100000"),
        data_items=["cn_a_daily_bars"],
        parameters={},
        parameter_grid={"target_weight": [Decimal("0.5"), Decimal("0.8")]},
        sort_metric="total_return",
        shortlist_size=2,
        snapshot=snapshot,
    )
    validation = run_python_strategy_validation_from_snapshot(
        name="晋级样本外验收",
        code=PROMOTABLE_STRATEGY,
        market="CN",
        symbols=["600000.SS"],
        start_date=date(2025, 1, 1),
        end_date=date(2025, 4, 30),
        initial_cash=Decimal("100000"),
        data_items=["cn_a_daily_bars"],
        parameters={},
        parameter_grid={"target_weight": [Decimal("0.5"), Decimal("0.8")]},
        sort_metric="total_return",
        training_days=60,
        test_days=20,
        step_days=20,
        minimum_folds=3,
        anchored_training=False,
        cost_multipliers=[Decimal("1"), Decimal("1.5"), Decimal("2")],
        snapshot=snapshot,
    )

    with build_session() as db:
        user = User(
            email="strategy-promotion@example.com",
            display_name="策略晋级用户",
            password_hash="hashed-password",
        )
        db.add(user)
        db.flush()
        exploration_run = persist_test_research_run(
            db,
            user=user,
            job_type=JobType.PYTHON_VECTORIZED_SCAN,
            result=vectorized.model_dump(mode="json"),
            quality_status="review",
            policy_version="personal-medium-low-frequency-vectorized-scan-v1",
        )
        validation_run = persist_test_research_run(
            db,
            user=user,
            job_type=JobType.PYTHON_STRATEGY_VALIDATION,
            result=validation.model_dump(mode="json"),
            quality_status="ready",
            policy_version="personal-medium-low-frequency-validation-v2",
        )

        promotion = promote_strategy_version(
            db,
            owner_user_id=user.id,
            validation_run=validation_run,
            exploration_run_id=exploration_run.id,
            strategy_code="promoted_medium_frequency",
            strategy_name="已晋级中低频策略",
            version="1.0.0",
            note="双路径扫描与样本外成本验收均已人工复核。",
        )
        strategy = db.scalar(
            select(Strategy).where(
                Strategy.owner_user_id == user.id,
                Strategy.code == "promoted_medium_frequency",
            )
        )

        assert strategy is not None
        strategy_version = strategy.versions[0]
        assert strategy_version.parameters == {"target_weight": "0.8"}
        assert promotion.status == "promoted"
        assert strategy_version.lifecycle_status == "active"
        assert strategy_version.health_status == "healthy"
        assert promotion.evidence["contract"] == (
            "wealthquant-strategy-version-promotion-v1"
        )
        assert (
            validate_active_strategy_promotion(
                db,
                owner_user_id=user.id,
                strategy_version=strategy_version,
            )
            == promotion
        )
        strategy_version.parameters = {"target_weight": "0.5"}
        db.flush()
        with pytest.raises(StrategyPromotionError, match="参数"):
            validate_active_strategy_promotion(
                db,
                owner_user_id=user.id,
                strategy_version=strategy_version,
            )
        strategy_version.parameters = {"target_weight": "0.8"}
        db.flush()
        aging_scan = run_scheduled_strategy_health_scan(
            db,
            scheduled_for=date(2025, 8, 1),
        )
        assert strategy_version.health_status == "attention"
        assert strategy_version.health_findings[0]["code"] == (
            "strategy_validation_aging"
        )
        assert strategy_version.lifecycle_status == "active"
        assert aging_scan.attention_count == 1
        assert aging_scan.auto_paused_count == 0
        assert (
            run_scheduled_strategy_health_scan(
                db,
                scheduled_for=date(2025, 8, 1),
            ).id
            == aging_scan.id
        )
        assert len(
            list(
                db.scalars(
                    select(StrategyHealthCheck).where(
                        StrategyHealthCheck.scan_run_id == aging_scan.id
                    )
                )
            )
        ) == 1

        expired_scan = run_scheduled_strategy_health_scan(
            db,
            scheduled_for=date(2025, 11, 1),
        )
        assert strategy_version.health_status == "blocked"
        assert strategy_version.health_findings[0]["code"] == (
            "strategy_validation_expired"
        )
        assert strategy_version.lifecycle_status == "paused"
        assert strategy_version.lifecycle_updated_by_user_id is None
        assert strategy_version.lifecycle_version == 1
        assert expired_scan.blocked_count == 1
        assert expired_scan.auto_paused_count == 1
        expired_check = db.scalar(
            select(StrategyHealthCheck).where(
                StrategyHealthCheck.scan_run_id == expired_scan.id
            )
        )
        assert expired_check is not None
        assert expired_check.lifecycle_status_before == "active"
        assert expired_check.lifecycle_status_after == "paused"
        assert expired_check.auto_action == "paused"

        review_research_run(
            db,
            research_run=validation_run,
            reviewer_user_id=user.id,
            target_status="pending",
            note="重新检查样本外区间与成本假设。",
            expected_version=validation_run.review_version,
        )
        db.refresh(promotion)

        assert promotion.status == "revoked"
        assert strategy_version.lifecycle_status == "paused"
        assert strategy_version.is_active is False
        assert strategy_version.health_status == "blocked"
        with pytest.raises(StrategyPromotionError, match="正式晋级"):
            validate_active_strategy_promotion(
                db,
                owner_user_id=user.id,
                strategy_version=strategy_version,
            )
        assert db.scalar(select(StrategyVersionPromotion)) == promotion


def persist_test_research_run(
    db: Session,
    *,
    user: User,
    job_type: JobType,
    result: dict[str, object],
    quality_status: str,
    policy_version: str,
) -> ResearchRun:
    code_hash = hashlib.sha256(PROMOTABLE_STRATEGY.encode("utf-8")).hexdigest()
    job = JobRun(
        owner_user_id=user.id,
        job_type=job_type.value,
        status="succeeded",
        progress=100,
        input_hash=f"input-{job_type.value}",
        payload={
            "name": job_type.value,
            "code": PROMOTABLE_STRATEGY,
            "market": "CN",
            "symbols": ["600000.SS"],
            "start_date": "2025-01-01",
            "end_date": "2025-04-30",
            "data_items": ["cn_a_daily_bars"],
        },
        result=result,
        started_at=now_china(),
        finished_at=now_china(),
    )
    db.add(job)
    db.flush()
    run = ResearchRun(
        job_run_id=job.id,
        owner_user_id=user.id,
        run_type=job_type.value,
        name=job_type.value,
        status="completed",
        review_status="approved",
        review_version=1,
        quality_status=quality_status,
        quality_findings=[],
        quality_policy_version=policy_version,
        quality_policy_snapshot={},
        engine=str(result["engine"]),
        market="CN",
        universe={"symbols": ["600000.SS"]},
        start_date=date(2025, 1, 1),
        end_date=date(2025, 4, 30),
        parameters={},
        data_items=["cn_a_daily_bars"],
        metrics={},
        summary="晋级测试运行。",
        input_hash=f"input-{job_type.value}",
        code_hash=code_hash,
        dataset_snapshot_hash=f"dataset-{job_type.value}",
        environment_hash=f"environment-{job_type.value}",
        result_hash=f"result-{job_type.value}",
        started_at=now_china(),
        finished_at=now_china(),
    )
    db.add(run)
    db.flush()
    job.domain_run_id = run.id
    return run
