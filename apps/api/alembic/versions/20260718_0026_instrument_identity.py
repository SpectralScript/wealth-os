"""证券永久标识与公司行动版本

Revision ID: 20260718_0026
Revises: 20260718_0025
Create Date: 2026-07-18
"""

from collections.abc import Sequence
from datetime import date
from uuid import uuid4

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0026"
down_revision: str | None = "20260718_0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("instruments") as batch_op:
        batch_op.add_column(sa.Column("listed_on", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("delisted_on", sa.Date(), nullable=True))
        batch_op.create_index("ix_instruments_listed_on", ["listed_on"])
        batch_op.create_index("ix_instruments_delisted_on", ["delisted_on"])

    op.create_table(
        "instrument_identifiers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("identifier_type", sa.String(length=40), nullable=False),
        sa.Column("value", sa.String(length=120), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("known_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["instrument_id"], ["instruments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "identifier_type",
            "value",
            "provider_code",
            "valid_from",
            name="uq_instrument_identifier_version",
        ),
    )
    op.create_index(
        "ix_instrument_identifier_lookup",
        "instrument_identifiers",
        ["identifier_type", "value", "valid_from", "valid_to"],
    )
    for column in (
        "instrument_id",
        "identifier_type",
        "value",
        "provider_code",
        "valid_from",
        "valid_to",
        "known_at",
        "ingested_at",
    ):
        op.create_index(
            f"ix_instrument_identifiers_{column}",
            "instrument_identifiers",
            [column],
        )

    op.create_table(
        "corporate_actions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("action_type", sa.String(length=40), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("source_event_id", sa.String(length=160), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("ex_date", sa.Date(), nullable=False),
        sa.Column("record_date", sa.Date(), nullable=True),
        sa.Column("payable_date", sa.Date(), nullable=True),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("known_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("terms", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["instrument_id"], ["instruments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "instrument_id",
            "provider_code",
            "source_event_id",
            "source_hash",
            name="uq_corporate_action_version",
        ),
    )
    op.create_index(
        "ix_corporate_action_point_in_time",
        "corporate_actions",
        ["instrument_id", "effective_at", "known_at"],
    )
    for column in (
        "instrument_id",
        "action_type",
        "provider_code",
        "source_event_id",
        "source_hash",
        "ex_date",
        "record_date",
        "payable_date",
        "effective_at",
        "known_at",
        "ingested_at",
        "status",
    ):
        op.create_index(
            f"ix_corporate_actions_{column}",
            "corporate_actions",
            [column],
        )

    instruments = sa.table(
        "instruments",
        sa.column("id", sa.String()),
        sa.column("symbol", sa.String()),
        sa.column("listed_on", sa.Date()),
        sa.column("delisted_on", sa.Date()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    identifiers = sa.table(
        "instrument_identifiers",
        sa.column("id", sa.String()),
        sa.column("instrument_id", sa.String()),
        sa.column("identifier_type", sa.String()),
        sa.column("value", sa.String()),
        sa.column("provider_code", sa.String()),
        sa.column("valid_from", sa.Date()),
        sa.column("valid_to", sa.Date()),
        sa.column("known_at", sa.DateTime(timezone=True)),
        sa.column("ingested_at", sa.DateTime(timezone=True)),
        sa.column("is_primary", sa.Boolean()),
        sa.column("metadata", sa.JSON()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    rows = op.get_bind().execute(sa.select(instruments)).mappings()
    op.bulk_insert(
        identifiers,
        [
            {
                "id": str(uuid4()),
                "instrument_id": row["id"],
                "identifier_type": "ticker",
                "value": row["symbol"],
                "provider_code": "canonical",
                "valid_from": row["listed_on"] or date(1900, 1, 1),
                "valid_to": row["delisted_on"],
                "known_at": row["created_at"],
                "ingested_at": row["created_at"],
                "is_primary": True,
                "metadata": {"backfilled_from": "instruments.symbol"},
                "created_at": row["created_at"],
            }
            for row in rows
        ],
    )


def downgrade() -> None:
    for column in (
        "status",
        "ingested_at",
        "known_at",
        "effective_at",
        "payable_date",
        "record_date",
        "ex_date",
        "source_hash",
        "source_event_id",
        "provider_code",
        "action_type",
        "instrument_id",
    ):
        op.drop_index(
            f"ix_corporate_actions_{column}",
            table_name="corporate_actions",
        )
    op.drop_index("ix_corporate_action_point_in_time", table_name="corporate_actions")
    op.drop_table("corporate_actions")

    for column in (
        "ingested_at",
        "known_at",
        "valid_to",
        "valid_from",
        "provider_code",
        "value",
        "identifier_type",
        "instrument_id",
    ):
        op.drop_index(
            f"ix_instrument_identifiers_{column}",
            table_name="instrument_identifiers",
        )
    op.drop_index(
        "ix_instrument_identifier_lookup",
        table_name="instrument_identifiers",
    )
    op.drop_table("instrument_identifiers")

    with op.batch_alter_table("instruments") as batch_op:
        batch_op.drop_index("ix_instruments_delisted_on")
        batch_op.drop_index("ix_instruments_listed_on")
        batch_op.drop_column("delisted_on")
        batch_op.drop_column("listed_on")
