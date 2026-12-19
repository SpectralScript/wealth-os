"""策略组合的冻结配置和独立模拟账本。"""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import now_china
from app.db.base import Base
from app.domain.strategy_kernel import Row


class StrategyPortfolio(Base):
    __tablename__ = "strategy_portfolios"
    __table_args__ = (UniqueConstraint("owner", "digest", name="uq_strategy_portfolio_digest"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner: Mapped[str] = mapped_column(ForeignKey("users.id"))
    digest: Mapped[str] = mapped_column(String(64))
    spec: Mapped[Row] = mapped_column(JSON)
    monitor: Mapped[Row | None] = mapped_column(JSON)
    ledger: Mapped[Row] = mapped_column(JSON, deferred=True)
    reviews: Mapped[list[Row]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_china)
    status: Mapped[str] = mapped_column(String(12), default="ready")
    revision: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": revision}
