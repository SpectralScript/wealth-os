from __future__ import annotations

import hashlib
import io
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.artifacts.storage import LocalObjectStorage, ObjectStorage, build_object_storage
from app.core.config import Settings
from app.core.time import CHINA_TZ
from app.models.data_product import (
    CanonicalPartition,
    DatasetRelease,
    DatasetSnapshot,
    DatasetSnapshotPartition,
)
from app.models.market import Instrument, InstrumentTradingStatus, MarketCalendar

MARKET_STATE_PRODUCT_CODES = (
    "cn_a_trade_calendar",
    "cn_a_trading_statuses",
)


class MarketStateDatasetReferenceError(ValueError):
    pass


@dataclass(frozen=True)
class FrozenMarketStateDatasetReference:
    product_code: str
    snapshot_id: str | None
    release_id: str | None
    read_mode: str
    query_summary: dict[str, object]


@dataclass(frozen=True)
class SnapshotMarketCalendar:
    trade_date: date
    is_open: bool


@dataclass(frozen=True)
class SnapshotInstrumentTradingStatus:
    instrument_id: str
    symbol: str
    status: str
    reason: str | None
    effective_at: datetime
    known_at: datetime
    provider_code: str


def resolve_market_state_dataset_references(
    db: Session,
    *,
    trade_date: date,
) -> dict[str, FrozenMarketStateDatasetReference]:
    return {
        product_code: _resolve_reference(
            db,
            product_code=product_code,
            trade_date=trade_date,
        )
        for product_code in MARKET_STATE_PRODUCT_CODES
    }


def _resolve_reference(
    db: Session,
    *,
    product_code: str,
    trade_date: date,
) -> FrozenMarketStateDatasetReference:
    release = db.scalar(
        select(DatasetRelease)
        .where(
            DatasetRelease.product_code == product_code,
            DatasetRelease.alias == "production",
        )
        .order_by(DatasetRelease.generation.desc())
        .limit(1)
    )
    if release is None:
        return FrozenMarketStateDatasetReference(
            product_code=product_code,
            snapshot_id=None,
            release_id=None,
            read_mode="legacy_hot_projection",
            query_summary={
                "product_code": product_code,
                "trade_date": trade_date.isoformat(),
                "selection_mode": "legacy_fallback",
            },
        )
    snapshot = db.get(DatasetSnapshot, release.snapshot_id)
    if (
        snapshot is None
        or snapshot.product_code != product_code
        or snapshot.status != "ready"
        or snapshot.quality_status != "passed"
    ):
        raise MarketStateDatasetReferenceError(
            f"{product_code} production Release 引用的 Snapshot 未通过质量门。"
        )
    if (
        snapshot.effective_start is None
        or snapshot.effective_end is None
        or not snapshot.effective_start <= trade_date <= snapshot.effective_end
    ):
        raise MarketStateDatasetReferenceError(
            f"{product_code} production Snapshot 未覆盖 {trade_date.isoformat()}。"
        )
    return FrozenMarketStateDatasetReference(
        product_code=product_code,
        snapshot_id=snapshot.id,
        release_id=release.id,
        read_mode="dataset_snapshot",
        query_summary={
            "product_code": product_code,
            "trade_date": trade_date.isoformat(),
            "selection_mode": "production_release",
            "release_generation": release.generation,
            "snapshot_as_of": snapshot.as_of.isoformat(),
            "query_engine": "duckdb-parquet",
        },
    )


