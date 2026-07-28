from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.application.data_products as data_products_application
from app.application.data_products import (
    create_pipeline_run_use_case,
    execute_pipeline_run_use_case,
    query_data_product_workspace,
    query_pipeline_lineage,
    query_production_data_gate,
    query_snapshot_data,
    query_snapshot_preview,
)
from app.application.market_state_data import (
    MarketStateDatasetReferenceError,
    freeze_market_state_dataset_evidence,
)
from app.application.performance_data import (
    PerformanceDatasetReferenceError,
    PerformanceInstrumentReference,
    freeze_performance_reference_data_evidence,
    resolve_performance_dataset_reference,
)
from app.application.reference_event_data import (
    ReferenceEventDatasetError,
    ReferenceEventInstrument,
    validate_reference_event_dataset_evidence,
)
from app.application.research_data import (
    ResearchDatasetReferenceError,
    freeze_research_job_dataset_reference,
    load_research_adjustment_factors,
    load_research_corporate_actions,
)
from app.application.risk_data import (
    RiskDatasetReferenceError,
    RiskInstrumentReference,
    load_risk_adjustment_factors_from_snapshot,
    load_risk_corporate_actions_from_snapshot,
    load_risk_daily_bars_from_snapshot,
    resolve_risk_adjustment_dataset_reference,
    resolve_risk_corporate_action_dataset_reference,
    resolve_risk_dataset_reference,
    risk_adjustment_factors_hash,
    risk_corporate_actions_hash,
    risk_daily_bars_hash,
)
from app.artifacts.storage import LocalObjectStorage
from app.backtesting.python_runner import prepare_python_research_snapshot
from app.core.config import Settings
from app.datahub.raw_fetcher import RawDataResult
from app.db.base import Base
from app.models import (
    Account,
    AdjustmentFactorRecord,
    CanonicalPartitionInput,
    CorporateAction,
    DailyBarRecord,
    DataOutboxEvent,
    DataProviderRecord,
    DataRawObject,
    DatasetRelease,
    DatasetSnapshot,
    Exchange,
    Instrument,
    InstrumentTradingStatus,
    JobRun,
    Market,
    MarketCalendar,
    PerformanceDaily,
    Portfolio,
    RebalanceProposal,
    Signal,
    Strategy,
    StrategyRun,
    StrategyVersion,
    TargetPortfolio,
    User,
)
from app.schemas.data_products import DataPipelineRunCreate
from app.services.adjusted_bars import list_adjusted_daily_bars
from app.services.instrument_identity import ensure_ticker_identifier


class FakeProductRawFetcher:
    async def fetch(
        self,
        provider_code: str,
        api_name: str,
        params: dict[str, object],
        *,
        fields: list[str] | None = None,
    ) -> RawDataResult:
        return RawDataResult(
            provider_code=provider_code,
            api_name=api_name,
            params=params,
            fields=fields or [],
            rows=[
                {
                    "ts_code": "600000.SH",
                    "trade_date": "20260724",
                    "open": "10.90",
                    "high": "11.20",
                    "low": "10.80",
                    "close": "11.10",
                    "vol": "1300",
                    "amount": "14300.00",
                }
            ],
        )


class FakeMarketStateRawFetcher:
    async def fetch(
        self,
        provider_code: str,
        api_name: str,
        params: dict[str, object],
        *,
        fields: list[str] | None = None,
    ) -> RawDataResult:
        rows_by_api: dict[str, list[dict[str, object]]] = {
            "trade_cal": [
                {
                    "exchange": "SSE",
                    "cal_date": "20260724",
                    "is_open": "1",
                    "pretrade_date": "20260723",
                },
                {
                    "exchange": "SSE",
                    "cal_date": "20260725",
                    "is_open": "0",
                    "pretrade_date": "20260724",
                },
            ],
            "suspend_d": [
                {
                    "ts_code": "600000.SH",
                    "trade_date": "20260724",
                    "suspend_timing": None,
                    "suspend_type": "S",
                }
            ],
        }
        return RawDataResult(
            provider_code=provider_code,
            api_name=api_name,
            params=params,
            fields=fields or [],
            rows=rows_by_api[api_name],
        )


class FakeReferenceEventRawFetcher:
    async def fetch(
        self,
        provider_code: str,
        api_name: str,
        params: dict[str, object],
        *,
        fields: list[str] | None = None,
    ) -> RawDataResult:
        rows_by_api: dict[str, list[dict[str, object]]] = {
            "adj_factor": [
                {
                    "ts_code": "600000.SH",
                    "trade_date": "20260724",
                    "adj_factor": "1.23450000",
                }
            ],
            "dividend": [
                {
                    "ts_code": "600000.SH",
                    "end_date": "20261231",
                    "ann_date": "20260720",
                    "div_proc": "实施",
                    "cash_div": "0.12",
                    "cash_div_tax": "0.10",
                    "stk_div": "0.05",
                    "record_date": "20260723",
                    "ex_date": "20260724",
                    "pay_date": "20260725",
                }
            ],
        }
        return RawDataResult(
            provider_code=provider_code,
            api_name=api_name,
            params=params,
            fields=fields or [],
            rows=rows_by_api[api_name],
        )


def build_db() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine, expire_on_commit=False)


