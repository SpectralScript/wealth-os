"""只读装配一个固定市场、固定日历的组合风险窗口。"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated

from pydantic import AwareDatetime, Field, ValidationError
from sqlalchemy.orm import Session

from app.application.fixed_data import visible_fixed_data_reference
from app.application.portfolio_opening import OpeningConflict, OpeningNotFound
from app.application.quant_gateway import (
    QuantFixedDataQuery,
    QuantFixedDataResult,
    QuantFixedDataVersion,
    QuantGateway,
)
from app.core.time import CHINA_TZ
from app.domain.portfolio_opening import OpeningFields
from app.domain.portfolio_risk import (
    CALENDAR_ITEM,
    PRICE_ITEM,
    RETURN_SESSIONS,
    PortfolioRiskAssessmentCreate,
    RiskBlocker,
    RiskDataEvidence,
    RiskHistoryEvidence,
)
from app.domain.portfolio_valuation import ValuationDetails
from app.models.fixed_data import FixedDataAccessReference

CALENDAR_FIELDS = (
    "calendar_date",
    "calendar_id",
    "exchange",
    "security_type",
    "known_at",
    "is_open",
)
CLOSE_FIELDS = ("trade_date", "symbol", "exchange", "currency", "known_at", "close")
WINDOW_DAYS = 40


class CalendarRow(OpeningFields):
    calendar_date: date
    calendar_id: str
    exchange: str
    security_type: str
    known_at: AwareDatetime
    is_open: Annotated[bool, Field(strict=True)]


class CloseRow(OpeningFields):
    trade_date: date
    symbol: str
    exchange: str
    currency: str
    known_at: AwareDatetime
    close: Annotated[Decimal, Field(gt=0, le=10**12)]


class RiskDataIncomplete(ValueError):
    def __init__(
        self, code: str, message: str, *, history: RiskHistoryEvidence | None = None
    ) -> None:
        super().__init__(message)
        self.blocker = RiskBlocker(code=code, message=message)
        self.history = history


@dataclass(frozen=True)
class RiskPriceWindow:
    evidence: RiskHistoryEvidence
    closes: dict[str, tuple[float, ...]]


def _authorized(
    db: Session,
    owner: str,
    reference_id: str,
    item_code: str,
) -> FixedDataAccessReference:
    ref = visible_fixed_data_reference(db, f"user:{owner}", reference_id)
    if ref is None or ref.item_code != item_code:
        raise OpeningNotFound("未找到本人获授权的固定日历或日行情版本。")
    return ref


def _describe(
    gateway: QuantGateway,
    ref: FixedDataAccessReference,
    data_name: str,
    columns: tuple[str, ...],
) -> QuantFixedDataVersion:
    value = gateway.describe_data_version(ref.version_id, workspace_key=ref.workspace_key)
    if (
        value.version_id != ref.version_id
        or value.kind != "standard"
        or value.data_name != data_name
        or not set(columns).issubset({field.name for field in value.fields})
        or value.known_at_field != "known_at"
    ):
        raise RiskDataIncomplete("risk_history_contract", "固定版本缺少标准风险窗口字段。")
    return value


def _window_query(
    gateway: QuantGateway,
    valuation: ValuationDetails,
    reference: FixedDataAccessReference,
    description: QuantFixedDataVersion,
    start: date,
    *,
    calendar: bool = False,
) -> QuantFixedDataResult:
    pit = description.history_mode == "complete"
    value = gateway.query_data_version(
        QuantFixedDataQuery(
            version_id=reference.version_id,
            workspace_key=reference.workspace_key,
            range_field="calendar_date" if calendar else "trade_date",
            range_start=start,
            range_end=valuation.valued_at.astimezone(CHINA_TZ).date() + timedelta(days=1),
            columns=CALENDAR_FIELDS if calendar else CLOSE_FIELDS,
            symbol_field=None if calendar else "symbol",
            symbols=()
            if calendar
            else tuple(sorted(row.symbol for row in valuation.business_input.price.prices)),
            revision_view="point_in_time" if pit else "latest_within_version",
            as_of=valuation.valued_at if pit else None,
        )
    )
    if (
        value.version_id != reference.version_id
        or value.source_identity != description.source_identity
    ):
        raise OpeningConflict("风险来源或运行环境已变化，请重试。")
    return value


def _days(
    rows: QuantFixedDataResult,
    valuation: ValuationDetails,
    exchange: str,
) -> list[date]:
    observed = {}
    end = valuation.valued_at.astimezone(CHINA_TZ).date()
    for data in rows.rows:
        if data["exchange"] != exchange or data["security_type"] != "stock":
            continue
        row = CalendarRow.model_validate(data)
        if (
            row.known_at > valuation.valued_at
            or not end - timedelta(days=WINDOW_DAYS - 1) <= row.calendar_date <= end
            or row.calendar_date in observed
        ):
            raise RiskDataIncomplete("risk_calendar_invalid", "日历包含重复、越界或晚到的交易日。")
        observed[row.calendar_date] = row
    opens = sorted(day for day, row in observed.items() if row.is_open)
    days = opens[-(RETURN_SESSIONS + 1) :]
    if len(days) != RETURN_SESSIONS + 1 or days[-1] != end:
        raise RiskDataIncomplete(
            "risk_calendar_missing", f"固定日历须覆盖截至 {end} 的至少 21 个开市日。"
        )
    if len({row.calendar_id for day, row in observed.items() if day >= days[0]}) != 1:
        raise RiskDataIncomplete("risk_calendar_invalid", "风险窗口出现不一致的交易日历标识。")
    if len({day for day in observed if day >= days[0]}) != (end - days[0]).days + 1:
        raise RiskDataIncomplete("risk_calendar_missing", "风险窗口内日历不连续。")
    return days


def _closes(
    result: QuantFixedDataResult,
    valuation: ValuationDetails,
    history: RiskHistoryEvidence,
) -> dict[str, tuple[float, ...]]:
    assets = {row.symbol: row for row in valuation.business_input.price.prices}
    days = set(history.sessions)
    found: dict[tuple[str, date], Decimal] = {}
    for data in result.rows:
        row = CloseRow.model_validate(data)
        key = row.symbol, row.trade_date
        if (
            row.symbol not in assets
            or row.exchange != history.exchange
            or row.currency != "CNY"
            or row.trade_date not in days
            or row.known_at > history.known_at_cutoff
            or key in found
        ):
            raise RiskDataIncomplete(
                "risk_price_invalid",
                f"{row.symbol} 含重复、越界或晚到行情，或报价币种不符。",
                history=history,
            )
        found[key] = row.close
    output = {}
    for symbol, asset in assets.items():
        missing = next((day for day in history.sessions if (symbol, day) not in found), None)
        if missing is not None:
            raise RiskDataIncomplete(
                "risk_price_missing",
                f"{symbol} 缺少 {missing} 的收盘价。",
                history=history,
            )
        if found[(symbol, history.sessions[-1])] != asset.close:
            raise RiskDataIncomplete(
                "risk_price_valuation_mismatch",
                f"{symbol} 的窗口末值与冻结估值收盘价不一致。",
                history=history,
            )
        output[asset.instrument_id] = tuple(float(found[(symbol, day)]) for day in history.sessions)
    return output


def freeze_risk_history(
    db: Session,
    gateway: QuantGateway,
    owner: str,
    command: PortfolioRiskAssessmentCreate,
    valuation: ValuationDetails,
) -> RiskPriceWindow:
    price_ref = _authorized(db, owner, command.price_reference_id, PRICE_ITEM)
    calendar_ref = _authorized(db, owner, command.calendar_reference_id, CALENDAR_ITEM)
    exchanges = {row.exchange for row in valuation.business_input.price.prices}
    if len(exchanges) != 1 or len(valuation.business_input.price.prices) != len(
        {row.symbol for row in valuation.business_input.price.prices}
    ):
        raise RiskDataIncomplete(
            "risk_venue_scope", "首个窗口要求一个交易所、正式行情代码和至少一项非零证券持仓。"
        )
    exchange = next(iter(exchanges))
    price = _describe(gateway, price_ref, "daily_prices", CLOSE_FIELDS)
    calendar = _describe(gateway, calendar_ref, "trading_calendar", CALENDAR_FIELDS)
    if price.source_identity != calendar.source_identity:
        raise OpeningConflict("风险来源所用环境不一致，请重试。")
    start = valuation.valued_at.astimezone(CHINA_TZ).date() - timedelta(days=WINDOW_DAYS - 1)
    raw_days = _window_query(gateway, valuation, calendar_ref, calendar, start, calendar=True)
    shell = RiskHistoryEvidence(
        calendar=RiskDataEvidence(version_id=calendar.version_id, query_hash=raw_days.query_hash),
        prices=RiskDataEvidence(version_id=price.version_id),
        exchange=exchange,
        sessions=[],
        known_at_cutoff=valuation.valued_at,
        source_identity=price.source_identity,
    )
    try:
        days = _days(raw_days, valuation, exchange)
    except RiskDataIncomplete as error:
        raise RiskDataIncomplete(error.blocker.code, str(error), history=shell) from error
    except ValidationError as error:
        raise RiskDataIncomplete(
            "risk_calendar_invalid",
            "固定日历缺少有效交易日或可得时间。",
            history=shell,
        ) from error
    rows = _window_query(gateway, valuation, price_ref, price, days[0])
    evidence = shell.model_copy(
        update={
            "sessions": days,
            "prices": RiskDataEvidence(version_id=price.version_id, query_hash=rows.query_hash),
        }
    )
    try:
        return RiskPriceWindow(evidence, _closes(rows, valuation, evidence))
    except ValidationError as error:
        raise RiskDataIncomplete(
            "risk_price_invalid",
            "固定行情包含空值、非正价格或无效时点。",
            history=evidence,
        ) from error