def load_market_calendar_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    trade_date: date,
    settings: Settings,
    storage: ObjectStorage | None = None,
) -> SnapshotMarketCalendar | None:
    table, connection = _open_snapshot(
        db,
        snapshot_id=snapshot_id,
        expected_product_code="cn_a_trade_calendar",
        settings=settings,
        storage=storage,
    )
    try:
        row = connection.execute(
            f"""
            SELECT trade_date, is_open
            FROM {table}
            WHERE trade_date = ?
            LIMIT 1
            """,
            [trade_date],
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return None
    return SnapshotMarketCalendar(trade_date=row[0], is_open=bool(row[1]))


def load_instrument_trading_status_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instrument_id: str,
    checked_at: datetime,
    settings: Settings,
    storage: ObjectStorage | None = None,
) -> SnapshotInstrumentTradingStatus | None:
    table, connection = _open_snapshot(
        db,
        snapshot_id=snapshot_id,
        expected_product_code="cn_a_trading_statuses",
        settings=settings,
        storage=storage,
    )
    query_time = _naive_china(checked_at)
    try:
        row = connection.execute(
            f"""
            SELECT instrument_id, symbol, status, reason, effective_at, known_at, provider_code
            FROM {table}
            WHERE instrument_id = ?
              AND effective_at <= ?
              AND known_at <= ?
            ORDER BY effective_at DESC, known_at DESC
            LIMIT 1
            """,
            [instrument_id, query_time, query_time],
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return None
    return SnapshotInstrumentTradingStatus(
        instrument_id=str(row[0]),
        symbol=str(row[1]),
        status=str(row[2]),
        reason=str(row[3]) if row[3] is not None else None,
        effective_at=_china_datetime(row[4]),
        known_at=_china_datetime(row[5]),
        provider_code=str(row[6]),
    )


def market_state_row_hash(payload: Mapping[str, object]) -> str:
    content = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def serialize_market_state_references(
    references: dict[str, FrozenMarketStateDatasetReference],
) -> dict[str, object]:
    return {
        product_code: {
            "snapshot_id": reference.snapshot_id,
            "release_id": reference.release_id,
            "read_mode": reference.read_mode,
            "query_summary": reference.query_summary,
        }
        for product_code, reference in references.items()
    }


def freeze_market_state_dataset_evidence(
    db: Session,
    *,
    instruments: list[Instrument],
    trade_date: date,
    checked_at: datetime,
    settings: Settings,
) -> tuple[dict[str, object], dict[str, dict[str, object]]]:
    references = resolve_market_state_dataset_references(db, trade_date=trade_date)
    calendar_reference = references["cn_a_trade_calendar"]
    status_reference = references["cn_a_trading_statuses"]
    calendar_snapshot = (
        load_market_calendar_from_snapshot(
            db,
            snapshot_id=calendar_reference.snapshot_id,
            trade_date=trade_date,
            settings=settings,
        )
        if calendar_reference.snapshot_id is not None
        else None
    )
    evidence_by_instrument: dict[str, dict[str, object]] = {}
    calendar_snapshot_hashes: set[str] = set()
    calendar_hot_hashes: set[str] = set()
    status_snapshot_hashes: set[str] = set()
    status_hot_hashes: set[str] = set()

    for instrument in instruments:
        hot_calendar = db.scalar(
            select(MarketCalendar).where(
                MarketCalendar.market_id == instrument.market_id,
                MarketCalendar.trade_date == trade_date,
            )
        )
        calendar_snapshot_payload = {
            "trade_date": trade_date.isoformat(),
            "is_open": calendar_snapshot.is_open if calendar_snapshot is not None else None,
        }
        calendar_hot_payload = {
            "trade_date": trade_date.isoformat(),
            "is_open": hot_calendar.is_open if hot_calendar is not None else None,
        }
        if calendar_reference.snapshot_id is not None and calendar_snapshot is None:
            raise MarketStateDatasetReferenceError(
                "交易日历 production Snapshot 未返回目标日期记录。"
            )
        if calendar_reference.snapshot_id is not None:
            snapshot_hash = market_state_row_hash(calendar_snapshot_payload)
            hot_hash = market_state_row_hash(calendar_hot_payload)
            calendar_snapshot_hashes.add(snapshot_hash)
            calendar_hot_hashes.add(hot_hash)
            if snapshot_hash != hot_hash:
                raise MarketStateDatasetReferenceError(
                    "交易日历 production Snapshot 与兼容热投影不一致。"
                )

        hot_status = db.scalar(
            select(InstrumentTradingStatus)
            .where(
                InstrumentTradingStatus.instrument_id == instrument.id,
                InstrumentTradingStatus.effective_at <= checked_at,
                InstrumentTradingStatus.known_at <= checked_at,
            )
            .order_by(
                InstrumentTradingStatus.effective_at.desc(),
                InstrumentTradingStatus.known_at.desc(),
                InstrumentTradingStatus.id.desc(),
            )
            .limit(1)
        )
        snapshot_status = (
            load_instrument_trading_status_from_snapshot(
                db,
                snapshot_id=status_reference.snapshot_id,
                instrument_id=instrument.id,
                checked_at=checked_at,
                settings=settings,
            )
            if status_reference.snapshot_id is not None
            else None
        )
        snapshot_status_payload = _status_payload(snapshot_status)
        hot_status_payload = _status_payload(hot_status)
        if status_reference.snapshot_id is not None and snapshot_status is None:
            raise MarketStateDatasetReferenceError(
                f"停复牌 production Snapshot 未覆盖证券 {instrument.symbol}。"
            )
        if status_reference.snapshot_id is not None:
            snapshot_hash = market_state_row_hash(snapshot_status_payload)
            hot_hash = market_state_row_hash(hot_status_payload)
            status_snapshot_hashes.add(snapshot_hash)
            status_hot_hashes.add(hot_hash)
            if snapshot_hash != hot_hash:
                raise MarketStateDatasetReferenceError(
                    f"{instrument.symbol} 停复牌 production Snapshot 与兼容热投影不一致。"
                )
        evidence_by_instrument[instrument.id] = {
            "calendar": calendar_snapshot_payload
            if calendar_reference.snapshot_id is not None
            else calendar_hot_payload,
            "instrument_trading_status": snapshot_status_payload
            if status_reference.snapshot_id is not None
            else hot_status_payload,
        }

    enhanced = {
        "cn_a_trade_calendar": FrozenMarketStateDatasetReference(
            product_code=calendar_reference.product_code,
            snapshot_id=calendar_reference.snapshot_id,
            release_id=calendar_reference.release_id,
            read_mode=calendar_reference.read_mode,
            query_summary={
                **calendar_reference.query_summary,
                "dual_read_status": (
                    "matched"
                    if calendar_reference.snapshot_id is not None
                    else "legacy_only"
                ),
                "snapshot_rows_sha256": sorted(calendar_snapshot_hashes),
                "legacy_rows_sha256": sorted(calendar_hot_hashes),
            },
        ),
        "cn_a_trading_statuses": FrozenMarketStateDatasetReference(
            product_code=status_reference.product_code,
            snapshot_id=status_reference.snapshot_id,
            release_id=status_reference.release_id,
            read_mode=status_reference.read_mode,
            query_summary={
                **status_reference.query_summary,
                "checked_at": checked_at.isoformat(),
                "dual_read_status": (
                    "matched" if status_reference.snapshot_id is not None else "legacy_only"
                ),
                "snapshot_rows_sha256": sorted(status_snapshot_hashes),
                "legacy_rows_sha256": sorted(status_hot_hashes),
            },
        ),
    }
    return serialize_market_state_references(enhanced), evidence_by_instrument


def end_of_trade_date(trade_date: date) -> datetime:
    return datetime.combine(trade_date, time.max, tzinfo=CHINA_TZ)


def _open_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    expected_product_code: str,
    settings: Settings,
    storage: ObjectStorage | None,
) -> tuple[str, duckdb.DuckDBPyConnection]:
    snapshot = db.get(DatasetSnapshot, snapshot_id)
    if (
        snapshot is None
        or snapshot.product_code != expected_product_code
        or snapshot.status != "ready"
        or snapshot.quality_status != "passed"
    ):
        raise MarketStateDatasetReferenceError("市场状态 Snapshot 不存在或未通过质量门。")
    partitions = list(
        db.scalars(
            select(CanonicalPartition)
            .join(
                DatasetSnapshotPartition,
                DatasetSnapshotPartition.partition_id == CanonicalPartition.id,
            )
            .where(DatasetSnapshotPartition.snapshot_id == snapshot_id)
            .order_by(CanonicalPartition.created_at)
        )
    )
    if not partitions:
        raise MarketStateDatasetReferenceError("市场状态 Snapshot 缺少可读取分区。")
    object_storage = storage or build_object_storage(settings)
    connection = duckdb.connect(database=":memory:")
    if isinstance(object_storage, LocalObjectStorage):
        paths = [
            object_storage.resolve_path_for_query(
                object_key=partition.object_key,
                max_bytes=settings.artifact_download_limit_bytes,
                expected_sha256=partition.sha256,
            )
            for partition in partitions
        ]
        connection.read_parquet(paths).create_view("market_state_snapshot")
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
        table: pa.Table = tables[0] if len(tables) == 1 else pa.concat_tables(tables)
        connection.register("market_state_snapshot", table)
    return "market_state_snapshot", connection


def _naive_china(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(CHINA_TZ).replace(tzinfo=None)


def _china_datetime(value: Any) -> datetime:
    if not isinstance(value, datetime):
        raise MarketStateDatasetReferenceError("市场状态 Snapshot 时间字段格式无效。")
    return value.replace(tzinfo=CHINA_TZ) if value.tzinfo is None else value.astimezone(CHINA_TZ)


def _status_payload(
    status: SnapshotInstrumentTradingStatus | InstrumentTradingStatus | None,
) -> dict[str, object]:
    return {
        "status": status.status if status is not None else "unknown",
        "reason": status.reason if status is not None else None,
        "effective_at": (
            _china_datetime(status.effective_at).isoformat() if status is not None else None
        ),
        "known_at": (
            _china_datetime(status.known_at).isoformat() if status is not None else None
        ),
        "provider_code": status.provider_code if status is not None else None,
    }
