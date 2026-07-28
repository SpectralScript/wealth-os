from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.data_products import query_snapshot_data
from app.core.config import Settings
from app.models import DataProviderRecord, DatasetRelease, DatasetSnapshot


class RiskDatasetReferenceError(ValueError):
    pass


@dataclass(frozen=True)
class FrozenRiskDatasetReference:
    snapshot_id: str | None
    release_id: str | None
    read_mode: str
    query_summary: dict[str, Any]


@dataclass(frozen=True)
class RiskInstrumentReference:
    instrument_id: str
    market: str
    symbol: str


class RiskDailyBarLike(Protocol):
    id: str
    provider_id: str
    instrument_id: str | None
    market: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal


class RiskAdjustmentFactorLike(Protocol):
    id: str
    provider_id: str
    instrument_id: str | None
    symbol: str
    trade_date: date
    adj_factor: Decimal
    source_hash: str
    known_at: datetime


class RiskCorporateActionLike(Protocol):
    id: str
    instrument_id: str
    action_type: str
    provider_code: str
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


@dataclass
class SnapshotRiskDailyBar:
    id: str
    provider_id: str
    instrument_id: str | None
    market: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal


@dataclass
class SnapshotRiskAdjustmentFactor:
    id: str
    provider_id: str
    instrument_id: str | None
    symbol: str
    trade_date: date
    adj_factor: Decimal
    source_hash: str
    known_at: datetime


@dataclass
class SnapshotRiskCorporateAction:
    id: str
    instrument_id: str
    action_type: str
    provider_code: str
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


def resolve_risk_dataset_reference(
    db: Session,
    *,
    snapshot_id: str | None,
    start_date: date,
    end_date: date,
    symbols: list[str],
) -> FrozenRiskDatasetReference:
    release: DatasetRelease | None = None
    snapshot: DatasetSnapshot | None = None
    selection_mode = "explicit_snapshot" if snapshot_id else "production_release"

    if snapshot_id:
        snapshot = db.get(DatasetSnapshot, snapshot_id)
        if snapshot is None:
            raise RiskDatasetReferenceError("指定的风险数据 Snapshot 不存在。")
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_daily_bars",
                DatasetRelease.alias == "production",
                DatasetRelease.snapshot_id == snapshot.id,
            )
            .order_by(DatasetRelease.generation.desc())
        )
        if release is None:
            raise RiskDatasetReferenceError(
                "风险计算只能显式绑定已发布为 production 的数据 Snapshot。"
            )
    else:
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_daily_bars",
                DatasetRelease.alias == "production",
            )
            .order_by(DatasetRelease.generation.desc())
        )
        if release is not None:
            snapshot = db.get(DatasetSnapshot, release.snapshot_id)

    if snapshot is None:
        return FrozenRiskDatasetReference(
            snapshot_id=None,
            release_id=None,
            read_mode="legacy_hot_projection",
            query_summary={
                "product_code": "cn_a_daily_bars",
                "selection_mode": "legacy_fallback",
                "release_alias": "production",
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "symbols": symbols,
            },
        )

    _validate_risk_snapshot(
        snapshot,
        start_date=start_date,
        end_date=end_date,
    )
    return FrozenRiskDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id if release is not None else None,
        read_mode="dataset_snapshot",
        query_summary={
            "product_code": snapshot.product_code,
            "selection_mode": selection_mode,
            "snapshot_id": snapshot.id,
            "release_id": release.id if release is not None else None,
            "release_alias": "production",
            "release_generation": release.generation if release is not None else None,
            "snapshot_manifest_sha256": snapshot.manifest_sha256,
            "snapshot_quality_status": snapshot.quality_status,
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "symbols": symbols,
        },
    )


def resolve_risk_adjustment_dataset_reference(
    db: Session,
    *,
    start_date: date,
    end_date: date,
    symbols: list[str],
) -> FrozenRiskDatasetReference:
    release = db.scalar(
        select(DatasetRelease)
        .where(
            DatasetRelease.product_code == "cn_a_adj_factors",
            DatasetRelease.alias == "production",
        )
        .order_by(DatasetRelease.generation.desc())
    )
    snapshot = db.get(DatasetSnapshot, release.snapshot_id) if release is not None else None
    if snapshot is None:
        return FrozenRiskDatasetReference(
            snapshot_id=None,
            release_id=None,
            read_mode="legacy_hot_projection",
            query_summary={
                "product_code": "cn_a_adj_factors",
                "selection_mode": "legacy_fallback",
                "release_alias": "production",
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "symbols": symbols,
            },
        )
    assert release is not None
    _validate_product_snapshot(
        snapshot,
        product_code="cn_a_adj_factors",
        start_date=start_date,
        end_date=end_date,
        label="风险复权因子",
    )
    return FrozenRiskDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        read_mode="dataset_snapshot",
        query_summary={
            "product_code": snapshot.product_code,
            "selection_mode": "production_release",
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "release_alias": release.alias,
            "release_generation": release.generation,
            "snapshot_manifest_sha256": snapshot.manifest_sha256,
            "snapshot_quality_status": snapshot.quality_status,
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "symbols": symbols,
        },
    )


