"""增加国家与基本面分类控制证据

Revision ID: 20260719_0074
Revises: 20260719_0073
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0074"
down_revision: str | None = "20260719_0073"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "markets",
        sa.Column("country_code", sa.String(length=2)),
    )
    op.execute(
        sa.text(
            "UPDATE markets SET country_code = CASE "
            "WHEN code IN ('CN', 'CN_A') THEN 'CN' "
            "WHEN code = 'HK' THEN 'HK' "
            "WHEN code = 'US' THEN 'US' "
            "ELSE NULL END"
        )
    )
    with op.batch_alter_table("factor_model_releases") as batch_op:
        batch_op.add_column(
            sa.Column(
                "categorical_control_statuses",
                sa.JSON(),
                server_default="{}",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "categorical_control_schemes",
                sa.JSON(),
                server_default="{}",
                nullable=False,
            )
        )
    with op.batch_alter_table("risk_snapshots") as batch_op:
        batch_op.add_column(
            sa.Column(
                "factor_categorical_control_statuses",
                sa.JSON(),
                server_default="{}",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_categorical_control_schemes",
                sa.JSON(),
                server_default="{}",
                nullable=False,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("risk_snapshots") as batch_op:
        batch_op.drop_column("factor_categorical_control_schemes")
        batch_op.drop_column("factor_categorical_control_statuses")
    with op.batch_alter_table("factor_model_releases") as batch_op:
        batch_op.drop_column("categorical_control_schemes")
        batch_op.drop_column("categorical_control_statuses")
    op.drop_column("markets", "country_code")