def seed_daily_bars(db: Session) -> User:
    user = User(
        email="data-product@example.com",
        password_hash="not-used",
        display_name="数据产品负责人",
        is_active=True,
    )
    provider = DataProviderRecord(
        code="tushare",
        name="TuShare Pro",
        provider_type="market_data",
        config={},
        is_active=True,
    )
    db.add_all([user, provider])
    db.flush()
    db.add_all(
        [
            DailyBarRecord(
                provider_id=provider.id,
                market="CN_A",
                symbol="600000.SH",
                trade_date=date(2026, 7, 22),
                open=Decimal("10.0000"),
                high=Decimal("10.8000"),
                low=Decimal("9.9000"),
                close=Decimal("10.5000"),
                volume=1000,
                amount=Decimal("10400.0000"),
            ),
            DailyBarRecord(
                provider_id=provider.id,
                market="CN_A",
                symbol="600000.SH",
                trade_date=date(2026, 7, 23),
                open=Decimal("10.5000"),
                high=Decimal("11.0000"),
                low=Decimal("10.3000"),
                close=Decimal("10.9000"),
                volume=1200,
                amount=Decimal("12900.0000"),
            ),
        ]
    )
    db.commit()
    return user


def seed_cn_market_state(db: Session) -> Instrument:
    market = Market(
        code="CN",
        name="中国 A 股",
        country_code="CN",
        currency="CNY",
        timezone="Asia/Shanghai",
    )
    db.add(market)
    db.flush()
    exchange = Exchange(
        market_id=market.id,
        code="SSE",
        name="上海证券交易所",
    )
    db.add(exchange)
    db.flush()
    instrument = Instrument(
        market_id=market.id,
        exchange_id=exchange.id,
        symbol="600000.SH",
        name="浦发银行",
        instrument_type="stock",
        lot_size=100,
        tick_size="0.01",
        listing_status="listed",
        listed_on=date(1999, 11, 10),
    )
    db.add(instrument)
    db.flush()
    ensure_ticker_identifier(
        db,
        instrument=instrument,
        provider_code="tushare",
    )
    db.commit()
    return instrument


def test_pipeline_command_is_idempotent_and_uses_outbox() -> None:
    db = build_db()
    user = seed_daily_bars(db)
    payload = DataPipelineRunCreate(
        start=date(2026, 7, 22),
        end=date(2026, 7, 23),
        symbols=["600000.SH"],
        release_alias="research",
    )

    first = create_pipeline_run_use_case(
        db,
        product_code="cn_a_daily_bars",
        payload=payload,
        user_id=user.id,
        idempotency_key="snapshot-20260723",
    )
    second = create_pipeline_run_use_case(
        db,
        product_code="cn_a_daily_bars",
        payload=payload,
        user_id=user.id,
        idempotency_key="snapshot-20260723",
    )

    assert second.id == first.id
    assert db.scalar(select(JobRun).where(JobRun.id == first.job_run_id)) is not None
    events = list(db.scalars(select(DataOutboxEvent)).all())
    assert len(events) == 1
    assert events[0].aggregate_id == first.id


def test_snapshot_pipeline_writes_parquet_manifest_release_and_preview(tmp_path) -> None:
    db = build_db()
    user = seed_daily_bars(db)
    run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_daily_bars",
        payload=DataPipelineRunCreate(
            start=date(2026, 7, 22),
            end=date(2026, 7, 23),
            release_alias="research",
        ),
        user_id=user.id,
        idempotency_key="snapshot-materialization",
    )
    storage = LocalObjectStorage(str(tmp_path))
    settings = Settings(artifact_local_root=str(tmp_path))

    snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=run.id,
        settings=settings,
        storage=storage,
    )

    assert snapshot is not None
    assert snapshot.row_count == 2
    assert snapshot.quality_status == "passed"
    assert snapshot.release_aliases == ["research"]
    persisted = db.scalar(select(DatasetSnapshot).where(DatasetSnapshot.id == snapshot.id))
    assert persisted is not None
    assert (tmp_path / persisted.manifest_object_key).exists()
    assert (
        db.scalar(select(DatasetRelease).where(DatasetRelease.snapshot_id == snapshot.id))
        is not None
    )

    preview = query_snapshot_preview(
        db,
        snapshot_id=snapshot.id,
        settings=settings,
        storage=storage,
        limit=1,
    )
    assert preview.total_rows == 2
    assert preview.rows[0]["symbol"] == "600000.SH"

    workspace = query_data_product_workspace(db)
    assert workspace.products[0].readiness == "research_ready"
    assert workspace.summary["snapshot_count"] == 1


def test_research_freezes_release_snapshot_and_passes_dual_read_check(tmp_path) -> None:
    db = build_db()
    user = seed_daily_bars(db)
    run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_daily_bars",
        payload=DataPipelineRunCreate(
            start=date(2026, 7, 22),
            end=date(2026, 7, 23),
            symbols=["600000.SH"],
            release_alias="research",
        ),
        user_id=user.id,
        idempotency_key="research-consumer-snapshot",
    )
    settings = Settings(artifact_local_root=str(tmp_path))
    snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=run.id,
        settings=settings,
        storage=LocalObjectStorage(str(tmp_path)),
    )
    assert snapshot is not None

    frozen = freeze_research_job_dataset_reference(
        db,
        payload={
            "name": "Snapshot 双读研究",
            "code": "",
            "market": "CN_A",
            "symbols": ["600000.SH"],
            "start_date": "2026-07-22",
            "end_date": "2026-07-23",
            "data_items": ["cn_a_daily_bars"],
        },
    )

    assert frozen["dataset_snapshot_id"] == snapshot.id
    assert frozen["dataset_read_mode"] == "dataset_snapshot"
    prepared = prepare_python_research_snapshot(
        db,
        code="",
        market="CN_A",
        symbols=["600000.SH"],
        start_date=date(2026, 7, 22),
        end_date=date(2026, 7, 23),
        data_items=["cn_a_daily_bars"],
        dataset_snapshot_id=str(frozen["dataset_snapshot_id"]),
        dataset_reference=dict(frozen["dataset_query_summary"]),
        settings=settings,
    )

    dependency = prepared.data_dependencies[0]
    reference = dependency.coverage["dataset_reference"]
    assert dependency.status == "ready"
    assert reference["snapshot_id"] == snapshot.id
    assert reference["dual_read_status"] == "matched"
    assert reference["query_engine"] == "duckdb-parquet"

    hot_bar = db.scalar(
        select(DailyBarRecord).where(DailyBarRecord.trade_date == date(2026, 7, 23))
    )
    assert hot_bar is not None
    hot_bar.close = Decimal("99.0000")
    db.commit()
    with pytest.raises(ValueError, match="双读不一致"):
        prepare_python_research_snapshot(
            db,
            code="",
            market="CN_A",
            symbols=["600000.SH"],
            start_date=date(2026, 7, 22),
            end_date=date(2026, 7, 23),
            data_items=["cn_a_daily_bars"],
            dataset_snapshot_id=snapshot.id,
            dataset_reference=dict(frozen["dataset_query_summary"]),
            settings=settings,
        )


