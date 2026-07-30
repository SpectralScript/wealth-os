from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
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

if TYPE_CHECKING:
    from app.models.fx_conversion import FxConversionPlan
    from app.models.market import Instrument
    from app.models.order import OrderPlan
    from app.models.policy import InvestmentPolicy, RiskBudget
    from app.models.portfolio import Account, Portfolio
    from app.models.strategy import Strategy, StrategyRun, StrategyVersion


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class TargetPortfolio(Base):
    __tablename__ = "target_portfolios"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "name",
            "version",
            name="uq_target_portfolios_name_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    investment_policy_id: Mapped[str | None] = mapped_column(
        ForeignKey("investment_policies.id", ondelete="RESTRICT"),
        index=True,
    )
    risk_budget_id: Mapped[str | None] = mapped_column(
        ForeignKey("risk_budgets.id", ondelete="RESTRICT"),
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    as_of: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(80), index=True)
    cash_target_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    input_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    portfolio: Mapped[Portfolio] = relationship()
    investment_policy: Mapped[InvestmentPolicy | None] = relationship()
    risk_budget: Mapped[RiskBudget | None] = relationship()
    positions: Mapped[list[TargetPosition]] = relationship(
        back_populates="target_portfolio",
        cascade="all, delete-orphan",
        order_by="TargetPosition.target_weight.desc()",
    )
    proposals: Mapped[list[RebalanceProposal]] = relationship(
        back_populates="target_portfolio",
        cascade="all, delete-orphan",
    )
    strategy_contributions: Mapped[list[TargetStrategyContribution]] = relationship(
        back_populates="target_portfolio",
        cascade="all, delete-orphan",
        order_by="TargetStrategyContribution.contribution_weight.desc()",
    )


