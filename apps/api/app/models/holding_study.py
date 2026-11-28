"""保存研究方案、候选快照和受来源约束的持有回放。"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class HoldingStudy(Base):
    __tablename__ = "holding_studies"
    __table_args__ = (
        UniqueConstraint("project_id", "request_key", name="uq_holding_study_request"),
        ForeignKeyConstraint(
            ["project_id", "hypothesis_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_holding_study_hypothesis",
        ),
        ForeignKeyConstraint(
            ["project_id", "cohort_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_holding_study_cohort",
        ),
        ForeignKeyConstraint(
            ["project_id", "result_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_holding_study_result",
        ),
        Index("ix_holding_study_project_id", "project_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    hypothesis_id: Mapped[str] = mapped_column(String(36))
    hypothesis_title: Mapped[str] = mapped_column(String(160))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    definition: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    candidate_count: Mapped[int]
    cohort_frozen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cohort_evidence_id: Mapped[str | None] = mapped_column(String(36))
    cohort: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    result_evidence_id: Mapped[str | None] = mapped_column(String(36))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    origin: Mapped[str | None] = mapped_column(String(24))
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    packet: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)


class HoldingObservation(Base):
    __tablename__ = "holding_observations"
    __table_args__ = (
        UniqueConstraint("holding_id", "fingerprint", name="uq_holding_observation_fingerprint"),
    )

    holding_id: Mapped[str] = mapped_column(ForeignKey("holding_studies.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("research_evidence.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    packet: Mapped[dict[str, Any]] = mapped_column(JSON, deferred=True)
    report: Mapped[dict[str, Any]] = mapped_column(JSON, deferred=True)