def test_research_uses_explicit_legacy_mode_before_first_release() -> None:
    db = build_db()
    seed_daily_bars(db)

    frozen = freeze_research_job_dataset_reference(
        db,
        payload={
            "market": "CN_A",
            "symbols": ["600000.SH"],
            "start_date": "2026-07-22",
            "end_date": "2026-07-23",
            "data_items": ["cn_a_daily_bars"],
        },
    )

    assert frozen["dataset_snapshot_id"] is None
    assert frozen["dataset_read_mode"] == "legacy_hot_projection"
    assert frozen["dataset_query_summary"]["selection_mode"] == "legacy_fallback"


def test_risk_resolves_production_snapshot_and_loads_duckdb_rows(tmp_path) -> None:
    db = build_db()
    user = seed_daily_bars(db)
    run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_daily_bars",
        payload=DataPipelineRunCreate(
            start=date(2026, 7, 22),
            end=date(2026, 7, 23),
            symbols=["600000.SH"],
            release_alias="production",
        ),
        user_id=user.id,
        idempotency_key="risk-consumer-snapshot",
    )
    settings = Settings(artifact_local_root=str(tmp_path))
    snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=run.id,
        settings=settings,
        storage=LocalObjectStorage(str(tmp_path)),
    )
    assert snapshot is not None

    reference = resolve_risk_dataset_reference(
        db,
        snapshot_id=None,
        start_date=date(2026, 7, 22),
        end_date=date(2026, 7, 23),
        symbols=["600000.SH"],
    )
    bars, evidence = load_risk_daily_bars_from_snapshot(
        db,
        snapshot_id=str(reference.snapshot_id),
        instruments=[
            RiskInstrumentReference(
                instrument_id="instrument-600000",
                market="CN",
                symbol="600000.SS",
            )
        ],
        start_date=date(2026, 7, 22),
        end_date=date(2026, 7, 23),
        settings=settings,
    )

    assert reference.snapshot_id == snapshot.id
    assert reference.release_id is not None
    assert reference.read_mode == "dataset_snapshot"
    assert [bar.close for bar in bars] == [Decimal("10.5000"), Decimal("10.9000")]
    assert all(bar.instrument_id == "instrument-600000" for bar in bars)
    assert evidence["query_engines"] == ["duckdb-parquet"]
    assert evidence["loaded_row_count"] == 2
    assert len(risk_daily_bars_hash(bars)) == 64


def test_risk_explicit_snapshot_must_be_production_release(tmp_path) -> None:
    db = build_db()
    user = seed_daily_bars(db)
    run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_daily_bars",
        payload=DataPipelineRunCreate(
            start=date(2026, 7, 22),
            end=date(2026, 7, 23),
            release_alias="research",
        ),
        user_id=user.id,
        idempotency_key="risk-rejects-research-release",
    )
    snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=run.id,
        settings=Settings(artifact_local_root=str(tmp_path)),
        storage=LocalObjectStorage(str(tmp_path)),
    )
    assert snapshot is not None

    with pytest.raises(RiskDatasetReferenceError, match="production"):
        resolve_risk_dataset_reference(
            db,
            snapshot_id=snapshot.id,
            start_date=date(2026, 7, 22),
            end_date=date(2026, 7, 23),
            symbols=["600000.SH"],
        )

    with pytest.raises(PerformanceDatasetReferenceError, match="production"):
        resolve_performance_dataset_reference(
            db,
            snapshot_id=snapshot.id,
            performance_date=date(2026, 7, 23),
            symbols=["600000.SH"],
        )


def test_production_readiness_is_not_downgraded_by_newer_research_release(
    tmp_path,
) -> None:
    db = build_db()
    user = seed_daily_bars(db)
    storage = LocalObjectStorage(str(tmp_path))
    settings = Settings(artifact_local_root=str(tmp_path))

    for alias in ("production", "research"):
        run = create_pipeline_run_use_case(
            db,
            product_code="cn_a_daily_bars",
            payload=DataPipelineRunCreate(
                start=date(2026, 7, 22),
                end=date(2026, 7, 23),
                release_alias=alias,
            ),
            user_id=user.id,
            idempotency_key=f"snapshot-{alias}",
        )
        execute_pipeline_run_use_case(
            db,
            pipeline_run_id=run.id,
            settings=settings,
            storage=storage,
        )

    workspace = query_data_product_workspace(db)
    assert workspace.products[0].latest_release_alias == "research"
    assert workspace.products[0].readiness == "production_ready"

    gate = query_production_data_gate(
        db,
        product_code="cn_a_daily_bars",
        required_through=date(2026, 7, 23),
    )
    assert gate.allowed is True
    assert gate.release_generation == 1

    stale_gate = query_production_data_gate(
        db,
        product_code="cn_a_daily_bars",
        required_through=date(2026, 7, 24),
    )
    assert stale_gate.allowed is False


