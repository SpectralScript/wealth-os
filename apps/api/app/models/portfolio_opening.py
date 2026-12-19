"""真实账户期初事实及历次人工修正。"""

from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PortfolioOpeningFact(Base):
    __tablename__ = "portfolio_opening_facts"
    __table_args__ = (
        UniqueConstraint("account_id", "version", name="uq_portfolio_opening_version"),
        UniqueConstraint("account_id", "request_key", name="uq_portfolio_opening_request"),
        UniqueConstraint("previous_id", name="uq_portfolio_opening_successor"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    previous_id: Mapped[str | None] = mapped_column(ForeignKey("portfolio_opening_facts.id"))
    version: Mapped[int]
    request_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(8))
    effective_on: Mapped[date] = mapped_column(Date)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    facts: Mapped[dict[str, object]] = mapped_column(JSON)


class MethodAllocation(Base):
    """按真实账本快照追加归属版本，不移动资金或修改批次。"""

    __tablename__ = "method_allocations"
    __table_args__ = (
        UniqueConstraint("account_id", "version", name="uq_method_version"),
        UniqueConstraint("account_id", "request_key", name="uq_method_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    version: Mapped[int]
    request_key: Mapped[str] = mapped_column(String(128))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    command: Mapped[dict[str, object]] = mapped_column(JSON)
    snapshot: Mapped[dict[str, object]] = mapped_column(JSON)
