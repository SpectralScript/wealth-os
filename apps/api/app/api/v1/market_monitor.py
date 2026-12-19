import re
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.dependencies.data_platform import require_market_viewer as _market_viewer
from app.api.dependencies.market_stock_scope import (
    require_supported_market_index,
    require_supported_market_stock,
)
from app.api.dependencies.market_trend import get_market_trend_settings
from app.api.v1.auth import get_current_user
from app.api.v1.futu_quotes import router as futu_router
from app.application.financial_objects import instrument_research_identity
from app.application.program_runs import ExecutionNotFoundError
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import now_china
from app.db.session import get_db
from app.domain.execution_identity import content_hash
from app.domain.financial_objects import (
    FinancialMembershipRead,
    has_only_beijing_stocks,
    is_beijing_exchange_index,
    is_beijing_stock,
)
from app.infrastructure.managed_data import (
    DataSourceNotAdmittedError,
    record_standard_data_import,
    require_standard_data_admission,
)
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.contracts.market import AnomalyCode, Family
from app.infrastructure.wealth_quant.global_macro import read_global_macro
from app.infrastructure.wealth_quant.market_activity import (
    read_market_activity,
    refresh_market_activity,
)
from app.infrastructure.wealth_quant.market_anomalies import read_market_anomalies
from app.infrastructure.wealth_quant.market_board_index import (
    CalculatedBoardKind,
    SectorBoardKind,
    read_calculated_board_index,
    read_sector_board,
    sector_board_index,
)
from app.infrastructure.wealth_quant.market_board_scope import (
    beijing_only_boards,
    beijing_only_industries,
    beijing_only_themes,
)
from app.infrastructure.wealth_quant.market_breadth import (
    market_data_cutoff,
    read_market_breadth,
    read_market_breadth_history,
    refresh_market_breadth,
)
from app.infrastructure.wealth_quant.market_chart import (
    CANDLE_PATTERN_CATALOG,
    MA_PATTERN_CATALOG,
    PRICE_STRUCTURE_CATALOG,
    TREND_STAGE_CATALOG,
    VOLUME_PRICE_CATALOG,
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
    read_volume_price_market_background,
    refresh_market_environment,
)
from app.infrastructure.wealth_quant.market_equity_snapshot import read_equity_snapshot
from app.infrastructure.wealth_quant.market_industry_directory import (
    read_market_industry_directory,
    refresh_market_industry_directory,
)
from app.infrastructure.wealth_quant.market_instrument_search import (
    read_listing_board,
    read_security_names,
    search_market_instruments,
    search_market_stocks,
)
from app.infrastructure.wealth_quant.market_intraday import (
    read_market_intraday,
    refresh_market_intraday,
)
from app.infrastructure.wealth_quant.market_monitor import (
    index_comparison,
    market_equal_weight,
    market_equal_weight_constituents,
    market_history_page,
    market_instrument_detail,
    market_observation,
    market_overview,
    market_series,
)
from app.infrastructure.wealth_quant.market_page_quotes import read_market_page_quotes
from app.infrastructure.wealth_quant.market_price_phases import PRICE_PHASE_CATALOG
from app.infrastructure.wealth_quant.market_risk import read_market_risk, refresh_market_risk
from app.infrastructure.wealth_quant.market_sentiment import (
    read_market_sentiment,
    refresh_market_sentiment,
)
from app.infrastructure.wealth_quant.market_stock_board import read_market_stock_board
from app.infrastructure.wealth_quant.market_stock_group import (
    aggregate_stock_group_market,
    project_stock_group_indicators,
    project_stock_group_price_history,
)
from app.infrastructure.wealth_quant.market_stock_themes import read_market_stock_theme_directory
from app.infrastructure.wealth_quant.market_structure import (
    _STYLES,
    read_market_structure,
    refresh_market_structure,
)
from app.infrastructure.wealth_quant.market_theme_indices import is_theme_index
from app.infrastructure.wealth_quant.market_turnover import VOLUME_PRICE_CONTEXT_RULES
from app.infrastructure.wealth_quant.market_uptrend_evaluation import read_market_uptrend_evaluation
from app.infrastructure.wealth_quant.market_validation import (
    market_validation_input_schema,
    run_market_validation,
)
from app.infrastructure.wealth_quant.recovery_context import project_recovery_context
from app.infrastructure.wealth_quant.stock_clustering import (
    read_stock_cluster,
    read_stock_cluster_relationships,
    read_stock_clusters,
)
from app.infrastructure.wealth_quant.strategy_history import read_strategy_history
from app.infrastructure.wealth_quant.strategy_observations import (
    read_earnings_board,
    read_event_board,
    read_peer_board,
)
from app.models import User
from app.schemas.global_macro import GlobalMacroRead, GlobalMacroSection
from app.schemas.instrument_market_details import (
    BoardConstituentsRead,
    InstrumentMarketDetailRead,
    MarketDetailSection,
)
from app.schemas.market_activity import MarketActivityRead
from app.schemas.market_anomalies import (
    AnomalyScopeFilter,
    AnomalySort,
    AnomalySortDirection,
    BoxBreakoutFilter,
    MarketAnomaliesRead,
    MarketUptrendEvaluationRead,
    UptrendPhaseFilter,
)
from app.schemas.market_breadth import (
    BreadthBenchmarkSymbol,
    MarketBreadthHistoryRead,
    MarketBreadthRead,
)
from app.schemas.market_candle_patterns import CandlePatternRuleRead
from app.schemas.market_direction import MarketDirectionRead
from app.schemas.market_environment import MarketEnvironmentRead
from app.schemas.market_environment_examples import MarketEnvironmentExampleRead
from app.schemas.market_equity_snapshot import MarketEquitySnapshotRead, MarketEquitySnapshotRequest
from app.schemas.market_industry_directory import MarketIndustryDirectoryRead
from app.schemas.market_instrument_search import (
    InstrumentSearchScope,
    MarketInstrumentSearchRead,
    MarketListingBoardRead,
    RegisteredStockNameRead,
    SecurityNameDirectoryRead,
)
from app.schemas.market_intraday import MarketIntradayRead
from app.schemas.market_monitor import (
    ComparisonIndex,
    IndexComparisonRead,
    MarketEqualWeightRead,
    MarketHistoryPageRead,
    MarketMonitorRead,
    MarketMonitorSeries,
    MarketObservationRead,
    MarketPriceAdjustment,
)
from app.schemas.market_moving_averages import MovingAveragePatternRuleRead
from app.schemas.market_page_quotes import MarketPageQuotesRead, MarketPageQuotesRequest
from app.schemas.market_price_phases import PricePhaseRuleRead
from app.schemas.market_price_structure import PriceStructureRuleRead
from app.schemas.market_regime_v5 import LocalRegimeKind, LocalRegimeRead
from app.schemas.market_risk import MarketRiskRead
from app.schemas.market_sentiment import MarketSentimentRead
from app.schemas.market_stock_board import MarketStockBoardRead, StockBoardSection
from app.schemas.market_stock_group import (
    BoardIndexWeighting,
    StockGroupMarketRead,
    StockSearchRead,
)
from app.schemas.market_stock_themes import MarketStockThemeDirectoryRead
from app.schemas.market_structure import MarketStructureRead, SectorGroupRead
from app.schemas.market_trend import MarketTrendParameters
from app.schemas.market_trend_stages import TrendStageRuleRead
from app.schemas.market_validation import MarketValidationRead, MarketValidationRequest
from app.schemas.market_volume_price import (
    VolumePriceContextRulesRead,
    VolumePriceMarketBackgroundRead,
    VolumePriceRuleRead,
)
from app.schemas.recovery_context import RecoveryMarketContextRead
from app.schemas.recovery_market_events import MarketRecoveryEventsRead
from app.schemas.recovery_monitor import RecoveryMonitorRead
from app.schemas.stock_clustering import (
    ClusterMemberSort,
    ClusterSort,
    ClusterSortDirection,
    ClusterStrength,
    StockClusterDetail,
    StockClusterList,
    StockClusterRelationships,
)
from app.schemas.stock_listing import StockListingBoard
from app.schemas.strategy_history import StrategyHistoryRead, StrategyHistoryScope
from app.schemas.strategy_observations import StrategyBoardDataRead
from app.services.market import list_registered_stock_names