def resolve_risk_corporate_action_dataset_reference(
    db: Session,
    *,
    start_date: date,
    end_date: date,
    symbols: list[str],
) -> FrozenRiskDatasetReference:
    release = db.scalar(
        select(DatasetRelease)
        .where(
            DatasetRelease.product_code == "cn_a_corporate_actions",
            DatasetRelease.alias == "production",
        )
        .order_by(DatasetRelease.generation.desc())
    )
    snapshot = db.get(DatasetSnapshot, release.snapshot_id) if release is not None else None
    if snapshot is None:
        return FrozenRiskDatasetReference(
            snapshot_id=None,
            release_id=None,
            read_mode="legacy_hot_projection",
            query_summary={
                "product_code": "cn_a_corporate_actions",
                "selection_mode": "legacy_fallback",
                "release_alias": "production",
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "symbols": symbols,
            },
        )
    assert release is not None
    _validate_product_snapshot(
        snapshot,
        product_code="cn_a_corporate_actions",
        start_date=start_date,
        end_date=end_date,
        label="风险公司行动",
    )
    return FrozenRiskDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        read_mode="dataset_snapshot",
        query_summary={
            "product_code": snapshot.product_code,
            "selection_mode": "production_release",
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "release_alias": release.alias,
            "release_generation": release.generation,
            "snapshot_manifest_sha256": snapshot.manifest_sha256,
            "snapshot_quality_status": snapshot.quality_status,
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "symbols": symbols,
        },
    )


def load_risk_daily_bars_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    settings: Settings,
) -> tuple[list[SnapshotRiskDailyBar], dict[str, Any]]:
    snapshot = db.get(DatasetSnapshot, snapshot_id)
    if snapshot is None:
        raise RiskDatasetReferenceError("风险任务绑定的数据 Snapshot 不存在。")
    if snapshot.product_code != "cn_a_daily_bars":
        raise RiskDatasetReferenceError("风险日线只能从 cn_a_daily_bars Snapshot 读取。")

    instruments_by_alias: dict[str, list[RiskInstrumentReference]] = {}
    for instrument in instruments:
        for alias in _symbol_aliases(instrument.symbol):
            instruments_by_alias.setdefault(alias, []).append(instrument)
    query_symbols = sorted(instruments_by_alias)
    rows: list[dict[str, Any]] = []
    query_engines: set[str] = set()
    query_total_rows = 0
    for offset in range(0, len(query_symbols), 100):
        result = query_snapshot_data(
            db,
            snapshot_id=snapshot.id,
            settings=settings,
            symbols=query_symbols[offset : offset + 100],
            start=start_date,
            end=end_date,
            limit=max(snapshot.row_count, 1),
        )
        rows.extend(result.rows)
        query_engines.add(result.query_engine)
        query_total_rows += result.total_rows

    provider_codes = sorted({str(row.get("provider_code", "")).strip() for row in rows} - {""})
    provider_ids = {
        provider.code: provider.id
        for provider in db.scalars(
            select(DataProviderRecord).where(DataProviderRecord.code.in_(provider_codes))
        )
    }
    missing_provider_codes = sorted(set(provider_codes) - set(provider_ids))
    if missing_provider_codes:
        raise RiskDatasetReferenceError(
            "风险 Snapshot 引用了未登记的数据源：" + "、".join(missing_provider_codes) + "。"
        )

    bars_by_identity: dict[tuple[str, date], SnapshotRiskDailyBar] = {}
    for row in rows:
        symbol = str(row.get("symbol", "")).strip().upper()
        market = str(row.get("market", "")).strip().upper()
        candidates = [
            candidate
            for candidate in instruments_by_alias.get(symbol, [])
            if market in _market_aliases(candidate.market)
        ]
        if len(candidates) != 1:
            raise RiskDatasetReferenceError(
                f"风险 Snapshot 行 {market}/{symbol} 无法唯一映射到永久证券标识。"
            )
        instrument = candidates[0]
        trade_date = _as_date(row["trade_date"])
        provider_code = str(row["provider_code"])
        bar = SnapshotRiskDailyBar(
            id=f"dataset:{snapshot.id}:{instrument.instrument_id}:{trade_date.isoformat()}",
            provider_id=provider_ids[provider_code],
            instrument_id=instrument.instrument_id,
            market=market,
            symbol=symbol,
            trade_date=trade_date,
            open=Decimal(str(row["open"])),
            high=Decimal(str(row["high"])),
            low=Decimal(str(row["low"])),
            close=Decimal(str(row["close"])),
            volume=int(row["volume"]),
            amount=Decimal(str(row["amount"])),
        )
        identity = (instrument.instrument_id, trade_date)
        if identity in bars_by_identity:
            raise RiskDatasetReferenceError("风险 Snapshot 存在重复的证券交易日记录。")
        bars_by_identity[identity] = bar

    bars = sorted(
        bars_by_identity.values(),
        key=lambda item: (item.instrument_id or "", item.trade_date),
    )
    return bars, {
        "snapshot_id": snapshot.id,
        "snapshot_manifest_sha256": snapshot.manifest_sha256,
        "query_engines": sorted(query_engines),
        "query_total_rows": query_total_rows,
        "loaded_row_count": len(bars),
        "loaded_instrument_ids": sorted(
            {bar.instrument_id for bar in bars if bar.instrument_id is not None}
        ),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    }


