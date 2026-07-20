from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

BrokerScopeType = Literal["global", "portfolio", "adapter"]
BrokerSwitchCode = Literal["emergency_stop"]
BrokerSelector = Literal["*", "simulated", "paper", "live"]
BrokerEnvironmentSelector = Literal["*", "sandbox", "production"]
BrokerOrderEventType = Literal[
    "accepted",
    "status",
    "partial_fill",
    "filled",
    "canceled",
    "rejected",
]


class BrokerConnectionRead(BaseModel):
    id: str
    broker_type: str
    environment: str
    display_name: str
    status: str
    capabilities: dict[str, object]
    last_synced_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerCredentialWrite(BaseModel):
    key_name: str = Field(
        min_length=1,
        max_length=80,
        pattern=r"^[A-Za-z][A-Za-z0-9_.-]{0,79}$",
    )
    secret_value: SecretStr = Field(min_length=1, max_length=4096)


class BrokerCredentialRead(BaseModel):
    id: str
    connection_id: str
    key_name: str
    secret_hint: str
    status: str
    encryption_version: str
    key_version: str | None
    secret_version: int
    rotated_at: datetime | None
    rewrapped_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerCredentialRewrapRead(BaseModel):
    rewrapped_count: int
    key_version: str


class BrokerSafetySwitchUpsert(BaseModel):
    scope_type: BrokerScopeType
    scope_id: str
    portfolio_id: str | None = None
    broker_type: BrokerSelector = "*"
    environment: BrokerEnvironmentSelector = "*"
    switch_code: BrokerSwitchCode
    is_active: bool
    reason: str | None = None


class BrokerSafetySwitchRead(BaseModel):
    id: str
    portfolio_id: str | None
    scope_type: str
    scope_id: str
    broker_type: str
    environment: str
    switch_code: str
    is_active: bool
    reason: str | None
    activated_at: datetime | None
    deactivated_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerAccountBindingCreate(BaseModel):
    connection_id: str
    portfolio_id: str
    account_id: str
    external_account_id: str = Field(min_length=1, max_length=160)
    status: Literal["active", "paused"] = "active"
    reconciliation_interval_minutes: int = Field(default=1440, ge=60, le=10080)
    snapshot_max_age_minutes: int = Field(default=2160, ge=60, le=10080)


class BrokerAccountBindingUpdate(BaseModel):
    status: Literal["active", "paused"] | None = None
    reconciliation_interval_minutes: int | None = Field(
        default=None,
        ge=60,
        le=10080,
    )
    snapshot_max_age_minutes: int | None = Field(
        default=None,
        ge=60,
        le=10080,
    )


class BrokerAccountBindingRead(BaseModel):
    id: str
    user_id: str
    connection_id: str
    portfolio_id: str
    account_id: str
    external_account_id: str
    status: str
    reconciliation_interval_minutes: int
    snapshot_max_age_minutes: int
    snapshot_as_of: datetime | None
    snapshot_received_at: datetime | None
    last_reconciled_at: datetime | None
    next_reconcile_at: datetime
    last_reconciliation_run_id: str | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerShadowObservationRead(BaseModel):
    id: str
    binding_id: str
    reconciliation_run_id: str | None
    observed_on: date
    status: str
    coverage: dict[str, object]
    issue_count: int
    blocking_issue_count: int
    summary: dict[str, object]
    observed_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerShadowReadinessRead(BaseModel):
    binding_id: str
    market: str
    minimum_shadow_days: int
    passed_shadow_days: int
    expected_trade_dates: list[date]
    passed_trade_dates: list[date]
    missing_trade_dates: list[date]
    failed_trade_dates: list[date]
    partial_trade_dates: list[date]
    latest_observed_on: date | None
    ready: bool
    blockers: list[str]