router = APIRouter(prefix="/market-monitor", tags=["markets"])
router.include_router(futu_router)
MarketSymbol = Annotated[str, Path(pattern=r"^[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|CNI|WI|SI)$")]


@router.get(
    "/price-phase-rules",
    dependencies=[Depends(_market_viewer)],
    summary="查看个股日线四阶段量价结构和收盘验证规则",
)
def get_price_phase_rules() -> tuple[PricePhaseRuleRead, ...]:
    return PRICE_PHASE_CATALOG


@router.get(
    "/volume-price-rules",
    dependencies=[Depends(_market_viewer)],
    summary="查看 K 线量价关系的量化判定",
)
def get_volume_price_rules() -> tuple[VolumePriceRuleRead, ...]:
    return VOLUME_PRICE_CATALOG


@router.get(
    "/volume-price-context-rules",
    dependencies=[Depends(_market_viewer)],
    summary="查看六种量价组合、价格背景及形态确认规则",
)
def get_volume_price_context_rules() -> VolumePriceContextRulesRead:
    return VOLUME_PRICE_CONTEXT_RULES


@router.get(
    "/volume-price-market-background",
    dependencies=[Depends(_market_viewer)],
    summary="查看所选交易日前已收盘的 A 股市场背景",
)
def get_volume_price_market_background(before: date) -> VolumePriceMarketBackgroundRead | None:
    if not date(1990, 1, 1) <= before <= now_china().date():
        raise HTTPException(422, detail="量价市场背景日期超出范围。")
    return read_volume_price_market_background(before)


