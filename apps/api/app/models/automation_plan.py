"""周期计算计划的宿主业务身份与人工启停修订。"""

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.schema import UniqueConstraint

from app.db.base import Base


class AutomationPlan(Base):
    __tablename__ = "automation_plans"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "spec_hash", name="uq_automation_plan_owner_spec"),
        Index("ix_automation_plan_owner_id", "owner_user_id", "id"),
        Index("ix_automation_plans_due", "enabled", "next_review_at"),
        CheckConstraint("revision >= 1", name="ck_automation_plan_revision"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    application_id: Mapped[str] = mapped_column(ForeignKey("strategy_execution_applications.id"))
    strategy_version_id: Mapped[str] = mapped_column(ForeignKey("strategy_versions.id"))
    application_hash: Mapped[str] = mapped_column(String(71))
    spec_hash: Mapped[str] = mapped_column(String(71))
    spec_json: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean)
    revision: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AutomationOccurrence(Base):
    __tablename__ = "automation_occurrences"
    __table_args__ = (
        UniqueConstraint("plan_id", "scheduled_date", name="uq_automation_occurrence_plan_date"),
        CheckConstraint(
            "phase IN ('waiting','skipped','missed','submitted')",
            name="ck_automation_occurrence_phase",
        ),
        CheckConstraint(
            "(phase = 'submitted' AND run_id IS NOT NULL AND submitted_at IS NOT NULL "
            "AND execution_revision IS NOT NULL AND mode IN ('scheduled','backfill')) OR "
            "(phase <> 'submitted' AND run_id IS NULL AND submitted_at IS NULL "
            "AND execution_revision IS NULL AND mode IS NULL)",
            name="ck_automation_occurrence_submission",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("automation_plans.id"))
    plan_revision: Mapped[int] = mapped_column(Integer)
    scheduled_date: Mapped[date] = mapped_column(Date)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    phase: Mapped[str] = mapped_column(String(12))
    outcome: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(String(500))
    calendar_query_hash: Mapped[str | None] = mapped_column(String(71))
    missed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    missed_outcome: Mapped[str | None] = mapped_column(String(40))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    execution_revision: Mapped[int | None] = mapped_column(Integer)
    mode: Mapped[str | None] = mapped_column(String(12))
    run_id: Mapped[str | None] = mapped_column(ForeignKey("program_runs.id"), unique=True)
