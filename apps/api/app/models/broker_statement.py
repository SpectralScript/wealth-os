from __future__ import annotations

from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base


def new_id() -> str:
    return str(uuid4())


class BrokerStatementImport(Base):
    __tablename__ = "broker_statement_imports"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_broker_statement_imports_user_idempotency",
        ),
        UniqueConstraint(
            "user_id",
            "account_id",
            "source_sha256",
            name="uq_broker_statement_imports_account_source",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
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
    broker_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    environment: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    external_account_id: Mapped[str | None] = mapped_column(String(160))
    source_format: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    review_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    period_start: Mapped[date | None] = mapped_column(Date, index=True)
    period_end: Mapped[date | None] = mapped_column(Date, index=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    snapshot_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trade_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cash_flow_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    corporate_action_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    findings: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    applied_snapshot_ids: Mapped[list[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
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

    entries: Mapped[list[BrokerStatementEntry]] = relationship(
        back_populates="statement_import",
        cascade="all, delete-orphan",
        order_by="BrokerStatementEntry.row_number",
    )


class BrokerStatementEntry(Base):
    __tablename__ = "broker_statement_entries"
    __table_args__ = (
        UniqueConstraint(
            "statement_import_id",
            "row_number",
            name="uq_broker_statement_entries_import_row",
        ),
        UniqueConstraint(
            "statement_import_id",
            "source_row_hash",
            name="uq_broker_statement_entries_import_hash",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    statement_import_id: Mapped[str] = mapped_column(
        ForeignKey("broker_statement_imports.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    record_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    record_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    source_row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_data: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    normalized_data: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    findings: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    materialized_order_plan_id: Mapped[str | None] = mapped_column(
        ForeignKey("order_plans.id", ondelete="SET NULL"),
        index=True,
    )
    materialized_order_id: Mapped[str | None] = mapped_column(
        ForeignKey("orders.id", ondelete="SET NULL"),
        index=True,
    )
    materialized_trade_id: Mapped[str | None] = mapped_column(
        ForeignKey("trades.id", ondelete="SET NULL"),
        index=True,
    )
    materialized_cash_movement_id: Mapped[str | None] = mapped_column(
        ForeignKey("cash_movements.id", ondelete="SET NULL"),
        index=True,
    )
    materialized_corporate_action_settlement_id: Mapped[str | None] = mapped_column(
        ForeignKey(
            "corporate_action_broker_settlements.id",
            ondelete="SET NULL",
            use_alter=True,
        ),
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
        nullable=False,
    )

    statement_import: Mapped[BrokerStatementImport] = relationship(back_populates="entries")
