from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    Instrument,
    InstrumentTradingStatus,
    MarketCalendar,
    MarketRule,
    MarketSession,
)

BLOCKED_INSTRUMENT_STATUSES = {"halted", "suspended"}
TRADING_INSTRUMENT_STATUSES = {"resumed", "trading"}


@dataclass(frozen=True)
class MarketSubmissionDecision:
    status: str
    rule_codes: list[str]
    evidence: dict[str, object]


def check_market_submission_state(
    db: Session,
    *,
    instrument: Instrument,
    checked_at: datetime,
    strict_execution: bool,
) -> MarketSubmissionDecision:
    market_timezone = ZoneInfo(instrument.market.timezone)
    local_checked_at = _as_market_time(checked_at, market_timezone)
    trade_date = local_checked_at.date()
    blockers: list[str] = []

    calendar = db.scalar(
        select(MarketCalendar).where(
            MarketCalendar.market_id == instrument.market_id,
            MarketCalendar.trade_date == trade_date,
        )
    )
    calendar_evidence: dict[str, object] = {
        "trade_date": trade_date.isoformat(),
        "status": ("missing" if calendar is None else ("open" if calendar.is_open else "closed")),
        "calendar_id": calendar.id if calendar is not None else None,
        "note": calendar.note if calendar is not None else None,
    }
    if strict_execution and calendar is None:
        blockers.append("market_calendar_missing")
    elif strict_execution and calendar is not None and not calendar.is_open:
        blockers.append("market_closed")

    sessions = list(
        db.scalars(
            select(MarketSession)
            .where(MarketSession.market_id == instrument.market_id)
            .order_by(MarketSession.order.asc())
        )
    )
    local_time = local_checked_at.time().replace(tzinfo=None)
    active_session = next(
        (session for session in sessions if session.start_time <= local_time <= session.end_time),
        None,
    )

    rules = list(
        db.scalars(
            select(MarketRule)
            .where(
                MarketRule.market_id == instrument.market_id,
                MarketRule.effective_from <= trade_date,
                or_(
                    MarketRule.effective_to.is_(None),
                    MarketRule.effective_to >= trade_date,
                ),
                or_(
                    MarketRule.exchange_id.is_(None),
                    MarketRule.exchange_id == instrument.exchange_id,
                ),
            )
            .order_by(
                MarketRule.exchange_id.is_(None),
                MarketRule.effective_from.asc(),
            )
        )
    )
    merged_rules: dict[str, object] = {}
    for rule in rules:
        merged_rules.update(rule.rules)
    if merged_rules.get("trading_enabled") is False:
        blockers.append("market_rule_trading_disabled")

    trading_status = db.scalar(
        select(InstrumentTradingStatus)
        .where(
            InstrumentTradingStatus.instrument_id == instrument.id,
            InstrumentTradingStatus.effective_at <= checked_at,
            InstrumentTradingStatus.known_at <= checked_at,
        )
        .order_by(
            InstrumentTradingStatus.effective_at.desc(),
            InstrumentTradingStatus.known_at.desc(),
            InstrumentTradingStatus.id.desc(),
        )
        .limit(1)
    )
    status_value = trading_status.status if trading_status is not None else "unknown"
    status_effective_local = (
        _as_market_time(trading_status.effective_at, market_timezone)
        if trading_status is not None
        else None
    )
    status_is_current_trade_date = (
        status_effective_local is not None and status_effective_local.date() == trade_date
    )
    if status_value in BLOCKED_INSTRUMENT_STATUSES:
        blockers.append("instrument_trading_suspended")
    elif strict_execution and trading_status is None:
        blockers.append("instrument_trading_status_missing")
    elif strict_execution and not status_is_current_trade_date:
        blockers.append("instrument_trading_status_stale")
    elif strict_execution and status_value not in TRADING_INSTRUMENT_STATUSES:
        blockers.append("instrument_trading_status_missing")

    if instrument.listing_status != "listed":
        blockers.append("instrument_not_listed")

    evidence: dict[str, object] = {
        "checked_at": checked_at.isoformat(),
        "market_local_time": local_checked_at.isoformat(),
        "strict_execution": strict_execution,
        "instrument": {
            "id": instrument.id,
            "market": instrument.market.code,
            "exchange": instrument.exchange.code,
            "symbol": instrument.symbol,
            "listing_status": instrument.listing_status,
        },
        "calendar": calendar_evidence,
        "session": {
            "status": "open" if active_session is not None else "outside_session",
            "active_session_id": active_session.id if active_session is not None else None,
            "active_session_name": (active_session.name if active_session is not None else None),
            "configured_sessions": [
                {
                    "id": session.id,
                    "name": session.name,
                    "start_time": session.start_time.isoformat(),
                    "end_time": session.end_time.isoformat(),
                }
                for session in sessions
            ],
        },
        "market_rules": [
            {
                "id": rule.id,
                "rule_code": rule.rule_code,
                "effective_from": rule.effective_from.isoformat(),
                "effective_to": (
                    rule.effective_to.isoformat() if rule.effective_to is not None else None
                ),
                "rules": rule.rules,
            }
            for rule in rules
        ],
        "instrument_trading_status": {
            "id": trading_status.id if trading_status is not None else None,
            "status": status_value,
            "provider_code": (trading_status.provider_code if trading_status is not None else None),
            "reason": trading_status.reason if trading_status is not None else None,
            "effective_at": (
                trading_status.effective_at.isoformat() if trading_status is not None else None
            ),
            "known_at": (
                trading_status.known_at.isoformat() if trading_status is not None else None
            ),
            "ingested_at": (
                trading_status.ingested_at.isoformat() if trading_status is not None else None
            ),
            "effective_trade_date": (
                status_effective_local.date().isoformat()
                if status_effective_local is not None
                else None
            ),
            "same_trade_date": status_is_current_trade_date,
            "freshness_status": (
                "missing"
                if trading_status is None
                else ("current" if status_is_current_trade_date else "stale")
            ),
        },
    }
    return MarketSubmissionDecision(
        status="BLOCK" if blockers else "PASS",
        rule_codes=blockers,
        evidence=evidence,
    )


def _as_market_time(value: datetime, timezone: ZoneInfo) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone)
    return value.astimezone(timezone)
