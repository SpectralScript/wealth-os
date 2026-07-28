from __future__ import annotations

import asyncio
import hashlib
import io
import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.artifacts.storage import LocalObjectStorage, ObjectStorage, build_object_storage
from app.core.config import Settings, get_settings
from app.core.time import now_china
from app.datahub.jobs.ashare_datasets import (
    upsert_adjustment_factor,
    upsert_corporate_action,
)
from app.datahub.jobs.daily_bars import upsert_daily_bar
from app.datahub.jobs.trading_statuses import (
    build_trading_status_timeline_entries,
    persist_trading_status_timeline_entries,
)
from app.datahub.product_acquisition import (
    ProductRawFetcher,
    fetch_adjustment_factor_raw_results,
    fetch_corporate_action_raw_results,
    fetch_daily_bar_raw_results,
    fetch_trade_calendar_raw_results,
    fetch_trading_status_raw_results,
    normalize_adjustment_factor_raw_results,
    normalize_corporate_action_raw_results,
    normalize_daily_bar_raw_results,
    normalize_trade_calendar_raw_results,
    normalize_trading_status_raw_results,
)
from app.datahub.provider_raw_fetcher import ProviderRawFetcher
from app.datahub.providers.common import (
    NormalizedAdjustmentFactor,
    NormalizedCorporateAction,
    NormalizedDailyBar,
)
from app.datahub.raw_fetcher import RawDataResult
from app.jobs.types import JobStatus, JobType
from app.models.backtest import BacktestRun
from app.models.data_product import (
    CanonicalPartition,
    CanonicalPartitionInput,
    DataOutboxEvent,
    DataPipelineRun,
    DataPipelineStepRun,
    DataProductSpec,
    DataQualityCheckResult,
    DataRawObject,
    DatasetRelease,
    DatasetSnapshot,
    DatasetSnapshotPartition,
    DataSourcePolicyVersion,
)
from app.models.datahub import DataJob
from app.models.job import JobRun
from app.models.market import (
    CorporateAction,
    Instrument,
    InstrumentTradingStatus,
    Market,
    MarketCalendar,
)
from app.models.market_data import (
    AdjustmentFactorRecord,
    DailyBarRecord,
    DataProviderRecord,
)
from app.models.order import OrderPlan
from app.models.policy import RiskSnapshot
from app.models.rebalance import RebalanceProposal
from app.models.research import ResearchRun
from app.models.review import PerformanceDaily
from app.schemas.data_products import (
    CanonicalPartitionRead,
    DataPipelineLineageRead,
    DataPipelineRunCreate,
    DataPipelineRunRead,
    DataProductRead,
    DataProductWorkspaceRead,
    DataRawObjectRead,
    DatasetReleaseRead,
    DatasetSnapshotRead,
    DataSnapshotConsumerRead,
    DataSnapshotPreviewRead,
    DataSnapshotQueryRead,
    ProductionDataGateRead,
)
from app.services.jobs import (
    JobIdempotencyConflictError,
    claim_job,
    complete_job,
    create_job,
    fail_job,
    update_job_progress,
)
from app.services.market import get_instrument_by_market_symbol


class DataProductError(ValueError):
    pass


class DataProductNotFoundError(DataProductError):
    pass


class DataPipelineRunNotFoundError(DataProductError):
    pass


class DatasetSnapshotNotFoundError(DataProductError):
    pass


DAILY_BAR_SCHEMA = [
    {"name": "market", "type": "string", "nullable": False},
    {"name": "symbol", "type": "string", "nullable": False},
    {"name": "trade_date", "type": "date", "nullable": False},
    {"name": "open", "type": "decimal(18,4)", "nullable": False},
    {"name": "high", "type": "decimal(18,4)", "nullable": False},
    {"name": "low", "type": "decimal(18,4)", "nullable": False},
    {"name": "close", "type": "decimal(18,4)", "nullable": False},
    {"name": "volume", "type": "int64", "nullable": False},
    {"name": "amount", "type": "decimal(24,4)", "nullable": False},
    {"name": "provider_code", "type": "string", "nullable": False},
    {"name": "known_at", "type": "datetime", "nullable": False},
]

TRADE_CALENDAR_SCHEMA = [
    {"name": "market", "type": "string", "nullable": False},
    {"name": "trade_date", "type": "date", "nullable": False},
    {"name": "is_open", "type": "boolean", "nullable": False},
    {"name": "provider_code", "type": "string", "nullable": False},
    {"name": "known_at", "type": "datetime", "nullable": False},
]

TRADING_STATUS_SCHEMA = [
    {"name": "market", "type": "string", "nullable": False},
    {"name": "instrument_id", "type": "string", "nullable": False},
    {"name": "symbol", "type": "string", "nullable": False},
    {"name": "status", "type": "string", "nullable": False},
    {"name": "reason", "type": "string", "nullable": True},
    {"name": "effective_at", "type": "datetime", "nullable": False},
    {"name": "known_at", "type": "datetime", "nullable": False},
    {"name": "ingested_at", "type": "datetime", "nullable": False},
    {"name": "provider_code", "type": "string", "nullable": False},
]

ADJUSTMENT_FACTOR_SCHEMA = [
    {"name": "market", "type": "string", "nullable": False},
    {"name": "instrument_id", "type": "string", "nullable": False},
    {"name": "symbol", "type": "string", "nullable": False},
    {"name": "trade_date", "type": "date", "nullable": False},
    {"name": "adj_factor", "type": "decimal(18,8)", "nullable": False},
    {"name": "source_hash", "type": "string", "nullable": False},
    {"name": "known_at", "type": "datetime", "nullable": False},
    {"name": "ingested_at", "type": "datetime", "nullable": False},
    {"name": "provider_code", "type": "string", "nullable": False},
]

CORPORATE_ACTION_SCHEMA = [
    {"name": "market", "type": "string", "nullable": False},
    {"name": "instrument_id", "type": "string", "nullable": False},
    {"name": "symbol", "type": "string", "nullable": False},
    {"name": "action_type", "type": "string", "nullable": False},
    {"name": "source_event_id", "type": "string", "nullable": False},
    {"name": "source_hash", "type": "string", "nullable": False},
    {"name": "ex_date", "type": "date", "nullable": False},
    {"name": "record_date", "type": "date", "nullable": True},
    {"name": "payable_date", "type": "date", "nullable": True},
    {"name": "effective_at", "type": "datetime", "nullable": False},
    {"name": "known_at", "type": "datetime", "nullable": False},
    {"name": "ingested_at", "type": "datetime", "nullable": False},
    {"name": "status", "type": "string", "nullable": False},
    {"name": "terms_json", "type": "string", "nullable": False},
    {"name": "provider_code", "type": "string", "nullable": False},
]

BUILTIN_PRODUCTS: dict[str, dict[str, Any]] = {
    "cn_a_daily_bars": {
        "code": "cn_a_daily_bars",
        "version": 1,
        "name": "A 股日频行情",
        "description": "A 股未复权日 K 标准数据产品，按 Snapshot 提供可复现读取。",
        "category": "market_data",
        "owner": "data-platform",
        "status": "active",
        "market": "CN_A",
        "frequency": "1d",
        "timezone": "Asia/Shanghai",
        "storage_kind": "parquet",
        "schema_definition": {"fields": DAILY_BAR_SCHEMA},
        "primary_key": ["market", "symbol", "trade_date"],
        "entity_keys": ["market", "symbol"],
        "time_fields": ["trade_date", "known_at"],
        "retention_policy": {"raw_days": 365, "snapshot": "immutable"},
        "quality_policy": {
            "required": ["primary_key_unique", "required_fields", "ohlc_consistency"],
            "production_requires": "passed",
        },
        "acquisition_modes": ["incremental", "backfill", "replay", "snapshot"],
        "provider_order": ["tushare", "akshare"],
        "requires_symbols": True,
    },
    "cn_a_trade_calendar": {
        "code": "cn_a_trade_calendar",
        "version": 1,
        "name": "A 股交易日历",
        "description": "覆盖自然日开闭市状态的权威日历产品，用于研究窗口和交易准入。",
        "category": "market_reference",
        "owner": "data-platform",
        "status": "active",
        "market": "CN_A",
        "frequency": "1d",
        "timezone": "Asia/Shanghai",
        "storage_kind": "parquet",
        "schema_definition": {"fields": TRADE_CALENDAR_SCHEMA},
        "primary_key": ["market", "trade_date"],
        "entity_keys": ["market"],
        "time_fields": ["trade_date", "known_at"],
        "retention_policy": {"raw_days": 3650, "snapshot": "immutable"},
        "quality_policy": {
            "required": ["natural_date_coverage", "primary_key_unique"],
            "production_requires": "passed",
        },
        "acquisition_modes": ["incremental", "backfill", "replay", "snapshot"],
        "provider_order": ["tushare"],
        "requires_symbols": False,
    },
    "cn_a_trading_statuses": {
        "code": "cn_a_trading_statuses",
        "version": 1,
        "name": "A 股停复牌状态",
        "description": "逐交易日、逐证券的正常交易、停牌和复牌点时状态产品。",
        "category": "market_reference",
        "owner": "data-platform",
        "status": "active",
        "market": "CN_A",
        "frequency": "event",
        "timezone": "Asia/Shanghai",
        "storage_kind": "parquet",
        "schema_definition": {"fields": TRADING_STATUS_SCHEMA},
        "primary_key": ["instrument_id", "effective_at", "known_at"],
        "entity_keys": ["instrument_id", "market", "symbol"],
        "time_fields": ["effective_at", "known_at", "ingested_at"],
        "retention_policy": {"raw_days": 3650, "snapshot": "immutable"},
        "quality_policy": {
            "required": ["open_day_instrument_coverage", "point_in_time_unique"],
            "production_requires": "passed",
        },
        "acquisition_modes": ["incremental", "backfill", "replay", "snapshot"],
        "provider_order": ["tushare"],
        "requires_symbols": False,
        "max_range_days": 31,
    },
    "cn_a_adj_factors": {
        "code": "cn_a_adj_factors",
        "version": 1,
        "name": "A 股复权因子",
        "description": "逐证券、逐交易日的点时复权因子，用于可复现收益和因子计算。",
        "category": "market_data",
        "owner": "data-platform",
        "status": "active",
        "market": "CN_A",
        "frequency": "1d",
        "timezone": "Asia/Shanghai",
        "storage_kind": "parquet",
        "schema_definition": {"fields": ADJUSTMENT_FACTOR_SCHEMA},
        "primary_key": ["instrument_id", "trade_date", "source_hash"],
        "entity_keys": ["instrument_id", "market", "symbol"],
        "time_fields": ["trade_date", "known_at", "ingested_at"],
        "retention_policy": {"raw_days": 3650, "snapshot": "immutable"},
        "quality_policy": {
            "required": [
                "primary_key_unique",
                "positive_factor",
                "permanent_identity_coverage",
            ],
            "production_requires": "passed",
        },
        "acquisition_modes": ["incremental", "backfill", "replay", "snapshot"],
        "provider_order": ["tushare", "akshare"],
        "requires_symbols": True,
    },
    "cn_a_corporate_actions": {
        "code": "cn_a_corporate_actions",
        "version": 1,
        "name": "A 股公司行动",
        "description": "按永久证券身份保存分红送转等公司行动的公告、实施和修订版本。",
        "category": "reference_event",
        "owner": "data-platform",
        "status": "active",
        "market": "CN_A",
        "frequency": "event",
        "timezone": "Asia/Shanghai",
        "storage_kind": "parquet",
        "schema_definition": {"fields": CORPORATE_ACTION_SCHEMA},
        "primary_key": [
            "instrument_id",
            "provider_code",
            "source_event_id",
            "source_hash",
        ],
        "entity_keys": ["instrument_id", "market", "symbol"],
        "time_fields": ["ex_date", "effective_at", "known_at", "ingested_at"],
        "retention_policy": {"raw_days": 3650, "snapshot": "immutable"},
        "quality_policy": {
            "required": [
                "version_identity_unique",
                "permanent_identity_coverage",
                "point_in_time_fields",
            ],
            "production_requires": "passed",
        },
        "acquisition_modes": ["incremental", "backfill", "replay", "snapshot"],
        "provider_order": ["tushare"],
        "requires_symbols": True,
    },
}


@dataclass(frozen=True)
class DailyBarMaterializationRow:
    market: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal
    provider_code: str
    known_at: datetime


@dataclass(frozen=True)
class TradeCalendarMaterializationRow:
    market: str
    trade_date: date
    is_open: bool
    provider_code: str
    known_at: datetime


@dataclass(frozen=True)
class TradingStatusMaterializationRow:
    market: str
    instrument_id: str
    symbol: str
    status: str
    reason: str | None
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    provider_code: str


@dataclass(frozen=True)
class AdjustmentFactorMaterializationRow:
    market: str
    instrument_id: str
    symbol: str
    trade_date: date
    adj_factor: Decimal
    source_hash: str
    known_at: datetime
    ingested_at: datetime
    provider_code: str


@dataclass(frozen=True)
class CorporateActionMaterializationRow:
    market: str
    instrument_id: str
    symbol: str
    action_type: str
    source_event_id: str
    source_hash: str
    ex_date: date
    record_date: date | None
    payable_date: date | None
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    status: str
    terms: dict[str, object]
    provider_code: str


