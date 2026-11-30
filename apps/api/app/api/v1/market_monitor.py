import re
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.dependencies.data_platform import require_market_viewer as _market_viewer
from app.api.dependencies.market_trend import get_market_trend_settings
from app.application.financial_objects import instrument_research_identity
from app.application.program_runs import ExecutionNotFoundError
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import now_china
from app.db.session import get_db
from app.domain.financial_objects import FinancialMembershipRead
from app.domain.risk_execution import content_hash
from app.infrastructure.managed_data import (
    DataSourceNotAdmittedError,
    record_standard_data_import,
    require_standard_data_admission,
)
from app.infrastructure.wealth_quant.global_macro import read_global_macro
from app.infrastructure.wealth_quant.market_activity import (
    read_market_activity,
    refresh_market_activity,
)
from app.infrastructure.wealth_quant.market_breadth import (
    market_data_cutoff,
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
    market_observation,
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
    _STYLES,
    _THEMES,
    read_market_structure,
    refresh_market_structure,
)
from app.infrastructure.wealth_quant.market_validation import (
    market_validation_input_schema,
    run_market_validation,
)
from app.infrastructure.wealth_quant.recovery_context import project_recovery_context
from app.infrastructure.wealth_quant.strategy_history import read_strategy_history
from app.infrastructure.wealth_quant.strategy_observations import (
    read_earnings_board,
    read_event_board,
    read_peer_board,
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
from app.schemas.market_environment import MarketEnvironmentRead
from app.schemas.market_environment_examples import MarketEnvironmentExampleRead
from app.schemas.market_equity_snapshot import MarketEquitySnapshotRead, MarketEquitySnapshotRequest
from app.schemas.market_instrument_search import InstrumentSearchScope, MarketInstrumentSearchRead
from app.schemas.market_intraday import MarketIntradayRead
from app.schemas.market_monitor import (
    MarketEqualWeightRead,
    MarketHistoryPageRead,
    MarketMonitorRead,
    MarketMonitorSeries,
    MarketObservationRead,
    MarketPriceAdjustment,
)
from app.schemas.market_regime_v5 import LocalRegimeKind, LocalRegimeRead
from app.schemas.market_risk import MarketRiskRead
from app.schemas.market_sentiment import MarketSentimentRead
from app.schemas.market_stock_board import MarketStockBoardRead, StockBoardSection
from app.schemas.market_stock_group import StockSearchRead
from app.schemas.market_structure import MarketStructureRead
from app.schemas.market_trend import MarketTrendParameters
from app.schemas.market_validation import MarketValidationRead, MarketValidationRequest
from app.schemas.recovery_context import RecoveryMarketContextRead
from app.schemas.recovery_market_events import MarketRecoveryEventsRead
from app.schemas.recovery_monitor import RecoveryMonitorRead
from app.schemas.strategy_history import StrategyHistoryRead, StrategyHistoryScope
from app.schemas.strategy_observations import StrategyBoardDataRead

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
    deprecated=True,
    summary="读取历史市场验证 v1 的固定证据格式",
)
def get_market_validation_schema() -> dict[str, object]:
    return market_validation_input_schema()


@router.post(
    "/environment/validation",
    response_model=MarketValidationRead,
    dependencies=[Depends(_market_researcher)],
    deprecated=True,
    summary="按原协议复现历史市场验证 v1 实验",
)
def post_market_validation(
    payload: MarketValidationRequest,
    db: Annotated[Session, Depends(get_db)],
) -> MarketValidationRead:
    try:
        admission = require_standard_data_admission("market_validation_archive_input", db=db)
        result = run_market_validation(payload)
        record_standard_data_import(db, admission, content_hash(payload.model_dump(mode="json")))
        db.commit()
        return result
    except DataSourceNotAdmittedError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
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
    summary="查看四层市场状态、环境证据与 V5 市场分类",
)
def get_market_environment(background_tasks: BackgroundTasks) -> MarketEnvironmentRead:
    snapshot, refresh = read_market_environment()
    if refresh:
        background_tasks.add_task(refresh_market_environment)
    return snapshot


@router.get(
    "/environment/recovery",
    dependencies=[Depends(_market_viewer)],
    summary="查看宽基和行业超跌修复的当前适配场景",
)
def get_recovery_market_context(
    background_tasks: BackgroundTasks,
    industry: Annotated[str | None, Query(pattern=r"^\d{6}\.SI$")] = None,
) -> RecoveryMarketContextRead:
    snapshot, refresh = read_market_environment()
    if refresh:
        background_tasks.add_task(refresh_market_environment)
    return project_recovery_context(snapshot, industry)


