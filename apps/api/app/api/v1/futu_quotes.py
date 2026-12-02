"""通过标准数据准入读取富途行情。"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from wealth_quant.features.chart_intraday_activity import (
    MINUTE_VOLUME_PRICE_DUAL_BASIS,
    MINUTE_VOLUME_PRICE_LOCAL_BASIS,
)
from wealth_quant.features.chart_intraday_volume_price import (
    MINUTE_SIGNAL_RULES,
    MINUTE_VOLUME_PRICE_BASIS,
    MINUTE_VOLUME_PRICE_CLASSIFICATION,
    MINUTE_VOLUME_PRICE_CONFIRMATION,
    MINUTE_VOLUME_PRICE_MICROSTRUCTURE,
    MINUTE_VOLUME_PRICE_RETEST,
    MINUTE_VOLUME_PRICE_VWAP,
)
from wealth_quant.providers.futu_openapi import (
    MAX_SNAPSHOT_SYMBOLS,
    FutuAdjustment,
    FutuInstrumentKind,
    FutuOpenAPIError,
    normalize_futu_symbol,
)

from app.api.dependencies.data_platform import require_market_viewer
from app.api.dependencies.market_stock_scope import (
    require_supported_market_index,
    require_supported_market_stock,
)
from app.api.dependencies.market_trend import get_market_trend_settings
from app.domain.financial_objects import is_beijing_stock
from app.infrastructure.futu_market_depth import market_depth
from app.infrastructure.futu_minutes import minute_availability, minute_bars, minute_volume_baseline
from app.infrastructure.managed_data import DataReadAdmission, DataSourceNotAdmittedError
from app.infrastructure.managed_futu import admitted_futu_provider
from app.infrastructure.wealth_quant.market_turnover import project_turnover_averages
from app.schemas.futu_market_depth import FutuMarketDepthRead
from app.schemas.futu_quotes import (
    FutuDailyBarRead,
    FutuDailyBarsRead,
    FutuMinuteAvailability,
    FutuMinuteBarsRead,
    FutuMinuteVolumeBaselineRead,
    FutuObservationMeta,
    FutuSnapshotRead,
    FutuSnapshotsRead,
)
from app.schemas.market_intraday_volume_price import (
    MinuteVolumePriceRuleRead,
    MinuteVolumePriceRulesRead,
)
from app.schemas.market_trend import MarketTrendParameters

router = APIRouter(prefix="/futu", dependencies=[Depends(require_market_viewer)])
_STATUS = {"input": 422, "auth": 503, "permission": 403, "limited": 429}


@contextmanager
def _admitted_errors() -> Iterator[None]:
    try:
        yield
    except DataSourceNotAdmittedError as exc:
        raise HTTPException(503, str(exc)) from None
    except FutuOpenAPIError as exc:
        raise HTTPException(_STATUS.get(exc.kind, 502), str(exc)) from None


def _observation(admission: DataReadAdmission) -> FutuObservationMeta:
    return FutuObservationMeta(**asdict(admission), received_at=datetime.now(UTC))


def _require_quote_scope(symbol: str, kind: FutuInstrumentKind | None) -> None:
    require_supported_market_index(symbol)
    require_supported_market_stock(kind or ("stock" if is_beijing_stock(symbol) else None), symbol)


@router.get("/market-depth/{symbol}", summary="读取富途买卖盘和最近逐笔成交")
def read_futu_market_depth(
    symbol: Annotated[str, Path(max_length=32)],
    kind: FutuInstrumentKind | None = None,
) -> FutuMarketDepthRead:
    _require_quote_scope(symbol, kind)
    with _admitted_errors():
        return market_depth(symbol, kind)


@router.get("/minute-availability/{symbol}", summary="读取富途分钟行情可用性和市场交易状态")
def read_futu_minute_availability(
    symbol: Annotated[str, Path(max_length=32)],
    kind: FutuInstrumentKind | None = None,
) -> FutuMinuteAvailability:
    _require_quote_scope(symbol, kind)
    with _admitted_errors():
        return minute_availability(symbol, kind)


@router.get("/minute-bars/{symbol}", summary="读取富途分钟行情与前一交易日游标")
def read_futu_minute_bars(
    symbol: Annotated[str, Path(max_length=32)],
    trend: Annotated[MarketTrendParameters | None, Depends(get_market_trend_settings)],
    kind: FutuInstrumentKind | None = None,
    before: date | None = None,
    live: bool = False,
    adjustment: FutuAdjustment = "raw",
) -> FutuMinuteBarsRead:
    _require_quote_scope(symbol, kind)
    with _admitted_errors():
        return minute_bars(
            symbol, kind, before, live=live and before is None, adjustment=adjustment, trend=trend,
        )


@router.get(
    "/minute-volume-baseline/{symbol}", summary="读取分钟量价结构、同刻累计量对比及历史分位",
)
def read_futu_minute_volume_baseline(
    symbol: Annotated[str, Path(max_length=32)],
    day: date,
    kind: FutuInstrumentKind | None = None,
) -> FutuMinuteVolumeBaselineRead:
    _require_quote_scope(symbol, kind)
    with _admitted_errors():
        return minute_volume_baseline(symbol, kind, day)


@router.get("/minute-volume-price-rules", summary="读取分钟 K 线量价规则")
def read_futu_minute_volume_price_rules() -> MinuteVolumePriceRulesRead:
    return MinuteVolumePriceRulesRead(
        basis=MINUTE_VOLUME_PRICE_BASIS,
        classification=MINUTE_VOLUME_PRICE_CLASSIFICATION,
        confirmation=MINUTE_VOLUME_PRICE_CONFIRMATION,
        vwap=MINUTE_VOLUME_PRICE_VWAP,
        microstructure=MINUTE_VOLUME_PRICE_MICROSTRUCTURE,
        retest=MINUTE_VOLUME_PRICE_RETEST,
        local_basis=MINUTE_VOLUME_PRICE_LOCAL_BASIS,
        dual_basis=MINUTE_VOLUME_PRICE_DUAL_BASIS,
        signals=tuple(
            MinuteVolumePriceRuleRead.model_validate(rule) for rule in MINUTE_SIGNAL_RULES
        ),
    )


@router.get("/snapshots", summary="读取富途行情快照")
def read_futu_snapshots(
    symbol: Annotated[list[str], Query(min_length=1, max_length=MAX_SNAPSHOT_SYMBOLS)],
) -> FutuSnapshotsRead:
    for code in symbol:
        _require_quote_scope(code, None)
    with _admitted_errors():
        requested = tuple(dict.fromkeys(map(normalize_futu_symbol, symbol)))
        with admitted_futu_provider("futu_market_snapshots") as (provider, admission):
            rows = provider.snapshots(requested)
            observation = _observation(admission)
        received = {row.symbol for row in rows}
        return FutuSnapshotsRead(
            observation=observation,
            rows=[FutuSnapshotRead.model_validate(row) for row in rows],
            missing_symbols=[value for value in requested if value not in received],
        )


@router.get("/daily-bars/{symbol}", summary="读取富途历史日 K 线")
def read_futu_daily_bars(
    symbol: Annotated[str, Path(max_length=32)],
    start: date,
    end: date,
    adjustment: FutuAdjustment = "raw",
) -> FutuDailyBarsRead:
    _require_quote_scope(symbol, None)
    with _admitted_errors():
        normalized = normalize_futu_symbol(symbol)
        with admitted_futu_provider("futu_daily_bars") as (provider, admission):
            rows = provider.daily_bars(normalized, start, end, adjustment=adjustment)
            observation = _observation(admission)
        return FutuDailyBarsRead(
            observation=observation,
            symbol=normalized,
            adjustment=adjustment,
            rows=[
                FutuDailyBarRead.model_validate(row).model_copy(update={"turnover_averages": means})
                for row, means in zip(rows, project_turnover_averages(rows), strict=True)
            ],
        )
