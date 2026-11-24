"""由投资决策工作区拥有的冻结调整建议引用。"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AdjustmentProposal(Base):
    __tablename__ = "adjustment_proposals"
    __table_args__ = (
        UniqueConstraint("account_id", "input_hash", name="uq_adjustment_proposal_input"),
        Index("ix_adjustment_proposals_account", "account_id", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    risk_id: Mapped[str] = mapped_column(ForeignKey("portfolio_risk_assessments.id"))
    valuation_id: Mapped[str] = mapped_column(ForeignKey("portfolio_valuation_records.id"))
    run_id: Mapped[str] = mapped_column(ForeignKey("program_runs.id"), unique=True)
    input_hash: Mapped[str] = mapped_column(String(71))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
