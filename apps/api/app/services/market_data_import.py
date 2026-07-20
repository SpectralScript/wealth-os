from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.models import (
    DailyBarRecord,
    DataProviderRecord,
    DataQualityResult,
    IngestionJob,
    Market,
    MarketCalendar,
)
from app.providers.market_data import DailyBar, DataProvider
from app.services.market import get_instrument_by_market_symbol


@dataclass(frozen=True)
class MarketDataImportSummary:
    imported_rows: int
    quality_error_count: int
    job_id: str


async def import_daily_bars(
    db: Session,
    *,
    provider_record: DataProviderRecord,
    data_provider: DataProvider,
    symbols: list[str],
    start: date,
    end: date,
    source_path: str | None = None,
) -> MarketDataImportSummary:
    started_at = now_china()
    job = IngestionJob(
        provider=provider_record,
        job_type="daily_bars",
        status="running",
        started_at=started_at,
        source_path=source_path,
    )
    db.add(job)
    db.flush()

    bars = await data_provider.get_daily_bars(symbols=symbols, start=start, end=end)
    for bar in bars:
        upsert_daily_bar(db, provider_record=provider_record, job=job, bar=bar)

    quality_error_count = 0
    for result in build_ohlc_quality_results(job, bars):
        db.add(result)
        quality_error_count += 1
    for result in build_missing_daily_bar_results(
        db,
        job=job,
        bars=bars,
        symbols=symbols,
        start=start,
        end=end,
    ):
        db.add(result)
        quality_error_count += 1

    job.status = "completed"
    job.finished_at = now_china()
    job.message = f"导入完成：{len(bars)} 条日 K，质量错误 {quality_error_count} 条。"
    db.flush()

    return MarketDataImportSummary(
        imported_rows=len(bars),
        quality_error_count=quality_error_count,
        job_id=job.id,
    )


def upsert_daily_bar(
    db: Session,
    *,
    provider_record: DataProviderRecord,
    job: IngestionJob,
    bar: DailyBar,
) -> None:
    instrument = get_instrument_by_market_symbol(
        db,
        market_code=bar.market,
        symbol=bar.symbol,
        as_of=bar.trade_date,
    )
    record = db.scalar(
        select(DailyBarRecord).where(
            DailyBarRecord.market == bar.market,
            DailyBarRecord.symbol == bar.symbol,
            DailyBarRecord.trade_date == bar.trade_date,
        )
    )
    if record is None:
        db.add(
            DailyBarRecord(
                provider=provider_record,
                source_job=job,
                instrument=instrument,
                market=bar.market,
                symbol=bar.symbol,
                trade_date=bar.trade_date,
                open=bar.open,
                high=bar.high,
                low=bar.low,
                close=bar.close,
                volume=bar.volume,
                amount=bar.amount,
            )
        )
        return

    record.provider = provider_record
    record.source_job = job
    record.instrument = instrument
    record.open = bar.open
    record.high = bar.high
    record.low = bar.low
    record.close = bar.close
    record.volume = bar.volume
    record.amount = bar.amount


def build_ohlc_quality_results(
    job: IngestionJob,
    bars: list[DailyBar],
) -> list[DataQualityResult]:
    results: list[DataQualityResult] = []
    for bar in bars:
        if bar.low <= bar.open <= bar.high and bar.low <= bar.close <= bar.high:
            continue
        results.append(
            DataQualityResult(
                job=job,
                market=bar.market,
                symbol=bar.symbol,
                trade_date=bar.trade_date,
                check_code="OHLC_VALID",
                severity="error",
                message="OHLC 价格关系非法。",
                details={
                    "open": str(bar.open),
                    "high": str(bar.high),
                    "low": str(bar.low),
                    "close": str(bar.close),
                },
            )
        )
    return results


def build_missing_daily_bar_results(
    db: Session,
    *,
    job: IngestionJob,
    bars: list[DailyBar],
    symbols: list[str],
    start: date,
    end: date,
) -> list[DataQualityResult]:
    imported_by_symbol = {(bar.market, bar.symbol, bar.trade_date) for bar in bars}
    markets_by_symbol = {bar.symbol: bar.market for bar in bars}
    results: list[DataQualityResult] = []

    for symbol in symbols:
        market_code = markets_by_symbol.get(symbol)
        if market_code is None:
            continue
        open_dates = list_open_trade_dates(db, market_code=market_code, start=start, end=end)
        for trade_date in open_dates:
            if (market_code, symbol, trade_date) in imported_by_symbol:
                continue
            results.append(
                DataQualityResult(
                    job=job,
                    market=market_code,
                    symbol=symbol,
                    trade_date=trade_date,
                    check_code="MISSING_DAILY_BAR",
                    severity="error",
                    message="缺少开市日行情。",
                    details={},
                )
            )
    return results


def list_open_trade_dates(
    db: Session,
    *,
    market_code: str,
    start: date,
    end: date,
) -> list[date]:
    return list(
        db.scalars(
            select(MarketCalendar.trade_date)
            .join(MarketCalendar.market)
            .where(
                Market.code == market_code,
                MarketCalendar.trade_date >= start,
                MarketCalendar.trade_date <= end,
                MarketCalendar.is_open.is_(True),
            )
            .order_by(MarketCalendar.trade_date)
        )
    )
