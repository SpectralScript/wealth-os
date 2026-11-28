from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.dependencies.data_platform import require_market_viewer as _market_viewer
from app.api.dependencies.market_trend import get_market_trend_settings
from app.application.source_control_contracts import CatalogPrincipal
from app.infrastructure.wealth_quant.global_macro import read_global_macro
from app.infrastructure.wealth_quant.market_activity import (
    read_market_activity,
    refresh_market_activity,
)
from app.infrastructure.wealth_quant.market_breadth import (
    read_market_breadth,
    read_market_breadth_history,
    refresh_market_breadth,
)
from app.infrastructure.wealth_quant.market_chart import (
    ChartBarPeriod,
    project_market_trends,
    project_price_analytics,
)
from app.infrastructure.wealth_quant.market_direction import (
    read_market_direction,
    refresh_market_direction,
    warm_equal_weight_rows,
)
from app.infrastructure.wealth_quant.market_environment import (
    read_market_environment,
    read_market_environment_examples,
    read_market_environment_simulation,
    refresh_market_environment,
)
from app.infrastructure.wealth_quant.market_equity_snapshot import read_equity_snapshot
from app.infrastructure.wealth_quant.market_instrument_search import (
    search_market_instruments,
    search_market_stocks,
)
from app.infrastructure.wealth_quant.market_intraday import (
    read_market_intraday,
    refresh_market_intraday,
)
from app.infrastructure.wealth_quant.market_monitor import (
    market_equal_weight,
    market_equal_weight_constituents,
    market_history_page,
    market_instrument_detail,
    market_overview,
    market_series,
)
from app.infrastructure.wealth_quant.market_risk import read_market_risk, refresh_market_risk
from app.infrastructure.wealth_quant.market_sentiment import (
    read_market_sentiment,
    refresh_market_sentiment,
)
from app.infrastructure.wealth_quant.market_stock_board import read_market_stock_board
from app.infrastructure.wealth_quant.market_structure import (
    read_market_structure,
    refresh_market_structure,
)
from app.infrastructure.wealth_quant.market_validation import (
    market_validation_input_schema,
    run_market_validation,
)
from app.schemas.global_macro import GlobalMacroRead, GlobalMacroSection
from app.schemas.instrument_market_details import InstrumentMarketDetailRead, MarketDetailSection
from app.schemas.market_activity import MarketActivityRead
from app.schemas.market_breadth import (
    BreadthBenchmarkSymbol,
    MarketBreadthHistoryRead,
    MarketBreadthRead,
)
from app.schemas.market_direction import MarketDirectionRead
from app.schemas.market_environment import MarketCode, MarketEnvironmentRead
from app.schemas.market_environment_examples import MarketEnvironmentExampleRead
from app.schemas.market_equity_snapshot import MarketEquitySnapshotRead, MarketEquitySnapshotRequest
from app.schemas.market_instrument_search import InstrumentSearchScope, MarketInstrumentSearchRead
from app.schemas.market_intraday import MarketIntradayRead
from app.schemas.market_monitor import (
    MarketEqualWeightRead,
    MarketHistoryPageRead,
    MarketMonitorRead,
    MarketMonitorSeries,
)
from app.schemas.market_opportunity import MarketOpportunitiesRead
from app.schemas.market_regime_v5 import LocalRegimeRead
from app.schemas.market_risk import MarketRiskRead
from app.schemas.market_sentiment import MarketSentimentRead
from app.schemas.market_stock_board import MarketStockBoardRead, StockBoardSection
from app.schemas.market_stock_group import StockSearchRead
from app.schemas.market_structure import MarketStructureRead
from app.schemas.market_trend import MarketTrendParameters
from app.schemas.market_validation import MarketValidationRead, MarketValidationRequest

router = APIRouter(prefix="/market-monitor", tags=["markets"])
MarketSymbol = Annotated[str, Path(pattern=r"^[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|WI|SI)$")]