@router.get(
    "/candle-pattern-rules",
    dependencies=[Depends(_market_viewer)],
    summary="查看 K 线形态的量化规则",
)
def get_candle_pattern_rules() -> tuple[CandlePatternRuleRead, ...]:
    return CANDLE_PATTERN_CATALOG


@router.get(
    "/trend-stage-rules",
    dependencies=[Depends(_market_viewer)],
    summary="查看 K 线趋势阶段的量化判定及确认规则",
)
def get_trend_stage_rules() -> tuple[TrendStageRuleRead, ...]:
    return TREND_STAGE_CATALOG


@router.get(
    "/moving-average-pattern-rules",
    dependencies=[Depends(_market_viewer)],
    summary="查看均线形态的量化规则",
)
def get_moving_average_pattern_rules() -> tuple[MovingAveragePatternRuleRead, ...]:
    return MA_PATTERN_CATALOG


@router.get(
    "/price-structure-rules",
    dependencies=[Depends(_market_viewer)],
    summary="查看关键价位、半分位与乖离率的量化规则",
)
def get_price_structure_rules() -> tuple[PriceStructureRuleRead, ...]:
    return PRICE_STRUCTURE_CATALOG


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
    "/broad-indices",
    response_model=MarketMonitorRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看市场板块的 A 股主要宽基指数行情",
)
def get_market_broad_indices() -> MarketMonitorRead:
    return market_overview(broad_only=True)


@router.get(
    "/anomalies",
    response_model=MarketAnomaliesRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看交易日盘后异动及扫描覆盖",
)
def get_market_anomalies(
    user: Annotated[User, Depends(get_current_user)],
    trade_date: date | None = None,
    scope: AnomalyScopeFilter | None = None,
    code: AnomalyCode | None = None,
    q: Annotated[str | None, Query(max_length=50)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    family: Family | None = None,
    breakout_stage: BoxBreakoutFilter | None = None,
    rebound_stage: BoxBreakoutFilter | None = None,
    weekly_pullback_stage: BoxBreakoutFilter | None = None,
    uptrend_phase: UptrendPhaseFilter | None = None,
    sort_by: AnomalySort | None = None,
    direction: AnomalySortDirection = "desc",
) -> MarketAnomaliesRead:
    return read_market_anomalies(
        trade_date,
        scope,
        code,
        q,
        offset,
        limit,
        user.id,
        family=family,
        breakout_stage=breakout_stage,
        rebound_stage=rebound_stage,
        weekly_pullback_stage=weekly_pullback_stage,
        uptrend_phase=uptrend_phase,
        sort_by=sort_by,
        direction=direction,
        forecast_reader=read_market_uptrend_evaluation,
    )


@router.get(
    "/anomalies/uptrend-evaluation",
    response_model=MarketUptrendEvaluationRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看稳涨概率与前瞻收益评估",
)
def get_market_uptrend_evaluation() -> MarketUptrendEvaluationRead:
    return read_market_uptrend_evaluation()


@router.get(
    "/stock-clusters",
    response_model=StockClusterList,
    dependencies=[Depends(_market_viewer)],
    summary="查看盘后股票聚类和标的归组",
)
def get_stock_clusters(
    trade_date: date | None = None,
    industry: Annotated[str | None, Query(max_length=40)] = None,
    theme: Annotated[str | None, Query(max_length=40)] = None,
    strength: ClusterStrength | None = None,
    min_members: Annotated[int, Query(ge=1, le=1000)] = 1,
    q: Annotated[str | None, Query(max_length=50)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=60)] = 20,
    sort_by: ClusterSort | None = None,
    direction: ClusterSortDirection = "desc",
    include_overview: bool = False,
) -> StockClusterList:
    return read_stock_clusters(
        trade_date,
        industry=industry,
        theme=theme,
        strength=strength,
        min_members=min_members,
        keyword=q,
        offset=offset,
        limit=limit,
        sort_by=sort_by,
        direction=direction,
        include_overview=include_overview,
    )