@router.get(
    "/recovery-market-events",
    dependencies=[Depends(_market_viewer)],
    summary="查看按市场事件归并的宽基超跌修复信号",
)
def get_market_recovery_events() -> MarketRecoveryEventsRead:
    from app.infrastructure.wealth_quant.recovery_market_events import read_market_recovery_events

    return read_market_recovery_events()


@router.get(
    "/recovery-monitor/{symbol}",
    dependencies=[Depends(_market_viewer)],
    summary="查看全 A 或指定指数的超跌修复阶段与收盘证据",
)
def get_recovery_monitor(
    symbol: Annotated[
        str, Path(pattern=r"^(000985\.CSI|000300\.SH|000905\.SH|000852\.SH|\d{6}\.SI)$")
    ],
    as_of: Annotated[
        date | None, Query(description="查看截至该日最近一个已收盘交易日的阶段")
    ] = None,
) -> RecoveryMonitorRead:
    from app.infrastructure.wealth_quant.recovery_monitor import read_recovery_monitor

    if as_of is not None and not date(1990, 1, 1) <= as_of <= now_china().date():
        raise HTTPException(status_code=422, detail="观察日期须在 1990 年 1 月 1 日至今天之间。")
    return read_recovery_monitor(symbol, as_of=as_of)


@router.get(
    "/environment/local/{symbol}",
    dependencies=[Depends(_market_viewer)],
    summary="查看同一收盘日证券的局部市场状态",
)
def get_local_regime(
    symbol: Annotated[str, Path(pattern=r"^\d{6}\.(SH|SZ|BJ)$")],
    kind: LocalRegimeKind = "stock",
) -> LocalRegimeRead:
    from app.infrastructure.wealth_quant.market_regime_v5 import read_local_regime

    snapshot, _ = read_market_environment()
    return read_local_regime(symbol, snapshot.trade_date if snapshot.regime_v5 else None, kind=kind)


@router.get(
    "/environment/examples",
    response_model=list[MarketEnvironmentExampleRead],
    dependencies=[Depends(_market_viewer)],
    summary="查看三个假设市场实例的分类证据",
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
    adjustment: MarketPriceAdjustment = "raw",
) -> MarketMonitorSeries:
    _validate_market_symbol(kind, symbol)
    _validate_market_adjustment(kind, adjustment, None)
    if adjustment != "raw":
        return market_series(symbol, kind, days, trend=trend, adjustment=adjustment)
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
    adjustment: MarketPriceAdjustment = "raw",
    adjustment_anchor: date | None = None,
) -> MarketHistoryPageRead:
    _validate_market_symbol(kind, symbol)
    _validate_market_adjustment(kind, adjustment, adjustment_anchor)
    if adjustment != "raw":
        return market_history_page(
            symbol,
            kind,
            before,
            trend=trend,
            period=period,
            adjustment=adjustment,
            adjustment_anchor=adjustment_anchor,
        )
    return market_history_page(symbol, kind, before, trend=trend, period=period)


@router.get(
    "/strategy-observations/{symbol}/{scope}",
    response_model=StrategyBoardDataRead,
    dependencies=[Depends(_market_viewer)],
    summary="读取盈利、同行残差排名及公告题材观察",
)
def get_strategy_observations(
    symbol: MarketSymbol,
    scope: Literal["earnings", "peers", "events"],
    background_tasks: BackgroundTasks,
    trade_date: date | None = None,
) -> StrategyBoardDataRead:
    _validate_market_symbol("stock", symbol)
    if trade_date is not None and trade_date > market_data_cutoff():
        raise HTTPException(422, detail="请选择已结束的交易日。")
    if scope == "earnings":
        return StrategyBoardDataRead(earnings=read_earnings_board(symbol))
    if scope == "peers":
        peers = read_peer_board(symbol, trade_date)
        if peers.status == "partial" and peers.verified_sessions < peers.required_sessions:
            _, refresh = read_market_breadth()
            if refresh:
                background_tasks.add_task(refresh_market_breadth)
        return StrategyBoardDataRead(peers=peers)
    events = read_event_board(symbol)
    if events.theme_status == "partial":
        _, refresh = read_market_structure()
        if refresh:
            background_tasks.add_task(refresh_market_structure)
    return StrategyBoardDataRead(events=events)


