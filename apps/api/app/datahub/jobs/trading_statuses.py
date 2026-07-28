from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Protocol
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import CHINA_TZ, now_china
from app.datahub.providers.common import (
    NormalizedTradingStatusEvent,
    normalize_cn_a_symbol,
)
from app.models import (
    DataJob,
    DataLineageEvent,
    DataProviderRecord,
    DataQualityIssue,
    DataSourceSelection,
    Instrument,
    InstrumentTradingStatus,
    Market,
    MarketCalendar,
)
from app.services.auth import write_audit

TRADING_STATUS_DATASET_CODE = "cn_a_trading_statuses"
TRADING_STATUS_PROVIDER_CODE = "tushare"
TRADING_STATUS_TRANSFORM_VERSION = "cn_a_trading_statuses.timeline.v1"
TRADING_STATUS_MAX_RANGE_DAYS = 31
TRADING_STATUS_FAILURE_ISSUE = "TRADING_STATUS_SYNC_FAILED"
TUSHARE_SUSPEND_D_DOCUMENT_URL = "https://tushare.pro/document/2?doc_id=214"
_TIMING_SEPARATOR = re.compile(r"[,，;；、]+")
_TIMING_RANGE = re.compile(
    r"(?P<start>\d{2}:\d{2}(?::\d{2})?)\s*[-~～至]\s*"
    r"(?P<end>\d{2}:\d{2}(?::\d{2})?)"
)


class TradingStatusFetcher(Protocol):
    async def fetch_trading_status_events(
        self,
        *,
        start: date,
        end: date,
    ) -> list[NormalizedTradingStatusEvent]: ...


class TradingStatusTimelineLike(Protocol):
    @property
    def instrument_id(self) -> str: ...

    @property
    def effective_at(self) -> datetime: ...

    @property
    def status(self) -> str: ...

    @property
    def reason(self) -> str | None: ...


class TradingStatusDataJobError(ValueError):
    def __init__(self, message: str, *, job_id: str) -> None:
        super().__init__(message)
        self.job_id = job_id


@dataclass(frozen=True)
class TradingStatusDataJobRequest:
    user_id: str | None
    job_code: str
    start: date
    end: date


@dataclass(frozen=True)
class TradingStatusDataJobResult:
    job_id: str
    raw_event_count: int
    generated_record_count: int
    records_inserted: int
    records_reused: int
    correction_count: int
    covered_trade_dates: int

    @property
    def records_fetched(self) -> int:
        return self.generated_record_count

    @property
    def records_updated(self) -> int:
        return self.records_reused


@dataclass(frozen=True)
class _TimelineEntry:
    instrument_id: str
    symbol: str
    effective_at: datetime
    status: str
    reason: str
    input_hash: str
    source_ref: dict[str, object]
    is_correction: bool = False


