"""平台的冻结风险业务记录及追加式限期人工例外。"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PortfolioRiskAssessment(Base):
    __tablename__ = "portfolio_risk_assessments"
    __table_args__ = (
        UniqueConstraint("account_id", "input_hash", name="uq_portfolio_risk_input"),
        Index("ix_portfolio_risk_account", "account_id", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    valuation_id: Mapped[str] = mapped_column(ForeignKey("portfolio_valuation_records.id"))
    program_run_id: Mapped[str | None] = mapped_column(ForeignKey("program_runs.id"), unique=True)
    input_hash: Mapped[str] = mapped_column(String(71))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    inputs: Mapped[dict[str, object]] = mapped_column(JSON)


class PortfolioRiskException(Base):
    __tablename__ = "portfolio_risk_exceptions"
    __table_args__ = (
        UniqueConstraint("assessment_id", "request_key", name="uq_portfolio_risk_exception_key"),
        Index("ix_portfolio_risk_exception_assessment", "assessment_id", "approved_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("portfolio_risk_assessments.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    result_hash: Mapped[str] = mapped_column(String(71))
    approved_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_days: Mapped[int]
    reason: Mapped[str] = mapped_column(Text)