MaterializationRow = (
    DailyBarMaterializationRow
    | TradeCalendarMaterializationRow
    | TradingStatusMaterializationRow
    | AdjustmentFactorMaterializationRow
    | CorporateActionMaterializationRow
)


@dataclass(frozen=True)
class PipelineRunCreation:
    run: DataPipelineRun
    job: JobRun
    created: bool


def _ensure_product_spec(db: Session, product_code: str) -> DataProductSpec:
    definition = BUILTIN_PRODUCTS.get(product_code)
    if definition is None:
        raise DataProductNotFoundError("未找到该数据产品。")
    spec = db.scalar(
        select(DataProductSpec).where(
            DataProductSpec.code == product_code,
            DataProductSpec.version == definition["version"],
        )
    )
    if spec is not None:
        return spec
    spec = DataProductSpec(
        **{
            key: value
            for key, value in definition.items()
            if key
            not in {
                "acquisition_modes",
                "provider_order",
                "requires_symbols",
                "max_range_days",
            }
        }
    )
    db.add(spec)
    db.flush()
    return spec


def _ensure_source_policy(db: Session, product_code: str) -> DataSourcePolicyVersion:
    policy = db.scalar(
        select(DataSourcePolicyVersion).where(
            DataSourcePolicyVersion.product_code == product_code,
            DataSourcePolicyVersion.status == "active",
        )
    )
    if policy is not None:
        return policy
    definition = BUILTIN_PRODUCTS[product_code]
    policy = DataSourcePolicyVersion(
        product_code=product_code,
        version=1,
        status="active",
        provider_order=definition["provider_order"],
        failure_policy={
            "fallback": "explicit",
            "allow_mixed_provider_snapshot": False,
            "on_quality_failure": "block_release",
        },
        activated_at=now_china(),
    )
    db.add(policy)
    db.flush()
    return policy


def _run_read(run: DataPipelineRun) -> DataPipelineRunRead:
    return DataPipelineRunRead(
        id=run.id,
        job_run_id=run.job_run_id,
        product_code=run.product_code,
        mode=run.mode,
        status=run.status,
        scope=run.scope,
        release_alias=run.release_alias,
        stats=run.stats,
        error_code=run.error_code,
        error_message=run.error_message,
        started_at=run.started_at,
        finished_at=run.finished_at,
        created_at=run.created_at,
    )


def _snapshot_read(
    snapshot: DatasetSnapshot, aliases: list[str] | None = None
) -> DatasetSnapshotRead:
    return DatasetSnapshotRead(
        id=snapshot.id,
        product_code=snapshot.product_code,
        pipeline_run_id=snapshot.pipeline_run_id,
        status=snapshot.status,
        as_of=snapshot.as_of,
        quality_status=snapshot.quality_status,
        row_count=snapshot.row_count,
        effective_start=snapshot.effective_start,
        effective_end=snapshot.effective_end,
        schema_hash=snapshot.schema_hash,
        findings=snapshot.findings,
        created_at=snapshot.created_at,
        release_aliases=aliases or [],
    )


def _release_read(release: DatasetRelease) -> DatasetReleaseRead:
    return DatasetReleaseRead(
        id=release.id,
        product_code=release.product_code,
        alias=release.alias,
        generation=release.generation,
        snapshot_id=release.snapshot_id,
        reason=release.reason,
        created_at=release.created_at,
    )


def query_data_products(db: Session) -> list[DataProductRead]:
    products: list[DataProductRead] = []
    for code, definition in BUILTIN_PRODUCTS.items():
        latest_run = db.scalar(
            select(DataPipelineRun)
            .where(DataPipelineRun.product_code == code)
            .order_by(DataPipelineRun.created_at.desc())
            .limit(1)
        )
        latest_snapshot = db.scalar(
            select(DatasetSnapshot)
            .where(DatasetSnapshot.product_code == code)
            .order_by(DatasetSnapshot.created_at.desc())
            .limit(1)
        )
        latest_release = db.scalar(
            select(DatasetRelease)
            .where(DatasetRelease.product_code == code)
            .order_by(DatasetRelease.created_at.desc())
            .limit(1)
        )
        production_release = db.scalar(
            select(DatasetRelease.id)
            .where(
                DatasetRelease.product_code == code,
                DatasetRelease.alias == "production",
            )
            .limit(1)
        )
        quality_status = latest_snapshot.quality_status if latest_snapshot else "not_evaluated"
        readiness = (
            "production_ready"
            if production_release is not None
            else "research_ready"
            if latest_release
            else "not_ready"
        )
        products.append(
            DataProductRead(
                **{
                    key: value
                    for key, value in definition.items()
                    if key
                    not in {
                        "retention_policy",
                        "quality_policy",
                        "requires_symbols",
                        "max_range_days",
                    }
                },
                latest_run_status=latest_run.status if latest_run else None,
                latest_snapshot_id=latest_snapshot.id if latest_snapshot else None,
                latest_snapshot_at=latest_snapshot.as_of if latest_snapshot else None,
                latest_release_alias=latest_release.alias if latest_release else None,
                quality_status=quality_status,
                readiness=readiness,
                row_count=latest_snapshot.row_count if latest_snapshot else 0,
            )
        )
    return products


def query_data_product(db: Session, product_code: str) -> DataProductRead:
    product = next(
        (item for item in query_data_products(db) if item.code == product_code),
        None,
    )
    if product is None:
        raise DataProductNotFoundError("未找到该数据产品。")
    return product


def query_pipeline_runs(
    db: Session, *, product_code: str | None = None, limit: int = 50
) -> list[DataPipelineRunRead]:
    statement = select(DataPipelineRun).order_by(DataPipelineRun.created_at.desc()).limit(limit)
    if product_code:
        statement = statement.where(DataPipelineRun.product_code == product_code)
    return [_run_read(run) for run in db.scalars(statement).all()]


def query_snapshots(
    db: Session, *, product_code: str | None = None, limit: int = 50
) -> list[DatasetSnapshotRead]:
    statement = select(DatasetSnapshot).order_by(DatasetSnapshot.created_at.desc()).limit(limit)
    if product_code:
        statement = statement.where(DatasetSnapshot.product_code == product_code)
    snapshots = list(db.scalars(statement).all())
    if not snapshots:
        return []
    releases = list(
        db.scalars(
            select(DatasetRelease).where(
                DatasetRelease.snapshot_id.in_([snapshot.id for snapshot in snapshots])
            )
        ).all()
    )
    aliases_by_snapshot: dict[str, list[str]] = {}
    for release in releases:
        aliases_by_snapshot.setdefault(release.snapshot_id, []).append(release.alias)
    return [
        _snapshot_read(snapshot, sorted(set(aliases_by_snapshot.get(snapshot.id, []))))
        for snapshot in snapshots
    ]


def query_releases(
    db: Session, *, product_code: str | None = None, limit: int = 50
) -> list[DatasetReleaseRead]:
    statement = select(DatasetRelease).order_by(DatasetRelease.created_at.desc()).limit(limit)
    if product_code:
        statement = statement.where(DatasetRelease.product_code == product_code)
    return [_release_read(release) for release in db.scalars(statement).all()]


def query_production_data_gate(
    db: Session,
    *,
    product_code: str,
    required_through: date,
) -> ProductionDataGateRead:
    if product_code not in BUILTIN_PRODUCTS:
        raise DataProductNotFoundError("未找到该数据产品。")
    release = db.scalar(
        select(DatasetRelease)
        .where(
            DatasetRelease.product_code == product_code,
            DatasetRelease.alias == "production",
        )
        .order_by(DatasetRelease.generation.desc())
        .limit(1)
    )
    snapshot = db.get(DatasetSnapshot, release.snapshot_id) if release else None
    reason = "production Release 已通过质量与覆盖日期门禁。"
    allowed = True
    if release is None or snapshot is None:
        allowed = False
        reason = "尚无 production Release。"
    elif snapshot.status != "ready" or snapshot.quality_status != "passed":
        allowed = False
        reason = "production Snapshot 未通过质量门。"
    elif snapshot.effective_end is None or snapshot.effective_end < required_through:
        allowed = False
        reason = "production Snapshot 未覆盖调用方要求的数据日期。"
    return ProductionDataGateRead(
        product_code=product_code,
        allowed=allowed,
        reason=reason,
        release_id=release.id if release else None,
        release_generation=release.generation if release else None,
        snapshot_id=snapshot.id if snapshot else None,
        quality_status=snapshot.quality_status if snapshot else None,
        effective_end=snapshot.effective_end if snapshot else None,
        required_through=required_through,
    )


def query_data_product_workspace(db: Session) -> DataProductWorkspaceRead:
    products = query_data_products(db)
    runs = query_pipeline_runs(db, limit=20)
    snapshots = query_snapshots(db, limit=20)
    releases = query_releases(db, limit=20)
    return DataProductWorkspaceRead(
        products=products,
        runs=runs,
        snapshots=snapshots,
        releases=releases,
        summary={
            "product_count": len(products),
            "ready_count": sum(product.readiness != "not_ready" for product in products),
            "running_count": sum(run.status in {"queued", "running"} for run in runs),
            "failed_count": sum(run.status == "failed" for run in runs),
            "snapshot_count": len(snapshots),
            "quality_failed_count": sum(
                snapshot.quality_status == "failed" for snapshot in snapshots
            ),
        },
    )