@router.get(
    "/stock-clusters/{trade_date}/{cluster_id}",
    response_model=StockClusterDetail,
    dependencies=[Depends(_market_viewer)],
    summary="查看股票聚类成员、走势对比和归组依据",
)
def get_stock_cluster(
    trade_date: date,
    cluster_id: Annotated[str, Path(max_length=50)],
    focus: Annotated[str | None, Query(max_length=20)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=60)] = 30,
    sort_by: ClusterMemberSort | None = None,
    direction: ClusterSortDirection = "desc",
) -> StockClusterDetail:
    result = read_stock_cluster(
        trade_date,
        cluster_id,
        focus,
        offset,
        limit,
        sort_by=sort_by,
        direction=direction,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="该交易日未找到此聚类。")
    return result


@router.get(
    "/stock-clusters/{trade_date}/{cluster_id}/relationships",
    response_model=StockClusterRelationships,
    dependencies=[Depends(_market_viewer)],
    summary="查看群组内成员之间的冻结行情联动证据",
)
def get_stock_cluster_relationships(
    trade_date: date,
    cluster_id: Annotated[str, Path(max_length=50)],
    focus: Annotated[str | None, Query(max_length=20)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=32)] = 32,
) -> StockClusterRelationships:
    result = read_stock_cluster_relationships(trade_date, cluster_id, focus, offset, limit)
    if result is None:
        raise HTTPException(status_code=404, detail="该聚类暂无可复查的联动证据。")
    return result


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

    require_supported_market_stock(kind, symbol)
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
    source = enabled_tushare_source()
    excluded = beijing_only_boards(source, snapshot.trade_date) if source else set()

    def bind_indices(
        group: SectorGroupRead | None,
        *,
        defines_membership: bool = False,
    ) -> SectorGroupRead | None:
        if group is None:
            return None
        rows = [
            row.model_copy(
                update={
                    "board_index": sector_board_index(
                        row.symbol,
                        row.name,
                        published=row.index_published is not False,
                        defines_membership=defines_membership,
                    )
                }
            )
            for row in group.rows
            if row.symbol not in excluded
        ]
        dropped = len(group.rows) - len(rows)
        return group.model_copy(
            update={
                "rows": rows,
                "expected": max(0, group.expected - dropped)
                if group.expected is not None
                else None,
            }
        )

    return snapshot.model_copy(
        update={
            "industries": bind_indices(snapshot.industries),
            "industry_level_two": bind_indices(snapshot.industry_level_two),
            "themes": bind_indices(snapshot.themes, defines_membership=True),
        }
    )


@router.get(
    "/industry-directory",
    response_model=MarketIndustryDirectoryRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看申万一级、二级行业目录和 A 股归属",
)
def get_market_industry_directory(background_tasks: BackgroundTasks) -> MarketIndustryDirectoryRead:
    directory = read_market_industry_directory()
    if directory.status in {"loading", "partial", "unavailable"}:
        background_tasks.add_task(refresh_market_industry_directory)
    excluded = beijing_only_industries(directory)
    return directory.model_copy(
        update={
            "stocks": {
                code: row for code, row in directory.stocks.items() if not is_beijing_stock(code)
            },
            "level_one": {
                code: row for code, row in directory.level_one.items() if code not in excluded
            },
            "level_two": {
                code: row for code, row in directory.level_two.items() if code not in excluded
            },
        }
    )


