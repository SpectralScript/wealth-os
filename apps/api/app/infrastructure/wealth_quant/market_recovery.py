"""将固定证据投影为 WealthQuant 的宽基和行业修复研究。"""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import TYPE_CHECKING

from app.domain.market_recovery import (
    FrozenRecoveryStudy,
    RecoveryAssessmentRead,
    RecoveryBarInput,
    RecoveryPlan,
    RecoveryPolicyInput,
    RecoverySnapshotInput,
)
from app.domain.market_recovery_replay import RecoveryReplayInput, RecoveryReplayRead
from app.infrastructure.wealth_quant.etf_replay import native_etf_tape

if TYPE_CHECKING:
    from wealth_quant.strategy.market_recovery.contracts import RecoveryBar, RecoverySnapshot


def _bar(row: RecoveryBarInput) -> RecoveryBar:
    from wealth_quant.strategy.market_recovery.contracts import (
        RecoveryBar,
        RecoveryCounts,
        RecoveryMarketObservation,
        RecoveryProductObservation,
    )

    return RecoveryBar(
        **row.model_dump(exclude={"counts", "market", "etfs"}),
        counts=RecoveryCounts(**row.counts.model_dump()) if row.counts else None,
        market=RecoveryMarketObservation(**row.market.model_dump()) if row.market else None,
        etfs=tuple(RecoveryProductObservation(**etf.model_dump()) for etf in row.etfs),
    )


def _snapshot(source: RecoverySnapshotInput) -> RecoverySnapshot:
    from wealth_quant.strategy.market_recovery.contracts import (
        RecoveryConstituents,
        RecoveryInstrument,
        RecoverySnapshot,
    )

    return RecoverySnapshot(
        **source.model_dump(exclude={"bars", "products", "constituents"}),
        bars=tuple(_bar(row) for row in source.bars),
        products=tuple(RecoveryInstrument(**row.model_dump()) for row in source.products),
        constituents=tuple(RecoveryConstituents(**row.model_dump()) for row in source.constituents),
    )


def evaluate_recovery(plan: RecoveryPlan) -> FrozenRecoveryStudy:
    from wealth_quant.strategy.market_recovery import assess_recovery
    from wealth_quant.strategy.market_recovery.contracts import RecoveryPolicy

    policy = RecoveryPolicy(**plan.policy.model_dump(exclude_none=True))
    result = assess_recovery(_snapshot(plan.snapshot), policy)
    return FrozenRecoveryStudy(
        plan=plan.model_copy(update={"policy": RecoveryPolicyInput.model_validate(asdict(policy))}),
        result=RecoveryAssessmentRead.model_validate(asdict(result)),
    )


def replay_recovery(
    study: FrozenRecoveryStudy, packet: RecoveryReplayInput, fingerprint: str
) -> RecoveryReplayRead:
    from wealth_quant.research.etf.execution.market_recovery import (
        RecoveryReplayInput as NativeReplayInput,
    )
    from wealth_quant.research.etf.execution.market_recovery import run_recovery_replay
    from wealth_quant.strategy.market_recovery.contracts import RecoveryConstituents, RecoveryPolicy

    tape = native_etf_tape(packet)
    cost = replace(
        tape.cost,
        participation=packet.effective_participation(study.plan.policy.profile),
    )
    result = run_recovery_replay(
        _snapshot(study.plan.snapshot),
        RecoveryPolicy(**study.plan.policy.model_dump(exclude_none=True)),
        study.result.engine_version,
        NativeReplayInput(
            packet.as_of,
            packet.followup_sessions,
            tuple(_bar(row) for row in packet.bars),
            tuple(RecoveryConstituents(**row.model_dump()) for row in packet.constituents),
            tape.quotes,
            tape.rules,
            tape.dividends,
            tape.conversions,
            cost,
        ),
    )
    return RecoveryReplayRead.model_validate({**asdict(result), "input_fingerprint": fingerprint})
