"""增加多账户再平衡分配

Revision ID: 20260719_0055
Revises: 20260719_0054
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0055"
down_revision: str | None = "20260719_0054"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.add_column(
            sa.Column("account_ids", sa.JSON(), server_default="[]", nullable=False)
        )
    proposals = sa.table(
        "rebalance_proposals",
        sa.column("id", sa.String(length=36)),
        sa.column("account_id", sa.String(length=36)),
        sa.column("account_ids", sa.JSON()),
    )
    connection = op.get_bind()
    for proposal_id, account_id in connection.execute(
        sa.select(proposals.c.id, proposals.c.account_id)
    ):
        connection.execute(
            proposals.update()
            .where(proposals.c.id == proposal_id)
            .values(account_ids=[account_id])
        )

    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.add_column(sa.Column("account_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_rebalance_legs_account_id_accounts",
            "accounts",
            ["account_id"],
            ["id"],
            ondelete="RESTRICT",
        )
    op.execute(
        "UPDATE rebalance_legs AS leg "
        "SET account_id = proposal.account_id "
        "FROM rebalance_proposals AS proposal "
        "WHERE proposal.id = leg.proposal_id"
    )
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.alter_column("account_id", existing_type=sa.String(length=36), nullable=False)
        batch_op.drop_constraint("uq_rebalance_legs_instrument", type_="unique")
        batch_op.create_unique_constraint(
            "uq_rebalance_legs_account_instrument",
            ["proposal_id", "account_id", "instrument_id"],
        )
        batch_op.create_index("ix_rebalance_legs_account_id", ["account_id"])

    with op.batch_alter_table("order_plans") as batch_op:
        batch_op.add_column(
            sa.Column("planned_account_id", sa.String(length=36), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_order_plans_planned_account_id_accounts",
            "accounts",
            ["planned_account_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_order_plans_planned_account_id",
            ["planned_account_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("order_plans") as batch_op:
        batch_op.drop_index("ix_order_plans_planned_account_id")
        batch_op.drop_constraint(
            "fk_order_plans_planned_account_id_accounts",
            type_="foreignkey",
        )
        batch_op.drop_column("planned_account_id")

    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.drop_index("ix_rebalance_legs_account_id")
        batch_op.drop_constraint(
            "uq_rebalance_legs_account_instrument",
            type_="unique",
        )
        batch_op.create_unique_constraint(
            "uq_rebalance_legs_instrument",
            ["proposal_id", "instrument_id"],
        )
        batch_op.drop_constraint(
            "fk_rebalance_legs_account_id_accounts",
            type_="foreignkey",
        )
        batch_op.drop_column("account_id")

    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.drop_column("account_ids")
