"""人工研究证据及假设版本契约。"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field, StringConstraints

from app.domain.research_projects import ResearchReferenceRead, ShortText
from app.domain.strategy_applications import FixedFields

EvidenceDirection = Literal["support", "oppose"]
EvidenceCategory = Literal["fact", "inference", "opinion"]
HypothesisStatus = Literal["active", "expired", "falsified", "superseded"]
RequiredText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]
Deadline = Annotated[date, Field(lt=date.max)]
CHINA = ZoneInfo("Asia/Shanghai")


def hypothesis_deadline(expires_on: date) -> datetime:
    return datetime.combine(expires_on + timedelta(days=1), time.min, CHINA).astimezone(UTC)


class ResearchEvidenceCreate(FixedFields):
    reference_id: UUID
    direction: EvidenceDirection
    category: EvidenceCategory
    title: ShortText
    statement: RequiredText
    effective_on: date | None = None


class ResearchEvidenceRead(ResearchEvidenceCreate):
    id: UUID
    created_at: AwareDatetime
    source: ResearchReferenceRead


class ResearchEvidencePage(FixedFields):
    items: list[ResearchEvidenceRead]
    next_cursor: UUID | None


class ResearchHypothesisCreate(FixedFields):
    title: ShortText
    statement: RequiredText
    falsification: RequiredText
    expires_on: Deadline
    basis_evidence_id: UUID | None = None


class ResearchHypothesisSupersede(ResearchHypothesisCreate):
    basis_evidence_id: UUID
    reason: RequiredText


class ResearchHypothesisFalsify(FixedFields):
    evidence_id: UUID
    reason: RequiredText


class ResearchHypothesisRead(ResearchHypothesisCreate):
    id: UUID
    version: int
    predecessor_id: UUID | None
    successor_id: UUID | None
    status: HypothesisStatus
    created_at: AwareDatetime
    expires_at: AwareDatetime
    expired_at: AwareDatetime | None
    disposed_at: AwareDatetime | None
    disposal_evidence_id: UUID | None
    disposal_reason: str | None


class ResearchHypothesisPage(FixedFields):
    items: list[ResearchHypothesisRead]
    next_cursor: UUID | None