@router.get(
    "/stock-theme-directory",
    response_model=MarketStockThemeDirectoryRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看 A 股和已核验题材指数的多对多关联",
)
def get_market_stock_theme_directory(
    background_tasks: BackgroundTasks,
) -> MarketStockThemeDirectoryRead:
    directory = read_market_stock_theme_directory()
    if directory.status in {"loading", "partial"}:
        background_tasks.add_task(refresh_market_structure)
    excluded = beijing_only_themes(directory)
    return directory.model_copy(
        update={
            "by_stock": {
                code: topics
                for code, topics in directory.by_stock.items()
                if not is_beijing_stock(code)
            },
            "themes": {code: row for code, row in directory.themes.items() if code not in excluded},
            "checked_themes": max(0, directory.checked_themes - len(excluded)),
            "configured_themes": max(0, directory.configured_themes - len(excluded)),
        }
    )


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
    "/listing-boards/{board}",
    dependencies=[Depends(_market_viewer)],
    summary="按上市板块列出当前 A 股成分",
)
def get_market_listing_board(
    board: StockListingBoard,
    q: Annotated[str, Query(max_length=64)] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MarketListingBoardRead:
    if board == StockListingBoard.BEIJING:
        require_supported_market_index("899050.BJ")
    return read_listing_board(board, q, limit, offset)


@router.get(
    "/boards/{kind}/{symbol}/constituents",
    dependencies=[Depends(_market_viewer)],
    summary="查看行业或题材板块的证券归属与关联指数",
)
def get_sector_board_constituents(
    kind: SectorBoardKind,
    symbol: MarketSymbol,
    background_tasks: BackgroundTasks,
) -> BoardConstituentsRead:
    _validate_board_symbol(symbol)
    board = read_sector_board(kind, symbol)
    if kind == "industry" and board.status == "unavailable":
        background_tasks.add_task(refresh_market_industry_directory)
    return _validate_constituents(board)


@router.get(
    "/boards/{kind}/{symbol}/index",
    dependencies=[Depends(_market_viewer)],
    summary="查看无对应发布指数的板块自编指数",
)
def get_calculated_board_index(
    kind: CalculatedBoardKind,
    symbol: Annotated[str, Path(pattern=r"^(main|star|chinext|beijing|[0-9]{6}\.SI)$")],
    background_tasks: BackgroundTasks,
    trend: Annotated[MarketTrendParameters | None, Depends(get_market_trend_settings)],
    period: Annotated[int, Query(ge=1, le=120)] = 120,
    bar_period: ChartBarPeriod = "day",
    include_price_history: bool = False,
    before: date | None = None,
    as_of: date | None = None,
    weighting: BoardIndexWeighting = "equal",
) -> StockGroupMarketRead:
    _validate_board_symbol("899050.BJ" if symbol == "beijing" else symbol, as_of)
    if (kind == "industry") != symbol.endswith(".SI"):
        raise HTTPException(status_code=422, detail="板块类型和代码不匹配。")
    market = read_calculated_board_index(kind, symbol, as_of, weighting)
    if market.status in {"incomplete", "unavailable"}:
        _, refresh = read_market_breadth()
        if refresh:
            background_tasks.add_task(refresh_market_breadth)
        if kind == "industry" and market.membership_date is None:
            background_tasks.add_task(refresh_market_industry_directory)
    if bar_period != "day":
        market = aggregate_stock_group_market(market, bar_period)
    elif include_price_history:
        market = project_stock_group_price_history(market)
    return project_stock_group_indicators(market, trend, period, before=before)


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
    "/instruments/security-names",
    dependencies=[Depends(_market_viewer)],
    summary="读取沪深历史股票和场内基金的目录简称",
)
def get_security_names() -> SecurityNameDirectoryRead:
    return read_security_names()


@router.get(
    "/instruments/stock-names",
    dependencies=[Depends(_market_viewer)],
    summary="读取登记股票或全部登记证券的市场、交易所、代码与名称",
)
def get_registered_stock_names(
    db: Annotated[Session, Depends(get_db)],
    include_securities: bool = False,
) -> list[RegisteredStockNameRead]:
    return [
        RegisteredStockNameRead(market=market, exchange=exchange, symbol=symbol, name=name)
        for market, exchange, symbol, name in list_registered_stock_names(
            db, include_securities=include_securities
        )
    ]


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
    "/index-comparison/{symbol}",
    response_model=IndexComparisonRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看策略收益对照用的同期价格指数净值",
)
def get_index_comparison(symbol: ComparisonIndex, start: date, end: date) -> IndexComparisonRead:
    if start > end or start < date(1990, 1, 1):
        raise HTTPException(status_code=422, detail="请核对指数对比起止日期")
    _validate_board_symbol(symbol)
    cutoff = min(end, market_data_cutoff())
    if start > cutoff:
        return IndexComparisonRead(
            symbol=symbol, source="TuShare", status="empty", used_previous_close=False, values={}
        )
    return index_comparison(symbol, start, cutoff)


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
    live_day: bool = False,
    summary_only: bool = False,
    include_volume_forecast: bool = False,
) -> MarketHistoryPageRead:
    _validate_market_symbol(kind, symbol)
    _validate_market_adjustment(kind, adjustment, adjustment_anchor)
    if include_volume_forecast and (not summary_only or not live_day):
        raise HTTPException(422, "收盘量估算需要当前动态日行情摘要。")
    if summary_only:
        if before is not None or period != "day" or adjustment != "raw":
            raise HTTPException(422, "报价摘要只支持当前未复权日行情。")
        return market_history_page(
            symbol,
            kind,
            None,
            live_day=live_day,
            summary_only=True,
            include_volume_forecast=include_volume_forecast,
        )
    if live_day and before is None:
        return market_history_page(
            symbol,
            kind,
            before,
            trend=trend,
            period=period,
            adjustment=adjustment,
            adjustment_anchor=adjustment_anchor,
            live_day=True,
        )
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
        _validate_board_symbol(symbol)
        valid = is_theme_index(symbol, market_data_cutoff())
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
        _validate_board_symbol(symbol)
        valid = re.fullmatch(r"[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|CNI|WI|SI)", symbol) is not None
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