def test_backfill_pipeline_persists_raw_lineage_and_duckdb_query(tmp_path) -> None:
    db = build_db()
    user = seed_daily_bars(db)
    run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_daily_bars",
        payload=DataPipelineRunCreate(
            mode="backfill",
            provider_code="tushare",
            start=date(2026, 7, 22),
            end=date(2026, 7, 24),
            symbols=["600000.SH"],
            release_alias="research",
        ),
        user_id=user.id,
        idempotency_key="backfill-raw",
    )
    storage = LocalObjectStorage(str(tmp_path))
    settings = Settings(artifact_local_root=str(tmp_path))

    snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=run.id,
        settings=settings,
        storage=storage,
        raw_fetcher=FakeProductRawFetcher(),
    )

    assert snapshot is not None
    assert snapshot.row_count == 1
    raw_object = db.scalar(select(DataRawObject).where(DataRawObject.pipeline_run_id == run.id))
    assert raw_object is not None
    assert raw_object.row_count == 1
    assert (tmp_path / raw_object.object_key).exists()
    assert db.scalar(select(CanonicalPartitionInput)) is not None
    assert (
        db.scalar(select(DailyBarRecord).where(DailyBarRecord.trade_date == date(2026, 7, 24)))
        is not None
    )

    lineage = query_pipeline_lineage(db, pipeline_run_id=run.id)
    assert [item.id for item in lineage.raw_objects] == [raw_object.id]
    assert lineage.partitions[0].raw_object_ids == [raw_object.id]
    assert lineage.snapshot_id == snapshot.id
    assert lineage.release_aliases == ["research"]

    result = query_snapshot_data(
        db,
        snapshot_id=snapshot.id,
        settings=settings,
        storage=storage,
        symbols=["600000.SH"],
        start=date(2026, 7, 24),
        end=date(2026, 7, 24),
        limit=10,
    )
    assert result.query_engine == "duckdb-parquet"
    assert result.total_rows == 1
    assert result.rows[0]["close"] == Decimal("11.1000")


def test_replay_pipeline_reuses_immutable_raw_object(tmp_path) -> None:
    db = build_db()
    user = seed_daily_bars(db)
    storage = LocalObjectStorage(str(tmp_path))
    settings = Settings(artifact_local_root=str(tmp_path))
    source_run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_daily_bars",
        payload=DataPipelineRunCreate(
            mode="backfill",
            provider_code="tushare",
            start=date(2026, 7, 24),
            end=date(2026, 7, 24),
            symbols=["600000.SH"],
            release_alias=None,
        ),
        user_id=user.id,
        idempotency_key="source-raw",
    )
    execute_pipeline_run_use_case(
        db,
        pipeline_run_id=source_run.id,
        settings=settings,
        storage=storage,
        raw_fetcher=FakeProductRawFetcher(),
    )
    raw_object = db.scalar(
        select(DataRawObject).where(DataRawObject.pipeline_run_id == source_run.id)
    )
    assert raw_object is not None

    replay_run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_daily_bars",
        payload=DataPipelineRunCreate(
            mode="replay",
            raw_object_ids=[raw_object.id],
            release_alias=None,
        ),
        user_id=user.id,
        idempotency_key="replay-raw",
    )
    replay_snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=replay_run.id,
        settings=settings,
        storage=storage,
    )

    assert replay_snapshot is not None
    assert (
        db.scalar(select(DataRawObject).where(DataRawObject.pipeline_run_id == replay_run.id))
        is None
    )
    replay_lineage = query_pipeline_lineage(db, pipeline_run_id=replay_run.id)
    assert [item.id for item in replay_lineage.raw_objects] == [raw_object.id]


