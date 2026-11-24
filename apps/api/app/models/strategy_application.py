"""策略执行申请保存当次业务计划与固定输入身份。"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StrategyExecutionApplication(Base):
    __tablename__ = "strategy_execution_applications"
    __table_args__ = (
        UniqueConstraint(
            "owner_user_id", "snapshot_hash", name="uq_strategy_application_owner_hash"
        ),
        Index("ix_strategy_application_owner_id", "owner_user_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    strategy_version_id: Mapped[str] = mapped_column(ForeignKey("strategy_versions.id"))
    snapshot_hash: Mapped[str] = mapped_column(String(71))
    plan_json: Mapped[str] = mapped_column(Text)
    snapshot_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
