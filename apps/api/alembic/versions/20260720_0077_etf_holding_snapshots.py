"""增加 ETF 正式持仓与申赎篮子证据

Revision ID: 20260720_0077
Revises: 20260719_0076
Create Date: 2026-07-20
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260720_0077"
down_revision: str | None = "20260719_0076"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "etf_holding_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("imported_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("etf_instrument_id", sa.String(length=36), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("source_reference", sa.String(length=500), nullable=False),
        sa.Column("source_document_id", sa.String(length=160), nullable=False),
        sa.Column("source_file_name", sa.String(length=255), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("resolved_component_count", sa.Integer(), nullable=False),
        sa.Column("total_weight", sa.Numeric(precision=20, scale=10)),
        sa.Column("resolved_weight_coverage", sa.Numeric(precision=20, scale=10)),
        sa.Column("lookthrough_eligible", sa.Boolean(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["etf_instrument_id"],
            ["instruments.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["imported_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "etf_instrument_id",
            "source_type",
            "as_of",
            "file_hash",
            name="uq_etf_holding_snapshots_source",
        ),
    )
    for column in (
        "imported_by_user_id",
        "etf_instrument_id",
        "provider_code",
        "source_type",
        "file_hash",
        "as_of",
        "published_at",
        "status",
    ):
        op.create_index(
            op.f(f"ix_etf_holding_snapshots_{column}"),
            "etf_holding_snapshots",
            [column],
            unique=False,
        )

    op.create_table(
        "etf_holding_components",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36)),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("component_type", sa.String(length=32), nullable=False),
        sa.Column("identifier_type", sa.String(length=40)),
        sa.Column("identifier_value", sa.String(length=120)),
        sa.Column("holding_name", sa.String(length=255), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=30, scale=10)),
        sa.Column("weight", sa.Numeric(precision=20, scale=10)),
        sa.Column("market_value", sa.Numeric(precision=30, scale=10)),
        sa.Column("currency", sa.String(length=12)),
        sa.Column("source_record_id", sa.String(length=160), nullable=False),
        sa.Column("cash_substitution_flag", sa.String(length=40)),
        sa.Column("creation_cash_amount", sa.Numeric(precision=30, scale=10)),
        sa.Column("redemption_cash_amount", sa.Numeric(precision=30, scale=10)),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"],
            ["etf_holding_snapshots.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "snapshot_id",
            "source_record_id",
            name="uq_etf_holding_components_source_record",
        ),
    )
    for column in (
        "snapshot_id",
        "instrument_id",
        "component_type",
        "identifier_type",
        "identifier_value",
        "source_hash",
    ):
        op.create_index(
            op.f(f"ix_etf_holding_components_{column}"),
            "etf_holding_components",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in reversed(
        (
            "snapshot_id",
            "instrument_id",
            "component_type",
            "identifier_type",
            "identifier_value",
            "source_hash",
        )
    ):
        op.drop_index(
            op.f(f"ix_etf_holding_components_{column}"),
            table_name="etf_holding_components",
        )
    op.drop_table("etf_holding_components")

    for column in reversed(
        (
            "imported_by_user_id",
            "etf_instrument_id",
            "provider_code",
            "source_type",
            "file_hash",
            "as_of",
            "published_at",
            "status",
        )
    ):
        op.drop_index(
            op.f(f"ix_etf_holding_snapshots_{column}"),
            table_name="etf_holding_snapshots",
        )
    op.drop_table("etf_holding_snapshots")
