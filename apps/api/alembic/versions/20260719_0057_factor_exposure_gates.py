"""增加点时因子载荷与组合因子风险门禁

Revision ID: 20260719_0057
Revises: 20260719_0056
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0057"
down_revision: str | None = "20260719_0056"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_FACTOR_LIMITS = (
    '[{"factor_code":"realized_volatility_60d","minimum":null,"maximum":"0.50"},'
    '{"factor_code":"momentum_12_1","minimum":"-0.20","maximum":null}]'
)


def upgrade() -> None:
    op.create_table(
        "factor_exposure_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("factor_code", sa.String(length=80), nullable=False),
        sa.Column("model_code", sa.String(length=80), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("exposure", sa.Numeric(precision=18, scale=8), nullable=False),
        sa.Column("observation_count", sa.Integer(), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("known_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_lineage", sa.JSON(), server_default="{}", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["provider_id"], ["data_providers.id"]),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "instrument_id",
            "factor_code",
            "model_code",
            "as_of",
            "source_hash",
            name="uq_factor_exposure_records_version",
        ),
    )
    for column in (
        "provider_id",
        "instrument_id",
        "factor_code",
        "model_code",
        "as_of",
        "source_hash",
        "known_at",
        "ingested_at",
    ):
        op.create_index(
            f"ix_factor_exposure_records_{column}",
            "factor_exposure_records",
            [column],
        )

    with op.batch_alter_table("risk_budgets") as batch_op:
        batch_op.add_column(
            sa.Column(
                "enforce_factor_limits",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_model_code",
                sa.String(length=80),
                server_default="WEALTHQUANT_PRICE_STYLE_V1",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_exposure_max_age_days",
                sa.Integer(),
                server_default="7",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "factor_limits",
                sa.JSON(),
                server_default=DEFAULT_FACTOR_LIMITS,
                nullable=False,
            )
        )

    op.create_table(
        "target_position_factor_exposures",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("target_position_id", sa.String(length=36), nullable=False),
        sa.Column("factor_exposure_record_id", sa.String(length=36), nullable=False),
        sa.Column("factor_code", sa.String(length=80), nullable=False),
        sa.Column("model_code", sa.String(length=80), nullable=False),
        sa.Column("exposure", sa.Numeric(precision=18, scale=8), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["target_position_id"],
            ["target_positions.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["factor_exposure_record_id"],
            ["factor_exposure_records.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "target_position_id",
            "factor_code",
            name="uq_target_position_factor_exposures_code",
        ),
    )
    for column in (
        "target_position_id",
        "factor_exposure_record_id",
        "factor_code",
        "model_code",
    ):
        op.create_index(
            f"ix_target_position_factor_exposures_{column}",
            "target_position_factor_exposures",
            [column],
        )


def downgrade() -> None:
    op.drop_table("target_position_factor_exposures")
    with op.batch_alter_table("risk_budgets") as batch_op:
        batch_op.drop_column("factor_limits")
        batch_op.drop_column("factor_exposure_max_age_days")
        batch_op.drop_column("factor_model_code")
        batch_op.drop_column("enforce_factor_limits")
    op.drop_table("factor_exposure_records")
