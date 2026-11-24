"""真实账户的正式人工决定与留痕。"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Decision(Base):
    __tablename__ = "investment_decisions"
    __table_args__ = (
        UniqueConstraint("account_id", "request_key", name="uq_investment_decision_request"),
        Index("ix_investment_decisions_account", "account_id", "confirmed_at", "id"),
        Index(
            "uq_investment_decisions_current_proposal",
            "proposal_id",
            unique=True,
            sqlite_where=text("lifecycle = 'current'"),
            postgresql_where=text("lifecycle = 'current'"),
        ),
        CheckConstraint(
            "lifecycle IN ('current', 'withdrawn', 'superseded')",
            name="investment_decision_lifecycle",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    proposal_id: Mapped[str] = mapped_column(ForeignKey("adjustment_proposals.id"))
    confirmed_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    evidence: Mapped[dict[str, object]] = mapped_column(JSON)
    evidence_hash: Mapped[str] = mapped_column(String(71))
    outcome: Mapped[str] = mapped_column(String(12))
    scenario: Mapped[str | None] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(Text)
    replaces_id: Mapped[str | None] = mapped_column(
        ForeignKey("investment_decisions.id"), unique=True
    )
    lifecycle: Mapped[str] = mapped_column(String(12))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    withdrawal_reason: Mapped[str | None] = mapped_column(Text)
    withdrawal_key: Mapped[str | None] = mapped_column(String(128))
