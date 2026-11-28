"""合成可调示例，展示多策略仓位与共同风险暴露。"""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.domain.portfolio_admission import (
    AdmissionCandidate,
    AdmissionInput,
    AdmissionPolicy,
    AdmissionPosition,
    AdmissionScenario,
    AdmissionSession,
    AdmissionSlice,
    AdmissionStudyRequest,
)

D = Decimal


def synthetic_admission() -> AdmissionStudyRequest:
    zone = ZoneInfo("Asia/Shanghai")
    cutoff = datetime(2025, 6, 27, 16, tzinfo=zone)
    known = cutoff - timedelta(days=7)

    def slice_(security: str, sector: str, weight: str = "1") -> AdmissionSlice:
        return AdmissionSlice(
            security=security,
            weight=D(weight),
            available_at=known,
            version="synthetic-exposure-v1",
            effective_on=known.date(),
            labels={
                "issuer": (security + "主体",),
                "sector": (sector,),
                "theme": ("AI",),
                "style": ("成长",),
                "event": ("行业订单",),
            },
        )

    alpha = slice_("合成甲", "电子")
    gamma = slice_("合成丙", "通信")
    dates = []
    day = cutoff.date()
    while len(dates) < 24:
        if day.weekday() < 5:
            dates.append(day)
        day -= timedelta(days=1)
    sessions = tuple(
        AdmissionSession(
            day=day,
            available_at=datetime.combine(day, time(15, 30), zone),
            nav_return=D("-0.003" if index % 3 == 0 else "0.002"),
            benchmark_return=D("-0.002" if index % 3 == 0 else "0.001"),
            turnover=D("0.015"),
            cash_weight=D("0.20"),
            cash_return=D(0),
        )
        for index, day in enumerate(reversed(dates))
    )
    return AdmissionStudyRequest(
        origin="synthetic",
        evidence="虚构持仓、成分、风险参数、净值及成交条件，用于检验计算和审核流程。",
        inputs=AdmissionInput(
            mode="active",
            cutoff=cutoff,
            opening_cash=D(20000),
            market_state="pass",
            positions=(
                AdmissionPosition(instrument="合成甲", value=D(30000), sleeve="A", slices=(alpha,)),
                AdmissionPosition(
                    instrument="合成行业ETF",
                    value=D(25000),
                    sleeve="B",
                    slices=(slice_("合成甲", "电子", "0.60"), slice_("合成丙", "通信", "0.40")),
                ),
                AdmissionPosition(instrument="合成丙", value=D(25000), sleeve="C", slices=(gamma,)),
            ),
            sessions=sessions,
            expected_sessions=tuple(reversed(dates)),
            scenarios=(
                AdmissionScenario(code="市场集中下跌", loss=D("0.12"), selectors={}),
                AdmissionScenario(
                    code="AI产业下跌",
                    loss=D("0.22"),
                    selectors={
                        "theme": ("AI",),
                        "security": ("合成甲",),
                    },
                ),
                AdmissionScenario(
                    code="连续跌停",
                    loss=D("0.25"),
                    selectors={
                        "security": ("合成甲",),
                    },
                    locked_sessions=3,
                ),
                AdmissionScenario(
                    code="流动性下降", loss=D(0), selectors={}, liquidity_multiplier=D("0.50")
                ),
                AdmissionScenario(
                    code="龙头突然退潮",
                    loss=D("0.13"),
                    selectors={
                        "strategy": ("C",),
                    },
                ),
                AdmissionScenario(
                    code="行业轮动加快",
                    loss=D("0.08"),
                    selectors={
                        "strategy": ("B", "C"),
                    },
                ),
                AdmissionScenario(
                    code="盈利预期下修",
                    loss=D("0.16"),
                    selectors={
                        "strategy": ("A",),
                        "event": ("行业订单",),
                    },
                ),
            ),
            candidate=AdmissionCandidate(
                instrument="合成丙",
                sleeve="C",
                slices=(gamma,),
                entry=D(20),
                invalidation=D(18),
                lot=100,
                available_turnover_value=D(800000),
                max_executable_quantity=1200,
                cash_reserved=D(1000),
                cost_rate=D("0.002"),
                minimum_cost=D(5),
                market_state="pass",
                strategy_state="pass",
                execution_state="pass",
                gap_loss_per_unit=D(3),
                earliest_sell_sessions=1,
                observed_at=cutoff,
                source_version="synthetic-execution-v1",
            ),
        ),
        policy=AdmissionPolicy(
            trade_risk=D("0.015"),
            sector_limit=D("0.65"),
            theme_limit=D("0.60"),
            strategy_limit=D("0.40"),
            drawdown_limit=D("0.10"),
            daily_loss_limit=D("0.04"),
            minimum_turnover_value=D(300000),
            stress_limit=D("0.20"),
        ),
    )
