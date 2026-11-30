"""从市场原生快照读取交易研究需要的同一时点事实。"""

from typing import Literal

from app.domain.research_opportunities import DailyMarket, DailyMarketLeader, DailyMarketSnapshot
from app.domain.strategy_routing import RoutingMarketFacts, market_blocker
from app.schemas.market_environment import MarketEnvironmentRead


def routing_market_facts(snapshot: MarketEnvironmentRead) -> RoutingMarketFacts:
    state = snapshot.state
    transition = state.transition if state else None
    regime = snapshot.regime_v5
    risk = regime.dimensions.risk if regime and regime.dimensions else state.risk if state else None
    veto = risk == "veto"
    labels = regime.labels if regime else ()
    return RoutingMarketFacts(
        status=snapshot.status,
        market="M6" if veto else (regime.market if regime else None),
        trade_date=snapshot.trade_date,
        engine_version=regime.version if regime else None,
        risk=risk,
        confirmed=regime is not None and regime.transition in {"stable", "confirmed", "hysteresis"},
        risk_review=(state is not None and state.range_state == "M3c")
        or (transition is not None and transition.risk_override),
        labels=("M6", *(label for label in labels if label != "M6")) if veto else labels,
    )


def research_market(snapshot: MarketEnvironmentRead) -> DailyMarketSnapshot:
    facts = routing_market_facts(snapshot)
    regime = snapshot.regime_v5
    breadth = regime.measurements.breadth.get(20) if regime else None
    rotation = regime.rotation if regime else None
    leaders = (
        [
            DailyMarketLeader(
                symbol=row.symbol, name=row.name, relative_log_return20=row.relative_log_return20
            )
            for row in regime.sectors
            if row.relative_log_return20 is not None
        ]
        if regime
        else []
    )
    quadrant = rotation.quadrant if rotation else None
    dispersion_band: Literal["high", "low"] | None = None
    if regime and regime.dimensions:
        if regime.dimensions.dispersion != "unknown":
            dispersion_band = regime.dimensions.dispersion
    elif quadrant:
        dispersion_band = "high" if quadrant.startswith("wide_") else "low"
    summary = DailyMarket(
        status=facts.status,
        trade_date=facts.trade_date,
        environment=facts.market,
        engine_version=facts.engine_version,
        risk=facts.risk,
        blocker=market_blocker(facts),
        breadth20=breadth.ratio if breadth else None,
        breadth_sample=breadth.eligible if breadth else None,
        retention=rotation.top_k_retention if rotation else None,
        dispersion=rotation.dispersion20 if rotation else None,
        dispersion_band=dispersion_band,
        leaders=tuple(
            sorted(leaders, key=lambda row: (-row.relative_log_return20, row.symbol))[:5]
        ),
    )
    return DailyMarketSnapshot(summary=summary, routing=facts)
