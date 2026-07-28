from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RiskCheckCreate(BaseModel):
    portfolio_id: str
    check_type: str = Field(description="风控检查类型，例如 cash_check。")
    market: str
    symbol: str
    side: str
    quantity: int = Field(gt=0)
    price: Decimal
    trade_date: date


class RiskCheckResultRead(BaseModel):
    id: str
    portfolio_id: str
    risk_rule_id: str | None
    check_type: str
    status: str
    severity: str
    subject_type: str
    subject_id: str | None
    evidence: dict[str, Any]
    message: str
    checked_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RiskSnapshotCreate(BaseModel):
    portfolio_id: str
    target_portfolio_id: str | None = None
    account_ids: list[str] = Field(default_factory=list, max_length=20)
    dataset_snapshot_id: str | None = None
    as_of: date
    lookback_days: int = Field(default=252, ge=60, le=756)
    minimum_observations: int = Field(default=120, ge=60, le=756)

    @model_validator(mode="after")
    def validate_window(self) -> "RiskSnapshotCreate":
        if self.minimum_observations > self.lookback_days:
            raise ValueError("最小观测数不能大于回看交易日。")
        return self


class RiskSnapshotRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    target_portfolio_id: str | None
    as_of: date
    window_start: date
    window_end: date
    lookback_days: int
    minimum_observations: int
    observation_count: int
    model_version: str
    status: str
    input_hash: str
    dataset_snapshot_id: str | None
    dataset_release_id: str | None
    dataset_read_mode: str
    dataset_query_summary: dict[str, Any]
    total_equity: Decimal
    annualized_volatility: Decimal
    daily_var_95: Decimal
    daily_expected_shortfall_95: Decimal
    concentration_hhi: Decimal
    factor_model_release_id: str | None
    factor_model_code: str | None
    factor_risk_status: str
    factor_regression_weight_scheme: str | None
    factor_categorical_control_statuses: dict[str, Any]
    factor_categorical_control_schemes: dict[str, Any]
    factor_industry_control_status: str
    factor_industry_classification_scheme: str | None
    factor_return_observation_count: int
    factor_annualized_volatility: Decimal | None
    factor_reference_annualized_volatility: Decimal | None
    factor_explained_variance_ratio: Decimal | None
    specific_risk_model_version: str | None
    specific_risk_status: str
    specific_annualized_volatility: Decimal | None
    modeled_annualized_volatility: Decimal | None
    modeled_explained_variance_ratio: Decimal | None
    portfolio_factor_exposures: dict[str, Any]
    factor_contributions: list[dict[str, Any]]
    specific_contributions: list[dict[str, Any]]
    factor_covariance: dict[str, Any]
    factor_correlation: dict[str, Any]
    holdings: list[dict[str, Any]]
    contributions: list[dict[str, Any]]
    covariance: dict[str, Any]
    correlation: dict[str, Any]
    historical_tail_risk: dict[str, Any]
    forward_scenario_risk: dict[str, Any]
    findings: list[dict[str, Any]]
    data_lineage: dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
