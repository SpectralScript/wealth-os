"""装配策略看板的公开来源，计算复用 WealthQuant，结果不写入研究记录。"""

from collections.abc import Callable, Mapping, Sequence
from datetime import date
from functools import partial

from pydantic import BaseModel, TypeAdapter
from redis.exceptions import RedisError
from wealth_quant.features.daily_observation import (
    RESIDUAL_ESTIMATION,
    RESIDUAL_FORMATION,
    daily_bar_returns,
    rank_residual_cohort,
)
from wealth_quant.features.market_activity import IndustryMembership, industry_assignments
from wealth_quant.features.targets.earnings_observation import (
    annual_earnings_observation,
    quarterly_earnings_observation,
)
from wealth_quant.providers.tushare import TushareErrorKind, TushareProviderError
from wealth_quant.providers.tushare.market_industries import shenwan_security_history
from wealth_quant.providers.tushare.strategy_observation import (
    broker_annual_eps,
    preliminary_earnings_dates,
    recent_company_announcements,
    reported_eps,
)

from app.core.time import now_china
from app.domain.financial_objects import is_sh_sz_a_stock
from app.infrastructure.managed_tushare import ManagedTushareSource as _Source
from app.infrastructure.managed_tushare import enabled_tushare_source as _enabled_source
from app.infrastructure.wealth_quant.market_activity import _activity_dates
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.market_monitor import (
    _market_series,
    observation_bars,
    read_cached_equity_sessions,
)
from app.infrastructure.wealth_quant.market_stock_themes import (
    build_stock_theme_directory,
    read_stock_theme_directory,
    stock_theme_memberships,
)
from app.infrastructure.wealth_quant.market_structure import read_market_structure
from app.infrastructure.wealth_quant.market_theme_indices import read_theme_observations
from app.infrastructure.wealth_quant.sector_memberships import shenwan_catalog, shenwan_history
from app.schemas.strategy_observations import (
    AnnualEPSRead,
    CompanyAnnouncementRead,
    EarningsBoardRead,
    EventBoardRead,
    ObservationStatus,
    PeerBoardRead,
    PeerRankRead,
    QuarterlyEPSRead,
    ThemeExpansionRead,
)

REQUIRED_SESSIONS = RESIDUAL_ESTIMATION + RESIDUAL_FORMATION
MIN_RANK_SAMPLE = 5


def _read[T](load: Callable[[], T]) -> tuple[T | None, ObservationStatus]:
    try:
        return load(), "ok"
    except TushareProviderError as error:
        return None, "permission" if error.kind == TushareErrorKind.PERMISSION else "unavailable"
    except (RedisError, ValueError, TypeError, KeyError):
        return None, "unavailable"


def read_earnings_board(symbol: str) -> EarningsBoardRead:
    source = _enabled_source()
    if not source:
        return EarningsBoardRead(
            quarterly_status="unconfigured",
            annual_status="unconfigured",
            forecast_status="unconfigured",
        )
    now = now_china()

    def load() -> EarningsBoardRead:
        provider = source.provider()
        quarters, quarterly_status = _read(
            lambda: reported_eps(provider, symbol, annual=False, today=now.date())
        )
        years, annual_status = _read(
            lambda: reported_eps(provider, symbol, annual=True, today=now.date())
        )
        quarterly = quarterly_earnings_observation(quarters or (), as_of=now)
        annual = annual_earnings_observation(years or (), (), None, as_of=now)
        forecast_status: ObservationStatus = "empty"
        if annual and years:
            period = annual.period
            early, forecast_status = _read(
                lambda: preliminary_earnings_dates(provider, symbol, period)
            )
            if early is not None:
                cutoff = min((annual.published_on, *early))
                forecasts, forecast_status = _read(
                    lambda: broker_annual_eps(provider, symbol, cutoff)
                )
                annual = annual_earnings_observation(years, forecasts or (), early, as_of=now)
                if forecast_status == "ok" and annual and annual.expected_eps is None:
                    forecast_status = "partial"
        return EarningsBoardRead(
            quarterly_status="empty"
            if not quarterly and quarterly_status == "ok"
            else quarterly_status,
            annual_status="empty" if not annual and annual_status == "ok" else annual_status,
            forecast_status=forecast_status,
            quarterly=QuarterlyEPSRead.model_validate(quarterly) if quarterly else None,
            annual=AnnualEPSRead.model_validate(annual) if annual else None,
        )

    return cached_projection(
        "board-earnings:v1",
        (source.key, symbol, now.date()),
        TypeAdapter(EarningsBoardRead),
        load,
        ttl=1800,
    )