async def run_trading_status_data_job(
    db: Session,
    *,
    request: TradingStatusDataJobRequest,
    provider: TradingStatusFetcher,
) -> TradingStatusDataJobResult:
    _validate_request(request)
    started_at = now_china()
    job = DataJob(
        job_code=request.job_code,
        provider_code=TRADING_STATUS_PROVIDER_CODE,
        dataset=TRADING_STATUS_DATASET_CODE,
        market="CN_A",
        symbols=[],
        job_type="sync_trading_statuses",
        status="running",
        started_at=started_at,
        records_fetched=0,
        records_inserted=0,
        records_updated=0,
        records_failed=0,
        params={
            "start": request.start.isoformat(),
            "end": request.end.isoformat(),
        },
        lineage={
            "provider_api": "suspend_d",
            "source_document": TUSHARE_SUSPEND_D_DOCUMENT_URL,
            "transform_version": TRADING_STATUS_TRANSFORM_VERSION,
            "coverage_semantics": "successful_complete_daily_list",
        },
    )
    db.add(job)
    db.flush()

    try:
        with db.begin_nested():
            provider_record = _require_provider(db)
            _ensure_source_selection(db)
            market, calendars = _load_calendar_coverage(
                db,
                start=request.start,
                end=request.end,
            )
            open_dates = [item.trade_date for item in calendars if item.is_open]
            instruments = _load_candidate_instruments(db, market=market)
            if not instruments:
                raise ValueError("A 股证券主数据为空，请先同步 cn_a_instruments。")

            raw_events = await provider.fetch_trading_status_events(
                start=request.start,
                end=request.end,
            )
            _validate_raw_events(
                raw_events,
                start=request.start,
                end=request.end,
                open_dates=set(open_dates),
            )
            entries = _build_timelines(
                db,
                instruments=instruments,
                open_dates=open_dates,
                raw_events=raw_events,
            )
            inserted, reused = _persist_entries(
                db,
                job=job,
                provider_record=provider_record,
                entries=entries,
                known_at=started_at,
            )
            correction_count = sum(entry.is_correction for entry in entries)
            _resolve_failure_issue(db, user_id=request.user_id)

            job.status = "completed"
            job.finished_at = now_china()
            job.records_fetched = len(entries)
            job.records_inserted = inserted
            job.records_updated = reused
            job.records_failed = 0
            job.lineage = {
                **job.lineage,
                "raw_event_count": len(raw_events),
                "generated_record_count": len(entries),
                "records_reused": reused,
                "correction_count": correction_count,
                "covered_trade_dates": len(open_dates),
                "candidate_instrument_count": len(instruments),
            }
            write_audit(
                db,
                action="market_data.trading_statuses_synced",
                entity_type="data_job",
                entity_id=job.id,
                user_id=request.user_id,
                message="已同步 A 股停复牌与日内可交易状态。",
                details={
                    "provider_code": TRADING_STATUS_PROVIDER_CODE,
                    "start": request.start.isoformat(),
                    "end": request.end.isoformat(),
                    "raw_event_count": len(raw_events),
                    "generated_record_count": len(entries),
                    "records_inserted": inserted,
                    "records_reused": reused,
                    "correction_count": correction_count,
                    "covered_trade_dates": len(open_dates),
                },
            )
            db.flush()

        return TradingStatusDataJobResult(
            job_id=job.id,
            raw_event_count=len(raw_events),
            generated_record_count=len(entries),
            records_inserted=inserted,
            records_reused=reused,
            correction_count=correction_count,
            covered_trade_dates=len(open_dates),
        )
    except Exception as exc:
        job.status = "failed"
        job.finished_at = now_china()
        job.error_message = str(exc)[:2000]
        job.records_failed = 1
        _record_failure_issue(
            db,
            request=request,
            job_id=job.id,
            message=str(exc),
        )
        db.flush()
        raise TradingStatusDataJobError(str(exc), job_id=job.id) from exc


def _validate_request(request: TradingStatusDataJobRequest) -> None:
    if request.start > request.end:
        raise ValueError("交易状态同步开始日期不能晚于结束日期。")
    range_days = (request.end - request.start).days + 1
    if range_days > TRADING_STATUS_MAX_RANGE_DAYS:
        raise ValueError(f"交易状态单次同步最多 {TRADING_STATUS_MAX_RANGE_DAYS} 个自然日。")


def _require_provider(db: Session) -> DataProviderRecord:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == TRADING_STATUS_PROVIDER_CODE)
    )
    if provider is None:
        raise ValueError("TuShare 数据源不存在，请先在数据源管理中初始化。")
    if not provider.is_active:
        raise ValueError("TuShare 数据源已停用。")
    return provider


def _ensure_source_selection(db: Session) -> DataSourceSelection:
    selection = db.scalar(
        select(DataSourceSelection).where(
            DataSourceSelection.dataset == TRADING_STATUS_DATASET_CODE,
            DataSourceSelection.market == "CN_A",
            DataSourceSelection.provider_code == TRADING_STATUS_PROVIDER_CODE,
        )
    )
    if selection is None:
        selection = DataSourceSelection(
            dataset=TRADING_STATUS_DATASET_CODE,
            market="CN_A",
            provider_code=TRADING_STATUS_PROVIDER_CODE,
            priority=10,
            is_enabled=True,
            purpose="primary",
            config={
                "same_trade_date_required": True,
                "provider_api": "suspend_d",
            },
            notes=(
                "TuShare suspend_d 每日完整停复牌清单；严格订单提交要求状态与市场当地交易日一致。"
            ),
        )
        db.add(selection)
    else:
        selection.config = {
            **selection.config,
            "same_trade_date_required": True,
            "provider_api": "suspend_d",
        }
    db.flush()
    return selection