def test_calendar_and_trading_status_products_publish_complete_market_state(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        data_products_application,
        "now_china",
        lambda: datetime(
            2026,
            7,
            24,
            12,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
    )
    db = build_db()
    user = seed_daily_bars(db)
    instrument = seed_cn_market_state(db)
    storage = LocalObjectStorage(str(tmp_path))
    settings = Settings(artifact_local_root=str(tmp_path))
    fetcher = FakeMarketStateRawFetcher()

    calendar_run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_trade_calendar",
        payload=DataPipelineRunCreate(
            mode="backfill",
            provider_code="tushare",
            start=date(2026, 7, 24),
            end=date(2026, 7, 25),
            release_alias="production",
        ),
        user_id=user.id,
        idempotency_key="calendar-production",
    )
    calendar_snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=calendar_run.id,
        settings=settings,
        storage=storage,
        raw_fetcher=fetcher,
    )

    assert calendar_snapshot is not None
    assert calendar_snapshot.row_count == 2
    assert calendar_snapshot.release_aliases == ["production"]
    calendars = list(db.scalars(select(MarketCalendar).order_by(MarketCalendar.trade_date)))
    assert [(item.trade_date, item.is_open) for item in calendars] == [
        (date(2026, 7, 24), True),
        (date(2026, 7, 25), False),
    ]
    calendar_preview = query_snapshot_preview(
        db,
        snapshot_id=calendar_snapshot.id,
        settings=settings,
        storage=storage,
        limit=10,
    )
    assert [row["is_open"] for row in calendar_preview.rows] == [True, False]

    status_run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_trading_statuses",
        payload=DataPipelineRunCreate(
            mode="backfill",
            provider_code="tushare",
            start=date(2026, 7, 24),
            end=date(2026, 7, 25),
            release_alias="production",
        ),
        user_id=user.id,
        idempotency_key="trading-status-production",
    )
    status_snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=status_run.id,
        settings=settings,
        storage=storage,
        raw_fetcher=fetcher,
    )

    assert status_snapshot is not None
    assert status_snapshot.row_count == 1
    assert status_snapshot.release_aliases == ["production"]
    status = db.scalar(
        select(InstrumentTradingStatus).where(
            InstrumentTradingStatus.instrument_id == instrument.id
        )
    )
    assert status is not None
    assert status.status == "suspended"
    status_preview = query_snapshot_preview(
        db,
        snapshot_id=status_snapshot.id,
        settings=settings,
        storage=storage,
        limit=10,
    )
    assert status_preview.rows[0]["instrument_id"] == instrument.id
    assert status_preview.rows[0]["status"] == "suspended"
    assert query_production_data_gate(
        db,
        product_code="cn_a_trade_calendar",
        required_through=date(2026, 7, 24),
    ).allowed
    assert query_production_data_gate(
        db,
        product_code="cn_a_trading_statuses",
        required_through=date(2026, 7, 24),
    ).allowed

    references, evidence = freeze_market_state_dataset_evidence(
        db,
        instruments=[instrument],
        trade_date=date(2026, 7, 24),
        checked_at=datetime(2026, 7, 24, 23, 59, tzinfo=ZoneInfo("Asia/Shanghai")),
        settings=settings,
    )
    assert references["cn_a_trade_calendar"]["snapshot_id"] == calendar_snapshot.id
    assert references["cn_a_trading_statuses"]["snapshot_id"] == status_snapshot.id
    assert evidence[instrument.id]["calendar"]["is_open"] is True
    assert evidence[instrument.id]["instrument_trading_status"]["status"] == "suspended"

    calendars[0].is_open = False
    db.commit()
    with pytest.raises(MarketStateDatasetReferenceError, match="不一致"):
        freeze_market_state_dataset_evidence(
            db,
            instruments=[instrument],
            trade_date=date(2026, 7, 24),
            checked_at=datetime(2026, 7, 24, 23, 59, tzinfo=ZoneInfo("Asia/Shanghai")),
            settings=settings,
        )


