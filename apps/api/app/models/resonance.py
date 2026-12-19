"""每次启动独立留档。活动键唯一，停止后的历史不可重写。"""

from datetime import date, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import now_china
from app.db.base import Base


class ResonanceRun(Base):
    __tablename__ = "resonance_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    mode: Mapped[str] = mapped_column(String(12))
    strategy: Mapped[str] = mapped_column(String(48))
    active_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    account_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_china)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_china, onupdate=now_china
    )
    admission: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    state: Mapped[dict[str, Any]] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}

    __table_args__ = (
        Index(
            "uq_resonance_active_account",
            "account_id",
            unique=True,
            postgresql_where=text("active_key IS NOT NULL"),
            sqlite_where=text("active_key IS NOT NULL"),
        ),
    )


class ResonanceReplayDay(Base):
    __tablename__ = "resonance_replay_days"
    source: Mapped[str] = mapped_column(String(64), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    payload: Mapped[bytes]
