"""将行情图查询参数转换为 WealthQuant 指标配置。"""

from typing import Annotated

from fastapi import HTTPException, Query

from app.infrastructure.wealth_quant.market_chart import market_chart_settings
from app.schemas.market_trend import MarketTrendParameters


def get_market_trend_settings(
    trend_ma: Annotated[
        str | None, Query(max_length=23, pattern=r"^\d{1,3}(,\d{1,3}){2,5}$")
    ] = None,
    trend_slopes: Annotated[str, Query(pattern=r"^\d{1,3}(,\d{1,3}){2}$")] = "5,20,60",
    trend_acc: Annotated[str, Query(pattern=r"^\d{1,3},\d{1,3}$")] = "5,20",
    trend_ma_tolerance: Annotated[float, Query(ge=0, le=0.2)] = 0.005,
    trend_zero_tolerance: Annotated[float, Query(ge=0, le=0.05)] = 0.0002,
) -> MarketTrendParameters | None:
    if trend_ma is None:
        return None
    ma = tuple(map(int, trend_ma.split(",")))
    short, medium, long = map(int, trend_slopes.split(","))
    fast, slow = map(int, trend_acc.split(","))
    try:
        parameters = MarketTrendParameters(
            ma, (short, medium, long), (fast, slow), trend_ma_tolerance, trend_zero_tolerance
        )
        market_chart_settings(parameters)
        return parameters
    except ValueError as error:
        raise HTTPException(422, detail=str(error)) from error
    except ImportError as error:
        raise HTTPException(503, detail="当前量化运行时暂不支持图表趋势指标。") from error