def query_pipeline_lineage(
    db: Session,
    *,
    pipeline_run_id: str,
) -> DataPipelineLineageRead:
    run = db.get(DataPipelineRun, pipeline_run_id)
    if run is None:
        raise DataPipelineRunNotFoundError("未找到数据 Pipeline 运行记录。")
    partitions = list(
        db.scalars(
            select(CanonicalPartition)
            .where(CanonicalPartition.pipeline_run_id == pipeline_run_id)
            .order_by(CanonicalPartition.created_at)
        ).all()
    )
    partition_ids = [partition.id for partition in partitions]
    inputs = (
        list(
            db.execute(
                select(CanonicalPartitionInput, DataRawObject)
                .join(
                    DataRawObject,
                    DataRawObject.id == CanonicalPartitionInput.raw_object_id,
                )
                .where(CanonicalPartitionInput.partition_id.in_(partition_ids))
                .order_by(
                    CanonicalPartitionInput.partition_id,
                    CanonicalPartitionInput.sequence,
                )
            ).all()
        )
        if partition_ids
        else []
    )
    raw_by_id = {raw_object.id: raw_object for _, raw_object in inputs}
    for raw_object in db.scalars(
        select(DataRawObject)
        .where(DataRawObject.pipeline_run_id == pipeline_run_id)
        .order_by(DataRawObject.created_at)
    ):
        raw_by_id.setdefault(raw_object.id, raw_object)
    raw_ids_by_partition: dict[str, list[str]] = {}
    for partition_input, raw_object in inputs:
        raw_ids_by_partition.setdefault(partition_input.partition_id, []).append(raw_object.id)
    snapshot = db.scalar(
        select(DatasetSnapshot).where(DatasetSnapshot.pipeline_run_id == pipeline_run_id)
    )
    aliases = (
        list(
            db.scalars(
                select(DatasetRelease.alias)
                .where(DatasetRelease.snapshot_id == snapshot.id)
                .order_by(DatasetRelease.created_at)
            ).all()
        )
        if snapshot
        else []
    )
    research_consumers = (
        list(
            db.scalars(
                select(ResearchRun)
                .where(ResearchRun.dataset_snapshot_id == snapshot.id)
                .order_by(ResearchRun.created_at.desc())
                .limit(50)
            ).all()
        )
        if snapshot
        else []
    )
    if snapshot and run.product_code == "cn_a_adj_factors":
        research_consumers = [
            consumer
            for consumer in db.scalars(
                select(ResearchRun).order_by(ResearchRun.created_at.desc()).limit(200)
            )
            if _nested_snapshot_id(
                consumer.dataset_query_summary,
                "adjustment_factor_dataset",
            )
            == snapshot.id
        ][:50]
    risk_consumers = (
        list(
            db.scalars(
                select(RiskSnapshot)
                .where(RiskSnapshot.dataset_snapshot_id == snapshot.id)
                .order_by(RiskSnapshot.created_at.desc())
                .limit(50)
            ).all()
        )
        if snapshot
        else []
    )
    if snapshot and run.product_code in {
        "cn_a_adj_factors",
        "cn_a_corporate_actions",
    }:
        evidence_key = {
            "cn_a_adj_factors": "adjustment_factor_dataset",
            "cn_a_corporate_actions": "corporate_action_dataset",
        }[run.product_code]
        risk_consumers = [
            consumer
            for consumer in db.scalars(
                select(RiskSnapshot).order_by(RiskSnapshot.created_at.desc()).limit(200)
            )
            if _nested_snapshot_id(consumer.data_lineage, evidence_key) == snapshot.id
        ][:50]
    performance_consumers = (
        list(
            db.scalars(
                select(PerformanceDaily)
                .where(PerformanceDaily.dataset_snapshot_id == snapshot.id)
                .order_by(PerformanceDaily.created_at.desc())
                .limit(50)
            ).all()
        )
        if snapshot
        else []
    )
    if snapshot and run.product_code in {
        "cn_a_adj_factors",
        "cn_a_corporate_actions",
    }:
        evidence_key = {
            "cn_a_adj_factors": "adjustment_factor_dataset",
            "cn_a_corporate_actions": "corporate_action_dataset",
        }[run.product_code]
        performance_consumers = [
            consumer
            for consumer in db.scalars(
                select(PerformanceDaily).order_by(PerformanceDaily.created_at.desc()).limit(200)
            )
            if _nested_snapshot_id(consumer.data_lineage, evidence_key) == snapshot.id
        ][:50]
    backtest_consumers: list[BacktestRun] = []
    if snapshot and run.product_code == "cn_a_corporate_actions":
        backtest_consumers = [
            consumer
            for consumer in db.scalars(
                select(BacktestRun).order_by(BacktestRun.created_at.desc()).limit(200)
            )
            if _nested_snapshot_id(
                consumer.rule_snapshot,
                "corporate_action_dataset",
            )
            == snapshot.id
        ][:50]
    rebalance_consumers = (
        list(
            db.scalars(
                select(RebalanceProposal)
                .where(RebalanceProposal.dataset_snapshot_id == snapshot.id)
                .order_by(RebalanceProposal.created_at.desc())
                .limit(50)
            ).all()
        )
        if snapshot
        else []
    )
    if snapshot and run.product_code in {"cn_a_trade_calendar", "cn_a_trading_statuses"}:
        rebalance_consumers = [
            consumer
            for consumer in db.scalars(
                select(RebalanceProposal).order_by(RebalanceProposal.created_at.desc()).limit(200)
            )
            if _market_state_ref_snapshot_id(
                consumer.market_state_dataset_refs,
                run.product_code,
            )
            == snapshot.id
        ][:50]
    if snapshot and run.product_code in {
        "cn_a_adj_factors",
        "cn_a_corporate_actions",
    }:
        evidence_key = {
            "cn_a_adj_factors": "adjustment_factor_dataset",
            "cn_a_corporate_actions": "corporate_action_dataset",
        }[run.product_code]
        rebalance_consumers = [
            consumer
            for consumer in db.scalars(
                select(RebalanceProposal).order_by(RebalanceProposal.created_at.desc()).limit(200)
            )
            if _nested_snapshot_id(consumer.dataset_query_summary, evidence_key) == snapshot.id
        ][:50]
    order_plan_consumers = (
        list(
            db.scalars(
                select(OrderPlan)
                .where(OrderPlan.dataset_snapshot_id == snapshot.id)
                .order_by(OrderPlan.created_at.desc())
                .limit(50)
            ).all()
        )
        if snapshot
        else []
    )
    if snapshot and run.product_code in {"cn_a_trade_calendar", "cn_a_trading_statuses"}:
        order_plan_consumers = [
            consumer
            for consumer in db.scalars(
                select(OrderPlan).order_by(OrderPlan.created_at.desc()).limit(200)
            )
            if _market_state_ref_snapshot_id(
                consumer.market_state_dataset_refs,
                run.product_code,
            )
            == snapshot.id
        ][:50]
    if snapshot and run.product_code in {
        "cn_a_adj_factors",
        "cn_a_corporate_actions",
    }:
        evidence_key = {
            "cn_a_adj_factors": "adjustment_factor_dataset",
            "cn_a_corporate_actions": "corporate_action_dataset",
        }[run.product_code]
        order_plan_consumers = [
            consumer
            for consumer in db.scalars(
                select(OrderPlan).order_by(OrderPlan.created_at.desc()).limit(200)
            )
            if _nested_snapshot_id(consumer.dataset_query_summary, evidence_key) == snapshot.id
        ][:50]
    consumers = sorted(
        [
            DataSnapshotConsumerRead(
                consumer_type="research_run",
                consumer_id=consumer.id,
                name=consumer.name,
                status=consumer.status,
                created_at=consumer.created_at,
            )
            for consumer in research_consumers
        ]
        + [
            DataSnapshotConsumerRead(
                consumer_type="risk_snapshot",
                consumer_id=consumer.id,
                name=f"组合风险快照 {consumer.as_of.isoformat()}",
                status=consumer.status,
                created_at=consumer.created_at,
            )
            for consumer in risk_consumers
        ]
        + [
            DataSnapshotConsumerRead(
                consumer_type="performance_daily",
                consumer_id=consumer.id,
                name=f"日度绩效 {consumer.performance_date.isoformat()}",
                status=consumer.status,
                created_at=consumer.created_at,
            )
            for consumer in performance_consumers
        ]
        + [
            DataSnapshotConsumerRead(
                consumer_type="backtest_run",
                consumer_id=consumer.id,
                name=f"事件回测 {consumer.name}",
                status=consumer.status,
                created_at=consumer.created_at,
            )
            for consumer in backtest_consumers
        ]
        + [
            DataSnapshotConsumerRead(
                consumer_type="rebalance_proposal",
                consumer_id=consumer.id,
                name=f"再平衡建议 {consumer.as_of.isoformat()}",
                status=consumer.status,
                created_at=consumer.created_at,
            )
            for consumer in rebalance_consumers
        ]
        + [
            DataSnapshotConsumerRead(
                consumer_type="order_plan",
                consumer_id=consumer.id,
                name=f"订单草稿 {consumer.market}/{consumer.symbol}",
                status=consumer.status,
                created_at=consumer.created_at,
            )
            for consumer in order_plan_consumers
        ],
        key=lambda consumer: consumer.created_at.timestamp(),
        reverse=True,
    )[:50]
    return DataPipelineLineageRead(
        pipeline_run_id=run.id,
        product_code=run.product_code,
        raw_objects=[
            DataRawObjectRead(
                id=raw_object.id,
                provider_code=raw_object.provider_code,
                object_key=raw_object.object_key,
                media_type=raw_object.media_type,
                size_bytes=raw_object.size_bytes,
                sha256=raw_object.sha256,
                row_count=raw_object.row_count,
                request_summary=raw_object.request_summary,
                complete=raw_object.complete,
                created_at=raw_object.created_at,
            )
            for raw_object in raw_by_id.values()
        ],
        partitions=[
            CanonicalPartitionRead(
                id=partition.id,
                object_key=partition.object_key,
                sha256=partition.sha256,
                schema_hash=partition.schema_hash,
                row_count=partition.row_count,
                partition_key=partition.partition_key,
                effective_start=partition.effective_start,
                effective_end=partition.effective_end,
                status=partition.status,
                raw_object_ids=raw_ids_by_partition.get(partition.id, []),
            )
            for partition in partitions
        ],
        snapshot_id=snapshot.id if snapshot else None,
        release_aliases=aliases,
        consumers=consumers,
    )


def _market_state_ref_snapshot_id(
    references: dict[str, object],
    product_code: str,
) -> str | None:
    reference = references.get(product_code)
    if not isinstance(reference, dict):
        return None
    snapshot_id = reference.get("snapshot_id")
    return snapshot_id if isinstance(snapshot_id, str) else None


def _nested_snapshot_id(payload: dict[str, object], key: str) -> str | None:
    reference = payload.get(key)
    if not isinstance(reference, dict):
        return None
    snapshot_id = reference.get("snapshot_id")
    return snapshot_id if isinstance(snapshot_id, str) else None


def _resolve_pipeline_scope(
    db: Session,
    *,
    product_code: str,
    payload: DataPipelineRunCreate,
    definition: dict[str, Any],
) -> dict[str, Any]:
    symbols = sorted(set(symbol.strip().upper() for symbol in payload.symbols if symbol.strip()))
    raw_object_ids = sorted(set(payload.raw_object_ids))
    start = payload.start
    end = payload.end
    provider_code: str | None = payload.provider_code

    if payload.mode in {"incremental", "backfill"}:
        provider_code = provider_code or str(definition["provider_order"][0])
        if provider_code not in definition["provider_order"]:
            raise DataProductError("所选数据源不在当前数据产品来源政策中。")
        if definition.get("requires_symbols", True) and not symbols:
            raise DataProductError("增量或历史回补必须指定至少一个证券代码。")
        if payload.mode == "backfill" and (start is None or end is None):
            raise DataProductError("历史回补必须同时指定开始日期和结束日期。")
        if payload.mode == "incremental":
            end = end or date.today()
            if start is None:
                latest_snapshot = db.scalar(
                    select(DatasetSnapshot)
                    .where(DatasetSnapshot.product_code == product_code)
                    .order_by(DatasetSnapshot.created_at.desc())
                    .limit(1)
                )
                if latest_snapshot is None or latest_snapshot.effective_end is None:
                    raise DataProductError("首次增量同步必须显式指定开始日期。")
                start = latest_snapshot.effective_end + timedelta(days=1)
    elif payload.mode == "replay":
        if not raw_object_ids:
            raise DataProductError("重放模式必须指定至少一个 RawObject ID。")
    elif payload.mode != "snapshot":
        raise DataProductError("不支持的数据 Pipeline 模式。")

    if start and end and start > end:
        raise DataProductError("开始日期不能晚于结束日期。")
    max_range_days = definition.get("max_range_days")
    if (
        isinstance(max_range_days, int)
        and start is not None
        and end is not None
        and (end - start).days + 1 > max_range_days
    ):
        raise DataProductError(f"该数据产品单次同步最多 {max_range_days} 个自然日。")
    return {
        "start": start.isoformat() if start else None,
        "end": end.isoformat() if end else None,
        "symbols": symbols,
        "provider_code": provider_code,
        "raw_object_ids": raw_object_ids,
        "release_reason": payload.release_reason,
    }


def create_pipeline_run_record(
    db: Session,
    *,
    product_code: str,
    payload: DataPipelineRunCreate,
    user_id: str,
    idempotency_key: str | None,
) -> PipelineRunCreation:
    definition = BUILTIN_PRODUCTS.get(product_code)
    if definition is None:
        raise DataProductNotFoundError("未找到该数据产品。")
    scope = _resolve_pipeline_scope(
        db,
        product_code=product_code,
        payload=payload,
        definition=definition,
    )
    try:
        creation = create_job(
            db,
            owner_user_id=user_id,
            job_type=JobType.DATA_SYNC,
            payload={
                "product_code": product_code,
                "mode": payload.mode,
                "scope": scope,
                "release_alias": payload.release_alias,
            },
            queue=get_settings().celery_data_queue,
            idempotency_key=idempotency_key,
            max_attempts=2,
        )
    except JobIdempotencyConflictError as exc:
        raise DataProductError(str(exc)) from exc
    if not creation.created:
        existing = db.scalar(
            select(DataPipelineRun).where(DataPipelineRun.job_run_id == creation.job.id)
        )
        if existing is None:
            raise DataProductError("幂等任务缺少数据 Pipeline 运行记录。")
        return PipelineRunCreation(run=existing, job=creation.job, created=False)

    spec = _ensure_product_spec(db, product_code)
    policy = _ensure_source_policy(db, product_code)
    run = DataPipelineRun(
        product_code=product_code,
        product_spec_id=spec.id,
        source_policy_id=policy.id,
        job_run_id=creation.job.id,
        requested_by_user_id=user_id,
        mode=payload.mode,
        status=JobStatus.QUEUED.value,
        priority=50,
        idempotency_key=idempotency_key,
        scope=scope,
        release_alias=payload.release_alias,
        stats={},
    )
    db.add(run)
    db.flush()
    creation.job.domain_run_id = run.id
    db.add(
        DataOutboxEvent(
            event_type="data.pipeline.requested",
            aggregate_type="data_pipeline_run",
            aggregate_id=run.id,
            payload={"pipeline_run_id": run.id, "job_run_id": creation.job.id},
            status="pending",
        )
    )
    return PipelineRunCreation(run=run, job=creation.job, created=True)


def create_pipeline_run_use_case(
    db: Session,
    *,
    product_code: str,
    payload: DataPipelineRunCreate,
    user_id: str,
    idempotency_key: str | None,
) -> DataPipelineRunRead:
    creation = create_pipeline_run_record(
        db,
        product_code=product_code,
        payload=payload,
        user_id=user_id,
        idempotency_key=idempotency_key,
    )
    db.commit()
    db.refresh(creation.run)
    return _run_read(creation.run)


def _daily_bar_arrow_schema() -> pa.Schema:
    return pa.schema(
        [
            pa.field("market", pa.string(), nullable=False),
            pa.field("symbol", pa.string(), nullable=False),
            pa.field("trade_date", pa.date32(), nullable=False),
            pa.field("open", pa.decimal128(18, 4), nullable=False),
            pa.field("high", pa.decimal128(18, 4), nullable=False),
            pa.field("low", pa.decimal128(18, 4), nullable=False),
            pa.field("close", pa.decimal128(18, 4), nullable=False),
            pa.field("volume", pa.int64(), nullable=False),
            pa.field("amount", pa.decimal128(24, 4), nullable=False),
            pa.field("provider_code", pa.string(), nullable=False),
            pa.field("known_at", pa.timestamp("us"), nullable=False),
        ]
    )


def _build_daily_bar_table(rows: list[DailyBarMaterializationRow]) -> pa.Table:
    records = [
        {
            "market": row.market,
            "symbol": row.symbol,
            "trade_date": row.trade_date,
            "open": row.open,
            "high": row.high,
            "low": row.low,
            "close": row.close,
            "volume": row.volume,
            "amount": row.amount,
            "provider_code": row.provider_code,
            "known_at": row.known_at.replace(tzinfo=None),
        }
        for row in rows
    ]
    return pa.Table.from_pylist(records, schema=_daily_bar_arrow_schema())


