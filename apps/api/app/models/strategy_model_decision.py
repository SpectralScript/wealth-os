"""保存策略版本的人工模型决定。"""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StrategyModelDecision(Base):
    __tablename__ = "strategy_model_decisions"
    __table_args__ = (
        UniqueConstraint("strategy_version_id", "revision", name="uq_strategy_model_revision"),
        CheckConstraint("revision >= 1", name="ck_strategy_model_revision"),
        CheckConstraint(
            "action IN ('adopt','pause','retire','rollback')", name="ck_strategy_model_action"
        ),
        CheckConstraint("status IN ('active','paused','retired')", name="ck_strategy_model_status"),
        Index("ix_strategy_model_retired_hash", "strategy_version_id", "model_hash", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    strategy_version_id: Mapped[str] = mapped_column(ForeignKey("strategy_versions.id"))
    revision: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(8))
    model_hash: Mapped[str] = mapped_column(String(71))
    binding_json: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
