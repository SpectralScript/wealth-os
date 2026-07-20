"""增加行业控制、加权回归与特异风险快照

Revision ID: 20260719_0061
Revises: 20260719_0060
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0061"
down_revision: str | None = "20260719_0060"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("factor_model_releases") as batch_op:
        batch_op.add_column(
            sa.Column("regression_weight_scheme", sa.String(length=120))
        )
        batch_op.add_column(
            sa.Column(
                "industry_control_status",
                sa.String(length=32),
                server_default="insufficient",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "industry_classification_scheme",
                sa.String(length=80),
            )
        )
        batch_op.add_column(
            sa.Column("specific_risk_model_version", sa.String(length=80))
        )
        batch_op.add_column(
            sa.Column(
                "specific_risk_status",
                sa.String(length=32),
                server_default="insufficient",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "annualized_specific_volatility",
                sa.JSON(),
                server_default="{}",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "specific_risk_observation_counts",
                sa.JSON(),
                server_default="{}",
                nullable=False,
            )
        )

    with op.batch_alter_table("risk_snapshots") as batch_op:
        batch_op.add_column(
            sa.Column(
                "factor_regression_weight_scheme",
                sa.String(length=120),
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_industry_control_status",
                sa.String(length=32),
                server_default="not_applicable",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_industry_classification_scheme",
                sa.String(length=80),
            )
        )
        batch_op.add_column(
            sa.Column("specific_risk_model_version", sa.String(length=80))
        )
        batch_op.add_column(
            sa.Column(
                "specific_risk_status",
                sa.String(length=32),
                server_default="not_applicable",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "specific_annualized_volatility",
                sa.Numeric(precision=18, scale=10),
            )
        )
        batch_op.add_column(
            sa.Column(
                "modeled_annualized_volatility",
                sa.Numeric(precision=18, scale=10),
            )
        )
        batch_op.add_column(
            sa.Column(
                "modeled_explained_variance_ratio",
                sa.Numeric(precision=18, scale=10),
            )
        )
        batch_op.add_column(
            sa.Column(
                "specific_contributions",
                sa.JSON(),
                server_default="[]",
                nullable=False,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("risk_snapshots") as batch_op:
        for column_name in (
            "specific_contributions",
            "modeled_explained_variance_ratio",
            "modeled_annualized_volatility",
            "specific_annualized_volatility",
            "specific_risk_status",
            "specific_risk_model_version",
            "factor_industry_classification_scheme",
            "factor_industry_control_status",
            "factor_regression_weight_scheme",
        ):
            batch_op.drop_column(column_name)
    with op.batch_alter_table("factor_model_releases") as batch_op:
        for column_name in (
            "specific_risk_observation_counts",
            "annualized_specific_volatility",
            "specific_risk_status",
            "specific_risk_model_version",
            "industry_classification_scheme",
            "industry_control_status",
            "regression_weight_scheme",
        ):
            batch_op.drop_column(column_name)