def _load_calendar_coverage(
    db: Session,
    *,
    start: date,
    end: date,
) -> tuple[Market, list[MarketCalendar]]:
    market = db.scalar(select(Market).where(Market.code == "CN"))
    if market is None:
        market = db.scalar(select(Market).where(Market.code == "CN_A"))
    if market is None:
        raise ValueError("A 股市场主数据不存在，请先同步 cn_a_instruments。")
    calendars = list(
        db.scalars(
            select(MarketCalendar)
            .where(
                MarketCalendar.market_id == market.id,
                MarketCalendar.trade_date >= start,
                MarketCalendar.trade_date <= end,
            )
            .order_by(MarketCalendar.trade_date.asc())
        )
    )
    expected_dates = {start + timedelta(days=offset) for offset in range((end - start).days + 1)}
    actual_dates = {item.trade_date for item in calendars}
    missing_dates = sorted(expected_dates - actual_dates)
    if missing_dates:
        preview = "、".join(item.isoformat() for item in missing_dates[:5])
        suffix = " 等" if len(missing_dates) > 5 else ""
        raise ValueError(f"A 股交易日历缺少 {preview}{suffix}，请先同步 cn_a_trade_calendar。")
    return market, calendars


def _load_candidate_instruments(
    db: Session,
    *,
    market: Market,
) -> list[Instrument]:
    return list(
        db.scalars(
            select(Instrument)
            .where(
                Instrument.market_id == market.id,
                Instrument.instrument_type.in_(["stock", "etf"]),
            )
            .order_by(Instrument.symbol.asc())
        )
    )


def build_trading_status_timeline_entries(
    db: Session,
    *,
    start: date,
    end: date,
    raw_events: Sequence[NormalizedTradingStatusEvent],
) -> list[_TimelineEntry]:
    """将完整 suspend_d 事件清单标准化为逐证券、逐日点时状态。"""
    market, calendars = _load_calendar_coverage(db, start=start, end=end)
    open_dates = [item.trade_date for item in calendars if item.is_open]
    instruments = _load_candidate_instruments(db, market=market)
    if not instruments:
        raise ValueError("A 股证券主数据为空，请先同步 cn_a_instruments。")
    _validate_raw_events(
        raw_events,
        start=start,
        end=end,
        open_dates=set(open_dates),
    )
    return _build_timelines(
        db,
        instruments=instruments,
        open_dates=open_dates,
        raw_events=raw_events,
    )


def persist_trading_status_timeline_entries(
    db: Session,
    *,
    entries: Sequence[TradingStatusTimelineLike],
    provider_code: str,
    known_at: datetime,
) -> tuple[int, int]:
    """写入兼容点时热投影；RawObject 到 Parquet 的正式血缘由数据产品维护。"""
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == provider_code)
    )
    if provider is None or not provider.is_active:
        raise ValueError("停复牌 RawObject 对应的数据源不存在或未启用。")
    if not entries:
        return 0, 0
    instrument_ids = {entry.instrument_id for entry in entries}
    lower = min(entry.effective_at for entry in entries)
    upper = max(entry.effective_at for entry in entries)
    existing = list(
        db.scalars(
            select(InstrumentTradingStatus).where(
                InstrumentTradingStatus.instrument_id.in_(instrument_ids),
                InstrumentTradingStatus.provider_code == provider_code,
                InstrumentTradingStatus.effective_at >= lower,
                InstrumentTradingStatus.effective_at <= upper,
            )
        )
    )
    latest_by_boundary: dict[tuple[str, datetime], InstrumentTradingStatus] = {}
    for record in existing:
        boundary = (record.instrument_id, _as_china(record.effective_at))
        current = latest_by_boundary.get(boundary)
        if current is None or (_as_china(record.known_at), record.id) > (
            _as_china(current.known_at),
            current.id,
        ):
            latest_by_boundary[boundary] = record

    inserted = 0
    reused = 0
    for entry in entries:
        boundary = (entry.instrument_id, entry.effective_at)
        latest = latest_by_boundary.get(boundary)
        if latest is not None and latest.status == entry.status and latest.reason == entry.reason:
            reused += 1
            continue
        record = InstrumentTradingStatus(
            instrument_id=entry.instrument_id,
            provider_code=provider_code,
            status=entry.status,
            reason=entry.reason,
            effective_at=entry.effective_at,
            known_at=known_at,
            ingested_at=known_at,
        )
        db.add(record)
        latest_by_boundary[boundary] = record
        inserted += 1
    db.flush()
    return inserted, reused