class _Cohort(BaseModel):
    member_count: int
    eligible_members: int
    verified_sessions: int
    momentum: dict[str, PeerRankRead]
    reversal: dict[str, PeerRankRead]


def _industry_cohort(source: _Source, code: str, name: str, days: tuple[date, ...]) -> _Cohort:
    day = days[-1]
    history = shenwan_history(source, day, {code: name}, from_date=days[0])
    sessions = read_cached_equity_sessions(source, days)
    return _cohort(
        days,
        history,
        {point: session.returns for point, session in sessions.items()},
        lambda: _index_returns(source, "000300.SH", days[0], day),
        lambda: _index_returns(source, code, days[0], day),
    )


def _index_returns(source: _Source, code: str, start: date, end: date) -> dict[date, float]:
    series = _market_series(code, "index", start, end, source)
    return daily_bar_returns(observation_bars(series.rows)) if series.status == "ok" else {}


def _cohort(
    days: tuple[date, ...],
    history: Sequence[IndustryMembership],
    equity: Mapping[date, Mapping[str, float]],
    market_returns: Callable[[], Mapping[date, float]],
    sector_returns: Callable[[], Mapping[date, float]],
) -> _Cohort:
    day = days[-1]
    active = {symbol for symbol in industry_assignments(day, history) if is_sh_sz_a_stock(symbol)}
    eligible = {
        row.symbol
        for row in history
        if row.symbol in active
        and row.effective_from <= days[0]
        and (row.effective_to is None or day < row.effective_to)
    }
    verified = sum(observed in equity for observed in days)
    if verified < REQUIRED_SESSIONS or len(eligible) < MIN_RANK_SAMPLE:
        return _Cohort(
            member_count=len(active),
            eligible_members=len(eligible),
            verified_sessions=verified,
            momentum={},
            reversal={},
        )

    momentum, reversal = rank_residual_cohort(
        days,
        eligible,
        equity,
        market_returns(),
        sector_returns(),
    )
    return _Cohort(
        member_count=len(active),
        eligible_members=len(eligible),
        verified_sessions=verified,
        momentum={key: PeerRankRead.model_validate(rank) for key, rank in momentum.items()},
        reversal={key: PeerRankRead.model_validate(rank) for key, rank in reversal.items()},
    )


def read_peer_board(symbol: str, observed: date | None) -> PeerBoardRead:
    source = _enabled_source()
    if not source:
        return PeerBoardRead(status="unconfigured")
    end = observed or market_data_cutoff()
    calendar, status = _read(lambda: _activity_dates(source, end))
    if not calendar:
        return PeerBoardRead(status="partial" if status == "ok" else status, trade_date=end)
    days = tuple(day for day in calendar if day <= end)[-REQUIRED_SESSIONS:]
    if len(days) < REQUIRED_SESSIONS or (observed and days[-1] != observed):
        return PeerBoardRead(status="partial", trade_date=end)
    day = days[-1]
    history, status = _read(
        lambda: cached_projection(
            "board-security-industry:v1",
            (source.key, symbol, day),
            TypeAdapter(tuple[IndustryMembership, ...]),
            lambda: shenwan_security_history(source.provider(), symbol),
            ttl=21_600,
        )
    )
    code = industry_assignments(day, history or ()).get(symbol)
    if not code:
        return PeerBoardRead(status="empty" if status == "ok" else status, trade_date=day)
    names, _ = _read(lambda: shenwan_catalog(source))
    name = (names or {}).get(code, code)
    cohort, status = _read(
        lambda: cached_projection(
            "board-peer-residual:v2:sh-sz",
            (source.key, code, days),
            TypeAdapter(_Cohort),
            lambda: _industry_cohort(source, code, name, days),
            ttl=180,
        )
    )
    return _peer_result(symbol, day, code, name, cohort, status)


def _peer_result(
    symbol: str, day: date, code: str, name: str, cohort: _Cohort | None, status: ObservationStatus
) -> PeerBoardRead:
    if cohort is None:
        return PeerBoardRead(
            status=status, trade_date=day, industry_symbol=code, industry_name=name
        )
    momentum = cohort.momentum.get(symbol)
    reversal = cohort.reversal.get(symbol)
    momentum = momentum if momentum and momentum.sample_size >= MIN_RANK_SAMPLE else None
    reversal = reversal if reversal and reversal.sample_size >= MIN_RANK_SAMPLE else None
    return PeerBoardRead(
        status="ok" if momentum and reversal else "partial",
        trade_date=day,
        industry_symbol=code,
        industry_name=name,
        member_count=cohort.member_count,
        eligible_members=cohort.eligible_members,
        verified_sessions=cohort.verified_sessions,
        momentum=momentum,
        reversal=reversal,
    )


