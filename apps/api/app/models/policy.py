from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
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
    from app.models.market import Instrument
    from app.models.portfolio import Portfolio


def new_id() -> str:
    return str(uuid4())


class InvestmentPolicy(Base):
    __tablename__ = "investment_policies"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "version",
            name="uq_investment_policies_portfolio_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    allowed_markets: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    min_cash_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    max_cash_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    max_position_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    max_turnover: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    min_trade_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    benchmark_instrument_id: Mapped[str | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
    )
    benchmark_market: Mapped[str | None] = mapped_column(String(16))
    benchmark_symbol: Mapped[str | None] = mapped_column(String(40))
    transaction_costs: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    rationale: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
        onupdate=now_china,
    )

    portfolio: Mapped[Portfolio] = relationship()
    benchmark_instrument: Mapped[Instrument | None] = relationship()


class RiskBudget(Base):
    __tablename__ = "risk_budgets"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "version",
            name="uq_risk_budgets_portfolio_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    max_portfolio_stress_loss: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        nullable=False,
    )
    max_position_stress_contribution: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        nullable=False,
    )
    enforce_covariance_risk: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    max_annualized_volatility: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        default=Decimal("0.30"),
        nullable=False,
    )
    max_daily_var_ratio: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        default=Decimal("0.03"),
        nullable=False,
    )
    max_concentration_hhi: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        default=Decimal("0.30"),
        nullable=False,
    )
    enforce_exposure_limits: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    max_industry_weight: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        default=Decimal("0.40"),
        nullable=False,
    )
    max_currency_weight: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        default=Decimal("1"),
        nullable=False,
    )
    industry_classification_scheme: Mapped[str] = mapped_column(
        String(80),
        default="TUSHARE_INDUSTRY",
        nullable=False,
    )
    enforce_factor_limits: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    factor_model_code: Mapped[str] = mapped_column(
        String(80),
        default="WEALTHQUANT_STYLE_RISK_V2",
        nullable=False,
    )
    factor_exposure_max_age_days: Mapped[int] = mapped_column(
        Integer,
        default=7,
        nullable=False,
    )
    factor_limits: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=lambda: [
            {
                "factor_code": "realized_volatility_60d",
                "minimum": None,
                "maximum": "0.50",
            },
            {
                "factor_code": "momentum_12_1",
                "minimum": "-0.20",
                "maximum": None,
            },
            {
                "factor_code": "market_beta_252d",
                "minimum": None,
                "maximum": "1.30",
            },
        ],
        nullable=False,
    )
    enforce_liquidity: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    liquidity_lookback_days: Mapped[int] = mapped_column(
        Integer,
        default=20,
        nullable=False,
    )
    max_daily_participation: Mapped[Decimal] = mapped_column(
        Numeric(12, 8),
        default=Decimal("0.10"),
        nullable=False,
    )
    max_position_exit_days: Mapped[Decimal] = mapped_column(
        Numeric(12, 4),
        default=Decimal("5"),
        nullable=False,
    )
    market_shocks: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    rationale: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
        onupdate=now_china,
    )

    portfolio: Mapped[Portfolio] = relationship()


class RiskSnapshot(Base):
    __tablename__ = "risk_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "as_of",
            "model_version",
            "input_hash",
            name="uq_risk_snapshots_portfolio_input",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    target_portfolio_id: Mapped[str | None] = mapped_column(
        ForeignKey("target_portfolios.id", ondelete="SET NULL"),
        index=True,
    )
    as_of: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    window_start: Mapped[date] = mapped_column(Date, nullable=False)
    window_end: Mapped[date] = mapped_column(Date, nullable=False)
    lookback_days: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_observations: Mapped[int] = mapped_column(Integer, nullable=False)
    observation_count: Mapped[int] = mapped_column(Integer, nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    dataset_snapshot_id: Mapped[str | None] = mapped_column(
        ForeignKey("dataset_snapshots.id", ondelete="RESTRICT"),
        index=True,
    )
    dataset_release_id: Mapped[str | None] = mapped_column(
        ForeignKey("dataset_releases.id", ondelete="RESTRICT"),
    )
    dataset_read_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="legacy_hot_projection",
    )
    dataset_query_summary: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    total_equity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    annualized_volatility: Mapped[Decimal] = mapped_column(
        Numeric(18, 10),
        nullable=False,
    )
    daily_var_95: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    daily_expected_shortfall_95: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    concentration_hhi: Mapped[Decimal] = mapped_column(
        Numeric(18, 10),
        nullable=False,
    )
    factor_model_release_id: Mapped[str | None] = mapped_column(
        ForeignKey("factor_model_releases.id", ondelete="SET NULL"),
        index=True,
    )
    factor_model_code: Mapped[str | None] = mapped_column(
        String(80),
        index=True,
    )
    factor_risk_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="not_applicable",
    )
    factor_regression_weight_scheme: Mapped[str | None] = mapped_column(String(120))
    factor_categorical_control_statuses: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    factor_categorical_control_schemes: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    factor_industry_control_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="not_applicable",
    )
    factor_industry_classification_scheme: Mapped[str | None] = mapped_column(String(80))
    factor_return_observation_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    factor_annualized_volatility: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 10),
    )
    factor_reference_annualized_volatility: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 10),
    )
    factor_explained_variance_ratio: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 10),
    )
    specific_risk_model_version: Mapped[str | None] = mapped_column(String(80))
    specific_risk_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="not_applicable",
    )
    specific_annualized_volatility: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 10),
    )
    modeled_annualized_volatility: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 10),
    )
    modeled_explained_variance_ratio: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 10),
    )
    portfolio_factor_exposures: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    factor_contributions: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    specific_contributions: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    factor_covariance: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    factor_correlation: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    holdings: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    contributions: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    covariance: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    correlation: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    historical_tail_risk: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    forward_scenario_risk: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    findings: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    data_lineage: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
    )

    portfolio: Mapped[Portfolio] = relationship()
