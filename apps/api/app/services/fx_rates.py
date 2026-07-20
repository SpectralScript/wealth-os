import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.time import now_china
from app.models import (
    DataProviderRecord,
    DataSourceSelection,
    FxRateRecord,
)
from app.services.auth import write_audit

FX_DATASET_CODE = "global_fx_rates"
MANUAL_FX_PROVIDER_CODE = "manual_fx"
MAX_FX_RATE_AGE_DAYS = 7
FX_RATE_QUANT = Decimal("0.0000000001")


class FxRateError(ValueError):
    pass


@dataclass(frozen=True)
class FxRateSelection:
    currency: str
    base_currency: str
    current_rate: Decimal
    previous_rate: Decimal
    current_record: FxRateRecord
    previous_record: FxRateRecord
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
    records_by_date: dict[date, FxRateRecord]
    source_rate_dates_by_date: dict[date, date]
    conversion_method: str
    provider_code: str
    max_age_days: int


def record_fx_rate(
    db: Session,
    *,
    user_id: str | None,
    provider_code: str,
    base_currency: str,
    quote_currency: str,
    rate_date: date,
    rate: Decimal,
    known_at: datetime,
    source_reference: str | None = None,
    provided_source_hash: str | None = None,
    write_audit_event: bool = True,
    provider_record: DataProviderRecord | None = None,
    known_existing: FxRateRecord | None = None,
    known_existing_checked: bool = False,
    ensure_provider_selection: bool = True,
) -> FxRateRecord:
    normalized_provider = provider_code.strip().lower()
    normalized_base = base_currency.strip().upper()
    normalized_quote = quote_currency.strip().upper()
    if normalized_base == normalized_quote:
        raise FxRateError("汇率基础币种与计价币种不能相同。")
    if rate <= 0:
        raise FxRateError("汇率必须大于 0。")
    if known_at.tzinfo is None or known_at.utcoffset() is None:
        raise FxRateError("汇率知识时间必须包含时区。")
    if normalized_provider == MANUAL_FX_PROVIDER_CODE and not source_reference:
        raise FxRateError("人工汇率必须填写可核验的来源说明。")
    current_time = now_china()
    if known_at > current_time:
        raise FxRateError("汇率知识时间不能晚于当前时间。")
    if rate_date > known_at.astimezone(current_time.tzinfo).date():
        raise FxRateError("汇率日期不能晚于其知识时间。")

    provider = provider_record or _get_or_create_provider(db, normalized_provider)
    if provider.code != normalized_provider:
        raise FxRateError("预加载 FX provider 与请求 provider_code 不一致。")
    if not provider.is_active:
        raise FxRateError("所选 FX 数据源已停用。")
    quantized_rate = rate.quantize(FX_RATE_QUANT)
    if provided_source_hash is None:
        payload = {
            "provider_code": normalized_provider,
            "base_currency": normalized_base,
            "quote_currency": normalized_quote,
            "rate_date": rate_date.isoformat(),
            "rate": str(quantized_rate),
            "known_at": known_at.isoformat(),
            "source_reference": source_reference,
        }
        source_hash = hashlib.sha256(
            json.dumps(
                payload,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
    else:
        source_hash = provided_source_hash.strip().lower()
        if re.fullmatch(r"[0-9a-f]{64}", source_hash) is None:
            raise FxRateError("外部 FX source_hash 必须是 64 位十六进制 SHA-256。")
    existing = known_existing
    if existing is None and not known_existing_checked:
        existing = db.scalar(
            select(FxRateRecord).where(
                FxRateRecord.provider_id == provider.id,
                FxRateRecord.base_currency == normalized_base,
                FxRateRecord.quote_currency == normalized_quote,
                FxRateRecord.rate_date == rate_date,
                FxRateRecord.source_hash == source_hash,
            )
        )
    if existing is not None:
        if (
            existing.provider_id != provider.id
            or existing.base_currency != normalized_base
            or existing.quote_currency != normalized_quote
            or existing.rate_date != rate_date
            or existing.source_hash != source_hash
        ):
            raise FxRateError("预加载的 FX 版本与请求身份不一致。")
        if existing.rate != quantized_rate:
            raise FxRateError("相同 FX source_hash 对应了不同汇率，已拒绝写入。")
        return existing

    record = FxRateRecord(
        provider=provider,
        base_currency=normalized_base,
        quote_currency=normalized_quote,
        rate_date=rate_date,
        rate=quantized_rate,
        source_reference=source_reference,
        source_hash=source_hash,
        known_at=known_at,
        ingested_at=current_time,
    )
    db.add(record)
    if ensure_provider_selection:
        _ensure_provider_selection(db, provider.code)
    db.flush()
    if write_audit_event:
        write_audit(
            db,
            action="market_data.fx_rate_recorded",
            entity_type="fx_rate_record",
            entity_id=record.id,
            user_id=user_id,
            message="已保存不可变的 FX 汇率版本。",
            details={
                "provider_code": provider.code,
                "base_currency": normalized_base,
                "quote_currency": normalized_quote,
                "rate_date": rate_date.isoformat(),
                "rate": str(record.rate),
                "known_at": known_at.isoformat(),
                "source_hash": source_hash,
            },
        )
    db.flush()
    db.refresh(record)
    return record


def list_fx_rates(
    db: Session,
    *,
    base_currency: str | None = None,
    quote_currency: str | None = None,
    start: date | None = None,
    end: date | None = None,
    limit: int = 200,
) -> list[FxRateRecord]:
    statement = (
        select(FxRateRecord)
        .options(selectinload(FxRateRecord.provider))
        .order_by(
            FxRateRecord.rate_date.desc(),
            FxRateRecord.known_at.desc(),
            FxRateRecord.ingested_at.desc(),
        )
    )
    if base_currency is not None:
        statement = statement.where(FxRateRecord.base_currency == base_currency.strip().upper())
    if quote_currency is not None:
        statement = statement.where(FxRateRecord.quote_currency == quote_currency.strip().upper())
    if start is not None:
        statement = statement.where(FxRateRecord.rate_date >= start)
    if end is not None:
        statement = statement.where(FxRateRecord.rate_date <= end)
    return list(db.scalars(statement.limit(limit)))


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

    provider_selections = _selected_fx_providers(db)
    if not provider_selections:
        raise FxRateError("尚未为外汇行情选择正式数据源。")

    for provider_selection in provider_selections:
        provider_code = provider_selection.provider_code
        max_age_days = _selection_max_age_days(provider_selection)
        direct = _latest_two_rates(
            db,
            provider_code=provider_code,
            base_currency=normalized_currency,
            quote_currency=normalized_base,
            as_of=as_of,
            known_at=known_at,
        )
        if direct is not None:
            current, previous = direct
            _validate_rate_freshness(
                current,
                as_of=as_of,
                max_age_days=max_age_days,
            )
            return FxRateSelection(
                currency=normalized_currency,
                base_currency=normalized_base,
                current_rate=current.rate,
                previous_rate=previous.rate,
                current_record=current,
                previous_record=previous,
                current_rate_date=current.rate_date,
                previous_rate_date=previous.rate_date,
                conversion_method="direct",
                provider_code=provider_code,
                max_age_days=max_age_days,
            )
        inverse = _latest_two_rates(
            db,
            provider_code=provider_code,
            base_currency=normalized_base,
            quote_currency=normalized_currency,
            as_of=as_of,
            known_at=known_at,
        )
        if inverse is not None:
            current, previous = inverse
            _validate_rate_freshness(
                current,
                as_of=as_of,
                max_age_days=max_age_days,
            )
            return FxRateSelection(
                currency=normalized_currency,
                base_currency=normalized_base,
                current_rate=(Decimal("1") / current.rate).quantize(FX_RATE_QUANT),
                previous_rate=(Decimal("1") / previous.rate).quantize(FX_RATE_QUANT),
                current_record=current,
                previous_record=previous,
                current_rate_date=current.rate_date,
                previous_rate_date=previous.rate_date,
                conversion_method="inverse",
                provider_code=provider_code,
                max_age_days=max_age_days,
            )

    raise FxRateError(f"{normalized_currency}/{normalized_base} 缺少两个不同汇率日期的正式记录。")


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
    if max_age_days is not None and max_age_days < 0:
        raise FxRateError("FX 最大陈旧天数不能小于 0。")

    provider_selections = _selected_fx_providers(db)
    if not provider_selections:
        raise FxRateError("尚未为外汇行情选择可用的正式数据源。")

    latest_rate_date = selected_dates[-1]
    coverage_errors: list[str] = []
    attempted_max_age_days: list[int] = []
    for provider_selection in provider_selections:
        provider_code = provider_selection.provider_code
        effective_max_age_days = (
            max_age_days
            if max_age_days is not None
            else _selection_max_age_days(provider_selection)
        )
        attempted_max_age_days.append(effective_max_age_days)
        earliest_rate_date = selected_dates[0] - timedelta(days=effective_max_age_days)
        for conversion_method, pair_base, pair_quote in (
            (
                "direct",
                normalized_currency,
                normalized_base,
            ),
            (
                "inverse",
                normalized_base,
                normalized_currency,
            ),
        ):
            rows = _latest_rates_by_date(
                db,
                provider_code=provider_code,
                base_currency=pair_base,
                quote_currency=pair_quote,
                start=earliest_rate_date,
                end=latest_rate_date,
                known_at=known_at,
            )
            aligned, error = _align_rates_to_dates(
                rows=rows,
                target_dates=selected_dates,
                max_age_days=effective_max_age_days,
            )
            if aligned is None:
                if rows and error is not None:
                    coverage_errors.append(f"{provider_code}/{conversion_method}: {error}")
                continue
            rates_by_date: dict[date, Decimal] = {}
            records_by_date: dict[date, FxRateRecord] = {}
            source_dates_by_date: dict[date, date] = {}
            for target_date, record in aligned.items():
                rate = record.rate
                if conversion_method == "inverse":
                    rate = (Decimal("1") / rate).quantize(FX_RATE_QUANT)
                rates_by_date[target_date] = rate
                records_by_date[target_date] = record
                source_dates_by_date[target_date] = record.rate_date
            return FxRateHistorySelection(
                currency=normalized_currency,
                base_currency=normalized_base,
                rates_by_date=rates_by_date,
                records_by_date=records_by_date,
                source_rate_dates_by_date=source_dates_by_date,
                conversion_method=conversion_method,
                provider_code=provider_code,
                max_age_days=effective_max_age_days,
            )

    suffix = f"；{'；'.join(coverage_errors[:3])}" if coverage_errors else ""
    allowed_age_text = "/".join(str(value) for value in sorted(set(attempted_max_age_days)))
    raise FxRateError(
        f"{normalized_currency}/{normalized_base} 的正式 FX 历史无法覆盖 "
        f"{selected_dates[0].isoformat()} 至 {selected_dates[-1].isoformat()}，"
        f"且每个目标日最多允许沿用 {allowed_age_text} 天{suffix}。"
    )


def _latest_two_rates(
    db: Session,
    *,
    provider_code: str,
    base_currency: str,
    quote_currency: str,
    as_of: date,
    known_at: datetime,
) -> tuple[FxRateRecord, FxRateRecord] | None:
    rows = list(
        db.scalars(
            select(FxRateRecord)
            .join(FxRateRecord.provider)
            .where(
                DataProviderRecord.code == provider_code,
                FxRateRecord.base_currency == base_currency,
                FxRateRecord.quote_currency == quote_currency,
                FxRateRecord.rate_date <= as_of,
                FxRateRecord.known_at <= known_at,
            )
            .order_by(
                FxRateRecord.rate_date.desc(),
                FxRateRecord.known_at.desc(),
                FxRateRecord.ingested_at.desc(),
                FxRateRecord.id.desc(),
            )
        )
    )
    latest_by_date: dict[date, FxRateRecord] = {}
    for row in rows:
        latest_by_date.setdefault(row.rate_date, row)
        if len(latest_by_date) == 2:
            break
    selected = list(latest_by_date.values())
    if len(selected) < 2:
        return None
    return selected[0], selected[1]


def _latest_rates_by_date(
    db: Session,
    *,
    provider_code: str,
    base_currency: str,
    quote_currency: str,
    start: date,
    end: date,
    known_at: datetime,
) -> list[FxRateRecord]:
    rows = list(
        db.scalars(
            select(FxRateRecord)
            .join(FxRateRecord.provider)
            .where(
                DataProviderRecord.code == provider_code,
                FxRateRecord.base_currency == base_currency,
                FxRateRecord.quote_currency == quote_currency,
                FxRateRecord.rate_date >= start,
                FxRateRecord.rate_date <= end,
                FxRateRecord.known_at <= known_at,
            )
            .order_by(
                FxRateRecord.rate_date.asc(),
                FxRateRecord.known_at.desc(),
                FxRateRecord.ingested_at.desc(),
                FxRateRecord.id.desc(),
            )
        )
    )
    latest_by_date: dict[date, FxRateRecord] = {}
    for row in rows:
        latest_by_date.setdefault(row.rate_date, row)
    return [latest_by_date[rate_date] for rate_date in sorted(latest_by_date)]


def _align_rates_to_dates(
    *,
    rows: list[FxRateRecord],
    target_dates: list[date],
    max_age_days: int,
) -> tuple[dict[date, FxRateRecord] | None, str | None]:
    aligned: dict[date, FxRateRecord] = {}
    row_index = 0
    current: FxRateRecord | None = None
    for target_date in target_dates:
        while row_index < len(rows) and rows[row_index].rate_date <= target_date:
            current = rows[row_index]
            row_index += 1
        if current is None:
            return None, f"{target_date.isoformat()} 之前没有可知汇率"
        age_days = (target_date - current.rate_date).days
        if age_days > max_age_days:
            return (
                None,
                f"{target_date.isoformat()} 使用的最近汇率已陈旧 {age_days} 天",
            )
        aligned[target_date] = current
    return aligned, None


def _validate_rate_freshness(
    record: FxRateRecord,
    *,
    as_of: date,
    max_age_days: int,
) -> None:
    age_days = (as_of - record.rate_date).days
    if age_days > max_age_days:
        raise FxRateError(
            f"{record.base_currency}/{record.quote_currency} 最新正式汇率已过期 "
            f"{age_days} 天，当前数据源最多允许 {max_age_days} 天。"
        )


def _selected_fx_providers(db: Session) -> list[DataSourceSelection]:
    return list(
        db.scalars(
            select(DataSourceSelection)
            .join(
                DataProviderRecord,
                DataProviderRecord.code == DataSourceSelection.provider_code,
            )
            .where(
                DataSourceSelection.dataset == FX_DATASET_CODE,
                DataSourceSelection.is_enabled.is_(True),
                DataProviderRecord.is_active.is_(True),
            )
            .order_by(
                DataSourceSelection.priority.asc(),
                DataSourceSelection.created_at.asc(),
            )
        )
    )


def _selection_max_age_days(selection: DataSourceSelection) -> int:
    configured = selection.config.get("max_age_days")
    if configured is None:
        return MAX_FX_RATE_AGE_DAYS
    if isinstance(configured, bool):
        raise FxRateError("FX 数据源 max_age_days 配置必须是整数。")
    if isinstance(configured, int):
        value = configured
    elif isinstance(configured, str):
        try:
            value = int(configured)
        except ValueError as exc:
            raise FxRateError("FX 数据源 max_age_days 配置必须是整数。") from exc
    else:
        raise FxRateError("FX 数据源 max_age_days 配置必须是整数。")
    if value < 0 or value > 30:
        raise FxRateError("FX 数据源 max_age_days 配置必须位于 0 到 30 之间。")
    return value


def _get_or_create_provider(db: Session, provider_code: str) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == provider_code))
    if provider is not None:
        if not provider.is_active:
            raise FxRateError("所选 FX 数据源已停用。")
        return provider
    if provider_code != MANUAL_FX_PROVIDER_CODE:
        raise FxRateError("未找到所选 FX 数据源。")
    provider = DataProviderRecord(
        code=MANUAL_FX_PROVIDER_CODE,
        name="人工录入 FX 汇率",
        provider_type="manual",
        config={"scope": "fx_rates", "requires_source_reference": True},
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


def _ensure_provider_selection(db: Session, provider_code: str) -> None:
    existing = db.scalar(
        select(DataSourceSelection.id).where(
            DataSourceSelection.dataset == FX_DATASET_CODE,
            DataSourceSelection.market.is_(None),
            DataSourceSelection.provider_code == provider_code,
        )
    )
    if existing is not None:
        return
    db.add(
        DataSourceSelection(
            dataset=FX_DATASET_CODE,
            market=None,
            provider_code=provider_code,
            priority=100,
            is_enabled=True,
            purpose="primary",
            config={},
            notes="保存正式 FX 汇率时自动加入 fallback；可在数据源管理中调整。",
        )
    )
