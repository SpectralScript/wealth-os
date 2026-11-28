"""人工研究结论版本与结构化事件候选。"""

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

_REVIEW = (
    "(decision IS NULL AND reviewed_by IS NULL AND reviewed_at IS NULL AND review_reason IS NULL)"
    " OR (decision IN ('approved','rejected') AND decision IS NOT NULL AND reviewed_by IS NOT NULL"
    " AND reviewed_at IS NOT NULL AND review_reason IS NOT NULL)"
)
_CURRENT_CONCLUSION = text(
    "decision = 'approved' AND superseded_by_id IS NULL AND invalidated_at IS NULL"
)


class ResearchConclusion(Base):
    __tablename__ = "research_conclusions"
    __table_args__ = (
        UniqueConstraint("project_id", "id", name="uq_research_conclusion_project_id"),
        UniqueConstraint("project_id", "request_key", name="uq_research_conclusion_request"),
        UniqueConstraint("predecessor_id", name="uq_research_conclusion_successor"),
        ForeignKeyConstraint(
            ["project_id", "hypothesis_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_research_conclusion_hypothesis",
        ),
        ForeignKeyConstraint(
            ["project_id", "predecessor_id"],
            ["research_conclusions.project_id", "research_conclusions.id"],
            name="fk_research_conclusion_predecessor",
        ),
        ForeignKeyConstraint(
            ["project_id", "superseded_by_id"],
            ["research_conclusions.project_id", "research_conclusions.id"],
            name="fk_research_conclusion_superseded_by",
        ),
        CheckConstraint(_REVIEW, name="ck_research_conclusion_review"),
        Index(
            "uq_research_conclusion_current",
            "project_id",
            "series_id",
            unique=True,
            postgresql_where=_CURRENT_CONCLUSION,
            sqlite_where=_CURRENT_CONCLUSION,
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    series_id: Mapped[str] = mapped_column(String(36))
    version: Mapped[int]
    predecessor_id: Mapped[str | None] = mapped_column(String(36))
    hypothesis_id: Mapped[str] = mapped_column(String(36))
    evidence_ids: Mapped[list[str]] = mapped_column(JSON)
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    invalidation_condition: Mapped[str] = mapped_column(Text)
    evidence_level: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decision: Mapped[str | None] = mapped_column(String(12))
    review_reason: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_by_id: Mapped[str | None] = mapped_column(String(36))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invalidation_reason: Mapped[str | None] = mapped_column(Text)


class ResearchEventCandidate(Base):
    __tablename__ = "research_event_candidates"
    __table_args__ = (
        UniqueConstraint("project_id", "id", name="uq_research_event_project_id"),
        UniqueConstraint("project_id", "request_key", name="uq_research_event_request"),
        CheckConstraint(_REVIEW, name="ck_research_event_review"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(160))
    event_type: Mapped[str] = mapped_column(String(32))
    entities: Mapped[list[str]] = mapped_column(JSON)
    published_on: Mapped[date] = mapped_column(Date)
    fact_ids: Mapped[list[str]] = mapped_column(JSON)
    assessment: Mapped[str | None] = mapped_column(Text)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decision: Mapped[str | None] = mapped_column(String(12))
    review_reason: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
