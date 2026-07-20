"""增加已批准研究因子模型发布

Revision ID: 20260719_0059
Revises: 20260719_0058
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0059"
down_revision: str | None = "20260719_0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "factor_model_releases",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("research_run_id", sa.String(length=36), nullable=False),
        sa.Column("artifact_id", sa.String(length=36), nullable=False),
        sa.Column("model_code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("version", sa.String(length=80), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="published",
        ),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("known_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("normalization", sa.String(length=40), nullable=False),
        sa.Column("factor_definitions", sa.JSON(), nullable=False),
        sa.Column("universe_size", sa.Integer(), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["artifact_id"],
            ["run_artifacts.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["research_run_id"],
            ["research_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_code"),
        sa.UniqueConstraint(
            "owner_user_id",
            "source_hash",
            name="uq_factor_model_releases_owner_source",
        ),
        sa.UniqueConstraint(
            "research_run_id",
            "as_of",
            name="uq_factor_model_releases_run_as_of",
        ),
    )
    op.create_index(
        "ix_factor_model_releases_owner_user_id",
        "factor_model_releases",
        ["owner_user_id"],
    )
    op.create_index(
        "ix_factor_model_releases_research_run_id",
        "factor_model_releases",
        ["research_run_id"],
    )
    op.create_index(
        "ix_factor_model_releases_artifact_id",
        "factor_model_releases",
        ["artifact_id"],
    )
    op.create_index(
        "ix_factor_model_releases_model_code",
        "factor_model_releases",
        ["model_code"],
        unique=True,
    )
    op.create_index(
        "ix_factor_model_releases_status",
        "factor_model_releases",
        ["status"],
    )
    op.create_index(
        "ix_factor_model_releases_as_of",
        "factor_model_releases",
        ["as_of"],
    )
    op.create_index(
        "ix_factor_model_releases_known_at",
        "factor_model_releases",
        ["known_at"],
    )
    op.create_index(
        "ix_factor_model_releases_source_hash",
        "factor_model_releases",
        ["source_hash"],
    )
    with op.batch_alter_table("factor_exposure_records") as batch_op:
        batch_op.add_column(
            sa.Column(
                "factor_model_release_id",
                sa.String(length=36),
                nullable=True,
            )
        )
        batch_op.create_foreign_key(
            "fk_factor_exposure_records_release",
            "factor_model_releases",
            ["factor_model_release_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index(
            "ix_factor_exposure_records_factor_model_release_id",
            ["factor_model_release_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("factor_exposure_records") as batch_op:
        batch_op.drop_index(
            "ix_factor_exposure_records_factor_model_release_id"
        )
        batch_op.drop_constraint(
            "fk_factor_exposure_records_release",
            type_="foreignkey",
        )
        batch_op.drop_column("factor_model_release_id")
    op.drop_index(
        "ix_factor_model_releases_source_hash",
        table_name="factor_model_releases",
    )
    op.drop_index(
        "ix_factor_model_releases_known_at",
        table_name="factor_model_releases",
    )
    op.drop_index(
        "ix_factor_model_releases_as_of",
        table_name="factor_model_releases",
    )
    op.drop_index(
        "ix_factor_model_releases_status",
        table_name="factor_model_releases",
    )
    op.drop_index(
        "ix_factor_model_releases_model_code",
        table_name="factor_model_releases",
    )
    op.drop_index(
        "ix_factor_model_releases_artifact_id",
        table_name="factor_model_releases",
    )
    op.drop_index(
        "ix_factor_model_releases_research_run_id",
        table_name="factor_model_releases",
    )
    op.drop_index(
        "ix_factor_model_releases_owner_user_id",
        table_name="factor_model_releases",
    )
    op.drop_table("factor_model_releases")
