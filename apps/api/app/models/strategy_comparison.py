"""本人的固定策略比较人工复核。"""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StrategyComparisonReview(Base):
    __tablename__ = "strategy_comparison_reviews"
    __table_args__ = (
        CheckConstraint("decision IN ('adopt', 'reject', 'watch')", name="decision_allowed"),
        CheckConstraint("revision >= 1", name="revision_positive"),
    )

    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    baseline_run_id: Mapped[str] = mapped_column(ForeignKey("program_runs.id"), primary_key=True)
    variant_run_id: Mapped[str] = mapped_column(ForeignKey("program_runs.id"), primary_key=True)
    comparison_hash: Mapped[str] = mapped_column(String(71))
    decision: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(1000))
    revision: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