def load_risk_adjustment_factors_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    known_at_lte: datetime,
    settings: Settings,
) -> tuple[list[SnapshotRiskAdjustmentFactor], dict[str, Any]]:
    snapshot = db.get(DatasetSnapshot, snapshot_id)
    if snapshot is None:
        raise RiskDatasetReferenceError("风险任务绑定的复权因子 Snapshot 不存在。")
    if snapshot.product_code != "cn_a_adj_factors":
        raise RiskDatasetReferenceError("风险复权因子只能从 cn_a_adj_factors Snapshot 读取。")

    instruments_by_alias: dict[str, list[RiskInstrumentReference]] = {}
    for instrument in instruments:
        for alias in _symbol_aliases(instrument.symbol):
            instruments_by_alias.setdefault(alias, []).append(instrument)
    query_symbols = sorted(instruments_by_alias)
    rows: list[dict[str, Any]] = []
    query_engines: set[str] = set()
    query_total_rows = 0
    for offset in range(0, len(query_symbols), 100):
        result = query_snapshot_data(
            db,
            snapshot_id=snapshot.id,
            settings=settings,
            symbols=query_symbols[offset : offset + 100],
            start=start_date,
            end=end_date,
            limit=max(snapshot.row_count, 1),
        )
        rows.extend(result.rows)
        query_engines.add(result.query_engine)
        query_total_rows += result.total_rows

    provider_codes = sorted({str(row.get("provider_code", "")).strip() for row in rows} - {""})
    provider_ids = {
        provider.code: provider.id
        for provider in db.scalars(
            select(DataProviderRecord).where(DataProviderRecord.code.in_(provider_codes))
        )
    }
    factors: list[SnapshotRiskAdjustmentFactor] = []
    cutoff = known_at_lte.replace(tzinfo=None)
    for row in rows:
        if _as_datetime(row["known_at"]).replace(tzinfo=None) > cutoff:
            continue
        symbol = str(row.get("symbol", "")).strip().upper()
        candidates = instruments_by_alias.get(symbol, [])
        parquet_instrument_id = str(row.get("instrument_id") or "")
        matched_instrument = next(
            (
                candidate
                for candidate in candidates
                if not parquet_instrument_id or candidate.instrument_id == parquet_instrument_id
            ),
            None,
        )
        provider_code = str(row.get("provider_code") or "")
        provider_id = provider_ids.get(provider_code)
        if matched_instrument is None or provider_id is None:
            raise RiskDatasetReferenceError(
                f"复权因子 Snapshot 无法映射证券或 provider：{provider_code}/{symbol}"
            )
        factors.append(
            SnapshotRiskAdjustmentFactor(
                id=f"dataset:{snapshot.id}:{row['source_hash']}",
                provider_id=provider_id,
                instrument_id=matched_instrument.instrument_id,
                symbol=symbol,
                trade_date=_as_date(row["trade_date"]),
                adj_factor=Decimal(str(row["adj_factor"])),
                source_hash=str(row["source_hash"]),
                known_at=_as_datetime(row["known_at"]),
            )
        )
    factors.sort(
        key=lambda item: (
            item.instrument_id or "",
            item.trade_date,
            item.provider_id,
            item.known_at,
            item.source_hash,
        )
    )
    return factors, {
        "snapshot_id": snapshot.id,
        "snapshot_manifest_sha256": snapshot.manifest_sha256,
        "query_engines": sorted(query_engines),
        "query_total_rows": query_total_rows,
        "loaded_row_count": len(factors),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "known_at_lte": known_at_lte.isoformat(),
    }


