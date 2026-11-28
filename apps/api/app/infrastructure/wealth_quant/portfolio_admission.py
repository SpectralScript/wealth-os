"""将组合模拟研究契约转换为 WealthQuant 公共输入。"""

from dataclasses import asdict

from app.domain.portfolio_admission import AdmissionResult, AdmissionStudyRequest


def assess(request: AdmissionStudyRequest) -> AdmissionResult:
    from wealth_quant.risk.portfolio_admission import (
        Candidate,
        ExposureSlice,
        Policy,
        Position,
        Scenario,
        Session,
        assess_portfolio_admission,
    )

    inputs = request.inputs
    candidate = inputs.candidate
    result = assess_portfolio_admission(
        mode=inputs.mode,
        cutoff=inputs.cutoff,
        opening_cash=inputs.opening_cash,
        available_cash=inputs.available_cash,
        expected_sessions=inputs.expected_sessions,
        positions=tuple(
            Position(
                row.instrument,
                row.value,
                row.sleeve,
                tuple(ExposureSlice(**item.model_dump()) for item in row.slices),
            )
            for row in inputs.positions
        ),
        sessions=tuple(Session(**row.model_dump()) for row in inputs.sessions),
        scenarios=tuple(Scenario(**row.model_dump()) for row in inputs.scenarios),
        policy=Policy(**request.policy.model_dump()),
        candidate=Candidate(
            **candidate.model_dump(exclude={"slices"}),
            slices=tuple(ExposureSlice(**row.model_dump()) for row in candidate.slices),
        )
        if candidate
        else None,
        market_state=inputs.market_state,
    )
    return AdmissionResult.model_validate(asdict(result))
