from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.datahub.providers.common import (
    NormalizedAdjustmentFactor,
    NormalizedFinanceBasic,
    NormalizedInstrument,
    NormalizedTradeCalendar,
)
from app.models import (
    AdjustmentFactorRecord,
    DataJob,
    DataLineageEvent,
    DataProviderRecord,
    Exchange,
    FinanceBasicRecord,
    Instrument,
    Market,
    MarketCalendar,
)


class HasLineage(Protocol):
    @property
    def lineage(self) -> dict[str, object]: ...


class AshareDatasetFetcher(Protocol):
    async def fetch_instruments(self) -> list[NormalizedInstrument]: ...

    async def fetch_trade_calendar(
        self,
        *,
        start: date,
        end: date,
    ) -> list[NormalizedTradeCalendar]: ...

    async def fetch_adj_factors(
        self,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedAdjustmentFactor]: ...

    async def fetch_finance_basic(
        self,
        *,
        symbols: list[str],
    ) -> list[NormalizedFinanceBasic]: ...


@dataclass(frozen=True)
class AshareDatasetJobRequest:
    job_code: str
    provider_code: str
    dataset: str
    symbols: list[str] | None = None
    start: date | None = None
    end: date | None = None
    market: str = "CN_A"


@dataclass(frozen=True)
class AshareDatasetJobResult:
    job_id: str
    records_fetched: int
    records_inserted: int
    records_updated: int


async def run_ashare_dataset_job(
    db: Session,
    *,
    request: AshareDatasetJobRequest,
    provider: AshareDatasetFetcher,
) -> AshareDatasetJobResult:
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
        dataset=request.dataset,
        market=request.market,
        symbols=request.symbols or [],
        job_type="sync_dataset",
        status="running",
        started_at=now,
        records_fetched=0,
        records_inserted=0,
        records_updated=0,
        records_failed=0,
        params=build_job_params(request),
        lineage={"provider_type": provider_record.provider_type},
    )
    db.add(job)
    db.flush()

    try:
        inserted, updated = await fetch_and_persist_dataset(
            db,
            request=request,
            provider=provider,
            provider_record=provider_record,
            job=job,
        )
        fetched = inserted + updated
        job.status = "completed"
        job.finished_at = now_china()
        job.records_fetched = fetched
        job.records_inserted = inserted
        job.records_updated = updated
        db.flush()
        return AshareDatasetJobResult(
            job_id=job.id,
            records_fetched=fetched,
            records_inserted=inserted,
            records_updated=updated,
        )
    except Exception as exc:
        job.status = "failed"
        job.finished_at = now_china()
        job.error_message = str(exc)
        db.flush()
        raise


def build_job_params(request: AshareDatasetJobRequest) -> dict[str, object]:
    params: dict[str, object] = {}
    if request.start is not None:
        params["start"] = request.start.isoformat()
    if request.end is not None:
        params["end"] = request.end.isoformat()
    return params


async def fetch_and_persist_dataset(
    db: Session,
    *,
    request: AshareDatasetJobRequest,
    provider: AshareDatasetFetcher,
    provider_record: DataProviderRecord,
    job: DataJob,
) -> tuple[int, int]:
    if request.dataset == "cn_a_instruments":
        instrument_records = await provider.fetch_instruments()
        return persist_records(
            db,
            job=job,
            provider_record=provider_record,
            records=instrument_records,
            upsert=upsert_instrument,
            target_table="instruments",
            target_ref=instrument_ref,
        )

    if request.dataset == "cn_a_trade_calendar":
        start, end = require_date_range(request)
        calendar_records = await provider.fetch_trade_calendar(start=start, end=end)
        return persist_records(
            db,
            job=job,
            provider_record=provider_record,
            records=calendar_records,
            upsert=upsert_trade_calendar,
            target_table="market_calendars",
            target_ref=calendar_ref,
        )

    if request.dataset == "cn_a_adj_factors":
        start, end = require_date_range(request)
        factor_records = await provider.fetch_adj_factors(
            symbols=request.symbols or [],
            start=start,
            end=end,
        )
        return persist_records(
            db,
            job=job,
            provider_record=provider_record,
            records=factor_records,
            upsert=upsert_adjustment_factor,
            target_table="adjustment_factors",
            target_ref=factor_ref,
        )

    if request.dataset == "cn_a_finance_basic":
        finance_records = await provider.fetch_finance_basic(symbols=request.symbols or [])
        return persist_records(
            db,
            job=job,
            provider_record=provider_record,
            records=finance_records,
            upsert=upsert_finance_basic,
            target_table="finance_basic",
            target_ref=finance_ref,
        )

    raise ValueError(f"Unsupported A-share dataset: {request.dataset}")


def require_date_range(request: AshareDatasetJobRequest) -> tuple[date, date]:
    if request.start is None or request.end is None:
        raise ValueError(f"{request.dataset} requires start and end dates.")
    return request.start, request.end


def persist_records[RecordT: HasLineage](
    db: Session,
    *,
    job: DataJob,
    provider_record: DataProviderRecord,
    records: Sequence[RecordT],
    upsert: Callable[[Session, DataProviderRecord, RecordT], bool],
    target_table: str,
    target_ref: Callable[[RecordT], dict[str, object]],
) -> tuple[int, int]:
    inserted = 0
    updated = 0
    for record in records:
        was_inserted = upsert(db, provider_record, record)
        if was_inserted:
            inserted += 1
        else:
            updated += 1
        db.add(
            DataLineageEvent(
                job=job,
                dataset=job.dataset,
                source_provider=job.provider_code,
                source_ref=record.lineage,
                target_table=target_table,
                target_ref=target_ref(record),
                transform_version=f"{job.dataset}.v1",
                input_hash=None,
                output_hash=None,
            )
        )
    return inserted, updated


