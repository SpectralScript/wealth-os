"""增加证券停复牌事实与提交时市场快照

Revision ID: 20260718_0041
Revises: 20260718_0040
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0041"
down_revision: str | None = "20260718_0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "instrument_trading_statuses",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("known_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "instrument_id",
            "provider_code",
            "effective_at",
            "known_at",
            name="uq_instrument_trading_status_version",
        ),
    )
    for column in (
        "effective_at",
        "instrument_id",
        "known_at",
        "provider_code",
        "status",
    ):
        op.create_index(
            f"ix_instrument_trading_statuses_{column}",
            "instrument_trading_statuses",
            [column],
        )
    op.create_index(
        "ix_instrument_trading_status_point_in_time",
        "instrument_trading_statuses",
        ["instrument_id", "effective_at", "known_at"],
    )

    with op.batch_alter_table("orders") as batch_op:
        batch_op.add_column(
            sa.Column(
                "submission_market_snapshot",
                sa.JSON(),
                server_default="{}",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "submission_checked_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_column("submission_checked_at")
        batch_op.drop_column("submission_market_snapshot")
    op.drop_table("instrument_trading_statuses")