def _validate_raw_events(
    events: Sequence[NormalizedTradingStatusEvent],
    *,
    start: date,
    end: date,
    open_dates: set[date],
) -> None:
    for event in events:
        if event.trade_date < start or event.trade_date > end:
            raise ValueError(
                f"TuShare suspend_d 返回了请求区间外日期：{event.trade_date.isoformat()}。"
            )
        if event.trade_date not in open_dates:
            raise ValueError(
                f"TuShare suspend_d 在休市日返回停复牌事件：{event.trade_date.isoformat()}。"
            )


def _build_timelines(
    db: Session,
    *,
    instruments: Sequence[Instrument],
    open_dates: Sequence[date],
    raw_events: Sequence[NormalizedTradingStatusEvent],
) -> list[_TimelineEntry]:
    events_by_key: dict[
        tuple[str, date],
        list[NormalizedTradingStatusEvent],
    ] = defaultdict(list)
    for event in raw_events:
        events_by_key[(event.symbol, event.trade_date)].append(event)

    instrument_by_symbol: dict[str, Instrument] = {}
    for instrument in instruments:
        normalized = normalize_cn_a_symbol(instrument.symbol)
        if normalized in instrument_by_symbol:
            raise ValueError(f"A 股证券代码映射重复：{normalized}。")
        instrument_by_symbol[normalized] = instrument

    for symbol, trade_date in events_by_key:
        matched_instrument = instrument_by_symbol.get(symbol)
        if matched_instrument is None or not _instrument_active_on(
            matched_instrument,
            trade_date,
        ):
            raise ValueError(
                f"停复牌事件无法解析有效证券身份：CN_A/{symbol} ({trade_date.isoformat()})。"
            )

    entries: list[_TimelineEntry] = []
    for trade_date in open_dates:
        for instrument in instruments:
            if not _instrument_active_on(instrument, trade_date):
                continue
            symbol = normalize_cn_a_symbol(instrument.symbol)
            entries.extend(
                _build_instrument_day_timeline(
                    instrument=instrument,
                    symbol=symbol,
                    trade_date=trade_date,
                    events=events_by_key.get((symbol, trade_date), []),
                )
            )

    return _append_revision_corrections(
        db,
        entries=entries,
        instruments=instruments,
        start=min(open_dates) if open_dates else None,
        end=max(open_dates) if open_dates else None,
    )


def _instrument_active_on(instrument: Instrument, trade_date: date) -> bool:
    if instrument.listed_on is not None and instrument.listed_on > trade_date:
        return False
    if instrument.delisted_on is not None and instrument.delisted_on < trade_date:
        return False
    return instrument.listing_status == "listed" or (
        instrument.delisted_on is not None and instrument.delisted_on >= trade_date
    )