def _trade_calendar_arrow_schema() -> pa.Schema:
    return pa.schema(
        [
            pa.field("market", pa.string(), nullable=False),
            pa.field("trade_date", pa.date32(), nullable=False),
            pa.field("is_open", pa.bool_(), nullable=False),
            pa.field("provider_code", pa.string(), nullable=False),
            pa.field("known_at", pa.timestamp("us"), nullable=False),
        ]
    )


def _build_trade_calendar_table(rows: list[TradeCalendarMaterializationRow]) -> pa.Table:
    return pa.Table.from_pylist(
        [
            {
                "market": row.market,
                "trade_date": row.trade_date,
                "is_open": row.is_open,
                "provider_code": row.provider_code,
                "known_at": row.known_at.replace(tzinfo=None),
            }
            for row in rows
        ],
        schema=_trade_calendar_arrow_schema(),
    )


def _trading_status_arrow_schema() -> pa.Schema:
    return pa.schema(
        [
            pa.field("market", pa.string(), nullable=False),
            pa.field("instrument_id", pa.string(), nullable=False),
            pa.field("symbol", pa.string(), nullable=False),
            pa.field("status", pa.string(), nullable=False),
            pa.field("reason", pa.string()),
            pa.field("effective_at", pa.timestamp("us"), nullable=False),
            pa.field("known_at", pa.timestamp("us"), nullable=False),
            pa.field("ingested_at", pa.timestamp("us"), nullable=False),
            pa.field("provider_code", pa.string(), nullable=False),
        ]
    )


def _build_trading_status_table(rows: list[TradingStatusMaterializationRow]) -> pa.Table:
    return pa.Table.from_pylist(
        [
            {
                "market": row.market,
                "instrument_id": row.instrument_id,
                "symbol": row.symbol,
                "status": row.status,
                "reason": row.reason,
                "effective_at": row.effective_at.replace(tzinfo=None),
                "known_at": row.known_at.replace(tzinfo=None),
                "ingested_at": row.ingested_at.replace(tzinfo=None),
                "provider_code": row.provider_code,
            }
            for row in rows
        ],
        schema=_trading_status_arrow_schema(),
    )


def _adjustment_factor_arrow_schema() -> pa.Schema:
    return pa.schema(
        [
            pa.field("market", pa.string(), nullable=False),
            pa.field("instrument_id", pa.string(), nullable=False),
            pa.field("symbol", pa.string(), nullable=False),
            pa.field("trade_date", pa.date32(), nullable=False),
            pa.field("adj_factor", pa.decimal128(18, 8), nullable=False),
            pa.field("source_hash", pa.string(), nullable=False),
            pa.field("known_at", pa.timestamp("us"), nullable=False),
            pa.field("ingested_at", pa.timestamp("us"), nullable=False),
            pa.field("provider_code", pa.string(), nullable=False),
        ]
    )


def _build_adjustment_factor_table(
    rows: list[AdjustmentFactorMaterializationRow],
) -> pa.Table:
    return pa.Table.from_pylist(
        [
            {
                "market": row.market,
                "instrument_id": row.instrument_id,
                "symbol": row.symbol,
                "trade_date": row.trade_date,
                "adj_factor": row.adj_factor,
                "source_hash": row.source_hash,
                "known_at": row.known_at.replace(tzinfo=None),
                "ingested_at": row.ingested_at.replace(tzinfo=None),
                "provider_code": row.provider_code,
            }
            for row in rows
        ],
        schema=_adjustment_factor_arrow_schema(),
    )


def _corporate_action_arrow_schema() -> pa.Schema:
    return pa.schema(
        [
            pa.field("market", pa.string(), nullable=False),
            pa.field("instrument_id", pa.string(), nullable=False),
            pa.field("symbol", pa.string(), nullable=False),
            pa.field("action_type", pa.string(), nullable=False),
            pa.field("source_event_id", pa.string(), nullable=False),
            pa.field("source_hash", pa.string(), nullable=False),
            pa.field("ex_date", pa.date32(), nullable=False),
            pa.field("record_date", pa.date32()),
            pa.field("payable_date", pa.date32()),
            pa.field("effective_at", pa.timestamp("us"), nullable=False),
            pa.field("known_at", pa.timestamp("us"), nullable=False),
            pa.field("ingested_at", pa.timestamp("us"), nullable=False),
            pa.field("status", pa.string(), nullable=False),
            pa.field("terms_json", pa.string(), nullable=False),
            pa.field("provider_code", pa.string(), nullable=False),
        ]
    )


def _build_corporate_action_table(
    rows: list[CorporateActionMaterializationRow],
) -> pa.Table:
    return pa.Table.from_pylist(
        [
            {
                "market": row.market,
                "instrument_id": row.instrument_id,
                "symbol": row.symbol,
                "action_type": row.action_type,
                "source_event_id": row.source_event_id,
                "source_hash": row.source_hash,
                "ex_date": row.ex_date,
                "record_date": row.record_date,
                "payable_date": row.payable_date,
                "effective_at": row.effective_at.replace(tzinfo=None),
                "known_at": row.known_at.replace(tzinfo=None),
                "ingested_at": row.ingested_at.replace(tzinfo=None),
                "status": row.status,
                "terms_json": json.dumps(
                    row.terms,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    default=str,
                ),
                "provider_code": row.provider_code,
            }
            for row in rows
        ],
        schema=_corporate_action_arrow_schema(),
    )


def _build_product_table(product_code: str, rows: list[MaterializationRow]) -> pa.Table:
    if product_code == "cn_a_daily_bars":
        return _build_daily_bar_table(
            [row for row in rows if isinstance(row, DailyBarMaterializationRow)]
        )
    if product_code == "cn_a_trade_calendar":
        return _build_trade_calendar_table(
            [row for row in rows if isinstance(row, TradeCalendarMaterializationRow)]
        )
    if product_code == "cn_a_trading_statuses":
        return _build_trading_status_table(
            [row for row in rows if isinstance(row, TradingStatusMaterializationRow)]
        )
    if product_code == "cn_a_adj_factors":
        return _build_adjustment_factor_table(
            [row for row in rows if isinstance(row, AdjustmentFactorMaterializationRow)]
        )
    if product_code == "cn_a_corporate_actions":
        return _build_corporate_action_table(
            [row for row in rows if isinstance(row, CorporateActionMaterializationRow)]
        )
    raise DataProductError("未找到数据产品物化器。")


def _load_daily_bars(db: Session, scope: dict[str, Any]) -> list[DailyBarMaterializationRow]:
    statement = (
        select(DailyBarRecord, DataProviderRecord.code)
        .join(DataProviderRecord, DataProviderRecord.id == DailyBarRecord.provider_id)
        .where(DailyBarRecord.market.in_(["CN", "CN_A"]))
        .order_by(DailyBarRecord.trade_date, DailyBarRecord.symbol)
    )
    if scope.get("start"):
        statement = statement.where(DailyBarRecord.trade_date >= date.fromisoformat(scope["start"]))
    if scope.get("end"):
        statement = statement.where(DailyBarRecord.trade_date <= date.fromisoformat(scope["end"]))
    if scope.get("symbols"):
        statement = statement.where(DailyBarRecord.symbol.in_(scope["symbols"]))
    return [
        DailyBarMaterializationRow(
            market="CN_A",
            symbol=bar.symbol,
            trade_date=bar.trade_date,
            open=Decimal(bar.open),
            high=Decimal(bar.high),
            low=Decimal(bar.low),
            close=Decimal(bar.close),
            volume=bar.volume,
            amount=Decimal(bar.amount),
            provider_code=provider,
            known_at=bar.created_at,
        )
        for bar, provider in db.execute(statement).all()
    ]


def _scope_dates(scope: dict[str, Any]) -> tuple[date | None, date | None]:
    start = date.fromisoformat(str(scope["start"])) if scope.get("start") else None
    end = date.fromisoformat(str(scope["end"])) if scope.get("end") else None
    return start, end


def _cn_market(db: Session) -> Market:
    market = db.scalar(select(Market).where(Market.code.in_(["CN", "CN_A"])))
    if market is None:
        raise DataProductError("A 股市场主数据不存在，请先同步 cn_a_instruments。")
    return market


def _load_trade_calendar(
    db: Session,
    scope: dict[str, Any],
    *,
    provider_code: str,
    known_at: datetime,
) -> list[TradeCalendarMaterializationRow]:
    market = _cn_market(db)
    start, end = _scope_dates(scope)
    statement = (
        select(MarketCalendar)
        .where(MarketCalendar.market_id == market.id)
        .order_by(MarketCalendar.trade_date)
    )
    if start is not None:
        statement = statement.where(MarketCalendar.trade_date >= start)
    if end is not None:
        statement = statement.where(MarketCalendar.trade_date <= end)
    return [
        TradeCalendarMaterializationRow(
            market="CN_A",
            trade_date=item.trade_date,
            is_open=item.is_open,
            provider_code=provider_code,
            known_at=known_at,
        )
        for item in db.scalars(statement)
    ]


def _load_trading_statuses(
    db: Session,
    scope: dict[str, Any],
) -> list[TradingStatusMaterializationRow]:
    market = _cn_market(db)
    start, end = _scope_dates(scope)
    statement = (
        select(InstrumentTradingStatus, Instrument)
        .join(Instrument, Instrument.id == InstrumentTradingStatus.instrument_id)
        .where(Instrument.market_id == market.id)
        .order_by(
            InstrumentTradingStatus.effective_at,
            Instrument.symbol,
            InstrumentTradingStatus.known_at,
        )
    )
    if start is not None:
        statement = statement.where(
            InstrumentTradingStatus.effective_at
            >= datetime.combine(start, time.min, tzinfo=now_china().tzinfo)
        )
    if end is not None:
        statement = statement.where(
            InstrumentTradingStatus.effective_at
            < datetime.combine(end + timedelta(days=1), time.min, tzinfo=now_china().tzinfo)
        )
    return [
        TradingStatusMaterializationRow(
            market="CN_A",
            instrument_id=status.instrument_id,
            symbol=instrument.symbol,
            status=status.status,
            reason=status.reason,
            effective_at=status.effective_at,
            known_at=status.known_at,
            ingested_at=status.ingested_at,
            provider_code=status.provider_code,
        )
        for status, instrument in db.execute(statement)
    ]


def _load_adjustment_factors(
    db: Session,
    scope: dict[str, Any],
) -> list[AdjustmentFactorMaterializationRow]:
    start, end = _scope_dates(scope)
    statement = (
        select(AdjustmentFactorRecord, DataProviderRecord.code, Instrument)
        .join(
            DataProviderRecord,
            DataProviderRecord.id == AdjustmentFactorRecord.provider_id,
        )
        .join(Instrument, Instrument.id == AdjustmentFactorRecord.instrument_id)
        .where(AdjustmentFactorRecord.market.in_(["CN", "CN_A"]))
        .order_by(
            AdjustmentFactorRecord.trade_date,
            AdjustmentFactorRecord.symbol,
            AdjustmentFactorRecord.known_at,
        )
    )
    if start is not None:
        statement = statement.where(AdjustmentFactorRecord.trade_date >= start)
    if end is not None:
        statement = statement.where(AdjustmentFactorRecord.trade_date <= end)
    symbols = scope.get("symbols")
    if isinstance(symbols, list) and symbols:
        statement = statement.where(AdjustmentFactorRecord.symbol.in_(symbols))
    return [
        AdjustmentFactorMaterializationRow(
            market="CN_A",
            instrument_id=instrument.id,
            symbol=factor.symbol,
            trade_date=factor.trade_date,
            adj_factor=Decimal(factor.adj_factor),
            source_hash=factor.source_hash,
            known_at=factor.known_at,
            ingested_at=factor.ingested_at,
            provider_code=provider_code,
        )
        for factor, provider_code, instrument in db.execute(statement)
    ]


def _load_corporate_actions(
    db: Session,
    scope: dict[str, Any],
) -> list[CorporateActionMaterializationRow]:
    start, end = _scope_dates(scope)
    statement = (
        select(CorporateAction, Instrument)
        .join(Instrument, Instrument.id == CorporateAction.instrument_id)
        .order_by(
            CorporateAction.ex_date,
            Instrument.symbol,
            CorporateAction.source_event_id,
            CorporateAction.known_at,
        )
    )
    if start is not None:
        statement = statement.where(CorporateAction.ex_date >= start)
    if end is not None:
        statement = statement.where(CorporateAction.ex_date <= end)
    symbols = scope.get("symbols")
    if isinstance(symbols, list) and symbols:
        statement = statement.where(Instrument.symbol.in_(symbols))
    return [
        CorporateActionMaterializationRow(
            market="CN_A",
            instrument_id=instrument.id,
            symbol=instrument.symbol,
            action_type=action.action_type,
            source_event_id=action.source_event_id,
            source_hash=action.source_hash,
            ex_date=action.ex_date,
            record_date=action.record_date,
            payable_date=action.payable_date,
            effective_at=action.effective_at,
            known_at=action.known_at,
            ingested_at=action.ingested_at,
            status=action.status,
            terms=dict(action.terms),
            provider_code=action.provider_code,
        )
        for action, instrument in db.execute(statement)
    ]


