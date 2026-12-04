"""只读因子研究快照的目录和正文。"""

from datetime import date

from pydantic import AwareDatetime, BaseModel, Field

from app.api.schemas.factor_correlations import FactorCorrelationRead, MatrixObject
from app.api.schemas.factor_research import FactorResearchRead
from app.application.quant_gateway import FactorPublicationKind


class FactorPublicationScope(BaseModel):
    object_type: MatrixObject
    start: date
    end: date
    symbols: list[str]
    groups: list[str] = Field(default_factory=list)
    group_codes: list[str] = Field(default_factory=list)
    horizon: int | None = None


class FactorPublicationSummary(BaseModel):
    id: str
    kind: FactorPublicationKind
    created_at: AwareDatetime
    subjects: list[str]
    scope: FactorPublicationScope


class FactorMonitoringPublicationRead(BaseModel):
    baseline: str
    observation: str
    changes: dict[str, float | None]
    alerts: list[str]
    versions_changed: bool


class FactorPublicationDetail(FactorPublicationSummary):
    study: FactorResearchRead | None = None
    comparison: FactorCorrelationRead | None = None
    monitoring: FactorMonitoringPublicationRead | None = None
