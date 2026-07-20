"""增加行业与币种暴露风险门禁

Revision ID: 20260719_0056
Revises: 20260719_0055
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0056"
down_revision: str | None = "20260719_0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "instrument_classifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("scheme", sa.String(length=80), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("known_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "instrument_id",
            "scheme",
            "level",
            "source_hash",
            name="uq_instrument_classifications_source",
        ),
    )
    op.create_index(
        "ix_instrument_classifications_instrument_id",
        "instrument_classifications",
        ["instrument_id"],
    )
    op.create_index(
        "ix_instrument_classifications_scheme",
        "instrument_classifications",
        ["scheme"],
    )
    op.create_index(
        "ix_instrument_classifications_provider_code",
        "instrument_classifications",
        ["provider_code"],
    )
    op.create_index(
        "ix_instrument_classifications_valid_from",
        "instrument_classifications",
        ["valid_from"],
    )
    op.create_index(
        "ix_instrument_classifications_valid_to",
        "instrument_classifications",
        ["valid_to"],
    )
    op.create_index(
        "ix_instrument_classifications_known_at",
        "instrument_classifications",
        ["known_at"],
    )
    op.create_index(
        "ix_instrument_classifications_ingested_at",
        "instrument_classifications",
        ["ingested_at"],
    )
    op.create_index(
        "ix_instrument_classifications_lookup",
        "instrument_classifications",
        ["instrument_id", "scheme", "level", "valid_from", "known_at"],
    )

    with op.batch_alter_table("risk_budgets") as batch_op:
        batch_op.add_column(
            sa.Column(
                "enforce_exposure_limits",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "max_industry_weight",
                sa.Numeric(precision=12, scale=8),
                server_default="0.40",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "max_currency_weight",
                sa.Numeric(precision=12, scale=8),
                server_default="1",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "industry_classification_scheme",
                sa.String(length=80),
                server_default="TUSHARE_INDUSTRY",
                nullable=False,
            )
        )

    with op.batch_alter_table("target_positions") as batch_op:
        batch_op.add_column(sa.Column("currency", sa.String(length=8), nullable=True))
        batch_op.add_column(sa.Column("industry", sa.String(length=160), nullable=True))
        batch_op.add_column(
            sa.Column(
                "industry_classification_scheme",
                sa.String(length=80),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                "industry_classification_record_id",
                sa.String(length=36),
                nullable=True,
            )
        )
        batch_op.create_foreign_key(
            "fk_target_positions_industry_classification",
            "instrument_classifications",
            ["industry_classification_record_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_target_positions_industry_classification_record_id",
            ["industry_classification_record_id"],
        )

    target_positions = sa.table(
        "target_positions",
        sa.column("id", sa.String(length=36)),
        sa.column("instrument_id", sa.String(length=36)),
        sa.column("currency", sa.String(length=8)),
    )
    instruments = sa.table(
        "instruments",
        sa.column("id", sa.String(length=36)),
        sa.column("market_id", sa.String(length=36)),
    )
    markets = sa.table(
        "markets",
        sa.column("id", sa.String(length=36)),
        sa.column("currency", sa.String(length=8)),
    )
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(target_positions.c.id, markets.c.currency)
        .select_from(
            target_positions.join(
                instruments,
                target_positions.c.instrument_id == instruments.c.id,
            ).join(markets, instruments.c.market_id == markets.c.id)
        )
    )
    for target_position_id, currency in rows:
        connection.execute(
            target_positions.update()
            .where(target_positions.c.id == target_position_id)
            .values(currency=currency)
        )


def downgrade() -> None:
    with op.batch_alter_table("target_positions") as batch_op:
        batch_op.drop_index(
            "ix_target_positions_industry_classification_record_id"
        )
        batch_op.drop_constraint(
            "fk_target_positions_industry_classification",
            type_="foreignkey",
        )
        batch_op.drop_column("industry_classification_record_id")
        batch_op.drop_column("industry_classification_scheme")
        batch_op.drop_column("industry")
        batch_op.drop_column("currency")

    with op.batch_alter_table("risk_budgets") as batch_op:
        batch_op.drop_column("industry_classification_scheme")
        batch_op.drop_column("max_currency_weight")
        batch_op.drop_column("max_industry_weight")
        batch_op.drop_column("enforce_exposure_limits")

    op.drop_index(
        "ix_instrument_classifications_lookup",
        table_name="instrument_classifications",
    )
    op.drop_index(
        "ix_instrument_classifications_ingested_at",
        table_name="instrument_classifications",
    )
    op.drop_index(
        "ix_instrument_classifications_known_at",
        table_name="instrument_classifications",
    )
    op.drop_index(
        "ix_instrument_classifications_valid_to",
        table_name="instrument_classifications",
    )
    op.drop_index(
        "ix_instrument_classifications_valid_from",
        table_name="instrument_classifications",
    )
    op.drop_index(
        "ix_instrument_classifications_provider_code",
        table_name="instrument_classifications",
    )
    op.drop_index(
        "ix_instrument_classifications_scheme",
        table_name="instrument_classifications",
    )
    op.drop_index(
        "ix_instrument_classifications_instrument_id",
        table_name="instrument_classifications",
    )
    op.drop_table("instrument_classifications")
