from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.data_consumers import ConsumerDataRequest
from app.core.config import get_settings
from app.domain.data import AssetKey, DataScope, Purpose, TimeRange, stable_hash
from app.infrastructure.data import (
    AssetReleaseModel,
    DataAssetModel,
    DatasetSnapshotModel,
)
from app.infrastructure.data.consumer_query_port import build_consumer_query_port
from app.services.data_platform_sources import list_selected_sources

FX_DATASET_CODE = "fx_rates"
MAX_FX_RATE_AGE_DAYS = 7
FX_RATE_QUANT = Decimal("0.0000000001")


class FxRateError(ValueError):
    pass


@dataclass(frozen=True)
class FxRateEvidence:
    id: str
    base_currency: str
    quote_currency: str
    rate_date: date
    rate: Decimal
    known_at: datetime
    source_hash: str
    snapshot_id: str
    release_id: str
    query_receipt_id: str


@dataclass(frozen=True)
class FxRateSelection:
    currency: str
    base_currency: str
    current_rate: Decimal
    previous_rate: Decimal
    current_record: FxRateEvidence
    previous_record: FxRateEvidence
    current_rate_date: date
    previous_rate_date: date
    conversion_method: str
    provider_code: str
    max_age_days: int


@dataclass(frozen=True)
class FxRateHistorySelection:
    currency: str
    base_currency: str
    rates_by_date: dict[date, Decimal]
    records_by_date: dict[date, FxRateEvidence]
    source_rate_dates_by_date: dict[date, date]
    conversion_method: str
    provider_code: str
    max_age_days: int


def resolve_fx_rate_selection(
    db: Session,
    *,
    currency: str,
    base_currency: str,
    as_of: date,
    known_at: datetime,
) -> FxRateSelection | None:
    normalized_currency = currency.strip().upper()
    normalized_base = base_currency.strip().upper()
    if normalized_currency == normalized_base:
        return None
    max_age_days = _configured_max_age_days(db)
    rows, provider_code = _query_fx_rows(
        db,
        pairs=(
            f"{normalized_currency}/{normalized_base}",
            f"{normalized_base}/{normalized_currency}",
        ),
        start=as_of - timedelta(days=max_age_days + 30),
        end=as_of,
        known_at=known_at,
    )
    for method, pair_base, pair_quote in (
        ("direct", normalized_currency, normalized_base),
        ("inverse", normalized_base, normalized_currency),
    ):
        pair_rows = [
            row
            for row in rows
            if row.base_currency == pair_base and row.quote_currency == pair_quote
        ]
        latest = _latest_versions_by_date(pair_rows)
        if len(latest) < 2:
            continue
        previous, current = latest[-2:]
        _validate_rate_freshness(current, as_of=as_of, max_age_days=max_age_days)
        current_rate = current.rate
        previous_rate = previous.rate
        if method == "inverse":
            current_rate = (Decimal("1") / current_rate).quantize(FX_RATE_QUANT)
            previous_rate = (Decimal("1") / previous_rate).quantize(FX_RATE_QUANT)
        return FxRateSelection(
            currency=normalized_currency,
            base_currency=normalized_base,
            current_rate=current_rate,
            previous_rate=previous_rate,
            current_record=current,
            previous_record=previous,
            current_rate_date=current.rate_date,
            previous_rate_date=previous.rate_date,
            conversion_method=method,
            provider_code=provider_code,
            max_age_days=max_age_days,
        )
    raise FxRateError(
        f"{normalized_currency}/{normalized_base} 缺少两个不同汇率日期的 production 记录。"
    )


def resolve_fx_rate_history(
    db: Session,
    *,
    currency: str,
    base_currency: str,
    target_dates: list[date],
    known_at: datetime,
    max_age_days: int | None = None,
) -> FxRateHistorySelection | None:
    normalized_currency = currency.strip().upper()
    normalized_base = base_currency.strip().upper()
    if normalized_currency == normalized_base:
        return None
    selected_dates = sorted(set(target_dates))
    if not selected_dates:
        raise FxRateError("FX 历史选择至少需要一个目标日期。")
    effective_max_age = (
        _configured_max_age_days(db) if max_age_days is None else max_age_days
    )
    if effective_max_age < 0:
        raise FxRateError("FX 最大陈旧天数不能小于 0。")
    rows, provider_code = _query_fx_rows(
        db,
        pairs=(
            f"{normalized_currency}/{normalized_base}",
            f"{normalized_base}/{normalized_currency}",
        ),
        start=selected_dates[0] - timedelta(days=effective_max_age),
        end=selected_dates[-1],
        known_at=known_at,
    )
    coverage_errors: list[str] = []
    for method, pair_base, pair_quote in (
        ("direct", normalized_currency, normalized_base),
        ("inverse", normalized_base, normalized_currency),
    ):
        pair_rows = _latest_versions_by_date(
            [
                row
                for row in rows
                if row.base_currency == pair_base and row.quote_currency == pair_quote
            ]
        )
        aligned, error = _align_rates_to_dates(
            rows=pair_rows,
            target_dates=selected_dates,
            max_age_days=effective_max_age,
        )
        if aligned is None:
            if error:
                coverage_errors.append(f"{method}: {error}")
            continue
        rates_by_date: dict[date, Decimal] = {}
        records_by_date: dict[date, FxRateEvidence] = {}
        source_dates: dict[date, date] = {}
        for target_date, record in aligned.items():
            rate = record.rate
            if method == "inverse":
                rate = (Decimal("1") / rate).quantize(FX_RATE_QUANT)
            rates_by_date[target_date] = rate
            records_by_date[target_date] = record
            source_dates[target_date] = record.rate_date
        return FxRateHistorySelection(
            currency=normalized_currency,
            base_currency=normalized_base,
            rates_by_date=rates_by_date,
            records_by_date=records_by_date,
            source_rate_dates_by_date=source_dates,
            conversion_method=method,
            provider_code=provider_code,
            max_age_days=effective_max_age,
        )
    suffix = f"；{'；'.join(coverage_errors)}" if coverage_errors else ""
    raise FxRateError(
        f"{normalized_currency}/{normalized_base} 的 production FX Release 无法覆盖"
        f" {selected_dates[0]} 至 {selected_dates[-1]}{suffix}。"
    )


