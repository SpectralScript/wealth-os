"""平台保留的估值回执与 WealthQuant 公开快照。"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PortfolioValuationRecord(Base):
    __tablename__ = "portfolio_valuation_records"
    __table_args__ = (
        UniqueConstraint("account_id", "input_hash", name="uq_portfolio_valuation_input"),
        Index("ix_portfolio_valuation_account_id", "account_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    input_hash: Mapped[str] = mapped_column(String(71))
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    business_input: Mapped[dict[str, object]] = mapped_column(JSON)
    source_identity: Mapped[str] = mapped_column(String(71))
    state: Mapped[dict[str, object]] = mapped_column(JSON)
    valuation: Mapped[dict[str, object]] = mapped_column(JSON)