def _daily_bar_quality_findings(
    rows: list[DailyBarMaterializationRow],
) -> list[dict[str, Any]]:
    identities = [(row.market, row.symbol, row.trade_date) for row in rows]
    invalid_ohlc = sum(
        1
        for row in rows
        if row.low > min(row.open, row.close)
        or row.high < max(row.open, row.close)
        or row.low > row.high
    )
    return [
        {
            "check_code": "non_empty",
            "status": "passed" if rows else "failed",
            "severity": "error",
            "message": f"快照包含 {len(rows)} 条记录。" if rows else "查询范围内没有可发布记录。",
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "primary_key_unique",
            "status": "passed" if len(identities) == len(set(identities)) else "failed",
            "severity": "error",
            "message": "主键唯一性检查完成。",
            "evidence": {"duplicate_count": len(identities) - len(set(identities))},
        },
        {
            "check_code": "ohlc_consistency",
            "status": "passed" if invalid_ohlc == 0 else "failed",
            "severity": "error",
            "message": "OHLC 价格区间一致性检查完成。",
            "evidence": {"invalid_count": invalid_ohlc},
        },
    ]


def _trade_calendar_quality_findings(
    rows: list[TradeCalendarMaterializationRow],
) -> list[dict[str, Any]]:
    identities = [(row.market, row.trade_date) for row in rows]
    covered_dates = {row.trade_date for row in rows}
    missing_dates: list[date] = []
    if covered_dates:
        lower = min(covered_dates)
        upper = max(covered_dates)
        missing_dates = [
            lower + timedelta(days=offset)
            for offset in range((upper - lower).days + 1)
            if lower + timedelta(days=offset) not in covered_dates
        ]
    return [
        {
            "check_code": "non_empty",
            "status": "passed" if rows else "failed",
            "severity": "error",
            "message": f"交易日历包含 {len(rows)} 个自然日。" if rows else "交易日历为空。",
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "primary_key_unique",
            "status": "passed" if len(identities) == len(set(identities)) else "failed",
            "severity": "error",
            "message": "交易日历主键唯一性检查完成。",
            "evidence": {"duplicate_count": len(identities) - len(set(identities))},
        },
        {
            "check_code": "natural_date_coverage",
            "status": "passed" if not missing_dates and rows else "failed",
            "severity": "error",
            "message": "交易日历自然日连续覆盖检查完成。",
            "evidence": {
                "missing_count": len(missing_dates),
                "missing_dates": [item.isoformat() for item in missing_dates[:20]],
            },
        },
    ]


def _trading_status_quality_findings(
    rows: list[TradingStatusMaterializationRow],
) -> list[dict[str, Any]]:
    identities = [(row.instrument_id, row.effective_at, row.known_at) for row in rows]
    invalid_statuses = sorted(
        {row.status for row in rows if row.status not in {"trading", "suspended", "resumed"}}
    )
    baseline_keys = {
        (row.instrument_id, row.effective_at.date())
        for row in rows
        if row.effective_at.time().replace(tzinfo=None) == time.min
    }
    covered_instruments = {row.instrument_id for row in rows}
    covered_dates = {row.effective_at.date() for row in rows}
    dates_by_instrument = {
        instrument_id: {
            row.effective_at.date() for row in rows if row.instrument_id == instrument_id
        }
        for instrument_id in covered_instruments
    }
    missing_baselines = [
        (instrument_id, trade_date)
        for instrument_id in sorted(covered_instruments)
        for trade_date in sorted(covered_dates)
        if min(dates_by_instrument[instrument_id])
        <= trade_date
        <= max(dates_by_instrument[instrument_id])
        and (instrument_id, trade_date) not in baseline_keys
    ]
    return [
        {
            "check_code": "non_empty",
            "status": "passed" if rows else "failed",
            "severity": "error",
            "message": f"停复牌快照包含 {len(rows)} 条点时记录。" if rows else "停复牌快照为空。",
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "point_in_time_unique",
            "status": "passed" if len(identities) == len(set(identities)) else "failed",
            "severity": "error",
            "message": "停复牌点时版本唯一性检查完成。",
            "evidence": {"duplicate_count": len(identities) - len(set(identities))},
        },
        {
            "check_code": "allowed_status",
            "status": "passed" if not invalid_statuses else "failed",
            "severity": "error",
            "message": "停复牌状态枚举检查完成。",
            "evidence": {"invalid_statuses": invalid_statuses},
        },
        {
            "check_code": "open_day_instrument_coverage",
            "status": "passed" if not missing_baselines and rows else "failed",
            "severity": "error",
            "message": "逐证券交易日基线状态覆盖检查完成。",
            "evidence": {
                "missing_count": len(missing_baselines),
                "missing": [
                    {"instrument_id": instrument_id, "trade_date": trade_date.isoformat()}
                    for instrument_id, trade_date in missing_baselines[:20]
                ],
            },
        },
    ]


def _adjustment_factor_quality_findings(
    rows: list[AdjustmentFactorMaterializationRow],
) -> list[dict[str, Any]]:
    identities = [(row.instrument_id, row.trade_date, row.source_hash) for row in rows]
    invalid_factors = [
        (row.symbol, row.trade_date.isoformat(), str(row.adj_factor))
        for row in rows
        if row.adj_factor <= 0
    ]
    missing_identity = sum(1 for row in rows if not row.instrument_id)
    return [
        {
            "check_code": "non_empty",
            "status": "passed" if rows else "failed",
            "severity": "error",
            "message": (
                f"复权因子快照包含 {len(rows)} 条版本记录。" if rows else "复权因子快照为空。"
            ),
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "primary_key_unique",
            "status": "passed" if len(identities) == len(set(identities)) else "failed",
            "severity": "error",
            "message": "复权因子版本主键唯一性检查完成。",
            "evidence": {"duplicate_count": len(identities) - len(set(identities))},
        },
        {
            "check_code": "positive_factor",
            "status": "passed" if not invalid_factors else "failed",
            "severity": "error",
            "message": "复权因子正数约束检查完成。",
            "evidence": {
                "invalid_count": len(invalid_factors),
                "invalid": invalid_factors[:20],
            },
        },
        {
            "check_code": "permanent_identity_coverage",
            "status": "passed" if missing_identity == 0 and rows else "failed",
            "severity": "error",
            "message": "复权因子永久证券身份覆盖检查完成。",
            "evidence": {"missing_count": missing_identity},
        },
    ]


def _corporate_action_quality_findings(
    rows: list[CorporateActionMaterializationRow],
) -> list[dict[str, Any]]:
    identities = [
        (
            row.instrument_id,
            row.provider_code,
            row.source_event_id,
            row.source_hash,
        )
        for row in rows
    ]
    missing_identity = sum(1 for row in rows if not row.instrument_id)
    invalid_point_in_time = sum(
        1
        for row in rows
        if row.effective_at.date() != row.ex_date or row.known_at > row.ingested_at
    )
    return [
        {
            "check_code": "complete_event_scope",
            "status": "passed",
            "severity": "info",
            "message": (
                f"公司行动快照包含 {len(rows)} 条版本记录。"
                if rows
                else "查询范围内没有公司行动；以完整 Raw 响应证明零事件覆盖。"
            ),
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "version_identity_unique",
            "status": "passed" if len(identities) == len(set(identities)) else "failed",
            "severity": "error",
            "message": "公司行动来源版本唯一性检查完成。",
            "evidence": {"duplicate_count": len(identities) - len(set(identities))},
        },
        {
            "check_code": "permanent_identity_coverage",
            "status": "passed" if missing_identity == 0 else "failed",
            "severity": "error",
            "message": "公司行动永久证券身份覆盖检查完成。",
            "evidence": {"missing_count": missing_identity},
        },
        {
            "check_code": "point_in_time_fields",
            "status": "passed" if invalid_point_in_time == 0 else "failed",
            "severity": "error",
            "message": "公司行动生效、可知与入库时间检查完成。",
            "evidence": {"invalid_count": invalid_point_in_time},
        },
    ]


def _quality_findings(
    product_code: str,
    rows: list[MaterializationRow],
) -> list[dict[str, Any]]:
    if product_code == "cn_a_daily_bars":
        return _daily_bar_quality_findings(
            [row for row in rows if isinstance(row, DailyBarMaterializationRow)]
        )
    if product_code == "cn_a_trade_calendar":
        return _trade_calendar_quality_findings(
            [row for row in rows if isinstance(row, TradeCalendarMaterializationRow)]
        )
    if product_code == "cn_a_trading_statuses":
        return _trading_status_quality_findings(
            [row for row in rows if isinstance(row, TradingStatusMaterializationRow)]
        )
    if product_code == "cn_a_adj_factors":
        return _adjustment_factor_quality_findings(
            [row for row in rows if isinstance(row, AdjustmentFactorMaterializationRow)]
        )
    if product_code == "cn_a_corporate_actions":
        return _corporate_action_quality_findings(
            [row for row in rows if isinstance(row, CorporateActionMaterializationRow)]
        )
    raise DataProductError("未找到数据产品质量策略。")


def _rows_from_normalized_bars(
    bars: list[NormalizedDailyBar],
    *,
    provider_code: str,
    known_at: datetime,
) -> list[DailyBarMaterializationRow]:
    return [
        DailyBarMaterializationRow(
            market=bar.market,
            symbol=bar.symbol,
            trade_date=bar.trade_date,
            open=bar.open,
            high=bar.high,
            low=bar.low,
            close=bar.close,
            volume=bar.volume,
            amount=bar.amount,
            provider_code=provider_code,
            known_at=known_at,
        )
        for bar in bars
    ]