@router.get(
    "/series/{kind}/{symbol}/observation",
    response_model=MarketObservationRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看标的收盘量价观察及同期沪深300相对收益",
)
def get_market_observation(
    kind: Literal["stock", "fund"],
    symbol: MarketSymbol,
    db: Annotated[Session, Depends(get_db)],
    instrument_id: UUID | None = None,
) -> MarketObservationRead:
    _validate_market_symbol(kind, symbol)

    return market_observation(
        symbol,
        kind,
        industry_at=(lambda day: _observation_industry(db, instrument_id, symbol, day))
        if kind == "stock" and instrument_id is not None
        else None,
    )


def _observation_industry(
    db: Session, instrument_id: UUID, symbol: str, day: date
) -> FinancialMembershipRead | None:
    try:
        identity = instrument_research_identity(db, instrument_id, as_of=day, known_at=None)
    except ExecutionNotFoundError:
        return None
    item = identity.object
    if (
        item.kind != "stock"
        or item.namespace.upper() not in {"CN", "CN_A"}
        or item.code not in {symbol, symbol.split(".")[0]}
    ):
        return None
    matches = [
        row
        for row in identity.memberships
        if row.level == 1 and row.object.code and re.fullmatch(r"[0-9]{6}\.SI", row.object.code)
    ]
    return matches[0] if len(matches) == 1 else None


@router.get(
    "/strategy-history/{scope}/{symbol}",
    response_model=StrategyHistoryRead,
    dependencies=[Depends(_market_viewer)],
    summary="按日期游标查看行情、市场环境及研究指标的历史变化",
)
def get_strategy_history(
    scope: StrategyHistoryScope,
    symbol: Annotated[str, Path(min_length=1, max_length=32)],
    db: Annotated[Session, Depends(get_db)],
    kind: Literal["stock", "fund", "index"] = "stock",
    before: Annotated[date | None, Query()] = None,
    instrument_id: UUID | None = None,
    adjustment: MarketPriceAdjustment = "raw",
    adjustment_anchor: date | None = None,
) -> StrategyHistoryRead:
    if (scope == "reports" and kind == "index") or (scope == "quotes" and kind == "fund"):
        valid = False
    elif scope == "style":
        valid = any(item[0] == symbol for item in _STYLES)
    elif scope == "theme":
        valid = symbol in _THEMES
    elif scope == "market":
        valid = symbol == "all"
    elif scope == "sentiment":
        valid = symbol in {"all", "5", "10", "20", "30", "st"}
    elif scope == "recovery":
        valid = (
            re.fullmatch(r"(000985\.CSI|000300\.SH|000905\.SH|000852\.SH|[0-9]{6}\.SI)", symbol)
            is not None
        )
    elif scope in {"rotation", "sector"}:
        valid = (scope == "rotation" and symbol == "all") or re.fullmatch(
            r"[0-9]{6}\.SI", symbol
        ) is not None
    elif scope in {"price", "quotes"} and kind == "index":
        valid = re.fullmatch(r"[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|WI|SI)", symbol) is not None
    else:
        security_kind = kind if scope in {"price", "quotes", "reports"} else "stock"
        _validate_market_symbol(security_kind, symbol)
        valid = True
    if not valid or (scope == "residual" and instrument_id is None):
        raise HTTPException(status_code=422, detail="历史指标与证券、行业或题材不匹配。")
    _validate_market_adjustment(kind, adjustment, adjustment_anchor)
    if adjustment != "raw":
        if scope != "price":
            raise HTTPException(status_code=422, detail="此指标历史不接受价格复权参数。")
        return read_strategy_history(
            scope, symbol, kind, before, adjustment=adjustment, adjustment_anchor=adjustment_anchor
        )
    industry_at = None
    if scope == "residual" and instrument_id:
        identifier = instrument_id

        def industry_at(day: date) -> FinancialMembershipRead | None:
            return _observation_industry(db, identifier, symbol, day)

    return read_strategy_history(scope, symbol, kind, before, industry_at=industry_at)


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


def _validate_market_adjustment(
    kind: str, adjustment: MarketPriceAdjustment, anchor: date | None
) -> None:
    if kind == "index" and adjustment != "raw":
        raise HTTPException(status_code=422, detail="指数行情不适用证券复权。")
    if anchor is not None and (
        adjustment == "raw" or not date(1990, 1, 1) <= anchor <= now_china().date()
    ):
        raise HTTPException(status_code=422, detail="复权基准日无效。")
