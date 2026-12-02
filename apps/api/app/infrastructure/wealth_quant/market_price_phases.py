"""把同一价格口径的日线、量比和蜡烛形态装配给四阶段识别。"""

from collections.abc import Sequence
from datetime import date

from wealth_quant.features.chart_bars import ChartBar
from wealth_quant.features.chart_price_phases import (
    PRICE_PHASE_RULES,
    PhaseVolume,
    identify_price_phases,
)

from app.schemas.market_candle_patterns import CandlePatternTagRead
from app.schemas.market_price_phases import PricePhasePointRead, PricePhaseRuleRead
from app.schemas.market_volume_price import VolumePricePointRead

PRICE_PHASE_CATALOG = tuple(PricePhaseRuleRead.model_validate(rule) for rule in PRICE_PHASE_RULES)


def project_price_phases(
    bars: Sequence[ChartBar],
    volume: Sequence[VolumePricePointRead],
    patterns: Sequence[tuple[CandlePatternTagRead, ...]],
    *,
    complete_through: date | None,
    adjusted_basis: bool,
) -> list[PricePhasePointRead]:
    return [
        PricePhasePointRead.model_validate(point)
        for point in identify_price_phases(
            bars,
            [PhaseVolume(point.relative_volume, point.volume_percentile) for point in volume],
            [frozenset(mark.code for mark in marks) for marks in patterns],
            complete_through=complete_through,
            adjusted_basis=adjusted_basis,
        )
    ]
