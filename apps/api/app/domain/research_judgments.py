"""人工研究证据及假设版本契约。"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from app.domain.fundamental_research import (
    A2AssessmentRead,
    EarningsEventRead,
    FundamentalPlan,
    FundamentalReview,
    OperatingQualityRead,
)
from app.domain.leading_momentum import LeadingPlan, LeadingReview
from app.domain.market_recovery import RecoveryPlan, RecoveryReview
from app.domain.research_projects import ResearchReferenceRead, ShortText
from app.domain.research_validation import FrozenResearchValidation, ResearchValidationPlan
from app.domain.residual_reversal import ReversalPlan, ReversalReview
from app.domain.sector_rotation import RotationPlan, RotationReview
from app.domain.sentiment_research import SentimentPlan, SentimentReview
from app.domain.strategy_applications import FixedFields

EvidenceDirection = Literal["support", "oppose"]
EvidenceCategory = Literal["fact", "inference", "opinion", "question"]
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
    validation_plan: ResearchValidationPlan | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    fundamental_plan: FundamentalPlan | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    rotation_plan: RotationPlan | None = Field(default=None, exclude_if=lambda value: value is None)

    leading_plan: LeadingPlan | None = Field(default=None, exclude_if=lambda value: value is None)

    recovery_plan: RecoveryPlan | None = Field(default=None, exclude_if=lambda value: value is None)

    reversal_plan: ReversalPlan | None = Field(default=None, exclude_if=lambda value: value is None)

    sentiment_plan: SentimentPlan | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _one_strategy_plan(self) -> Self:
        if (
            sum(
                plan is not None
                for plan in (
                    self.fundamental_plan,
                    self.rotation_plan,
                    self.leading_plan,
                    self.recovery_plan,
                    self.reversal_plan,
                    self.sentiment_plan,
                )
            )
            > 1
        ):
            raise ValueError("每个研究假设版本只登记一种策略方案。")
        return self


class ResearchHypothesisSupersede(ResearchHypothesisCreate):
    basis_evidence_id: UUID
    reason: RequiredText


class ResearchHypothesisFalsify(FixedFields):
    evidence_id: UUID
    reason: RequiredText


class ResearchHypothesisRead(ResearchHypothesisCreate):
    sentiment_plan: SentimentPlan | None = Field(default=None, exclude=True)
    sentiment_review: SentimentReview | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    reversal_plan: ReversalPlan | None = Field(default=None, exclude=True)
    reversal_review: ReversalReview | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    recovery_plan: RecoveryPlan | None = Field(default=None, exclude=True)
    recovery_review: RecoveryReview | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    leading_plan: LeadingPlan | None = Field(default=None, exclude=True)
    leading_review: LeadingReview | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    rotation_plan: RotationPlan | None = Field(default=None, exclude=True)
    rotation_review: RotationReview | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    validation_plan: FrozenResearchValidation | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    fundamental_review: FundamentalReview | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    earnings_event: EarningsEventRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    operating_quality: OperatingQualityRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    earnings_event_key: str | None = Field(default=None, exclude_if=lambda value: value is None)
    industrial_assessment: A2AssessmentRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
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
