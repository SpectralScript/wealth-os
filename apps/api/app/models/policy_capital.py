"""按用户保存政策资金研究的冻结输入与计算结果。"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PolicyCapitalSnapshot(Base):
    __tablename__ = "policy_capital_snapshots"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "fingerprint", name="uq_policy_capital_snapshot_input"),
        Index("ix_policy_capital_snapshot_owner_date", "owner_user_id", "as_of", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(16))
    model_version: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(32))
    score: Mapped[float | None]
    fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    packet: Mapped[dict[str, Any]] = mapped_column(JSON, deferred=True)
    report: Mapped[dict[str, Any]] = mapped_column(JSON, deferred=True)
