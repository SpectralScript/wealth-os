"""适配 WealthQuant 的行业 ETF 模型与公开结果。"""

from dataclasses import asdict, replace
from typing import TYPE_CHECKING

from app.domain.sector_rotation import (
    FrozenRotationStudy,
    RotationComparisonRead,
    RotationPlan,
    RotationSnapshotInput,
)
from app.domain.sector_rotation_replay import RotationReplayInput, RotationReplayRead
from app.infrastructure.wealth_quant.etf_replay import native_etf_tape

if TYPE_CHECKING:
    from wealth_quant.strategy.sector_rotation import RotationSnapshot


def _snapshot(source: RotationSnapshotInput) -> "RotationSnapshot":
    from wealth_quant.strategy.sector_rotation import (
        RotationBenchmark,
        RotationETF,
        RotationSector,
        RotationSnapshot,
    )
    from wealth_quant.strategy.sector_rotation_core import RotationExposurePair, RotationMarketPoint
    from wealth_quant.strategy.sector_rotation_prices import RotationIndexBar, RotationIndexSource

    return RotationSnapshot(
        **source.model_dump(
            exclude={
                "benchmark",
                "sectors",
                "products",
                "market_window",
                "exposure_pairs",
                "index_sources",
            }
        ),
        benchmark=RotationBenchmark(**source.benchmark.model_dump()),
        sectors=tuple(RotationSector(**row.model_dump()) for row in source.sectors),
        products=tuple(RotationETF(**row.model_dump()) for row in source.products),
        market_window=tuple(
            RotationMarketPoint(**row.model_dump()) for row in source.market_window
        ),
        exposure_pairs=tuple(
            RotationExposurePair(**row.model_dump()) for row in source.exposure_pairs
        ),
        index_sources=tuple(
            RotationIndexSource(
                row.code,
                row.source_version,
                tuple(RotationIndexBar(**bar.model_dump()) for bar in row.bars),
            )
            for row in source.index_sources
        ),
    )


def evaluate_rotation(plan: RotationPlan) -> FrozenRotationStudy:
    from wealth_quant.strategy.sector_rotation import RotationPolicy, evaluate_sector_rotation

    policy = RotationPolicy(**plan.policy.model_dump(exclude_none=True))
    if plan.primary_version not in policy.versions:
        raise ValueError("双日市场过滤和敞口去重方案需要使用行业轮动核心口径。")
    return FrozenRotationStudy(
        plan=plan.model_copy(update={"policy": type(plan.policy).model_validate(asdict(policy))}),
        result=RotationComparisonRead.model_validate(
            asdict(evaluate_sector_rotation(_snapshot(plan.snapshot), policy))
        ),
    )


def replay_rotation(
    study: FrozenRotationStudy, packet: RotationReplayInput, fingerprint: str
) -> RotationReplayRead:
    from wealth_quant.research.etf.execution.sector_rotation import (
        CORE_REPLAY_POLICY,
        run_sector_rotation_replay,
    )
    from wealth_quant.strategy.sector_rotation import RotationPolicy

    policy = RotationPolicy(**study.plan.policy.model_dump(exclude_none=True))
    if study.result.engine_version != policy.engine_version:
        raise ValueError("原研究使用不同版本的轮动规则，请先登记可回放的研究版本。")
    tape = native_etf_tape(packet)
    cost = (
        replace(tape.cost, slippage_bps=CORE_REPLAY_POLICY.slippage_bps)
        if policy.profile == "b_core" and "slippage_bps" not in packet.cost.model_fields_set
        else tape.cost
    )
    result = run_sector_rotation_replay(
        packet.sessions,
        tuple(_snapshot(row) for row in packet.snapshots),
        tape.quotes,
        tape.rules,
        policy=policy,
        execution=cost,
        events=tape.dividends,
        conversions=tape.conversions,
    )
    return RotationReplayRead.model_validate({**asdict(result), "input_fingerprint": fingerprint})
