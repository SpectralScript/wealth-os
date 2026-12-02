"""富途分钟数据的持久化交易日分片。"""

from datetime import date, datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class FutuMinuteSession(Base):
    __tablename__ = "futu_minute_sessions"

    source_id: Mapped[str] = mapped_column(
        sa.ForeignKey("source_control_connections.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    source_revision: Mapped[int] = mapped_column(primary_key=True)
    stock_id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    trade_date: Mapped[date] = mapped_column(primary_key=True)
    price_basis: Mapped[str] = mapped_column(sa.String(40), primary_key=True, server_default="raw")
    rows: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False)
    live_checked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    history_checked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    history_final: Mapped[bool] = mapped_column(nullable=False, default=False)
