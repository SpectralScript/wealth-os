"""账号获准消费的 TuShare 盘后标准输入配置及就绪指针。"""

from datetime import date

from sqlalchemy import JSON, Date, ForeignKey, Integer, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class FactorCloseFeed(Base):
    __tablename__ = "factor_close_feeds"

    owner_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(36), ForeignKey("source_control_connections.id"))
    symbols: Mapped[list[str]] = mapped_column(JSON)
    market_wide: Mapped[bool] = mapped_column(default=False, server_default=false())
    history_days: Mapped[int] = mapped_column(Integer)
    ready_through: Mapped[date | None] = mapped_column(Date)
    sample_start: Mapped[date | None] = mapped_column(Date)
    workspace_key: Mapped[str | None] = mapped_column(String(64))
    source_revision: Mapped[int | None] = mapped_column(Integer)
    versions: Mapped[list[str]] = mapped_column(JSON, default=list)
