"""持久化私有研究的冻结方案、原始样本和项目证据来源。"""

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


class AdvantageStudy(Base):
    __tablename__ = "advantage_studies"
    __table_args__ = (
        UniqueConstraint("project_id", "request_key", name="uq_advantage_study_request"),
        ForeignKeyConstraint(
            ["project_id", "evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_advantage_study_evidence",
        ),
        Index("ix_advantage_study_project_created", "project_id", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    plan_hash: Mapped[str] = mapped_column(String(64))
    definition: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    evidence_id: Mapped[str | None] = mapped_column(String(36))
    origin: Mapped[str | None] = mapped_column(String(24))
    packet: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
