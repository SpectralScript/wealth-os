"""只读冻结估值，登记可导出的组合模拟输入及结果身份。"""

from decimal import Decimal

from app.application.portfolio_opening import OpeningConflict
from app.application.portfolio_risk import PortfolioRisks
from app.core.canonical import stable_hash
from app.domain.portfolio_admission import (
    AdmissionBase,
    AdmissionPosition,
    AdmissionStudyRead,
    AdmissionStudyRequest,
    AdmissionValuationSeed,
)


def valuation_seed(service: PortfolioRisks, reference: AdmissionBase) -> AdmissionValuationSeed:
    valuation = service.valuations.get(
        reference.portfolio_id, reference.account_id, reference.valuation_id
    )
    return AdmissionValuationSeed(
        reference=reference,
        valuation_hash=valuation.valuation_hash,
        cutoff=valuation.valued_at,
        opening_cash=Decimal(valuation.valuation.cash),
        available_cash=service.valuations.confirmed_available_cash(valuation),
        positions=tuple(
            AdmissionPosition(instrument=instrument, value=Decimal(value), sleeve="UNCLASSIFIED")
            for instrument, value in sorted(valuation.valuation.market_values.items())
            if Decimal(value) > 0
        ),
        symbols={row.instrument_id: row.symbol for row in valuation.business_input.price.prices},
    )


def evaluate_admission(
    service: PortfolioRisks, command: AdmissionStudyRequest
) -> AdmissionStudyRead:
    inputs = command.inputs
    valuation_hash = None
    if command.valuation is not None and command.origin == "frozen_valuation":
        base = valuation_seed(service, command.valuation)
        valuation_hash = base.valuation_hash
        supplied = {row.instrument: row for row in inputs.positions}
        expected = {row.instrument: row.value for row in base.positions}
        if (
            len(supplied) != len(inputs.positions)
            or {code: row.value for code, row in supplied.items()} != expected
            or inputs.opening_cash != base.opening_cash
            or inputs.available_cash != base.available_cash
            or inputs.cutoff != base.cutoff
        ):
            raise OpeningConflict("观察时点、证券市值及可用现金须与本人固定估值一致。")
    elif command.valuation or command.origin == "frozen_valuation":
        raise OpeningConflict("固定估值研究须同时指定来源和估值记录。")
    result, source = service.gateway.assess_portfolio_admission(command)
    digest = str(
        stable_hash(
            {
                "model_version": result.model_version,
                "source": source.model_dump(),
                "request": command.model_dump(),
                "valuation_hash": valuation_hash,
            }
        )
    )
    return AdmissionStudyRead(
        request=command,
        valuation_hash=valuation_hash,
        input_hash=digest,
        result=result,
        source=source,
    )