def _build_instrument_day_timeline(
    *,
    instrument: Instrument,
    symbol: str,
    trade_date: date,
    events: Sequence[NormalizedTradingStatusEvent],
) -> list[_TimelineEntry]:
    whole_day_suspensions = [
        event for event in events if event.event_type == "suspend" and event.suspend_timing is None
    ]
    whole_day_resumptions = [
        event for event in events if event.event_type == "resume" and event.suspend_timing is None
    ]
    if whole_day_suspensions and whole_day_resumptions:
        raise ValueError(f"{symbol} 在 {trade_date.isoformat()} 同时存在全天停牌和全天复牌事件。")

    event_hashes = sorted(event.source_hash for event in events)
    common_source_ref: dict[str, object] = {
        "provider": TRADING_STATUS_PROVIDER_CODE,
        "provider_api": "suspend_d",
        "source_document": TUSHARE_SUSPEND_D_DOCUMENT_URL,
        "market": "CN_A",
        "symbol": symbol,
        "trade_date": trade_date.isoformat(),
        "raw_event_hashes": event_hashes,
        "raw_events": [
            {
                "event_type": event.event_type,
                "suspend_timing": event.suspend_timing,
                "source_hash": event.source_hash,
            }
            for event in sorted(
                events,
                key=lambda item: (
                    item.event_type,
                    item.suspend_timing or "",
                    item.source_hash,
                ),
            )
        ],
        "coverage_semantics": "successful_complete_daily_list",
    }
    midnight = datetime.combine(trade_date, time.min, tzinfo=CHINA_TZ)
    if whole_day_suspensions:
        baseline_status = "suspended"
        baseline_reason = "TuShare suspend_d：全天停牌。"
    elif whole_day_resumptions:
        baseline_status = "resumed"
        baseline_reason = "TuShare suspend_d：当日复牌。"
    else:
        baseline_status = "trading"
        baseline_reason = "TuShare suspend_d 完整日覆盖：未列入全天停牌清单。"

    entries = [
        _timeline_entry(
            instrument=instrument,
            symbol=symbol,
            effective_at=midnight,
            status=baseline_status,
            reason=baseline_reason,
            source_ref=common_source_ref,
        )
    ]
    if whole_day_suspensions:
        return entries

    intervals: list[tuple[time, time]] = []
    for event in events:
        if event.event_type == "suspend" and event.suspend_timing is not None:
            intervals.extend(_parse_timing_ranges(event.suspend_timing, symbol=symbol))
    for start_time, end_time in _merge_intervals(intervals):
        timing = (
            f"{start_time.isoformat(timespec='minutes')}-{end_time.isoformat(timespec='minutes')}"
        )
        entries.append(
            _timeline_entry(
                instrument=instrument,
                symbol=symbol,
                effective_at=datetime.combine(
                    trade_date,
                    start_time,
                    tzinfo=CHINA_TZ,
                ),
                status="suspended",
                reason=f"TuShare suspend_d：日内停牌 {timing}。",
                source_ref={**common_source_ref, "normalized_suspend_timing": timing},
            )
        )
        entries.append(
            _timeline_entry(
                instrument=instrument,
                symbol=symbol,
                effective_at=datetime.combine(
                    trade_date,
                    end_time,
                    tzinfo=CHINA_TZ,
                ),
                status="resumed",
                reason=f"TuShare suspend_d：日内停牌结束 {timing}。",
                source_ref={**common_source_ref, "normalized_suspend_timing": timing},
            )
        )
    return _deduplicate_entries(entries)


def _parse_timing_ranges(
    value: str,
    *,
    symbol: str,
) -> list[tuple[time, time]]:
    ranges: list[tuple[time, time]] = []
    for segment in _TIMING_SEPARATOR.split(value.strip()):
        if not segment:
            continue
        match = _TIMING_RANGE.fullmatch(segment.strip())
        if match is None:
            raise ValueError(f"{symbol} 的停牌时段格式无法识别：{value}。")
        start_time = time.fromisoformat(match.group("start"))
        end_time = time.fromisoformat(match.group("end"))
        if start_time >= end_time:
            raise ValueError(f"{symbol} 的停牌时段起止顺序无效：{value}。")
        ranges.append((start_time, end_time))
    if not ranges:
        raise ValueError(f"{symbol} 的停牌时段为空。")
    return ranges


