"""升级默认因子模型为含市场 Beta 的 V2

Revision ID: 20260719_0058
Revises: 20260719_0057
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0058"
down_revision: str | None = "20260719_0057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

V1_FACTOR_LIMITS = (
    '[{"factor_code":"realized_volatility_60d","minimum":null,"maximum":"0.50"},'
    '{"factor_code":"momentum_12_1","minimum":"-0.20","maximum":null}]'
)
V2_FACTOR_LIMITS = (
    '[{"factor_code":"realized_volatility_60d","minimum":null,"maximum":"0.50"},'
    '{"factor_code":"momentum_12_1","minimum":"-0.20","maximum":null},'
    '{"factor_code":"market_beta_252d","minimum":null,"maximum":"1.30"}]'
)


def upgrade() -> None:
    with op.batch_alter_table("risk_budgets") as batch_op:
        batch_op.alter_column(
            "factor_model_code",
            existing_type=sa.String(length=80),
            server_default="WEALTHQUANT_STYLE_RISK_V2",
            existing_nullable=False,
        )
        batch_op.alter_column(
            "factor_limits",
            existing_type=sa.JSON(),
            server_default=V2_FACTOR_LIMITS,
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("risk_budgets") as batch_op:
        batch_op.alter_column(
            "factor_limits",
            existing_type=sa.JSON(),
            server_default=V1_FACTOR_LIMITS,
            existing_nullable=False,
        )
        batch_op.alter_column(
            "factor_model_code",
            existing_type=sa.String(length=80),
            server_default="WEALTHQUANT_PRICE_STYLE_V1",
            existing_nullable=False,
        )
