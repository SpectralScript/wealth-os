from datetime import date

from pydantic import BaseModel, ConfigDict, FiniteFloat

from app.infrastructure.wealth_quant.contracts.market import (
    EvidenceUnit,
    PhaseCode,
    PhaseState,
    PhaseStatus,
)


class PricePhaseRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: PhaseCode
    label: str
    short_label: str
    setup: str
    confirmation: str
    holding_limit: int


class PricePhaseEvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    label: str
    value: FiniteFloat
    unit: EvidenceUnit


class PricePhaseEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: PhaseCode
    label: str
    short_label: str
    status: PhaseStatus
    origin_on: date
    resolved_on: date | None
    confirmation_price: FiniteFloat
    invalidation_price: FiniteFloat
    evidence: tuple[PricePhaseEvidenceRead, ...]


class PricePhasePointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    state: PhaseState
    active: PricePhaseEventRead | None
    events: tuple[PricePhaseEventRead, ...]
