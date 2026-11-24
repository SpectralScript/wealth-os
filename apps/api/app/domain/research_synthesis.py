"""研究结论和人工事件候选的宿主契约。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator

from app.domain.research_judgments import EvidenceCategory, EvidenceDirection, RequiredText
from app.domain.research_projects import ReferenceState, ShortText
from app.domain.strategy_applications import FixedFields

ReviewDecision = Literal["approved", "rejected"]
EventType = Literal[
    "EARNINGS",
    "ORDER_DEMAND",
    "CAPEX",
    "PRODUCT_TECH",
    "POLICY_REGULATION",
    "FINANCING_MA",
    "GOVERNANCE",
    "LEGAL_RISK",
    "SUPPLY_CHAIN",
]


class ResearchReviewCommand(FixedFields):
    decision: ReviewDecision
    reason: RequiredText


class ResearchReviewRead(ResearchReviewCommand):
    reviewed_at: AwareDatetime
    reviewer_id: UUID | str


class ResearchInvalidation(FixedFields):
    reason: RequiredText


class ResearchEvidenceLocator(FixedFields):
    id: UUID
    title: ShortText
    statement: RequiredText
    direction: EvidenceDirection
    category: EvidenceCategory
    reference_id: UUID
    known_at: AwareDatetime
    source_state: ReferenceState


class ResearchConclusionCreate(FixedFields):
    title: ShortText
    summary: RequiredText
    scope: RequiredText
    invalidation_condition: RequiredText
    hypothesis_id: UUID
    evidence_ids: Annotated[list[UUID], Field(min_length=2, max_length=8)]
    predecessor_id: UUID | None = None

    @field_validator("evidence_ids")
    @classmethod
    def distinct_evidence(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("请勿重复选择研究证据。")
        return value


class ResearchConclusionRead(ResearchConclusionCreate):
    id: UUID
    version: int
    created_at: AwareDatetime
    status: Literal["pending", "approved", "rejected", "superseded", "invalidated"]
    review: ResearchReviewRead | None
    successor_id: UUID | None
    superseded_by_id: UUID | None
    superseded_at: AwareDatetime | None
    invalidated_at: AwareDatetime | None
    invalidation_reason: str | None


class ResearchConclusionDetail(ResearchConclusionRead):
    evidence: list[ResearchEvidenceLocator]
    review_blockers: list[str]


class ResearchConclusionPage(FixedFields):
    items: list[ResearchConclusionRead]
    next_cursor: UUID | None


class ResearchEventCreate(FixedFields):
    title: ShortText
    event_type: EventType
    entities: Annotated[list[ShortText], Field(min_length=1, max_length=8)]
    published_on: date
    fact_ids: Annotated[list[UUID], Field(min_length=1, max_length=6)]
    assessment: RequiredText | None = None

    @field_validator("fact_ids", "entities")
    @classmethod
    def distinct_values[T: (str, UUID)](cls, value: list[T]) -> list[T]:
        if len(value) != len(set(value)):
            raise ValueError("事件对象和来源事实不能重复。")
        return value


class ResearchEventRead(ResearchEventCreate):
    id: UUID
    created_at: AwareDatetime
    available_at: AwareDatetime
    status: Literal["pending", "approved", "rejected"]
    review: ResearchReviewRead | None


class ResearchEventDetail(ResearchEventRead):
    facts: list[ResearchEvidenceLocator]
    review_blockers: list[str]


class ResearchEventPage(FixedFields):
    items: list[ResearchEventRead]
    next_cursor: UUID | None
