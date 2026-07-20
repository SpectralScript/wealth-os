"""增加终止现金结算的完整批次处置证据

Revision ID: 20260720_0081
Revises: 20260720_0080
Create Date: 2026-07-20
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260720_0081"
down_revision: str | None = "20260720_0080"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("corporate_action_entitlements") as batch_op:
        batch_op.drop_constraint(
            "ck_corporate_action_entitlements_valid_values",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_corporate_action_entitlements_valid_values",
            "quantity_basis >= 0 AND gross_cash_amount >= 0 "
            "AND estimated_tax_amount >= 0 AND net_cash_amount >= 0 "
            "AND share_quantity >= -quantity_basis",
        )
    with op.batch_alter_table(
        "corporate_action_lot_allocations"
    ) as batch_op:
        batch_op.add_column(
            sa.Column(
                "cost_basis_released",
                sa.Numeric(precision=24, scale=4),
                server_default="0",
                nullable=False,
            ),
        )
        batch_op.add_column(
            sa.Column(
                "cash_proceeds",
                sa.Numeric(precision=24, scale=4),
                server_default="0",
                nullable=False,
            ),
        )
        batch_op.add_column(
            sa.Column(
                "realized_pnl",
                sa.Numeric(precision=24, scale=4),
                server_default="0",
                nullable=False,
            ),
        )
        batch_op.create_check_constraint(
            "ck_corporate_action_lot_allocations_nonnegative_amounts",
            "cost_basis_released >= 0 AND cash_proceeds >= 0",
        )


def downgrade() -> None:
    with op.batch_alter_table(
        "corporate_action_lot_allocations"
    ) as batch_op:
        batch_op.drop_constraint(
            "ck_corporate_action_lot_allocations_nonnegative_amounts",
            type_="check",
        )
        batch_op.drop_column("realized_pnl")
        batch_op.drop_column("cash_proceeds")
        batch_op.drop_column("cost_basis_released")
    with op.batch_alter_table("corporate_action_entitlements") as batch_op:
        batch_op.drop_constraint(
            "ck_corporate_action_entitlements_valid_values",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_corporate_action_entitlements_valid_values",
            "quantity_basis >= 0 AND gross_cash_amount >= 0 "
            "AND estimated_tax_amount >= 0 AND net_cash_amount >= 0 "
            "AND share_quantity > -quantity_basis",
        )
