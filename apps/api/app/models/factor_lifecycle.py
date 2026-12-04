"""私有因子评估证据、适用范围及追加式生命周期记录。"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class FactorStudyEvidence(Base):
    __tablename__ = "factor_study_evidence"
    __table_args__ = (
        UniqueConstraint("owner_subject", "evaluation_id", name="uq_factor_study_owner_evaluation"),
        Index("ix_factor_study_owner_factor", "owner_subject", "definition_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_subject: Mapped[str] = mapped_column(String(100))
    definition_id: Mapped[str] = mapped_column(String(120))
    evaluation_id: Mapped[str] = mapped_column(String(71))
    workspace_key: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FactorLifecycleRecord(Base):
    __tablename__ = "factor_lifecycles"
    __table_args__ = (
        UniqueConstraint("owner_subject", "scope_hash", name="uq_factor_lifecycle_owner_scope"),
        Index("ix_factor_lifecycle_owner_factor", "owner_subject", "definition_id", "updated_at"),
        CheckConstraint("revision >= 1", name="ck_factor_lifecycle_revision"),
        CheckConstraint(
            "stage IN ('candidate','implemented','validated','approved',"
            "'monitoring','paused','deprecated')",
            name="ck_factor_lifecycle_stage",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_subject: Mapped[str] = mapped_column(String(100))
    definition_id: Mapped[str] = mapped_column(String(120))
    scope_hash: Mapped[str] = mapped_column(String(64))
    study_id: Mapped[str] = mapped_column(ForeignKey("factor_study_evidence.id"))
    stage: Mapped[str] = mapped_column(String(16))
    revision: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FactorLifecycleEvent(Base):
    __tablename__ = "factor_lifecycle_events"

    lifecycle_id: Mapped[str] = mapped_column(ForeignKey("factor_lifecycles.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_subject: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(16))
    previous_stage: Mapped[str | None] = mapped_column(String(16))
    stage: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    context: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
