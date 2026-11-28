"""V5.0 策略研究分类、适用范围与路由读模型。"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.domain.financial_objects import ResearchProduct
from app.domain.strategy_applications import FixedFields

StrategyFamily = Literal[
    "fundamental_revaluation",
    "sector_etf_rotation",
    "leadership_momentum",
    "market_rebound",
    "stock_reversal",
    "sentiment_events",
]
SubStrategyCode = Literal[
    "A1", "A2", "B1", "B2", "C1", "C2", "C3", "D1", "D2", "E1", "E2", "F1", "F2"
]
ResearchMarket = Literal["M1", "M2", "M3", "M4", "M5"]
RoutingMarket = ResearchMarket | Literal["M0", "M6"]
MarketStatus = Literal["loading", "ok", "incomplete", "unconfigured", "unavailable"]
MarketRisk = Literal["low", "normal", "high", "veto", "unknown"]
MarketBlocker = Literal["market_data", "market_confirmation", "market_risk"]
MarketFit = Literal["priority", "observe", "pause"]
RoutingGate = Literal["data", "certification", "market", "health", "risk"]
GateStatus = Literal["passed", "observe", "pending", "blocked", "skipped"]
RouteReason = Literal[
    "market_data",
    "market_confirmation",
    "market_risk",
    "market_mismatch",
    "matrix_pause",
    "matrix_observe",
    "version_unavailable",
    "evidence_pending",
    "missing_sample",
    "product_scope",
    "different_inputs",
    "nonpositive_sample",
    "health_evidence_pending",
    "research_review",
]


@dataclass(frozen=True, slots=True)
class RoutingMarketFacts:
    status: MarketStatus
    market: RoutingMarket | None
    trade_date: date | None
    engine_version: str | None
    risk: MarketRisk | None
    confirmed: bool
    risk_review: bool
    labels: tuple[RoutingMarket, ...] = ()


def market_blocker(snapshot: RoutingMarketFacts) -> MarketBlocker | None:
    if snapshot.market == "M6" or snapshot.risk in {"veto", "high"} or snapshot.risk_review:
        return "market_risk"
    if (
        snapshot.status != "ok"
        or snapshot.market is None
        or not snapshot.trade_date
        or not snapshot.engine_version
    ):
        return "market_data"
    if snapshot.risk not in {"low", "normal"}:
        return "market_risk"
    if snapshot.market == "M0" or not snapshot.confirmed:
        return "market_confirmation"
    return None


class MarketFitRow(FixedFields):
    market: ResearchMarket | Literal["M6"]
    permissions: dict[StrategyFamily, MarketFit]


def _matrix_row(
    market: ResearchMarket | Literal["M6"],
    a: MarketFit,
    b: MarketFit,
    c: MarketFit,
    d: MarketFit,
    e: MarketFit,
    f: MarketFit,
) -> MarketFitRow:
    return MarketFitRow(
        market=market,
        permissions={
            "fundamental_revaluation": a,
            "sector_etf_rotation": b,
            "leadership_momentum": c,
            "market_rebound": d,
            "stock_reversal": e,
            "sentiment_events": f,
        },
    )


MARKET_FIT_MATRIX = (
    _matrix_row("M1", "priority", "priority", "priority", "pause", "observe", "observe"),
    _matrix_row("M2", "priority", "priority", "priority", "observe", "observe", "observe"),
    _matrix_row("M3", "observe", "observe", "observe", "observe", "observe", "observe"),
    _matrix_row("M4", "observe", "observe", "observe", "priority", "observe", "observe"),
    _matrix_row("M5", "pause", "pause", "pause", "observe", "pause", "pause"),
    _matrix_row("M6", "pause", "pause", "pause", "pause", "pause", "pause"),
)
MARKET_FIT_BY_REGIME = {row.market: row.permissions for row in MARKET_FIT_MATRIX}


class SubStrategyRead(FixedFields):
    code: SubStrategyCode
    family: StrategyFamily
    title: str
    horizon: str | None = None
    horizon_sessions: Annotated[tuple[int, ...], Field(min_length=2, max_length=2)] | None = None
    track: Literal["core", "candidate", "experimental"]
    product: ResearchProduct = "stock"


SUB_STRATEGIES = (
    SubStrategyRead(
        code="A1",
        family="fundamental_revaluation",
        title="盈余超预期与公告后漂移",
        horizon_sessions=(10, 60),
        track="core",
    ),
    SubStrategyRead(
        code="A2",
        family="fundamental_revaluation",
        title="产业景气与长期基本面重估",
        horizon="1～12 个月以上",
        track="core",
    ),
    SubStrategyRead(
        code="B1",
        family="sector_etf_rotation",
        title="行业相对及绝对动量轮动",
        horizon_sessions=(5, 30),
        track="core",
        product="sector_etf",
    ),
    SubStrategyRead(
        code="B2",
        family="sector_etf_rotation",
        title="行业景气与风格增强轮动",
        horizon_sessions=(5, 30),
        track="core",
        product="sector_etf",
    ),
    SubStrategyRead(
        code="C1",
        family="leadership_momentum",
        title="主线龙头趋势突破",
        horizon_sessions=(3, 20),
        track="core",
    ),
    SubStrategyRead(
        code="C2",
        family="leadership_momentum",
        title="主线龙头强势回踩修复",
        horizon_sessions=(3, 20),
        track="core",
    ),
    SubStrategyRead(
        code="C3",
        family="leadership_momentum",
        title="主线龙头趋势加速",
        horizon_sessions=(3, 20),
        track="core",
    ),
    SubStrategyRead(
        code="D1",
        family="market_rebound",
        title="宽基市场超跌修复",
        horizon_sessions=(3, 20),
        track="candidate",
        product="broad_market_etf",
    ),
    SubStrategyRead(
        code="D2",
        family="market_rebound",
        title="行业板块超跌修复",
        horizon_sessions=(3, 20),
        track="candidate",
        product="sector_etf",
    ),
    SubStrategyRead(
        code="E1",
        family="stock_reversal",
        title="个股残差反转",
        horizon_sessions=(2, 10),
        track="experimental",
    ),
    SubStrategyRead(
        code="E2",
        family="stock_reversal",
        title="非持续性事件冲击修复",
        horizon_sessions=(2, 10),
        track="experimental",
    ),
    SubStrategyRead(
        code="F1",
        family="sentiment_events",
        title="短线情绪修复",
        horizon_sessions=(1, 5),
        track="experimental",
    ),
    SubStrategyRead(
        code="F2",
        family="sentiment_events",
        title="短线事件及题材扩散",
        horizon_sessions=(1, 5),
        track="experimental",
    ),
)
SUB_STRATEGIES_BY_CODE = {item.code: item for item in SUB_STRATEGIES}


class StrategyRoutingScope(FixedFields):
    sub_strategy: SubStrategyCode
    markets: Annotated[tuple[ResearchMarket, ...], Field(min_length=1, max_length=5)]

    @field_validator("markets")
    @classmethod
    def order_markets(cls, value: tuple[ResearchMarket, ...]) -> tuple[ResearchMarket, ...]:
        if len(value) != len(set(value)):
            raise ValueError("同一市场状态只能登记一次。")
        return tuple(sorted(value))


class ResearchReturnDistribution(FixedFields):
    observations: int
    mean_net_return: Decimal
    minimum_return: Decimal
    maximum_return: Decimal
    positive_sessions: int
    negative_sessions: int
    flat_sessions: int


class StrategyRouteSample(FixedFields):
    run_id: UUID
    conclusion_id: UUID
    asset_id: str
    start: date
    end: date
    distribution: ResearchReturnDistribution


class StrategyRouteVersion(FixedFields):
    id: UUID
    name: str
    title: str
    version: str
    project_id: UUID
    review_revision: int
    scope: StrategyRoutingScope
    reason: RouteReason
    market_fit: MarketFit | None = None
    gates: dict[RoutingGate, GateStatus] = Field(default_factory=dict)
    out_of_sample: StrategyRouteSample | None = None
    forward: StrategyRouteSample | None = None
    forward_mean_lower: bool | None = None


class StrategyResearchRoute(FixedFields):
    mode: Literal["cash", "research"]
    market_status: MarketStatus
    market: RoutingMarket | None
    market_date: date | None
    engine_version: str | None
    market_risk: MarketRisk | None
    market_blocker: Literal["market_data", "market_confirmation", "market_risk"] | None
    market_labels: tuple[RoutingMarket, ...] = ()
    matrix: tuple[MarketFitRow, ...] = MARKET_FIT_MATRIX
    definitions: tuple[SubStrategyRead, ...]
    versions: list[StrategyRouteVersion]
