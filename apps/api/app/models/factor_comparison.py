"""用户保存的因子筛选视图。"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class FactorComparisonView(Base):
    __tablename__ = "factor_comparison_views"
    __table_args__ = (
        Index("ix_factor_comparison_views_owner_updated", "owner_user_id", "updated_at"),
    )

    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    left_run_id: Mapped[str] = mapped_column(ForeignKey("program_runs.id"), primary_key=True)
    right_run_id: Mapped[str] = mapped_column(ForeignKey("program_runs.id"), primary_key=True)
    left_manifest_hash: Mapped[str] = mapped_column(String(71))
    right_manifest_hash: Mapped[str] = mapped_column(String(71))
    metric_group: Mapped[str] = mapped_column(String(16))
    available_only: Mapped[bool] = mapped_column(Boolean)
    judgment: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(String(1000))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