def read_peer_observation_history(
    source: _Source, symbol: str, start: date, end: date
) -> tuple[list[PeerBoardRead], ObservationStatus]:
    calendar, status = _read(lambda: _activity_dates(source, end))
    days = tuple(day for day in calendar or () if day <= end)
    selected = {i: day for i, day in enumerate(days) if day >= start}
    if not selected:
        return [], status
    warmup = days[max(0, min(selected) - REQUIRED_SESSIONS + 1)]
    usable = tuple(day for day in days if day >= warmup)
    sessions, session_status = _read(lambda: read_cached_equity_sessions(source, usable))
    equity = {day: session.returns for day, session in (sessions or {}).items()}
    security_history, membership_status = _read(
        lambda: shenwan_security_history(source.provider(), symbol)
    )
    if security_history is None:
        return [], membership_status
    assignments = {
        day: industry_assignments(day, security_history).get(symbol) for day in selected.values()
    }
    names, _ = _read(lambda: shenwan_catalog(source))
    membership = {}
    for industry in sorted({code for code in assignments.values() if code}):
        name = (names or {}).get(industry, industry)
        members, state = _read(
            partial(shenwan_history, source, end, {industry: name}, from_date=warmup)
        )
        membership[industry] = (name, members, state)
    indexes: dict[str, dict[date, float]] = {}

    def returns(code: str) -> dict[date, float]:
        if code not in indexes:
            indexes[code] = _index_returns(source, code, warmup, end)
        return indexes[code]

    rows = []
    for i, day in selected.items():
        code = assignments[day]
        if code is None:
            rows.append(PeerBoardRead(status="empty", trade_date=day))
            continue
        name, members, state = membership[code]
        window = days[max(0, i - REQUIRED_SESSIONS + 1) : i + 1]
        cohort = (
            _cohort(
                window,
                members,
                equity,
                lambda: returns("000300.SH"),
                partial(returns, code),
            )
            if members is not None
            else None
        )
        rows.append(_peer_result(symbol, day, code, name, cohort, state))
    status = "partial" if any(row.status != "ok" for row in rows) else "ok"
    return rows, session_status if session_status != "ok" else status


def read_event_board(symbol: str) -> EventBoardRead:
    source = _enabled_source()
    if not source:
        return EventBoardRead(announcement_status="unconfigured", theme_status="unconfigured")
    now = now_china()

    def announcements() -> tuple[list[CompanyAnnouncementRead], ObservationStatus]:
        rows, status = _read(lambda: recent_company_announcements(source.provider(), symbol, now))
        return [
            CompanyAnnouncementRead.model_validate(row) for row in (rows or ())[:12]
        ], "empty" if not rows and status == "ok" else status

    items, status = cached_projection(
        "board-announcements:v1",
        (source.key, symbol, now.date()),
        TypeAdapter(tuple[list[CompanyAnnouncementRead], ObservationStatus]),
        announcements,
        ttl=600,
    )
    snapshot, _ = read_market_structure()
    result = EventBoardRead(
        announcement_status=status,
        announcements=items,
        theme_status="partial",
        theme_date=snapshot.trade_date,
    )
    day = snapshot.trade_date
    if not day or not snapshot.themes.rows:
        return result
    directory = read_stock_theme_directory(source)
    if directory.as_of != day:
        observations = read_theme_observations(
            source, day, tuple(row.symbol for row in snapshot.themes.rows)
        )
        directory = build_stock_theme_directory(day, snapshot.themes, observations)
    membership = stock_theme_memberships(directory, symbol)
    rows = {row.symbol: row for row in snapshot.themes.rows}
    result.scanned_themes = sum(
        row.symbol in directory.themes
        and directory.themes[row.symbol].membership_date == row.membership_date
        for row in snapshot.themes.rows
    )
    result.configured_themes = len(rows)
    result.themes = [
        ThemeExpansionRead(theme=row, member_count=item.member_count)
        for item in membership.items
        if (row := rows.get(item.symbol)) is not None
        and row.membership_date == item.membership_date
    ]
    if membership.status == "ok" and result.scanned_themes == result.configured_themes:
        result.theme_status = "ok" if result.themes else "empty"
    return result
