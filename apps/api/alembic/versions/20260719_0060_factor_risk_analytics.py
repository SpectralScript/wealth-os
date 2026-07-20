"""增加因子收益、因子协方差与组合因子风险贡献

Revision ID: 20260719_0060
Revises: 20260719_0059
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0060"
down_revision: str | None = "20260719_0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("factor_model_releases") as batch_op:
        batch_op.add_column(sa.Column("history_start", sa.Date(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "exposure_date_count",
                sa.Integer(),
                server_default="1",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_risk_status",
                sa.String(length=32),
                server_default="insufficient",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("factor_return_model_version", sa.String(length=80))
        )
        batch_op.add_column(
            sa.Column("factor_covariance_model_version", sa.String(length=80))
        )
        batch_op.add_column(
            sa.Column(
                "factor_return_observation_count",
                sa.Integer(),
                server_default="0",
                nullable=False,
            )
        )
        for column_name, default in (
            ("factor_returns", "[]"),
            ("annualized_expected_returns", "{}"),
            ("annualized_factor_volatility", "{}"),
            ("factor_covariance", "{}"),
            ("factor_correlation", "{}"),
            ("factor_risk_findings", "[]"),
        ):
            batch_op.add_column(
                sa.Column(
                    column_name,
                    sa.JSON(),
                    server_default=default,
                    nullable=False,
                )
            )
        batch_op.create_index(
            "ix_factor_model_releases_factor_risk_status",
            ["factor_risk_status"],
        )
    op.execute(
        sa.text(
            "UPDATE factor_model_releases "
            "SET history_start = as_of "
            "WHERE history_start IS NULL"
        )
    )
    with op.batch_alter_table("factor_model_releases") as batch_op:
        batch_op.alter_column(
            "history_start",
            existing_type=sa.Date(),
            nullable=False,
        )

    with op.batch_alter_table("risk_snapshots") as batch_op:
        batch_op.add_column(
            sa.Column("factor_model_release_id", sa.String(length=36))
        )
        batch_op.add_column(
            sa.Column("factor_model_code", sa.String(length=80))
        )
        batch_op.add_column(
            sa.Column(
                "factor_risk_status",
                sa.String(length=32),
                server_default="not_applicable",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_return_observation_count",
                sa.Integer(),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_annualized_volatility",
                sa.Numeric(precision=18, scale=10),
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_reference_annualized_volatility",
                sa.Numeric(precision=18, scale=10),
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_explained_variance_ratio",
                sa.Numeric(precision=18, scale=10),
            )
        )
        for column_name, default in (
            ("portfolio_factor_exposures", "{}"),
            ("factor_contributions", "[]"),
            ("factor_covariance", "{}"),
            ("factor_correlation", "{}"),
        ):
            batch_op.add_column(
                sa.Column(
                    column_name,
                    sa.JSON(),
                    server_default=default,
                    nullable=False,
                )
            )
        batch_op.create_foreign_key(
            "fk_risk_snapshots_factor_model_release",
            "factor_model_releases",
            ["factor_model_release_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_risk_snapshots_factor_model_release_id",
            ["factor_model_release_id"],
        )
        batch_op.create_index(
            "ix_risk_snapshots_factor_model_code",
            ["factor_model_code"],
        )


def downgrade() -> None:
    with op.batch_alter_table("risk_snapshots") as batch_op:
        batch_op.drop_index("ix_risk_snapshots_factor_model_code")
        batch_op.drop_index("ix_risk_snapshots_factor_model_release_id")
        batch_op.drop_constraint(
            "fk_risk_snapshots_factor_model_release",
            type_="foreignkey",
        )
        for column_name in (
            "factor_correlation",
            "factor_covariance",
            "factor_contributions",
            "portfolio_factor_exposures",
            "factor_explained_variance_ratio",
            "factor_reference_annualized_volatility",
            "factor_annualized_volatility",
            "factor_return_observation_count",
            "factor_risk_status",
            "factor_model_code",
            "factor_model_release_id",
        ):
            batch_op.drop_column(column_name)
    with op.batch_alter_table("factor_model_releases") as batch_op:
        batch_op.drop_index("ix_factor_model_releases_factor_risk_status")
        for column_name in (
            "factor_risk_findings",
            "factor_correlation",
            "factor_covariance",
            "annualized_factor_volatility",
            "annualized_expected_returns",
            "factor_returns",
            "factor_return_observation_count",
            "factor_covariance_model_version",
            "factor_return_model_version",
            "factor_risk_status",
            "exposure_date_count",
            "history_start",
        ):
            batch_op.drop_column(column_name)