@router.post(
    "/page-quotes",
    response_model=MarketPageQuotesRead,
    dependencies=[Depends(_market_viewer)],
    summary="批量读取当前列表页的证券行情",
)
def get_market_page_quotes(request: MarketPageQuotesRequest) -> MarketPageQuotesRead:
    if not any(target.kind == "index" for target in request.targets):
        return read_market_page_quotes(request)
    source = enabled_tushare_source()
    excluded = beijing_only_boards(source) if source else set()
    targets = [
        target
        for target in request.targets
        if target.kind != "index"
        or (target.symbol not in excluded and not is_beijing_exchange_index(target.symbol))
    ]
    return (
        read_market_page_quotes(request.model_copy(update={"targets": targets}))
        if targets
        else MarketPageQuotesRead()
    )


@router.get(
    "/constituents/{symbol}",
    response_model=InstrumentMarketDetailRead,
    dependencies=[Depends(_market_viewer)],
    summary="查看指数或板块的完整成分名单",
)
def get_market_constituents(
    symbol: Annotated[str, Path(pattern=r"^(CN-A-EW|[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|CNI|WI|SI))$")],
    trade_date: date | None = None,
) -> InstrumentMarketDetailRead:
    if symbol == "CN-A-EW":
        return market_equal_weight_constituents(trade_date)
    _validate_board_symbol(symbol, trade_date)
    if trade_date is not None and symbol.endswith(".SI"):
        if trade_date > market_data_cutoff():
            raise HTTPException(status_code=422, detail="行业成分日期不可晚于行情截止日。")
        return _validate_constituents(
            market_instrument_detail(symbol, "index", "reports", as_of=trade_date)
        )
    return _validate_constituents(market_instrument_detail(symbol, "index", "reports"))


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
    result = market_instrument_detail(symbol, kind, section)
    return _validate_constituents(result) if kind == "index" else result


def _validate_market_symbol(kind: str, symbol: str) -> None:
    require_supported_market_stock(kind, symbol)
    if kind == "index":
        _validate_board_symbol(symbol)
    if kind != "index" and (not symbol[:6].isdigit() or symbol[6:] not in (".SZ", ".SH", ".BJ")):
        raise HTTPException(status_code=422, detail="请输入有效的境内证券代码。")


def _validate_board_symbol(symbol: str, day: date | None = None) -> None:
    require_supported_market_index(symbol)
    source = enabled_tushare_source()
    if source is not None:
        require_supported_market_index(symbol, beijing_only_boards(source, day))


def _validate_constituents[T: InstrumentMarketDetailRead](result: T) -> T:
    if (
        result.status == "ok"
        and len(result.constituents) == result.constituent_count
        and has_only_beijing_stocks(row.symbol for row in result.constituents)
    ):
        raise HTTPException(status_code=404, detail="该板块或指数暂无可用行情。")
    return result


def _validate_market_adjustment(
    kind: str, adjustment: MarketPriceAdjustment, anchor: date | None
) -> None:
    if kind == "index" and adjustment != "raw":
        raise HTTPException(status_code=422, detail="指数行情不适用证券复权。")
    if anchor is not None and (
        adjustment == "raw" or not date(1990, 1, 1) <= anchor <= now_china().date()
    ):
        raise HTTPException(status_code=422, detail="复权基准日无效。")
