"""交易日历与停复牌状态的生产 Release 消费边界。"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.application.quant_gateway import (
    QuantCanonicalDataReadRequest,
    QuantDataCatalogRequest,
    QuantGatewayError,
)
from app.core.canonical import stable_hash
from app.core.config import Settings
from app.core.time import CHINA_TZ
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models.market import Instrument

MARKET_STATE_ASSET_KEYS = (
    "cn_a_trade_calendar",
    "cn_a_trading_status",
)


class MarketStateDatasetReferenceError(ValueError):
    pass


@dataclass(frozen=True)
class FrozenMarketStateDatasetReference:
    asset_key: str
    snapshot_id: str
    release_id: str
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


@dataclass(frozen=True)
class _QuantReceipt:
    id: str
    receipt_hash: str
    result_hash: str


@dataclass(frozen=True)
class _QuantTable:
    rows: tuple[dict[str, object], ...]

    def to_pylist(self) -> list[dict[str, object]]:
        return [dict(row) for row in self.rows]


@dataclass(frozen=True)
class _QuantDataset:
    table: _QuantTable
    receipt: _QuantReceipt
    source_ids: tuple[str, ...] = ("wealth_quant",)


def resolve_market_state_dataset_references(
    db: Session,
    *,
    trade_date: date,
) -> dict[str, FrozenMarketStateDatasetReference]:
    return {
        asset_key: _resolve_reference(
            db,
            asset_key=asset_key,
            trade_date=trade_date,
        )
        for asset_key in MARKET_STATE_ASSET_KEYS
    }


def _resolve_reference(
    db: Session,
    *,
    asset_key: str,
    trade_date: date,
) -> FrozenMarketStateDatasetReference:
    del db
    try:
        entries = get_quant_gateway().list_data_snapshots(
            QuantDataCatalogRequest(asset_key=asset_key, include_quarantine=False, limit=100)
        )
    except QuantGatewayError as exc:
        raise MarketStateDatasetReferenceError(
            f"{asset_key} WealthQuant 目录读取失败：{exc}"
        ) from exc
    snapshot = next(
        (
            item
            for item in entries
            if item.disposition == "canonical" and item.quality_status == "pass"
        ),
        None,
    )
    if snapshot is None:
        raise MarketStateDatasetReferenceError(
            f"{asset_key} 没有质量通过的 canonical Snapshot。"
        )
    required_start = datetime.combine(trade_date, time.min, tzinfo=UTC)
    required_end = required_start + timedelta(days=1)
    if (
        min(
            (partition.effective_start for partition in snapshot.partitions),
            default=snapshot.as_of,
        )
        > required_start
        or max(
            (partition.effective_end for partition in snapshot.partitions),
            default=snapshot.as_of,
        )
        < required_end
    ):
        raise MarketStateDatasetReferenceError(
            f"{asset_key} production Snapshot 未覆盖 {trade_date.isoformat()}。"
        )
    return FrozenMarketStateDatasetReference(
        asset_key=asset_key,
        snapshot_id=snapshot.identity.snapshot_id,
        release_id=snapshot.identity.manifest_hash,
        read_mode="wealth_quant_snapshot",
        query_summary={
            "authority": "wealth_quant",
            "asset_key": asset_key,
            "trade_date": trade_date.isoformat(),
            "selection_mode": "production_release",
            "manifest_hash": snapshot.identity.manifest_hash,
        },
    )


def load_market_calendar_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    trade_date: date,
    settings: Settings,
    storage: object | None = None,
) -> SnapshotMarketCalendar | None:
    del storage
    reference = _resolve_explicit_reference(
        db,
        asset_key="cn_a_trade_calendar",
        snapshot_id=snapshot_id,
    )
    dataset = _query_market_state(
        db,
        settings=settings,
        reference=reference,
        input_name="trade_calendar",
        trade_date=trade_date,
        checked_at=end_of_trade_date(trade_date),
        entity_ids=(),
        selected_fields=("session_date", "is_open", "known_at", "ingested_at"),
    )
    rows = dataset.table.to_pylist()
    if not rows:
        return None
    if len(rows) != 1:
        raise MarketStateDatasetReferenceError("交易日历返回了重复日期记录。")
    return SnapshotMarketCalendar(
        trade_date=_as_date(rows[0]["session_date"]),
        is_open=bool(rows[0]["is_open"]),
    )


def load_instrument_trading_status_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instrument_id: str,
    checked_at: datetime,
    settings: Settings,
    storage: object | None = None,
) -> SnapshotInstrumentTradingStatus | None:
    del storage
    reference = _resolve_explicit_reference(
        db,
        asset_key="cn_a_trading_status",
        snapshot_id=snapshot_id,
    )
    dataset = _query_market_state(
        db,
        settings=settings,
        reference=reference,
        input_name="trading_status",
        trade_date=checked_at.date(),
        checked_at=checked_at,
        entity_ids=(instrument_id,),
        selected_fields=(
            "instrument_id",
            "session_date",
            "status",
            "reason",
            "known_at",
            "ingested_at",
        ),
    )
    rows = dataset.table.to_pylist()
    if not rows:
        return None
    row = rows[-1]
    session_date = _as_date(row["session_date"])
    return SnapshotInstrumentTradingStatus(
        instrument_id=str(row["instrument_id"]),
        symbol=str(row["instrument_id"]),
        status=str(row["status"]),
        reason=str(row["reason"]) if row["reason"] is not None else None,
        effective_at=datetime.combine(session_date, time.min, tzinfo=CHINA_TZ),
        known_at=_aware_china(row["known_at"]),
        provider_code=dataset.source_ids[0] if dataset.source_ids else "data_platform",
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
        asset_key: {
            "snapshot_id": reference.snapshot_id,
            "release_id": reference.release_id,
            "read_mode": reference.read_mode,
            "query_summary": reference.query_summary,
        }
        for asset_key, reference in references.items()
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
    status_reference = references["cn_a_trading_status"]
    calendar = load_market_calendar_from_snapshot(
        db,
        snapshot_id=calendar_reference.snapshot_id,
        trade_date=trade_date,
        settings=settings,
    )
    if calendar is None:
        raise MarketStateDatasetReferenceError("交易日历 Snapshot 未返回目标日期。")
    evidence_by_instrument: dict[str, dict[str, object]] = {}
    for instrument in instruments:
        trading_status = load_instrument_trading_status_from_snapshot(
            db,
            snapshot_id=status_reference.snapshot_id,
            instrument_id=instrument.id,
            checked_at=checked_at,
            settings=settings,
        )
        if trading_status is None:
            raise MarketStateDatasetReferenceError(
                f"停复牌 Snapshot 未覆盖证券 {instrument.symbol}。"
            )
        evidence_by_instrument[instrument.id] = {
            "calendar": {
                "trade_date": calendar.trade_date.isoformat(),
                "is_open": calendar.is_open,
            },
            "instrument_trading_status": _status_payload(trading_status),
        }
    return serialize_market_state_references(references), evidence_by_instrument


def end_of_trade_date(trade_date: date) -> datetime:
    return datetime.combine(trade_date, time.max, tzinfo=CHINA_TZ)


def _resolve_explicit_reference(
    db: Session,
    *,
    asset_key: str,
    snapshot_id: str,
) -> FrozenMarketStateDatasetReference:
    trade_date = _snapshot_effective_date(db, asset_key=asset_key, snapshot_id=snapshot_id)
    reference = _resolve_reference(db, asset_key=asset_key, trade_date=trade_date)
    if reference.snapshot_id != snapshot_id:
        raise MarketStateDatasetReferenceError(
            "指定 Snapshot 不是当前质量通过的 canonical Snapshot。"
        )
    return reference


def _snapshot_effective_date(db: Session, *, asset_key: str, snapshot_id: str) -> date:
    del db
    try:
        entries = get_quant_gateway().list_data_snapshots(
            QuantDataCatalogRequest(asset_key=asset_key, include_quarantine=False, limit=100)
        )
    except QuantGatewayError as exc:
        raise MarketStateDatasetReferenceError("指定 Snapshot 目录读取失败。") from exc
    snapshot = next(
        (item for item in entries if item.identity.snapshot_id == snapshot_id), None
    )
    if snapshot is None or snapshot.quality_status != "pass":
        raise MarketStateDatasetReferenceError("指定 Snapshot 不存在或质量未通过。")
    return min(
        (partition.effective_start for partition in snapshot.partitions),
        default=snapshot.as_of,
    ).date()


def _query_market_state(
    db: Session,
    *,
    settings: Settings,
    reference: FrozenMarketStateDatasetReference,
    input_name: str,
    trade_date: date,
    checked_at: datetime,
    entity_ids: tuple[str, ...],
    selected_fields: tuple[str, ...],
) -> _QuantDataset:
    del db, settings
    try:
        result = get_quant_gateway().read_canonical_data(
            QuantCanonicalDataReadRequest(
                asset_key=reference.asset_key,
                columns=selected_fields,
                effective_start=datetime.combine(trade_date, time.min, tzinfo=UTC),
                effective_end=datetime.combine(
                    trade_date + timedelta(days=1), time.min, tzinfo=UTC
                ),
                known_at_lte=_aware_utc(checked_at),
            )
        )
    except QuantGatewayError as exc:
        raise MarketStateDatasetReferenceError(
            f"{input_name} WealthQuant 有界读取失败：{exc}"
        ) from exc
    if result.snapshot.identity.snapshot_id != reference.snapshot_id:
        raise MarketStateDatasetReferenceError(
            f"{input_name} canonical Snapshot 已更新，请重新冻结引用。"
        )
    rows = tuple(dict(row) for row in result.rows)
    if entity_ids:
        unexpected = sorted(
            {
                str(row["instrument_id"])
                for row in rows
                if str(row.get("instrument_id")) not in entity_ids
            }
        )
        if unexpected:
            raise MarketStateDatasetReferenceError(
                f"{input_name} 返回未请求的永久证券标识：{','.join(unexpected)}。"
            )
    result_hash = stable_hash(rows).value
    return _QuantDataset(
        table=_QuantTable(rows),
        receipt=_QuantReceipt(
            id=f"wealth-quant:{reference.snapshot_id}:{result_hash[:16]}",
            receipt_hash=result_hash,
            result_hash=result_hash,
        ),
    )


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _aware_china(value: object) -> datetime:
    if not isinstance(value, datetime):
        raise MarketStateDatasetReferenceError("市场状态时间字段无效。")
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(CHINA_TZ)


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _status_payload(
    status: SnapshotInstrumentTradingStatus | None,
) -> dict[str, object]:
    return {
        "status": status.status if status is not None else "unknown",
        "reason": status.reason if status is not None else None,
        "effective_at": status.effective_at.isoformat() if status is not None else None,
        "known_at": status.known_at.isoformat() if status is not None else None,
        "provider_code": status.provider_code if status is not None else None,
    }
