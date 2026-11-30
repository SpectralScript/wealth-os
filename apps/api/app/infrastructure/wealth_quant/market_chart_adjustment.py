"""按现行数据源与标准复权因子装配展示行情，保留固定研究的版本读取边界。"""

from collections.abc import Callable
from datetime import date
from typing import Literal

from pydantic import TypeAdapter

from app.application.standard_data_catalog import (
    STANDARD_DATA_ITEMS_BY_CODE,
    STANDARD_DATA_SOURCE_REFERENCES_BY_API,
)
from app.core.time import now_china
from app.infrastructure.managed_tushare import ManagedTushareSource
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.schemas.market_monitor import (
    MarketAdjustmentStatus,
    MarketKind,
    MarketMonitorBar,
    MarketMonitorSeries,
    MarketPriceAdjustment,
)

FactorKind = Literal["stock", "fund"]
_FACTOR_BINDINGS = {
    "stock": ("cn_a_adjustment_factors", "adj_factor"),
    "fund": ("cn_fund_adjustment_factors", "fund_adj"),
}
_FACTORS = TypeAdapter(dict[date, float])


def _factor_range(
    source: ManagedTushareSource, kind: FactorKind, symbol: str, start: date, end: date
) -> dict[date, float]:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.market_monitor import market_adjustment_factors

    code, endpoint = _FACTOR_BINDINGS[kind]
    bindings = STANDARD_DATA_SOURCE_REFERENCES_BY_API.get(("tushare", endpoint), ())
    if not any(binding.item_code == code for binding in bindings):
        raise ValueError("复权因子缺少标准数据绑定。")
    today = now_china().date()
    converter = STANDARD_DATA_ITEMS_BY_CODE[code].converter_ref

    def load_year(first: date, last: date) -> dict[date, float]:
        return cached_projection(
            "market-adjustment-factors:v1",
            (source.key, code, converter, symbol, first, last),
            _FACTORS,
            lambda: market_adjustment_factors(source.provider(), kind, symbol, first, last),
            ttl=300 if last == today else 86_400,
        )

    result: dict[date, float] = {}
    for year in range(end.year, start.year - 1, -1):
        try:
            result.update(load_year(date(year, 1, 1), min(today, date(year, 12, 31))))
        except (TushareProviderError, ValueError):
            if not result:
                raise
            break
    return {day: value for day, value in result.items() if start <= day <= end}


def project_adjusted_market_series(
    series: MarketMonitorSeries,
    source: ManagedTushareSource | None,
    adjustment: MarketPriceAdjustment,
    anchor: date | None,
    *,
    listing_date: Callable[[str, MarketKind], date | None],
    visible_start: date,
) -> MarketMonitorSeries:
    from wealth_quant.features.chart_bars import ChartBar
    from wealth_quant.features.temporal.price_adjustment import adjust_market_bars
    from wealth_quant.providers.tushare import TushareErrorKind, TushareProviderError

    if adjustment == "raw" or series.kind == "index":
        return series
    tagged = series.model_copy(update={"adjustment": adjustment, "adjustment_anchor": anchor})
    if not series.rows or source is None:
        return tagged
    kind, symbol = series.kind, series.symbol
    first, last = series.rows[0].trade_date, series.rows[-1].trade_date

    def unavailable(reason: MarketAdjustmentStatus) -> MarketMonitorSeries:
        return tagged.model_copy(
            update={"rows": [], "status": "unavailable", "adjustment_status": reason}
        )

    try:
        if adjustment == "backward_adjusted":
            listed = listing_date(symbol, kind)
            if listed is None or listed > last:
                return unavailable("missing")
            anchor = listed
        if anchor is None:
            anchor = last
        factors = _factor_range(source, kind, symbol, first, last)
        if not first <= anchor <= last:
            factors.update(_factor_range(source, kind, symbol, anchor, anchor))
        adjusted = adjust_market_bars(
            [ChartBar(**row.model_dump(exclude={"trend"})) for row in series.rows], factors, anchor
        )
    except TushareProviderError as error:
        return unavailable(
            "permission" if error.kind == TushareErrorKind.PERMISSION else "unavailable"
        )
    except (TypeError, ValueError, KeyError):
        return unavailable("unavailable")

    if not adjusted:
        return unavailable("missing")
    first_adjusted = adjusted[0].trade_date
    affects_display = any(visible_start <= row.trade_date < first_adjusted for row in series.rows)
    return tagged.model_copy(
        update={
            "rows": [MarketMonitorBar.model_validate(bar) for bar in adjusted],
            "adjustment_anchor": anchor,
            "adjustment_basis": factors[anchor],
            "adjustment_status": "partial" if affects_display else "ok",
        }
    )