def _query_fx_rows(
    db: Session,
    *,
    pairs: tuple[str, ...],
    start: date,
    end: date,
    known_at: datetime,
) -> tuple[list[FxRateEvidence], str]:
    asset = db.scalar(
        select(DataAssetModel).where(DataAssetModel.asset_key == FX_DATASET_CODE)
    )
    if asset is None:
        raise FxRateError("FX DataAsset 不存在。")
    release = db.scalar(
        select(AssetReleaseModel)
        .where(
            AssetReleaseModel.data_asset_id == asset.id,
            AssetReleaseModel.channel == "production",
        )
        .order_by(AssetReleaseModel.generation.desc())
    )
    if release is None:
        raise FxRateError("FX 没有可用的 production Release。")
    snapshot = db.get(DatasetSnapshotModel, release.snapshot_id)
    if snapshot is None or snapshot.degraded:
        raise FxRateError("FX production Snapshot 不存在或已降级。")
    decision_time = _aware_utc(known_at)
    request = ConsumerDataRequest(
        input_name="fx_rates",
        asset_key=AssetKey(FX_DATASET_CODE),
        snapshot_id=snapshot.id,
        release_id=release.id,
        purpose=Purpose.RISK,
        scope=DataScope(
            time_range=TimeRange(
                start=datetime.combine(start, time.min, tzinfo=UTC),
                end=datetime.combine(end + timedelta(days=1), time.min, tzinfo=UTC),
            ),
            entity_ids=tuple(sorted(pairs)),
        ),
        decision_time=decision_time,
        semantics={"query_mode": "point_in_time"},
        selected_fields=(
            "currency_pair",
            "base_currency",
            "quote_currency",
            "rate",
            "rate_at",
            "known_at",
            "ingested_at",
        ),
    )
    try:
        dataset = build_consumer_query_port(
            db, settings=get_settings()
        ).query(request)
    except Exception as exc:
        raise FxRateError(f"FX 统一查询失败：{exc}") from exc
    provider_code = dataset.source_ids[0] if dataset.source_ids else "data-platform"
    rows: list[FxRateEvidence] = []
    for row in dataset.table.to_pylist():
        rate_at = _as_datetime(row["rate_at"])
        known = _as_datetime(row["known_at"])
        identity = {
            "snapshot_id": snapshot.id,
            "currency_pair": row["currency_pair"],
            "rate_at": rate_at,
            "known_at": known,
            "rate": row["rate"],
        }
        rows.append(
            FxRateEvidence(
                id=str(uuid5(NAMESPACE_URL, stable_hash(identity).value)),
                base_currency=str(row["base_currency"]).upper(),
                quote_currency=str(row["quote_currency"]).upper(),
                rate_date=rate_at.date(),
                rate=Decimal(str(row["rate"])).quantize(FX_RATE_QUANT),
                known_at=known,
                source_hash=stable_hash(identity).value,
                snapshot_id=snapshot.id,
                release_id=release.id,
                query_receipt_id=dataset.receipt.id,
            )
        )
    return rows, provider_code


def _latest_versions_by_date(rows: list[FxRateEvidence]) -> list[FxRateEvidence]:
    latest: dict[date, FxRateEvidence] = {}
    for row in sorted(rows, key=lambda item: (item.rate_date, item.known_at, item.id)):
        latest[row.rate_date] = row
    return [latest[key] for key in sorted(latest)]


def _align_rates_to_dates(
    *,
    rows: list[FxRateEvidence],
    target_dates: list[date],
    max_age_days: int,
) -> tuple[dict[date, FxRateEvidence] | None, str | None]:
    aligned: dict[date, FxRateEvidence] = {}
    for target in target_dates:
        eligible = [row for row in rows if row.rate_date <= target]
        if not eligible:
            return None, f"{target} 之前没有汇率"
        selected = eligible[-1]
        age = (target - selected.rate_date).days
        if age > max_age_days:
            return None, f"{target} 使用的 {selected.rate_date} 汇率已陈旧 {age} 天"
        aligned[target] = selected
    return aligned, None


def _validate_rate_freshness(
    record: FxRateEvidence,
    *,
    as_of: date,
    max_age_days: int,
) -> None:
    age = (as_of - record.rate_date).days
    if age > max_age_days:
        raise FxRateError(
            f"FX 汇率停留在 {record.rate_date}，已超过 {max_age_days} 天时效上限。"
        )


def _configured_max_age_days(db: Session) -> int:
    selected = list_selected_sources(db, asset_key=FX_DATASET_CODE)
    if not selected:
        raise FxRateError("FX 尚未配置 active SourceSelectionPolicy。")
    value = selected[0].config.get("max_age_days", MAX_FX_RATE_AGE_DAYS)
    if not isinstance(value, (str, int)):
        raise FxRateError("FX 来源政策 max_age_days 无效。")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise FxRateError("FX 来源政策 max_age_days 无效。") from exc
    if parsed < 0:
        raise FxRateError("FX 来源政策 max_age_days 不能小于 0。")
    return parsed


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise FxRateError("FX known_at 必须包含时区。")
    return value.astimezone(UTC)


def _as_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(str(value))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
