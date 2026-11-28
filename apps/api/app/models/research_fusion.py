"""持久化私有融合研究、盲测母集与独立判断。"""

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


class FusionStudy(Base):
    __tablename__ = "fusion_studies"
    __table_args__ = (
        UniqueConstraint("project_id", "request_key", name="uq_fusion_study_request"),
        ForeignKeyConstraint(
            ["project_id", "hypothesis_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_fusion_study_hypothesis",
        ),
        ForeignKeyConstraint(
            ["project_id", "result_evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_fusion_study_result_evidence",
        ),
        Index("ix_fusion_study_project_id", "project_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    hypothesis_id: Mapped[str] = mapped_column(String(36))
    request_key: Mapped[str] = mapped_column(String(128))
    plan_hash: Mapped[str] = mapped_column(String(64))
    plan: Mapped[dict[str, Any]] = mapped_column(JSON)
    hypothesis_title: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result_evidence_id: Mapped[str | None] = mapped_column(String(36))
    result_origin: Mapped[str | None] = mapped_column(String(24))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    packet: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)


class FusionCase(Base):
    __tablename__ = "fusion_cases"

    study_id: Mapped[str] = mapped_column(ForeignKey("fusion_studies.id"), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("research_evidence.id"))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    judgment: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
