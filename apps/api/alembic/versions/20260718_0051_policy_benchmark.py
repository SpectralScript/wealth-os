"""为投资政策增加绩效基准

Revision ID: 20260718_0051
Revises: 20260718_0050
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0051"
down_revision: str | None = "20260718_0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("investment_policies") as batch_op:
        batch_op.add_column(
            sa.Column("benchmark_instrument_id", sa.String(length=36), nullable=True)
        )
        batch_op.add_column(
            sa.Column("benchmark_market", sa.String(length=16), nullable=True)
        )
        batch_op.add_column(
            sa.Column("benchmark_symbol", sa.String(length=40), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_investment_policies_benchmark_instrument_id",
            "instruments",
            ["benchmark_instrument_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_investment_policies_benchmark_instrument_id",
            ["benchmark_instrument_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("investment_policies") as batch_op:
        batch_op.drop_index("ix_investment_policies_benchmark_instrument_id")
        batch_op.drop_constraint(
            "fk_investment_policies_benchmark_instrument_id",
            type_="foreignkey",
        )
        batch_op.drop_column("benchmark_symbol")
        batch_op.drop_column("benchmark_market")
        batch_op.drop_column("benchmark_instrument_id")