def load_risk_corporate_actions_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    known_at_lte: datetime,
    settings: Settings,
) -> tuple[list[SnapshotRiskCorporateAction], dict[str, Any]]:
    snapshot = db.get(DatasetSnapshot, snapshot_id)
    if snapshot is None:
        raise RiskDatasetReferenceError("风险任务绑定的公司行动 Snapshot 不存在。")
    if snapshot.product_code != "cn_a_corporate_actions":
        raise RiskDatasetReferenceError("风险公司行动只能从 cn_a_corporate_actions Snapshot 读取。")
    instruments_by_alias: dict[str, list[RiskInstrumentReference]] = {}
    for instrument in instruments:
        for alias in _symbol_aliases(instrument.symbol):
            instruments_by_alias.setdefault(alias, []).append(instrument)
    query_symbols = sorted(instruments_by_alias)
    rows: list[dict[str, Any]] = []
    query_engines: set[str] = set()
    query_total_rows = 0
    for offset in range(0, len(query_symbols), 100):
        result = query_snapshot_data(
            db,
            snapshot_id=snapshot.id,
            settings=settings,
            symbols=query_symbols[offset : offset + 100],
            start=start_date,
            end=end_date,
            limit=max(snapshot.row_count, 1),
        )
        rows.extend(result.rows)
        query_engines.add(result.query_engine)
        query_total_rows += result.total_rows

    cutoff = known_at_lte.replace(tzinfo=None)
    actions: list[SnapshotRiskCorporateAction] = []
    for row in rows:
        if _as_datetime(row["known_at"]).replace(tzinfo=None) > cutoff:
            continue
        symbol = str(row.get("symbol", "")).strip().upper()
        candidates = instruments_by_alias.get(symbol, [])
        parquet_instrument_id = str(row.get("instrument_id") or "")
        matched_instrument = next(
            (
                candidate
                for candidate in candidates
                if candidate.instrument_id == parquet_instrument_id
            ),
            None,
        )
        if matched_instrument is None:
            raise RiskDatasetReferenceError(f"公司行动 Snapshot 无法映射永久证券身份：{symbol}")
        terms = json.loads(str(row.get("terms_json") or "{}"))
        if not isinstance(terms, dict):
            raise RiskDatasetReferenceError("公司行动 Snapshot terms_json 格式无效。")
        actions.append(
            SnapshotRiskCorporateAction(
                id=f"dataset:{snapshot.id}:{row['source_hash']}",
                instrument_id=matched_instrument.instrument_id,
                action_type=str(row["action_type"]),
                provider_code=str(row["provider_code"]),
                source_event_id=str(row["source_event_id"]),
                source_hash=str(row["source_hash"]),
                ex_date=_as_date(row["ex_date"]),
                record_date=_as_optional_date(row.get("record_date")),
                payable_date=_as_optional_date(row.get("payable_date")),
                effective_at=_as_datetime(row["effective_at"]),
                known_at=_as_datetime(row["known_at"]),
                ingested_at=_as_datetime(row["ingested_at"]),
                status=str(row["status"]),
                terms={str(key): value for key, value in terms.items()},
            )
        )
    actions.sort(
        key=lambda item: (
            item.instrument_id,
            item.ex_date,
            item.provider_code,
            item.source_event_id,
            item.known_at,
            item.source_hash,
        )
    )
    return actions, {
        "snapshot_id": snapshot.id,
        "snapshot_manifest_sha256": snapshot.manifest_sha256,
        "query_engines": sorted(query_engines),
        "query_total_rows": query_total_rows,
        "loaded_row_count": len(actions),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "known_at_lte": known_at_lte.isoformat(),
    }


