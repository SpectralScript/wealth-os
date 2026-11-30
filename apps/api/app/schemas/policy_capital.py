"""政策资金监测的范围、版本与接口大小约束。"""

from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints
from wealth_quant.providers.csrc_policy_notices import CsrcPolicyNotice
from wealth_quant.providers.tushare.policy_capital import (
    DisclosedStockPosition,
    EtfShareObservation,
)
from wealth_quant.research.studies.policy_capital.catalog import Entity
from wealth_quant.research.studies.policy_capital.contracts import (
    DailyFund,
    Fund,
    HoldingCap,
    IntradayFund,
    Market,
    Mode,
    NamedHolding,
    PolicyCapitalPacket,
    PolicyCapitalReport,
    PolicyEvent,
    Source,
)

from app.domain.strategy_applications import FixedFields

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
PolicyCapitalFeedStatus = Literal[
    "ok", "partial", "empty", "unconfigured", "permission", "unavailable"
]


class PolicyCapitalFeed(FixedFields):
    status: PolicyCapitalFeedStatus
    checked_at: datetime | None = None


class PolicyCapitalNoticesFeed(PolicyCapitalFeed):
    items: tuple[CsrcPolicyNotice, ...] = ()
    scanned_from: date | None = None
    scanned_to: date | None = None
    next_page: int | None = None


class PolicyCapitalStockFeed(PolicyCapitalFeed):
    symbol: str
    latest_report_on: date | None = None
    items: tuple[DisclosedStockPosition, ...] = ()
    excluded_rows: int = 0


class PolicyCapitalEtfFeed(PolicyCapitalFeed):
    symbol: str
    expected_session: date | None = None
    latest_observation: date | None = None
    items: tuple[EtfShareObservation, ...] = ()


class PolicyCapitalInput(FixedFields):
    title: Title
    as_of: AwareDatetime
    day: date
    mode: Mode
    calendar: Annotated[tuple[date, ...], Field(max_length=900)]
    funds: Annotated[tuple[Fund, ...], Field(max_length=40)] = ()
    sources: Annotated[tuple[Source, ...], Field(max_length=200)] = ()
    daily: Annotated[tuple[DailyFund, ...], Field(max_length=14000)] = ()
    intraday: Annotated[tuple[IntradayFund, ...], Field(max_length=5000)] = ()
    market: Annotated[tuple[Market, ...], Field(max_length=2000)] = ()
    holdings: Annotated[tuple[NamedHolding, ...], Field(max_length=4000)] = ()
    caps: Annotated[tuple[HoldingCap, ...], Field(max_length=500)] = ()
    events: Annotated[tuple[PolicyEvent, ...], Field(max_length=1000)] = ()
    minute: time = time(10)
    cohort_start: date | None = None
    round_trip_bps: Annotated[int, Field(ge=0, le=500)] = 30
    benchmark_symbol: str = "000300.SH"

    def study_packet(self) -> PolicyCapitalPacket:
        return PolicyCapitalPacket(
            self.as_of,
            self.day,
            self.mode,
            self.calendar,
            self.funds,
            self.sources,
            self.daily,
            self.intraday,
            self.market,
            self.holdings,
            self.caps,
            self.events,
            self.minute,
            self.cohort_start,
            self.round_trip_bps,
            self.benchmark_symbol,
        )


class PolicyCapitalSaved(FixedFields):
    id: UUID
    title: str
    as_of: datetime
    mode: Mode
    model_version: str
    state: str
    score: float | None
    fingerprint: str
    created_at: datetime


class PolicyCapitalDetail(FixedFields):
    snapshot: PolicyCapitalSaved
    packet: PolicyCapitalInput
    report: PolicyCapitalReport


class PolicyCapitalPage(FixedFields):
    items: tuple[PolicyCapitalSaved, ...]
    next_cursor: UUID | None


class PolicyCapitalBasket(FixedFields):
    index: str
    style: str
    symbols: tuple[str, ...]


class PolicyCapitalCatalog(FixedFields):
    entities: tuple[Entity, ...]
    baskets: tuple[PolicyCapitalBasket, ...]
    example: PolicyCapitalInput | None = None
    example_report: PolicyCapitalReport | None = None
    import_enabled: bool = False
