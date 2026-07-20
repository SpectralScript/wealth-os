"""增加券商账户绑定与快照调度状态

Revision ID: 20260718_0044
Revises: 20260718_0043
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0044"
down_revision: str | None = "20260718_0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "broker_account_bindings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("connection_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("external_account_id", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column(
            "reconciliation_interval_minutes",
            sa.Integer(),
            server_default="1440",
            nullable=False,
        ),
        sa.Column(
            "snapshot_max_age_minutes",
            sa.Integer(),
            server_default="2160",
            nullable=False,
        ),
        sa.Column("latest_snapshot", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("snapshot_as_of", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snapshot_received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_reconciled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_reconcile_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_reconciliation_run_id",
            sa.String(length=36),
            nullable=True,
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["connection_id"],
            ["broker_connections.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connection_id",
            "account_id",
            name="uq_broker_account_bindings_connection_account",
        ),
        sa.UniqueConstraint(
            "connection_id",
            "external_account_id",
            name="uq_broker_account_bindings_external_account",
        ),
    )
    for column in (
        "account_id",
        "connection_id",
        "external_account_id",
        "last_reconciled_at",
        "last_reconciliation_run_id",
        "next_reconcile_at",
        "portfolio_id",
        "snapshot_as_of",
        "snapshot_received_at",
        "status",
        "user_id",
    ):
        op.create_index(
            f"ix_broker_account_bindings_{column}",
            "broker_account_bindings",
            [column],
        )

    with op.batch_alter_table("reconciliation_runs") as batch_op:
        batch_op.add_column(
            sa.Column("binding_id", sa.String(length=36), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_reconciliation_runs_binding_id",
            "broker_account_bindings",
            ["binding_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_reconciliation_runs_binding_id",
            ["binding_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("reconciliation_runs") as batch_op:
        batch_op.drop_index("ix_reconciliation_runs_binding_id")
        batch_op.drop_constraint(
            "fk_reconciliation_runs_binding_id",
            type_="foreignkey",
        )
        batch_op.drop_column("binding_id")
    op.drop_table("broker_account_bindings")