class BrokerLiveAdmissionCreate(BaseModel):
    binding_id: str
    automation_level: Literal["L2"] = "L2"
    market: Literal["CN", "HK", "US"]
    allowed_symbols: list[str] = Field(min_length=1, max_length=100)
    allowed_strategy_version_ids: list[str] = Field(min_length=1, max_length=100)
    max_order_notional: Decimal = Field(gt=0)
    max_daily_notional: Decimal = Field(gt=0)
    window_timezone: str = Field(min_length=1, max_length=80)
    window_start: time
    window_end: time
    minimum_shadow_days: int = Field(default=20, ge=20, le=60)
    approval_reason: str = Field(min_length=20, max_length=2000)
    expires_at: datetime

    @model_validator(mode="after")
    def validate_limits(self) -> Self:
        if self.max_daily_notional < self.max_order_notional:
            raise ValueError("单日累计限额不能小于单笔限额。")
        if len(set(self.allowed_symbols)) != len(self.allowed_symbols):
            raise ValueError("标的白名单不能包含重复项。")
        if len(set(self.allowed_strategy_version_ids)) != len(self.allowed_strategy_version_ids):
            raise ValueError("策略版本白名单不能包含重复项。")
        return self


class BrokerLiveAdmissionRevoke(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)


class BrokerLiveAdmissionRead(BaseModel):
    id: str
    portfolio_id: str
    account_id: str
    binding_id: str
    version: int
    status: str
    automation_level: str
    market: str
    allowed_symbols: list[str]
    allowed_strategy_version_ids: list[str]
    max_order_notional: Decimal
    max_daily_notional: Decimal
    window_timezone: str
    window_start: time
    window_end: time
    requires_manual_confirmation: bool
    minimum_shadow_days: int
    shadow_days_at_approval: int
    approval_reason: str
    approved_by_user_id: str
    approved_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    revoked_by_user_id: str | None
    revocation_reason: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerStatusRead(BaseModel):
    live_trading_enabled: bool
    emergency_stop_active: bool
    connections: list[BrokerConnectionRead]
    safety_switches: list[BrokerSafetySwitchRead]
    account_bindings: list[BrokerAccountBindingRead] = Field(default_factory=list)


class BrokerOrderEventCreate(BaseModel):
    event_id: str = Field(min_length=1, max_length=160)
    event_type: BrokerOrderEventType
    broker_status: str = Field(min_length=1, max_length=40)
    execution_id: str | None = Field(default=None, max_length=160)
    cumulative_filled_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    last_fill_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    fill_price: Decimal | None = Field(default=None, gt=0)
    commission: Decimal = Field(default=Decimal("0"), ge=0)
    tax: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(min_length=1, max_length=8)
    occurred_at: datetime
    raw_payload: dict[str, object] = Field(default_factory=dict)


class BrokerOrderEventRead(BaseModel):
    id: str
    order_id: str
    broker_type: str
    environment: str
    broker_order_id: str
    event_id: str
    event_type: str
    broker_status: str
    execution_id: str | None
    cumulative_filled_quantity: Decimal
    last_fill_quantity: Decimal
    fill_price: Decimal | None
    commission: Decimal
    tax: Decimal
    currency: str
    occurred_at: datetime
    received_at: datetime
    payload_hash: str
    raw_payload: dict[str, object]
    apply_status: str
    applied_at: datetime | None
    apply_error: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerPositionSnapshot(BaseModel):
    instrument_id: str | None = None
    market: str
    symbol: str
    quantity: Decimal = Field(ge=0)
    available_quantity: Decimal = Field(ge=0)


class BrokerOrderSnapshot(BaseModel):
    broker_order_id: str
    status: str
    filled_quantity: Decimal = Field(ge=0)
    remaining_quantity: Decimal = Field(ge=0)


class BrokerExecutionSnapshot(BaseModel):
    execution_id: str = Field(min_length=1, max_length=160)
    broker_order_id: str = Field(min_length=1, max_length=160)
    quantity: Decimal = Field(gt=0)
    price: Decimal = Field(gt=0)
    commission: Decimal = Field(ge=0)
    tax: Decimal = Field(ge=0)
    currency: str = Field(min_length=1, max_length=8)
    traded_at: datetime


