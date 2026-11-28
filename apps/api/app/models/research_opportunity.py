"""保存不可改写的原始证据卡、处置历史和日常研究记录。"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

_ACTIVE = text("holds_paper_slot")


class ResearchOpportunity(Base):
    __tablename__ = "research_opportunities"
    __table_args__ = (
        UniqueConstraint("project_id", "request_key", name="uq_opportunity_request"),
        UniqueConstraint(
            "project_id",
            "hypothesis_id",
            "instrument_id",
            name="uq_opportunity_hypothesis_instrument",
        ),
        UniqueConstraint(
            "owner_user_id", "paper_entry_identity", name="uq_opportunity_paper_entry"
        ),
        ForeignKeyConstraint(
            ["project_id", "hypothesis_id"],
            ["research_hypotheses.project_id", "research_hypotheses.id"],
            name="fk_opportunity_hypothesis",
        ),
        Index("ix_opportunity_owner_time", "owner_user_id", "updated_at", "id"),
        Index(
            "uq_opportunity_active_paper",
            "owner_user_id",
            "instrument_id",
            unique=True,
            postgresql_where=_ACTIVE,
            sqlite_where=_ACTIVE,
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id"))
    hypothesis_id: Mapped[str] = mapped_column(String(36))
    instrument_id: Mapped[str] = mapped_column(ForeignKey("instruments.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(71))
    original: Mapped[dict[str, Any]] = mapped_column(JSON)
    headline: Mapped[str] = mapped_column(String(160))
    symbol: Mapped[str] = mapped_column(String(16))
    primary: Mapped[str] = mapped_column(String(8))
    state: Mapped[str] = mapped_column(String(16))
    revision: Mapped[int]
    holds_paper_slot: Mapped[bool]
    paper_entry_identity: Mapped[str | None] = mapped_column(String(160))
    links: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ResearchOpportunityEvent(Base):
    __tablename__ = "research_opportunity_events"
    __table_args__ = (
        UniqueConstraint("opportunity_id", "request_key", name="uq_opportunity_event_key"),
    )

    opportunity_id: Mapped[str] = mapped_column(
        ForeignKey("research_opportunities.id"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(primary_key=True)
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(71))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class ResearchRoutineEntry(Base):
    __tablename__ = "research_routine_entries"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "request_key", name="uq_research_routine_request"),
        Index(
            "ix_research_routine_period", "owner_user_id", "phase", "period_start", "recorded_at"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(71))
    phase: Mapped[str] = mapped_column(String(16))
    period_start: Mapped[date]
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
