"""宿主保存的有序验证结果引用。"""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ModelComparison(Base):
    __tablename__ = "model_comparisons"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "comparison_hash", name="uq_model_comparison_owner_hash"),
        CheckConstraint(
            "baseline_validation_id <> candidate_validation_id", name="ck_model_comparison_pair"
        ),
        Index("ix_model_comparison_owner_id", "owner_user_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    baseline_validation_id: Mapped[str] = mapped_column(ForeignKey("program_runs.id"))
    candidate_validation_id: Mapped[str] = mapped_column(ForeignKey("program_runs.id"))
    comparison_hash: Mapped[str] = mapped_column(String(71))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
