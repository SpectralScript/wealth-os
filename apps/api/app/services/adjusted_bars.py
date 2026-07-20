from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import AdjustmentFactorRecord, DailyBarRecord, DataProviderRecord
from app.services.price_adjustments import (
    PRICE_ADJUSTMENT_POLICY_VERSION,
    PriceAdjustmentError,
    PriceAdjustmentMode,
    adjust_price,
)

PRICE_QUANT = Decimal("0.00000001")


def list_adjusted_daily_bars(
    db: Session,
    *,
    market: str,
    symbol: str,
    mode: PriceAdjustmentMode,
    start: date | None,
    end: date | None,
    known_at_lte: datetime | None,
    provider_code: str | None,
    limit: int,
) -> list[dict[str, object]]:
    """按单一明确口径返回 K 线；复权模式缺因子时整体失败。"""

    bar_statement = (
        select(DailyBarRecord)
        .where(
            DailyBarRecord.market == market,
            DailyBarRecord.symbol == symbol,
        )
        .order_by(DailyBarRecord.trade_date)
        .limit(limit)
    )
    if start is not None:
        bar_statement = bar_statement.where(DailyBarRecord.trade_date >= start)
    if end is not None:
        bar_statement = bar_statement.where(DailyBarRecord.trade_date <= end)
    bars = list(db.scalars(bar_statement))
    if not bars:
        return []

    factors_by_date: dict[date, AdjustmentFactorRecord] = {}
    if mode != "raw":
        factor_statement = (
            select(AdjustmentFactorRecord)
            .options(selectinload(AdjustmentFactorRecord.provider))
            .where(
                AdjustmentFactorRecord.market == market,
                AdjustmentFactorRecord.symbol == symbol,
                AdjustmentFactorRecord.trade_date >= bars[0].trade_date,
                AdjustmentFactorRecord.trade_date <= bars[-1].trade_date,
            )
            .order_by(
                AdjustmentFactorRecord.trade_date,
                AdjustmentFactorRecord.known_at,
                AdjustmentFactorRecord.ingested_at,
                AdjustmentFactorRecord.created_at,
            )
        )
        if known_at_lte is not None:
            factor_statement = factor_statement.where(
                AdjustmentFactorRecord.known_at <= known_at_lte
            )
        if provider_code is not None:
            factor_statement = factor_statement.join(
                AdjustmentFactorRecord.provider
            ).where(DataProviderRecord.code == provider_code)
        for factor_row in db.scalars(factor_statement):
            factors_by_date[factor_row.trade_date] = factor_row

        missing_dates = [
            bar.trade_date
            for bar in bars
            if bar.trade_date not in factors_by_date
        ]
        if missing_dates:
            sample = "、".join(day.isoformat() for day in missing_dates[:5])
            suffix = "等" if len(missing_dates) > 5 else ""
            raise PriceAdjustmentError(
                f"{mode} 行情缺少 {len(missing_dates)} 个交易日的复权因子："
                f"{sample}{suffix}。"
            )

    anchor_factor = (
        factors_by_date[bars[-1].trade_date].adj_factor
        if mode == "qfq"
        else None
    )
    rows: list[dict[str, object]] = []
    for bar in bars:
        factor_record = factors_by_date.get(bar.trade_date)
        adjustment_factor = (
            factor_record.adj_factor if factor_record is not None else None
        )
        rows.append(
            {
                "id": bar.id,
                "instrument_id": bar.instrument_id,
                "market": bar.market,
                "symbol": bar.symbol,
                "trade_date": bar.trade_date,
                "mode": mode,
                "raw_open": bar.open,
                "raw_high": bar.high,
                "raw_low": bar.low,
                "raw_close": bar.close,
                "open": _adjust(bar.open, adjustment_factor, mode, anchor_factor),
                "high": _adjust(bar.high, adjustment_factor, mode, anchor_factor),
                "low": _adjust(bar.low, adjustment_factor, mode, anchor_factor),
                "close": _adjust(bar.close, adjustment_factor, mode, anchor_factor),
                "volume": bar.volume,
                "amount": bar.amount,
                "adjustment_factor": adjustment_factor,
                "anchor_factor": anchor_factor,
                "factor_record_id": (
                    factor_record.id if factor_record is not None else None
                ),
                "factor_provider_code": (
                    factor_record.provider.code
                    if factor_record is not None
                    else None
                ),
                "factor_known_at": (
                    factor_record.known_at
                    if factor_record is not None
                    else None
                ),
                "policy_version": PRICE_ADJUSTMENT_POLICY_VERSION,
            }
        )
    return rows


def _adjust(
    price: Decimal,
    factor: Decimal | None,
    mode: PriceAdjustmentMode,
    anchor_factor: Decimal | None,
) -> Decimal:
    adjusted = adjust_price(
        price,
        factor=factor,
        mode=mode,
        anchor_factor=anchor_factor,
    )
    return adjusted if mode == "raw" else adjusted.quantize(PRICE_QUANT)
