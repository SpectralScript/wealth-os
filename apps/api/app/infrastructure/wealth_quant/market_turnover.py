"""将受管成交量额投影为图表均线。"""

from collections.abc import Sequence
from datetime import date
from typing import Protocol

from wealth_quant.features.chart_bars import ChartBar
from wealth_quant.features.chart_volume_context import (
    CLASSIFICATION_RULE,
    POSITION_RULE,
    TREND_RULE,
    VOLUME_COMBINATIONS,
    VOLUME_SETUPS,
    annotate_volume_context,
)
from wealth_quant.features.chart_volume_price import (
    VolumePriceBar,
    VolumePricePoint,
    rolling_volume_price,
)

from app.schemas.market_turnover import ChartTurnoverAveragesRead
from app.schemas.market_volume_price import (
    VolumeCombinationRuleRead,
    VolumeContextRead,
    VolumePriceContextRulesRead,
    VolumePricePointRead,
    VolumeSetupRuleRead,
)

VOLUME_PRICE_CONTEXT_RULES = VolumePriceContextRulesRead(
    classification=CLASSIFICATION_RULE,
    position=POSITION_RULE,
    trend=TREND_RULE,
    combinations=tuple(
        VolumeCombinationRuleRead.model_validate(rule) for rule in VOLUME_COMBINATIONS
    ),
    setups=tuple(VolumeSetupRuleRead.model_validate(rule) for rule in VOLUME_SETUPS),
)


class _TurnoverObservation(Protocol):
    @property
    def volume(self) -> float | None: ...

    @property
    def amount(self) -> float | None: ...


class _VolumePriceObservation(_TurnoverObservation, Protocol):
    @property
    def open(self) -> float | None: ...

    @property
    def high(self) -> float | None: ...

    @property
    def low(self) -> float | None: ...

    @property
    def close(self) -> float | None: ...


def volume_price_bar(bar: _VolumePriceObservation) -> VolumePriceBar:
    return VolumePriceBar(bar.open, bar.high, bar.low, bar.close, bar.volume, bar.amount)


def project_volume_price(
    bars: Sequence[ChartBar], complete_through: date | None,
) -> list[VolumePricePointRead]:
    observations = [volume_price_bar(bar) for bar in bars]
    points = rolling_volume_price(
        observations,
        [complete_through is not None and bar.trade_date > complete_through for bar in bars],
    )
    return project_volume_price_analysis(observations, points)


def project_volume_price_analysis(
    bars: Sequence[VolumePriceBar | None], points: Sequence[VolumePricePoint],
) -> list[VolumePricePointRead]:
    return [
        VolumePricePointRead.model_validate(point).model_copy(
            update={"analysis": VolumeContextRead.model_validate(context) if context else None},
        )
        for point, context in zip(points, annotate_volume_context(bars, points), strict=True)
    ]


def project_turnover_averages(
    bars: Sequence[_TurnoverObservation | None],
) -> list[ChartTurnoverAveragesRead]:
    from wealth_quant.features.chart_indicators import turnover_chart_averages

    return [
        ChartTurnoverAveragesRead.model_validate(point)
        for point in turnover_chart_averages(
            [bar.volume if bar is not None else None for bar in bars],
            [bar.amount if bar is not None else None for bar in bars],
        )
    ]
