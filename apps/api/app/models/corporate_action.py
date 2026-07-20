from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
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
    from app.models.market import CorporateAction
    from app.models.portfolio import Account, PositionLot


def new_id() -> str:
    return str(uuid4())


class InstrumentLifecycleEventApplication(Base):
    """权威证券身份事件的可重试、可审计应用状态。"""

    __tablename__ = "instrument_lifecycle_event_applications"
    __table_args__ = (
        UniqueConstraint(
            "corporate_action_id",
            name="uq_instrument_lifecycle_event_applications_action",
        ),
        UniqueConstraint(
            "instrument_id",
            "event_type",
            "effective_date",
            name="uq_instrument_lifecycle_event_applications_effective_event",
        ),
        CheckConstraint(
            "event_type IN ('symbol_change')",
            name="ck_instrument_lifecycle_event_applications_event_type",
        ),
        CheckConstraint(
            "status IN ('scheduled', 'blocked', 'applied')",
            name="ck_instrument_lifecycle_event_applications_status",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_instrument_lifecycle_event_applications_attempt_count",
        ),
        Index(
            "ix_instrument_lifecycle_event_applications_due",
            "status",
            "effective_date",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    corporate_action_id: Mapped[str] = mapped_column(
        ForeignKey("corporate_actions.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(40),
        index=True,
        default="scheduled",
        nullable=False,
    )
    input_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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

    corporate_action: Mapped[CorporateAction] = relationship()


class CorporateActionEntitlement(Base):
    """账户在公司行动登记日形成的不可变权益快照。"""

    __tablename__ = "corporate_action_entitlements"
    __table_args__ = (
        UniqueConstraint(
            "corporate_action_id",
            "account_id",
            name="uq_corporate_action_entitlements_action_account",
        ),
        CheckConstraint(
            "quantity_basis >= 0 AND gross_cash_amount >= 0 "
            "AND estimated_tax_amount >= 0 AND net_cash_amount >= 0 "
            "AND share_quantity >= -quantity_basis",
            name="ck_corporate_action_entitlements_valid_values",
        ),
        CheckConstraint(
            "estimated_tax_amount <= gross_cash_amount",
            name="ck_corporate_action_entitlements_tax_not_above_gross",
        ),
        Index(
            "ix_corporate_action_entitlements_portfolio_status",
            "portfolio_id",
            "status",
            "ex_date",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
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
    corporate_action_id: Mapped[str] = mapped_column(
        ForeignKey("corporate_actions.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    provider_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_event_id: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    source_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    action_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    record_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    ex_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    payable_date: Mapped[date | None] = mapped_column(Date, index=True)
    share_delivery_date: Mapped[date | None] = mapped_column(Date, index=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    quantity_basis: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    gross_cash_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    estimated_tax_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    net_cash_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    share_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    price_adjustment_policy: Mapped[str] = mapped_column(String(80), nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    terms: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    evidence: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    accrued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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

    corporate_action: Mapped[CorporateAction] = relationship()
    account: Mapped[Account] = relationship()
    events: Mapped[list[CorporateActionLedgerEvent]] = relationship(
        back_populates="entitlement",
        cascade="all, delete-orphan",
        order_by="CorporateActionLedgerEvent.effective_date, CorporateActionLedgerEvent.created_at",
    )
    broker_settlements: Mapped[list[CorporateActionBrokerSettlement]] = relationship(
        back_populates="entitlement",
        cascade="all, delete-orphan",
        order_by=(
            "CorporateActionBrokerSettlement.settlement_date, "
            "CorporateActionBrokerSettlement.created_at"
        ),
    )


class CorporateActionLedgerEvent(Base):
    """公司行动应收、派付和证券数量变化的不可变账本事件。"""

    __tablename__ = "corporate_action_ledger_events"
    __table_args__ = (
        UniqueConstraint(
            "entitlement_id",
            "event_type",
            name="uq_corporate_action_ledger_events_entitlement_type",
        ),
        CheckConstraint(
            "cash_delta >= 0",
            name="ck_corporate_action_ledger_events_nonnegative_cash",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    entitlement_id: Mapped[str] = mapped_column(
        ForeignKey("corporate_action_entitlements.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    cash_delta: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    evidence: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
        nullable=False,
    )

    entitlement: Mapped[CorporateActionEntitlement] = relationship(back_populates="events")
    lot_allocations: Mapped[list[CorporateActionLotAllocation]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="CorporateActionLotAllocation.id",
    )


class CorporateActionLotAllocation(Base):
    """公司行动在 FIFO 成本批次上的数量、成本与处置价款证据。"""

    __tablename__ = "corporate_action_lot_allocations"
    __table_args__ = (
        UniqueConstraint(
            "event_id",
            "position_lot_id",
            name="uq_corporate_action_lot_allocations_event_lot",
        ),
        CheckConstraint(
            "quantity_delta <> 0",
            name="ck_corporate_action_lot_allocations_nonzero_quantity",
        ),
        CheckConstraint(
            "cost_basis_released >= 0 AND cash_proceeds >= 0",
            name="ck_corporate_action_lot_allocations_nonnegative_amounts",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(
        ForeignKey("corporate_action_ledger_events.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    position_lot_id: Mapped[str] = mapped_column(
        ForeignKey("position_lots.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    before_original_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    after_original_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    before_remaining_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    after_remaining_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    before_unit_cost: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    after_unit_cost: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    cost_basis_released: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        server_default="0",
        nullable=False,
    )
    cash_proceeds: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        server_default="0",
        nullable=False,
    )
    realized_pnl: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        server_default="0",
        nullable=False,
    )
    evidence: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)

    event: Mapped[CorporateActionLedgerEvent] = relationship(back_populates="lot_allocations")
    position_lot: Mapped[PositionLot] = relationship()


class CorporateActionBrokerSettlement(Base):
    """券商账单中的公司行动实际结算事实及预期差异。"""

    __tablename__ = "corporate_action_broker_settlements"
    __table_args__ = (
        UniqueConstraint(
            "statement_entry_id",
            name="uq_corporate_action_broker_settlements_statement_entry",
        ),
        UniqueConstraint(
            "entitlement_id",
            name="uq_corporate_action_broker_settlements_entitlement",
        ),
        UniqueConstraint(
            "account_id",
            "broker_type",
            "external_event_id",
            name="uq_corporate_action_broker_settlements_external_event",
        ),
        CheckConstraint(
            "actual_gross_cash >= 0 AND actual_tax >= 0 "
            "AND actual_cash_in_lieu >= 0 AND actual_net_cash >= 0",
            name="ck_corporate_action_broker_settlements_nonnegative_cash",
        ),
        CheckConstraint(
            "actual_tax <= actual_gross_cash",
            name="ck_corporate_action_broker_settlements_tax_not_above_gross",
        ),
        Index(
            "ix_corporate_action_broker_settlements_entitlement_status",
            "entitlement_id",
            "match_status",
            "review_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    entitlement_id: Mapped[str] = mapped_column(
        ForeignKey("corporate_action_entitlements.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    statement_import_id: Mapped[str] = mapped_column(
        ForeignKey("broker_statement_imports.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    statement_entry_id: Mapped[str] = mapped_column(
        ForeignKey("broker_statement_entries.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    broker_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    external_event_id: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    settlement_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    actual_gross_cash: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    actual_tax: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    actual_cash_in_lieu: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    actual_net_cash: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    actual_share_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    match_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    review_version: Mapped[int] = mapped_column(nullable=False, default=0)
    differences: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    evidence: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    materialized_cash_movement_id: Mapped[str | None] = mapped_column(
        ForeignKey("cash_movements.id", ondelete="SET NULL"),
        index=True,
    )
    resolution_note: Mapped[str | None] = mapped_column(Text)
    resolved_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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

    entitlement: Mapped[CorporateActionEntitlement] = relationship(
        back_populates="broker_settlements"
    )
