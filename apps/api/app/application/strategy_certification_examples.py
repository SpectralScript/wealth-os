"""合成认证示例，用于检查窗口、指标及失败原因展示。"""

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from app.application.quant_gateway import QuantGateway
from app.core.canonical import stable_hash
from app.domain.research_judgments import CHINA
from app.domain.strategy_certification import (
    CertificationDay,
    CertificationFinding,
    CertificationFold,
    CertificationPlan,
    CertificationPolicy,
    CertificationStamp,
    CertificationSubmission,
    CertificationTrade,
    CertificationTrial,
    CertificationWindow,
    DataKind,
    TrialRole,
)

EXAMPLE_TIME = datetime(2025, 12, 31, tzinfo=UTC)


def synthetic_packet(gateway: QuantGateway) -> tuple[CertificationPlan, CertificationSubmission]:
    start = date(2024, 1, 2)
    calendar = tuple(
        day for offset in range(250) if (day := start + timedelta(days=offset)).weekday() < 5
    )

    def window(left: int, right: int) -> CertificationWindow:
        return CertificationWindow(start=calendar[left], end=calendar[right])

    roles: tuple[tuple[str, TrialRole, str], ...] = (
        ("main", "primary", "完整规则"),
        ("simple", "benchmark", "简单动量基准"),
        ("risk", "risk_benchmark", "波动匹配基准"),
        ("neighbor_a", "neighbor", "参数邻域一"),
        ("neighbor_b", "neighbor", "参数邻域二"),
        ("without_filter", "ablation", "省略行业过滤"),
        ("stress", "cost_stress", "增加费用"),
    )
    kinds: tuple[DataKind, ...] = ("raw_prices", "security_master")
    plan = CertificationPlan(
        project_id=UUID(int=0),
        sub_strategy="C1",
        objective="合成规则校验",
        benchmark="简单动量",
        risk_benchmark="同波动基准",
        universe="合成证券组合",
        validation_type="historical_research",
        calendar=calendar,
        folds=(
            CertificationFold(train=window(0, 20), validation=window(25, 45), test=window(50, 75)),
            CertificationFold(
                train=window(24, 49), validation=window(54, 76), test=window(81, 106)
            ),
        ),
        holdout=window(112, 137),
        forward=window(143, 168),
        trials=tuple(
            CertificationTrial(code=code, role=role, description=name) for code, role, name in roles
        ),
        required_data=kinds,
        policy=CertificationPolicy(
            horizon=3,
            embargo=2,
            minimum_sessions=20,
            minimum_trades=12,
            minimum_daily_net=0.0003,
            minimum_daily_excess=0.0003,
            minimum_daily_risk_excess=0.0002,
            maximum_drawdown=0.2,
            alpha=0.05,
            block=4,
            resamples=399,
            minimum_neighbor_fraction=0.75,
            maximum_top_trade_fraction=0.25,
            top_trades=2,
            extra_cost_bps=10,
            annual_risk_free=0.01,
            seed=1982,
            objective="incremental_return",
            minimum_drawdown_improvement=0,
            maximum_risk_vol_gap=0.08,
        ),
    )
    windows = gateway.certification_windows(plan)
    expected = tuple(day for days in windows.values() for day in days)
    advantages = {
        "main": 0.0022,
        "simple": 0.0002,
        "risk": 0.0005,
        "neighbor_a": 0.0016,
        "neighbor_b": -0.0001,
        "without_filter": 0.0007,
        "stress": 0.0016,
    }
    trials = {
        code: tuple(
            CertificationDay(
                day=day,
                net=advantage + ((index % 5) - 2) * 0.002,
                turnover=0.12,
                cash_weight=0.18,
                cost_rate=0.0015 if code == "stress" else 0.001,
                requested=100,
                filled=80,
            )
            for index, day in enumerate(expected)
        )
        for code, advantage in advantages.items()
    }
    trades = tuple(
        CertificationTrade(
            entry_day=day,
            exit_day=day,
            net=0.02 if i % 5 else -0.01,
            mfe=0.03,
            mae=0.01,
            net_pnl=180 if i % 5 else -100,
            industry="电子" if i % 2 else "通信",
            regime="结构性行情",
        )
        for i, day in enumerate(expected)
        if i % 3 == 0
    )
    stamps = []
    for days in windows.values():
        decision = datetime.combine(days[0], time(16), CHINA)
        for kind in kinds:
            stamps.append(
                CertificationStamp(
                    kind=kind,
                    locator="合成记录",
                    observation_at=decision - timedelta(hours=1),
                    available_at=decision,
                    ingested_at=decision,
                    decision_at=decision,
                    history="historical",
                    active_from=start if kind == "security_master" else None,
                )
            )
    packet = CertificationSubmission(
        origin="synthetic", trials=trials, trades=trades, stamps=tuple(stamps)
    )
    return plan, packet


def certification_example(gateway: QuantGateway) -> CertificationFinding:
    plan, packet = synthetic_packet(gateway)
    report, identity = gateway.evaluate_certification(plan, packet)
    digest = str(
        stable_hash(
            {
                "fixture": "certification-v1",
                "plan": plan.model_dump(mode="json"),
                "packet": packet.model_dump(mode="json"),
                "source_identity": identity,
            }
        )
    )
    return CertificationFinding(
        origin="synthetic",
        recorded_at=EXAMPLE_TIME,
        input_hash=digest,
        source_identity=identity,
        report=report,
    )