def risk_daily_bars_hash(rows: Sequence[RiskDailyBarLike]) -> str:
    payload = [
        {
            "instrument_id": row.instrument_id,
            "trade_date": row.trade_date.isoformat(),
            "open": str(row.open),
            "high": str(row.high),
            "low": str(row.low),
            "close": str(row.close),
            "volume": row.volume,
            "amount": str(row.amount),
        }
        for row in sorted(
            rows,
            key=lambda item: (item.instrument_id or "", item.trade_date),
        )
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def risk_adjustment_factors_hash(
    rows: Sequence[RiskAdjustmentFactorLike],
) -> str:
    payload = [
        {
            "provider_id": row.provider_id,
            "instrument_id": row.instrument_id,
            "symbol": row.symbol,
            "trade_date": row.trade_date.isoformat(),
            "adj_factor": str(row.adj_factor),
            "source_hash": row.source_hash,
            "known_at": row.known_at.replace(tzinfo=None).isoformat(),
        }
        for row in sorted(
            rows,
            key=lambda item: (
                item.instrument_id or "",
                item.trade_date,
                item.provider_id,
                item.known_at,
                item.source_hash,
            ),
        )
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def risk_corporate_actions_hash(
    rows: Sequence[RiskCorporateActionLike],
) -> str:
    payload = [
        {
            "instrument_id": row.instrument_id,
            "action_type": row.action_type,
            "provider_code": row.provider_code,
            "source_event_id": row.source_event_id,
            "source_hash": row.source_hash,
            "ex_date": row.ex_date.isoformat(),
            "record_date": row.record_date.isoformat() if row.record_date else None,
            "payable_date": row.payable_date.isoformat() if row.payable_date else None,
            "effective_at": row.effective_at.replace(tzinfo=None).isoformat(),
            "known_at": row.known_at.replace(tzinfo=None).isoformat(),
            "ingested_at": row.ingested_at.replace(tzinfo=None).isoformat(),
            "status": row.status,
            "terms": row.terms,
        }
        for row in sorted(
            rows,
            key=lambda item: (
                item.instrument_id,
                item.ex_date,
                item.provider_code,
                item.source_event_id,
                item.known_at,
                item.source_hash,
            ),
        )
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _validate_risk_snapshot(
    snapshot: DatasetSnapshot,
    *,
    start_date: date,
    end_date: date,
) -> None:
    if snapshot.product_code != "cn_a_daily_bars":
        raise RiskDatasetReferenceError("风险日线只能绑定 cn_a_daily_bars Snapshot。")
    if snapshot.status != "ready" or snapshot.quality_status != "passed":
        raise RiskDatasetReferenceError("风险只能绑定已就绪且通过质量门的数据 Snapshot。")
    if (
        snapshot.effective_start is None
        or snapshot.effective_end is None
        or snapshot.effective_start > start_date
        or snapshot.effective_end < end_date
    ):
        raise RiskDatasetReferenceError(
            "production Snapshot 未完整覆盖风险回看范围，请先完成历史回补并重新发布。"
        )


def _validate_product_snapshot(
    snapshot: DatasetSnapshot,
    *,
    product_code: str,
    start_date: date,
    end_date: date,
    label: str,
) -> None:
    if snapshot.product_code != product_code:
        raise RiskDatasetReferenceError(f"{label}绑定了错误的数据产品。")
    if snapshot.status != "ready" or snapshot.quality_status != "passed":
        raise RiskDatasetReferenceError(f"{label}只能绑定已就绪且通过质量门的 Snapshot。")
    if (
        snapshot.effective_start is None
        or snapshot.effective_end is None
        or snapshot.effective_start > start_date
        or snapshot.effective_end < end_date
    ):
        raise RiskDatasetReferenceError(f"{label} production Snapshot 未完整覆盖风险回看范围。")


def _symbol_aliases(symbol: str) -> list[str]:
    normalized = symbol.strip().upper()
    if normalized.endswith(".SS"):
        return [normalized, f"{normalized[:-3]}.SH"]
    if normalized.endswith(".SH"):
        return [normalized, f"{normalized[:-3]}.SS"]
    return [normalized]


def _market_aliases(market: str) -> set[str]:
    normalized = market.strip().upper()
    if normalized in {"CN", "CN_A"}:
        return {"CN", "CN_A"}
    return {normalized}


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _as_optional_date(value: object) -> date | None:
    if value in (None, ""):
        return None
    return _as_date(value)


def _as_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))
