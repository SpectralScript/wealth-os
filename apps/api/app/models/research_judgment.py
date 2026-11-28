"""私有研究项目的结构化证据和假设版本事实。"""

from datetime import date, datetime
from typing import Any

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
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ResearchEvidence(Base):
    __tablename__ = "research_evidence"
    __table_args__ = (
        UniqueConstraint("project_id", "id", name="uq_research_evidence_project_id"),
        UniqueConstraint("project_id", "request_key", name="uq_research_evidence_request"),
        ForeignKeyConstraint(
            ["project_id", "reference_id"],
            ["research_references.project_id", "research_references.id"],
            name="fk_research_evidence_reference",
        ),
        CheckConstraint("direction IN ('support','oppose')", name="ck_research_evidence_direction"),
        CheckConstraint(
            "category IN ('fact','inference','opinion','question')",
            name="ck_research_evidence_category",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    reference_id: Mapped[str] = mapped_column(String(36))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    direction: Mapped[str] = mapped_column(String(12))
    category: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(160))
    statement: Mapped[str] = mapped_column(Text)
    effective_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ResearchHypothesis(Base):
    __tablename__ = "research_hypotheses"
    __table_args__ = (
        UniqueConstraint("project_id", "id", name="uq_research_hypothesis_project_id"),
        UniqueConstraint("project_id", "request_key", name="uq_research_hypothesis_request"),
        UniqueConstraint("predecessor_id", name="uq_research_hypothesis_successor"),
        ForeignKeyConstraint(
            ["project_id", "predecessor_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_research_hypothesis_predecessor",
        ),
        ForeignKeyConstraint(
            ["project_id", "basis_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_research_hypothesis_basis",
        ),
        ForeignKeyConstraint(
            ["project_id", "disposal_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_research_hypothesis_disposal_evidence",
        ),
        CheckConstraint(
            "(version = 1 AND predecessor_id IS NULL) OR "
            "(version > 1 AND predecessor_id IS NOT NULL)",
            name="ck_research_hypothesis_version",
        ),
        CheckConstraint(
            "(disposition IS NULL AND disposed_at IS NULL AND disposal_reason IS NULL "
            "AND disposal_evidence_id IS NULL) OR "
            "(disposition IS NOT NULL AND disposition IN ('falsified','superseded') "
            "AND disposed_at IS NOT NULL AND disposal_reason IS NOT NULL "
            "AND disposal_evidence_id IS NOT NULL)",
            name="ck_research_hypothesis_disposition",
        ),
        Index("ix_research_hypothesis_project_predecessor", "project_id", "predecessor_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    version: Mapped[int]
    predecessor_id: Mapped[str | None] = mapped_column(String(36))
    title: Mapped[str] = mapped_column(String(160))
    statement: Mapped[str] = mapped_column(Text)
    falsification: Mapped[str] = mapped_column(Text)
    expires_on: Mapped[date] = mapped_column(Date)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    basis_evidence_id: Mapped[str | None] = mapped_column(String(36))
    validation_plan: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    fundamental_research: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    rotation_research: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    rotation_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    leading_research: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    leading_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    recovery_research: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    recovery_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    reversal_research: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    reversal_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    sentiment_research: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    sentiment_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    disposition: Mapped[str | None] = mapped_column(String(12))
    disposed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disposal_evidence_id: Mapped[str | None] = mapped_column(String(36))
    disposal_reason: Mapped[str | None] = mapped_column(Text)