def _merge_intervals(
    intervals: Sequence[tuple[time, time]],
) -> list[tuple[time, time]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged = [ordered[0]]
    for start_time, end_time in ordered[1:]:
        previous_start, previous_end = merged[-1]
        if start_time <= previous_end:
            merged[-1] = (previous_start, max(previous_end, end_time))
        else:
            merged.append((start_time, end_time))
    return merged


def _timeline_entry(
    *,
    instrument: Instrument,
    symbol: str,
    effective_at: datetime,
    status: str,
    reason: str,
    source_ref: dict[str, object],
    is_correction: bool = False,
) -> _TimelineEntry:
    return _TimelineEntry(
        instrument_id=instrument.id,
        symbol=symbol,
        effective_at=effective_at,
        status=status,
        reason=reason,
        input_hash=_stable_hash(source_ref),
        source_ref=source_ref,
        is_correction=is_correction,
    )


def _deduplicate_entries(
    entries: Sequence[_TimelineEntry],
) -> list[_TimelineEntry]:
    unique: dict[tuple[str, datetime], _TimelineEntry] = {}
    priority = {"trading": 1, "resumed": 2, "suspended": 3}
    for entry in entries:
        key = (entry.instrument_id, entry.effective_at)
        existing = unique.get(key)
        if existing is None or priority.get(entry.status, 0) > priority.get(
            existing.status,
            0,
        ):
            unique[key] = entry
    return sorted(
        unique.values(),
        key=lambda item: (item.effective_at, item.instrument_id),
    )


def _append_revision_corrections(
    db: Session,
    *,
    entries: list[_TimelineEntry],
    instruments: Sequence[Instrument],
    start: date | None,
    end: date | None,
) -> list[_TimelineEntry]:
    if start is None or end is None:
        return entries
    instrument_ids = [instrument.id for instrument in instruments]
    if not instrument_ids:
        return entries
    lower = datetime.combine(start, time.min, tzinfo=CHINA_TZ)
    upper = datetime.combine(end + timedelta(days=1), time.min, tzinfo=CHINA_TZ)
    prior = list(
        db.scalars(
            select(InstrumentTradingStatus).where(
                InstrumentTradingStatus.instrument_id.in_(instrument_ids),
                InstrumentTradingStatus.provider_code == TRADING_STATUS_PROVIDER_CODE,
                InstrumentTradingStatus.effective_at >= lower,
                InstrumentTradingStatus.effective_at < upper,
            )
        )
    )
    current_by_key: dict[tuple[str, date], list[_TimelineEntry]] = defaultdict(list)
    for entry in entries:
        current_by_key[
            (
                entry.instrument_id,
                _as_china(entry.effective_at).date(),
            )
        ].append(entry)

    existing_boundaries: dict[tuple[str, date], set[datetime]] = defaultdict(set)
    for record in prior:
        effective_at = _as_china(record.effective_at)
        existing_boundaries[(record.instrument_id, effective_at.date())].add(effective_at)

    corrections: list[_TimelineEntry] = []
    for key, boundaries in existing_boundaries.items():
        current = sorted(
            current_by_key.get(key, []),
            key=lambda item: item.effective_at,
        )
        if not current:
            continue
        current_boundaries = {item.effective_at for item in current}
        for boundary in sorted(boundaries - current_boundaries):
            active = max(
                (item for item in current if item.effective_at <= boundary),
                key=lambda item: item.effective_at,
                default=None,
            )
            if active is None:
                continue
            correction_ref = {
                **active.source_ref,
                "revision_correction": True,
                "corrected_effective_at": boundary.isoformat(),
            }
            corrections.append(
                _TimelineEntry(
                    instrument_id=active.instrument_id,
                    symbol=active.symbol,
                    effective_at=boundary,
                    status=active.status,
                    reason=(
                        f"TuShare suspend_d 上游修订校正：{_status_reason_text(active.status)}。"
                    ),
                    input_hash=_stable_hash(correction_ref),
                    source_ref=correction_ref,
                    is_correction=True,
                )
            )
    return _deduplicate_entries([*entries, *corrections])


def _status_reason_text(status: str) -> str:
    return {
        "suspended": "停牌",
        "resumed": "已复牌",
        "trading": "正常交易",
    }.get(status, status)


def _persist_entries(
    db: Session,
    *,
    job: DataJob,
    provider_record: DataProviderRecord,
    entries: Sequence[_TimelineEntry],
    known_at: datetime,
) -> tuple[int, int]:
    if not entries:
        return 0, 0
    instrument_ids = {entry.instrument_id for entry in entries}
    lower = min(entry.effective_at for entry in entries)
    upper = max(entry.effective_at for entry in entries)
    existing = list(
        db.scalars(
            select(InstrumentTradingStatus).where(
                InstrumentTradingStatus.instrument_id.in_(instrument_ids),
                InstrumentTradingStatus.provider_code == provider_record.code,
                InstrumentTradingStatus.effective_at >= lower,
                InstrumentTradingStatus.effective_at <= upper,
            )
        )
    )
    latest_by_boundary: dict[
        tuple[str, datetime],
        InstrumentTradingStatus,
    ] = {}
    for record in existing:
        boundary = (
            record.instrument_id,
            _as_china(record.effective_at),
        )
        current = latest_by_boundary.get(boundary)
        if current is None or (
            _as_china(record.known_at),
            record.id,
        ) > (
            _as_china(current.known_at),
            current.id,
        ):
            latest_by_boundary[boundary] = record
    inserted = 0
    reused = 0
    for entry in entries:
        boundary = (
            entry.instrument_id,
            entry.effective_at,
        )
        latest = latest_by_boundary.get(boundary)
        if latest is not None and latest.status == entry.status and latest.reason == entry.reason:
            reused += 1
            continue
        record_id = str(uuid4())
        output_hash = _stable_hash(
            {
                "instrument_id": entry.instrument_id,
                "provider_code": provider_record.code,
                "effective_at": entry.effective_at.isoformat(),
                "status": entry.status,
                "reason": entry.reason,
                "transform_version": TRADING_STATUS_TRANSFORM_VERSION,
            }
        )
        record = InstrumentTradingStatus(
            id=record_id,
            instrument_id=entry.instrument_id,
            provider_code=provider_record.code,
            status=entry.status,
            reason=entry.reason,
            effective_at=entry.effective_at,
            known_at=known_at,
            ingested_at=known_at,
        )
        db.add(record)
        db.add(
            DataLineageEvent(
                job=job,
                dataset=TRADING_STATUS_DATASET_CODE,
                source_provider=provider_record.code,
                source_ref=entry.source_ref,
                target_table="instrument_trading_statuses",
                target_ref={
                    "id": record_id,
                    "instrument_id": entry.instrument_id,
                    "symbol": entry.symbol,
                    "effective_at": entry.effective_at.isoformat(),
                    "status": entry.status,
                },
                transform_version=TRADING_STATUS_TRANSFORM_VERSION,
                input_hash=entry.input_hash,
                output_hash=output_hash,
            )
        )
        latest_by_boundary[boundary] = record
        inserted += 1
    return inserted, reused


def _record_failure_issue(
    db: Session,
    *,
    request: TradingStatusDataJobRequest,
    job_id: str,
    message: str,
) -> None:
    issue = db.scalar(
        select(DataQualityIssue)
        .where(
            DataQualityIssue.dataset == TRADING_STATUS_DATASET_CODE,
            DataQualityIssue.provider_code == TRADING_STATUS_PROVIDER_CODE,
            DataQualityIssue.issue_type == TRADING_STATUS_FAILURE_ISSUE,
            DataQualityIssue.status == "OPEN",
        )
        .order_by(DataQualityIssue.created_at.desc())
        .limit(1)
    )
    description = f"A 股停复牌同步失败：{message}"
    evidence: dict[str, object] = {
        "job_id": job_id,
        "start": request.start.isoformat(),
        "end": request.end.isoformat(),
        "suggested_action": "检查交易日历、证券主数据、TuShare Token 和 suspend_d 权限后重试。",
    }
    if issue is None:
        db.add(
            DataQualityIssue(
                dataset=TRADING_STATUS_DATASET_CODE,
                provider_code=TRADING_STATUS_PROVIDER_CODE,
                market="CN_A",
                symbol=None,
                issue_type=TRADING_STATUS_FAILURE_ISSUE,
                severity="error",
                issue_date=request.end,
                description=description,
                evidence=evidence,
                status="OPEN",
            )
        )
        return
    issue.issue_date = request.end
    issue.description = description
    issue.evidence = evidence


def _resolve_failure_issue(
    db: Session,
    *,
    user_id: str | None,
) -> None:
    issues = list(
        db.scalars(
            select(DataQualityIssue).where(
                DataQualityIssue.dataset == TRADING_STATUS_DATASET_CODE,
                DataQualityIssue.provider_code == TRADING_STATUS_PROVIDER_CODE,
                DataQualityIssue.issue_type == TRADING_STATUS_FAILURE_ISSUE,
                DataQualityIssue.status == "OPEN",
            )
        )
    )
    resolved_at = now_china()
    for issue in issues:
        issue.status = "RESOLVED"
        issue.resolved_by = user_id
        issue.resolved_at = resolved_at


def _as_china(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=CHINA_TZ)
    return value.astimezone(CHINA_TZ)


def _stable_hash(value: dict[str, object]) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
