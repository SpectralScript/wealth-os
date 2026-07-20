"""增加权威证券身份事件的应用状态

Revision ID: 20260720_0082
Revises: 20260720_0081
Create Date: 2026-07-20
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260720_0082"
down_revision: str | None = "20260720_0081"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "instrument_lifecycle_event_applications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("corporate_action_id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=40),
            server_default="scheduled",
            nullable=False,
        ),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('symbol_change')",
            name="ck_instrument_lifecycle_event_applications_event_type",
        ),
        sa.CheckConstraint(
            "status IN ('scheduled', 'blocked', 'applied')",
            name="ck_instrument_lifecycle_event_applications_status",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_instrument_lifecycle_event_applications_attempt_count",
        ),
        sa.ForeignKeyConstraint(
            ["corporate_action_id"],
            ["corporate_actions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "corporate_action_id",
            name="uq_instrument_lifecycle_event_applications_action",
        ),
        sa.UniqueConstraint(
            "instrument_id",
            "event_type",
            "effective_date",
            name="uq_instrument_lifecycle_event_applications_effective_event",
        ),
    )
    op.create_index(
        "ix_instrument_lifecycle_event_applications_corporate_action_id",
        "instrument_lifecycle_event_applications",
        ["corporate_action_id"],
    )
    op.create_index(
        "ix_instrument_lifecycle_event_applications_instrument_id",
        "instrument_lifecycle_event_applications",
        ["instrument_id"],
    )
    op.create_index(
        "ix_instrument_lifecycle_event_applications_event_type",
        "instrument_lifecycle_event_applications",
        ["event_type"],
    )
    op.create_index(
        "ix_instrument_lifecycle_event_applications_effective_date",
        "instrument_lifecycle_event_applications",
        ["effective_date"],
    )
    op.create_index(
        "ix_instrument_lifecycle_event_applications_status",
        "instrument_lifecycle_event_applications",
        ["status"],
    )
    op.create_index(
        "ix_instrument_lifecycle_event_applications_input_hash",
        "instrument_lifecycle_event_applications",
        ["input_hash"],
    )
    op.create_index(
        "ix_instrument_lifecycle_event_applications_due",
        "instrument_lifecycle_event_applications",
        ["status", "effective_date"],
    )


def downgrade() -> None:
    op.drop_table("instrument_lifecycle_event_applications")