class BrokerSnapshotCoverage(BaseModel):
    cash: bool = True
    positions: bool = True
    orders: bool = True
    executions: bool = False

    @property
    def complete(self) -> bool:
        return self.cash and self.positions and self.orders and self.executions

    @property
    def uncovered_domains(self) -> list[str]:
        return [
            domain
            for domain in ("cash", "positions", "orders", "executions")
            if not getattr(self, domain)
        ]


class ReconciliationCreate(BaseModel):
    portfolio_id: str
    account_id: str
    broker_type: str
    environment: str
    as_of: datetime
    cash_balance: Decimal
    available_cash: Decimal
    currency: str
    positions: list[BrokerPositionSnapshot] = Field(default_factory=list)
    orders: list[BrokerOrderSnapshot] = Field(default_factory=list)
    execution_window_start: datetime | None = None
    executions: list[BrokerExecutionSnapshot] = Field(default_factory=list)
    coverage: BrokerSnapshotCoverage = Field(default_factory=BrokerSnapshotCoverage)
    raw_payload: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_execution_window(self) -> Self:
        if self.execution_window_start is not None:
            self.coverage.executions = True
        _validate_execution_window(
            as_of=self.as_of,
            execution_window_start=self.execution_window_start,
            execution_ids=[execution.execution_id for execution in self.executions],
            executions_covered=self.coverage.executions,
        )
        return self


class BrokerAccountSnapshotCreate(BaseModel):
    as_of: datetime
    cash_balance: Decimal
    available_cash: Decimal
    currency: str
    positions: list[BrokerPositionSnapshot] = Field(default_factory=list)
    orders: list[BrokerOrderSnapshot] = Field(default_factory=list)
    execution_window_start: datetime | None = None
    executions: list[BrokerExecutionSnapshot] = Field(default_factory=list)
    coverage: BrokerSnapshotCoverage = Field(default_factory=BrokerSnapshotCoverage)
    raw_payload: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_execution_window(self) -> Self:
        if self.execution_window_start is not None:
            self.coverage.executions = True
        _validate_execution_window(
            as_of=self.as_of,
            execution_window_start=self.execution_window_start,
            execution_ids=[execution.execution_id for execution in self.executions],
            executions_covered=self.coverage.executions,
        )
        return self


def _validate_execution_window(
    *,
    as_of: datetime,
    execution_window_start: datetime | None,
    execution_ids: list[str],
    executions_covered: bool,
) -> None:
    if execution_ids and execution_window_start is None:
        raise ValueError("券商成交明细必须声明完整账单时间窗口起点。")
    if executions_covered and execution_window_start is None:
        raise ValueError("声明成交完整覆盖时必须提供账单时间窗口起点。")
    if execution_window_start is not None:
        if execution_window_start.tzinfo is None or as_of.tzinfo is None:
            raise ValueError("券商成交账单时间窗口必须包含明确时区。")
        if execution_window_start > as_of:
            raise ValueError("券商成交账单时间窗口起点不能晚于快照时点。")
    if len(set(execution_ids)) != len(execution_ids):
        raise ValueError("券商成交账单不能包含重复 execution_id。")


class ReconciliationIssueRead(BaseModel):
    id: str
    run_id: str
    order_id: str | None
    issue_type: str
    severity: str
    status: str
    message: str
    expected: dict[str, object]
    actual: dict[str, object]
    blocks_submission: bool
    resolved_at: datetime | None
    resolution_note: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReconciliationIssueResolve(BaseModel):
    status: Literal["resolved", "ignored"] = "resolved"
    resolution_note: str = Field(min_length=10, max_length=2000)


class ReconciliationRunRead(BaseModel):
    id: str
    portfolio_id: str
    account_id: str
    binding_id: str | None
    broker_type: str
    environment: str
    as_of: datetime
    status: str
    expected_snapshot: dict[str, object]
    broker_snapshot: dict[str, object]
    summary: dict[str, object]
    started_at: datetime
    completed_at: datetime | None
    created_at: datetime
    issues: list[ReconciliationIssueRead]

    model_config = ConfigDict(from_attributes=True)
