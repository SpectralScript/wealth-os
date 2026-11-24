"""决定核验结果、复盘与成交行归属。"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DecisionOutcome(Base):
    __tablename__ = "decision_outcomes"
    __table_args__ = (
        UniqueConstraint("account_id", "request_key", name="uq_decision_outcome_request"),
        Index("ix_decision_outcomes_account", "account_id", "recorded_at", "id"),
        Index(
            "uq_decision_outcomes_current",
            "decision_id",
            unique=True,
            sqlite_where=text("superseded_at IS NULL"),
            postgresql_where=text("superseded_at IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    decision_id: Mapped[str] = mapped_column(ForeignKey("investment_decisions.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    evidence: Mapped[dict[str, object]] = mapped_column(JSON)
    evidence_hash: Mapped[str] = mapped_column(String(71))
    assessment: Mapped[str] = mapped_column(Text)
    difference: Mapped[str | None] = mapped_column(Text)
    review: Mapped[str] = mapped_column(Text)
    actions: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    replaces_id: Mapped[str | None] = mapped_column(ForeignKey("decision_outcomes.id"), unique=True)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DecisionOutcomeTrade(Base):
    __tablename__ = "decision_outcome_trades"
    __table_args__ = (
        Index(
            "uq_decision_outcome_active_trade",
            "posting_id",
            "row_number",
            unique=True,
            sqlite_where=text("released_at IS NULL"),
            postgresql_where=text("released_at IS NULL"),
        ),
    )

    outcome_id: Mapped[str] = mapped_column(ForeignKey("decision_outcomes.id"), primary_key=True)
    posting_id: Mapped[str] = mapped_column(
        ForeignKey("external_ledger_postings.id"), primary_key=True
    )
    row_number: Mapped[int] = mapped_column(primary_key=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
