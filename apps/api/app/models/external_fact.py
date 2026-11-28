"""原始账单、校验稿与不可变确认和冲销回执。"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ExternalFactImport(Base):
    __tablename__ = "external_fact_imports"
    __table_args__ = (
        UniqueConstraint("account_id", "source_sha256", name="uq_external_fact_source"),
        UniqueConstraint("account_id", "request_key", name="uq_external_fact_request"),
        Index("ix_external_fact_account_id", "account_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    source_file_name: Mapped[str] = mapped_column(String(160))
    source_kind: Mapped[str] = mapped_column(String(16), server_default="statement")
    source_sha256: Mapped[str] = mapped_column(String(64))
    source_text: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16))
    review_version: Mapped[int]
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    review_hash: Mapped[str] = mapped_column(String(64))
    baseline_id: Mapped[str | None] = mapped_column(String(36))
    baseline_kind: Mapped[str | None] = mapped_column(String(16))
    findings: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    rows: Mapped[list[dict[str, object]]] = mapped_column(JSON)


class ExternalLedgerPosting(Base):
    __tablename__ = "external_ledger_postings"
    __table_args__ = (
        UniqueConstraint("import_id", "action", name="uq_external_ledger_posting_action"),
        UniqueConstraint("reverses_id", name="uq_external_ledger_reversal"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    import_id: Mapped[str] = mapped_column(ForeignKey("external_fact_imports.id"))
    reverses_id: Mapped[str | None] = mapped_column(ForeignKey("external_ledger_postings.id"))
    action: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    currency: Mapped[str] = mapped_column(String(8))
    cash_delta: Mapped[Decimal] = mapped_column(Numeric(24, 4))
    available_cash_delta: Mapped[Decimal] = mapped_column(Numeric(24, 4))
    before: Mapped[dict[str, object]] = mapped_column(JSON)
    after: Mapped[dict[str, object]] = mapped_column(JSON)
    allocations: Mapped[list[dict[str, object]]] = mapped_column(JSON)