class TargetPosition(Base):
    __tablename__ = "target_positions"
    __table_args__ = (
        UniqueConstraint(
            "target_portfolio_id",
            "instrument_id",
            name="uq_target_positions_instrument",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    target_portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("target_portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    currency: Mapped[str | None] = mapped_column(String(8))
    industry: Mapped[str | None] = mapped_column(String(160))
    industry_classification_scheme: Mapped[str | None] = mapped_column(String(80))
    industry_classification_record_id: Mapped[str | None] = mapped_column(
        ForeignKey("instrument_classifications.id", ondelete="RESTRICT"),
        index=True,
    )
    industry_exposures: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    industry_lookthrough: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    target_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    target_portfolio: Mapped[TargetPortfolio] = relationship(back_populates="positions")
    instrument: Mapped[Instrument] = relationship()
    strategy_contributions: Mapped[list[TargetStrategyContribution]] = relationship(
        back_populates="target_position",
        cascade="all, delete-orphan",
        order_by="TargetStrategyContribution.contribution_weight.desc()",
    )
    factor_exposures: Mapped[list[TargetPositionFactorExposure]] = relationship(
        back_populates="target_position",
        cascade="all, delete-orphan",
        order_by="TargetPositionFactorExposure.factor_code.asc()",
    )


class TargetPositionFactorExposure(Base):
    __tablename__ = "target_position_factor_exposures"
    __table_args__ = (
        UniqueConstraint(
            "target_position_id",
            "factor_code",
            name="uq_target_position_factor_exposures_code",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    target_position_id: Mapped[str] = mapped_column(
        ForeignKey("target_positions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    factor_exposure_record_id: Mapped[str] = mapped_column(
        String(36),
        index=True,
        nullable=False,
    )
    factor_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    model_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    # G8 切换前生成的历史记录没有可验证的新平台 Release/Receipt，迁移只回填
    # 能由旧证据证明的字段并保留 NULL；切换后的生产写入必须提供完整证据。
    as_of: Mapped[date | None] = mapped_column(Date, index=True)
    exposure: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    source_hash: Mapped[str | None] = mapped_column(String(64))
    snapshot_id: Mapped[str | None] = mapped_column(String(36))
    release_id: Mapped[str | None] = mapped_column(String(36))
    query_receipt_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    target_position: Mapped[TargetPosition] = relationship(back_populates="factor_exposures")


class TargetStrategyContribution(Base):
    __tablename__ = "target_strategy_contributions"
    __table_args__ = (
        UniqueConstraint(
            "target_position_id",
            "strategy_version_id",
            name="uq_target_strategy_contributions_position_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    target_portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("target_portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    target_position_id: Mapped[str] = mapped_column(
        ForeignKey("target_positions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    strategy_id: Mapped[str] = mapped_column(
        ForeignKey("strategies.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    strategy_version_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_versions.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    strategy_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("strategy_runs.id", ondelete="RESTRICT"),
        index=True,
    )
    strategy_code: Mapped[str] = mapped_column(String(80), nullable=False)
    strategy_version: Mapped[str] = mapped_column(String(40), nullable=False)
    sleeve_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    instrument_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    contribution_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    target_portfolio: Mapped[TargetPortfolio] = relationship(
        back_populates="strategy_contributions"
    )
    target_position: Mapped[TargetPosition] = relationship(back_populates="strategy_contributions")
    strategy: Mapped[Strategy] = relationship()
    strategy_version_ref: Mapped[StrategyVersion] = relationship()
    strategy_run: Mapped[StrategyRun | None] = relationship()


class RebalanceProposal(Base):
    __tablename__ = "rebalance_proposals"
    __table_args__ = (
        UniqueConstraint(
            "target_portfolio_id",
            "account_id",
            "input_hash",
            "generation",
            name="uq_rebalance_proposals_input",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    target_portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("target_portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    investment_policy_id: Mapped[str | None] = mapped_column(
        ForeignKey("investment_policies.id", ondelete="RESTRICT"),
        index=True,
    )
    risk_budget_id: Mapped[str | None] = mapped_column(
        ForeignKey("risk_budgets.id", ondelete="RESTRICT"),
        index=True,
    )
    dataset_snapshot_id: Mapped[str | None] = mapped_column(
        String(36),
        index=True,
    )
    dataset_release_id: Mapped[str | None] = mapped_column(
        String(36),
    )
    dataset_read_mode: Mapped[str] = mapped_column(
        String(40),
        default="data_platform_release",
        nullable=False,
    )
    dataset_query_summary: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    market_state_dataset_refs: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    as_of: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    base_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    review_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    generation: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    min_trade_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    total_equity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    available_cash: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    gross_buy_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    gross_sell_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    estimated_fee_amount: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_slippage_amount: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_net_cash_change: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    current_stress_loss: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        default=Decimal("0"),
        nullable=False,
    )
    target_stress_loss: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        default=Decimal("0"),
        nullable=False,
    )
    max_position_stress_contribution: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_turnover: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    blocking_reason: Mapped[str | None] = mapped_column(Text)
    approval_note: Mapped[str | None] = mapped_column(Text)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    input_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    input_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    portfolio: Mapped[Portfolio] = relationship()
    account: Mapped[Account] = relationship()
    target_portfolio: Mapped[TargetPortfolio] = relationship(back_populates="proposals")
    investment_policy: Mapped[InvestmentPolicy | None] = relationship()
    risk_budget: Mapped[RiskBudget | None] = relationship()
    legs: Mapped[list[RebalanceLeg]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="RebalanceLeg.side.desc(), RebalanceLeg.estimated_amount.desc()",
    )
    adjustments: Mapped[list[RebalanceAdjustment]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="RebalanceAdjustment.version",
    )
    fx_requirements: Mapped[list[RebalanceFxRequirement]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="RebalanceFxRequirement.destination_currency.asc()",
    )


class RebalanceLeg(Base):
    __tablename__ = "rebalance_legs"
    __table_args__ = (
        UniqueConstraint(
            "proposal_id",
            "account_id",
            "instrument_id",
            name="uq_rebalance_legs_account_instrument",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    proposal_id: Mapped[str] = mapped_column(
        ForeignKey("rebalance_proposals.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    order_plan_id: Mapped[str | None] = mapped_column(
        ForeignKey("order_plans.id", ondelete="SET NULL"),
        index=True,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="CNY")
    fx_rate: Mapped[Decimal] = mapped_column(
        Numeric(24, 10),
        nullable=False,
        default=Decimal("1"),
    )
    side: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    current_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    available_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    recommended_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    suggested_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    recommendation_status: Mapped[str] = mapped_column(
        String(40),
        index=True,
        nullable=False,
    )
    recommendation_reason: Mapped[str | None] = mapped_column(Text)
    current_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    target_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    reference_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    current_value: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    target_value: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    delta_value: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    estimated_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    estimated_execution_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_fee: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_fee_breakdown: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    estimated_slippage: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_net_cash_effect: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    execution_constraints: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    lot_size: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    proposal: Mapped[RebalanceProposal] = relationship(back_populates="legs")
    account: Mapped[Account] = relationship()
    instrument: Mapped[Instrument] = relationship()
    order_plan: Mapped[OrderPlan | None] = relationship()


class RebalanceFxRequirement(Base):
    """再平衡执行前必须补足的目标币种现金。"""

    __tablename__ = "rebalance_fx_requirements"
    __table_args__ = (
        UniqueConstraint(
            "proposal_id",
            "destination_currency",
            name="uq_rebalance_fx_requirements_proposal_currency",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    proposal_id: Mapped[str] = mapped_column(
        ForeignKey("rebalance_proposals.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    destination_account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    source_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    destination_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    required_destination_amount: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    estimated_source_sell_amount: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    reference_rate: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    fx_rate_record_id: Mapped[str] = mapped_column(
        String(36),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="required",
    )
    fx_conversion_plan_id: Mapped[str | None] = mapped_column(
        ForeignKey("fx_conversion_plans.id", ondelete="SET NULL"),
        index=True,
        unique=True,
    )
    evidence: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    proposal: Mapped[RebalanceProposal] = relationship(back_populates="fx_requirements")
    fx_conversion_plan: Mapped[FxConversionPlan | None] = relationship(
        foreign_keys=[fx_conversion_plan_id]
    )


class RebalanceAdjustment(Base):
    __tablename__ = "rebalance_adjustments"
    __table_args__ = (
        UniqueConstraint(
            "proposal_id",
            "version",
            name="uq_rebalance_adjustments_proposal_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    proposal_id: Mapped[str] = mapped_column(
        ForeignKey("rebalance_proposals.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    changes: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    created_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    proposal: Mapped[RebalanceProposal] = relationship(back_populates="adjustments")
