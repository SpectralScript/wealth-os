"""从同一套宽基收盘监测读取事件和可追溯的归并依据。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date

from pydantic import TypeAdapter
from wealth_quant.strategy.market_recovery.market_events import (
    BroadRecoveryLeg,
    MarketEventPolicy,
    MarketEventSeries,
    market_event_close_comparison,
    merge_market_recovery_events,
)

from app.domain.market_recovery import RecoveryEpisodeRead
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.recovery_monitor import (
    BROAD_NAMES,
    MONITOR_VISIBLE_SESSIONS,
    read_recovery_monitor_for_source,
)
from app.schemas.recovery_market_events import (
    MarketEventIndexRead,
    MarketEventLinkRead,
    MarketEventMemberRead,
    MarketEventPriceRead,
    MarketEventRulesRead,
    MarketRecoveryEventRead,
    MarketRecoveryEventsRead,
)
from app.schemas.recovery_monitor import RecoveryMonitorRead

_POLICY = MarketEventPolicy()
_SCHEMA = TypeAdapter(MarketRecoveryEventsRead)


def project_market_recovery_events(
    monitors: tuple[RecoveryMonitorRead, ...],
) -> MarketRecoveryEventsRead:
    prices = {
        row.symbol: next(
            (point.day for point in reversed(row.result.observations) if point.close is not None),
            None,
        )
        for row in monitors
        if row.result
    }
    indexes = tuple(
        MarketEventIndexRead(
            symbol=row.symbol,
            name=row.name,
            status=row.status,
            observed_on=prices.get(row.symbol),
            price_available=prices.get(row.symbol) is not None,
        )
        for row in monitors
    )
    observations = {
        row.symbol: {point.day: point for point in row.result.observations}
        for row in monitors
        if row.result
    }
    policy = MarketEventRulesRead.model_validate(asdict(_POLICY))
    calendar = sorted({day for index in observations.values() for day in index})
    if not calendar:
        return MarketRecoveryEventsRead(
            status="unconfigured"
            if monitors and all(row.status == "unconfigured" for row in monitors)
            else "unavailable",
            policy=policy,
            indexes=indexes,
        )
    as_of, start = calendar[-1], calendar[-MONITOR_VISIBLE_SESSIONS:][0]
    names = {row.symbol: row.name for row in indexes}
    series = {
        symbol: MarketEventSeries(
            symbol,
            {day: point.close for day, point in points.items()},
            {day: point.index_return for day, point in points.items()},
        )
        for symbol, points in observations.items()
    }
    legs = []
    episodes: dict[tuple[str, date], RecoveryEpisodeRead] = {}
    for row in monitors:
        if row.result is None:
            continue
        for episode in row.result.episodes:
            if not episode.timeline or episode.origin not in observations[row.symbol]:
                continue
            phase = episode.timeline[-1]
            ended_on = phase.day if phase.phase in {"FAIL", "END"} else None
            legs.append(
                BroadRecoveryLeg(
                    row.symbol, episode.origin, ended_on, episode.confirmation_on, phase.phase
                )
            )
            episodes[row.symbol, episode.origin] = episode

    events = []
    for item in merge_market_recovery_events(calendar, legs, series, _POLICY):
        if item.ended_on is not None and item.ended_on < start:
            continue
        paths = market_event_close_comparison(item, calendar, series)
        members = []
        for leg in item.members:
            episode = episodes[leg.symbol, leg.origin]
            by_day = observations[leg.symbol]
            members.append(
                MarketEventMemberRead(
                    symbol=leg.symbol,
                    name=names[leg.symbol],
                    origin=leg.origin,
                    ended_on=leg.ended_on,
                    confirmation_on=leg.confirmation_on,
                    phase=episode.timeline[-1],
                    basis=by_day.get(leg.ended_on or max(by_day)),
                    timeline=episode.timeline,
                    phase_measurements=tuple(
                        by_day[day]
                        for day in dict.fromkeys(point.day for point in episode.timeline)
                        if day in by_day
                    ),
                    prices=tuple(
                        MarketEventPriceRead(day=day, rebased_close=value)
                        for day, value in paths.get(leg.symbol, ())
                    ),
                )
            )
        events.append(
            MarketRecoveryEventRead(
                event_id=item.event_id,
                origin=item.origin,
                ended_on=item.ended_on,
                confirmation_on=item.confirmation_on,
                phase=item.phase,
                members=tuple(members),
                links=tuple(
                    MarketEventLinkRead.model_validate(asdict(link)) for link in item.links
                ),
                pending_correlation=item.pending_correlation,
            )
        )
    return MarketRecoveryEventsRead(
        status="ok"
        if all(
            row.status == "ok" and row.observed_on == as_of and row.price_available
            for row in indexes
        )
        else "partial",
        start=start,
        as_of=as_of,
        policy=policy,
        indexes=indexes,
        events=tuple(reversed(events)),
        active_events=sum(event.ended_on is None for event in events),
        confirmed_events=sum(event.confirmation_on is not None for event in events),
        multi_index_events=sum(len(event.members) > 1 for event in events),
    )


def read_market_recovery_events() -> MarketRecoveryEventsRead:
    source = enabled_tushare_source()
    if source is None:
        return MarketRecoveryEventsRead(
            status="unconfigured",
            policy=MarketEventRulesRead.model_validate(asdict(_POLICY)),
            indexes=tuple(
                MarketEventIndexRead(
                    symbol=symbol,
                    name=name,
                    status="unconfigured",
                    observed_on=None,
                    price_available=False,
                )
                for symbol, name in BROAD_NAMES.items()
            ),
        )

    end = market_data_cutoff()

    def load() -> MarketRecoveryEventsRead:
        with ThreadPoolExecutor(max_workers=2) as pool:
            monitors = tuple(
                pool.map(
                    lambda symbol: read_recovery_monitor_for_source(source, symbol, end),
                    BROAD_NAMES,
                )
            )
        return project_market_recovery_events(monitors)

    return cached_projection(
        "d1-market-recovery-events:v4", (source.key, end), _SCHEMA, load, ttl=180
    )