def ensure_cn_a_market(db: Session) -> Market:
    market = db.scalar(select(Market).where(Market.code == "CN_A"))
    if market is None:
        market = Market(
            code="CN_A",
            name="A Share",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        db.add(market)
        db.flush()
    return market


def ensure_exchange(db: Session, market: Market, exchange_code: str) -> Exchange:
    exchange = db.scalar(
        select(Exchange).where(
            Exchange.market_id == market.id,
            Exchange.code == exchange_code,
        )
    )
    if exchange is None:
        exchange = Exchange(
            market=market,
            code=exchange_code,
            name={
                "SSE": "Shanghai Stock Exchange",
                "SZSE": "Shenzhen Stock Exchange",
                "BSE": "Beijing Stock Exchange",
            }.get(exchange_code, exchange_code),
        )
        db.add(exchange)
        db.flush()
    return exchange


def upsert_instrument(
    db: Session,
    provider_record: DataProviderRecord,
    record: NormalizedInstrument,
) -> bool:
    market = ensure_cn_a_market(db)
    exchange = ensure_exchange(db, market, record.exchange)
    instrument = db.scalar(
        select(Instrument).where(
            Instrument.market_id == market.id,
            Instrument.symbol == record.symbol,
        )
    )
    if instrument is None:
        db.add(
            Instrument(
                market=market,
                exchange=exchange,
                symbol=record.symbol,
                name=record.name,
                instrument_type=record.instrument_type,
                lot_size=record.lot_size,
                tick_size=record.tick_size,
                listing_status=record.listing_status,
            )
        )
        return True

    instrument.exchange = exchange
    instrument.name = record.name
    instrument.instrument_type = record.instrument_type
    instrument.lot_size = record.lot_size
    instrument.tick_size = record.tick_size
    instrument.listing_status = record.listing_status
    return False


def upsert_trade_calendar(
    db: Session,
    provider_record: DataProviderRecord,
    record: NormalizedTradeCalendar,
) -> bool:
    market = ensure_cn_a_market(db)
    calendar = db.scalar(
        select(MarketCalendar).where(
            MarketCalendar.market_id == market.id,
            MarketCalendar.trade_date == record.trade_date,
        )
    )
    if calendar is None:
        db.add(MarketCalendar(market=market, trade_date=record.trade_date, is_open=record.is_open))
        return True

    calendar.is_open = calendar.is_open or record.is_open
    return False


def upsert_adjustment_factor(
    db: Session,
    provider_record: DataProviderRecord,
    record: NormalizedAdjustmentFactor,
) -> bool:
    stored = db.scalar(
        select(AdjustmentFactorRecord).where(
            AdjustmentFactorRecord.market == record.market,
            AdjustmentFactorRecord.symbol == record.symbol,
            AdjustmentFactorRecord.trade_date == record.trade_date,
        )
    )
    if stored is None:
        db.add(
            AdjustmentFactorRecord(
                provider=provider_record,
                market=record.market,
                symbol=record.symbol,
                trade_date=record.trade_date,
                adj_factor=record.adj_factor,
            )
        )
        return True

    stored.provider = provider_record
    stored.adj_factor = record.adj_factor
    return False


def upsert_finance_basic(
    db: Session,
    provider_record: DataProviderRecord,
    record: NormalizedFinanceBasic,
) -> bool:
    stored = db.scalar(
        select(FinanceBasicRecord).where(
            FinanceBasicRecord.market == record.market,
            FinanceBasicRecord.symbol == record.symbol,
            FinanceBasicRecord.period_end == record.period_end,
        )
    )
    if stored is None:
        db.add(
            FinanceBasicRecord(
                provider=provider_record,
                market=record.market,
                symbol=record.symbol,
                period_end=record.period_end,
                announcement_date=record.announcement_date,
                eps=record.eps,
                bps=record.bps,
                roe=record.roe,
                roa=record.roa,
                gross_profit_margin=record.gross_profit_margin,
                net_profit_margin=record.net_profit_margin,
                debt_to_assets=record.debt_to_assets,
            )
        )
        return True

    stored.provider = provider_record
    stored.announcement_date = record.announcement_date
    stored.eps = record.eps
    stored.bps = record.bps
    stored.roe = record.roe
    stored.roa = record.roa
    stored.gross_profit_margin = record.gross_profit_margin
    stored.net_profit_margin = record.net_profit_margin
    stored.debt_to_assets = record.debt_to_assets
    return False


def instrument_ref(record: NormalizedInstrument) -> dict[str, object]:
    return {"market": record.market, "symbol": record.symbol}


def calendar_ref(record: NormalizedTradeCalendar) -> dict[str, object]:
    return {"market": record.market, "trade_date": record.trade_date.isoformat()}


def factor_ref(record: NormalizedAdjustmentFactor) -> dict[str, object]:
    return {
        "market": record.market,
        "symbol": record.symbol,
        "trade_date": record.trade_date.isoformat(),
    }


def finance_ref(record: NormalizedFinanceBasic) -> dict[str, object]:
    return {
        "market": record.market,
        "symbol": record.symbol,
        "period_end": record.period_end.isoformat(),
    }
