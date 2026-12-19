"""把认证协议与研究证据映射到 WealthQuant 的公开研究接口。"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, TypedDict

from app.domain.strategy_certification import (
    CertificationPlan,
    CertificationReport,
    CertificationSubmission,
    CertificationWindow,
)

if TYPE_CHECKING:
    from wealth_quant.research.studies.opportunities.certification import Fold, Policy, Window


class _Inputs(TypedDict):
    calendar: tuple[date, ...]
    folds: tuple[Fold, ...]
    holdout: Window
    forward: Window
    policy: Policy


def _inputs(plan: CertificationPlan) -> _Inputs:
    from wealth_quant.research.studies.opportunities.certification import Fold, Policy, Window

    def window(row: CertificationWindow) -> Window:
        return Window(row.start, row.end)

    return {
        "calendar": plan.calendar,
        "folds": tuple(
            Fold(window(row.train), window(row.validation), window(row.test)) for row in plan.folds
        ),
        "holdout": window(plan.holdout),
        "forward": window(plan.forward),
        "policy": Policy(**plan.policy.model_dump()),
    }


def windows(plan: CertificationPlan) -> dict[str, tuple[date, ...]]:
    from wealth_quant.research.studies.opportunities.certification import certification_windows

    return certification_windows(**_inputs(plan))


def evaluate(plan: CertificationPlan, submitted: CertificationSubmission) -> CertificationReport:
    from wealth_quant.research.studies.opportunities.certification import (
        Day,
        Stamp,
        Trade,
        Trial,
        evaluate_certification,
    )

    report = evaluate_certification(
        **_inputs(plan),
        trials=tuple(Trial(row.code, row.role) for row in plan.trials),
        data={
            code: tuple(Day(**row.model_dump()) for row in values)
            for code, values in submitted.trials.items()
        },
        trades=tuple(Trade(**row.model_dump()) for row in submitted.trades),
        stamps=tuple(Stamp(**row.model_dump(exclude={"evidence_id"})) for row in submitted.stamps),
        required_data=plan.required_data,
    )
    return CertificationReport.model_validate(asdict(report))


def archive_certification(
    native: dict[str, object],
) -> tuple[
    dict[date, tuple[Decimal, Decimal, Decimal, Decimal, int, int]],
    tuple[tuple[date, date, Decimal, Decimal], ...],
]:
    from wealth_quant.backtest import BacktestResult
    from wealth_quant.research.studies.opportunities.certification import (
        archived_closed_trades,
        archived_daily,
    )

    result = BacktestResult.from_dict(native)
    return archived_daily(result), archived_closed_trades(result)
