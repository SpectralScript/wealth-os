from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import CHINA_TZ, now_china
from app.datahub.providers.common import (
    NormalizedAdjustmentFactor,
    NormalizedCorporateAction,
    NormalizedFinanceBasic,
    NormalizedInstrument,
    NormalizedTradeCalendar,
)
from app.datahub.validators.corporate_actions import validate_corporate_actions
from app.models import (
    AdjustmentFactorRecord,
    CorporateAction,
    DataItemRecord,
    DataJob,
    DataLineageEvent,
    DataProviderRecord,
    DataQualityIssue,
    Exchange,
    FinanceBasicRecord,
    Instrument,
    InstrumentClassification,
    Market,
    MarketCalendar,
)
from app.services.instrument_identity import ensure_ticker_identifier
from app.services.market import get_instrument_by_market_symbol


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

    async def fetch_corporate_actions(
        self,
        *,
        symbols: list[str],
    ) -> list[NormalizedCorporateAction]: ...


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
        with db.begin_nested():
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
        result = persist_records(
            db,
            job=job,
            provider_record=provider_record,
            records=finance_records,
            upsert=upsert_finance_basic,
            target_table="finance_basic",
            target_ref=finance_ref,
        )
        persist_finance_basic_versions(
            db,
            job=job,
            provider_record=provider_record,
            records=finance_records,
        )
        return result

    if request.dataset == "cn_a_corporate_actions":
        action_records = await provider.fetch_corporate_actions(symbols=request.symbols or [])
        for finding in validate_corporate_actions(action_records):
            db.add(
                DataQualityIssue(
                    dataset=request.dataset,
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
        return persist_records(
            db,
            job=job,
            provider_record=provider_record,
            records=action_records,
            upsert=upsert_corporate_action,
            target_table="corporate_actions",
            target_ref=corporate_action_ref,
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
    market = db.scalar(select(Market).where(Market.code == "CN"))
    if market is None:
        market = db.scalar(select(Market).where(Market.code == "CN_A"))
    if market is None:
        market = Market(
            code="CN",
            name="A Share",
            country_code="CN",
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
    validate_instrument_lifecycle(record, existing=instrument)
    created = instrument is None
    if instrument is None:
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol=record.symbol,
            name=record.name,
            instrument_type=record.instrument_type,
            lot_size=record.lot_size,
            tick_size=record.tick_size,
            listing_status=record.listing_status,
            listed_on=record.list_date,
            delisted_on=record.delist_date,
        )
        db.add(instrument)
        db.flush()

    instrument.exchange = exchange
    instrument.name = record.name
    instrument.instrument_type = record.instrument_type
    instrument.lot_size = record.lot_size
    instrument.tick_size = record.tick_size
    instrument.listing_status = record.listing_status
    instrument.listed_on = record.list_date
    instrument.delisted_on = record.delist_date
    ensure_ticker_identifier(
        db,
        instrument=instrument,
        provider_code=provider_record.code,
    )
    persist_instrument_industry_classification(
        db,
        instrument=instrument,
        provider_record=provider_record,
        record=record,
    )
    return created


def validate_instrument_lifecycle(
    record: NormalizedInstrument,
    *,
    existing: Instrument | None,
) -> None:
    supported_statuses = {"listed", "delisted", "paused", "pending"}
    if record.listing_status not in supported_statuses:
        raise ValueError(
            f"证券 {record.symbol} 的上市状态无法识别：{record.listing_status}。"
        )
    if record.listing_status == "delisted" and record.delist_date is None:
        raise ValueError(f"退市证券 {record.symbol} 缺少权威退市日期，已拒绝同步。")
    if record.listing_status != "delisted" and record.delist_date is not None:
        raise ValueError(
            f"非退市证券 {record.symbol} 携带退市日期 {record.delist_date.isoformat()}，"
            "已拒绝同步。"
        )
    if (
        record.list_date is not None
        and record.delist_date is not None
        and record.delist_date < record.list_date
    ):
        raise ValueError(f"证券 {record.symbol} 的退市日期早于上市日期，已拒绝同步。")
    if existing is not None and existing.delisted_on is not None:
        if record.listing_status != "delisted":
            raise ValueError(
                f"证券 {record.symbol} 已于 {existing.delisted_on.isoformat()} 退市，"
                "普通主数据同步不能撤销退市状态。"
            )


def persist_instrument_industry_classification(
    db: Session,
    *,
    instrument: Instrument,
    provider_record: DataProviderRecord,
    record: NormalizedInstrument,
) -> None:
    industry_name = (record.industry_name or "").strip()
    scheme = (record.industry_scheme or "").strip().upper()
    if not industry_name or not scheme:
        return
    observed_at = now_china()
    latest = db.scalar(
        select(InstrumentClassification)
        .where(
            InstrumentClassification.instrument_id == instrument.id,
            InstrumentClassification.scheme == scheme,
            InstrumentClassification.level == 1,
            InstrumentClassification.provider_code == provider_record.code,
        )
        .order_by(
            InstrumentClassification.known_at.desc(),
            InstrumentClassification.ingested_at.desc(),
            InstrumentClassification.id.desc(),
        )
    )
    if latest is not None and latest.name == industry_name:
        return
    source_payload = {
        "instrument_id": instrument.id,
        "scheme": scheme,
        "level": 1,
        "name": industry_name,
        "provider_code": provider_record.code,
        "previous_record_id": latest.id if latest is not None else None,
    }
    source_hash = hashlib.sha256(
        json.dumps(
            source_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    existing = db.scalar(
        select(InstrumentClassification).where(
            InstrumentClassification.instrument_id == instrument.id,
            InstrumentClassification.scheme == scheme,
            InstrumentClassification.level == 1,
            InstrumentClassification.source_hash == source_hash,
        )
    )
    if existing is not None:
        return
    classification = InstrumentClassification(
        instrument=instrument,
        scheme=scheme,
        level=1,
        code=None,
        name=industry_name,
        provider_code=provider_record.code,
        source_hash=source_hash,
        valid_from=observed_at.date(),
        valid_to=None,
        known_at=observed_at,
        ingested_at=observed_at,
    )
    db.add(classification)
    db.flush()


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
    instrument = get_instrument_by_market_symbol(
        db,
        market_code=record.market,
        symbol=record.symbol,
        as_of=record.trade_date,
    )
    source_hash = record.source_hash or stable_record_hash(
        {
            "market": record.market,
            "symbol": record.symbol,
            "trade_date": record.trade_date.isoformat(),
            "adj_factor": str(record.adj_factor),
        }
    )
    stored = db.scalar(
        select(AdjustmentFactorRecord).where(
            AdjustmentFactorRecord.provider_id == provider_record.id,
            AdjustmentFactorRecord.market == record.market,
            AdjustmentFactorRecord.symbol == record.symbol,
            AdjustmentFactorRecord.trade_date == record.trade_date,
            AdjustmentFactorRecord.source_hash == source_hash,
        )
    )
    if stored is None:
        ingested_at = now_china()
        db.add(
            AdjustmentFactorRecord(
                provider=provider_record,
                instrument=instrument,
                market=record.market,
                symbol=record.symbol,
                trade_date=record.trade_date,
                adj_factor=record.adj_factor,
                source_hash=source_hash,
                known_at=ingested_at,
                ingested_at=ingested_at,
            )
        )
        return True

    return False


def upsert_corporate_action(
    db: Session,
    provider_record: DataProviderRecord,
    record: NormalizedCorporateAction,
) -> bool:
    instrument = get_instrument_by_market_symbol(
        db,
        market_code=record.market,
        symbol=record.symbol,
        as_of=record.ex_date,
    )
    if instrument is None:
        raise ValueError(f"公司行动无法解析永久证券身份：{record.market}/{record.symbol}")
    existing = db.scalar(
        select(CorporateAction).where(
            CorporateAction.instrument_id == instrument.id,
            CorporateAction.provider_code == provider_record.code,
            CorporateAction.source_event_id == record.source_event_id,
            CorporateAction.source_hash == record.source_hash,
        )
    )
    if existing is not None:
        return False

    db.add(
        CorporateAction(
            instrument=instrument,
            action_type=record.action_type,
            provider_code=provider_record.code,
            source_event_id=record.source_event_id,
            source_hash=record.source_hash,
            ex_date=record.ex_date,
            record_date=record.record_date,
            payable_date=record.payable_date,
            effective_at=datetime.combine(
                record.ex_date,
                time.min,
                tzinfo=CHINA_TZ,
            ),
            known_at=market_date_end(record.known_date),
            ingested_at=now_china(),
            status=record.status,
            terms=record.terms,
        )
    )
    return True


def upsert_finance_basic(
    db: Session,
    provider_record: DataProviderRecord,
    record: NormalizedFinanceBasic,
) -> bool:
    instrument = get_instrument_by_market_symbol(
        db,
        market_code=record.market,
        symbol=record.symbol,
        as_of=record.period_end,
    )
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
                instrument=instrument,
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
    stored.instrument = instrument
    stored.announcement_date = record.announcement_date
    stored.eps = record.eps
    stored.bps = record.bps
    stored.roe = record.roe
    stored.roa = record.roa
    stored.gross_profit_margin = record.gross_profit_margin
    stored.net_profit_margin = record.net_profit_margin
    stored.debt_to_assets = record.debt_to_assets
    return False


def persist_finance_basic_versions(
    db: Session,
    *,
    job: DataJob,
    provider_record: DataProviderRecord,
    records: Sequence[NormalizedFinanceBasic],
) -> None:
    ingested_at = now_china()
    for record in records:
        key: dict[str, object] = {
            "instrument_code": record.symbol,
            "period_end": record.period_end.isoformat(),
        }
        values = {
            "announcement_date": (
                record.announcement_date.isoformat()
                if record.announcement_date is not None
                else None
            ),
            "eps": str(record.eps) if record.eps is not None else None,
            "bps": str(record.bps) if record.bps is not None else None,
            "roe_percent": str(record.roe) if record.roe is not None else None,
            "roa_percent": str(record.roa) if record.roa is not None else None,
            "gross_profit_margin_percent": (
                str(record.gross_profit_margin) if record.gross_profit_margin is not None else None
            ),
            "net_profit_margin_percent": (
                str(record.net_profit_margin) if record.net_profit_margin is not None else None
            ),
            "debt_to_assets_percent": (
                str(record.debt_to_assets) if record.debt_to_assets is not None else None
            ),
        }
        key_hash = stable_record_hash(key)
        source_hash = stable_record_hash(
            {
                "key": key,
                "values": values,
                "lineage": record.lineage,
            }
        )
        existing = db.scalar(
            select(DataItemRecord).where(
                DataItemRecord.data_item_code == "cn_a_finance_basic",
                DataItemRecord.provider_code == provider_record.code,
                DataItemRecord.key_hash == key_hash,
                DataItemRecord.source_hash == source_hash,
            )
        )
        if existing is None:
            effective_at = datetime.combine(
                record.period_end,
                time.min,
                tzinfo=CHINA_TZ,
            )
            known_at = (
                market_date_end(record.announcement_date)
                if record.announcement_date is not None
                else ingested_at
            )
            db.add(
                DataItemRecord(
                    data_item_code="cn_a_finance_basic",
                    provider_code=provider_record.code,
                    record_key=key,
                    key_hash=key_hash,
                    values=values,
                    lineage={
                        **record.lineage,
                        "normalization": "percent-fields-explicit-v1",
                    },
                    source_hash=source_hash,
                    observed_at=effective_at,
                    effective_at=effective_at,
                    known_at=max(known_at, effective_at),
                    ingested_at=ingested_at,
                )
            )
        db.add(
            DataLineageEvent(
                job=job,
                dataset="cn_a_finance_basic",
                source_provider=provider_record.code,
                source_ref=record.lineage,
                target_table="data_item_records",
                target_ref={
                    "data_item_code": "cn_a_finance_basic",
                    "provider_code": provider_record.code,
                    "key": key,
                    "source_hash": source_hash,
                },
                transform_version="cn_a_finance_basic.point-in-time-v2",
                input_hash=None,
                output_hash=source_hash,
            )
        )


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


def corporate_action_ref(
    record: NormalizedCorporateAction,
) -> dict[str, object]:
    return {
        "market": record.market,
        "symbol": record.symbol,
        "source_event_id": record.source_event_id,
        "source_hash": record.source_hash,
    }


def market_date_end(value: date) -> datetime:
    return datetime.combine(value, time.max, tzinfo=CHINA_TZ)


def stable_record_hash(value: dict[str, object]) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
