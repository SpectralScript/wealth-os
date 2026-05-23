"""数据源选择配置

Revision ID: 20260517_0015
Revises: 20260517_0014
Create Date: 2026-05-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260517_0015"
down_revision: str | None = "20260517_0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_source_selections",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("dataset", sa.String(length=120), nullable=False),
        sa.Column("market", sa.String(length=40), nullable=True),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["provider_code"], ["data_providers.code"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "dataset",
            "market",
            "provider_code",
            name="uq_data_source_selection_identity",
        ),
    )
    op.create_index(
        op.f("ix_data_source_selections_dataset"),
        "data_source_selections",
        ["dataset"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_source_selections_market"),
        "data_source_selections",
        ["market"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_source_selections_provider_code"),
        "data_source_selections",
        ["provider_code"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_data_source_selections_provider_code"),
        table_name="data_source_selections",
    )
    op.drop_index(op.f("ix_data_source_selections_market"), table_name="data_source_selections")
    op.drop_index(op.f("ix_data_source_selections_dataset"), table_name="data_source_selections")
    op.drop_table("data_source_selections")
