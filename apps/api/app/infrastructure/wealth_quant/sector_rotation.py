"""适配 WealthQuant 的行业 ETF 模型与公开结果。"""

from dataclasses import asdict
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

    return RotationSnapshot(
        **source.model_dump(exclude={"benchmark", "sectors", "products"}),
        benchmark=RotationBenchmark(**source.benchmark.model_dump()),
        sectors=tuple(RotationSector(**row.model_dump()) for row in source.sectors),
        products=tuple(RotationETF(**row.model_dump()) for row in source.products),
    )


def evaluate_rotation(plan: RotationPlan) -> FrozenRotationStudy:
    from wealth_quant.strategy.sector_rotation import RotationPolicy, evaluate_sector_rotation

    policy = RotationPolicy(**plan.policy.model_dump(exclude_none=True))
    return FrozenRotationStudy(
        plan=plan.model_copy(update={"policy": type(plan.policy).model_validate(asdict(policy))}),
        result=RotationComparisonRead.model_validate(
            asdict(evaluate_sector_rotation(_snapshot(plan.snapshot), policy))
        ),
    )


def replay_rotation(
    study: FrozenRotationStudy, packet: RotationReplayInput, fingerprint: str
) -> RotationReplayRead:
    from wealth_quant.research.etf.execution.sector_rotation import run_sector_rotation_replay
    from wealth_quant.strategy.sector_rotation import VERSION, RotationPolicy

    if study.result.engine_version != VERSION:
        raise ValueError("原研究使用不同版本的轮动规则，请先登记可回放的研究版本。")
    tape = native_etf_tape(packet)
    result = run_sector_rotation_replay(
        packet.sessions,
        tuple(_snapshot(row) for row in packet.snapshots),
        tape.quotes,
        tape.rules,
        policy=RotationPolicy(**study.plan.policy.model_dump(exclude_none=True)),
        execution=tape.cost,
        events=tape.dividends,
        conversions=tape.conversions,
    )
    return RotationReplayRead.model_validate({**asdict(result), "input_fingerprint": fingerprint})