def _rows_from_normalized_adjustment_factors(
    db: Session,
    factors: list[NormalizedAdjustmentFactor],
    *,
    provider_code: str,
    known_at: datetime,
) -> list[AdjustmentFactorMaterializationRow]:
    rows: list[AdjustmentFactorMaterializationRow] = []
    for factor in factors:
        instrument = get_instrument_by_market_symbol(
            db,
            market_code=factor.market,
            symbol=factor.symbol,
            as_of=factor.trade_date,
        )
        if instrument is None:
            raise DataProductError(f"复权因子无法解析永久证券身份：{factor.market}/{factor.symbol}")
        source_hash = (
            factor.source_hash
            or hashlib.sha256(
                json.dumps(
                    {
                        "market": factor.market,
                        "symbol": factor.symbol,
                        "trade_date": factor.trade_date.isoformat(),
                        "adj_factor": str(factor.adj_factor),
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
        )
        rows.append(
            AdjustmentFactorMaterializationRow(
                market=factor.market,
                instrument_id=instrument.id,
                symbol=factor.symbol,
                trade_date=factor.trade_date,
                adj_factor=factor.adj_factor,
                source_hash=source_hash,
                known_at=known_at,
                ingested_at=known_at,
                provider_code=provider_code,
            )
        )
    return rows


def _rows_from_normalized_corporate_actions(
    db: Session,
    actions: list[NormalizedCorporateAction],
    *,
    provider_code: str,
    ingested_at: datetime,
) -> list[CorporateActionMaterializationRow]:
    rows: list[CorporateActionMaterializationRow] = []
    for action in actions:
        instrument = get_instrument_by_market_symbol(
            db,
            market_code=action.market,
            symbol=action.symbol,
            as_of=action.ex_date,
        )
        if instrument is None:
            raise DataProductError(f"公司行动无法解析永久证券身份：{action.market}/{action.symbol}")
        known_at = datetime.combine(
            action.known_date,
            time.max,
            tzinfo=now_china().tzinfo,
        )
        if known_at > ingested_at:
            known_at = ingested_at
        rows.append(
            CorporateActionMaterializationRow(
                market=action.market,
                instrument_id=instrument.id,
                symbol=action.symbol,
                action_type=action.action_type,
                source_event_id=action.source_event_id,
                source_hash=action.source_hash,
                ex_date=action.ex_date,
                record_date=action.record_date,
                payable_date=action.payable_date,
                effective_at=datetime.combine(
                    action.ex_date,
                    time.min,
                    tzinfo=now_china().tzinfo,
                ),
                known_at=known_at,
                ingested_at=ingested_at,
                status=action.status,
                terms=dict(action.terms),
                provider_code=provider_code,
            )
        )
    return rows


def _serialize_raw_result(result: RawDataResult) -> bytes:
    return json.dumps(
        result.payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")


def _persist_raw_results(
    db: Session,
    *,
    run: DataPipelineRun,
    results: list[RawDataResult],
    object_storage: ObjectStorage,
) -> list[DataRawObject]:
    raw_objects: list[DataRawObject] = []
    for index, result in enumerate(results):
        content = _serialize_raw_result(result)
        sha256 = hashlib.sha256(content).hexdigest()
        artifact = object_storage.put_bytes(
            object_key=(
                f"data-products/{run.product_code}/raw/{run.id}/"
                f"{index:05d}-{result.provider_code}-{result.api_name}-{sha256[:12]}.json"
            ),
            content=content,
            media_type="application/json",
        )
        raw_object = DataRawObject(
            pipeline_run_id=run.id,
            provider_code=result.provider_code,
            object_key=artifact.object_key,
            storage_backend=artifact.backend,
            bucket=artifact.bucket,
            media_type="application/json",
            content_encoding=None,
            size_bytes=artifact.size_bytes,
            sha256=artifact.sha256,
            row_count=result.row_count,
            request_summary={
                "api_name": result.api_name,
                "params": result.params,
                "fields": result.fields,
                "adapter_version": f"{run.product_code}.raw.v1",
            },
            complete=True,
        )
        db.add(raw_object)
        raw_objects.append(raw_object)
    db.flush()
    return raw_objects


def _raw_result_from_object(
    *,
    raw_object: DataRawObject,
    object_storage: ObjectStorage,
    settings: Settings,
) -> RawDataResult:
    content = object_storage.get_bytes(
        object_key=raw_object.object_key,
        max_bytes=settings.artifact_download_limit_bytes,
        expected_sha256=raw_object.sha256,
    )
    payload = json.loads(content)
    if not isinstance(payload, dict) or not isinstance(payload.get("rows"), list):
        raise DataProductError(f"RawObject {raw_object.id} 的 payload 格式无效。")
    rows = [
        {str(key): value for key, value in row.items()}
        for row in payload["rows"]
        if isinstance(row, dict)
    ]
    summary = raw_object.request_summary
    params = summary.get("params", {})
    fields = summary.get("fields", [])
    return RawDataResult(
        provider_code=raw_object.provider_code,
        api_name=str(summary.get("api_name") or "unknown"),
        params=dict(params) if isinstance(params, dict) else {},
        fields=[str(field) for field in fields] if isinstance(fields, list) else [],
        rows=rows,
    )


def _load_replay_raw_objects(
    db: Session,
    *,
    run: DataPipelineRun,
) -> list[DataRawObject]:
    raw_object_ids = run.scope.get("raw_object_ids")
    ids = [str(raw_id) for raw_id in raw_object_ids] if isinstance(raw_object_ids, list) else []
    raw_objects = list(
        db.scalars(
            select(DataRawObject)
            .join(DataPipelineRun, DataPipelineRun.id == DataRawObject.pipeline_run_id)
            .where(
                DataRawObject.id.in_(ids),
                DataPipelineRun.product_code == run.product_code,
            )
            .order_by(DataRawObject.created_at)
        ).all()
    )
    if len(raw_objects) != len(set(ids)):
        raise DataProductError("部分 RawObject 不存在或不属于该数据产品。")
    return raw_objects


def _acquire_daily_bar_rows(
    db: Session,
    *,
    run: DataPipelineRun,
    settings: Settings,
    object_storage: ObjectStorage,
    raw_fetcher: ProductRawFetcher | None,
) -> tuple[list[DailyBarMaterializationRow], list[DataRawObject]]:
    if run.mode == "replay":
        raw_objects = _load_replay_raw_objects(db, run=run)
        raw_results = [
            _raw_result_from_object(
                raw_object=raw_object,
                object_storage=object_storage,
                settings=settings,
            )
            for raw_object in raw_objects
        ]
    else:
        provider_code = str(run.scope.get("provider_code") or "")
        start_text = run.scope.get("start")
        end_text = run.scope.get("end")
        symbols = run.scope.get("symbols")
        if (
            not provider_code
            or not isinstance(start_text, str)
            or not isinstance(end_text, str)
            or not isinstance(symbols, list)
        ):
            raise DataProductError("数据获取 Pipeline 缺少 provider、日期范围或证券范围。")
        fetcher = raw_fetcher or ProviderRawFetcher(db)
        raw_results = asyncio.run(
            fetch_daily_bar_raw_results(
                raw_fetcher=fetcher,
                provider_code=provider_code,
                symbols=[str(symbol) for symbol in symbols],
                start=date.fromisoformat(start_text),
                end=date.fromisoformat(end_text),
            )
        )
        raw_objects = _persist_raw_results(
            db,
            run=run,
            results=raw_results,
            object_storage=object_storage,
        )
        db.commit()
    bars = normalize_daily_bar_raw_results(raw_results)
    provider_codes = {result.provider_code for result in raw_results}
    if len(provider_codes) != 1:
        raise DataProductError("同一 canonical 分区不允许静默混合多个 provider。")
    provider_code = next(iter(provider_codes), "")
    return (
        _rows_from_normalized_bars(
            bars,
            provider_code=provider_code,
            known_at=now_china(),
        ),
        raw_objects,
    )


def _acquisition_scope(run: DataPipelineRun) -> tuple[str, date, date]:
    provider_code = str(run.scope.get("provider_code") or "")
    start_text = run.scope.get("start")
    end_text = run.scope.get("end")
    if not provider_code or not isinstance(start_text, str) or not isinstance(end_text, str):
        raise DataProductError("数据获取 Pipeline 缺少 provider 或日期范围。")
    return provider_code, date.fromisoformat(start_text), date.fromisoformat(end_text)


def _acquire_trade_calendar_rows(
    db: Session,
    *,
    run: DataPipelineRun,
    settings: Settings,
    object_storage: ObjectStorage,
    raw_fetcher: ProductRawFetcher | None,
) -> tuple[list[TradeCalendarMaterializationRow], list[DataRawObject]]:
    if run.mode == "replay":
        raw_objects = _load_replay_raw_objects(db, run=run)
        raw_results = [
            _raw_result_from_object(
                raw_object=raw_object,
                object_storage=object_storage,
                settings=settings,
            )
            for raw_object in raw_objects
        ]
    else:
        provider_code, start, end = _acquisition_scope(run)
        raw_results = asyncio.run(
            fetch_trade_calendar_raw_results(
                raw_fetcher=raw_fetcher or ProviderRawFetcher(db),
                provider_code=provider_code,
                start=start,
                end=end,
            )
        )
        raw_objects = _persist_raw_results(
            db,
            run=run,
            results=raw_results,
            object_storage=object_storage,
        )
        db.commit()
    calendars = normalize_trade_calendar_raw_results(raw_results)
    provider_codes = {result.provider_code for result in raw_results}
    if len(provider_codes) != 1:
        raise DataProductError("同一交易日历分区不允许静默混合多个 provider。")
    provider_code = next(iter(provider_codes), "")
    known_at = now_china()
    return (
        [
            TradeCalendarMaterializationRow(
                market=item.market,
                trade_date=item.trade_date,
                is_open=item.is_open,
                provider_code=provider_code,
                known_at=known_at,
            )
            for item in calendars
        ],
        raw_objects,
    )


def _acquire_trading_status_rows(
    db: Session,
    *,
    run: DataPipelineRun,
    settings: Settings,
    object_storage: ObjectStorage,
    raw_fetcher: ProductRawFetcher | None,
) -> tuple[list[TradingStatusMaterializationRow], list[DataRawObject]]:
    if run.mode == "replay":
        raw_objects = _load_replay_raw_objects(db, run=run)
        raw_results = [
            _raw_result_from_object(
                raw_object=raw_object,
                object_storage=object_storage,
                settings=settings,
            )
            for raw_object in raw_objects
        ]
        provider_codes = {result.provider_code for result in raw_results}
        if len(provider_codes) != 1:
            raise DataProductError("同一停复牌分区不允许静默混合多个 provider。")
        provider_code = next(iter(provider_codes), "")
        params = raw_results[0].params if raw_results else {}
        start = _parse_raw_request_date(params.get("start_date"))
        end = _parse_raw_request_date(params.get("end_date"))
        if start is None or end is None:
            raise DataProductError("停复牌 RawObject 缺少可重放的日期范围。")
    else:
        provider_code, start, end = _acquisition_scope(run)
        raw_results = asyncio.run(
            fetch_trading_status_raw_results(
                raw_fetcher=raw_fetcher or ProviderRawFetcher(db),
                provider_code=provider_code,
                start=start,
                end=end,
            )
        )
        raw_objects = _persist_raw_results(
            db,
            run=run,
            results=raw_results,
            object_storage=object_storage,
        )
        db.commit()
    events = normalize_trading_status_raw_results(raw_results)
    entries = build_trading_status_timeline_entries(
        db,
        start=start,
        end=end,
        raw_events=events,
    )
    known_at = now_china()
    return (
        [
            TradingStatusMaterializationRow(
                market="CN_A",
                instrument_id=entry.instrument_id,
                symbol=entry.symbol,
                status=entry.status,
                reason=entry.reason,
                effective_at=entry.effective_at,
                known_at=known_at,
                ingested_at=known_at,
                provider_code=provider_code,
            )
            for entry in entries
        ],
        raw_objects,
    )


def _acquire_adjustment_factor_rows(
    db: Session,
    *,
    run: DataPipelineRun,
    settings: Settings,
    object_storage: ObjectStorage,
    raw_fetcher: ProductRawFetcher | None,
) -> tuple[list[AdjustmentFactorMaterializationRow], list[DataRawObject]]:
    if run.mode == "replay":
        raw_objects = _load_replay_raw_objects(db, run=run)
        raw_results = [
            _raw_result_from_object(
                raw_object=raw_object,
                object_storage=object_storage,
                settings=settings,
            )
            for raw_object in raw_objects
        ]
    else:
        provider_code, start, end = _acquisition_scope(run)
        symbols = run.scope.get("symbols")
        if not isinstance(symbols, list) or not symbols:
            raise DataProductError("复权因子获取 Pipeline 缺少证券范围。")
        raw_results = asyncio.run(
            fetch_adjustment_factor_raw_results(
                raw_fetcher=raw_fetcher or ProviderRawFetcher(db),
                provider_code=provider_code,
                symbols=[str(symbol) for symbol in symbols],
                start=start,
                end=end,
            )
        )
        raw_objects = _persist_raw_results(
            db,
            run=run,
            results=raw_results,
            object_storage=object_storage,
        )
        db.commit()
    provider_codes = {result.provider_code for result in raw_results}
    if len(provider_codes) != 1:
        raise DataProductError("同一复权因子分区不允许静默混合多个 provider。")
    provider_code = next(iter(provider_codes), "")
    factors = normalize_adjustment_factor_raw_results(raw_results)
    return (
        _rows_from_normalized_adjustment_factors(
            db,
            factors,
            provider_code=provider_code,
            known_at=now_china(),
        ),
        raw_objects,
    )


def _acquire_corporate_action_rows(
    db: Session,
    *,
    run: DataPipelineRun,
    settings: Settings,
    object_storage: ObjectStorage,
    raw_fetcher: ProductRawFetcher | None,
) -> tuple[list[CorporateActionMaterializationRow], list[DataRawObject]]:
    if run.mode == "replay":
        raw_objects = _load_replay_raw_objects(db, run=run)
        raw_results = [
            _raw_result_from_object(
                raw_object=raw_object,
                object_storage=object_storage,
                settings=settings,
            )
            for raw_object in raw_objects
        ]
    else:
        provider_code, _, _ = _acquisition_scope(run)
        symbols = run.scope.get("symbols")
        if not isinstance(symbols, list) or not symbols:
            raise DataProductError("公司行动获取 Pipeline 缺少证券范围。")
        raw_results = asyncio.run(
            fetch_corporate_action_raw_results(
                raw_fetcher=raw_fetcher or ProviderRawFetcher(db),
                provider_code=provider_code,
                symbols=[str(symbol) for symbol in symbols],
            )
        )
        raw_objects = _persist_raw_results(
            db,
            run=run,
            results=raw_results,
            object_storage=object_storage,
        )
        db.commit()
    provider_codes = {result.provider_code for result in raw_results}
    if len(provider_codes) != 1:
        raise DataProductError("同一公司行动分区不允许静默混合多个 provider。")
    provider_code = next(iter(provider_codes), "")
    actions = normalize_corporate_action_raw_results(raw_results)
    start, end = _scope_dates(run.scope)
    if start is not None:
        actions = [action for action in actions if action.ex_date >= start]
    if end is not None:
        actions = [action for action in actions if action.ex_date <= end]
    return (
        _rows_from_normalized_corporate_actions(
            db,
            actions,
            provider_code=provider_code,
            ingested_at=now_china(),
        ),
        raw_objects,
    )


def _parse_raw_request_date(value: object) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    if len(text) == 8 and text.isdigit():
        return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _update_daily_bar_hot_projection(
    db: Session,
    *,
    rows: list[DailyBarMaterializationRow],
) -> tuple[int, int]:
    if not rows:
        return 0, 0
    provider_code = rows[0].provider_code
    provider_record = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == provider_code)
    )
    if provider_record is None or not provider_record.is_active:
        raise DataProductError("RawObject 对应的数据源不存在或未启用。")
    inserted = 0
    updated = 0
    for row in rows:
        was_inserted = upsert_daily_bar(
            db,
            provider_record=provider_record,
            bar=NormalizedDailyBar(
                market=row.market,
                symbol=row.symbol,
                trade_date=row.trade_date,
                open=row.open,
                high=row.high,
                low=row.low,
                close=row.close,
                volume=row.volume,
                amount=row.amount,
                lineage={
                    "provider": row.provider_code,
                    "dataset": "cn_a_daily_bars",
                    "pipeline": "data_product.v2",
                },
            ),
        )
        inserted += int(was_inserted)
        updated += int(not was_inserted)
    return inserted, updated


def _update_trade_calendar_hot_projection(
    db: Session,
    *,
    rows: list[TradeCalendarMaterializationRow],
) -> tuple[int, int]:
    market = _cn_market(db)
    inserted = 0
    updated = 0
    for row in rows:
        calendar = db.scalar(
            select(MarketCalendar).where(
                MarketCalendar.market_id == market.id,
                MarketCalendar.trade_date == row.trade_date,
            )
        )
        note = f"{row.provider_code} 数据产品 Pipeline"
        if calendar is None:
            db.add(
                MarketCalendar(
                    market_id=market.id,
                    trade_date=row.trade_date,
                    is_open=row.is_open,
                    note=note,
                )
            )
            inserted += 1
            continue
        calendar.is_open = row.is_open
        calendar.note = note
        updated += 1
    db.flush()
    return inserted, updated


def _update_trading_status_hot_projection(
    db: Session,
    *,
    rows: list[TradingStatusMaterializationRow],
) -> tuple[int, int]:
    if not rows:
        return 0, 0
    return persist_trading_status_timeline_entries(
        db,
        entries=rows,
        provider_code=rows[0].provider_code,
        known_at=rows[0].known_at,
    )


def _active_provider_record(db: Session, provider_code: str) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == provider_code))
    if provider is None or not provider.is_active:
        raise DataProductError("RawObject 对应的数据源不存在或未启用。")
    return provider


