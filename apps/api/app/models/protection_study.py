"""保存从已冻结持有研究分出的退出试验和独立重新参与记录。"""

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


class ProtectionStudy(Base):
    __tablename__ = "protection_studies"
    __table_args__ = (
        UniqueConstraint("holding_id", "request_key", name="uq_protection_study_request"),
        ForeignKeyConstraint(
            ["project_id", "evidence_id"],
            ["research_evidence.project_id", "research_evidence.id"],
            name="fk_protection_study_evidence",
        ),
        Index("ix_protection_study_holding_id", "holding_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    holding_id: Mapped[str] = mapped_column(ForeignKey("holding_studies.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    parent_fingerprint: Mapped[str] = mapped_column(String(64))
    definition: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence_id: Mapped[str | None] = mapped_column(String(36))
    origin: Mapped[str | None] = mapped_column(String(24))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    packet: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSON, deferred=True)


class ProtectionReentry(Base):
    __tablename__ = "protection_reentries"
    __table_args__ = (
        UniqueConstraint("protection_id", "case_id", "arm", name="uq_protection_reentry_exit"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    protection_id: Mapped[str] = mapped_column(ForeignKey("protection_studies.id"))
    case_id: Mapped[str] = mapped_column(String(64))
    arm: Mapped[str] = mapped_column(String(64))
    new_study_id: Mapped[str] = mapped_column(ForeignKey("holding_studies.id"))
    evidence_id: Mapped[str] = mapped_column(ForeignKey("research_evidence.id"))
    request_hash: Mapped[str] = mapped_column(String(64))
    definition: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
