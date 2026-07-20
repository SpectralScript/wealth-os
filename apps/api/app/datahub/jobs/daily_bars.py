from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.datahub.providers.common import NormalizedDailyBar
from app.datahub.validators.daily_bars import DailyBarQualityContext, validate_daily_bars
from app.models import (
    DailyBarRecord,
    DataJob,
    DataLineageEvent,
    DataProviderRecord,
    DataQualityIssue,
)
from app.services.market import get_instrument_by_market_symbol


class DailyBarFetcher(Protocol):
    async def fetch_daily_bars(
        self,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedDailyBar]: ...


@dataclass(frozen=True)
class DailyBarDataJobRequest:
    job_code: str
    provider_code: str
    symbols: list[str]
    start: date
    end: date
    market: str = "CN_A"
    quality_context: DailyBarQualityContext | None = None


@dataclass(frozen=True)
class DailyBarDataJobResult:
    job_id: str
    records_fetched: int
    records_inserted: int
    records_updated: int
    quality_issue_count: int


async def run_daily_bar_data_job(
    db: Session,
    *,
    request: DailyBarDataJobRequest,
    provider: DailyBarFetcher,
) -> DailyBarDataJobResult:
    provider_record = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == request.provider_code)
    )
    if provider_record is None:
        raise ValueError(f"Data provider does not exist: {request.provider_code}")
    if not provider_record.is_active:
        raise ValueError(f"Data provider is not active: {request.provider_code}")

    now = now_china()
    job = DataJob(
        job_code=request.job_code,
        provider_code=request.provider_code,
        dataset="cn_a_daily_bars",
        market=request.market,
        symbols=request.symbols,
        job_type="fetch_daily_bars",
        status="running",
        started_at=now,
        records_fetched=0,
        records_inserted=0,
        records_updated=0,
        records_failed=0,
        params={
            "start": request.start.isoformat(),
            "end": request.end.isoformat(),
        },
        lineage={"provider_type": provider_record.provider_type},
    )
    db.add(job)
    db.flush()

    try:
        bars = await provider.fetch_daily_bars(
            symbols=request.symbols,
            start=request.start,
            end=request.end,
        )
        inserted = 0
        updated = 0
        for bar in bars:
            was_inserted = upsert_daily_bar(db, provider_record=provider_record, bar=bar)
            if was_inserted:
                inserted += 1
            else:
                updated += 1
            db.add(build_lineage_event(job=job, provider_code=request.provider_code, bar=bar))

        quality_issue_count = 0
        if request.quality_context is not None:
            for finding in validate_daily_bars(bars, request.quality_context):
                db.add(
                    DataQualityIssue(
                        dataset=finding.dataset,
                        provider_code=request.provider_code,
                        market=finding.market,
                        symbol=finding.symbol,
                        issue_type=finding.check_code,
                        severity=finding.severity,
                        issue_date=finding.issue_date,
                        description=finding.message,
                        evidence=finding.evidence,
                        status="OPEN",
                    )
                )
                quality_issue_count += 1

        job.status = "completed"
        job.finished_at = now_china()
        job.records_fetched = len(bars)
        job.records_inserted = inserted
        job.records_updated = updated
        job.records_failed = 0
        db.flush()
        return DailyBarDataJobResult(
            job_id=job.id,
            records_fetched=len(bars),
            records_inserted=inserted,
            records_updated=updated,
            quality_issue_count=quality_issue_count,
        )
    except Exception as exc:
        job.status = "failed"
        job.finished_at = now_china()
        job.error_message = str(exc)
        db.flush()
        raise


def upsert_daily_bar(
    db: Session,
    *,
    provider_record: DataProviderRecord,
    bar: NormalizedDailyBar,
) -> bool:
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
                source_job=None,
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
        return True

    record.provider = provider_record
    record.instrument = instrument
    record.open = bar.open
    record.high = bar.high
    record.low = bar.low
    record.close = bar.close
    record.volume = bar.volume
    record.amount = bar.amount
    return False


def build_lineage_event(
    *,
    job: DataJob,
    provider_code: str,
    bar: NormalizedDailyBar,
) -> DataLineageEvent:
    return DataLineageEvent(
        job=job,
        dataset="cn_a_daily_bars",
        source_provider=provider_code,
        source_ref=bar.lineage,
        target_table="daily_bars",
        target_ref={
            "market": bar.market,
            "symbol": bar.symbol,
            "trade_date": bar.trade_date.isoformat(),
        },
        transform_version="daily_bars.v1",
        input_hash=None,
        output_hash=None,
    )