def _update_adjustment_factor_hot_projection(
    db: Session,
    *,
    rows: list[AdjustmentFactorMaterializationRow],
) -> tuple[int, int]:
    if not rows:
        return 0, 0
    provider = _active_provider_record(db, rows[0].provider_code)
    inserted = 0
    updated = 0
    for row in rows:
        was_inserted = upsert_adjustment_factor(
            db,
            provider,
            NormalizedAdjustmentFactor(
                market=row.market,
                symbol=row.symbol,
                trade_date=row.trade_date,
                adj_factor=row.adj_factor,
                source_hash=row.source_hash,
                lineage={
                    "provider": row.provider_code,
                    "dataset": "cn_a_adj_factors",
                    "pipeline": "data_product.v2",
                },
            ),
        )
        stored = db.scalar(
            select(AdjustmentFactorRecord).where(
                AdjustmentFactorRecord.provider_id == provider.id,
                AdjustmentFactorRecord.instrument_id == row.instrument_id,
                AdjustmentFactorRecord.trade_date == row.trade_date,
                AdjustmentFactorRecord.source_hash == row.source_hash,
            )
        )
        if stored is None:
            raise DataProductError("复权因子热投影写入后无法读取对应版本。")
        stored.known_at = row.known_at
        stored.ingested_at = row.ingested_at
        inserted += int(was_inserted)
        updated += int(not was_inserted)
    db.flush()
    return inserted, updated


def _update_corporate_action_hot_projection(
    db: Session,
    *,
    rows: list[CorporateActionMaterializationRow],
) -> tuple[int, int]:
    if not rows:
        return 0, 0
    provider = _active_provider_record(db, rows[0].provider_code)
    inserted = 0
    updated = 0
    for row in rows:
        was_inserted = upsert_corporate_action(
            db,
            provider,
            NormalizedCorporateAction(
                market=row.market,
                symbol=row.symbol,
                action_type=row.action_type,
                source_event_id=row.source_event_id,
                source_hash=row.source_hash,
                ex_date=row.ex_date,
                record_date=row.record_date,
                payable_date=row.payable_date,
                known_date=row.known_at.date(),
                status=row.status,
                terms=dict(row.terms),
                lineage={
                    "provider": row.provider_code,
                    "dataset": "cn_a_corporate_actions",
                    "pipeline": "data_product.v2",
                },
            ),
        )
        stored = db.scalar(
            select(CorporateAction).where(
                CorporateAction.instrument_id == row.instrument_id,
                CorporateAction.provider_code == row.provider_code,
                CorporateAction.source_event_id == row.source_event_id,
                CorporateAction.source_hash == row.source_hash,
            )
        )
        if stored is None:
            raise DataProductError("公司行动热投影写入后无法读取对应版本。")
        stored.effective_at = row.effective_at
        stored.known_at = row.known_at
        stored.ingested_at = row.ingested_at
        inserted += int(was_inserted)
        updated += int(not was_inserted)
    db.flush()
    return inserted, updated


def _find_compatibility_data_job(
    db: Session,
    *,
    pipeline_run_id: str,
) -> DataJob | None:
    return db.scalar(select(DataJob).where(DataJob.pipeline_run_id == pipeline_run_id))


def _mark_compatibility_data_job_running(
    db: Session,
    *,
    run: DataPipelineRun,
) -> None:
    data_job = _find_compatibility_data_job(db, pipeline_run_id=run.id)
    if data_job is None:
        return
    data_job.status = "running"
    data_job.started_at = run.started_at
    data_job.finished_at = None
    data_job.error_message = None


def _complete_compatibility_data_job(
    db: Session,
    *,
    run: DataPipelineRun,
    snapshot: DatasetSnapshot,
    partition: CanonicalPartition,
    raw_objects: list[DataRawObject],
    inserted: int,
    updated: int,
    release: DatasetRelease | None,
) -> None:
    data_job = _find_compatibility_data_job(db, pipeline_run_id=run.id)
    if data_job is None:
        return
    raw_row_count = sum(raw_object.row_count or 0 for raw_object in raw_objects)
    data_job.status = "completed"
    data_job.started_at = run.started_at
    data_job.finished_at = run.finished_at
    data_job.records_fetched = raw_row_count or snapshot.row_count
    data_job.records_inserted = inserted
    data_job.records_updated = updated
    data_job.records_failed = 0
    data_job.error_message = None
    data_job.lineage = {
        **data_job.lineage,
        "pipeline_run_id": run.id,
        "snapshot_id": snapshot.id,
        "partition_ids": [partition.id],
        "raw_object_ids": [raw_object.id for raw_object in raw_objects],
        "release_alias": release.alias if release else None,
        "release_generation": release.generation if release else None,
    }


def _fail_compatibility_data_job(
    db: Session,
    *,
    run: DataPipelineRun,
    error: Exception,
) -> None:
    data_job = _find_compatibility_data_job(db, pipeline_run_id=run.id)
    if data_job is None:
        return
    data_job.status = "failed"
    data_job.started_at = run.started_at
    data_job.finished_at = run.finished_at
    data_job.error_message = str(error)[:4000]


def _materialization_effective_date(row: MaterializationRow) -> date:
    if isinstance(
        row,
        (
            DailyBarMaterializationRow,
            TradeCalendarMaterializationRow,
            AdjustmentFactorMaterializationRow,
        ),
    ):
        return row.trade_date
    if isinstance(row, CorporateActionMaterializationRow):
        return row.ex_date
    return row.effective_at.date()


def _materialization_known_at(row: MaterializationRow) -> datetime:
    return row.known_at