def _market_researcher(
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> None:
    if not principal.roles & {"researcher", "admin"}:
        raise HTTPException(status_code=403, detail="当前账号没有运行市场验证的权限。")


@router.get(
    "/global-macro/{section}",
    response_model=GlobalMacroRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看全球股债汇商品与宏观行情",
)
def get_global_macro(section: GlobalMacroSection) -> GlobalMacroRead:
    return read_global_macro(section)


@router.get(
    "/environment/validation/schema",
    dependencies=[Depends(_market_researcher)],
    summary="查看市场环境验证的固定数据格式",
)
def get_market_validation_schema() -> dict[str, object]:
    return market_validation_input_schema()


@router.post(
    "/environment/validation",
    response_model=MarketValidationRead,
    dependencies=[Depends(_market_researcher)],
    summary="运行市场环境滚动样本外对照实验",
)
def post_market_validation(payload: MarketValidationRequest) -> MarketValidationRead:
    try:
        return run_market_validation(payload)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None


@router.get(
    "",
    response_model=MarketMonitorRead,
    dependencies=[Depends(_market_viewer)],
    summary="市场环境指数行情",
)
def get_market_overview() -> MarketMonitorRead:
    return market_overview()


@router.get(
    "/environment",
    response_model=MarketEnvironmentRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看四层市场状态、环境分类与策略研究路由",
)
def get_market_environment(background_tasks: BackgroundTasks) -> MarketEnvironmentRead:
    snapshot, refresh = read_market_environment()
    if refresh:
        background_tasks.add_task(refresh_market_environment)
    return snapshot


@router.get(
    "/environment/local/{symbol}",
    dependencies=[Depends(_market_viewer)],
    summary="查看同一收盘日证券的局部市场状态",
)
def get_local_regime(
    symbol: Annotated[str, Path(pattern=r"^\d{6}\.(SH|SZ|BJ)$")],
) -> LocalRegimeRead:
    from app.infrastructure.wealth_quant.market_regime_v5 import read_local_regime

    snapshot, _ = read_market_environment()
    return read_local_regime(symbol, snapshot.trade_date if snapshot.regime_v5 else None)


@router.get(
    "/environment/simulation",
    response_model=MarketOpportunitiesRead,
    dependencies=[Depends(_market_viewer)],
    summary="用模拟场景比较策略机会与风险门控",
)
def get_market_environment_simulation(
    market: MarketCode = "M2",
    sentiment: Literal["ice", "repair", "ferment", "climax", "retreat"] = "ferment",
    risk: Literal["normal", "high", "extreme"] = "normal",
    event: Literal["preset", "missing", "weak", "neutral", "strong"] = "preset",
) -> MarketOpportunitiesRead:
    return read_market_environment_simulation(market, sentiment, risk, event)


@router.get(
    "/environment/examples",
    response_model=list[MarketEnvironmentExampleRead],
    dependencies=[Depends(_market_viewer)],
    summary="查看三个假设市场实例的证据、研究方向与策略路由",
)
def get_market_environment_examples() -> list[MarketEnvironmentExampleRead]:
    return read_market_environment_examples()


@router.get(
    "/environment/intraday",
    response_model=MarketIntradayRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看当天定点采集的临时市场观测",
)
def get_market_environment_intraday(background_tasks: BackgroundTasks) -> MarketIntradayRead:
    snapshot, capture = read_market_intraday()
    if capture:
        background_tasks.add_task(refresh_market_intraday)
    return snapshot


@router.get(
    "/activity",
    response_model=MarketActivityRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看市场成交活跃度、量价关系和行业成交结构",
)
def get_market_activity(background_tasks: BackgroundTasks) -> MarketActivityRead:
    snapshot, refresh = read_market_activity()
    if refresh:
        background_tasks.add_task(refresh_market_activity)
    return snapshot


@router.get(
    "/structure",
    response_model=MarketStructureRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看行业、主题与市场风格的板块结构",
)
def get_market_structure(background_tasks: BackgroundTasks) -> MarketStructureRead:
    snapshot, refresh = read_market_structure()
    if refresh:
        background_tasks.add_task(refresh_market_structure)
    return snapshot


@router.get(
    "/sentiment",
    response_model=MarketSentimentRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看涨跌停、接力收益与市场情绪",
)
def get_market_sentiment(background_tasks: BackgroundTasks) -> MarketSentimentRead:
    snapshot, refresh = read_market_sentiment()
    if refresh:
        background_tasks.add_task(refresh_market_sentiment)
    return snapshot


@router.get(
    "/stock-board",
    response_model=MarketStockBoardRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看个股涨跌停、龙虎榜、异动与成交额排行",
)
def get_market_stock_board(
    section: StockBoardSection = "quotes", trade_date: date | None = None
) -> MarketStockBoardRead:
    return read_market_stock_board(section, trade_date)


@router.get(
    "/stock-search",
    response_model=StockSearchRead,
    dependencies=[Depends(_market_viewer)],
    summary="按代码或简称搜索当前 A 股",
)
def get_market_stock_search(
    q: Annotated[str, Query(min_length=1, max_length=80)],
) -> StockSearchRead:
    return search_market_stocks(q)


@router.get(
    "/instruments/search",
    response_model=MarketInstrumentSearchRead,
    dependencies=[Depends(_market_viewer)],
    summary="搜索 A 股、指数和场内基金",
)
def get_market_instrument_search(
    q: Annotated[str, Query(min_length=1, max_length=64)], scope: InstrumentSearchScope = "all"
) -> MarketInstrumentSearchRead:
    return search_market_instruments(q, scope)


@router.get(
    "/risk",
    response_model=MarketRiskRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看指数波动与回撤、个股尾部风险和独立风险判断",
)
def get_market_risk(background_tasks: BackgroundTasks) -> MarketRiskRead:
    snapshot, refresh = read_market_risk()
    if refresh:
        background_tasks.add_task(refresh_market_risk)
    return snapshot


@router.get(
    "/breadth",
    response_model=MarketBreadthRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看全 A 股市场广度",
)
def get_market_breadth(background_tasks: BackgroundTasks) -> MarketBreadthRead:
    snapshot, refresh = read_market_breadth()
    if refresh:
        background_tasks.add_task(refresh_market_breadth)
    return snapshot


@router.get(
    "/breadth/history",
    response_model=MarketBreadthHistoryRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看市场广度历史走势与宽基对照",
)
def get_market_breadth_history(
    background_tasks: BackgroundTasks, symbol: BreadthBenchmarkSymbol = "000985.CSI"
) -> MarketBreadthHistoryRead:
    snapshot, refresh = read_market_breadth_history(symbol)
    if refresh:
        background_tasks.add_task(refresh_market_breadth)
    return snapshot


@router.get(
    "/direction",
    response_model=MarketDirectionRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看市场趋势方向和宽基与等权的同期表现",
)
def get_market_direction(background_tasks: BackgroundTasks) -> MarketDirectionRead:
    snapshot, refresh = read_market_direction()
    if refresh:
        background_tasks.add_task(refresh_market_direction)
    return snapshot


@router.get(
    "/equal-weight",
    response_model=MarketEqualWeightRead,
    dependencies=[Depends(_market_viewer)],
    summary="全市场等权指数",
)
def get_market_equal_weight(
    trend: Annotated[MarketTrendParameters | None, Depends(get_market_trend_settings)],
) -> MarketEqualWeightRead:
    result = market_equal_weight()
    if not trend or not result.rows:
        return result
    warmup = warm_equal_weight_rows(result)
    closes = [row.close for row in warmup] + [row.close for row in result.rows]
    trends = project_market_trends(closes, trend)
    return result.model_copy(
        update={
            "rows": [
                row.model_copy(update={"trend": indicators})
                for row, indicators in zip(result.rows, trends[len(warmup) :], strict=True)
            ],
            "analytics": project_price_analytics(closes),
        }
    )


@router.get(
    "/series/{kind}/{symbol}",
    response_model=MarketMonitorSeries,
    dependencies=[Depends(_market_viewer)],
    summary="查看盘后标的日线",
)
def get_market_series(
    kind: Literal["index", "stock", "fund"],
    symbol: MarketSymbol,
    trend: Annotated[MarketTrendParameters | None, Depends(get_market_trend_settings)],
    days: Annotated[int, Query(ge=30, le=365)] = 120,
) -> MarketMonitorSeries:
    _validate_market_symbol(kind, symbol)
    return (
        market_series(symbol, kind, days, trend=trend)
        if trend
        else market_series(symbol, kind, days)
    )


@router.get(
    "/series/{kind}/{symbol}/history",
    response_model=MarketHistoryPageRead,
    dependencies=[Depends(_market_viewer)],
    summary="按日期游标读取标的历史 K 线",
)
def get_market_history_page(
    kind: Literal["index", "stock", "fund"],
    symbol: MarketSymbol,
    trend: Annotated[MarketTrendParameters | None, Depends(get_market_trend_settings)],
    before: date | None = None,
    period: ChartBarPeriod = "day",
) -> MarketHistoryPageRead:
    _validate_market_symbol(kind, symbol)
    return market_history_page(symbol, kind, before, trend=trend, period=period)


@router.post(
    "/equity-snapshot",
    response_model=MarketEquitySnapshotRead,
    response_model_exclude_none=True,
    dependencies=[Depends(_market_viewer)],
    summary="按证券代码批量读取同一交易日的 A 股盘后行情与指标",
)
def get_market_equity_snapshot(request: MarketEquitySnapshotRequest) -> MarketEquitySnapshotRead:
    return read_equity_snapshot(request)


@router.get(
    "/constituents/{symbol}",
    response_model=InstrumentMarketDetailRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看指数或板块的完整成分名单",
)
def get_market_constituents(
    symbol: Annotated[str, Path(pattern=r"^(CN-A-EW|[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|WI|SI))$")],
    trade_date: date | None = None,
) -> InstrumentMarketDetailRead:
    if symbol == "CN-A-EW":
        return market_equal_weight_constituents(trade_date)
    return market_instrument_detail(symbol, "index", "reports")


@router.get(
    "/details/{kind}/{symbol}/{section}",
    response_model=InstrumentMarketDetailRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看标的资料、估值指标或最新公开报告",
)
def get_instrument_market_detail(
    kind: Literal["index", "stock", "fund"],
    symbol: MarketSymbol,
    section: MarketDetailSection,
) -> InstrumentMarketDetailRead:
    _validate_market_symbol(kind, symbol)
    return market_instrument_detail(symbol, kind, section)


def _validate_market_symbol(kind: str, symbol: str) -> None:
    if kind != "index" and (not symbol[:6].isdigit() or symbol[6:] not in (".SZ", ".SH", ".BJ")):
        raise HTTPException(status_code=422, detail="请输入有效的境内证券代码。")
