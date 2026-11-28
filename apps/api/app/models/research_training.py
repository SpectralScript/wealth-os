"""私有训练案例、盲测判断及训练阶段记录。"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TrainingCase(Base):
    __tablename__ = "training_cases"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "source_key", name="uq_training_case_source"),
        Index("ix_training_case_draw", "owner_user_id", "strategy", "origin", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    source_key: Mapped[str] = mapped_column(String(160))
    strategy: Mapped[str] = mapped_column(String(8))
    origin: Mapped[str] = mapped_column(String(16))
    preview: Mapped[dict[str, Any]] = mapped_column(JSON, deferred=True)
    outcome: Mapped[dict[str, Any]] = mapped_column(JSON, deferred=True)
    source_project_id: Mapped[str | None] = mapped_column(ForeignKey("research_projects.id"))
    source_study_id: Mapped[str | None] = mapped_column(ForeignKey("holding_studies.id"))
    context_evidence_id: Mapped[str | None] = mapped_column(ForeignKey("research_evidence.id"))


class TrainingAttempt(Base):
    __tablename__ = "training_attempts"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "case_id", name="uq_training_attempt_case"),
        UniqueConstraint("owner_user_id", "request_key", name="uq_training_attempt_request"),
        Index("ix_training_attempt_time", "owner_user_id", "started_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    case_id: Mapped[str] = mapped_column(ForeignKey("training_cases.id"))
    requested_strategy: Mapped[str | None] = mapped_column(String(8))
    request_key: Mapped[str] = mapped_column(String(128))
    state: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    judgment: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    judged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(16))
    review: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrainingMilestone(Base):
    __tablename__ = "training_milestones"

    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    track: Mapped[str] = mapped_column(String(16), primary_key=True)
    stage: Mapped[str] = mapped_column(String(16), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