def execute_pipeline_run_use_case(
    db: Session,
    *,
    pipeline_run_id: str,
    settings: Settings,
    storage: ObjectStorage | None = None,
    raw_fetcher: ProductRawFetcher | None = None,
) -> DatasetSnapshotRead | None:
    run = db.scalar(
        select(DataPipelineRun).where(DataPipelineRun.id == pipeline_run_id).with_for_update()
    )
    if run is None:
        raise DataPipelineRunNotFoundError("未找到数据 Pipeline 运行记录。")
    acquisition_mode = run.mode in {"incremental", "backfill", "replay"}
    first_step_code = "fetch_raw" if acquisition_mode else "materialize_snapshot"
    job = claim_job(db, run.job_run_id, step_name=first_step_code)
    if job is None:
        snapshot = db.scalar(
            select(DatasetSnapshot).where(DatasetSnapshot.pipeline_run_id == run.id)
        )
        return _snapshot_read(snapshot) if snapshot else None
    timestamp = now_china()
    run.status = JobStatus.RUNNING.value
    run.started_at = timestamp
    _mark_compatibility_data_job_running(db, run=run)
    step = DataPipelineStepRun(
        pipeline_run_id=run.id,
        step_code=first_step_code,
        sequence=1,
        status=JobStatus.RUNNING.value,
        attempt=job.attempt,
        input_summary=run.scope,
        started_at=timestamp,
    )
    db.add(step)
    db.commit()

    try:
        object_storage = storage or build_object_storage(settings)
        raw_objects: list[DataRawObject] = []
        inserted = 0
        updated = 0
        rows: list[MaterializationRow]
        if acquisition_mode:
            if run.product_code == "cn_a_daily_bars":
                daily_rows, raw_objects = _acquire_daily_bar_rows(
                    db,
                    run=run,
                    settings=settings,
                    object_storage=object_storage,
                    raw_fetcher=raw_fetcher,
                )
                rows = list(daily_rows)
            elif run.product_code == "cn_a_trade_calendar":
                calendar_rows, raw_objects = _acquire_trade_calendar_rows(
                    db,
                    run=run,
                    settings=settings,
                    object_storage=object_storage,
                    raw_fetcher=raw_fetcher,
                )
                rows = list(calendar_rows)
            elif run.product_code == "cn_a_trading_statuses":
                status_rows, raw_objects = _acquire_trading_status_rows(
                    db,
                    run=run,
                    settings=settings,
                    object_storage=object_storage,
                    raw_fetcher=raw_fetcher,
                )
                rows = list(status_rows)
            elif run.product_code == "cn_a_adj_factors":
                factor_rows, raw_objects = _acquire_adjustment_factor_rows(
                    db,
                    run=run,
                    settings=settings,
                    object_storage=object_storage,
                    raw_fetcher=raw_fetcher,
                )
                rows = list(factor_rows)
            elif run.product_code == "cn_a_corporate_actions":
                action_rows, raw_objects = _acquire_corporate_action_rows(
                    db,
                    run=run,
                    settings=settings,
                    object_storage=object_storage,
                    raw_fetcher=raw_fetcher,
                )
                rows = list(action_rows)
            else:
                raise DataProductError("未找到数据产品获取器。")
            step.status = JobStatus.SUCCEEDED.value
            step.output_summary = {
                "raw_object_ids": [raw_object.id for raw_object in raw_objects],
                "raw_object_count": len(raw_objects),
                "raw_row_count": sum(raw_object.row_count or 0 for raw_object in raw_objects),
            }
            step.finished_at = now_china()
            step = DataPipelineStepRun(
                pipeline_run_id=run.id,
                step_code="normalize_publish",
                sequence=2,
                status=JobStatus.RUNNING.value,
                attempt=job.attempt,
                input_summary={"raw_object_ids": [raw_object.id for raw_object in raw_objects]},
                started_at=now_china(),
            )
            db.add(step)
            db.commit()
        else:
            if run.product_code == "cn_a_daily_bars":
                rows = list(_load_daily_bars(db, run.scope))
            elif run.product_code == "cn_a_trade_calendar":
                rows = list(
                    _load_trade_calendar(
                        db,
                        run.scope,
                        provider_code="hot_projection",
                        known_at=now_china(),
                    )
                )
            elif run.product_code == "cn_a_trading_statuses":
                rows = list(_load_trading_statuses(db, run.scope))
            elif run.product_code == "cn_a_adj_factors":
                rows = list(_load_adjustment_factors(db, run.scope))
            elif run.product_code == "cn_a_corporate_actions":
                rows = list(_load_corporate_actions(db, run.scope))
            else:
                raise DataProductError("未找到数据产品物化器。")
        findings = _quality_findings(run.product_code, rows)
        if any(finding["status"] == "failed" for finding in findings):
            raise DataProductError(
                "数据质量门未通过："
                + "；".join(
                    finding["message"] for finding in findings if finding["status"] == "failed"
                )
            )
        if acquisition_mode:
            if run.product_code == "cn_a_daily_bars":
                inserted, updated = _update_daily_bar_hot_projection(
                    db,
                    rows=[row for row in rows if isinstance(row, DailyBarMaterializationRow)],
                )
            elif run.product_code == "cn_a_trade_calendar":
                inserted, updated = _update_trade_calendar_hot_projection(
                    db,
                    rows=[row for row in rows if isinstance(row, TradeCalendarMaterializationRow)],
                )
            elif run.product_code == "cn_a_trading_statuses":
                inserted, updated = _update_trading_status_hot_projection(
                    db,
                    rows=[row for row in rows if isinstance(row, TradingStatusMaterializationRow)],
                )
            elif run.product_code == "cn_a_adj_factors":
                inserted, updated = _update_adjustment_factor_hot_projection(
                    db,
                    rows=[
                        row for row in rows if isinstance(row, AdjustmentFactorMaterializationRow)
                    ],
                )
            elif run.product_code == "cn_a_corporate_actions":
                inserted, updated = _update_corporate_action_hot_projection(
                    db,
                    rows=[
                        row for row in rows if isinstance(row, CorporateActionMaterializationRow)
                    ],
                )
        update_job_progress(db, job, progress=35, current_step="write_parquet")
        table = _build_product_table(run.product_code, rows)
        parquet_buffer = io.BytesIO()
        pq.write_table(table, parquet_buffer, compression="zstd")
        parquet_content = parquet_buffer.getvalue()
        schema_hash = hashlib.sha256(str(table.schema).encode("utf-8")).hexdigest()
        product_path = f"data-products/{run.product_code}/runs/{run.id}"
        partition_artifact = object_storage.put_bytes(
            object_key=f"{product_path}/part-00000.parquet",
            content=parquet_content,
            media_type="application/vnd.apache.parquet",
        )
        dates = [_materialization_effective_date(row) for row in rows]
        scope_start, scope_end = _scope_dates(run.scope)
        if (
            run.product_code == "cn_a_corporate_actions"
            and scope_start is not None
            and scope_end is not None
        ):
            coverage_start = scope_start
            coverage_end = scope_end
        elif dates:
            coverage_start = min(dates)
            coverage_end = max(dates)
        else:
            raise DataProductError("数据产品缺少可证明的有效范围。")
        known_values = [_materialization_known_at(row) for row in rows]
        fallback_known_at = now_china()
        known_start = min(known_values) if known_values else fallback_known_at
        known_end = max(known_values) if known_values else fallback_known_at
        partition = CanonicalPartition(
            pipeline_run_id=run.id,
            product_code=run.product_code,
            schema_version=1,
            partition_key={
                "market": "CN_A",
                "start": coverage_start.isoformat(),
                "end": coverage_end.isoformat(),
            },
            object_key=partition_artifact.object_key,
            storage_backend=partition_artifact.backend,
            bucket=partition_artifact.bucket,
            size_bytes=partition_artifact.size_bytes,
            sha256=partition_artifact.sha256,
            schema_hash=schema_hash,
            row_count=len(rows),
            effective_start=coverage_start,
            effective_end=coverage_end,
            known_start=known_start,
            known_end=known_end,
            status="ready",
        )
        db.add(partition)
        db.flush()
        for sequence, raw_object in enumerate(raw_objects):
            db.add(
                CanonicalPartitionInput(
                    partition_id=partition.id,
                    raw_object_id=raw_object.id,
                    sequence=sequence,
                )
            )
        for finding in findings:
            db.add(
                DataQualityCheckResult(
                    pipeline_run_id=run.id,
                    partition_id=partition.id,
                    **finding,
                )
            )
        update_job_progress(db, job, progress=70, current_step="write_manifest")
        snapshot = DatasetSnapshot(
            product_code=run.product_code,
            product_spec_id=run.product_spec_id,
            source_policy_id=run.source_policy_id,
            pipeline_run_id=run.id,
            status="ready",
            as_of=now_china(),
            quality_status="passed",
            manifest_object_key=f"{product_path}/manifest.json",
            manifest_sha256="pending",
            schema_hash=schema_hash,
            row_count=len(rows),
            effective_start=coverage_start,
            effective_end=coverage_end,
            findings=findings,
            created_by_user_id=run.requested_by_user_id,
        )
        db.add(snapshot)
        db.flush()
        manifest = {
            "snapshot_id": snapshot.id,
            "product_code": run.product_code,
            "product_spec_version": 1,
            "as_of": snapshot.as_of.isoformat(),
            "quality_status": snapshot.quality_status,
            "schema_hash": schema_hash,
            "row_count": len(rows),
            "effective_range": [
                coverage_start.isoformat(),
                coverage_end.isoformat(),
            ],
            "partitions": [
                {
                    "id": partition.id,
                    "object_key": partition.object_key,
                    "sha256": partition.sha256,
                    "row_count": partition.row_count,
                    "raw_object_ids": [raw_object.id for raw_object in raw_objects],
                }
            ],
            "raw_objects": [
                {
                    "id": raw_object.id,
                    "provider_code": raw_object.provider_code,
                    "object_key": raw_object.object_key,
                    "sha256": raw_object.sha256,
                    "row_count": raw_object.row_count,
                }
                for raw_object in raw_objects
            ],
        }
        manifest_artifact = object_storage.put_bytes(
            object_key=snapshot.manifest_object_key,
            content=json.dumps(
                manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8"),
            media_type="application/json",
        )
        snapshot.manifest_sha256 = manifest_artifact.sha256
        db.add(DatasetSnapshotPartition(snapshot_id=snapshot.id, partition_id=partition.id))
        release: DatasetRelease | None = None
        if run.release_alias:
            generation = (
                db.scalar(
                    select(func.max(DatasetRelease.generation)).where(
                        DatasetRelease.product_code == run.product_code,
                        DatasetRelease.alias == run.release_alias,
                    )
                )
                or 0
            ) + 1
            release = DatasetRelease(
                product_code=run.product_code,
                alias=run.release_alias,
                generation=generation,
                snapshot_id=snapshot.id,
                released_by_user_id=run.requested_by_user_id,
                reason=str(run.scope.get("release_reason") or "生成可复现的数据快照"),
            )
            db.add(release)
        timestamp = now_china()
        step.status = JobStatus.SUCCEEDED.value
        step.output_summary = {
            "snapshot_id": snapshot.id,
            "partition_id": partition.id,
            "row_count": len(rows),
            "raw_object_count": len(raw_objects),
            "records_inserted": inserted,
            "records_updated": updated,
            "release_alias": release.alias if release else None,
        }
        step.finished_at = timestamp
        run.status = JobStatus.SUCCEEDED.value
        run.stats = step.output_summary
        run.finished_at = timestamp
        _complete_compatibility_data_job(
            db,
            run=run,
            snapshot=snapshot,
            partition=partition,
            raw_objects=raw_objects,
            inserted=inserted,
            updated=updated,
            release=release,
        )
        complete_job(db, job, result=run.stats, domain_run_id=run.id)
        db.commit()
        db.refresh(snapshot)
        return _snapshot_read(snapshot, [release.alias] if release else [])
    except Exception as exc:
        db.rollback()
        run = db.get(DataPipelineRun, pipeline_run_id)
        job = db.get(JobRun, run.job_run_id) if run else None
        if run is not None:
            timestamp = now_china()
            run.status = JobStatus.FAILED.value
            run.error_code = "pipeline_execution_failed"
            run.error_message = str(exc)[:4000]
            run.finished_at = timestamp
            active_step = db.scalar(
                select(DataPipelineStepRun)
                .where(DataPipelineStepRun.pipeline_run_id == run.id)
                .order_by(DataPipelineStepRun.created_at.desc())
                .limit(1)
            )
            if active_step is not None and active_step.status == JobStatus.RUNNING.value:
                active_step.status = JobStatus.FAILED.value
                active_step.error_message = str(exc)[:4000]
                active_step.finished_at = timestamp
            _fail_compatibility_data_job(db, run=run, error=exc)
        if job is not None and job.status in {
            JobStatus.QUEUED.value,
            JobStatus.RUNNING.value,
        }:
            fail_job(
                db,
                job,
                error_code="pipeline_execution_failed",
                error_message=str(exc),
            )
        db.commit()
        raise


def dispatch_data_outbox_use_case(
    db: Session, *, send_task: Any, queue: str, limit: int = 50
) -> int:
    events = list(
        db.scalars(
            select(DataOutboxEvent)
            .where(
                DataOutboxEvent.status == "pending",
                DataOutboxEvent.available_at <= now_china(),
            )
            .order_by(DataOutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
    )
    published = 0
    for event in events:
        try:
            async_result = send_task(
                "wealth_quant.data.execute_pipeline",
                args=[event.aggregate_id],
                queue=queue,
            )
            event.status = "published"
            event.published_at = now_china()
            event.attempt_count += 1
            event.last_error = None
            job = db.scalar(select(JobRun).where(JobRun.domain_run_id == event.aggregate_id))
            if job is not None:
                job.celery_task_id = str(async_result.id)
            published += 1
        except Exception as exc:
            event.attempt_count += 1
            event.last_error = str(exc)[:4000]
    db.commit()
    return published


def _snapshot_partitions(
    db: Session,
    *,
    snapshot_id: str,
) -> tuple[DatasetSnapshot, list[CanonicalPartition]]:
    snapshot = db.get(DatasetSnapshot, snapshot_id)
    if snapshot is None:
        raise DatasetSnapshotNotFoundError("未找到该数据快照。")
    partitions = list(
        db.scalars(
            select(CanonicalPartition)
            .join(
                DatasetSnapshotPartition,
                DatasetSnapshotPartition.partition_id == CanonicalPartition.id,
            )
            .where(DatasetSnapshotPartition.snapshot_id == snapshot_id)
            .order_by(CanonicalPartition.created_at)
        ).all()
    )
    if not partitions:
        raise DatasetSnapshotNotFoundError("数据快照缺少可读取分区。")
    return snapshot, partitions


def query_snapshot_data(
    db: Session,
    *,
    snapshot_id: str,
    settings: Settings,
    limit: int,
    symbols: list[str] | None = None,
    start: date | None = None,
    end: date | None = None,
    storage: ObjectStorage | None = None,
) -> DataSnapshotQueryRead:
    if start and end and start > end:
        raise DataProductError("开始日期不能晚于结束日期。")
    normalized_symbols = sorted(
        set(symbol.strip().upper() for symbol in symbols or [] if symbol.strip())
    )
    if len(normalized_symbols) > 100:
        raise DataProductError("单次 Snapshot 查询最多允许 100 个证券代码。")
    snapshot, partitions = _snapshot_partitions(db, snapshot_id=snapshot_id)
    object_storage = storage or build_object_storage(settings)
    connection = duckdb.connect(database=":memory:")
    query_engine = "duckdb-arrow"
    try:
        if isinstance(object_storage, LocalObjectStorage):
            paths = [
                object_storage.resolve_path_for_query(
                    object_key=partition.object_key,
                    max_bytes=settings.artifact_download_limit_bytes,
                    expected_sha256=partition.sha256,
                )
                for partition in partitions
            ]
            connection.read_parquet(paths).create_view("snapshot_data")
            query_engine = "duckdb-parquet"
        else:
            tables = [
                pq.read_table(
                    io.BytesIO(
                        object_storage.get_bytes(
                            object_key=partition.object_key,
                            max_bytes=settings.artifact_download_limit_bytes,
                            expected_sha256=partition.sha256,
                        )
                    )
                )
                for partition in partitions
            ]
            table = tables[0] if len(tables) == 1 else pa.concat_tables(tables)
            connection.register("snapshot_data", table)

        clauses: list[str] = []
        params: list[object] = []
        if normalized_symbols:
            if snapshot.product_code == "cn_a_trade_calendar":
                raise DataProductError("交易日历 Snapshot 不支持证券代码筛选。")
            clauses.append("symbol IN (" + ", ".join("?" for _ in normalized_symbols) + ")")
            params.extend(normalized_symbols)
        date_field = {
            "cn_a_trading_statuses": "effective_at",
            "cn_a_corporate_actions": "ex_date",
        }.get(snapshot.product_code, "trade_date")
        if start:
            clauses.append(f"CAST({date_field} AS DATE) >= ?")
            params.append(start)
        if end:
            clauses.append(f"CAST({date_field} AS DATE) <= ?")
            params.append(end)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        count_row = connection.execute(
            f"SELECT count(*) FROM snapshot_data{where}",
            params,
        ).fetchone()
        if count_row is None:
            raise DataProductError("Snapshot 行数查询未返回结果。")
        total_rows = int(count_row[0])
        selected_by_product = {
            "cn_a_daily_bars": (
                "market, symbol, trade_date, open, high, low, close, volume, amount, "
                "provider_code, known_at"
            ),
            "cn_a_trade_calendar": ("market, trade_date, is_open, provider_code, known_at"),
            "cn_a_trading_statuses": (
                "market, instrument_id, symbol, status, reason, effective_at, known_at, "
                "ingested_at, provider_code"
            ),
            "cn_a_adj_factors": (
                "market, instrument_id, symbol, trade_date, adj_factor, source_hash, "
                "known_at, ingested_at, provider_code"
            ),
            "cn_a_corporate_actions": (
                "market, instrument_id, symbol, action_type, source_event_id, source_hash, "
                "ex_date, record_date, payable_date, effective_at, known_at, ingested_at, "
                "status, terms_json, provider_code"
            ),
        }
        selected = selected_by_product.get(snapshot.product_code)
        if selected is None:
            raise DataProductError("该数据产品尚未注册 Snapshot 查询投影。")
        order_by = {
            "cn_a_daily_bars": "trade_date, symbol",
            "cn_a_trade_calendar": "trade_date",
            "cn_a_trading_statuses": "effective_at, symbol, known_at",
            "cn_a_adj_factors": "trade_date, symbol, known_at",
            "cn_a_corporate_actions": "ex_date, symbol, source_event_id, known_at",
        }[snapshot.product_code]
        table = connection.execute(
            (f"SELECT {selected} FROM snapshot_data{where} ORDER BY {order_by} LIMIT ?"),
            [*params, limit],
        ).to_arrow_table()
        rows = table.to_pylist()
    finally:
        connection.close()
    return DataSnapshotQueryRead(
        snapshot_id=snapshot.id,
        product_code=snapshot.product_code,
        total_rows=total_rows,
        limit=limit,
        rows=rows,
        query_engine=query_engine,
        filters={
            "symbols": normalized_symbols,
            "start": start.isoformat() if start else None,
            "end": end.isoformat() if end else None,
        },
    )


def query_snapshot_preview(
    db: Session,
    *,
    snapshot_id: str,
    settings: Settings,
    limit: int,
    storage: ObjectStorage | None = None,
) -> DataSnapshotPreviewRead:
    result = query_snapshot_data(
        db,
        snapshot_id=snapshot_id,
        settings=settings,
        limit=limit,
        storage=storage,
    )
    return DataSnapshotPreviewRead(
        snapshot_id=result.snapshot_id,
        product_code=result.product_code,
        total_rows=result.total_rows,
        limit=limit,
        rows=result.rows,
    )
