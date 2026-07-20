from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base
from app.models.policy import InvestmentPolicy, RiskBudget, RiskSnapshot
from app.models.portfolio import Portfolio
from app.models.rebalance import TargetPortfolio


def new_id() -> str:
    return str(uuid4())


class PortfolioOptimizationRun(Base):
    __tablename__ = "portfolio_optimization_runs"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_portfolio_optimization_runs_user_idempotency",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_target_portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("target_portfolios.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    risk_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("risk_snapshots.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    investment_policy_id: Mapped[str] = mapped_column(
        ForeignKey("investment_policies.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    risk_budget_id: Mapped[str] = mapped_column(
        ForeignKey("risk_budgets.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    adopted_target_portfolio_id: Mapped[str | None] = mapped_column(
        ForeignKey("target_portfolios.id", ondelete="SET NULL"),
        index=True,
    )
    as_of: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    objective: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    solver: Mapped[str] = mapped_column(String(40), nullable=False)
    solver_status: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    decision_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    review_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cash_target_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    max_turnover: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    max_asset_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    l2_gamma: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    account_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    constraints: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    input_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    candidate_weights: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    metrics: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    diagnostics: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    input_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    decision_reason: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
        onupdate=now_china,
        nullable=False,
    )

    portfolio: Mapped[Portfolio] = relationship()
    source_target_portfolio: Mapped[TargetPortfolio] = relationship(
        foreign_keys=[source_target_portfolio_id]
    )
    adopted_target_portfolio: Mapped[TargetPortfolio | None] = relationship(
        foreign_keys=[adopted_target_portfolio_id]
    )
    risk_snapshot: Mapped[RiskSnapshot] = relationship()
    investment_policy: Mapped[InvestmentPolicy] = relationship()
    risk_budget: Mapped[RiskBudget] = relationship()
