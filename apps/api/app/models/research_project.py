"""项目及外部材料、固定 ProgramRun 的宿主引用。"""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ResearchProject(Base):
    __tablename__ = "research_projects"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "request_key", name="uq_research_project_owner_key"),
        Index("ix_research_project_owner_id", "owner_user_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    title: Mapped[str] = mapped_column(String(160))
    focus: Mapped[str] = mapped_column(String(160))
    question: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    strategy_code: Mapped[str | None] = mapped_column(String(2))
    strategy_instrument_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ResearchReference(Base):
    __tablename__ = "research_references"
    __table_args__ = (
        UniqueConstraint("project_id", "reference_key", name="uq_research_reference_project_key"),
        Index("ix_research_reference_project_id", "project_id", "id", unique=True),
        CheckConstraint(
            "(kind = 'quant' AND run_id IS NOT NULL AND operation IS NOT NULL "
            "AND artifact_hash IS NOT NULL AND uri IS NULL) OR "
            "(kind IN ('zotero','obsidian') AND run_id IS NULL AND operation IS NULL "
            "AND artifact_hash IS NULL AND uri IS NOT NULL)",
            name="ck_research_reference_target",
        ),
        CheckConstraint(
            "state IN ('unverified','available','unavailable','withdrawn')",
            name="ck_research_reference_state",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    reference_key: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(160))
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(12))
    state_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    uri: Mapped[str | None] = mapped_column(String(1600))
    run_id: Mapped[str | None] = mapped_column(ForeignKey("program_runs.id"))
    operation: Mapped[str | None] = mapped_column(String(40))
    artifact_hash: Mapped[str | None] = mapped_column(String(71))