def test_adjustment_factor_and_corporate_action_products_publish_versioned_events(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        data_products_application,
        "now_china",
        lambda: datetime(
            2026,
            7,
            24,
            12,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
    )
    db = build_db()
    user = seed_daily_bars(db)
    instrument = seed_cn_market_state(db)
    storage = LocalObjectStorage(str(tmp_path))
    settings = Settings(artifact_local_root=str(tmp_path))
    fetcher = FakeReferenceEventRawFetcher()

    factor_run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_adj_factors",
        payload=DataPipelineRunCreate(
            mode="backfill",
            provider_code="tushare",
            start=date(2026, 7, 24),
            end=date(2026, 7, 24),
            symbols=["600000.SH"],
            release_alias="production",
        ),
        user_id=user.id,
        idempotency_key="adjustment-factor-production",
    )
    factor_snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=factor_run.id,
        settings=settings,
        storage=storage,
        raw_fetcher=fetcher,
    )

    assert factor_snapshot is not None
    assert factor_snapshot.row_count == 1
    factor = db.scalar(select(AdjustmentFactorRecord))
    assert factor is not None
    assert factor.instrument_id == instrument.id
    assert factor.adj_factor == Decimal("1.23450000")
    factor_result = query_snapshot_data(
        db,
        snapshot_id=factor_snapshot.id,
        settings=settings,
        storage=storage,
        symbols=["600000.SH"],
        start=date(2026, 7, 24),
        end=date(2026, 7, 24),
        limit=10,
    )
    assert factor_result.query_engine == "duckdb-parquet"
    assert factor_result.rows[0]["instrument_id"] == instrument.id
    assert factor_result.rows[0]["adj_factor"] == Decimal("1.23450000")
    factor_reference = resolve_risk_adjustment_dataset_reference(
        db,
        start_date=date(2026, 7, 24),
        end_date=date(2026, 7, 24),
        symbols=["600000.SH"],
    )
    snapshot_factors, factor_evidence = load_risk_adjustment_factors_from_snapshot(
        db,
        snapshot_id=str(factor_reference.snapshot_id),
        instruments=[
            RiskInstrumentReference(
                instrument_id=instrument.id,
                market="CN",
                symbol=instrument.symbol,
            )
        ],
        start_date=date(2026, 7, 24),
        end_date=date(2026, 7, 24),
        known_at_lte=datetime(
            2026,
            7,
            24,
            23,
            59,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
        settings=settings,
    )
    assert factor_reference.snapshot_id == factor_snapshot.id
    assert factor_evidence["query_engines"] == ["duckdb-parquet"]
    assert risk_adjustment_factors_hash(snapshot_factors) == (
        risk_adjustment_factors_hash([factor])
    )
    db.add(
        DatasetRelease(
            product_code="cn_a_adj_factors",
            alias="research",
            generation=1,
            snapshot_id=factor_snapshot.id,
            released_by_user_id=user.id,
            reason="研究收益标签冻结复权因子。",
        )
    )
    db.commit()
    frozen_research = freeze_research_job_dataset_reference(
        db,
        payload={
            "market": "CN_A",
            "symbols": ["600000.SH"],
            "start_date": "2026-07-24",
            "end_date": "2026-07-24",
            "data_items": ["cn_a_daily_bars"],
        },
    )
    assert frozen_research["adjustment_factor_dataset_snapshot_id"] == factor_snapshot.id
    assert (
        frozen_research["dataset_query_summary"]["adjustment_factor_dataset"]["snapshot_id"]
        == factor_snapshot.id
    )
    research_factors, research_factor_evidence = load_research_adjustment_factors(
        db,
        snapshot_id=str(frozen_research["adjustment_factor_dataset_snapshot_id"]),
        instruments=[
            RiskInstrumentReference(
                instrument_id=instrument.id,
                market="CN",
                symbol=instrument.symbol,
            )
        ],
        start_date=date(2026, 7, 24),
        end_date=date(2026, 7, 24),
        known_at_lte=datetime(
            2026,
            7,
            24,
            23,
            59,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
        settings=settings,
    )
    assert len(research_factors) == 1
    assert research_factor_evidence["dual_read_status"] == "matched"
    factor.adj_factor = Decimal("9")
    db.commit()
    with pytest.raises(ResearchDatasetReferenceError, match="双读不一致"):
        load_research_adjustment_factors(
            db,
            snapshot_id=factor_snapshot.id,
            instruments=[
                RiskInstrumentReference(
                    instrument_id=instrument.id,
                    market="CN",
                    symbol=instrument.symbol,
                )
            ],
            start_date=date(2026, 7, 24),
            end_date=date(2026, 7, 24),
            known_at_lte=datetime(
                2026,
                7,
                24,
                23,
                59,
                tzinfo=ZoneInfo("Asia/Shanghai"),
            ),
            settings=settings,
        )
    factor.adj_factor = Decimal("1.23450000")
    db.add(
        DailyBarRecord(
            provider_id=factor.provider_id,
            instrument_id=instrument.id,
            market="CN_A",
            symbol="600000.SH",
            trade_date=date(2026, 7, 24),
            open=Decimal("11"),
            high=Decimal("11.2"),
            low=Decimal("10.8"),
            close=Decimal("11.1"),
            volume=1300,
            amount=Decimal("14300"),
        )
    )
    db.commit()
    adjusted_rows = list_adjusted_daily_bars(
        db,
        market="CN_A",
        symbol="600000.SH",
        mode="qfq",
        start=date(2026, 7, 24),
        end=date(2026, 7, 24),
        known_at_lte=datetime(
            2026,
            7,
            24,
            23,
            59,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
        provider_code="tushare",
        limit=10,
        settings=settings,
        factor_release_alias="research",
    )
    assert adjusted_rows[0]["factor_snapshot_id"] == factor_snapshot.id
    assert adjusted_rows[0]["factor_read_mode"] == "dataset_snapshot"
    assert adjusted_rows[0]["factor_dual_read_status"] == "matched"

    action_run = create_pipeline_run_use_case(
        db,
        product_code="cn_a_corporate_actions",
        payload=DataPipelineRunCreate(
            mode="backfill",
            provider_code="tushare",
            start=date(2026, 7, 22),
            end=date(2026, 7, 24),
            symbols=["600000.SH"],
            release_alias="production",
        ),
        user_id=user.id,
        idempotency_key="corporate-action-production",
    )
    action_snapshot = execute_pipeline_run_use_case(
        db,
        pipeline_run_id=action_run.id,
        settings=settings,
        storage=storage,
        raw_fetcher=fetcher,
    )

    assert action_snapshot is not None
    assert action_snapshot.row_count == 1
    action = db.scalar(select(CorporateAction))
    assert action is not None
    assert action.instrument_id == instrument.id
    assert action.status == "implemented"
    action_result = query_snapshot_data(
        db,
        snapshot_id=action_snapshot.id,
        settings=settings,
        storage=storage,
        symbols=["600000.SH"],
        start=date(2026, 7, 24),
        end=date(2026, 7, 24),
        limit=10,
    )
    assert action_result.query_engine == "duckdb-parquet"
    assert action_result.rows[0]["source_event_id"].startswith("dividend:")
    assert '"cash_dividend_before_tax_per_share":"0.12"' in (action_result.rows[0]["terms_json"])
    action_reference = resolve_risk_corporate_action_dataset_reference(
        db,
        start_date=date(2026, 7, 24),
        end_date=date(2026, 7, 24),
        symbols=["600000.SH"],
    )
    snapshot_actions, action_evidence = load_risk_corporate_actions_from_snapshot(
        db,
        snapshot_id=str(action_reference.snapshot_id),
        instruments=[
            RiskInstrumentReference(
                instrument_id=instrument.id,
                market="CN",
                symbol=instrument.symbol,
            )
        ],
        start_date=date(2026, 7, 24),
        end_date=date(2026, 7, 24),
        known_at_lte=datetime(
            2026,
            7,
            24,
            23,
            59,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
        settings=settings,
    )
    assert action_reference.snapshot_id == action_snapshot.id
    assert action_evidence["query_engines"] == ["duckdb-parquet"]
    assert risk_corporate_actions_hash(snapshot_actions) == (risk_corporate_actions_hash([action]))
    db.add(
        DatasetRelease(
            product_code="cn_a_corporate_actions",
            alias="research",
            generation=1,
            snapshot_id=action_snapshot.id,
            released_by_user_id=user.id,
            reason="研究事件回测冻结公司行动。",
        )
    )
    db.commit()
    research_actions, research_action_evidence = load_research_corporate_actions(
        db,
        snapshot_id=action_snapshot.id,
        instruments=[
            RiskInstrumentReference(
                instrument_id=instrument.id,
                market="CN",
                symbol=instrument.symbol,
            )
        ],
        start_date=date(2026, 7, 24),
        end_date=date(2026, 7, 24),
        known_at_lte=datetime(
            2026,
            7,
            24,
            23,
            59,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
        settings=settings,
    )
    assert len(research_actions) == 1
    assert research_action_evidence["dual_read_status"] == "matched"
    original_terms = dict(action.terms)
    action.terms = {**action.terms, "cash_dividend_before_tax_per_share": "9"}
    db.commit()
    with pytest.raises(ResearchDatasetReferenceError, match="双读不一致"):
        load_research_corporate_actions(
            db,
            snapshot_id=action_snapshot.id,
            instruments=[
                RiskInstrumentReference(
                    instrument_id=instrument.id,
                    market="CN",
                    symbol=instrument.symbol,
                )
            ],
            start_date=date(2026, 7, 24),
            end_date=date(2026, 7, 24),
            known_at_lte=datetime(
                2026,
                7,
                24,
                23,
                59,
                tzinfo=ZoneInfo("Asia/Shanghai"),
            ),
            settings=settings,
        )
    action.terms = original_terms
    db.commit()

    market = instrument.market
    for trade_date, price in (
        (date(2026, 7, 22), Decimal("10.5")),
        (date(2026, 7, 23), Decimal("10.9")),
        (date(2026, 7, 24), Decimal("11.1")),
    ):
        db.add_all(
            [
                MarketCalendar(
                    market=market,
                    trade_date=trade_date,
                    is_open=True,
                ),
                DailyBarRecord(
                    provider_id=factor.provider_id,
                    instrument_id=instrument.id,
                    market="CN",
                    symbol=instrument.symbol,
                    trade_date=trade_date,
                    open=price,
                    high=price,
                    low=price,
                    close=price,
                    volume=10000,
                    amount=price * Decimal("10000"),
                ),
            ]
        )
    strategy = Strategy(
        code="reference_event_snapshot",
        name="参考事件 Snapshot 回测",
        description="验证 raw 事件回测冻结公司行动数据产品。",
    )
    strategy_version = StrategyVersion(
        strategy=strategy,
        version="v1",
        parameters={},
        description="固定测试版本。",
    )
    strategy_run = StrategyRun(
        strategy_version=strategy_version,
        run_type="manual",
        status="completed",
        universe={"market": "CN", "symbols": [instrument.symbol]},
        start_date=date(2026, 7, 22),
        end_date=date(2026, 7, 24),
        started_at=datetime(
            2026,
            7,
            24,
            9,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
        finished_at=datetime(
            2026,
            7,
            24,
            9,
            1,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
    )
    db.add_all([strategy, strategy_version, strategy_run])
    db.flush()
    db.add(
        Signal(
            strategy_version=strategy_version,
            strategy_run=strategy_run,
            market="CN",
            symbol=instrument.symbol,
            signal_date=date(2026, 7, 22),
            signal_type="strategy_signal",
            direction="buy",
            confidence=Decimal("1"),
            status="active",
            reason="冻结 Snapshot 回测。",
            expires_at=datetime(
                2026,
                7,
                25,
                15,
                tzinfo=ZoneInfo("Asia/Shanghai"),
            ),
            details={},
        )
    )
    db.flush()
    from app.services.backtests import run_backtest

    event_backtest = run_backtest(
        db,
        owner_user_id=user.id,
        strategy_code=strategy.code,
        version=strategy_version.version,
        market="CN",
        symbols=[instrument.symbol],
        start_date=date(2026, 7, 22),
        end_date=date(2026, 7, 24),
        initial_cash=Decimal("10000"),
        fee_model={},
        slippage_model={},
        settings=settings,
        corporate_action_dataset_snapshot_id=action_snapshot.id,
    )
    assert event_backtest.status == "completed"
    assert event_backtest.rule_snapshot["price_adjustment_mode"] == "raw"
    assert event_backtest.rule_snapshot["corporate_action_dataset"]["snapshot_id"] == (
        action_snapshot.id
    )
    assert event_backtest.rule_snapshot["corporate_action_dataset"]["dual_read_status"] == "matched"
    assert (
        event_backtest.rule_snapshot["corporate_action_dataset"]["selection_mode"]
        == "explicit_snapshot"
    )
    assert event_backtest.rule_snapshot["corporate_action_dataset"]["usage_role"] == (
        "raw_event_backtest_ledger"
    )
    assert event_backtest.report is not None
    assert event_backtest.report.metrics["corporate_action_policy"] == (
        "raw-corporate-action-ledger-v1"
    )
    assert Decimal(
        str(event_backtest.report.metrics["ending_corporate_action_receivable"])
    ) > Decimal("0")
    performance_evidence = freeze_performance_reference_data_evidence(
        db,
        instruments=[
            PerformanceInstrumentReference(
                instrument_id=instrument.id,
                market="CN",
                symbol=instrument.symbol,
            )
        ],
        start_date=date(2026, 7, 24),
        end_date=date(2026, 7, 24),
        known_at_lte=datetime(
            2026,
            7,
            24,
            23,
            59,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
        settings=settings,
    )
    assert performance_evidence["adjustment_factor_dataset"]["snapshot_id"] == (factor_snapshot.id)
    assert performance_evidence["adjustment_factor_dataset"]["dual_read_status"] == "matched"
    assert performance_evidence["corporate_action_dataset"]["snapshot_id"] == (action_snapshot.id)
    assert performance_evidence["corporate_action_dataset"]["dual_read_status"] == "matched"
    assert (
        performance_evidence["adjustment_factor_dataset"]["valuation_role"]
        == "evidence_only_raw_close_policy"
    )
    assert (
        performance_evidence["corporate_action_dataset"]["valuation_role"]
        == "source_evidence_for_immutable_ledger"
    )
    portfolio = Portfolio(
        user_id=user.id,
        name="数据血缘测试组合",
        base_currency="CNY",
        status="active",
    )
    db.add(portfolio)
    db.flush()
    performance = PerformanceDaily(
        portfolio_id=portfolio.id,
        performance_date=date(2026, 7, 24),
        attribution_type="total",
        status="ready",
        model_version="close-to-close-lot-ledger-v8",
        input_hash="performance-lineage-test",
        dataset_read_mode="dataset_snapshot",
        dataset_query_summary={},
        beginning_equity=Decimal("100"),
        ending_equity=Decimal("100"),
        cash_flow=Decimal("0"),
        realized_pnl=Decimal("0"),
        unrealized_pnl=Decimal("0"),
        fee=Decimal("0"),
        return_rate=Decimal("0"),
        attribution={},
        data_lineage=performance_evidence,
    )
    account = Account(
        portfolio_id=portfolio.id,
        name="血缘测试账户",
        account_type="simulated",
        currency="CNY",
        cash_balance=Decimal("100"),
        available_cash=Decimal("100"),
    )
    target = TargetPortfolio(
        user_id=user.id,
        portfolio_id=portfolio.id,
        name="数据血缘目标",
        version=1,
        as_of=date(2026, 7, 24),
        status="active",
        source_type="manual",
        cash_target_weight=Decimal("1"),
    )
    db.add_all([performance, account, target])
    db.flush()
    proposal = RebalanceProposal(
        user_id=user.id,
        portfolio_id=portfolio.id,
        account_id=account.id,
        account_ids=[account.id],
        target_portfolio_id=target.id,
        as_of=date(2026, 7, 24),
        base_currency="CNY",
        status="calculated",
        min_trade_weight=Decimal("0.01"),
        total_equity=Decimal("100"),
        available_cash=Decimal("100"),
        gross_buy_amount=Decimal("0"),
        gross_sell_amount=Decimal("0"),
        estimated_turnover=Decimal("0"),
        input_hash="reference-event-lineage-test",
        dataset_query_summary=performance_evidence,
        expires_at=datetime(
            2026,
            7,
            31,
            tzinfo=ZoneInfo("Asia/Shanghai"),
        ),
    )
    db.add(proposal)
    from app.services.orders import create_order_plan

    order_plan = create_order_plan(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        source_type="manual",
        source_id=None,
        market="CN",
        symbol=instrument.symbol,
        side="buy",
        order_type="limit",
        quantity=Decimal("100"),
        limit_price=Decimal("11.1"),
        dataset_query_summary=performance_evidence,
    )
    db.commit()
    factor_lineage = query_pipeline_lineage(
        db,
        pipeline_run_id=factor_run.id,
    )
    action_lineage = query_pipeline_lineage(
        db,
        pipeline_run_id=action_run.id,
    )
    assert any(
        consumer.consumer_type == "performance_daily" and consumer.consumer_id == performance.id
        for consumer in factor_lineage.consumers
    )
    assert any(
        consumer.consumer_type == "performance_daily" and consumer.consumer_id == performance.id
        for consumer in action_lineage.consumers
    )
    assert any(
        consumer.consumer_type == "backtest_run" and consumer.consumer_id == event_backtest.id
        for consumer in action_lineage.consumers
    )
    for lineage in (factor_lineage, action_lineage):
        assert any(
            consumer.consumer_type == "rebalance_proposal" and consumer.consumer_id == proposal.id
            for consumer in lineage.consumers
        )
        assert any(
            consumer.consumer_type == "order_plan" and consumer.consumer_id == order_plan.id
            for consumer in lineage.consumers
        )
    assert query_production_data_gate(
        db,
        product_code="cn_a_adj_factors",
        required_through=date(2026, 7, 24),
    ).allowed
    assert query_production_data_gate(
        db,
        product_code="cn_a_corporate_actions",
        required_through=date(2026, 7, 24),
    ).allowed
    validate_reference_event_dataset_evidence(
        db,
        instruments=[
            ReferenceEventInstrument(
                instrument_id=instrument.id,
                market="CN",
                symbol=instrument.symbol,
            )
        ],
        evidence=performance_evidence,
        settings=settings,
        require_production=True,
        failure_context="请重新执行交易风控",
    )
    db.add(
        DatasetRelease(
            product_code="cn_a_adj_factors",
            alias="production",
            generation=2,
            snapshot_id=factor_snapshot.id,
            released_by_user_id=user.id,
            reason="模拟 production Release 换代。",
        )
    )
    db.commit()
    with pytest.raises(ReferenceEventDatasetError, match="Release 或数据内容已变化"):
        validate_reference_event_dataset_evidence(
            db,
            instruments=[
                ReferenceEventInstrument(
                    instrument_id=instrument.id,
                    market="CN",
                    symbol=instrument.symbol,
                )
            ],
            evidence=performance_evidence,
            settings=settings,
            require_production=True,
            failure_context="请重新执行交易风控",
        )
